"""Regression cases for match quality, evidence and application priority."""

from datetime import datetime, timezone

import pytest

from src.preprocessing.profile_parser import normalize_candidate_profile
from src.ranking.baseline_scorer import score_job
from src.ranking.pipeline import build_shortlist

NOW = datetime(2026, 12, 16, tzinfo=timezone.utc)


def candidate(**changes):
    return normalize_candidate_profile({
        "profile_id": "example", "resume_text": "", "degree_level": "Bachelor's",
        "major": "Computer Science", "preferred_roles": ["Software Engineering Intern"],
        "preferred_locations": [], "grad_date": "2028-05", "sponsorship_need": False,
        "extracted_skills": ["Python", "SQL", "AWS", "Docker"], **changes,
    })


def job(**changes):
    return {
        "job_id": "one", "company": "Example", "title": "Software Engineering Intern",
        "location": "San Francisco, CA", "description": "Build and deploy Python services.",
        "min_qualifications": "Computer science, Python, SQL and Docker",
        "preferred_qualifications": "Python and AWS", "posting_date": "2026-12-11",
        "sponsorship_info": "", "employment_type": "Internship", "source": "manual", **changes,
    }


def score(profile, posting):
    return score_job(profile, posting, now=NOW)


def test_specialist_requirements_outweigh_one_preferred_scripting_language():
    posting = job(title="Package Layout Automation Internship", min_qualifications=(
        "Computer Science. Six months using the SKILL language. Knowledge of EDA design principles."
    ), preferred_qualifications="Python, VBA or Tcl. Cadence or Valor.")
    general = score(candidate(preferred_roles=[]), posting)
    no_python = score(candidate(preferred_roles=[], extracted_skills=["SQL", "Docker", "AWS"]), posting)
    specialist = score(candidate(preferred_roles=[], extracted_skills=["SKILL", "EDA", "Cadence"]), posting)
    assert general["score"] - no_python["score"] <= 10
    assert {"skill", "eda"} <= set(general["required_gaps"])
    assert general["preferred_matches"] == ["python"]
    assert general["action_label"] != "Apply Now"
    assert specialist["score"] > general["score"]
    assert "skill" not in score(candidate(), job(min_qualifications="Strong communication skill."))["required_gaps"]


def test_sparse_preferred_skill_is_never_proof_of_core_qualifications():
    posting = job(title="Industrial Design Intern", min_qualifications="Read engineering blueprints.",
                  preferred_qualifications="Python")
    result = score(candidate(preferred_roles=[]), posting)
    assert result["confidence"] == "low"
    assert "required_skill_score" not in result["component_scores"]
    assert result["action_label"] != "Apply Now"
    assert not any("core qualification" in text for text in result["reasons"])


def test_no_duplicate_credit_for_preferred_repeat():
    a = score(candidate(), job())
    b = score(candidate(), job(preferred_qualifications="AWS"))
    assert a["score"] == b["score"]
    assert a["required_matches"] == ["docker", "python", "sql"]
    assert a["preferred_matches"] == ["aws"]


def test_generic_transferable_skill_does_not_create_a_finance_match():
    p = candidate(major="Finance", preferred_roles=["Financial Analyst Intern"],
                  extracted_skills=["Statistics", "Data Analysis"])
    post = job(title="Growth Marketing Intern", min_qualifications="Statistics, data analysis",
               preferred_qualifications="", description="Measure social media campaigns.")
    assert score(p, post)["action_label"] == "Skip"


def test_related_work_and_actual_project_evidence_count_without_title_identity():
    p = candidate(preferred_roles=["Machine Learning Engineer"], extracted_skills=["Python", "PyTorch"])
    post = job(title="Applied AI Intern", description="Train neural networks and deploy models in PyTorch.",
               min_qualifications="Python, PyTorch", preferred_qualifications="")
    base = score(p, post)
    project = score({**p, "resume_text": "Built and trained neural networks in PyTorch and Python."}, post)
    skills_list = score({**p, "resume_text": "Skills: PyTorch, Python"}, post)
    assert project["component_scores"]["role_score"] > 0
    assert "pytorch" in project["experience_matches"]
    assert project["score"] > base["score"] == skills_list["score"]
    assert "Built and" not in str(project)


