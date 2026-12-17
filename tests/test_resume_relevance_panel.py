import json

import pytest

from scripts.evaluate_resume_relevance import FIXTURES, evaluate


def test_fictional_resumes_have_targets_and_separate_role_judgments():
    profiles = json.loads((FIXTURES / "profiles.json").read_text(encoding="utf-8"))
    jobs = json.loads((FIXTURES / "role_labels.json").read_text(encoding="utf-8"))
    assert set(profiles) == {path.stem for path in FIXTURES.glob("*.txt")}
    assert len(jobs) == len({item["job_id"] for item in jobs}) == 28
    assert any(not item["fields"] for item in jobs)
    assert all(item["rationale"] and set(item["fields"]) <= profiles.keys() for item in jobs)
    for name, profile in profiles.items():
        text = " ".join((FIXTURES / f"{name}.txt").read_text(encoding="utf-8").lower().split())
        assert all(role.lower() in text for role in profile["preferred_roles"])
        assert sum(name in item["fields"] for item in jobs) >= 3


def test_partial_snapshot_cannot_silently_change_the_denominator():
    with pytest.raises(ValueError, match="Missing 28 labeled postings"):
        evaluate(FIXTURES.parents[2] / "data/sample_jobs")


def test_local_check_reports_field_names_without_personal_values(tmp_path, monkeypatch):
    from scripts import evaluate_resume_relevance as audit

    text = """Private Candidate
Bachelor of Science in Computer Science
Expected graduation May 2028
Projects
Example
Built a Python API and SQL store for 300 participants.
"""
    (tmp_path / "confidential.txt").write_text(text, encoding="utf-8")
    checks = tmp_path / "checks.json"
    checks.write_text(json.dumps([{"field": "backend", "pattern": "*.txt",
                                   "expected": {"degree_level": "PhD"}, "min_fit_hits": 1}]))
    monkeypatch.setattr(audit, "_panel", lambda _: ({"backend": {}}, {}, []))
    result = audit.evaluate_private(tmp_path, tmp_path, checks)
    assert result[0]["failures"] == ["degree_level", "fit_hits"]
    for private in ("Private Candidate", "participants", "confidential.txt", "PhD"):
        assert private not in str(result)
    (tmp_path / "duplicate.txt").write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match="exactly one resume"):
        audit.evaluate_private(tmp_path, tmp_path, checks)
