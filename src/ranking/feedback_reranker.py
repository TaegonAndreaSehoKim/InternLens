from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

from src.ranking.baseline_scorer import ranking_sort_key
from src.ranking.priority import priority_label
from src.ranking.signals import extract_skills, extract_skills_v4, role_tokens


VALID_FEEDBACK_LABELS = {"applied", "saved", "skipped"}

# Positive feedback boosts similar jobs, while skipped feedback lowers them.
FEEDBACK_WEIGHTS = {
    "applied": 1.0,
    "saved": 0.5,
    "skipped": -0.75,
}

# Generic role words alone should not spread feedback between unrelated teams.
GENERIC_ROLE_TOKENS = {"engineer", "scientist", "research", "role", "position"}

MAX_FEEDBACK_EXPLANATIONS = 3
MAX_FEEDBACK_POINTS = 15.0


def _normalize_text(text: str) -> str:
    """Normalize free text for simple token-based comparisons."""
    return " ".join(text.lower().strip().split())


def _job_features(job: Dict[str, Any], *, v4: bool = False) -> Dict[str, Set[str]]:
    text = " | ".join(str(job.get(field, "")) for field in (
        "title", "min_qualifications", "preferred_qualifications", "description",
    ))
    return {
        "title_tokens": role_tokens(job["title"]) - GENERIC_ROLE_TOKENS,
        "skill_tokens": extract_skills_v4(text) if v4 else extract_skills(text),
    }


def normalize_feedback_profile(feedback: Dict[str, Any]) -> Dict[str, Any]:
    """Validate and normalize feedback data from either file or inline payload."""
    if "profile_id" not in feedback:
        raise ValueError("Feedback data must include 'profile_id'.")

    events = feedback.get("events", [])
    if not isinstance(events, list):
        raise ValueError("'events' must be a list.")

    normalized_events = []
    for event in events:
        if "job_id" not in event or "feedback_label" not in event:
            raise ValueError("Each feedback event must include 'job_id' and 'feedback_label'.")

        label = _normalize_text(str(event["feedback_label"]))
        if label not in VALID_FEEDBACK_LABELS:
            raise ValueError(f"Unsupported feedback label: {label}")

        normalized_events.append(
            {
                "job_id": str(event["job_id"]).strip(),
                "feedback_label": label,
            }
        )

    return {
        "profile_id": str(feedback["profile_id"]).strip(),
        "events": normalized_events,
    }


def load_feedback_profile(file_path: str | Path) -> Dict[str, Any]:
    """Load and validate a simple feedback JSON file."""
    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(f"Feedback file not found: {path}")

    with path.open("r", encoding="utf-8") as f:
        feedback = json.load(f)

    return normalize_feedback_profile(feedback)


def build_feedback_lookup(
    jobs: List[Dict[str, Any]],
    feedback_profile: Dict[str, Any],
    *, v4: bool = False,
) -> Dict[str, Dict[str, Any]]:
    """Join feedback events with known jobs and cache comparison features."""
    job_lookup = {job["job_id"]: job for job in jobs}
    feedback_lookup: Dict[str, Dict[str, Any]] = {}

    for event in feedback_profile["events"]:
        job_id = event["job_id"]
        if job_id not in job_lookup:
            # Ignore feedback tied to jobs outside the current corpus.
            continue

        job = job_lookup[job_id]
        feedback_lookup[job_id] = {
            "feedback_label": event["feedback_label"],
            "job_title": job["title"],
            **_job_features(job, v4=v4),
        }

    return feedback_lookup


def _safe_ratio(numerator: int, denominator: int) -> float:
    """Return a safe ratio without raising on empty denominators."""
    if denominator <= 0:
        return 0.0
    return numerator / denominator


