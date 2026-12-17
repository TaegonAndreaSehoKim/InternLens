"""Shared recommendation workflow for the CLI and HTTP adapters."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from src.ranking.baseline_scorer import rank_jobs
from src.ranking.role_catalog import CATALOG_VERSION
from src.ranking.feedback_reranker import apply_feedback_reranking
from src.ranking.output_filters import diversify_companies, filter_results_for_output, truncate_results


@dataclass(frozen=True)
class Shortlist:
    total_jobs_scored: int
    reranking_applied: bool
    visible_jobs: list[dict[str, Any]]
    results: list[dict[str, Any]]
    scored_jobs: list[dict[str, Any]]
    coverage: dict | None = None


def snapshot_id(jobs: list[dict]) -> str:
    """Bind a stored run to the contents, independent of traversal order."""
    digest = hashlib.sha256()
    for job in sorted(jobs, key=lambda j: j["job_id"]):
        digest.update(json.dumps(job, sort_keys=True, default=str).encode())
        digest.update(b"\n")
    return digest.hexdigest()


def _coverage(profile, jobs, ranked, visible):
    direct = [row for row in ranked if row["role_relation"] == "direct"]
    blocked = sum(bool(row["blocking_issues"]) for row in direct)
    return {
        "scoring_version": "v4", "catalog_version": CATALOG_VERSION,
        "snapshot_id": snapshot_id(jobs),
        "mode": "targeted" if profile.get("preferred_roles") else "explore",
        "include_adjacent": profile.get("include_adjacent", False),
        "strict_term": profile.get("strict_term", False),
        "direct": len(direct), "blocked_direct": blocked,
        "hidden_direct": len(direct) - blocked - sum(row["role_relation"] == "direct" for row in visible),
        "adjacent": sum(row["role_relation"] == "adjacent" for row in ranked),
        "uncertain": sum(row["role_relation"] == "uncertain" for row in ranked),
    }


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
    now: datetime | None = None,
) -> Shortlist:
    """Keep the full filtered set for summaries and truncate only the displayed results."""
    v4 = profile.get("ranking_version") == "v4"
    ranked = rank_jobs(profile, jobs, now=now) if now else rank_jobs(profile, jobs)
    if feedback_profile is not None:
        ranked = apply_feedback_reranking(ranked, jobs, feedback_profile)

    pool = ranked
    if v4:
        scope = {"direct", "explore"}
        if profile.get("include_adjacent"):
            scope.add("adjacent")
        # Discard ineligible and hidden rows first so they cannot suppress a
        # still-actionable alternative from the same employer.
        pool = [r for r in ranked if r["role_relation"] in scope and not r["blocking_issues"]
                and (not excluded_job_ids or r["job_id"] not in excluded_job_ids)]
    visible = filter_results_for_output(
        pool,
        eligible_only=eligible_only,
        applyable_only=applyable_only,
        suppress_similar=suppress_similar_results,
    )
    if excluded_job_ids and not v4:
        visible = [job for job in visible if job["job_id"] not in excluded_job_ids]
    visible = diversify_companies(visible)
    return Shortlist(
        total_jobs_scored=len(ranked),
        reranking_applied=feedback_profile is not None,
        visible_jobs=visible,
        results=truncate_results(visible, top_k),
        scored_jobs=ranked,
        coverage=_coverage(profile, jobs, ranked, visible) if v4 else None,
    )
