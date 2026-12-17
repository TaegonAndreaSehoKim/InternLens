from copy import deepcopy

import pytest

from src.ranking import pipeline
from src.ranking.output_filters import diversify_companies


def row(job_id, company="Alpha", **changes):
    return {
        "job_id": job_id,
        "company": company,
        "title": f"Intern {job_id}",
        "priority_band": "B",
        "priority_score": 69,
        "score": 78,
        "action_label": "Apply Later",
        "eligibility_status": "eligible",
        "blocking_issues": [],
        **changes,
    }


def ids(rows):
    return [item["job_id"] for item in rows]


def test_balance_near_ties_without_altering_scores_or_order_within_each_employer():
    ranked = [
        row(1), row(2, "  ALPHA "), row(3), row(4, "Beta"), row(5, "Beta"),
        row(6, "Gamma", priority_score=65, score=73),
    ]
    original = deepcopy(ranked)
    visible = diversify_companies(ranked)
    assert ids(visible) == [1, 4, 6, 2, 5, 3]
    assert sorted(visible, key=lambda item: item["job_id"]) == original
    assert ranked == original


@pytest.mark.parametrize(("earlier", "later"), [
    ({"priority_score": 55}, {"priority_score": 54, "priority_band": "C"}),
    ({}, {"priority_score": 64.99}),
    ({}, {"score": 72.99}),
    ({"component_scores": {"role_score": 0.8}}, {"component_scores": {"role_score": 0.79}}),
    ({"days_to_deadline": 5}, {}),
    ({"days_to_deadline": 5}, {"days_to_deadline": 6}),
    ({"feedback_adjustment": 1.5}, {}),
    ({}, {"feedback_adjustment": -0.5}),
    ({}, {"eligibility_status": "needs_verification"}),
])
def test_protect_more_important_differences(earlier, later):
    ranked = [row(1), row(2, **earlier), row(3, "Beta", **later)]
    assert diversify_companies(ranked) == ranked


def test_every_displaced_job_is_protected_not_just_the_first_repeat():
    ranked = [
        row(1), row(2), row(3, priority_score=68, days_to_deadline=2),
        row(4, "Beta", priority_score=67),
    ]
    assert diversify_companies(ranked) == ranked


def test_do_not_promote_unidentified_employers_or_reorder_skips():
    ranked = [row(1), row(2), row(3, None)]
    assert diversify_companies(ranked) == ranked
    skipped = [
        row(i, company, priority_band="D", priority_score=0, action_label="Skip")
        for i, company in enumerate(["Alpha", "Alpha", "Beta"])
    ]
    assert diversify_companies(skipped) == skipped


def test_leave_later_pages_alone():
    ranked = [row(i, f"Company {i}") for i in range(10)] + [row(10), row(11), row(12, "Beta")]
    assert diversify_companies(ranked) == ranked


def test_shortlist_balances_after_exclusions_and_suppression_before_top_k(monkeypatch):
    jobs = [
        row(1), row(2, title="Intern 1"), row(3, "Beta"), row(4), row(5, "Gamma"),
        row(6, priority_band="D", priority_score=0, action_label="Skip"),
    ]
    monkeypatch.setattr(pipeline, "rank_jobs", lambda profile, jobs: jobs)
    result = pipeline.build_shortlist(
        {}, jobs, applyable_only=True, suppress_similar_results=True, excluded_job_ids={3}, top_k=2,
    )
    assert result.total_jobs_scored == 6
    assert ids(result.visible_jobs) == [1, 5, 4]
    assert ids(result.results) == [1, 5]
