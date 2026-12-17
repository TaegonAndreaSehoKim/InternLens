from __future__ import annotations

import re
from io import BytesIO
from pathlib import Path
from typing import Any, Dict

from src.preprocessing.resume_projects import (
    ResumeLine, extract_projects, extract_projects_v4, resume_lines, resume_lines_v4,
)
from src.ranking.signals import extract_skills, extract_skills_v4, skill_label_v4


MAX_RESUME_BYTES = 5 * 1024 * 1024

MAJOR_KEYWORDS = [
    "computer science",
    "software engineering",
    "computer engineering",
    "data science",
    "artificial intelligence",
    "machine learning",
    "information systems",
    "information technology",
    "cybersecurity",
    "electrical engineering",
    "mechanical engineering",
    "civil engineering",
    "industrial engineering",
    "aerospace engineering",
    "biomedical engineering",
    "chemical engineering",
    "environmental engineering",
    "mathematics",
    "statistics",
    "physics",
    "chemistry",
    "biology",
    "biochemistry",
    "bioinformatics",
    "public health",
    "business administration",
    "marketing",
    "finance",
    "accounting",
    "economics",
    "operations management",
    "supply chain management",
    "human resources",
    "psychology",
    "political science",
    "public policy",
    "law",
    "education",
    "communications",
    "journalism",
    "graphic design",
    "product design",
    "ux design",
    "environmental science",
    "sustainability",
]

# Only explicit goals produce role preferences. A technology, class or past
# job alone cannot establish where the applicant wishes to work next.
ROLE_RULES = {
    "Machine Learning Research Intern": ("machine learning research", "ml research"),
    "Research Scientist Intern": ("research scientist",),
    "Applied Scientist Intern": ("applied scientist", "applied science"),
    "Machine Learning Engineer Intern": ("machine learning engineer", "machine learning engineering",
                                        "machine learning intern", "ml engineering", "ml engineer", "ai/ml"),
    "AI Research Intern": ("ai research", "artificial intelligence research"),
    "AI Engineer Intern": ("ai", "artificial intelligence"),
    "Data Engineering Intern": ("data engineering", "data engineer", "data infrastructure", "data platform",
                                "etl developer", "data warehouse engineer"),
    "Analytics Engineering Intern": ("analytics engineering", "analytics engineer"),
    "Data Science Intern": ("data scientist", "data science"),
    "Data Analyst Intern": ("data analyst", "data analytics", "data analysis", "bi analyst"),
    "Business Intelligence Intern": ("business intelligence",),
    "Backend Engineering Intern": ("backend", "back-end", "back end"),
    "Platform Engineering Intern": ("platform engineering", "platform engineer"),
    "Software Engineering Intern": ("software engineer", "software engineering", "software development",
                                    "software developer", "swe"),
    "Frontend Engineering Intern": ("frontend", "front-end", "front end"),
    "Full Stack Engineering Intern": ("full stack", "full-stack"),
    "Cybersecurity Intern": ("cybersecurity", "information security"),
    "Product Design Intern": ("product design", "product designer"),
    "UX Design Intern": ("ux design", "user experience design"),
    "Marketing Intern": ("marketing",),
    "Social Media Intern": ("social media",),
    "Finance Intern": ("finance",),
    "Financial Analyst Intern": ("financial analyst", "financial analysis"),
    "Investment Banking Intern": ("investment banking",),
    "Business Analyst Intern": ("business analysis", "business analyst"),
    "Supply Chain Intern": ("supply chain",),
    "Policy Intern": ("public policy", "policy analysis"),
    "Clinical Research Intern": ("clinical research",),
    "Electrical Engineering Intern": ("electrical engineering", "electrical engineer"),
    "Manufacturing Engineering Intern": ("manufacturing engineer", "manufacturing engineering"),
    "Mechanical Engineering Intern": ("mechanical engineering", "mechanical engineer"),
    "EDA Software Intern": ("eda software", "electronic design automation"),
    "Physical Design Intern": ("physical design",),
    "Hardware Engineering Intern": ("hardware engineering", "hardware engineer"),
    "Embedded Systems Intern": ("embedded systems", "embedded software"),
    "Firmware Engineering Intern": ("firmware",),
}


