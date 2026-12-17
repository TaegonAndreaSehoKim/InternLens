"""Behavioral checks with local examples independent of the evaluation panels."""

from datetime import datetime, timezone

import pytest

from src.preprocessing.profile_parser import normalize_candidate_profile
from src.ranking.baseline_scorer import score_job
from src.ranking.pipeline import build_shortlist, snapshot_id
from src.ranking.role_catalog import role_options, role_suggestions
from src.ranking.role_match import classify_work

NOW = datetime(2026, 12, 16, tzinfo=timezone.utc)


def profile(*goals, **extra):
    return normalize_candidate_profile({
        "profile_id": "test", "ranking_version": "v4", "preferred_roles": list(goals),
        "extracted_skills": ["Python", "SQL", "Docker"], **extra,
    })


def posting(key="opening", title="Software Engineering Intern", **extra):
    return {
        "job_id": key, "company": "Devices", "title": title, "employment_type": "Internship",
        "source": "sample", "location": "Remote", "posting_date": "", "description": "",
        "min_qualifications": "Python, SQL, Docker", "preferred_qualifications": "", "sponsorship_info": "",
        **extra,
    }


def test_all_options_recognize_their_own_postings_and_preserve_specific_goals():
    for role in role_options():
        assert role["id"] in classify_work(role["label"], "").primary
    assert role_suggestions(["Software Engineering Intern, iOS"]) == ["iOS Engineering Intern"]
    assert role_suggestions(["Embedded Software Engineering Intern or Software Engineering Intern"]) == [
        "Embedded Software Engineering Intern", "Software Engineering Intern",
    ]
    assert role_suggestions(["AI or ML engineering internships"]) == [
        "AI Engineer Intern", "Machine Learning Engineer Intern",
    ]
    assert role_suggestions(["Software, backend, or platform engineering"]) == [
        "Software Engineering Intern", "Backend Engineering Intern", "Platform Engineering Intern",
    ]
    assert role_suggestions(["Backend and platform engineering internships"]) == [
        "Backend Engineering Intern", "Platform Engineering Intern",
    ]


@pytest.mark.parametrize("target,title,duties", [
    ("data_engineering", "Data Analyst Intern", "Build dashboards using Python and SQL."),
    ("ml", "AI Research Intern", "Research machine learning methods."),
    ("hr", "Human Factors Research Intern", "Design usability studies."),
    ("hr", "Marketing Intern (Early Talent)", "Support social media campaigns."),
    ("civil", "Civil Liberties Intern", "Research policy."),
    ("civil", "Procurement Intern", "Support buying for a civil engineering team."),
    ("qa", "Software Engineering Intern", "Build a web service in Python."),
    ("qa", "Software QA Intern", "Support manufacturing quality and metrology inspection."),
    ("qa", "Hardware Intern", "Write test scripts and test cases for a calibration rig."),
    ("biology", "Materials Research Intern", "Research polymer synthesis and chemistry."),
    ("sales", "Sales and Trading Intern", "Analyze stock portfolios."),
    ("unknown custom field", "Software Engineering Intern", "Build a web app."),
])
def test_shared_skills_cannot_rescue_unrelated_or_ambiguous_work(target, title, duties):
    jobs = [posting(title=title, description=duties)]
    run = build_shortlist(profile(target), jobs, now=NOW)
    assert not run.results and not run.coverage["direct"]
    assert run.scored_jobs[0]["priority_band"] != "A"


