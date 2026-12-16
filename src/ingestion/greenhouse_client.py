from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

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
    qualification_sections,
    unique_labels,
    work_mode,
)
from src.ingestion.snapshot_store import save_job_snapshot
from src.preprocessing.job_requirements import extract_sponsorship_info


GREENHOUSE_JOBS_BASE_URL = "https://boards-api.greenhouse.io/v1/boards"


def _utc_now() -> datetime:
    # Return the current UTC datetime.
    return datetime.now(timezone.utc)


def _utc_filename_timestamp() -> str:
    # Format a UTC datetime for stable file names.
    return _utc_now().strftime("%Y%m%dT%H%M%SZ")


def _slugify(value: str) -> str:
    # Create a filesystem-safe identifier fragment.
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", value.strip().lower())
    return slug.strip("_")


def _build_jobs_url(board_token: str, *, content: bool = True) -> str:
    # Build the Greenhouse jobs list URL for one board token.
    token = board_token.strip()
    url = f"{GREENHOUSE_JOBS_BASE_URL}/{token}/jobs"
    if content:
        url += "?content=true"
    return url


def _extract_posting_date(updated_at: Any) -> str:
    # Convert Greenhouse updated_at into YYYY-MM-DD when possible.
    if updated_at in (None, ""):
        return ""

    text = str(updated_at).strip()

    try:
        # Support timestamps ending with Z as well as timezone offsets.
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return dt.date().isoformat()
    except ValueError:
        return ""


def _extract_metadata_values(job: Dict[str, Any], target_name: str) -> List[str]:
    metadata = job.get("metadata")
    if not isinstance(metadata, list):
        return []

    values = []
    for item in metadata:
        if not isinstance(item, dict) or clean_text(item.get("name")).casefold() != target_name.casefold():
            continue
        value = item.get("value")
        values.extend(value if isinstance(value, list) else [value])
    return unique_labels(values)


def _employment_type(job: Dict[str, Any]) -> str:
    # Some boards mark interns as full-time in Time Type and put the actual
    # internship designation in a separate early-career or job-level field.
    for key in ("Employment Type", "Early Career Time Type", "Job Level", "Time Type"):
        values = _extract_metadata_values(job, key)
        if key in {"Early Career Time Type", "Job Level"}:
            values = [value for value in values if value.casefold() in {"intern", "internship", "co-op"}]
        if values:
            return " | ".join(values)
    return ""


def looks_like_greenhouse_internship(job: Dict[str, Any]) -> bool:
    return has_internship_signal(
        clean_text(job.get("title")), _employment_type(job), str(job.get("content") or ""), is_html=True,
    )


def _location_name(job: Dict[str, Any]) -> str:
    field = job.get("location")
    if isinstance(field, dict):
        field = field.get("name")
    return clean_text(field) if isinstance(field, str) else ""


def _extract_location(job: Dict[str, Any]) -> str:
    locations = [name for name in _extract_metadata_values(job, "Job Posting Location") if not work_mode(name)]
    if not locations:
        locations = [_location_name(job)]
    locations += _extract_metadata_values(job, "Additional Job Post Location")
    labels = [name for name in unique_labels(locations) if not work_mode(name)]
    if labels:
        return " | ".join(labels)

    offices = job.get("offices")
    if not isinstance(offices, list):
        return ""
    office_labels = unique_labels([
        office.get("location") or office.get("name") for office in offices if isinstance(office, dict)
    ])
    return " | ".join(name for name in office_labels if not work_mode(name))


def _extract_team(job: Dict[str, Any]) -> str:
    departments = job.get("departments")
    if not isinstance(departments, list):
        return ""
    labels = unique_labels([dept.get("name") for dept in departments if isinstance(dept, dict)])
    return " | ".join(labels)


def _infer_remote_status(location: str, description: str, title: str) -> str:
    # A city alone is not a work arrangement. Avoid company policy boilerplate
    # and titles such as "Remote Sensing Engineer".
    if re.search(r"\bhybrid\b", location, re.I):
        return "hybrid"
    if re.search(r"\b(?:in[- ]office|on[- ]?site)\b", location, re.I):
        return "onsite"
    if re.search(r"\bremote\b", location, re.I):
        return "remote"
    label = re.search(r"\b(remote|hybrid|on[- ]?site|in[- ]office)(?:[)\]]|$)", title, re.I)
    return work_mode(label.group(1)) if label else ""


