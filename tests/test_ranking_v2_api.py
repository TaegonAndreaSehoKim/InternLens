"""Regression checks for the ranking contract across the API, SQLite and CLI."""

import csv
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import src.api.app as api_app
from scripts import run_baseline
from src.ranking import baseline_scorer
from src.ranking.eligibility import SPONSORSHIP_UNKNOWN


ROOT = Path(__file__).resolve().parents[1]
PROFILE = "data/processed/candidate_profile_example.json"
FEEDBACK = "data/feedback/sample_feedback.json"
PUBLIC_FIELDS = (
    "job_id", "scoring_version", "priority_score", "priority_band", "confidence",
    "evidence_coverage", "eligibility_status", "verification_issues", "location_status",
    "semantic_similarity", "role_family",
)
DEBUG_FIELDS = (
    "score", "component_scores", "priority_factors", "priority_ceiling", "blocking_issues",
    "required_matches", "preferred_matches", "required_gaps", "preferred_gaps", "experience_matches",
    "project_evidence", "required_skill_groups",
)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("INTERNLENS_AUTH_MODE", "dev")
    monkeypatch.setenv("INTERNLENS_DB_PATH", str(tmp_path / "state.db"))
    with TestClient(api_app.app) as http:
        yield http


@pytest.fixture
def jobs_dir(tmp_path, monkeypatch):
    # Evaluate both entry points on the same day, including across UTC midnight.
    instant = datetime(2026, 4, 1, 12, tzinfo=timezone.utc)
    monkeypatch.setattr(baseline_scorer, "_utc", lambda now: now or instant)
    path = shutil.copytree(ROOT / "data/sample_jobs", tmp_path / "jobs")
    # Keep sponsorship unspecified on a strong match and give it an imminent deadline.
    sample = path / "sample_job_05.json"
    posting = json.loads(sample.read_text(encoding="utf-8"))
    posting["sponsorship_info"] = ""
    posting["description"] += " Application deadline: 2026-04-06."
    sample.write_text(json.dumps(posting), encoding="utf-8")
    monkeypatch.setattr(api_app, "DEFAULT_API_JOBS_DIR", str(path))
    return str(path)


@pytest.mark.parametrize("debug", [True, False])
def test_assessment_survives_saved_job_and_run_replay(client, jobs_dir, debug):
    profile = json.loads((ROOT / PROFILE).read_text(encoding="utf-8"))
    profile.pop("profile_id")
    client.put("/me/profile", json=profile).raise_for_status()
    run = client.post("/me/recommend", json={
        "jobs_dir": jobs_dir, "include_debug": debug,
    }).raise_for_status().json()
    jobs = {job["job_id"]: job for job in run["results"]}
    for status in ("blocked", "eligible", "needs_verification"):
        count = sum(job["eligibility_status"] == status for job in jobs.values())
        assert run["overview"][f"total_{status}"] == count > 0

    blocked = jobs["job_001"]
    assert blocked["eligibility_status"] == "blocked"
    assert blocked["priority_score"] == 0
    assert blocked["priority_band"] == "D"
    assert blocked["priority_limit_reasons"]

    job = jobs["job_005"]
    assert job["scoring_version"] == "v3"
    assert job["eligibility_status"] == "needs_verification"
    assert SPONSORSHIP_UNKNOWN in job["verification_issues"]
    assert job["location_status"] == "matched"
    assert job["confidence"] == "high"
    assert 0 < job["evidence_coverage"] <= 1
    assert 0 < job["priority_score"] <= 100
    assert job["application_deadline"] == "2026-04-07T00:00:00+00:00"
    assert job["days_to_deadline"] == 6
    if debug:
        assert 0 < job["score"] <= 100
        assert job["blocking_issues"] == []
        assert job["priority_factors"]["deadline"] > 0
        assert job["priority_factors"]["verification"] < 0
        assert "python" in job["required_matches"]
        assert "pytorch" in job["preferred_matches"]
        assert "sql" in job["required_gaps"]
    else:
        assert set(DEBUG_FIELDS).isdisjoint(job)

    state = client.post("/me/jobs/job_005/action", json={
        "action": "save", "run_id": run["run_id"],
    }).raise_for_status().json()["job_state"]
    saved = client.get("/me/saved-jobs").raise_for_status().json()["jobs"][0]
    dashboard = client.get("/me/dashboard").raise_for_status().json()
    assert dashboard["recent_runs"][0]["run_id"] == run["run_id"]
    fields = PUBLIC_FIELDS + ("application_deadline", "days_to_deadline")
    if debug:
        fields += DEBUG_FIELDS
    for item in (state, saved, dashboard["saved_jobs"][0]):
        assert item["source_run_id"] == run["run_id"]
        for key in fields:
            assert item["job_snapshot"][key] == job[key]

    replay = client.get(f"/me/recommendations/{run['run_id']}").raise_for_status().json()
    assert replay["overview"] == run["overview"]
    replayed = next(row for row in replay["results"] if row["job_id"] == "job_005")
    assert replayed["user_job_state"] == "saved"
    assert replayed["user_job_state_source_run_id"] == run["run_id"]
    assert {key: replayed[key] for key in job} == job


