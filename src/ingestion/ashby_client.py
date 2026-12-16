"""Ashby's public board API. Only explicitly listed postings are public."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

import httpx

from src.ingestion.http_retry import get_json_with_retry
from src.ingestion.job_freshness import build_freshness_fields
from src.ingestion.posting_fields import clean_text, html_text, qualification_sections, unique_labels, work_mode
from src.preprocessing.job_requirements import extract_sponsorship_info


BOARD_URL = "https://api.ashbyhq.com/posting-api/job-board"
_QUALIFICATION_HEADINGS = {
    "what you need": "requirements",
    "what you'll need": "requirements",
    "what makes you a good fit": "requirements",
    "what makes you a strong fit": "requirements",
    "what makes you a great fit": "requirements",
    "skills you'll need to bring": "requirements",
    "nice to haves": "preferred",
    "nice-to-haves": "preferred",
    "preferred skills & experience": "preferred",
    "compensation": "benefits",
    "what you get": "benefits",
    "perks & benefits": "benefits",
    "about this role": "about us",
}


def _validate_board(board: str) -> None:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", board):
        raise ValueError("Invalid Ashby board name.")


def _posting_id(raw: dict, board: str) -> str:
    # The API documents jobUrl even for responses without a separate id.
    url = urlsplit(clean_text(raw.get("jobUrl")))
    parts = url.path.strip("/").split("/")
    if (
        url.scheme != "https" or url.netloc.lower() != "jobs.ashbyhq.com"
        or len(parts) != 2 or parts[0].lower() != board.lower()
        or not re.fullmatch(r"[A-Za-z0-9_-]+", parts[1])
        or (raw.get("id") and raw["id"] != parts[1])
    ):
        raise ValueError(f"Invalid Ashby posting URL or identifier on board {board}.")
    return parts[1]


def fetch_ashby_jobs(board: str, *, timeout: float = 60.0) -> list[dict]:
    _validate_board(board)
    with httpx.Client(timeout=timeout, headers={"Accept": "application/json", "User-Agent": "InternLens/0.1"}) as client:
        payload = get_json_with_retry(client, f"{BOARD_URL}/{board}", request_label=f"Ashby board '{board}'")
    if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
        raise ValueError(f"Invalid Ashby jobs response for board {board}.")
    listed = []
    for job in payload["jobs"]:
        if not isinstance(job, dict) or not isinstance(job.get("isListed"), bool):
            raise ValueError(f"Missing or invalid Ashby listing visibility on board {board}.")
        if not job["isListed"]:
            continue
        if not isinstance(job.get("title"), str) or not job["title"].strip():
            raise ValueError(f"Missing Ashby title on board {board}.")
        _posting_id(job, board)
        listed.append(job)
    return listed


def _location(item: dict) -> str:
    label = clean_text(item.get("location"))
    if label and not work_mode(label):
        return re.sub(r"^(?:hybrid|remote|on[- ]?site)\s+-\s+", "", label, flags=re.I)
    # Secondary addresses can be either direct or wrapped in postalAddress.
    address = item.get("address") or {}
    if not isinstance(address, dict):
        return ""
    postal = address.get("postalAddress") or address
    if not isinstance(postal, dict):
        return ""
    return ", ".join(unique_labels([postal.get(k) for k in ("addressLocality", "addressRegion", "addressCountry")]))


def _qualifications(description: str) -> tuple[str, str]:
    # Map recurring board headings to the shared extractor's vocabulary.
    lines = []
    for line in description.splitlines():
        heading = line.strip().casefold().replace("’", "'").rstrip(":")
        if heading.startswith(("education: ", "skills: ")):
            line = "- " + line
        lines.append(_QUALIFICATION_HEADINGS.get(heading, line))
    has_bullets = any(line.lstrip().startswith(("-", "•", "*")) for line in lines)
    return qualification_sections("\n".join(lines), bullets_only=has_bullets)


def _utc(timestamp: str) -> datetime:
    if not isinstance(timestamp, str):
        raise ValueError("Expected an ISO timestamp in Ashby data.")
    parsed = datetime.fromisoformat(timestamp)
    return parsed.astimezone(timezone.utc) if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def normalize_ashby_job(raw: dict, *, board: str, company_name: str, fetched_at: str) -> dict:
    _validate_board(board)
    if raw.get("isListed") is not True:
        raise ValueError("Cannot normalize an unlisted Ashby posting.")
    job_id = _posting_id(raw, board)
    description = (raw.get("descriptionPlain") or "").strip() or html_text(raw.get("descriptionHtml"))
    required, preferred = _qualifications(description)
    locations = [_location(raw)]
    locations.extend(_location(item) for item in raw.get("secondaryLocations") or [] if isinstance(item, dict))
    department = clean_text(raw.get("department"))
    published = raw.get("publishedAt")
    freshness = build_freshness_fields(fetched_at=_utc(fetched_at))
    deadline = raw.get("applicationDeadline") or raw.get("applicationDeadlineAt")
    if deadline:
        cutoff = _utc(deadline)
        if len(deadline) == 10:  # Date-only deadlines include the advertised day.
            cutoff += timedelta(days=1)
        freshness["application_deadline"] = deadline
        freshness["expires_at"] = min(cutoff, _utc(freshness["expires_at"])).isoformat()

    source_url = raw["jobUrl"].strip()
    application_url = clean_text(raw.get("applyUrl")) or source_url
    apply = urlsplit(application_url)
    source_path = urlsplit(source_url).path.rstrip("/")
    if (
        apply.scheme != "https" or apply.netloc.lower() != "jobs.ashbyhq.com"
        or not apply.path.startswith(source_path + "/")
    ):
        application_url = source_url
    # isRemote is true for hybrid jobs too. Only expose a specific work mode
    # when the board actually supplies it.
    mode_label = clean_text(raw.get("location")).partition(" - ")[0]
    mode = work_mode(clean_text(raw.get("workplaceType"))) or work_mode(mode_label)
    return {
        "job_id": f"ashby_{board.lower()}_{job_id}",
        "source": "ashby",
        "source_site": board,
        "source_job_id": job_id,
        "company": clean_text(company_name) or board,
        "title": clean_text(raw["title"]),
        "location": " | ".join(unique_labels(locations)),
        "remote_status": mode,
        "description": description,
        "min_qualifications": required,
        "preferred_qualifications": preferred,
        "posting_date": _utc(published).date().isoformat() if published else "",
        "sponsorship_info": extract_sponsorship_info(description),
        "employment_type": clean_text(raw.get("employmentType")),
        "source_url": source_url,
        "application_url": application_url,
        "department": department,
        "team": clean_text(raw.get("team")) or department,
        **freshness,
    }
