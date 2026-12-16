"""Shared recommendation workflow for the CLI and HTTP adapters."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from src.ranking.baseline_scorer import rank_jobs
from src.ranking.feedback_reranker import apply_feedback_reranking
from src.ranking.output_filters import filter_results_for_output, truncate_results


@dataclass(frozen=True)
class Shortlist:
    total_jobs_scored: int
    reranking_applied: bool
    visible_jobs: list[dict[str, Any]]
    results: list[dict[str, Any]]


def build_shortlist(
    profile: dict[str, Any],
    jobs: list[dict[str, Any]],
    *,
    feedback_profile: dict[str, Any] | None = None,
    eligible_only: bool = False,
    applyable_only: bool = False,
    suppress_similar_results: bool = False,
    excluded_job_ids: set[str] | None = None,
    top_k: int | None = None,
) -> Shortlist:
    """Keep the full filtered set for summaries and truncate only the displayed results."""
    ranked = rank_jobs(profile, jobs)
    if feedback_profile is not None:
        ranked = apply_feedback_reranking(ranked, jobs, feedback_profile)

    visible = filter_results_for_output(
        ranked,
        eligible_only=eligible_only,
        applyable_only=applyable_only,
        suppress_similar=suppress_similar_results,
    )
    if excluded_job_ids:
        visible = [job for job in visible if job["job_id"] not in excluded_job_ids]
    return Shortlist(
        total_jobs_scored=len(ranked),
        reranking_applied=feedback_profile is not None,
        visible_jobs=visible,
        results=truncate_results(visible, top_k),
    )
