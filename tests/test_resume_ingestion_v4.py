"""Regression checks for opt-in V4 extraction, using fictional documents only."""
import json
from io import BytesIO
from pathlib import Path

import pytest
from docx import Document

from src.preprocessing.resume_parser import parse_resume_file, parse_resume_text
from src.ranking.signals import (
    V4_SKILLS, canonical_skill_v4, extract_skills_v4, skill_label_v4,
)

_FIXTURES = Path(__file__).parent / "fixtures"


def _cases(panel):
    return json.loads((_FIXTURES / "general_resumes" / f"{panel}.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", _cases("tech") + _cases("other"), ids=lambda case: case["id"])
def test_explicit_goals_credentials_and_listed_skills(case):
    result = parse_resume_text(case["text"], version="v4")
    roles = [case["role"]] if case["explicit_role"] else []
    assert result["preferred_roles"] == roles
    assert result["degree_level"] == case["degree"]
    assert result["major"] == case["major"]
    assert result["grad_date"] == case["graduation"]
    assert result["sponsorship_status"] == {True: "required", False: "not_required", None: "unknown"}[case["sponsorship"]]
    found = set(map(canonical_skill_v4, result["extracted_skills"]))
    assert found.issuperset(map(canonical_skill_v4, case["skills"]))


def test_previous_panel_retains_skills_and_targets():
    panel = _FIXTURES / "resume_audit"
    for name, reference in json.loads((panel / "profiles.json").read_text(encoding="utf-8")).items():
        result = parse_resume_text((panel / f"{name}.txt").read_text(encoding="utf-8"), version="v4")
        assert set(result["preferred_roles"]) == set(reference["preferred_roles"]), name
        found = set(map(canonical_skill_v4, result["extracted_skills"]))
        assert found.issuperset(map(canonical_skill_v4, reference["extracted_skills"])), name


def test_picker_labels_and_explicit_aliases_round_trip():
    for skill in V4_SKILLS:
        label = skill_label_v4(skill)
        assert canonical_skill_v4(label) == skill
        assert extract_skills_v4(label, skill_list=True) == {skill}
    for name, expected in (("JS", "javascript"), ("pivot tables", "pivottables"),
                           ("Postgres", "postgresql"), ("Vue.js", "vue"), ("GCP", "google cloud")):
        assert canonical_skill_v4(name) == expected
        assert extract_skills_v4(name) == {expected}
    assert extract_skills_v4("Go the extra mile with Python. Help teams excel in their work.") == {"python"}
    assert extract_skills_v4("cadence of operations, R&D, C-level, go-to-market") == {"go-to-market"}
    assert extract_skills_v4("ML, CV, C++, C#, JS, React Native") == {
        "machine learning", "c++", "c#", "javascript", "react native",
    }


def test_goals_are_distinct_from_past_work_degrees_and_skills():
    raw = ("Seeking an Embedded Software Engineering Intern role for Summer 2027.\n"
           "Experience\nData Analyst Intern\nBuilt dashboards using SQL.")
    result = parse_resume_text(raw, version="v4")
    assert result["preferred_roles"] == ["Embedded Software Engineering Intern"]
    assert result["target_term"] == "Summer 2027"
    assert result["extracted_skills"] == ["SQL"]
    assert parse_resume_text(raw.split("\n", 1)[1], version="v4")["preferred_roles"] == []
    assert parse_resume_text(raw) == parse_resume_text(raw, version="v3")
    assert parse_resume_text(raw)["resume_text"] == raw


def test_projects_retain_their_own_tools_and_wrapping_does_not_change_boundaries():
    raw = ("Core Competencies\nGoogle\nCloud, SQL\nRelated Coursework: Market Research\n"
           "WORK EXPERIENCE\nIntern | 2024\n• Created charts using Power\nBI.\n• Used SQL to audit statements.\n"
           "Assistant | 2025\n• Processed payroll with Excel.")
    result = parse_resume_text(raw, version="v4")
    flat = parse_resume_text(raw.replace("Power\nBI", "Power BI").replace("\n•", " •"), version="v4")
    assert result["projects"] == flat["projects"]
    assert [p["skills"] for p in result["projects"]] == [["power bi", "sql"], ["excel", "payroll"]]
    skills = {s["value"]: s for s in result["suggestions"]["extracted_skills"]}
    assert skills["SQL"]["confidence"] == "high"
    assert skills["Power BI"]["confidence"] == "medium"
    assert skills["Market Research"]["confidence"] == "low"
    assert "lines 2–3" in skills["Google Cloud"]["evidence"][0]


def test_in_memory_word_table_preserves_degree_record_and_section_order():
    document = Document()
    document.add_paragraph("Education")
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Bachelor of Science in Computer Science"
    table.cell(0, 1).text = "May 2024"
    table.cell(1, 0).text = "J.D."
    table.cell(1, 1).text = "Expected 06/2028"
    document.add_paragraph("Skills: Westlaw")
    data = BytesIO()
    document.save(data)
    result = parse_resume_file("sample.docx", data.getvalue(), version="v4")
    assert (result["degree_level"], result["major"], result["grad_date"]) == ("JD", "Law", "2028-06")
    assert result["extracted_skills"] == ["Westlaw"]


@pytest.mark.parametrize("dates", ["08/2022 – Present", "Expected 2028", "September 2022 to 2027"])
def test_missing_graduation_month_remains_unknown(dates):
    raw = f"Education\nB.S. in Economics {dates}\nExperience\nResearcher | May 2025"
    assert parse_resume_text(raw, version="v4")["grad_date"] == ""


@pytest.mark.parametrize(("statement", "expected"), [
    ("Eligible for OPT", "unknown"),
    ("Sponsorship: No", "not_required"),
    ("I don't need visa sponsorship.", "not_required"),
    ("No sponsorship required now, but I will need employer sponsorship later.", "required"),
])
def test_three_way_sponsorship_does_not_overwrite_missing_status(statement, expected):
    result = parse_resume_text(statement, version="v4")
    assert result["sponsorship_status"] == expected
    assert result["sponsorship_need"] == (expected == "required")
    flags = [s["value"] for s in result["suggestions"]["profile_flags"] if s["field"] == "sponsorship_need"]
    assert flags == ([] if expected == "unknown" else [expected == "required"])


def test_contact_data_and_raw_document_do_not_leak_into_v4_preview():
    raw = ("Casey Example\ncasey@fictional.invalid\nPhone: 212-555-0101\nSkills: Excel\n"
           "Projects\nClient schedules\nBuilt Excel summaries. https://example.invalid/casey")
    result = parse_resume_file("Casey-resume.txt", raw.encode(), version="v4")
    assert result["major"] == result["resume_text"] == ""
    assert result["projects"][0]["text"] == "Built Excel summaries."
    assert not any(term in json.dumps(result).lower() for term in ("casey", "212", ".invalid"))