@pytest.mark.parametrize("target,title,duties", [
    ("ml", "AI Research Intern", "Develop deep learning models in production."),
    ("ml_research", "Machine Learning Intern", "Conduct research and prototype ranking algorithms."),
    ("analytics_engineering", "BI Analyst Intern", "Support migration and validate dashboards."),
    ("data_engineering", "Data Analyst Intern", "Build tooling for data quality checks."),
    ("qa", "QA Engineering Intern", ""),
    ("qa", "Software Engineering Intern", "Design automated tests and maintain test suites."),
    ("hr", "People Operations Intern", "Support employee onboarding."),
    ("embedded", "Firmware Engineering Intern", "Build device drivers."),
    ("ios", "Mobile Engineering Intern", "Develop iOS applications."),
    ("supply", "Procurement Intern", "Support sourcing."),
    ("frontend", "Front-End Engineering Intern", "Design web interfaces."),
])
def test_direct_titles_and_duty_evidence_are_explained(target, title, duties):
    job = posting(title=title, description=duties)
    row = score_job(profile(target), job, now=NOW)
    assert row["role_relation"] == "direct" and row["matched_role"] == target
    assert any("goal" in r for r in row["reasons"])


def test_same_company_variants_and_disjoint_blocked_hidden_visible_counts():
    jobs = [posting("closed", application_deadline="2026-12-15"), posting("hidden"),
            posting("open"), posting("office", location="Boston"), posting("repeat")]
    result = build_shortlist(profile("software"), jobs, excluded_job_ids={"closed", "hidden"},
                             suppress_similar_results=True, top_k=1, now=NOW)
    assert [j["job_id"] for j in result.visible_jobs] == ["office", "open"]
    assert len(result.results) == 1
    assert result.coverage["direct"] == 5
    assert result.coverage["blocked_direct"] == 1 and result.coverage["hidden_direct"] == 2
    assert result.coverage["snapshot_id"] == snapshot_id(jobs[::-1])
    jobs[1]["description"] = "Changed duties."
    assert result.coverage["snapshot_id"] != snapshot_id(jobs)


def test_exploration_and_scope_limits_survive_feedback():
    jobs = [posting("adjacent"), posting("direct", "Firmware Intern", min_qualifications="Python, SQL, Java"),
            posting("outside", "HR Intern"), posting("saved")]
    feedback = {"profile_id": "test", "events": [{"job_id": "saved", "feedback_label": "applied"}]}
    settings = dict(feedback_profile=feedback, now=NOW)
    explored = build_shortlist(profile(), jobs, **settings)
    assert explored.coverage["mode"] == "explore" and len(explored.results) == 4
    assert all(r["priority_ceiling"] <= 69 for r in explored.results)
    strict = build_shortlist(profile("embedded"), jobs, **settings)
    assert [r["job_id"] for r in strict.results] == ["direct"]
    expanded = build_shortlist(profile("embedded", include_adjacent=True), jobs, **settings)
    assert [r["role_relation"] for r in expanded.results] == ["direct", "adjacent", "adjacent"]
    assert all(r["priority_ceiling"] <= 69 for r in expanded.results)
    assert expanded.results[0]["required_gaps"] == ["java"]


@pytest.mark.parametrize("minimum,field,value", [
    ("PhD required", "degree_level", "Bachelor's"),
    ("J.D. required", "degree_level", "Bachelor's"),
    ("Must be enrolled in law school", "degree_level", "Master's"),
    ("No visa sponsorship", "sponsorship_status", "required"),
    ("Graduating between July 2028 and August 2029", "grad_date", "2027-05"),
])
def test_missing_facts_require_review_and_known_conflicts_block(minimum, field, value):
    job = posting(min_qualifications=minimum + ". Python, SQL, Docker")
    unknown = score_job(profile("software"), job, now=NOW)
    assert unknown["eligibility_status"] == "needs_verification"
    assert unknown["priority_ceiling"] == 69
    conflict = score_job(profile("software", **{field: value}), job, now=NOW)
    assert conflict["eligibility_status"] == "blocked" and conflict["priority_ceiling"] == 0


