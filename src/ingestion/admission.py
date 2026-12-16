"""Admission rules for normalized public openings, independent of candidate fit."""

from __future__ import annotations

import re
from datetime import date, datetime, timezone
from html import unescape
from urllib.parse import urlsplit

from src.ingestion.posting_fields import clean_text
from src.preprocessing.internship_signals import INTERNSHIP_LABEL, INTERNSHIP_OFFER


_RAW_OFFER = re.compile(r"intern(?:ship)?\b|co[-\s]?op\b")
_SPLIT_OFFER = re.compile(r"\b(?:i|in|int|inte|inter|c|co|co-?o)[<&]|&#\w+;(?:ntern|o-?op)")
# The order matters. A "Program Manager Intern" can be an applicant, while
# an "Intern Program Manager" is usually responsible for the applicants.
_ADMIN = re.compile(
    r"\b(?:manager|lead|coordinator|director)\b.{0,16}\bintern(?:ship)? experience\b"
    r"|\b(?:intern(?:ship)?s?|co[- ]?op) (?:program(?:me)?s? )?"
    r"(?:coordinator|director|manager|lead|supervisor|recruiter|mentor)\b"
    r"|\b(?:coordinator|director|manager|lead|supervisor|recruiter|mentor)\b.{0,30}"
    r"\b(?:intern(?:ship)?s?|co[- ]?op) program(?:me)?s?\b"
    r"|\b(?:coordinator|director|manager|lead|supervisor|recruiter|mentor)\b.{0,20}\bintern(?:ship)?s\b"
    r"|\b(?:former intern|intern(?:ship)? conversion|talent (?:pool|community|network))\b",
    re.I,
)
_CLOSED = re.compile(
    r"\b(?:applications (?:are |have )?(?:now )?closed|no longer accepting applications|"
    r"this (?:position|role|opening) has been filled)\b", re.I,
)
_GENERAL_INTEREST = re.compile(
    r"\b(?:don['’]t|do not|can['’]t|cannot) (?:see|find)\b"
    r"|\b(?:general application|expression of interest|resume drop|join our waitlist)\b", re.I,
)
_DEADLINE = re.compile(
    r"\b(?:application deadline|applications (?:will )?close|apply by)"
    r"\s*(?:(?:is|on|extended to)\s*|[:–-]\s*)?"
    r"(\d{4}-\d{2}-\d{2}|[a-z]{3,9} \d{1,2},? \d{4})\b", re.I,
)
_TERM = re.compile(
    r"\b(?:(spring|summer|fall|autumn|winter)[ -]+(20\d{2})|(20\d{2})[ -]+(spring|summer|fall|autumn|winter))\b",
    re.I,
)


def may_be_internship(title: str, employment_type: str, description: str) -> bool:
    """Cheap, deliberately permissive check before fully normalizing a board."""
    if INTERNSHIP_LABEL.search(clean_text(title)) or INTERNSHIP_LABEL.search(clean_text(employment_type)):
        return True
    raw = str(description or "").lower()
    if _RAW_OFFER.search(raw):
        return True
    # Some boards encode the markup itself. Inline formatting can also split
    # words, so check the remaining text after removing the tag fragments.
    if ("<" not in raw and "&" not in raw) or not _SPLIT_OFFER.search(raw):
        return False
    plain = re.sub(r"<[^<>]*>", "", unescape(unescape(raw))).lower()
    return bool(_RAW_OFFER.search(plain))


def valid_job_url(value: object) -> bool:
    """Check the format locally. The provider's live board establishes availability."""
    if not isinstance(value, str) or re.search(r"[\s\\\x00-\x1f]", value):
        return False
    try:
        url = urlsplit(value)
        return (
            url.scheme in {"https", "http"} and url.username is None and url.port != 0
            and bool(url.hostname and "." in url.hostname.strip("."))
        )
    except ValueError:
        return False


def _past_deadline(value: str, now: datetime) -> bool:
    """Date-only deadlines include the whole advertised day."""
    if not value:
        return False
    try:
        if len(value) == 10:
            return date.fromisoformat(value) < now.date()
        deadline = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if deadline.tzinfo is None:
            deadline = deadline.replace(tzinfo=timezone.utc)
        return deadline <= now
    except ValueError:
        for fmt in ("%B %d %Y", "%b %d %Y"):
            try:
                return datetime.strptime(value.replace(",", ""), fmt).date() < now.date()
            except ValueError:
                continue
        return False


def _past_term(title: str, location: str, today: date) -> bool:
    # Do not mistake "class of" eligibility, a range or alternative terms for
    # an expired opening. Posting and update dates alone never close a job.
    if re.search(r"\b(?:class of|graduat\w*)\b", title, re.I):
        return False
    years = [int(year) for year in re.findall(r"\b20\d{2}\b", title)]
    years.extend(2000 + int(year) for year in re.findall(r"\b20\d\d\s*[-/–]\s*(\d{2})\b", title))
    if not years or max(years) > today.year:
        return False
    southern = re.search(r"\b(?:australia|new zealand|brazil|south africa|argentina|chile)\b", location, re.I)
    if max(years) < today.year:
        # Winter and southern summer placements can span the calendar boundary.
        crossing_winter = southern or "winter" in title.lower()
        return not (max(years) == today.year - 1 and today.month <= 3 and crossing_winter)
    if southern or len(years) > 1:
        return False
    if len(re.findall(r"\b(?:spring|summer|fall|autumn|winter)\b", title, re.I)) != 1:
        return False
    term = _TERM.search(title)
    if not term:
        return False
    season = (term[1] or term[4]).lower()
    return today.month > {"spring": 6, "summer": 9}.get(season, 12)


def rejection_reason(job: dict, *, now: datetime) -> str | None:
    """Return a stable reason for the acquisition report, or None to admit."""
    title = clean_text(job.get("title"))
    if not title or not clean_text(job.get("company")) or not clean_text(job.get("job_id")):
        return "missing_identity"
    if "source_job_id" in job and not clean_text(job["source_job_id"]):
        return "missing_identity"
    if _ADMIN.search(title):
        return "program_staff"
    if _GENERAL_INTEREST.search(title):
        return "general_interest"
    description = clean_text(job.get("description"))
    if not (INTERNSHIP_LABEL.search(title) or INTERNSHIP_LABEL.search(clean_text(job.get("employment_type")))):
        if re.search(r"\b(?:senior|staff|principal|director|recruiter|manager|lead)\b", title, re.I):
            return "not_internship"
        if not INTERNSHIP_OFFER.search(description):
            return "not_internship"
    qualification_fields = ("min_qualifications", "preferred_qualifications")
    if not description and not any(clean_text(job.get(key)) for key in qualification_fields):
        return "missing_details"
    if not any(valid_job_url(job.get(key)) for key in ("application_url", "source_url")):
        return "invalid_url"
    now = now.astimezone(timezone.utc) if now.tzinfo else now.replace(tzinfo=timezone.utc)
    deadline_fields = ("expires_at", "application_deadline", "valid_through")
    if any(_past_deadline(clean_text(job.get(key)), now) for key in deadline_fields):
        return "expired"
    if _CLOSED.search(description) or _CLOSED.search(title) or re.search(r"\[(?:closed|마감)\]", title, re.I):
        return "closed"
    deadlines = _DEADLINE.findall(description)
    if deadlines and all(_past_deadline(value, now) for value in deadlines):
        return "expired"
    if _past_term(title, clean_text(job.get("location")), now.date()):
        return "past_term"
    return None
