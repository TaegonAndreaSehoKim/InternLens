"""Fetch a public ATS board and admit only actionable internship listings."""

from __future__ import annotations

import gzip
import json
import re
from collections import Counter
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

from src.ingestion.admission import may_be_internship, rejection_reason, valid_job_url
from src.ingestion.ashby_client import fetch_ashby_jobs, normalize_ashby_job
from src.ingestion.board_plan import Board
from src.ingestion.greenhouse_client import fetch_greenhouse_jobs, normalize_greenhouse_job
from src.ingestion.lever_client import fetch_lever_postings, normalize_lever_posting
from src.ingestion.posting_fields import clean_text


def _employer(name: str) -> str:
    # Public boards sometimes append the name of their recruiting campaign.
    cleaned = re.sub(
        r"\s+(?:co-op opportunities|job ads|university jobs|internships?|early career(?: - .+)? \d{4})$",
        "", name, flags=re.I,
    )
    return cleaned.strip() or name


def _candidate(raw: dict, provider: str) -> bool:
    if provider == "greenhouse":
        return may_be_internship(raw.get("title"), str(raw.get("metadata")), raw.get("content"))
    if provider == "lever":
        description = raw.get("descriptionPlain") or raw.get("descriptionBodyPlain") or raw.get("description") or raw.get("descriptionBody")
        return may_be_internship(raw.get("text"), (raw.get("categories") or {}).get("commitment"), description)
    return may_be_internship(raw.get("title"), raw.get("employmentType"),
                             raw.get("descriptionPlain") or raw.get("descriptionHtml"))


def _normalize(raw: dict, board: Board, now: datetime) -> dict:
    if board.provider == "ashby":
        return normalize_ashby_job(raw, board=board.board, company_name=board.company_name, fetched_at=now.isoformat())
    if board.provider == "lever":
        return normalize_lever_posting(raw, board.board, company_name=board.company_name, fetched_at=now)
    company = board.company_name
    if board.origin != "registry":
        company = _employer(clean_text(raw.get("company_name"))) or company
    job = normalize_greenhouse_job(raw, board.board, company_name=company, fetched_at=now)
    deadline = clean_text(raw.get("application_deadline"))
    if deadline:
        job["application_deadline"] = deadline
        try:
            cutoff = datetime.fromisoformat(deadline.replace("Z", "+00:00"))
        except ValueError:
            return job
        if len(deadline) == 10:
            cutoff += timedelta(days=1)
        if not cutoff.tzinfo:
            cutoff = cutoff.replace(tzinfo=timezone.utc)
        if cutoff < datetime.fromisoformat(job["expires_at"]):
            job["expires_at"] = cutoff.astimezone(timezone.utc).isoformat()
    return job


def fetch_board(board: Board, *, now: datetime, timeout: float, raw_dir: Path) -> tuple[dict, list[dict]]:
    fetch = {"ashby": fetch_ashby_jobs, "lever": fetch_lever_postings, "greenhouse": fetch_greenhouse_jobs}
    stats = asdict(board)
    try:
        rows = fetch[board.provider](board.board, timeout=timeout)
    except (httpx.HTTPError, ValueError, RuntimeError, OSError) as error:
        return {**stats, "error": str(error)[:350]}, []

    accepted = []
    rejected = Counter()
    title_field = "text" if board.provider == "lever" else "title"
    for raw in rows:
        if (not isinstance(raw.get(title_field), str) or not raw[title_field].strip()
                or (board.provider != "ashby" and not clean_text(raw.get("id")))):
            rejected["malformed"] += 1
            continue
        try:
            if not _candidate(raw, board.provider):
                rejected["not_internship"] += 1
                continue
            job = _normalize(raw, board, now)
            reason = rejection_reason(job, now=now)
        except (AttributeError, TypeError, ValueError, KeyError, OverflowError):
            rejected["malformed"] += 1
            continue
        if reason:
            rejected[reason] += 1
            continue
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,160}", job["job_id"]):
            rejected["missing_identity"] += 1
            continue
        for key in ("application_url", "source_url"):
            if not valid_job_url(job.get(key)):
                job[key] = ""
        accepted.append(job)

    stats.update(scanned=len(rows), admitted=len(accepted), rejected=dict(rejected))
    if accepted:
        stats["company_name"] = accepted[0]["company"]
    if rows and rejected["malformed"] == len(rows):
        return {**stats, "error": "No readable postings on board."}, []
    # Archive only official responses. Never persist the third-party feed.
    target = raw_dir / board.provider / f"{board.board}.json.gz"
    target.parent.mkdir(exist_ok=True, parents=True)
    with gzip.open(target, "wt", encoding="utf-8", compresslevel=1) as output:
        json.dump(rows, output, ensure_ascii=False, allow_nan=False)
    return stats, accepted