INDUSTRY_RULES = {
    "AI": ("ai", "machine learning", "artificial intelligence"),
    "Software": ("software", "saas"),
    "Data Infrastructure": ("data infrastructure",),
    "Cybersecurity": ("cybersecurity",),
    "Fintech": ("fintech",),
    "Financial Services": ("financial services",),
    "Healthcare": ("healthcare", "health care", "medical devices"),
    "Biotech": ("biotech", "biotechnology"),
    "Advertising": ("advertising",),
    "Consulting": ("consulting",),
    "Public Policy": ("public policy",),
    "Supply Chain": ("supply chain",),
    "Education": ("education", "edtech"),
    "Climate Tech": ("climate tech", "sustainability"),
    "Retail": ("retail",),
    "Automotive": ("automotive",),
    "Consumer Goods": ("consumer goods",),
    "Semiconductors": ("semiconductor", "semiconductors"),
}

LOCATION_KEYWORDS = [
    "remote",
    "california",
    "new york",
    "texas",
    "washington",
    "massachusetts",
    "georgia",
    "seattle",
    "san francisco",
    "san jose",
    "mountain view",
    "los angeles",
    "san diego",
    "austin",
    "dallas",
    "houston",
    "boston",
    "cambridge",
    "new york city",
    "chicago",
    "atlanta",
    "washington dc",
    "denver",
    "toronto",
    "vancouver",
    "london",
    "berlin",
    "singapore",
    "seoul",
    "tokyo",
]

MONTHS = {
    "jan": "01",
    "january": "01",
    "feb": "02",
    "february": "02",
    "mar": "03",
    "march": "03",
    "apr": "04",
    "april": "04",
    "may": "05",
    "jun": "06",
    "june": "06",
    "jul": "07",
    "july": "07",
    "aug": "08",
    "august": "08",
    "sep": "09",
    "sept": "09",
    "september": "09",
    "oct": "10",
    "october": "10",
    "nov": "11",
    "november": "11",
    "dec": "12",
    "december": "12",
}

DISPLAY_LABELS = {
    "a/b testing": "A/B Testing",
    "aws": "AWS",
    "azure": "Azure",
    "c#": "C#",
    "c++": "C++",
    "ci/cd": "CI/CD",
    "css": "CSS",
    "etl": "ETL",
    "fastapi": "FastAPI",
    "fp&a": "FP&A",
    "google cloud": "Google Cloud",
    "html": "HTML",
    "javascript": "JavaScript",
    "mongodb": "MongoDB",
    "node.js": "Node.js",
    "postgresql": "PostgreSQL",
    "power bi": "Power BI",
    "pytorch": "PyTorch",
    "scikit-learn": "Scikit-learn",
    "seo": "SEO",
    "sql": "SQL",
    "typescript": "TypeScript",
    "ux design": "UX Design",
}

