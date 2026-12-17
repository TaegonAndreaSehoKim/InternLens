"""Checks for score and action defects masked by a perfect top-two shortlist."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts import generate_ranking_quality_report as live
from src.ranking.evaluation import evaluate_benchmark


@pytest.fixture
def benchmark():
    fixture = Path(__file__).parent / "fixtures/ranking_benchmark.json"
    benchmark = json.loads(fixture.read_text(encoding="utf-8"))
    benchmark["profiles"] = [case for case in benchmark["profiles"] if case["profile_name"] == "finance_analyst"]
    return benchmark


def _predictions(benchmark, **patches):
    """Hold ordering fixed while changing one output field at a time."""
    case = benchmark["profiles"][0]

    def ranker(profile, jobs, *, now):
        rows = []
        for job in jobs:
            job_id = job["job_id"]
            grade = case["relevance"][job_id]
            row = {
                **job,
                "score": grade * 30,
                "priority_score": 100 - grade * 30,
                "action_label": "Apply Now" if grade == 3 else "Skip",
                "blocking_issues": ["fixture"] if job_id in case["ineligible_job_ids"] else [],
            }
            rows.append(row | patches.get(job_id, {}))
        return rows

    return evaluate_benchmark(benchmark, ranker=ranker)


def test_finance_marketing_false_positives_beyond_top_two_fail(benchmark):
    # Move the finance matches to the top while leaving unrelated marketing
    # postings immediately below them, as observed before the scoring revision.
    benchmark["jobs"].sort(key=lambda job: job["job_id"] not in {"finance", "business_analyst"})
    report = _predictions(benchmark, marketing={"action_label": "Apply Now"}, growth={"action_label": "Apply Now"})
    profile = report["profiles"][0]
    assert profile["metrics"]["precision_at_k"] == 1
    assert profile["metrics"]["ndcg_at_k"] == 1
    assert profile["metrics"]["apply_now_precision"] == 0.5
    assert profile["apply_now_false_positives"] == ["marketing", "growth"]
    assert [failure["metric"] for failure in report["failures"]] == ["apply_now_precision"]
    assert not report["passed"]


def test_all_apply_later_cannot_earn_perfect_precision(benchmark):
    report = _predictions(benchmark, finance={"action_label": "Apply Later"}, business_analyst={"action_label": "Apply Later"})
    profile = report["profiles"][0]
    assert profile["metrics"]["precision_at_k"] == 1
    assert profile["metrics"]["apply_now_precision"] == 0
    assert profile["metrics"]["strong_match_recall"] == 0
    assert profile["missed_strong_matches"] == ["business_analyst", "finance"]
    assert not report["passed"]


def test_ineligible_apply_now_cannot_hide_behind_output_filter(benchmark):
    report = _predictions(benchmark, phd_required={"action_label": "Apply Now"})
    profile = report["profiles"][0]
    assert profile["metrics"]["precision_at_k"] == 1
    assert profile["metrics"]["apply_now_precision"] == pytest.approx(2 / 3)
    assert profile["apply_now_false_positives"] == ["phd_required"]
    assert not report["passed"]


def test_score_audit_compares_base_scores_and_excludes_ineligible_jobs(benchmark):
    report = _predictions(benchmark, phd_required={"score": 100})
    assert report["passed"]
    profile = report["profiles"][0]
    assert profile["score_pair_count"] == 2 * 9
    assert profile["metrics"]["score_pair_accuracy"] == 1
    bands = profile["eligible_score_bands"]
    assert bands["70-100"] == {"count": 2, "mean_score": 90, "mean_grade": 3, "relevant_rate": 1}
    assert bands["0-<40"]["count"] == 9
    assert bands["0-<40"]["relevant_rate"] == 0


def test_constant_scores_fail_even_when_actions_and_order_are_correct(benchmark):
    report = _predictions(benchmark, **{j["job_id"]: {"score": 1} for j in benchmark["jobs"]})
    assert report["macro_metrics"]["apply_now_precision"] == 1
    assert report["macro_metrics"]["score_pair_accuracy"] == 0.5
    assert [failure["metric"] for failure in report["failures"]] == ["score_pair_accuracy"]
    assert not report["passed"]


@pytest.mark.parametrize("score", [-1, 101, float("nan"), None, True])
def test_reject_invalid_base_score(benchmark, score):
    with pytest.raises(ValueError, match="base match score"):
        _predictions(benchmark, growth={"score": score})


def test_live_review_flags_cover_jobs_below_top_k_and_preserve_unknowns(monkeypatch):
    rows = [
        {
            "job_id": "one", "scoring_version": "v2", "score": 98, "priority_score": 85,
            "action_label": "Apply Now", "priority_band": "high", "eligibility_status": "eligible",
            "confidence": "high", "component_scores": {"required_skill_score": 1, "experience_score": None},
        },
        {
            "job_id": "two", "scoring_version": "v2", "score": 71, "priority_score": 70,
            "action_label": "Apply Now", "priority_band": "high", "eligibility_status": "needs_verification",
            "confidence": "low", "component_scores": {"role_score": 0, "major_score": 0},
            "verification_issues": ["Check sponsorship"],
        },
        {"job_id": "three", "score": 35, "action_label": "Skip", "eligibility_status": "blocked"},
    ]
    monkeypatch.setattr(live, "rank_jobs", lambda *args, **kwargs: rows)
    report = live.build_quality_report([], top_k=1)
    profile = report["profiles"][0]
    assert len(profile["top_jobs"]) == 1
    assert profile["top_jobs"][0]["priority_score"] == 85
    assert profile["top_jobs"][0]["component_scores"] == {"required_skill": 1}
    assert profile["apply_now_flags"] == {"low_confidence": 1, "needs_verification": 1, "no_role_or_major_match": 1}
    assert profile["eligibility_counts"] == {"eligible": 1, "needs_verification": 1, "blocked": 1}
    assert profile["score_band_counts"] == {"70-100": 2, "0-<40": 1}
    assert profile["review_examples"][0]["job_id"] == "two"
    assert profile["review_examples"][0]["verification_issues"] == ["Check sponsorship"]
    assert "no_role_or_major_match" in live.render_markdown_report(report)
