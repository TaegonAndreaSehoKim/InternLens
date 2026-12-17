"""Exercise the actual CLI exports and HTTP response against one local board."""

import csv
import json
import sys

import pytest
from fastapi.testclient import TestClient

import src.api.app as api
from scripts import run_baseline
from src.ranking.role_catalog import CATALOG_VERSION


@pytest.mark.parametrize("adjacent", [False, True])
@pytest.mark.parametrize("strict", [False, True])
def test_v4_partial_profile_cli_and_http_agree(tmp_path, monkeypatch, capsys, adjacent, strict):
    monkeypatch.setenv("INTERNLENS_AUTH_MODE", "dev")
    monkeypatch.setenv("INTERNLENS_DB_PATH", str(tmp_path / "test.sqlite3"))
    monkeypatch.setattr(api, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(run_baseline, "PROJECT_ROOT", tmp_path)
    board = tmp_path / "data/sample_jobs"
    board.mkdir(parents=True)
    titles = {
        "general": "Software Engineering Intern",
        "summer": "Embedded Software Engineering Intern (Summer)",
        "fall": "Firmware Engineering Intern (Fall)",
        "unrelated": "Accounting Intern",
    }
    for key, title in titles.items():
        job = {
            "job_id": key, "company": f"{key} company", "title": title, "source": "sample",
            "location": "Remote", "employment_type": "Internship", "posting_date": "",
            "description": "", "min_qualifications": "Python and C++",
            "preferred_qualifications": "", "sponsorship_info": "",
        }
        (board / f"{key}.json").write_text(json.dumps(job), encoding="utf-8")

    # Intentionally omit degree, graduation date, and sponsorship status.
    profile = {
        "profile_id": "draft", "preferred_roles": ["Embedded Software Engineering Intern"],
        "target_term": "Summer", "extracted_skills": ["Python"],
    }
    (tmp_path / "draft.json").write_text(json.dumps(profile), encoding="utf-8")
    args = ["run_baseline.py", "--profile-path", "draft.json", "--ranking-version", "v4"]
    if adjacent:
        args.append("--include-adjacent")
    if strict:
        args.append("--strict-term")
    monkeypatch.setattr(sys, "argv", args)
    run_baseline.main()
    output = capsys.readouterr().out.splitlines()
    coverage = json.loads(next(s.removeprefix("Coverage ") for s in output if s.startswith("Coverage ")))
    exports = tmp_path / "outputs"
    rows = json.loads((exports / "ranked_results.json").read_text(encoding="utf-8"))
    with (exports / "ranked_results.csv").open(encoding="utf-8", newline="") as stream:
        csv_rows = list(csv.DictReader(stream))

    payload = dict(profile, ranking_version="v4", include_adjacent=adjacent, strict_term=strict)
    with TestClient(api.app) as client:
        result = client.post("/recommend", json={
            "jobs_dir": "data/sample_jobs", "profile_data": payload, "include_debug": True,
        }).raise_for_status().json()

    assert result["coverage"] == coverage
    assert coverage["scoring_version"] == "v4" and coverage["catalog_version"] == CATALOG_VERSION
    assert coverage["strict_term"] is strict and coverage["include_adjacent"] is adjacent
    assert coverage["direct"] == 2 and coverage["adjacent"] == 1
    assert coverage["blocked_direct"] == int(strict)
    ids = [row["job_id"] for row in rows]
    assert ids == ["summer"] + ([] if strict else ["fall"]) + (["general"] if adjacent else [])
    assert ids == [row["job_id"] for row in result["results"]] == [row["job_id"] for row in csv_rows]
    for cli, http, flat in zip(rows, result["results"], csv_rows):
        for field in (
            "score", "priority_score", "priority_band", "component_scores", "reasons",
            "eligibility_status", "verification_issues", "blocking_issues", "role_relation",
            "role_id", "matched_role", "scoring_version", "catalog_version",
        ):
            assert cli[field] == http[field], (cli["job_id"], field)
        assert flat["role_relation"] == cli["role_relation"]
        assert flat["reasons"] == " | ".join(cli["reasons"])
        assert float(flat["score"]) == cli["score"]
