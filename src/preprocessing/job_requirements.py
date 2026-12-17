"""Conservative, source-independent interpretation of posting requirements."""

from __future__ import annotations

import re
from typing import Any, Dict


PH_D_PATTERN = re.compile(r"\b(?:ph\.?\s*d\.?|doctorate|doctoral|dphil)\b", re.I)
ALTERNATIVE_DEGREE_PATTERN = re.compile(r"\b(?:(?:bachelor|master)(?:['’]?s)?|ba|bs|ma|ms|msc|bsc|mba|undergraduate)\b", re.I)
OPTIONAL_DEGREE_PATTERN = re.compile(r"\b(?:preferred|optional|not required|not necessary|nice to have|bonus|welcome|encouraged|desirable|do not need)\b|\ba plus\b", re.I)
REQUIRED_DEGREE_PATTERN = re.compile(r"\b(?:must|required|requires?|requirement|minimum|qualifications|only|enrolled|pursuing|candidates|students|program)\b", re.I)
UNAVAILABLE_SPONSORSHIP_PATTERNS = [
    r"\bno\s+(?:(?:visa|immigration|employment|employer|work(?:\s+visa)?)\s+)?sponsorship\b(?!\s+(?:is\s+)?(?:required|needed|necessary|restrictions|limitations)\b)",
    r"\bsponsorship\s+(?:is\s+|will\s+be\s+)?(?:not\s+(?:available|offered|provided|supported)|unavailable)\b",
    r"\b(?:cannot|can't|do\s+not|don't|does\s+not|doesn't|will\s+not|won't|unable\s+to|not\s+able\s+to)\s+(?:currently\s+)?(?:provide|offer|support)\s+(?:(?:visa|immigration|employment|employer|work(?:\s+visa)?)\s+)?sponsorship\b",
    r"\b(?:cannot|can't|do\s+not|don't|will\s+not|won't|unable\s+to|not\s+able\s+to)\s+sponsor\b",
    r"(?<!with or )\bwithout\s+(?:(?:needing|requiring)\s+)?(?:current\s+or\s+future\s+)?(?:(?:visa|employment|employer|work(?:\s+visa)?)\s+)?sponsorship\b",
]


_OPTIONAL_HEADING = re.compile(
    r"(?:experience recommended|(?:preferred|recommended|optional|desired) "
    r"(?:skills|qualifications|experience)|nice to haves?|bonus points?)\s*:?", re.I,
)
_REQUIRED_HEADING = re.compile(
    r"(?:requirements|(?:required|minimum|basic) (?:skills|qualifications|experience)|must haves?)\s*:?", re.I,
)


def separate_preferences(job: dict) -> dict:
    """Some boards embed an entire preferred section inside their minimums."""
    required, optional = [], []
    section = required
    for line in (job.get("min_qualifications") or "").splitlines():
        heading = line.strip().lstrip("-•* ")
        if _OPTIONAL_HEADING.fullmatch(heading):
            section = optional
        elif _REQUIRED_HEADING.fullmatch(heading):
            section = required
        else:
            section.append(line)
    if not optional:
        return job
    return {
        **job, "min_qualifications": "\n".join(required),
        "preferred_qualifications": "\n".join([*optional, job.get("preferred_qualifications") or ""]),
    }


def _clauses(text: str) -> list[str]:
    # Normalize dotted degree names before splitting at sentence boundaries.
    normalized = re.sub(r"\bph\.?\s*d\.?", "PhD", str(text), flags=re.I).replace("’", "'")
    normalized = re.sub(r"\b([bm])\.([sa])\.?", r"\1\2", normalized, flags=re.I)
    return [clause.strip() for clause in re.split(r"[\n;.!?]+", normalized) if clause.strip()]


def is_phd_degree(text: str) -> bool:
    return bool(PH_D_PATTERN.search(text))


def _required_phd_clause(clause: str, *, structured: bool) -> bool:
    if not is_phd_degree(clause) or OPTIONAL_DEGREE_PATTERN.search(clause):
        return False
    if re.search(r"\bor (?:an? )?equivalent (?:\w+ ){0,3}experience\b", clause, re.I):
        return False
    if ALTERNATIVE_DEGREE_PATTERN.search(clause) and re.search(
        r"\bor\b|/|\b(?:accepted|eligible)\b|\b(?:ba|bs|ma|ms|msc|bsc|mba|master'?s?)\s*,\s*phd\b",
        clause, re.I,
    ):
        return False
    return structured or bool(REQUIRED_DEGREE_PATTERN.search(clause))


def requires_phd(job: Dict[str, Any]) -> bool:
    # Titles and minimum qualifications identify the target degree. A preferred
    # qualification or an incidental mention in the description does not.
    for field in ("title", "min_qualifications"):
        if any(_required_phd_clause(clause, structured=True) for clause in _clauses(job.get(field, ""))):
            return True
    required_description = re.split(r"\bpreferred qualifications\b", str(job.get("description", "")), flags=re.I)[0]
    # A board can repeat structured preferences verbatim in the description
    # under another heading. Do not reinterpret the same bullet as mandatory.
    preferred = {clause.lstrip("-•* ") for clause in _clauses(job.get("preferred_qualifications", ""))}
    return any(
        _required_phd_clause(clause, structured=False)
        for clause in _clauses(required_description)
        if clause.lstrip("-•* ") not in preferred
    )


def extract_sponsorship_info(text: str) -> str:
    """Keep explicit negative policy evidence; leave unknown policy empty."""
    for clause in _clauses(text):
        if any(re.search(pattern, clause, re.I) for pattern in UNAVAILABLE_SPONSORSHIP_PATTERNS):
            return f"No sponsorship: {clause[:600]}"
    return ""


def sponsorship_is_unavailable(job: Dict[str, Any]) -> bool:
    return any(extract_sponsorship_info(str(job.get(field, ""))) for field in (
        "sponsorship_info", "description", "min_qualifications", "preferred_qualifications",
    ))
