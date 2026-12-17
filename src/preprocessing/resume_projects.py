"""Recover work examples from plain text, including wrapped PDF bullets."""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import NamedTuple

from src.ranking.signals import extract_skills, extract_skills_v4


_HEADINGS = {
    "education": ("education", "academic background", "academic history", "education and training"),
    "skills": ("skills", "technical skills", "core skills", "skills and tools", "technologies",
               "methods and software", "tools", "tools and methods", "technical proficiencies"),
    "projects": ("projects", "project", "project experience", "personal projects", "technical projects",
                 "selected projects", "selected project", "portfolio projects", "lab projects",
                 "student projects", "academic projects", "class project", "relevant projects"),
    "experience": ("experience", "work experience", "professional experience", "industry experience",
                   "relevant experience", "engineering experience", "employment", "employment history",
                   "internships", "work history"),
    "research": ("research", "research experience", "research projects"),
    "activities": ("activities", "leadership", "volunteering", "campus activities", "volunteer experience"),
    "summary": ("summary", "objective", "profile", "career objective", "professional summary"),
    "certifications": ("certifications", "certificates", "licenses and certifications"),
    "other": ("awards", "achievements", "interests", "publications", "references", "contact",
              "honors", "coursework", "additional information"),
}
_SECTION = {name: section for section, names in _HEADINGS.items() for name in names}
_CONTACT = re.compile(
    r"(?:https?://|www\.|(?:linkedin|github)\.com/)\S+|(?<!\S)\S+@\S+"
    r"|(?<!\w)(?:\+?\d{1,3}[-. ]?)?(?:\(\d{3}\)|\d{3})[-. ]?\d{3}[-. ]?\d{4}\b",
    re.I,
)
_BULLET = re.compile(r"^(?:[•▪●◦]|[-*]\s+)\s*")
_ACTION = re.compile(
    r"^(?:I\s+)?(?:built|developed|implemented|designed|deployed|wrote|trained|evaluated|delivered|"
    r"researched|analyzed|managed|automated|improved|created|led|maintained|optimized|engineered|"
    r"tested|launched|shipped|prototyped|conducted|processed|surveyed|supported|reduced|ran|used|"
    r"achieved|migrated|scaled|presented|analysed|co-developed|contributed|helped|constructed)\b",
    re.I,
)
_TITLES = {
    "projects": "Project", "research": "Research", "experience": "Work experience", "activities": "Activity",
}


def resume_lines(text: str) -> Iterator[tuple[str, str]]:
    """Preserve entry order and normalize bullet positions independently of PDF wrapping."""
    section = "other"
    for raw in re.split(r"[\r\n]+|(?=[•▪●◦])", text[:100_000]):
        line = " ".join(raw.split())
        if not line:
            continue
        head, sep, tail = line.partition(":")
        candidate = head.strip(" #*-").lower().replace("&", "and")
        if candidate in _SECTION:
            # A tools line inside an example belongs to the example.
            if not (section in _TITLES and sep and candidate in {"tools", "technologies"}):
                section = _SECTION[candidate]
                line = tail.strip()
        line = _CONTACT.sub("", line).strip(" |")
        if line and not re.match(r"^(?:phone|e-?mail|address|contact|linkedin|github)\s*:", line, re.I):
            yield section, line


def _heading(line: str, previous: str, following: str) -> bool:
    """Recognize a new entry without making a technology row into a title."""
    if len(line) > 150 or line.endswith((".", ",", ";")) or _ACTION.match(line):
        return False
    if _BULLET.match(line) or re.match(r"^(?:tools|stack|technologies|tech stack)\b", line, re.I):
        return False
    if re.search(r"\b(?:19|20)\d\d\s*[-–—]", line):
        return True
    if previous and not previous.endswith((".", "!", "?")) and not _BULLET.match(previous):
        return False
    if "," in line and len(extract_skills(line)) > 1:
        return False
    return bool(following and (not previous or re.search(r"[–—|]", line) or _BULLET.match(following)
                               or _ACTION.match(following)))


