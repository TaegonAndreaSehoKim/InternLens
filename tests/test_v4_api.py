"""V4 contracts across FastAPI, the shared shortlist and SQLite replay."""

import pytest
from fastapi.testclient import TestClient

import src.api.app as api
from src.ranking.role_catalog import CATALOG_VERSION, goal_id


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("INTERNLENS_AUTH_MODE", "dev")
    monkeypatch.setenv("INTERNLENS_DB_PATH", str(tmp_path / "profiles.sqlite3"))
    with TestClient(api.app) as http:
        yield http


LEGACY = {"resume_text": "", "degree_level": "Bachelor's", "grad_date": "2028-05",
          "sponsorship_need": False}
TARGET = "Embedded Software Engineering Intern"
V4 = {"ranking_version": "v4", "preferred_roles": [TARGET],
      "include_adjacent": False, "strict_term": True}


def test_public_catalog_has_unique_selectable_options(client, monkeypatch):
    monkeypatch.setenv("INTERNLENS_AUTH_MODE", "cognito")
    body = client.get("/catalog").raise_for_status().json()
    assert body["version"] == CATALOG_VERSION
    assert len({r["id"] for r in body["roles"]}) == len(body["roles"])
    assert all(goal_id(r["label"]) == r["id"] for r in body["roles"])
    assert {"id": "embedded", "label": TARGET} in body["roles"]
    assert "python" in {s.casefold() for s in body["skills"]}


def test_import_is_an_ephemeral_review_and_never_changes_search_intent(client):
    original = client.put("/me/profile", json=V4).raise_for_status().json()
    text = (
        "Private Candidate\nsecret@example.invalid\n"
        "Seeking a Frontend Engineering internship.\n"
        "Skills\nReact, TypeScript, HTML\n"
        "I will require visa sponsorship."
    )
    response = client.post("/me/profile/resume?version=v4",
                           files={"file": ("private-document.txt", text, "text/plain")}).raise_for_status()
    body = response.json()
    profile = body["parsed_profile"]
    assert profile["ranking_version"] == "v4"
    assert profile["sponsorship_status"] == "required" and profile["sponsorship_need"]
    assert profile["preferred_roles"] == [] and body["suggestions"]["preferred_roles"]
    assert profile["resume_text"] == body["extracted_text_preview"] == ""
    assert all(token not in response.text for token in ("Private Candidate", "secret@", "private-document"))
    assert client.get("/me/profile").json() == original


def test_partial_saves_can_add_and_clear_education_without_dropping_goals(client):
    stored = client.put("/me/profile", json=V4).raise_for_status().json()
    assert stored["major"] == stored["degree_level"] == stored["grad_date"] == ""
    assert stored["majors"] == stored["extracted_skills"] == []
    assert stored["target_role_ids"] == ["embedded"]
    assert stored["sponsorship_status"] == "unknown"
    added = client.put("/me/profile", json={"ranking_version": "v4", "majors": ["Math", "Physics"]})
    assert added.raise_for_status().json()["major"] == "math"
    changed = client.patch("/me/profile", json={"major": "Law"}).raise_for_status().json()
    assert changed["majors"] == ["law"]
    cleared = client.patch("/profiles/default", json={"majors": []}).raise_for_status().json()
    assert cleared["majors"] == [] and cleared["major"] == ""
    assert cleared["preferred_roles"] == [TARGET.lower()] and cleared["strict_term"]
    assert client.get("/me/profile").json() == cleared
    assert client.get("/me/profile", headers={"X-InternLens-User-Id": "other"}).status_code == 404


@pytest.mark.parametrize("need,expected", [(False, "unknown"), (True, "required")])
def test_v3_promotion_and_v4_sponsorship_reset(client, need, expected):
    client.put("/me/profile", json={**LEGACY, "sponsorship_need": need}).raise_for_status()
    upgraded = client.patch("/me/profile", json={"ranking_version": "v4"}).raise_for_status().json()
    assert upgraded["sponsorship_status"] == expected
    for status in ("not_required", "required", None):
        updated = client.patch("/me/profile", json={"sponsorship_status": status}).raise_for_status().json()
        assert updated["sponsorship_status"] == (status or "unknown")
        assert updated["sponsorship_need"] == (status == "required")
        assert client.get("/me/profile").json() == updated


