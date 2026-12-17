"""Validate the independent fixtures and audit method without a live job feed."""

from collections import Counter
from urllib.parse import urlsplit

import pytest

from scripts.evaluate_general_resumes import ROOT, assess, evaluate, evaluate_public, fixtures, reference_profile
from src.preprocessing.resume_parser import parse_resume_text


def test_independent_goals_include_cases_with_no_available_direct_match():
    cases = fixtures("tech") + fixtures("other")
    roles = {c["id"] for c in cases}
    assert len(roles) == len(cases) == 16
    assert sum(c["explicit_role"] for c in cases) == 12
    assert sum(len(c["skills"]) for c in cases) == 104
    labels = fixtures("jobs")
    assert len(labels) == len({row["job_id"] for row in labels}) == 46
    assert all(row["reason"] and set(row["fields"]) <= roles for row in labels)
    counts = Counter(goal for row in labels for goal in row["fields"])
    assert roles - counts.keys() == {"biology", "civil"}
    assert set(counts.values()) == {3}


def test_parse_only_keeps_unstated_preferences_out_of_recall():
    cases = {c["id"]: c for c in fixtures("tech") + fixtures("other")}
    results = evaluate(None)
    assert len(results) == len(cases)
    for row in results:
        case = cases[row["id"]]
        assert "parsed" not in row and "reference" not in row and "target_only" not in row
        fields = row["extraction"]
        assert (fields["role_found"] is None) == (not case["explicit_role"])
        assert (fields["sponsorship"] is None) == (case["sponsorship"] is None)
        assert fields["skills_found"] + len(fields["missing_skills"]) == fields["skills_expected"]


def test_reference_preserves_import_evidence_and_missing_targets_have_no_hit_rate():
    case = fixtures("other")[-1]
    parsed = parse_resume_text(case["text"])
    corrected = reference_profile(case, parsed)
    assert corrected["projects"] == parsed["projects"]
    assert corrected["preferred_roles"] == [case["role"]]
    assert corrected["majors"] == [case["major"]]
    results = assess(corrected, [], set())
    assert results["fit_hits"] is None and results["recommended_hits"] is None
    assert results["shown"] == 0


def test_reject_unavailable_public_samples_and_partial_postings(tmp_path):
    records = fixtures("university")
    assert len(records) == len({row["sha256"] for row in records}) == 25
    pdf_ids = {r["id"] for r in records if "compare_with" not in r}
    assert len(pdf_ids) == 20
    assert all(urlsplit(r["source"]).hostname in {"careers.ucr.edu", "www.scu.edu"} for r in records)
    assert all(r["compare_with"] in pdf_ids for r in records if "compare_with" in r)
    (tmp_path / "unknown.pdf").write_bytes(b"not a reference document")
    with pytest.raises(ValueError, match="Missing or revised university samples"):
        evaluate_public(tmp_path)
    with pytest.raises(ValueError, match="Missing 46 labeled postings"):
        evaluate(ROOT / "data/sample_jobs")