def extract_projects(text: str) -> list[dict]:
    """Return bounded, reviewable project, research and work entries without contact lines."""
    lines = list(resume_lines(text))
    projects: list[dict] = []
    title = section = ""
    body: list[str] = []

    def flush() -> None:
        if body and len(projects) < 40:
            label = title or _TITLES.get(section, "Project")
            description = " ".join(body)[:3000]
            projects.append({
                "title": label,
                "text": description,
                "skills": sorted(extract_skills(f"{label} {description}")),
            })
        body.clear()

    for i, (group, raw) in enumerate(lines):
        if group != section:
            flush()
            section, title = group, ""
        line = _BULLET.sub("", raw)
        if group not in _TITLES:
            # A manually supplied background can consist of just one or two
            # action statements. A bare skills list is never work evidence.
            if group in {"other", "summary"} and (_ACTION.match(line) or (body and not body[-1].endswith("."))):
                body.append(line)
            continue
        if re.match(r"^(?:seeking|interested in|open to|looking for)\b", line, re.I):
            continue
        following = lines[i + 1][1] if i + 1 < len(lines) and lines[i + 1][0] == group else ""
        previous = lines[i - 1][1] if i and lines[i - 1][0] == group else ""
        if _heading(raw, previous, following):
            flush()
            title = line
        elif line:
            body.append(line)
        if len(projects) == 40:
            break
    flush()
    return projects


# V4 attaches a physical line number for review and normalizes layout without
# relying on a PDF-specific bullet glyph or Word's paragraph style.
class ResumeLine(NamedTuple):
    section: str
    text: str
    number: int


_SECTION_V4 = {
    **_SECTION,
    **{h: "education" for h in ("school", "education and honors", "education and awards",
                                "academic qualifications", "educational background", "education and coursework")},
    **{h: "skills" for h in ("competencies", "core competencies", "lab skills", "laboratory skills",
                             "skills and certifications", "technical expertise", "tools and skills",
                             "tools and protocols", "technical toolkit", "technology stack", "technical strengths")},
    **{h: "projects" for h in ("senior design", "capstone", "design projects", "independent work", "field work",
                               "graduate project", "graduate projects", "graduate practicum", "selected writing")},
    **{h: "experience" for h in ("campus employment", "other work", "employment experience", "related experience")},
    **{h: "activities" for h in ("community service", "campus involvement", "student activities",
                                 "on-campus involvement", "extracurricular activities")},
    "about me": "summary",
    **{h: "objective" for h in ("objective", "career objective", "career goal", "career goals",
                                "target role", "target roles", "job objective", "preferred roles")},
    **{h: "coursework" for h in ("coursework", "relevant courses", "research and coursework", "lab coursework",
                                 "relevant coursework", "related coursework", "additional coursework")},
    **{h: "other" for h in ("awards and honors", "work authorization", "languages", "honors and awards",
                            "activities/honors", "honors and activities")},
}
_COLUMN = re.compile(r"^(EDUCATION|EXPERIENCE|OBJECTIVE|ACTIVITIES|SKILLS|PROJECTS|SUMMARY)\s{2,}(.+)")
_TITLE_DATE = re.compile(r"\b(?:19|20)(?:\d\d|xx)\b", re.I)
_TITLE_STOP = re.compile(r"^(?:no (?:visa )?sponsorship|authorized to work|(?:i )?(?:will )?(?:need|require) "
                         r"(?:employer |visa )?sponsorship|available for|seeking|interested in|open to|looking for)\b", re.I)


def _section_v4(name: str) -> str | None:
    key = name.strip(" #*-").lower().replace("&", "and")
    if key in _SECTION_V4:
        return _SECTION_V4[key]
    if len(key) > 60 or not re.fullmatch(r"[a-z /-]+", key):
        return None
    if key.endswith((" experience", " experiences")):
        return "activities" if key.startswith(("leadership", "volunteer")) else "experience"
    if key.endswith((" projects", " project")):
        return "projects"
    if key.endswith((" skills", " proficiencies", " and tools")):
        return "skills"
    if key.startswith(("campus involvement/", "activities and ", "community involvement")):
        return "activities"
    return None


