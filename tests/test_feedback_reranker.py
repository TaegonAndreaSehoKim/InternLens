import pytest

from src.preprocessing.job_parser import load_all_job_postings
from src.ranking.baseline_scorer import rank_jobs
from src.ranking.feedback_reranker import (
    apply_feedback_reranking,
    build_feedback_lookup,
    load_feedback_profile,
    normalize_feedback_profile,
)

JOBS_DIR = "data/sample_jobs"
FEEDBACK_PATH = "data/feedback/sample_feedback.json"


def test_load_feedback_profile_reads_valid_events() -> None:
    # The loader should preserve valid feedback events and normalize labels.
    feedback = load_feedback_profile(FEEDBACK_PATH)

    assert feedback["profile_id"] == "seho_001"
    assert len(feedback["events"]) == 3
    assert feedback["events"][0]["feedback_label"] == "applied"


def test_normalize_feedback_profile_normalizes_inline_payload() -> None:
    # Inline feedback payloads should be normalized the same way as file-based input.
    raw_feedback = {
        "profile_id": " seho_001 ",
        "events": [
            {
                "job_id": " job_002 ",
                "feedback_label": " Applied ",
            },
            {
                "job_id": "job_005",
                "feedback_label": " SAVED ",
            },
        ],
    }

    normalized = normalize_feedback_profile(raw_feedback)

    assert normalized["profile_id"] == "seho_001"
    assert normalized["events"][0]["job_id"] == "job_002"
    assert normalized["events"][0]["feedback_label"] == "applied"
    assert normalized["events"][1]["feedback_label"] == "saved"


def test_build_feedback_lookup_includes_known_jobs_only() -> None:
    # Only jobs present in the current corpus should be used for reranking.
    jobs = load_all_job_postings(JOBS_DIR)
    feedback = load_feedback_profile(FEEDBACK_PATH)

    lookup = build_feedback_lookup(jobs, feedback)

    assert "job_002" in lookup
    assert "job_005" in lookup
    assert "job_004" in lookup


def test_apply_feedback_reranking_adds_adjustment_fields() -> None:
    # Reranking should add feedback-specific fields without dropping any jobs.
    jobs = load_all_job_postings(JOBS_DIR)
    profile = {
        "degree_level": "master's",
        "grad_date": "2027-12",
        "preferred_roles": ["machine learning engineer intern", "applied scientist intern"],
        "preferred_locations": ["california", "remote"],
        "target_industries": ["ai", "tech"],
        "sponsorship_need": True,
        "extracted_skills": ["python", "pytorch", "machine learning", "data analysis"],
        "skill_set": {"python", "pytorch", "machine learning", "data analysis"},
    }
    ranked_jobs = rank_jobs(profile, jobs)
    feedback = load_feedback_profile(FEEDBACK_PATH)

    reranked = apply_feedback_reranking(ranked_jobs, jobs, feedback)

    assert len(reranked) == len(ranked_jobs)
    assert "feedback_adjustment" in reranked[0]
    assert "reranked_score" in reranked[0]
    assert "feedback_explanations" in reranked[0]
    assert isinstance(reranked[0]["feedback_explanations"], list)


def test_apply_feedback_reranking_includes_explanation_keys() -> None:
    # Explanation rows should expose the source feedback and overlap details.
    jobs = load_all_job_postings(JOBS_DIR)
    profile = {
        "degree_level": "master's",
        "grad_date": "2027-12",
        "preferred_roles": ["machine learning engineer intern", "applied scientist intern"],
        "preferred_locations": ["california", "remote"],
        "target_industries": ["ai", "tech"],
        "sponsorship_need": True,
        "extracted_skills": ["python", "pytorch", "machine learning", "data analysis"],
        "skill_set": {"python", "pytorch", "machine learning", "data analysis"},
    }
    ranked_jobs = rank_jobs(profile, jobs)
    feedback = load_feedback_profile(FEEDBACK_PATH)

    reranked = apply_feedback_reranking(ranked_jobs, jobs, feedback)

    jobs_with_explanations = [
        job for job in reranked if job.get("feedback_explanations")
    ]
    assert len(jobs_with_explanations) > 0

    explanation = jobs_with_explanations[0]["feedback_explanations"][0]
    assert "source_job_id" in explanation
    assert "source_job_title" in explanation
    assert "feedback_label" in explanation
    assert "similarity" in explanation
    assert "adjustment" in explanation
    assert "shared_title_tokens" in explanation
    assert "shared_skill_tokens" in explanation


@pytest.mark.parametrize(("label", "base", "expected"), [
    ("applied", 80.0, 89.0),
    ("applied", 99.0, 100.0),
    ("skipped", 2.0, 0.0),
])
def test_feedback_uses_qualification_fields_from_both_raw_jobs_and_respects_scale(label, base, expected):
    jobs = [
        {"job_id": "source", "title": "Research Intern", "min_qualifications": "ML"},
        {"job_id": "target", "title": "Backend Developer Internship", "description": "Machine learning"},
    ]
    ranked = [
        {"job_id": job["job_id"], "title": job["title"], "score": base,
         "action_label": "Apply Later", "blocking_issues": []}
        for job in jobs
    ]
    feedback = {"events": [{"job_id": "source", "feedback_label": label}]}
    results = {row["job_id"]: row for row in apply_feedback_reranking(ranked, jobs, feedback)}
    target = results["target"]
    assert target["reranked_score"] == expected
    assert target["feedback_adjustment"] == expected - base
    assert target["feedback_explanations"][0]["adjustment"] == expected - base
    assert target["feedback_explanations"][0]["shared_skill_tokens"] == ["machine learning"]
    assert target["feedback_explanations"][0]["shared_title_tokens"] == []
    assert results["source"]["feedback_adjustment"] == 0
    assert "feedback_adjustment" not in ranked[0]


def test_unmatched_feedback_preserves_internship_priority_before_score():
    base = {"action_label": "Apply Later", "blocking_issues": []}
    ranked = [
        {**base, "job_id": "explicit", "title": "Platform Intern", "score": 53,
         "component_scores": {"internship_bonus": 1.0}},
        {**base, "job_id": "description", "title": "Platform", "score": 68,
         "component_scores": {"internship_bonus": 0.33}},
    ]
    feedback = {"events": [{"job_id": "expired", "feedback_label": "saved"}]}
    results = apply_feedback_reranking(ranked, [], feedback)
    assert [row["job_id"] for row in results] == ["explicit", "description"]


def test_long_histories_do_not_overwhelm_fit_or_inflate_all_scores_to_100():
    source = {"title": "Backend Engineer Intern", "min_qualifications": "Python"}
    jobs = [{**source, "job_id": str(i)} for i in range(20)]
    feedback = {"events": [{"job_id": job["job_id"], "feedback_label": "applied"} for job in jobs]}
    target = {**source, "job_id": "target", "score": 55, "action_label": "Apply Later", "blocking_issues": []}
    result = apply_feedback_reranking([target], [*jobs, target], feedback)[0]
    assert result["feedback_adjustment"] == 15.0
    assert result["reranked_score"] == 70.0
    assert len(result["feedback_explanations"]) == 3
    assert result["feedback_explanations"][0]["adjustment"] == 0.75
