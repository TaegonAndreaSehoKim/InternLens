"""Check the audit denominators without reading the live job data."""

from collections import Counter
from hashlib import sha256

import pytest

from scripts.evaluate_general_resumes import FIXTURES, fixtures
from scripts.evaluate_v4_holdout import compare, split_jobs, summarize


def test_independent_set_has_two_resumes_per_goal_and_bound_judgments():
    rows = fixtures("holdout")
    labels = fixtures("holdout_judgments")
    assert len(rows) == len({r["id"] for r in rows}) == 32
    assert Counter(r["field"] for r in rows) == {k: 2 for k in labels["fields"]}
    assert sum(r["explicit_role"] for r in rows) == 24
    assert sum(len(r["skills"]) for r in rows) == 192
    assert all(len(set(r["skills"])) == len(r["skills"]) for r in rows)
    assert labels["resumes_sha256"] == sha256((FIXTURES / "holdout.json").read_text(encoding="utf-8").encode()).hexdigest()


def test_evaluation_rejects_earlier_or_incomplete_boards(tmp_path):
    (tmp_path / "report.json").write_text('{"started_at":"2026-12-01T00:00:00+00:00"}')
    with pytest.raises(ValueError, match="after"):
        compare(tmp_path, tmp_path)
    with pytest.raises(ValueError, match="Incomplete"):
        split_jobs([], [])


def test_shared_supply_excludes_conflicts_and_partial_only_fields_still_consume_slots():
    labels = {"jobs_id": "fixed", "fields": {"ios": {"mobile": 1}, "qa": {"a": 2, "b": 2}}}
    a = {"top": ["mobile", "other"], "blocked": [], "immediate": ["other"]}
    b = {"top": ["a"], "blocked": [], "immediate": []}
    c = {"top": ["b"], "blocked": ["a"], "immediate": ["b"]}
    empty = {"top": [], "blocked": [], "immediate": []}
    run = {"jobs_id": "fixed", "rows": [
        {"field": "ios", "v3": a, "v4": empty}, {"field": "qa", "v3": b, "v4": c},
    ]}
    v3, v4 = [summarize(run, labels, version) for version in ("v3", "v4")]
    for metrics in (v3, v4):
        assert metrics["no_supply"] == metrics["available"] == metrics["available_jobs"] == 1
        assert sum(metrics[k] for k in ("direct", "partial", "irrelevant", "empty")) == 6
    assert v3["found"] == 0 and v4["found"] == 1
    assert v3["wrong_immediate"] == 1 and v4["wrong_immediate"] == 0
    with pytest.raises(ValueError, match="snapshot"):
        summarize(run, dict(labels, jobs_id="changed"), "v4")
    with pytest.raises(ValueError, match="resumes_sha256"):
        summarize(run, dict(labels, resumes_sha256="changed"), "v4")
    with pytest.raises(ValueError, match="every role"):
        summarize(run, dict(labels, fields={}), "v3")