_DEGREES = {
    "PhD": r"ph\.?\s?d|d\.?phil|doctor of philosophy",
    "Master's": r"master(?:['’]?s)?|m\.?\s?s(?:c)?(?!\.? (?:excel|office|word|teams))|m\.?(?:eng|ba|fa)|m\.?a(?=\.? in\b)",
    "Bachelor's": r"bachelor(?:['’]?s)?|b\.?\s?s(?:c)?|b\.?(?:eng|ba|fa)|b\.?a(?=\.? in\b)",
    "Associate": r"associate(?:['’]?s)? (?:degree|of (?:arts|science))",
    "Bootcamp / Certificate": r"bootcamp|certificate",
}
_MONTH_DATE = re.compile(
    r"\b(?:(?P<name>jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|"
    r"aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?[\s,]+"
    r"(?P<year>(?:19|20)\d\d)|(?P<number_year>(?:19|20)\d\d)[-/](?P<month>0?[1-9]|1[0-2]))\b", re.I,
)
_GRAD = re.compile(r"\b(?:expect(?:ed)?|anticipated|graduat(?:e|ing|ion)|class of|completion)\b", re.I)
_TERM = re.compile(r"\b(spring|summer|fall|autumn|winter)[, -]+(20\d\d)\b", re.I)
_GOAL = re.compile(
    r"\b(?:seeking|looking for|interested in|open to|applying for|prefer(?:red)?|available for|"
    r"willing to relocate|relocat(?:e|ing) to|aspiring|target(?:ing| roles?| positions?| locations?)?)\b", re.I,
)
_DISPLAY_SKILLS = {
    "eda": "EDA", "fpga": "FPGA", "pcb": "PCB", "skill": "SKILL", "gd&t": "GD&T",
    "rtl": "RTL", "vhdl": "VHDL", "systemverilog": "SystemVerilog", "vba": "VBA",
    "solidworks": "SolidWorks", "autocad": "AutoCAD", "ansys": "ANSYS", "catia": "CATIA",
    "cam 350": "CAM 350", "ros": "ROS", "ros 2": "ROS 2", "opencv": "OpenCV", "cuda": "CUDA",
    "numpy": "NumPy", "rest apis": "REST APIs", "dbt": "dbt", "mysql": "MySQL", "sqlite": "SQLite",
    "sqlalchemy": "SQLAlchemy", "junit": "JUnit", "llm": "LLM", "vlm": "VLM", "pytest": "pytest",
    "powerpoint": "PowerPoint", "gaap": "GAAP", "cnc machining": "CNC Machining", "3d printing": "3D Printing",
}
# Broader profile terms are valid in an explicit skills list. Avoid treating
# mentions in an employer's background or benefits as job requirements.
_PROFILE_ONLY = ("audit", "tax", "writing", "editing", "operations", "biology", "chemistry", "logistics",
                 "supply chain", "procurement", "accessibility", "excel", "go", "r", "c")


def _normalize_text(text: str) -> str:
    return " ".join(text.lower().split())


def _contains_phrase(text: str, phrase: str) -> bool:
    return bool(re.search(rf"(?<![\w+#]){re.escape(phrase)}(?![\w+#])", text))


def _suggestion(field: str, value: Any, section: str, evidence: str, confidence: str = "high") -> dict:
    return {"field": field, "value": value, "confidence": confidence,
            "evidence": [f"{section.title()}: {evidence[:140]}"]}


def _degree(text: str) -> str:
    text = re.sub(r"\b\d+(?:\.\d+)?\s*ms\b", "", text)
    return next((level for level, pattern in _DEGREES.items()
                 if re.search(rf"\b(?:{pattern})\b", text, re.I)), "")


def _month(match: re.Match) -> str:
    if match["year"]:
        return f'{match["year"]}-{MONTHS[match["name"].lower()]}'
    return f'{match["number_year"]}-{int(match["month"]):02d}'