def _compute_similarity_details(
    current: Dict[str, Set[str]],
    feedback_job: Dict[str, Any],
) -> Tuple[float, List[str], List[str]]:
    """Compare the same normalized features on both sides of each pair."""
    title_overlap = sorted(current["title_tokens"] & feedback_job["title_tokens"])
    skill_overlap = sorted(current["skill_tokens"] & feedback_job["skill_tokens"])

    title_score = _safe_ratio(len(title_overlap), len(feedback_job["title_tokens"]))
    skill_score = _safe_ratio(len(skill_overlap), len(feedback_job["skill_tokens"]))
    return (0.4 * title_score) + (0.6 * skill_score), title_overlap, skill_overlap


def compute_feedback_adjustment(
    current_job: Dict[str, Any],
    feedback_lookup: Dict[str, Dict[str, Any]],
    *,
    base_score: float | None = None,
    ceiling: float = 100.0,
    v4: bool = False,
) -> Tuple[float, List[Dict[str, Any]]]:
    """Aggregate reranking adjustments and collect explanation snippets."""
    total_similarity = 0.0
    weighted_sum = 0.0
    explanations: List[Dict[str, Any]] = []
    if not feedback_lookup:
        return 0.0, explanations
    current_features = _job_features(current_job, v4=v4)

    for feedback_job_id, feedback_job in feedback_lookup.items():
        # Do not use a job's own feedback event to rerank itself.
        if current_job["job_id"] == feedback_job_id:
            continue

        similarity, title_overlap, skill_overlap = _compute_similarity_details(
            current_features,
            feedback_job,
        )
        if similarity <= 0:
            continue

        raw_contribution = similarity * FEEDBACK_WEIGHTS[feedback_job["feedback_label"]]
        total_similarity += similarity
        weighted_sum += raw_contribution
        explanations.append(
            {
                "source_job_id": feedback_job_id,
                "source_job_title": feedback_job["job_title"],
                "feedback_label": feedback_job["feedback_label"],
                "similarity": round(similarity, 3),
                "adjustment": raw_contribution,
                "shared_title_tokens": title_overlap,
                "shared_skill_tokens": skill_overlap,
            }
        )

    # Keep weak matches proportional. Once evidence adds up to a full match,
    # use a similarity-weighted average so long histories cannot swamp fit.
    scale = MAX_FEEDBACK_POINTS / max(1.0, total_similarity)
    if base_score is not None:
        if weighted_sum > 0:
            scale = min(scale, max(0, ceiling - base_score) / weighted_sum)
        elif weighted_sum < 0:
            scale = min(scale, -base_score / weighted_sum)

    explanations.sort(key=lambda item: abs(item["adjustment"]), reverse=True)
    strongest = explanations[:MAX_FEEDBACK_EXPLANATIONS]
    for item in strongest:
        item["adjustment"] = round(item["adjustment"] * scale, 2)
    return round(weighted_sum * scale, 2), strongest


def apply_feedback_reranking(
    ranked_jobs: List[Dict[str, Any]],
    jobs: List[Dict[str, Any]],
    feedback_profile: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Attach feedback-based score adjustments and return a reranked list."""
    v4 = bool(ranked_jobs and ranked_jobs[0].get("scoring_version") == "v4")
    feedback_lookup = build_feedback_lookup(jobs, feedback_profile, v4=v4)
    postings = {job["job_id"]: job for job in jobs}

    reranked_results = []
    for ranked_job in ranked_jobs:
        # Ranked results omit the description and qualification fields.
        posting = postings.get(ranked_job["job_id"], ranked_job)
        base = ranked_job.get("priority_score", ranked_job["score"])
        adjustment, explanations = compute_feedback_adjustment(
            posting, feedback_lookup, base_score=base,
            ceiling=ranked_job.get("priority_ceiling", 100), v4=v4,
        )
        updated_job = dict(ranked_job)
        updated_job["feedback_adjustment"] = adjustment
        updated_job["reranked_score"] = round(base + adjustment, 2)
        if "priority_score" in ranked_job:
            updated_job.update(priority_label(updated_job["reranked_score"]))
            updated_job["priority_factors"] = {**ranked_job["priority_factors"], "feedback": adjustment}
        updated_job["feedback_explanations"] = explanations
        reranked_results.append(updated_job)

    return sorted(reranked_results, key=ranking_sort_key)
