"""Behavioral checks independent of the private resume files and live snapshot."""

from datetime import datetime, timezone

import pytest

from src.preprocessing.profile_parser import normalize_candidate_profile
from src.ranking.baseline_scorer import score_job

NOW = datetime(2026, 12, 16, tzinfo=timezone.utc)


def candidate(**kwargs):
    return normalize_candidate_profile({
        "profile_id": "test", "degree_level": "Master's", "major": "Computer Science",
        "grad_date": "2027-12", "sponsorship_need": False, "resume_text": "",
        "preferred_roles": ["Backend Engineering Intern", "Software Engineering Intern"],
        "preferred_locations": [], "extracted_skills": ["Python", "SQL", "Docker", "React", "AWS"],
        **kwargs,
    })


def job(**kwargs):
    return {
        "job_id": "test", "title": "Backend Engineering Intern", "employment_type": "Internship",
        "company": "Example", "location": "Remote", "description": "Build backend services.",
        "min_qualifications": "Python, SQL, Docker", "preferred_qualifications": "AWS",
        "posting_date": "2026-12-12", "sponsorship_info": "", **kwargs,
    }


def score(p, j):
    return score_job(p, j, now=NOW)


@pytest.mark.parametrize("title", [
    "Software Engineering Intern, iOS", "Android Developer Internship", "Front End Software Engineer Co-op",
])
def test_specific_target_cannot_be_overridden_by_umbrella_title_or_generic_skills(title):
    p = candidate(resume_text="Built and deployed a Python React app with SQL and Docker.")
    specialized = score(p, job(title=title))
    wanted = score(p, job())
    assert specialized["score"] < wanted["score"] - 15
    assert specialized["action_label"] != "Apply Now"
    assert specialized["eligibility_status"] == "eligible"
    assert specialized["role_family"] != wanted["role_family"]
    assert specialized["semantic_similarity"] < wanted["semantic_similarity"]


def test_concept_embedding_links_related_duties_without_exact_title_or_skill_overlap():
    p = candidate(preferred_roles=["Backend developer"])
    strong = score(p, job(title="Engineering Intern", description="Develop microservices and REST endpoints for authentication."))
    weak = score(p, job(title="Engineering Intern", description="Design laser optics and silicon photonics."))
    assert strong["semantic_similarity"] > weak["semantic_similarity"] + 0.4
    assert strong["score"] > weak["score"]


def test_project_signals_are_local_monotone_and_private():
    p = candidate()
    def with_project(skills):
        return score(candidate(projects=[{"title": "Analytics service", "text": "Built a confidential pipeline.",
                                          "skills": skills}]), job())
    sparse = with_project(["Python"])
    rich = with_project(["Python", "SQL", "Docker"])
    assert score(p, job())["score"] < sparse["score"] < rich["score"]
    assert rich["project_evidence"][0]["title"] == "Analytics service"
    assert "confidential" not in str(rich)
    unrelated = score(candidate(projects=[{"title": "Circuit", "text": "Built a circuit board.", "skills": ["EDA"]}]), job())
    assert unrelated["score"] == score(p, job())["score"]
    assert unrelated["project_evidence"] == []


def test_qualification_options_only_need_one_match_and_never_hide_mandatory_gaps():
    p = candidate()
    result = score(p, job(min_qualifications="Python or Java. SQL. Kubernetes."))
    assert result["required_skill_groups"] == [["java", "python"]]
    assert result["required_matches"] == ["python", "sql"]
    assert result["required_gaps"] == ["kubernetes"]
    assert result["component_scores"]["required_skill_score"] == pytest.approx(2 / 3, abs=0.0001)
    alternate = score(p, job(min_qualifications="Experience in one of Java, Python, or Go.\nSQL and Docker"))
    assert alternate["component_scores"]["required_skill_score"] == 1
    missing = score(candidate(extracted_skills=["SQL"]), job(min_qualifications="Java or Python. SQL."))
    assert missing["required_gaps"] == []
    assert missing["component_scores"]["required_skill_score"] == 0.5
    assert missing["action_label"] != "Apply Now"


def test_industries_do_not_override_specialization():
    p = candidate(target_industries=["Education"])
    assert score(p, job(title="Marketing Intern"))["action_label"] == "Skip"


def test_mechanical_product_design_is_distinct_from_digital_product_design():
    physical = job(title="Product Design Engineer Intern", description="Design mechanical enclosures using CAD and tooling.",
                   min_qualifications="Mechanical engineering, SolidWorks, GD&T", preferred_qualifications="")
    mech = candidate(major="Mechanical Engineering", preferred_roles=["Mechanical Engineer Intern"],
                     extracted_skills=["SolidWorks", "GD&T"])
    digital = candidate(major="Product Design", preferred_roles=["Product Design Intern"])
    assert score(mech, physical)["role_family"] == "Mechanical engineering"
    assert score(mech, physical)["score"] > score(digital, physical)["score"] + 25
    assert score(digital, physical)["action_label"] == "Skip"


def test_explicit_alternatives_cannot_swallow_a_separate_requirement():
    result = score(candidate(extracted_skills=["Python", "Java"]),
                   job(min_qualifications="Either Python or Java and SQL."))
    assert result["required_skill_groups"] == [["java", "python"]]
    assert result["required_gaps"] == ["sql"]
    assert result["component_scores"]["required_skill_score"] == .5


def test_long_total_tenure_does_not_prove_specialized_experience():
    result = score(candidate(years_of_experience=8),
                   job(min_qualifications="At least 2 years of experience in embedded systems. Python and SQL."))
    assert result["eligibility_status"] == "needs_verification"
    assert any("relevant experience" in item for item in result["verification_issues"])


def test_project_metrics_are_attributed_without_revealing_private_values():
    entry = {"title": "Search", "skills": ["SQL"], "text": "Reduced query latency by 37%."}
    result = score(candidate(projects=[entry]), job())
    assert result["project_evidence"][0]["outcomes"] == ["Performance"]
    assert "37%" not in str(result)
    entry["text"] = "Wrote tests for release 2027."
    assert not score(candidate(projects=[entry]), job())["project_evidence"][0]["outcomes"]