def _education(sections: dict[str, list[str]]) -> tuple[str, str, list[str]]:
    # Bind degree, major and graduation to the same record. Prior coursework
    # and old degrees must not override the current course of study.
    lines = sections.get("education") or [
        line for section in ("other", "summary") for line in sections.get(section, [])
        if _degree(line) or _GRAD.search(line)
    ]
    records: list[list[str]] = []
    for line in lines:
        # A school heading (often carrying the dates) can precede the
        # degree line. Start a new record only at the next degree.
        if not records or (_degree(line) and any(map(_degree, records[-1]))):
            records.append([])
        records[-1].append(line)
    if not records:
        return "", "", []

    def key(record: list[str]) -> tuple:
        text = " ".join(record)
        dates = [_month(m) for m in _MONTH_DATE.finditer(text)]
        return bool(_GRAD.search(text)), bool(_degree(text)), max(dates, default="")

    current = max(records, key=key)
    record = " ".join(current)
    degree = _degree(record)
    dates = list(_MONTH_DATE.finditer(record))
    explicit = [m for m in dates if _GRAD.search(record[max(0, m.start()-45):m.start()])
                or re.match(r"\s*\(?(expected|anticipated)\b", record[m.end():], re.I)]
    graduation = max(map(_month, explicit), default="")
    if not graduation and dates and sections.get("education"):
        # A timeline ending in 'present' or a year without month is ambiguous.
        tail = record[dates[-1].end():]
        if not _GRAD.search(tail) and not re.search(r"\b(?:present|current)\b", tail, re.I):
            graduation = max(map(_month, dates))
    majors = []
    for line in sorted(current, key=lambda item: not _degree(item)):
        if re.match(r"^(?:coursework|courses|speciali[sz]ation|relevant courses|concentration)\b", line, re.I):
            continue
        # “Bachelor of Business Administration in Marketing” names one major.
        field = re.split(r"\bin\b|major(?:ing)?\s*:", line, maxsplit=1, flags=re.I)[-1]
        field = re.split(r";|\b(?:coursework|speciali[sz]ation|courses|concentration)\b", field, flags=re.I)[0]
        field = re.sub(r"\bCS\b", "Computer Science", field)
        field = re.sub(r"\bEE\b", "Electrical Engineering", field)
        majors = [m for m in MAJOR_KEYWORDS if _contains_phrase(field.lower(), m)]
        if majors:
            break
    return degree, graduation, [DISPLAY_LABELS.get(m, m.title()) for m in majors]


_V4_MAJORS = (*MAJOR_KEYWORDS, "anthropology", "global studies", "history", "international relations",
              "sociology", "neuroscience", "nursing", "pharmacy", "architecture", "business analytics",
              "information science", "environmental studies", "geology", "linguistics")
_MONTH_FIRST = re.compile(r"(?<![\d/-])(0?[1-9]|1[0-2])[/-]((?:19|20)\d\d)\b")
_JD = re.compile(r"\b(?:juris doctor(?:ate)?|j\.?\s?d)\b", re.I)
_SCHOOL = re.compile(r"\b(?:university|institute|college|school|polytechnic)\b", re.I)
_EXPECTING = re.compile(r"\b(?:expected|anticipated|graduating|class of|in progress|pursuing|present|current)\b", re.I)


def _degree_v4(line: str) -> str:
    if _JD.search(line):
        return "JD"
    if found := re.match(r"([BM])\.?A\.?(?=,|\s+in\b|\s*\||$)", line):
        return "Master's" if found[1] == "M" else "Bachelor's"
    return _degree(line)


def _education_v4(sections: dict[str, list[str]]) -> tuple[str, str, list[str]]:
    """Keep school, program and dates local to one credential."""
    lines = sections.get("education", [])
    if not lines:
        lines = [line for group in ("intro", "summary") for line in sections.get(group, [])
                 if _degree_v4(line) or _GRAD.search(line)]
    records: list[list[str]] = []
    has_degree = False
    for i, raw in enumerate(lines):
        line = _MONTH_FIRST.sub(r"\2-\1", raw)
        if re.match(r"^(?:minor|major gpa|gpa|coursework|relevant courses|courses|dean['’]s list)\b", line, re.I):
            continue
        degree = _degree_v4(line)
        # A school row preceding the next degree starts that degree's record.
        # A trailing school row can carry the current graduation month.
        school_heading = (_SCHOOL.search(line) and not degree
                          and any(_degree_v4(item) for item in lines[i + 1:i + 3]))
        if not records or (has_degree and (degree or school_heading)):
            records.append([])
            has_degree = False
        records[-1].append(line)
        has_degree |= bool(degree)
    if not records:
        return "", "", []

    def key(record):
        text = " ".join(record)
        dates = [_month(m) for m in _MONTH_DATE.finditer(text)]
        return any(map(_degree_v4, record)), bool(_EXPECTING.search(text)), max(dates, default="")

    current = max(records, key=key)
    record = " ".join(current)
    degree = next(filter(None, map(_degree_v4, current)), "")
    dates = list(_MONTH_DATE.finditer(record))
    graduation = ""
    if dates:
        final = dates[-1]
        prefix = record[max(0, final.start()-55):final.start()]
        tail = record[final.end():]
        explicit = _GRAD.search(prefix) or re.match(r"\s*\(?(?:expected|anticipated)\b", tail, re.I)
        uncertain = re.search(r"^\s*(?:[-–—]|to\b)|\b(?:present|current)\b", tail, re.I)
        if not uncertain and (explicit or (sections.get("education") and not _GRAD.search(tail))):
            graduation = _month(final)

    if degree == "JD":
        return degree, graduation, ["Law"]
    majors = []
    for line in sorted(current, key=lambda v: not _degree_v4(v)):
        if re.match(r"^(?:speciali[sz]ation|concentration|minor|honors)\b", line, re.I):
            continue
        field = re.split(r"\bin\b|major(?:ing)?\s*:", line, maxsplit=1, flags=re.I)[-1]
        field = re.split(r";|\b(?:courses?|coursework|minor|speciali[sz]ation|concentration|emphasis)\b",
                         field, flags=re.I)[0]
        field = re.sub(r"\bCS\b", "Computer Science", field)
        field = re.sub(r"\bEE\b", "Electrical Engineering", field)
        field = re.sub(r"\bcommunication\b", "communications", field, flags=re.I)
        majors = [m for m in _V4_MAJORS if _contains_phrase(field.lower(), m)]
        if majors:
            break
    return degree, graduation, [DISPLAY_LABELS.get(m, m.title()) for m in majors]