@pytest.mark.parametrize("target", ["CA", "California", "San Francisco"])
def test_location_and_urgency_change_priority_only(target):
    match = score(candidate(preferred_locations=[target]), job())
    elsewhere = score(candidate(preferred_locations=["Oregon"]), job())
    soon = score(candidate(preferred_locations=[target]), job(application_deadline="2026-12-18"))
    assert match["location_status"] == "matched"
    assert elsewhere["location_status"] == "mismatch"
    assert match["score"] == elsewhere["score"] == soon["score"]
    assert soon["priority_score"] > match["priority_score"] > elsewhere["priority_score"]


def test_no_open_search_bonus_or_generic_full_score():
    p = candidate(preferred_roles=[], preferred_locations=[], major="Other")
    result = score(p, job(title="Intern", min_qualifications="", preferred_qualifications="", description=""))
    assert result["location_status"] == "open"
    assert result["score"] == 0 and result["confidence"] == "low"
    assert result["action_label"] == "Skip"


def test_feedback_changes_priority_without_moving_match_or_overriding_constraints():
    postings = [job(job_id="seen"), job(), job(job_id="phd", min_qualifications="Must have a PhD. Python, SQL, Docker.")]
    p = candidate()
    before = {x["job_id"]: x for x in build_shortlist(p, postings).results}
    feedback = {"profile_id": "example", "events": [{"job_id": "seen", "feedback_label": "applied"}]}
    after = {x["job_id"]: x for x in build_shortlist(p, postings, feedback_profile=feedback).results}
    assert after["one"]["score"] == before["one"]["score"]
    assert after["one"]["priority_score"] > before["one"]["priority_score"]
    assert after["phd"]["priority_band"] == "D" and after["phd"]["action_label"] == "Skip"
    assert after["phd"]["eligibility_status"] == "blocked"


def test_optional_subheading_and_explicit_requirements_remain_separate():
    post = job(min_qualifications=(
        "Experience using SKILL language\nEDA design principles\nExperience Recommended:\n"
        "Cadence.\nCAM 350.\nRequired skills:\nPython, SQL."
    ), preferred_qualifications="Python and VBA")
    result = score(candidate(), post)
    assert result["required_gaps"] == ["eda", "skill"]
    assert result["preferred_gaps"] == ["cadence", "cam 350", "vba"]
    assert result["required_matches"] == ["python", "sql"]


@pytest.mark.parametrize("requirement", ["MS or PhD Candidate in Computer Science", "M.S./Ph.D. students only"])
def test_joint_graduate_requirement_protects_bachelors_search(requirement):
    post = job(min_qualifications=requirement + "\nPython and SQL")
    assert score(candidate(), post)["eligibility_status"] == "blocked"
    assert score(candidate(degree_level="Master's"), post)["eligibility_status"] == "eligible"
    assert score(candidate(), job(min_qualifications="BS, " + requirement))["eligibility_status"] == "eligible"


def test_open_search_does_not_count_a_language_as_evidence_of_a_major():
    post = job(title="Optics Intern", min_qualifications="Python", preferred_qualifications="")
    result = score(candidate(preferred_roles=[]), post)
    assert result["component_scores"]["major_score"] == 0
    assert result["action_label"] != "Apply Now"


def test_degree_choices_do_not_become_extra_skill_requirements():
    post = job(min_qualifications=(
        "Pursuing a BS, MS, or PhD in computer science, machine learning, or software engineering.\n"
        "Experience with Python and PyTorch.\n"
        "Working understanding of generative modeling and imitation learning."
    ), preferred_qualifications="Reinforcement learning.")
    result = score(candidate(extracted_skills=["Python", "PyTorch", "Machine Learning"]), post)
    assert result["component_scores"]["major_score"] == 1.0
    assert result["required_matches"] == ["python", "pytorch"]
    assert result["required_gaps"] == ["generative modeling", "imitation learning"]
    assert result["preferred_gaps"] == ["reinforcement learning"]
    assert result["action_label"] != "Apply Now"
    inline = job(min_qualifications="A degree in software engineering with experience in Python and SQL.")
    assert score(candidate(), inline)["required_gaps"] == []
    assert score(candidate(), inline)["required_matches"] == ["python", "sql"]


def test_priority_can_promote_a_close_match_with_independent_evidence():
    post = job(min_qualifications="Python, SQL, Docker, Java", preferred_qualifications="VBA, AWS, Tcl",
               location="Berkeley, CA", posting_date="2026-10-30", application_deadline="2026-12-19")
    result = score(candidate(preferred_locations=["California"]), post)
    assert 60 <= result["score"] < 70
    assert result["priority_score"] >= 70
    assert result["action_label"] == "Apply Now"
    assert score(candidate(preferred_locations=["Ohio"]), post)["action_label"] == "Apply Later"
