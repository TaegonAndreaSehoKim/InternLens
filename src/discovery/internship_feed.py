"""Find board candidates from Simplify and Pitt CSC's public internship directory.

The directory is only a source of board identifiers. Fetch and verify positions
from the employer's ATS separately. No directory rows or links are persisted.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from urllib.parse import urlsplit

import httpx

from src.preprocessing.internship_signals import INTERNSHIP_LABEL


# https://github.com/SimplifyJobs/Summer2027-Internships
# GitHub's repository ID survives the directory's seasonal name changes.
FEED_URL = "https://api.github.com/repositories/266417772/contents/.github/scripts/listings.json"
MAX_FEED_BYTES = 32 * 1024 * 1024
_HOSTS = {
    "boards.greenhouse.io": "greenhouse",
    "job-boards.greenhouse.io": "greenhouse",
    "jobs.lever.co": "lever",
    "jobs.ashbyhq.com": "ashby",
}
_BOARD = r"/([A-Za-z0-9][A-Za-z0-9_-]{0,79})"
_UUID = r"([a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12})"
_PATHS = {
    "greenhouse": re.compile(_BOARD + r"/jobs/([0-9]{1,20})/?"),
    "lever": re.compile(_BOARD + "/" + _UUID + r"(?:/apply)?/?"),
    "ashby": re.compile(_BOARD + "/" + _UUID + r"(?:/application)?/?"),
}
_RESERVED = re.compile(r"api|embed|job_app|job_board|con|prn|aux|nul|com[1-9]|lpt[1-9]", re.I)
_DATA_ROLE = re.compile(
    r"\b(?:data (?:engineer(?:ing)?|infra(?:structure)?|warehouse|platform|analyst|analysis|analytics)"
    r"|business (?:intelligence|analytics)|(?:analytics|bi) engineer(?:ing)?|etl)\b",
    re.I,
)


def is_data_internship_title(title: object) -> bool:
    """Identify explicit data engineering or analytics internships for coverage checks."""
    # The directory groups AI, ML and data together. Only an explicit
    # internship title should influence the data engineering/analytics rotation.
    if not isinstance(title, str) or len(title) > 400 or not INTERNSHIP_LABEL.search(title):
        return False
    return bool(_DATA_ROLE.search(" ".join(title.replace("-", " ").split())))


def _posting_key(url: object) -> tuple[str, str, str] | None:
    # Never request a directory-provided URL. Even a recognized host must have
    # a real posting path, without a port, userinfo or encoded path separator.
    if not isinstance(url, str) or len(url) > 4096 or not url.isprintable():
        return None
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    provider = _HOSTS.get(parts.netloc.lower())
    if parts.scheme != "https" or provider is None:
        return None
    match = _PATHS[provider].fullmatch(parts.path)
    if not match or _RESERVED.fullmatch(match[1]):
        return None
    return provider, match[1], match[2].lower()


def _timestamp(value: object) -> int:
    return value if type(value) is int and value > 0 else 0


def _board_candidates(rows: object) -> list[dict]:
    if not isinstance(rows, list):
        raise ValueError("Expected a JSON array from the internship directory.")

    # URLs with tracking parameters or application suffixes refer to the same
    # opening. An explicit closure wins when timestamps are tied.
    latest = {}
    for row in rows:
        if not isinstance(row, dict) or type(row.get("active")) is not bool:
            continue
        posting = _posting_key(row.get("url"))
        company = row.get("company_name")
        if not posting or not isinstance(company, str):
            continue
        company = " ".join(company.split())
        if not company or len(company) > 160 or not company.isprintable():
            continue
        provider, board, job_id = posting
        key = provider, board.lower(), job_id
        closed = not row["active"] or row.get("is_visible") is not True
        posted = _timestamp(row.get("date_posted"))
        updated = _timestamp(row.get("date_updated")) or posted
        record = (updated, closed, posted, board, company, is_data_internship_title(row.get("title")))
        if key not in latest or record > latest[key]:
            latest[key] = record

    boards = defaultdict(list)
    for (provider, slug, _), (_, closed, posted, board, company, data_role) in latest.items():
        if not closed:
            boards[provider, slug].append((posted, board, company, data_role))

    # Favor distinct open postings, then recent additions. Keep original case
    # because some ATS APIs treat the board token as case sensitive.
    ranked = []
    for (provider, slug), jobs in boards.items():
        newest, board, company, _ = max(jobs)
        candidate = {"provider": provider, "board": board, "company_name": company, "count": len(jobs)}
        candidate["data_internship"] = any(data_role for _, _, _, data_role in jobs)
        ranked.append(((-len(jobs), -newest, provider, slug), candidate))
    return [item for _, item in sorted(ranked)]


def discover_boards(*, timeout: float) -> list[dict]:
    """Read the directory once and return ranked, unverified ATS board leads."""
    headers = {"Accept": "application/vnd.github.raw+json", "User-Agent": "InternLens-Discovery/1.0"}
    data = bytearray()
    with httpx.stream("GET", FEED_URL, headers=headers, timeout=timeout, follow_redirects=False) as response:
        response.raise_for_status()
        for chunk in response.iter_bytes(chunk_size=65536):
            if len(data) + len(chunk) > MAX_FEED_BYTES:
                raise ValueError("Internship directory exceeded the download limit.")
            data.extend(chunk)
    return _board_candidates(json.loads(data))