def _years(sections: dict[str, list[str]]) -> tuple[int, str]:
    words = "zero one two three four five six seven eight nine ten".split()
    duration = re.compile(
        rf"\b(\d{{1,2}}|{'|'.join(words)})\+?\s+(?:years?|yrs?) (?:of )?"
        r"(?:(?:part-time|full-time|professional|industry|work|relevant|research) )?experience\b", re.I,
    )
    months = set()
    for section in ("summary", "other", "experience", "research"):
        for line in sections.get(section, []):
            if match := duration.search(line):
                value = match[1].lower()
                return (int(value) if value.isdigit() else words.index(value)), match[0]
            # Use only complete work intervals. A set merges overlapping jobs.
            if section != "experience":
                continue
            dates = list(_MONTH_DATE.finditer(line))
            for a, b in zip(dates, dates[1:]):
                if not re.fullmatch(r"\s*(?:[-–—]|to)\s*", line[a.end():b.start()], re.I):
                    continue
                start_year, start_month = map(int, _month(a).split("-"))
                end_year, end_month = map(int, _month(b).split("-"))
                months.update(range(12 * start_year + start_month, 12 * end_year + end_month + 1))
    return len(months) // 12, f"{len(months)} months in dated work entries, excluding overlaps"


def _goals(sections: dict[str, list[str]]) -> list[str]:
    goals = []
    for section, lines in sections.items():
        # Preserve wrapped objectives, but avoid absorbing later role titles or
        # historical locations from unrelated sentences.
        for sentence in re.split(r"(?<=[.!?])\s+", " ".join(lines)):
            if found := _GOAL.search(sentence):
                goals.append(sentence[found.start():][:250])
            elif section in {"summary", "other"} and re.search(r"\b(?:internships?|intern|co-op)\b", sentence, re.I):
                goals.append(sentence[:250])
    return goals


def _explicit_goals(sections: dict[str, list[str]]) -> list[str]:
    """A current search or title header can express intent. A past internship cannot."""
    goals = []
    for section in ("intro", "summary", "objective"):
        lines = sections.get(section, [])
        for sentence in re.split(r"(?<=[.!?])\s+", " ".join(lines)):
            if intent := _GOAL.search(sentence):
                if re.search(r"\bnot\s*$", sentence[:intent.start()], re.I):
                    continue
                target = sentence[intent.start():][:250]
                if (target.lower().startswith("interested in") and not re.search(
                        r"\b(?:internships?|intern|co-op|roles?|positions?|openings?|engineering)\b", target, re.I)):
                    continue
                goals.append(re.split(r",?\s+(?:especially|with a focus on|focusing on|focused on)\s+", target,
                                      flags=re.I)[0])
            elif section == "objective" and sentence:
                goals.append(sentence[:250])
        for index, line in enumerate(lines):
            # Unadorned headings such as "Sales Intern candidate". Disallow
            # historical employment descriptions and role mentions in prose.
            if (len(line.split()) < 13 and re.search(r"\b(?:intern|internship|co-op)\b", line, re.I)
                    and not _GOAL.search(line) and not re.search(
                        r"\b(?:former|previous|past|as|experienced|worked|completed|was|not)\b"
                        r"|\d{4}\s*[-–—]|\s(?:at|@)\s", line, re.I)):
                following = lines[index + 1] if index + 1 < len(lines) else ""
                term = _TERM.search(following)
                goals.append(f"{line} {term[0]}" if term else line)
    return list(dict.fromkeys(goals))


