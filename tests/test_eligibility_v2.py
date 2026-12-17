from datetime import datetime, timezone

import pytest

from src.ranking.eligibility import SPONSORSHIP_UNKNOWN, application_deadline, assess_eligibility


NOW = datetime(2026, 12, 16, 12, tzinfo=timezone.utc)
PROFILE = {"degree_level": "Bachelor's", "grad_date": "2028-05", "sponsorship_need": False}


def assess(text="", *, profile=PROFILE, **job):
    return assess_eligibility(profile, {"description": text, **job}, now=NOW)


@pytest.mark.parametrize("year", [2027, 2028, 2030])
def test_only_graduation_years_can_satisfy_a_graduation_rule(year):
    blocks, _ = assess(
        "Applications open in 2028. Applicants must graduate in 2029.",
        title="Software Intern, Summer 2027",
        profile={**PROFILE, "grad_date": f"{year}-05"},
    )
    assert len(blocks) == 1 and "Graduation timing" in blocks[0] and "2029" in blocks[0]


@pytest.mark.parametrize(("requirement", "inside", "outside"), [
    ("Expected graduation date between December 2027 and August 2028.", "2027-12", "2028-09"),
    ("Must graduate between Fall 2027 and Summer 2028.", "2028-05", "2027-01"),
    ("Graduating December 2027 or later", "2029-12", "2027-11"),
    ("Graduating by June 2028", "2028-06", "2028-07"),
    ("May graduate in 2027 or 2029", "2029-12", "2028-12"),
    ("Expected graduation date: 2027-09 to 2028-05", "2028-05", "2027-08"),
    ("A junior (graduating 2029) or senior (graduating 2028)", "2029-12", "2027-05"),
    ("Class of 2028", "2028-01", "2027-12"),
    ("Applicants must graduate after May 2027", "2027-06", "2027-05"),
    ("Must graduate before June 2028", "2028-05", "2028-06"),
    ("Must graduate on or before June 2028", "2028-06", "2028-07"),
    ("Graduating on or after June 2028", "2028-06", "2028-05"),
])
def test_graduation_windows(requirement, inside, outside):
    assert assess(requirement, profile={**PROFILE, "grad_date": inside}) == ([], [])
    assert assess(requirement, profile={**PROFILE, "grad_date": outside})[0]


def test_graduation_does_not_guess_missing_month_or_confuse_other_years():
    blocks, checks = assess("Must graduate before Summer 2028.")
    assert not blocks and checks  # May can straddle the summer term boundary.
    for date in ("", "2028", "invalid"):
        blocks, checks = assess("Must graduate by June 2028.", profile={**PROFILE, "grad_date": date})
        assert not blocks and checks
    for sentence in [
        "Graduate research internship starts 2025. We launched our program in 1995.",
        "Graduating in 2029 preferred.",
        "Recent graduates welcome. Apply in 2026.",
        "Work with our graduate students on the 2026 cohort.",
    ]:
        assert assess(sentence) == ([], [])


def test_required_degree_allows_alternatives_and_separates_preferences():
    assert assess("Applicants must be pursuing a Master's or PhD degree.")[0]
    assert not assess("Pursuing a Bachelor's or Master's degree.")[0]
    assert not assess("A master’s degree preferred.")[0]
    assert not assess("Our team includes Master's students.")[0]
    assert not assess("Master's degree or equivalent experience required.")[0]
    assert not assess("Pursuing a master's degree", preferred_qualifications="Pursuing a master's degree")[0]
    assert assess(min_qualifications="Bachelor's degree required.", profile={**PROFILE, "degree_level": "Associate"})[0]
    assert not assess(min_qualifications="Bachelor's degree required.", profile={**PROFILE, "degree_level": "Master's"})[0]
    assert assess("Must be enrolled in an M.S. program.")[0]
    assert assess("Undergraduates only.", profile={**PROFILE, "degree_level": "Master's"})[0]
    assert assess("Undergraduates only.") == ([], [])


def test_posting_requirements_missing_from_profile_are_checks():
    blocks, issues = assess(
        "Must return to school after the internship. A minimum GPA of 3.0 is required.\n"
        "Must be a U.S. person. Must be available for 12 weeks on-site."
    )
    assert not blocks
    for term in ("school", "GPA", "authorization", "12 weeks", "on-site"):
        assert any(term in wording for wording in issues)


