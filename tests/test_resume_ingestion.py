"""Public, synthetic import checks only. No local résumé files required."""

import json
import re
from pathlib import Path

import pytest

from src.preprocessing.resume_parser import parse_resume_file, parse_resume_text
from src.preprocessing.resume_projects import extract_projects
from src.ranking.signals import canonical_skill


FIXTURES = Path(__file__).parent / "fixtures" / "resume_audit"


@pytest.mark.parametrize(("name", "expected"), [
    pytest.param(name, profile, id=name)
    for name, profile in json.loads((FIXTURES / "profiles.json").read_text(encoding="utf-8")).items()
])
def test_synthetic_resume_recovers_goals_education_and_specialist_tools(name, expected):
    path = FIXTURES / f"{name}.txt"
    parsed = parse_resume_file(path.name, path.read_bytes())
    for key in ("degree_level", "grad_date", "major", "years_of_experience",
                "preferred_locations", "sponsorship_need"):
        assert parsed[key] == expected[key]
    assert set(parsed["preferred_roles"]) == set(expected["preferred_roles"])
    assert "Education" not in parsed["target_industries"]
    assert set(map(canonical_skill, expected["extracted_skills"])) <= set(map(canonical_skill, parsed["extracted_skills"]))
    assert len(parsed["projects"]) == 2
    assert len(parsed["extracted_skills"]) >= 3


def test_explicit_term_degree_record_and_coordinated_roles_are_distinct():
    result = parse_resume_text("""
    Atlanta, Georgia
    Summary
    At a university in Georgia. Seeking a Fall 2028 internship in software, backend, or
    platform engineering.
    Education
    Georgia College — M.S. in Computer Science | Sep 2026 – Expected June 2029
    Coursework: Artificial Intelligence, Statistics
    B.S. in Mathematics | Jan 2020 - May 2024
    Technical skills
    Python, Spark, Airflow, PyTorch, SQL
    """)
    assert result["degree_level"] == "Master's"
    assert result["grad_date"] == "2029-06"
    assert result["majors"] == ["Computer Science"]
    assert result["preferred_locations"] == []
    assert result["target_term"] == "Fall 2028"
    assert any(s["field"] == "target_term" and s["value"] == "Fall 2028"
               for s in result["suggestions"]["profile_flags"])
    assert set(result["preferred_roles"]) == {
        "Backend Engineering Intern", "Platform Engineering Intern", "Software Engineering Intern",
    }


def test_no_inference_of_target_term_from_old_work_or_graduation():
    parsed = parse_resume_text("""
    Education
    BS in Mechanical Engineering | 2024-08 - 2028-05
    Work experience
    Manufacturing Intern | Summer 2025
    - Designed a gear in SolidWorks.
    """)
    assert parsed["target_term"] == ""
    assert parsed["grad_date"] == "2028-05"
    assert not parsed["preferred_roles"]


@pytest.mark.parametrize(("record", "graduation"), [
    ("University | Expected May 2028\nB.S. in Computer Science", "2028-05"),
    ("College | 2026-08 – 2028-12\nB.S. in CS", "2028-12"),
    ("B.S. | Computer Science | Aug 2025 to Expected Spring 2028", ""),
    ("B.S. in CS | Aug 2025 – Expected graduation in 2028", ""),
    ("B.S. in CS | Aug 2025 – Present", ""),
])
def test_school_header_dates_and_missing_graduation_month(record, graduation):
    result = parse_resume_text("Education\n" + record)
    assert result["degree_level"] == "Bachelor's"
    assert result["major"] == "Computer Science"
    assert result["grad_date"] == graduation


def test_milliseconds_and_ms_office_are_not_graduate_degrees():
    result = parse_resume_text("Summary\nReduced execution time by 45 ms. Familiar with MS Office.")
    assert result["degree_level"] == ""


@pytest.mark.parametrize(("claim", "need"), [
    ("No sponsorship needed.", False),
    ("Visa sponsorship is not required.", False),
    ("I do not need a visa sponsor.", False),
    ("Currently on OPT and eligible for CPT.", False),
    ("Available without current or future sponsorship.", False),
    ("Will require visa sponsorship.", True),
    ("Sponsorship required.", True),
    ("I do not need sponsorship now, but will require employer sponsorship in future.", True),
])
def test_sponsorship_requires_positive_evidence(claim, need):
    result = parse_resume_text(claim)
    assert result["sponsorship_need"] is need
    values = [s["value"] for s in result["suggestions"]["profile_flags"] if s["field"] == "sponsorship_need"]
    assert (True in values) is need
    if claim in {"No sponsorship needed.", "Visa sponsorship is not required."}:
        assert values == [False]
    if "OPT" in claim:
        assert values == []


def test_work_years_combine_distinct_months_and_exclude_school_and_project_dates():
    result = parse_resume_text("""
    Education
    BS in Computer Science | May 2020 – June 2024
    Experience
    Assistant | Jan 2023 – Dec 2024
    Developer | Jul 2023 - Jun 2025
    Projects
    Open source work | Jan 2020 – Jan 2023
    """)
    assert result["years_of_experience"] == 2


def test_project_structure_preserves_nearby_tech_impact_and_research_after_pdf_wrapping():
    text = """Example Student
    Research experience
    Student Assistant | 2024 - 2025
    • Trained a model in
    PyTorch on 900 examples.
    Projects
    Indexer — Document catalog
    Python, SQL, SQLite
    • Built a search service.
    • Reduced latency by 21%.
    Dashboard — Service health
    React, JavaScript
    • Designed a weekly report.
    Skills
    TensorFlow, Tableau
    """
    projects = extract_projects(text)
    joined = re.sub(r"(?m)^([^\n•]*\b(?:Python|SQL)\b[^\n]*)\n\s*(?=• Built)", r"\1 ", text)
    assert joined != text
    assert projects == extract_projects(joined)
    assert len(projects) == 3
    assert projects[0]["skills"] == ["pytorch"]
    assert projects[1]["skills"] == ["python", "sql", "sqlite"]
    assert "21%" in projects[1]["text"]
    assert projects[2]["skills"] == ["javascript", "react"]


def test_background_requires_an_action_or_a_project_section_and_hides_contact_details():
    assert extract_projects("Python, SQL, AWS") == []
    result = parse_resume_text("""
    Example Student
    student@example.com | +1 212-555-0101
    Built and trained neural networks in PyTorch and Python.
    Projects
    Campus tool | https://example.com/campus
    Built an API with SQL. Contact student@example.com
    """)
    assert result["projects"][0]["title"] == "Project"
    assert result["projects"][0]["skills"] == ["python", "pytorch"]
    assert len(result["projects"]) == 2
    for key in ("projects", "suggestions"):
        assert not any(term in str(result[key]) for term in ("Example Student", "example.com", "555-0101"))


def test_default_import_keeps_more_than_twenty_skills_and_bounds_project_count():
    tools = "Python, SQL, Figma, Git, React, AWS, Docker, ETL, Java, Power BI, ML, dbt, PySpark, Tcl, " \
            "PCB, EDA, SKILL, Verilog, Airflow, PostgreSQL, PyTorch, OpenCV, CUDA, Kafka"
    resume = "Skills\n" + tools + "\nProjects\n"
    resume += "".join(f"Tool {i} — Sample\n• Built an API in Python.\n" for i in range(60))
    parsed = parse_resume_text(resume)
    assert len(parsed["extracted_skills"]) > 20
    assert "SKILL" in parsed["extracted_skills"]
    assert "Kafka" in parsed["extracted_skills"]
    assert len(parsed["projects"]) == 40