def _targets(goals: list[str], rules: dict, field: str) -> list[dict]:
    matches = []
    normalized = [_normalize_text(goal) for goal in goals]
    if field == "preferred_roles":
        # Expand a shared final noun in "software, backend or platform engineering".
        normalized = [
            re.sub(r"\b(software|data|analytics|ml)(?=(?:,| and | or |/).{0,48}\bengineer(?:ing)?\b)",
                   r"\1 engineering", goal)
            for goal in normalized
        ]
    for value, phrases in rules.items():
        if any(_contains_phrase(goal, keyword) for goal in normalized for keyword in phrases):
            matches.append(_suggestion(field, value, "objective", f"Interest in {value}"))
    return matches[:5]


def _skills(sections: dict[str, list[str]]) -> list[dict]:
    found = {}
    for section in ("skills", "certifications", "projects", "research", "experience", "activities", "summary", "other"):
        lines = sections.get(section, [])
        if not lines:
            continue
        # Read the full section so page wrapping cannot hide compound terms.
        combined = " ".join(line for line in lines if not _GOAL.search(line))
        skills = extract_skills(combined)
        if section == "skills":
            skills.update(skill for skill in _PROFILE_ONLY if _contains_phrase(combined.lower(), skill))
        confidence = "high" if section == "skills" else "medium"
        for skill in sorted(skills):
            if skill not in found:
                label = _DISPLAY_SKILLS.get(skill) or DISPLAY_LABELS.get(skill) or skill.title()
                found[skill] = _suggestion("extracted_skills", label, section, label, confidence)
    return list(found.values())[:64]


def _skills_v4(lines: list[ResumeLine]) -> list[dict]:
    """Keep only the strongest source for a skill and identify its original lines."""
    sources = {}
    for index, (section, line, number) in enumerate(lines):
        if section in {"education", "objective"} or _GOAL.search(line):
            continue
        if section in {"summary", "intro"} and (
                _degree_v4(line) or re.search(r"\b(?:internship|intern|co-op)\b", line, re.I)):
            continue
        listed = section == "skills"
        confidence = "high" if listed else "low" if section == "coursework" else "medium"
        # Keep the original row when possible. A short tail recovers names
        # like "Google / Cloud" split across physical lines by the PDF reader.
        previous = lines[index-1] if index else None
        skills = extract_skills_v4(line, skill_list=listed)
        wrapped = set()
        if previous and previous.section == section and not previous.text.endswith((".", ",", ":", ";")):
            tail = " ".join(previous.text.split()[-4:])
            head = " ".join(line.split()[:4])
            wrapped = (extract_skills_v4(f"{tail} {head}", skill_list=listed)
                       - extract_skills_v4(tail, skill_list=listed) - skills)
        for skill in sorted(skills | wrapped):
            strength = {"high": 3, "medium": 2, "low": 1}[confidence]
            if skill in sources and sources[skill][0] >= strength:
                continue
            label = skill_label_v4(skill)
            source = f"lines {previous.number}–{number}" if skill in wrapped else f"line {number}"
            sources[skill] = (strength, _suggestion("extracted_skills", label, section, f"{label} ({source})", confidence))
    return [s for _, s in sorted(sources.values(), key=lambda row: -row[0])][:64]


