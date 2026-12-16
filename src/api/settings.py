from __future__ import annotations

import os
from pathlib import Path
from typing import List


DEFAULT_CORS_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]
PROCESSED_JOBS_DIR = "data/processed/jobs"
ACQUIRED_JOBS_DIR = "data/acquired/jobs"
SAMPLE_JOBS_DIR = "data/sample_jobs"
SAMPLE_PROFILE = "data/processed/candidate_profile_example.json"
SAMPLE_FEEDBACK = "data/feedback/sample_feedback.json"


def default_jobs_dir(project_root: Path) -> str:
    """Prefer a published acquisition over the legacy corpus at startup."""
    acquired = project_root / ACQUIRED_JOBS_DIR
    if acquired.is_dir() and (acquired.parent / "report.json").is_file():
        return ACQUIRED_JOBS_DIR
    return PROCESSED_JOBS_DIR


DEFAULT_JOBS_DIR = default_jobs_dir(Path(__file__).resolve().parents[2])


def env_list(name: str, default: List[str]) -> List[str]:
    raw_value = os.getenv(name, "")
    if not raw_value.strip():
        return list(default)
    return [item.strip() for item in raw_value.split(",") if item.strip()]


def env_value(name: str, default: str) -> str:
    raw_value = os.getenv(name, "")
    return raw_value.strip() or default


def resolve_project_path(project_root: Path, value: str | Path) -> Path:
    path = Path(value)
    if path.is_absolute():
        return path
    return project_root / path


def resolve_sample_file(project_root: Path, value: str, sample: str) -> Path:
    """HTTP callers can request the bundled example or provide their data inline."""
    expected = project_root / sample
    if resolve_project_path(project_root, value) != expected:
        label = "Feedback" if sample == SAMPLE_FEEDBACK else "Candidate profile"
        raise FileNotFoundError(f"{label} file not found. Use the sample or submit inline data.")
    return expected


def resolve_jobs_directory(project_root: Path, value: str, configured_dir: str) -> Path:
    """Accept only the configured corpus, the sample corpus and their subdirectories."""
    candidate = resolve_project_path(project_root, value)
    for root in (resolve_project_path(project_root, configured_dir), project_root / SAMPLE_JOBS_DIR):
        # Check lexical containment before resolving any caller-supplied absolute path.
        if not candidate.is_relative_to(root) or ".." in candidate.relative_to(root).parts:
            continue
        try:
            resolved = candidate.resolve()
            if resolved.is_relative_to(root.resolve()):
                return resolved
        except (OSError, RuntimeError, ValueError):
            break
    raise FileNotFoundError("Job directory not found. Use the configured corpus or sample jobs.")