def fetch_greenhouse_jobs(
    board_token: str,
    *,
    timeout: float = 60.0,
    limit: Optional[int] = None,
    content: bool = True,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
    retry_backoff_seconds: float = DEFAULT_RETRY_BACKOFF_SECONDS,
) -> List[Dict[str, Any]]:
    # Fetch published Greenhouse jobs for one board token.
    request_url = _build_jobs_url(board_token, content=content)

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
                request_label=f"Greenhouse board '{board_token}'",
                max_attempts=max_attempts,
                backoff_seconds=retry_backoff_seconds,
            )
    except httpx.TimeoutException as exc:
        raise RuntimeError(
            f"Greenhouse request timed out for board '{board_token}'. Try a larger timeout or verify the board token."
        ) from exc
    except httpx.HTTPStatusError as exc:
        raise RuntimeError(
            f"Greenhouse request failed for board '{board_token}' with status {exc.response.status_code}."
        ) from exc
    except httpx.HTTPError as exc:
        raise RuntimeError(f"Greenhouse request failed for board '{board_token}': {exc}") from exc

    if not isinstance(payload, dict):
        raise ValueError("Greenhouse jobs API returned a non-object payload.")

    jobs = payload.get("jobs")
    if not isinstance(jobs, list):
        raise ValueError("Greenhouse jobs API returned a non-list jobs field.")

    normalized_jobs: List[Dict[str, Any]] = [item for item in jobs if isinstance(item, dict)]
    if jobs and not normalized_jobs:
        raise ValueError("Board returned no readable posting objects.")

    if limit is not None:
        normalized_jobs = normalized_jobs[:limit]

    return normalized_jobs


def save_raw_greenhouse_snapshot(
    board_token: str,
    jobs: List[Dict[str, Any]],
    *,
    project_root: Path,
) -> Path:
    # Save fetched Greenhouse jobs as one raw JSON snapshot.
    output_dir = project_root / "data" / "raw" / "greenhouse" / board_token
    output_dir.mkdir(parents=True, exist_ok=True)

    output_path = output_dir / f"jobs_{_utc_filename_timestamp()}.json"
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(jobs, f, indent=2, ensure_ascii=False)

    return output_path


def normalize_greenhouse_job(
    job: Dict[str, Any],
    board_token: str,
    *,
    fetched_at: datetime | None = None,
    freshness_days: int = DEFAULT_JOB_FRESHNESS_DAYS,
    company_name: str | None = None,
) -> Dict[str, Any]:
    # Normalize one Greenhouse job into the current InternLens processed schema.
    source_job_id = clean_text(job.get("id", ""))
    title = clean_text(job.get("title", ""))
    location = _extract_location(job)
    description = html_text(job.get("content"))
    required, preferred = qualification_sections(description, bullets_only=True)
    posting_date = _extract_posting_date(job.get("first_published") or job.get("updated_at"))
    source_url = clean_text(job.get("absolute_url", ""))
    team = _extract_team(job)
    workplace = _extract_metadata_values(job, "Workplace Type") or _extract_metadata_values(job, "Job Posting Location")
    remote_status = work_mode(workplace[0]) if len(workplace) == 1 else ""
    if not remote_status:
        remote_status = _infer_remote_status(_location_name(job) or location, description, title)

    return {
        "job_id": f"greenhouse_{_slugify(board_token)}_{source_job_id}",
        "source": "greenhouse",
        "source_site": board_token.strip(),
        "source_job_id": source_job_id,
        "company": clean_text(company_name) or board_token.strip(),
        "title": title,
        "location": location,
        "description": description,
        "min_qualifications": required,
        "preferred_qualifications": preferred,
        "posting_date": posting_date,
        "sponsorship_info": extract_sponsorship_info(description),
        "employment_type": _employment_type(job),
        "source_url": source_url,
        "application_url": source_url,
        "remote_status": remote_status,
        "team": team,
        "department": team,
    } | build_freshness_fields(fetched_at=fetched_at, freshness_days=freshness_days)


def save_processed_greenhouse_jobs(
    board_token: str,
    jobs: List[Dict[str, Any]],
    *,
    project_root: Path,
    freshness_days: int = DEFAULT_JOB_FRESHNESS_DAYS,
    company_name: str | None = None,
) -> List[Path]:
    # Normalize each Greenhouse job and save it under a source/site-specific folder.
    output_dir = project_root / "data" / "processed" / "jobs" / "greenhouse" / board_token
    fetched_at = _utc_now()
    normalized_jobs = [
        normalize_greenhouse_job(
            job,
            board_token,
            fetched_at=fetched_at,
            freshness_days=freshness_days,
            company_name=company_name,
        )
        for job in jobs
    ]
    return save_job_snapshot(output_dir, normalized_jobs, project_root=project_root)
