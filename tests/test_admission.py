from datetime import datetime, timezone

import pytest

from src.ingestion.admission import may_be_internship, rejection_reason, valid_job_url


NOW = datetime(2026, 12, 16, 12, tzinfo=timezone.utc)
JOB = {
    "company": "Example",
    "title": "Marketing Intern",
    "job_id": "example_10",
    "source_job_id": "10",
    "description": "Research new markets and present the results to the team.",
    "employment_type": "",
    "source_url": "https://example.org/jobs/10",
}


def rejection(**changes):
    return rejection_reason({**JOB, **changes}, now=NOW)


@pytest.mark.parametrize("title", [
    "2027 Supply Chain Analyst Co-op", "Program Manager Intern", "Product Manager Internship",
    "Business Development Co‑op", "Account Manager Intern", "Intern, Project Management",
    "2027 하계 채용연계형 인턴", "研究開発インターン", "数据分析实习生", "Marketing Praktikum",
    "Stage - Data Analyst", "Estágio em Design", "Becario de Finanzas",
])
def test_accepts_intern_roles_across_functions_and_languages(title):
    assert may_be_internship(title, "Full-Time", "")
    assert rejection(title=title, employment_type="Full-Time") is None


@pytest.mark.parametrize("title", [
    "Intern Program Manager", "Summer Internship Coordinator", "Director, Internship Programs",
    "Co-op Program Lead", "Software Engineer - Intern Conversion", "Internship Talent Pool",
    "Program Manager, Intern Experience", "Manager of Internships", "Campus Recruiter - Interns",
])
def test_excludes_program_staff_and_non_openings_even_with_explicit_labels(title):
    assert rejection(title=title, employment_type="Internship") == "program_staff"


def test_can_use_employment_type_or_an_explicit_offer():
    assert rejection(title="Research Scientist", employment_type="Intern") is None
    assert rejection(title="Research Scientist", description="This is a paid summer internship.") is None
    assert rejection(title="Research Scientist", description="As a machine learning intern, you will…") is None
    assert rejection(description=" ", min_qualifications="Knowledge of SQL") is None


@pytest.mark.parametrize("description", [
    "This is a paid &lt;b&gt;internship&lt;/b&gt;.",
    "This is an int<b>ern</b>ship.",
    "This is an &#105;nternship.",
    "This is a co&nbsp;op.",
])
def test_raw_prefilter_keeps_possible_offers_before_html_parsing(description):
    assert may_be_internship("Analyst", "", description)


@pytest.mark.parametrize(("title", "description"), [
    ("International Affairs", "Focus on internal operations."),
    ("University Recruiter", "Support our summer internship program."),
    ("Director of Recruiting", "During this internship your recruits will learn a lot."),
    ("AI Conversation Specialist", "Previous experience as an intern is desirable."),
    ("Software Engineer", "You will manage and mentor our interns."),
    ("Associate Engineer", "If you are still a college student, please apply to join us as an Intern."),
    ("New Grad", "At least one internship required."),
])
def test_excludes_recruiting_copy_and_past_experience(title, description):
    assert rejection(title=title, description=description) == "not_internship"


def test_rejects_missing_job_and_content():
    for key in ("title", "company", "job_id", "source_job_id"):
        assert rejection(**{key: " "}) == "missing_identity"
    assert rejection(description=None) == "missing_details"
    assert rejection(source_url="", application_url="javascript:void(0)") == "invalid_url"
    assert rejection(application_url="bad") is None
    assert rejection(source_url="", application_url="https://example.org/apply") is None


@pytest.mark.parametrize("url", [
    None, "", "//example.com", "ftp://example.com/job", "https://bad host/job",
    "https://example.com:99999", "https://[broken", "http://name@example.org",
])
def test_invalid_links_are_not_usable_fallbacks(url):
    assert not valid_job_url(url)


@pytest.mark.parametrize("description", [
    "Applications close on October 31, 2026.",
    "Application deadline: 2026-12-15",
    "Apply by Mar 1, 2025",
])
def test_explicit_deadline_overrides_future_term(description):
    assert rejection(title="2027 Intern", description=description) == "expired"


def test_preserves_same_day_and_extended_deadlines_and_ignores_unrelated_dates():
    assert rejection(application_deadline="2026-12-16") is None
    assert rejection(application_deadline="2026-12-16T07:30:00-05:00") is None
    assert rejection(application_deadline="2026-12-16T06:30:00-05:00") == "expired"
    assert rejection(expires_at="2026-12-16T12:00:00Z") == "expired"
    assert rejection(description="Application deadline: 2025-09-04. Apply by 2027-03-01.") is None
    assert rejection(description="Graduate by November 1, 2026. Applications are open.") is None
    assert rejection(description="Applications are closed.") == "closed"


def test_uses_explicit_terms_without_inventing_an_expiration_from_posting_age():
    for title in ("Spring 2026 Intern", "2026 Summer Internship", "Finance Intern (2025)", "Intern 2024/25"):
        assert rejection(title=title) == "past_term"
    for title in ("Winter 2026 Intern", "2026/27 Intern", "Summer 2027 Internship", "2026 Intern",
                  "Class of 2025 Internship", "Summer 2026 or Winter 2027 Intern"):
        assert rejection(title=title, posting_date="2025-01-01") is None
    assert rejection(title="Summer 2026 Intern", location="Sydney, Australia") is None