@pytest.mark.parametrize("text", [
    "Must be authorized to work in Canada.", "Must have and maintain US work authorization.",
    "This role requires US citizenship.", "Must be able to obtain a security clearance.",
])
def test_work_status_is_never_inferred_from_sponsorship(text):
    blocks, checks = assess(text)
    assert not blocks and checks


def test_campus_perks_and_interviews_do_not_imply_on_site_availability():
    assert assess("Our amenities include an onsite gym. You may attend an in-person interview.") == ([], [])
    assert assess("Employment benefits include 12 weeks of paid leave.") == ([], [])


def test_sponsorship_unknown_only_when_needed_and_unspecified():
    needs = {**PROFILE, "sponsorship_need": True}
    assert assess(profile=needs) == ([], [SPONSORSHIP_UNKNOWN])
    assert assess(profile=needs, sponsorship_info="Sponsorship available") == ([], [])
    assert assess("No visa sponsorship.", profile=needs) == ([], [])  # Handled by base blocker.
    assert assess("Visa sponsorship may be available.", profile=needs)[1] == [SPONSORSHIP_UNKNOWN]
    assert assess("We may offer visa sponsorship.", profile=needs)[1] == [SPONSORSHIP_UNKNOWN]
    assert assess("We do not discriminate based on citizenship. No GPA required.") == ([], [])


def test_experience_distinguishes_clear_mismatches_and_unknown_detail():
    job = {"min_qualifications": "At least 2 years of experience required."}
    assert assess(profile={**PROFILE, "years_of_experience": 1}, **job)[0]
    assert assess(profile={**PROFILE, "years_of_experience": 2}, **job) == ([], [])
    assert assess(profile={**PROFILE, "years_of_experience": 0}, **job)[1]
    assert assess(min_qualifications="Minimum of 6 months of experience using SKILL language")[1]
    assert assess("A minimum GPA of 3.3 and 2 years of experience preferred.") == ([], [])
    assert assess(min_qualifications="0–3 years of experience") == ([], [])


def test_deadline_is_distinct_from_snapshot_expiry_and_date_includes_last_day():
    assert application_deadline({"expires_at": "2026-12-12T11:00:00Z"}) is None
    today = {"application_deadline": "2026-12-16"}
    assert application_deadline(today) == datetime(2026, 12, 17, tzinfo=timezone.utc)
    assert assess(**today) == ([], [])
    assert assess(application_deadline="2026-12-16T07:00:00-05:00")[0]
    assert assess("Applications close on December 15, 2026.")[0]
    assert not assess("Apply by Nov 5, 2026. Application deadline extended to January 4, 2027.")[0]
    assert not assess("Internship begins July 2027.", valid_through="invalid")[0]


def test_cached_checks_and_standalone_assessment_agree():
    job = {"description": "Apply by Dec 15, 2026. No sponsorship."}
    profile = {**PROFILE, "sponsorship_need": True}
    cached = assess_eligibility(
        profile, job, now=NOW, deadline=application_deadline(job), sponsorship_unavailable=True,
    )
    assert cached == assess_eligibility(profile, job, now=NOW)
    assert cached == (["The application deadline has passed"], [])


def test_shared_ranker_separates_a_graduation_blocker_from_questions_and_match_score():
    from src.preprocessing.profile_parser import normalize_candidate_profile
    from src.ranking.baseline_scorer import score_job

    profile = normalize_candidate_profile({
        **PROFILE, "profile_id": "example", "major": "Computer Science",
        "resume_text": "", "preferred_locations": [], "preferred_roles": ["Software Engineering Intern"],
        "extracted_skills": ["Python", "SQL", "AWS"],
    })
    posting = {
        "job_id": "software", "company": "Example", "title": "Software Engineering Intern (Summer 2027)",
        "description": "Applicants must graduate in 2029. Must return to school after the internship.",
        "min_qualifications": "Python, SQL and AWS.", "preferred_qualifications": "",
        "location": "Remote", "employment_type": "Internship", "posting_date": "2026-12-10",
        "sponsorship_info": "",
    }
    blocked = score_job(profile, posting, now=NOW)
    pending = score_job({**profile, "grad_date": "2029-05"}, posting, now=NOW)
    assert blocked["score"] == pending["score"]
    assert blocked["eligibility_status"] == "blocked"
    assert blocked["priority_score"] == 0 and blocked["action_label"] == "Skip"
    assert pending["eligibility_status"] == "needs_verification"
    assert not pending["blocking_issues"] and pending["verification_issues"]