def _sponsorship_v4(text: str) -> str:
    text = _normalize_text(text).replace("’", "'")
    if _sponsorship_required(text):
        return "required"
    qualifier = r"(?:(?:visa|employer|employment|work|h-?1b|an?) ){0,3}"
    if re.search(
        rf"\b(?:no|without(?: current or future)?|(?:do not|does not|don't|doesn't|never|won't) (?:require|need)) "
        rf"{qualifier}sponsor(?:ship)?\b|\bsponsorship\s+(?:is )?not (?:needed|required)\b"
        rf"|\bsponsorship\s*:\s*no\b", text,
    ):
        return "not_required"
    return "unknown"


def _sponsorship_required(normalized: str) -> bool:
    # Only assert a positive need. OPT/CPT status and incidental mentions of
    # visas say nothing definitive about an employer's obligations.
    sponsorship = r"(?:(?:visa|employer|employment|work|h-?1b) ){0,2}sponsorship"
    for clause in re.split(r"[.;!?]|\b(?:but|however)\b", normalized):
        if re.search(r"\b(?:no|not|without|never|won't|don't|doesn't)\b", clause):
            continue
        if re.search(rf"\b(?:need|require|requires|needs|seeking)\s+(?:an? )?{sponsorship}\b"
                     rf"|\b{sponsorship}\s*(?:is|:)?\s*(?:required|needed|yes)\b", clause):
            return True
    return False


