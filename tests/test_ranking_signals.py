from datetime import datetime, timezone

import pytest

from src.ranking.baseline_scorer import rank_jobs, score_job


PROFILE = {
    "degree_level": "Bachelor's",
    "grad_date": "",
    "major": "other",
    "preferred_roles": [],
    "preferred_locations": [],
    "sponsorship_need": False,
    "skill_set": set(),
}


def posting(**changes):
    return {
        "job_id": "example",
        "company": "Example",
        "title": "Platform Intern",
        "location": "Austin, TX",
        "description": "",
        "min_qualifications": "",
        "preferred_qualifications": "",
        "posting_date": "",
        "employment_type": "Internship",
        "sponsorship_info": "",
        **changes,
    }


def test_boilerplate_and_embedded_substrings_do_not_create_skill_matches():
    profile = {**PROFILE, "skill_set": {"aws", "ml", "llm", "cv", "java", "sql"}}
    job = posting(min_qualifications=(
        "Send your CV and proof of enrollment. Follow applicable laws. "
        "Work with HTML, JavaScript, PostgreSQL and NoSQL. Attend ICCV."
    ))
    result = score_job(profile, job)
    assert result["matched_skills"] == []
    assert result["skill_gaps"] == ["html", "javascript", "postgresql"]
    assert result["action_label"] == "Skip"


def test_compound_aliases_and_punctuation_have_one_canonical_match_per_skill():
    profile = {**PROFILE, "skill_set": {"ML", "PyTorch", "C#", "C++", "Recommender Systems", "LLM"}}
    job = posting(
        min_qualifications="Machine-learning, PyTorch Lightning / Torch, C++ and C#.",
        preferred_qualifications="Large language models (LLMs) and RecSys.",
    )
    result = score_job(profile, job)
    assert result["matched_skills"] == [
        "c#", "c++", "machine learning", "pytorch", "llm", "recommendation systems",
    ]
    assert result["component_scores"]["skill_score"] == 1.0
    assert result["component_scores"]["qualification_coverage_score"] == 1.0
    assert result["skill_gaps"] == []


@pytest.mark.parametrize(("role", "title"), [
    ("Software Engineering Intern", "2027 Software Engineer, Internship"),
    ("Machine Learning Engineer Intern", "Summer Intern, AI/ML Engineer"),
    ("Frontend Engineering Intern", "Front-end Developer (Co-op)"),
    ("Data Science Intern", "Data Scientist, Intern"),
    ("Product Manager Intern", "Product Manager Intern"),
])
def test_direct_role_match_handles_ats_separators_and_explicit_target_roles(role, title):
    result = score_job({**PROFILE, "preferred_roles": [role]}, posting(title=title))
    assert result["component_scores"]["role_score"] == 1.0
    assert result["action_label"] != "Skip"


def test_shared_engineering_token_is_not_evidence_of_software_specialization():
    profile = {**PROFILE, "major": "Computer Science", "preferred_roles": ["Software Engineering Intern"]}
    result = score_job(profile, posting(title="Mechanical Engineering Intern"))
    assert result["component_scores"]["role_score"] == 0.0
    assert result["component_scores"]["major_score"] == 0.0
    assert result["action_label"] == "Skip"


def test_sparse_supply_chain_role_does_not_inherit_ai_fallback_from_chain():
    profile = {**PROFILE, "skill_set": {"python"}}
    result = score_job(profile, posting(title="Supply Chain Intern", description="Our product uses Python."))
    assert result["matched_skills"] == []
    assert result["action_label"] == "Skip"


def test_business_only_search_does_not_promote_engineers_from_generic_description_mentions():
    profile = {
        **PROFILE, "major": "Marketing", "preferred_roles": ["Marketing Intern"],
        "skill_set": {"statistics"},
    }
    job = posting(title="Software Engineer Intern", description="Statistics library. Career growth and benefits.")
    result = score_job(profile, job)
    assert result["component_scores"]["major_score"] == 0.0
    assert result["action_label"] == "Skip"
    assert result["blocking_issues"] == []
    assert "outside" in result["reasons"][0]

    mixed = {**profile, "preferred_roles": ["Marketing Intern", "Software Engineering Intern"]}
    assert score_job(mixed, job)["action_label"] != "Skip"


def test_secondary_major_can_support_business_roles_without_target_industry():
    profile = {**PROFILE, "major": "Computer Science", "majors": ["Computer Science", "Marketing"]}
    result = score_job(profile, posting(title="Digital Marketing Intern"))
    assert result["action_label"] != "Skip"


@pytest.mark.parametrize(("preference", "status", "expected"), [
    ("Hybrid", "hybrid", 1.0),
    ("On-site", "onsite", 1.0),
    ("Remote", "hybrid", 0.0),
    ("US", "onsite", 0.0),  # Austin contains "us".
    ("Austin", "onsite", 1.0),
])
def test_mode_and_geographic_preferences_use_distinct_signals(preference, status, expected):
    profile = {**PROFILE, "preferred_locations": [preference]}
    result = score_job(profile, posting(remote_status=status))
    assert result["component_scores"]["location_score"] == expected


def test_small_freshness_bonus_cannot_override_a_stronger_match_in_same_action_tier():
    profile = {**PROFILE, "skill_set": {"python"}, "preferred_roles": ["Platform Intern"]}
    older = posting(job_id="older", posting_date="2025-01-01", min_qualifications="Python, SQL, AWS")
    newer = posting(job_id="newer", posting_date="2026-06-01", min_qualifications="AWS")
    ranked = rank_jobs(profile, [newer, older], now=datetime(2026, 6, 2, tzinfo=timezone.utc))
    assert ranked[0]["action_label"] == ranked[1]["action_label"] == "Apply Later"
    assert ranked[0]["score"] > ranked[1]["score"]
    assert ranked[0]["job_id"] == "older"
