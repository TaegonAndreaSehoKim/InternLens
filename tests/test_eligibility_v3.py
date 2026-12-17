"""Posting-level regressions for explicit eligibility evidence and missing answers."""

from datetime import datetime, timezone

import pytest

from src.preprocessing.job_requirements import requires_phd, sponsorship_is_unavailable
from src.ranking.eligibility import SPONSORSHIP_UNKNOWN, assess_eligibility


NOW = datetime(2026, 12, 16, tzinfo=timezone.utc)


def assess(minimum="", *, title="", description="", preferred="", **changes):
    profile = {"degree_level": "Master's", "grad_date": "2027-12", **changes}
    posting = {
        "title": title, "description": description, "min_qualifications": minimum,
        "preferred_qualifications": preferred,
    }
    return assess_eligibility(profile, posting, now=NOW)


def test_office_and_previous_internship_do_not_disappear_inside_long_schedule():
    minimum = (
        "This internship will take place from May 24 - August 13 or June 14 - September 3 "
        "(based on your summer schedule) and you will need to be able to work out of our NY office during this time.\n"
        "Previous internship experience."
    )
    blocks, checks = assess(minimum, title="iOS Engineer Intern (Summer 2027)")
    assert not blocks
    assert any("previous internship" in x for x in checks)
    assert any("on-site" in x for x in checks)
    assert any("dates" in x for x in checks)
    assert assess(minimum, prior_internship=False)[0]
    assert not any("previous internship" in x for x in assess(minimum, prior_internship=True)[1])


@pytest.mark.parametrize("text", [
    "Experience through coursework, side projects or prior internships.",
    "Previous internship or research experience.",
    "Prior internship experience in engineering preferred.",
    "Ideally has completed a prior internship.",
    "Experience in previous internships or other multi-person projects.",
    "No previous internship is required.",
    "Prior internship, campus leadership or project experience is a strong asset.",
    "Prior industry internship, co-op, or relevant project experience.",
])
def test_alternative_or_optional_previous_experience_is_not_a_requirement(text):
    assert assess(text, prior_internship=False) == ([], [])


def test_description_alone_does_not_turn_a_preference_into_a_requirement():
    text = "Previous internship experience."
    assert assess(description=text, preferred=text, prior_internship=False) == ([], [])
    assert assess(description="You must have completed at least one prior internship.", prior_internship=False)[0]


def test_clearance_timing_is_not_evidence_of_a_prior_internship():
    text = "Active US security clearance, or eligibility to obtain a US security clearance prior to start of internship."
    blocks, checks = assess(text, prior_internship=False)
    assert not blocks
    assert any("clearance" in c for c in checks)


@pytest.mark.parametrize("text", [
    "Intent to return to the degree-program after the completion of the internship/co-op.",
    "Returning to the program after the internship.",
    "Must have at least 1 academic quarter/semester remaining.",
    "Must return to studies after your internship.",
])
def test_return_to_academic_program_needs_separate_verification(text):
    blocks, checks = assess(text)
    assert not blocks and any("school" in c for c in checks)
    assert assess("Previous interns have returned to work full-time.") == ([], [])


def test_clearance_and_citizenship_stay_visible_even_with_work_authorization():
    blocks, checks = assess(
        "US Citizenship required and ability to obtain a US Security Clearance.",
        authorized_countries=["USA"],
    )
    assert not blocks
    assert any("citizenship" in c and "clearance" in c for c in checks)
    assert assess("U.S. Person status is required for this role.", authorized_countries=["US"])[1]
    assert assess("US Citizenship or Green Card", authorized_countries=["US"])[1]


def test_work_authorization_is_separate_from_citizenship_and_visa_policy():
    requirement = "Must be legally authorized to work in the United States."
    assert assess(requirement, authorized_countries=["U.S.A."]) == ([], [])
    assert assess(requirement, authorized_countries=["Canada"])[1]
    assert not assess(requirement, authorized_countries=["Canada"])[0]
    assert assess(requirement, authorized_countries=["US"], sponsorship_need=True) == ([], [SPONSORSHIP_UNKNOWN])
    assert assess("Must have and maintain US work authorization.", authorized_countries=["United States"]) == ([], [])
    assert assess("Must have the right to work in the United Kingdom.", authorized_countries=["GB"]) == ([], [])
    assert assess("Must have work authorization for France.", authorized_countries=["France"]) == ([], [])
    assert assess("Work authorization required.", authorized_countries=["US"])[1]
    assert assess("Must live in the United States.", authorized_countries=["US"])[1]
    assert assess("We prohibit discrimination based on citizenship status.") == ([], [])


def test_destination_specific_visa_permits_and_prior_domain_internship():
    blocks, checks = assess(
        "Previous Computer Science/Software Engineering internship experience",
        description="Residency and employment in Qatar requires certain permissions (visa and permits) "
                    "issued by the Qatari authorities.",
        authorized_countries=["Qatar"],
    )
    assert not blocks
    assert any("visa" in c for c in checks)
    assert any("previous internship" in c for c in checks)