def resume_lines_v4(text: str) -> list[ResumeLine]:
    """Only explicit or short heading-shaped text changes the current section."""
    section = "intro"
    lines = []
    for index, raw in enumerate(text[:100_000].splitlines(), 1):
        raw = raw.replace("\uf0b7", "•").replace("\u200b", "").replace("\xad", "").strip()
        if match := _COLUMN.match(raw):
            raw = f"{match[1]}: {match[2]}"
        for part in re.split(r"(?=[•▪●◦])", raw):
            line = " ".join(part.split())
            head, sep, tail = line.partition(":")
            new = _section_v4(head)
            if new and not (section in _TITLES and sep and head.lower() in {"tools", "technologies"}):
                section = new
                line = tail.strip()
            # Unrecognized short all-caps headings should not silently turn
            # subsequent work or tools into part of an educational credential.
            elif section == "education" and line.isupper() and re.fullmatch(r"[A-Z -]{5,40}", line):
                if not re.search(r"\b(?:MAJOR|DEGREE|UNIVERSITY|SCHOOL|COLLEGE|SCIENCE|ENGINEERING)\b", line):
                    section = "other"
            line = _CONTACT.sub("", line).strip(" |")
            if line and not re.match(r"^(?:phone|e-?mail|address|contact|linkedin|github)\s*:", line, re.I):
                lines.append(ResumeLine(section, line, index))
    return lines


def _entry_title(raw: str, previous: str, following: str) -> bool:
    if len(raw) > 150 or _BULLET.match(raw) or _ACTION.match(raw) or raw.endswith((".", "!", "?")):
        return False
    # New dates and role names are stronger boundaries than line wrapping.
    if _TITLE_DATE.search(raw) and re.search(r"[A-Za-z]{3}", raw):
        if not re.match(r"^(?:(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\w*\s+)?\d{4}\s*[-–—]", raw, re.I):
            return True
    if "," in raw and len(extract_skills_v4(raw, skill_list=True)) > 1:
        return False
    if not previous:
        return bool(following and len(raw.split()) <= 16)
    return bool(following and len(raw.split()) <= 16 and (_BULLET.match(following) or _ACTION.match(following))
                and ("|" in raw or " — " in raw or previous.endswith((".", "!", "?"))))


def extract_projects_v4(lines: list[ResumeLine]) -> list[dict]:
    """Isolate work by section and entry before extracting the supporting tools."""
    projects = []
    seen = set()
    title = section = ""
    body: list[str] = []

    def flush():
        # Avoid presenting lists of memberships, dates or distinctions as
        # evidence of performed work.
        dated_memberships = section == "activities" and all(
            _TITLE_DATE.search(x) and not _ACTION.match(x) for x in body
        )
        if body and not dated_memberships and len(projects) < 40:
            label = title or _TITLES.get(section, "Project")
            description = " ".join(body)[:3000]
            fingerprint = description.casefold()
            if fingerprint not in seen:
                seen.add(fingerprint)
                projects.append({"title": label, "text": description,
                                 "skills": sorted(extract_skills_v4(description))})
        body.clear()

    for i, (group, raw, _) in enumerate(lines):
        if section != group:
            flush()
            section, title = group, ""
        line = _BULLET.sub("", raw).strip()
        if not line or _TITLE_STOP.match(line):
            continue
        if group not in _TITLES:
            if group in {"intro", "summary", "other", "coursework"} and _ACTION.match(line):
                body.append(line)
            continue
        previous = lines[i - 1].text if i and lines[i - 1].section == group else ""
        following = lines[i + 1].text if i + 1 < len(lines) and lines[i + 1].section == group else ""
        if (not title or body) and _entry_title(raw, previous, following):
            flush()
            title = line
        else:
            body.append(line)
        if len(projects) >= 40:
            break
    flush()
    return projects