@pytest.mark.parametrize("feedback", [False, True])
def test_cli_json_and_csv_agree_with_api_ranking(client, jobs_dir, feedback, tmp_path, monkeypatch):
    output = tmp_path / "exports"
    argv = ["run_baseline.py", "--jobs-dir", jobs_dir, "--output-dir", str(output)]
    request = {"profile_path": PROFILE, "jobs_dir": jobs_dir, "include_debug": True}
    if feedback:
        argv.extend(["--feedback-path", FEEDBACK])
        request["feedback_path"] = FEEDBACK
    monkeypatch.setattr(sys, "argv", argv)
    run_baseline.main()
    api = client.post("/recommend", json=request).raise_for_status().json()
    assert api["reranking_applied"] is feedback
    prefix = "reranked_results" if feedback else "ranked_results"
    results = json.loads((output / f"{prefix}.json").read_text(encoding="utf-8"))
    with (output / f"{prefix}.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))

    assert len(rows) == len(results) == len(api["results"]) > 0
    for result, row, job in zip(results, rows, api["results"]):
        for key in PUBLIC_FIELDS + DEBUG_FIELDS + ("action_label", "reasons"):
            assert result[key] == job[key]
        for key in ("job_id", "scoring_version", "priority_band", "confidence", "eligibility_status"):
            assert row[key] == job[key]
        for key in ("score", "priority_score", "evidence_coverage"):
            assert float(row[key]) == job[key]
        for key in ("project_evidence", "required_skill_groups"):
            assert json.loads(row[key]) == result[key] == job[key]
        for key in ("required_skill_score", "preferred_skill_score", "experience_score", "major_score", "industry_score"):
            assert row[key] == str(job["component_scores"].get(key, ""))
        for key in ("verification_issues", "blocking_issues", "required_matches", "preferred_gaps"):
            assert row[key] == " | ".join(job[key])
        for key in ("application_deadline", "days_to_deadline"):
            assert result.get(key) == job.get(key)
            assert row[key] == str(job.get(key, ""))
        if feedback:
            for key in ("feedback_adjustment", "reranked_score"):
                assert float(row[key]) == result[key] == job[key]


def test_project_review_and_optional_work_conditions_round_trip(client, jobs_dir):
    text = """Education
Master of Science in Computer Science
Expected December 2027
Seeking a Summer 2027 Machine Learning internship
No sponsorship required.
Skills
Python, PyTorch, SQL
Projects
Search tool
Python, PyTorch, SQL
• Built an internal classifier in Python using PyTorch.
"""
    review = client.post("/me/profile/resume", files={
        "file": ("candidate.txt", text.encode(), "text/plain"),
    }).raise_for_status().json()
    assert review["projects"]
    assert not review["parsed_profile"]["projects"]
    assert client.get("/me/profile").status_code == 404
    payload = {**review["parsed_profile"], "resume_text": "", "projects": review["projects"],
               "target_term": "Summer 2026", "authorized_countries": ["United States"],
               "available_weeks": 12, "prior_internship": False}
    saved = client.put("/me/profile", json=payload).raise_for_status().json()
    profile = client.get("/me/profile").raise_for_status().json()
    for key in ("resume_text", "projects", "target_term", "available_weeks", "prior_internship", "authorized_countries"):
        assert saved[key] == profile[key] == payload[key]
    run = client.post("/me/recommend", json={"jobs_dir": jobs_dir, "include_debug": True}).raise_for_status().json()
    assert any(j["project_evidence"] for j in run["results"])
    assert "internal classifier" not in str(run)
    assert client.put("/me/profile", json={**payload, "available_weeks": 53}).status_code == 422
    cleared = client.patch("/profiles/default", json={
        "available_weeks": None, "prior_internship": None,
    }).raise_for_status().json()
    assert cleared["available_weeks"] is None and cleared["prior_internship"] is None
    assert cleared["projects"] == payload["projects"]
