from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx

from src.ingestion.http_retry import (
    DEFAULT_MAX_ATTEMPTS,
    DEFAULT_RETRY_BACKOFF_SECONDS,
    get_json_with_retry,
)
from src.ingestion.job_freshness import DEFAULT_JOB_FRESHNESS_DAYS, build_freshness_fields
from src.ingestion.posting_fields import (
    clean_text,
    has_internship_signal,
    html_text,
    qualification_kind,
    qualification_sections,
    unique_labels,
    work_mode,
)
from src.ingestion.snapshot_store import save_job_snapshot
from src.preprocessing.job_requirements import extract_sponsorship_info


LEVER_POSTINGS_BASE_URL = "https://api.lever.co/v0/postings"


def _utc_now() -> datetime:
    # Return the current UTC datetime.
    return datetime.now(timezone.utc)


def _utc_now_iso() -> str:
    # Return the current UTC timestamp in ISO format.
    return _utc_now().isoformat()


def _utc_filename_timestamp() -> str:
    # Format a UTC datetime for stable file names.
    return _utc_now().strftime("%Y%m%dT%H%M%SZ")


def _slugify(value: str) -> str:
    # Create a filesystem-safe identifier fragment.
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", value.strip().lower())
    return slug.strip("_")


def _build_request_url(site_name: str) -> str:
    # Build the Lever postings API URL for one site.
    normalized_site = site_name.strip()
    return f"{LEVER_POSTINGS_BASE_URL}/{normalized_site}?mode=json"


def _extract_posting_date(created_at_ms: Any) -> str:
    # Convert Lever millisecond timestamp into YYYY-MM-DD.
    if created_at_ms in (None, ""):
        return ""

    try:
        timestamp_ms = int(created_at_ms)
        dt = datetime.fromtimestamp(timestamp_ms / 1000, tz=timezone.utc)
        return dt.strftime("%Y-%m-%d")
    except (TypeError, ValueError, OSError):
        return ""


def _extract_categories(posting: Dict[str, Any]) -> Dict[str, Any]:
    # Safely return the categories object when present.
    categories = posting.get("categories", {})
    if isinstance(categories, dict):
        return categories
    return {}


def _description(posting: Dict[str, Any]) -> str:
    for key in ("descriptionPlain", "descriptionBodyPlain"):
        text = str(posting.get(key) or "").strip()
        if text:
            return text.replace("\\r\\n", "\n").replace("\\n", "\n").replace("\\r", "\n")
    return html_text(posting.get("description") or posting.get("descriptionBody"))


def looks_like_lever_internship(posting: Dict[str, Any]) -> bool:
    return has_internship_signal(
        clean_text(posting.get("text")),
        clean_text(_extract_categories(posting).get("commitment")),
        _description(posting),
    )


def _extract_qualification_sections(posting: Dict[str, Any], description: str) -> Tuple[str, str]:
    sections: dict[str, list[str]] = {"required": [], "preferred": []}
    raw_lists = posting.get("lists")
    if isinstance(raw_lists, list):
        for item in raw_lists:
            if not isinstance(item, dict):
                continue
            kind = qualification_kind(item.get("text", ""), structured=True)
            if not kind:
                continue
            for key in ("contentPlain", "plainText", "content"):
                content = html_text(item.get(key))
                if content:
                    sections[kind].append(content)
                    break

    # A structured section can be present for just one of the two fields.
    required, preferred = qualification_sections(description)
    return "\n\n".join(sections["required"]) or required, "\n\n".join(sections["preferred"]) or preferred


def fetch_lever_postings(
    site_name: str,
    *,
    timeout: float = 60.0,
    limit: Optional[int] = None,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
    retry_backoff_seconds: float = DEFAULT_RETRY_BACKOFF_SECONDS,
) -> List[Dict[str, Any]]:
    # Fetch published Lever postings for a single site.
    request_url = _build_request_url(site_name)

    try:
        with httpx.Client(
            timeout=httpx.Timeout(timeout),
            headers={
                "Accept": "application/json",
                "User-Agent": "InternLens/0.1",
            },
            follow_redirects=True,
        ) as client:
            payload = get_json_with_retry(
                client,
                request_url,
                request_label=f"Lever site '{site_name}'",
                max_attempts=max_attempts,
                backoff_seconds=retry_backoff_seconds,
            )
    except httpx.TimeoutException as exc:
        raise RuntimeError(
            f"Lever request timed out for site '{site_name}'. Try a larger timeout or verify the site name."
        ) from exc
    except httpx.HTTPStatusError as exc:
        raise RuntimeError(
            f"Lever request failed for site '{site_name}' with status {exc.response.status_code}."
        ) from exc
    except httpx.HTTPError as exc:
        raise RuntimeError(f"Lever request failed for site '{site_name}': {exc}") from exc

    if not isinstance(payload, list):
        raise ValueError("Lever postings API returned a non-list payload.")

    postings: List[Dict[str, Any]] = [item for item in payload if isinstance(item, dict)]
    if payload and not postings:
        raise ValueError("Board returned no readable posting objects.")

    if limit is not None:
        postings = postings[:limit]

    return postings