def test_legacy_put_preserves_unspecified_v4_options_and_explicit_downgrade_works(client):
    client.put("/me/profile", json={**V4, "sponsorship_status": "required", "include_adjacent": True})
    updated = client.put("/me/profile", json={**LEGACY, "notes": "New note"}).raise_for_status().json()
    assert updated["ranking_version"] == "v4"
    assert updated["notes"] == "New note"
    assert updated["include_adjacent"] and updated["strict_term"]
    assert updated["sponsorship_need"] and updated["sponsorship_status"] == "required"
    assert updated["target_role_ids"] == ["embedded"]
    old = client.put("/me/profile", json={**LEGACY, "ranking_version": "v3"}).raise_for_status().json()
    assert old["ranking_version"] == "v3" and "target_role_ids" not in old


def test_profile_contract_rejects_invalid_versions_and_legacy_drafts(client):
    for payload in ({}, {"ranking_version": "v5"}, {"ranking_version": "v4", "sponsorship_status": "maybe"}):
        assert client.put("/me/profile", json=payload).status_code == 422
    assert client.post("/me/profile/resume?version=other", files={"file": ("doc.txt", b"example")}).status_code == 422


@pytest.fixture
def sample_board(monkeypatch):
    jobs = [{
        "job_id": "firmware-example", "company": "Device Lab", "title": TARGET,
        "location": "Remote", "employment_type": "Internship", "posting_date": "2026-01-01",
        "description": "Build and test embedded software for ARM microcontrollers.",
        "min_qualifications": "C and Python", "preferred_qualifications": "", "sponsorship_info": "",
    }]
    monkeypatch.setattr(api, "load_all_job_postings", lambda path: jobs)
    return {"jobs_dir": "data/sample_jobs"}


def test_v4_inline_exploration_and_saved_run_job_state_replay(client, sample_board):
    request = dict(sample_board, profile_data={"profile_id": "draft", "ranking_version": "v4"})
    explored = client.post("/recommend", json=request).raise_for_status().json()
    assert explored["coverage"]["mode"] == "explore"
    assert explored["results"][0]["role_relation"] == "explore"
    assert explored["results"][0]["priority_band"] != "A"

    client.put("/me/profile", json=V4).raise_for_status()
    run = client.post("/me/recommend", json=sample_board).raise_for_status().json()
    info = run["coverage"]
    assert info["mode"] == "targeted" and info["direct"] == 1 and info["snapshot_id"]
    assert info["strict_term"] and not info["include_adjacent"]
    first = run["results"][0]
    assert first["scoring_version"] == info["scoring_version"] == "v4"
    assert first["role_relation"] == "direct" and first["role_id"] == "embedded"
    assert first["matched_role"] and first["catalog_version"] == CATALOG_VERSION

    action = client.post(f"/me/jobs/{first['job_id']}/action", json={
        "action": "save", "run_id": run["run_id"],
    }).raise_for_status().json()
    snapshot = action["job_state"]["job_snapshot"]
    replay = client.get(f"/me/recommendations/{run['run_id']}").raise_for_status().json()
    assert replay["coverage"] == info
    for key in ("role_id", "role_relation", "matched_role", "catalog_version", "scoring_version"):
        assert replay["results"][0][key] == snapshot[key] == first[key]


def test_zero_result_runs_keep_coverage_after_switching_version(client, sample_board):
    profile = dict(V4, profile_id="no-match", preferred_roles=["Accounting Intern"])
    client.post("/profiles", json=profile).raise_for_status()
    path = "/profiles/no-match"
    run = client.post(f"{path}/recommend", json=sample_board).raise_for_status().json()
    assert run["results"] == [] and run["coverage"]["direct"] == 0
    client.patch(path, json={"ranking_version": "v3"}).raise_for_status()
    replay = client.get(f"{path}/recommendations/{run['run_id']}").raise_for_status().json()
    assert replay == run
    assert "coverage" not in client.post(f"{path}/recommend", json=sample_board).raise_for_status().json()