def test_explicit_approval_needed_for_immediate_priority():
    p = profile("software", sponsorship_status="required")
    row = score_job(p, posting(), now=NOW)
    assert row["verification_issues"] and row["priority_band"] != "A"
    assert any("eligibility" in reason for reason in row["priority_limit_reasons"])
    approved = posting(sponsorship_info="We offer visa sponsorship.")
    assert score_job(p, approved, now=NOW)["priority_band"] == "A"
    assert not score_job(profile("legal", degree_level="JD"), posting(
        title="Legal Intern", min_qualifications="Juris Doctor required"), now=NOW)["blocking_issues"]


@pytest.mark.parametrize("term", ["Fall", "Autumn 2027", "Summer 2028"])
def test_term_mismatch_is_review_until_strict(term):
    job = posting(title=f"Software Engineering Intern ({term} Co-op)")
    prefer = profile("software", target_term="Summer 2027")
    assert score_job(prefer, job, now=NOW)["eligibility_status"] == "needs_verification"
    strict = dict(prefer, strict_term=True)
    assert not build_shortlist(strict, [job], now=NOW).results
    alternative = posting(title="Software Engineering Intern (Spring/Summer 2027)")
    assert score_job(strict, alternative, now=NOW)["eligibility_status"] == "eligible"


def test_feedback_uses_the_same_vocabulary_for_both_postings():
    jobs = [posting("existing", "Software QA Intern", min_qualifications="Test cases"),
            posting("candidate", "QA Engineering Intern", min_qualifications="Test cases")]
    feedback = {"profile_id": "test", "events": [{"job_id": "existing", "feedback_label": "saved"}]}
    run = build_shortlist(profile("qa"), jobs, now=NOW, feedback_profile=feedback)
    candidate = next(j for j in run.results if j["job_id"] == "candidate")
    assert "test cases" in candidate["feedback_explanations"][0]["shared_skill_tokens"]


def test_posting_cache_is_content_keyed_and_never_reuses_a_personal_decision():
    job = posting(sponsorship_info="No sponsorship available.")
    needs = profile("software", sponsorship_status="required")
    exempt = profile("software", sponsorship_status="not_required")
    assert score_job(needs, job, now=NOW)["eligibility_status"] == "blocked"
    assert score_job(exempt, job, now=NOW)["eligibility_status"] == "eligible"
    job["sponsorship_info"] = "We offer visa sponsorship."
    assert score_job(needs, job, now=NOW)["eligibility_status"] == "eligible"
    job["min_qualifications"] = "Python, SQL. PhD required."
    assert score_job(needs, job, now=NOW)["eligibility_status"] == "needs_verification"
    job["application_deadline"] = "2026-12-15"
    assert score_job(exempt, job, now=NOW)["eligibility_status"] == "blocked"


def test_law_degree_is_distinct_from_a_research_doctorate_and_class_year_is_unconfirmed():
    job = posting(title="Legal Intern", description="For first-year law students (Juris Doctorate) enrolled full-time.")
    result = score_job(profile("legal", degree_level="JD"), job, now=NOW)
    assert not result["blocking_issues"]
    assert "Confirm the required year of study" in result["verification_issues"]
    assert score_job(profile("legal", degree_level="Bachelor"), job, now=NOW)["blocking_issues"]
    job["min_qualifications"] = "PhD required."
    assert score_job(profile("legal", degree_level="JD"), job, now=NOW)["blocking_issues"]


def test_unmodeled_year_of_study_prevents_immediate_priority():
    job = posting(min_qualifications="Must complete at least the second year of study. SQL, Python, Docker.")
    assert score_job(profile("software"), job, now=NOW)["priority_ceiling"] == 69


def test_duties_can_follow_a_company_intro_without_crediting_the_intro():
    job = posting(title="Early Talent Intern", description=(
        "About Us\nWe design chips and maintain firmware.\nResponsibilities\n"
        "Support recruitment strategy and track recruiting metrics."
    ))
    assert score_job(profile("hr"), job, now=NOW)["role_relation"] == "direct"
    assert score_job(profile("embedded"), job, now=NOW)["role_relation"] != "direct"