@pytest.mark.parametrize("text", [
    "Working towards a MS degree in Computer Science.",
    "Pursuit of a Master's degree in Computer Science.",
    "Currently enrolled in a PhD or MS program.",
    "Pursuing an M.S. or Ph.D.",
])
def test_explicit_graduate_enrollment_rules(text):
    assert assess(text, degree_level="Bachelor's")[0]
    assert not assess(text)[0]
    assert not requires_phd({"min_qualifications": text})


def test_degrees_with_equal_alternatives_and_exclusive_mba():
    for text in ("BS, MS, PhD candidates", "Pursuing a BA, MS or PhD.", "Pursuing a B.S./M.S./Ph.D."):
        assert not assess(text, degree_level="Bachelor's")[0]
        assert not requires_phd({"min_qualifications": text})
    assert not requires_phd({"min_qualifications": "PhD or equivalent professional experience"})
    assert assess("MBA students only.", degree_level="Bachelor's")[0]
    assert assess("MBA students only.", degree_level="Master's")[1]
    assert assess("Currently enrolled in an MBA program focused on finance.", degree_level="MS")[0]
    assert not assess("Currently pursuing an MBA.", degree_level="MBA")[0]
    assert not assess("Currently pursuing an MBA or master's degree.", degree_level="MS")[0]
    assert assess("MBA preferred.", degree_level="Bachelor's") == ([], [])


def test_internship_term_is_not_the_graduation_window_or_application_deadline():
    summer = {"target_term": "Summer 2027"}
    assert assess(title="Software Engineering Intern (Winter 2027)", **summer)[0]
    assert assess("Available for a Spring 2027 internship.", **summer)[0]
    assert assess("Work period: Spring 2027", **summer)[0]
    assert not assess(title="2027 Summer Intern", **summer)[0]
    assert not assess(title="Engineering Intern, Spring/Summer 2027", **summer)[0]
    assert not assess("Must graduate between Fall 2027 and Spring 2028.", **summer)[0]
    assert not assess(description="Apply by Spring 2027. Our Fall 2026 interns shipped tools.", **summer)[0]
    assert not assess(title="Intern, Summer 2027", target_term="")[0]


@pytest.mark.parametrize(("text", "too_short", "enough"), [
    ("Ability to complete a 16–24 week internship.", 12, 16),
    ("Must be available for at least 12 weeks.", 11, 12),
    ("Available for a full six-month term.", 14, 27),
    ("12 or 16-week co-ops", 11, 12),
    ("12-week paid internship", 8, 12),
])
def test_duration_checks_use_minimum_and_confirmed_availability(text, too_short, enough):
    assert assess(text)[1]
    assert assess(text, available_weeks=too_short)[0]
    assert assess(text, available_weeks=enough) == ([], [])


def test_optional_duration_and_benefits_do_not_trigger_availability_blockers():
    for item in (
        "Paid parental leave is available for 16 weeks.",
        "Interns can attend an optional 12-week class.",
        "Internship of up to 16 weeks.",
        "Looking back over the last six months of work.",
        "Candidates may attend interviews in our office.",
    ):
        assert not assess(item, available_weeks=8)[0]
    assert not assess("Available for 3 months.", available_weeks=12)[0]
    assert assess("Available for 3 months.", available_weeks=12)[1]
    assert assess("This position requires 3 days in-office per week.")[1]
    assert assess("Internship with the option for preferably a 4 to 8-month commitment.", available_weeks=12) == ([], [])
    assert assess("The role will require the incumbent to sit and stand at a desk, communicate in person and by phone.") == ([], [])


def test_sponsorship_negation_retains_wrapped_visa_phrases():
    assert sponsorship_is_unavailable({"description": "Must work without requiring current or future visa sponsorship."})
    assert not sponsorship_is_unavailable({"description": "Applicants with or without visa sponsorship are welcome."})


@pytest.mark.parametrize("wording", [
    "Come join us for a year.",
    "This is a year-long internship.",
    "One-year placement in our network team.",
    "Our co-op lasts one year.",
    "Industrial Placement 2027 (12-months)",
])
def test_year_long_placement_requires_confirmation_or_known_availability(wording):
    summer = {"target_term": "Summer 2027"}
    blocks, checks = assess(description=wording, **summer)
    assert not blocks and any("availability" in issue for issue in checks)
    assert assess(description=wording, available_weeks=12, **summer)[0]
    assert assess(description=wording, available_weeks=52, **summer) == ([], [])


@pytest.mark.parametrize("wording", [
    "Join us for a year-end celebration.",
    "Prior internship with at least one year of experience.",
    "Our last intern worked for a year.",
    "This 12-week internship can optionally extend to a year.",
    "Choose a 12-week internship or a one-year placement.",
    "Applicants must have graduated within 12 months of the internship.",
])
def test_annual_events_experience_and_shorter_options_do_not_extend_the_minimum(wording):
    assert assess(description=wording, prior_internship=True, available_weeks=12) == ([], [])