def _extract_resume_text_from_pdf(content: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(BytesIO(content))
    pages = [page.extract_text() or "" for page in reader.pages]
    return "\n".join(page for page in pages if page.strip())


def _extract_resume_text_from_docx(content: bytes) -> str:
    from docx import Document

    document = Document(BytesIO(content))
    return "\n".join(paragraph.text for paragraph in document.paragraphs if paragraph.text.strip())


def extract_resume_text(filename: str, content: bytes) -> str:
    if len(content) > MAX_RESUME_BYTES:
        raise ValueError("Resume file is too large. Upload a file under 5 MB.")

    suffix = Path(filename).suffix.lower()
    if suffix in {".txt", ".md"}:
        return content.decode("utf-8", errors="ignore")
    if suffix == ".pdf":
        return _extract_resume_text_from_pdf(content)
    if suffix == ".docx":
        return _extract_resume_text_from_docx(content)

    raise ValueError("Unsupported resume file type. Upload .txt, .md, .pdf, or .docx.")


def _extract_structured_document(filename: str, content: bytes) -> str:
    suffix = Path(filename).suffix.lower()
    if len(content) > MAX_RESUME_BYTES or suffix not in {".pdf", ".docx"}:
        return extract_resume_text(filename, content)
    if suffix == ".pdf":
        from pypdf import PdfReader

        pages = []
        for page in PdfReader(BytesIO(content)).pages:
            raw = page.extract_text() or ""
            # Some PDFs put every word on a new line, others have no
            # breaks at all. Use text positions only for collapsed layouts.
            if len(raw) > 200 and (len(raw.splitlines()) < 4 or len(raw.splitlines()) > len(raw.split()) / 2):
                layout = page.extract_text(extraction_mode="layout", layout_mode_space_vertically=False)
                if layout and len(layout.split()) >= len(raw.split()) * .8:
                    raw = layout
            pages.append(raw)
        return "\n".join(pages)

    from docx import Document
    from docx.table import Table

    lines = []
    for item in Document(BytesIO(content)).iter_inner_content():
        if isinstance(item, Table):
            for row in item.rows:
                # A merged cell can appear in multiple adjacent columns.
                cells = dict.fromkeys(cell.text.strip() for cell in row.cells if cell.text.strip())
                lines.extend(cells)
        elif item.text.strip():
            lines.append(item.text)
    return "\n".join(lines)


def parse_resume_text(text: str, *, version: str = "v3") -> Dict[str, Any]:
    if version not in {"v3", "v4"}:
        raise ValueError("Unknown resume parser version")
    v4 = version == "v4"
    sections: dict[str, list[str]] = {}
    if v4:
        from src.ranking.role_catalog import role_suggestions

        lines = resume_lines_v4(text)
        for section, line, _ in lines:
            sections.setdefault(section, []).append(line)
        degree, graduation, majors = _education_v4(sections)
        goals = _explicit_goals(sections)
        candidates = role_suggestions(goals)
        roles = [_suggestion("preferred_roles", role, "objective", role) for role in candidates]
        status = _sponsorship_v4(text)
        sponsorship = status == "required"
    else:
        for section, line in resume_lines(text):
            sections.setdefault(section, []).append(line)
        degree, graduation, majors = _education(sections)
        goals = _goals(sections)
        roles = _targets(goals, ROLE_RULES, "preferred_roles")
        sponsorship = _sponsorship_required(_normalize_text(text))

    years, duration = _years(sections)
    term = next((match for goal in goals if (match := _TERM.search(goal))), None)
    target_term = f"{term[1].title()} {term[2]}" if term else ""
    suggestions = {
        "extracted_skills": _skills_v4(lines) if v4 else _skills(sections),
        "majors": [_suggestion("majors", major, "education", major) for major in majors],
        "preferred_roles": roles,
        "target_industries": _targets(goals, INDUSTRY_RULES, "target_industries"),
        "preferred_locations": _targets(goals, {loc.title(): [loc] for loc in LOCATION_KEYWORDS},
                                        "preferred_locations"),
        "education": [],
        "profile_flags": [],
    }
    for field, value in (("degree_level", degree), ("grad_date", graduation)):
        if value:
            suggestions["education"].append(_suggestion(field, value, "education", value))
    if years:
        suggestions["profile_flags"].append(_suggestion("years_of_experience", years, "experience", duration, "medium"))
    if sponsorship:
        suggestions["profile_flags"].append(_suggestion("sponsorship_need", True, "profile", "Sponsorship requested"))
    elif (v4 and status == "not_required") or re.search(
        r"\b(?:no (?:visa |employer )?sponsorship (?:is )?(?:required|needed)|"
        r"(?:visa |employer )?sponsorship (?:is )?not (?:required|needed))\b",
        _normalize_text(text),
    ):
        # Allow correcting an old positive flag. Silence or an OPT mention
        # must never clear an existing choice on import.
        suggestions["profile_flags"].append(
            _suggestion("sponsorship_need", False, "profile", "Explicitly states sponsorship is not needed")
        )
    if target_term:
        suggestions["profile_flags"].append(_suggestion("target_term", target_term, "objective", target_term))

    warnings = []
    if not suggestions["extracted_skills"]:
        warnings.append("No known skills were found. You can add skills manually." if v4 else
                        "No known skills were found. Add skills manually before matching.")
    if not majors:
        warnings.append("No major was detected. Choose a major manually.")
    if not suggestions["preferred_roles"]:
        warnings.append("No target role was inferred. Add preferred roles if you want a narrower search.")
    if not graduation:
        warnings.append("Please confirm your graduation month.")

    return {
        **({"sponsorship_status": status} if v4 else {}),
        "resume_text": "" if v4 else text.strip(),
        "projects": extract_projects_v4(lines) if v4 else extract_projects(text),
        "target_term": target_term,
        "degree_level": degree, "grad_date": graduation, "major": majors[0] if majors else ("" if v4 else "Other"),
        "majors": majors,
        **{field: [item["value"] for item in suggestions[field]]
           for field in ("preferred_roles", "preferred_locations", "target_industries", "extracted_skills")},
        "sponsorship_need": sponsorship,
        "years_of_experience": years,
        "notes": "Imported from resume. Review detected fields before saving.",
        "suggestions": suggestions, "warnings": warnings,
    }


def parse_resume_file(filename: str, content: bytes, *, version: str = "v3") -> Dict[str, Any]:
    text = _extract_structured_document(filename, content) if version == "v4" else extract_resume_text(filename, content)
    if len(text.strip()) < 30:
        raise ValueError("Could not extract enough resume text from this file.")
    return parse_resume_text(text, version=version)