def _hash_payload(payload: Dict[str, Any]) -> str:
    # Create a stable hash for one raw source payload.
    serialized = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def save_raw_lever_snapshot(
    site_name: str,
    postings: List[Dict[str, Any]],
    *,
    project_root: Path,
) -> Path:
    # Save the fetched Lever postings as one raw JSON snapshot.
    output_dir = project_root / "data" / "raw" / "lever" / site_name
    output_dir.mkdir(parents=True, exist_ok=True)

    output_path = output_dir / f"jobs_{_utc_filename_timestamp()}.json"
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(postings, f, indent=2, ensure_ascii=False)

    return output_path


def normalize_lever_posting(
    posting: Dict[str, Any],
    site_name: str,
    *,
    fetched_at: datetime | None = None,
    freshness_days: int = DEFAULT_JOB_FRESHNESS_DAYS,
    company_name: str | None = None,
) -> Dict[str, Any]:
    # Normalize one Lever posting into the current InternLens processed schema.
    categories = _extract_categories(posting)

    source_job_id = clean_text(posting.get("id", ""))
    title = clean_text(posting.get("text", ""))
    company = clean_text(company_name) or site_name.strip()
    department = clean_text(categories.get("department", ""))
    primary = categories.get("location")
    primary = clean_text(primary) if isinstance(primary, str) else ""
    other_locations = categories.get("allLocations")
    locations = unique_labels([primary, *(other_locations if isinstance(other_locations, list) else [])])
    location = " | ".join(name for name in locations if not work_mode(name)) or clean_text(posting.get("country"))
    description = _description(posting)
    min_qualifications, preferred_qualifications = _extract_qualification_sections(posting, description)
    employment_type = clean_text(categories.get("commitment"))
    remote_status = work_mode(clean_text(posting.get("workplaceType"))) or work_mode(primary)
    posting_date = _extract_posting_date(posting.get("createdAt"))
    source_url = clean_text(posting.get("hostedUrl", ""))
    application_url = clean_text(posting.get("applyUrl", ""))

    return {
        "job_id": f"lever_{_slugify(site_name)}_{source_job_id}",
        "source": "lever",
        "source_site": site_name.strip(),
        "source_job_id": source_job_id,
        "company": company,
        "title": title,
        "location": location,
        "description": description,
        "min_qualifications": min_qualifications,
        "preferred_qualifications": preferred_qualifications,
        "posting_date": posting_date,
        "sponsorship_info": extract_sponsorship_info("\n".join([description, min_qualifications, preferred_qualifications])),
        "employment_type": employment_type,
        "source_url": source_url,
        "application_url": application_url,
        "remote_status": remote_status,
        "team": clean_text(categories.get("team", "")) or department,
        "department": department,
    } | build_freshness_fields(fetched_at=fetched_at, freshness_days=freshness_days)


def save_processed_lever_postings(
    site_name: str,
    postings: List[Dict[str, Any]],
    *,
    project_root: Path,
    freshness_days: int = DEFAULT_JOB_FRESHNESS_DAYS,
    company_name: str | None = None,
) -> List[Path]:
    # Normalize each Lever posting and save it under a source/site-specific folder.
    output_dir = project_root / "data" / "processed" / "jobs" / "lever" / site_name
    fetched_at = _utc_now()
    normalized_jobs = [
        normalize_lever_posting(
            posting,
            site_name,
            fetched_at=fetched_at,
            freshness_days=freshness_days,
            company_name=company_name,
        )
        for posting in postings
    ]
    return save_job_snapshot(output_dir, normalized_jobs, project_root=project_root)
