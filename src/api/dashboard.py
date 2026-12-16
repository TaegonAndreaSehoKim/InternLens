"""Project a consistent profile history into dashboard and activity responses."""

from __future__ import annotations

from typing import Any, Dict, List

from src.api.models import (
    DashboardNextAction,
    ProfileActivityItem,
    ProfileActivityResponse,
    ProfileSummaryResponse,
)
from src.storage.profile_store import ProfileHistory


def build_profile_activity(history: ProfileHistory, limit: int) -> ProfileActivityResponse:
    activities = [
        ProfileActivityItem(
            activity_type="recommendation_run",
            created_at=run["created_at"],
            run_id=run["run_id"],
            label="recommendation run",
            summary=f"Returned {run['returned_jobs']} jobs from {run['jobs_dir']}",
        )
        for run in history.runs
    ]
    activities.extend(
        ProfileActivityItem(
            activity_type="feedback",
            created_at=event["created_at"],
            job_id=event["job_id"],
            label=event["feedback_label"],
            summary=f"Marked {event['job_id']} as {event['feedback_label']}",
        )
        for event in history.feedback
    )
    for state, jobs in history.jobs.items():
        for job in jobs:
            title = (job.get("job_snapshot") or {}).get("title")
            activities.append(ProfileActivityItem(
                activity_type=state,
                created_at=job["updated_at"],
                job_id=job["job_id"],
                run_id=job.get("source_run_id"),
                label=state,
                title=title,
                summary=f"{state.capitalize()} {title or job['job_id']}",
            ))

    activities.sort(key=lambda item: (item.created_at, item.activity_type), reverse=True)
    return ProfileActivityResponse(profile_id=history.profile_id, activities=activities[:limit])


def build_profile_summary(history: ProfileHistory) -> ProfileSummaryResponse:
    def last_change(state: str) -> str | None:
        jobs = history.jobs[state]
        return jobs[0]["updated_at"] if jobs else None

    return ProfileSummaryResponse(
        profile_id=history.profile_id,
        recommendation_run_count=history.run_count,
        saved_jobs_count=history.state_counts.get("saved", 0),
        dismissed_jobs_count=history.state_counts.get("dismissed", 0),
        applied_jobs_count=history.state_counts.get("applied", 0),
        feedback_event_count=sum(history.feedback_counts.values()),
        feedback_label_counts=history.feedback_counts,
        last_recommendation_at=history.runs[0]["created_at"] if history.runs else None,
        last_feedback_at=history.feedback[0]["created_at"] if history.feedback else None,
        last_saved_job_at=last_change("saved"),
        last_dismissed_job_at=last_change("dismissed"),
        last_applied_job_at=last_change("applied"),
    )


def build_dashboard_next_actions(history: ProfileHistory) -> List[DashboardNextAction]:
    recommendation_runs = history.runs
    saved_jobs = history.jobs["saved"]
    applied_jobs = history.jobs["applied"]
    actions: List[Dict[str, Any]] = []

    if not recommendation_runs:
        actions.append(
            {
                "action": "run_recommendation",
                "label": "Run your first recommendation",
                "description": "Create a recommendation run from the stored profile and current job corpus.",
                "priority": 1,
            }
        )
    else:
        actions.append(
            {
                "action": "refresh_recommendations",
                "label": "Refresh recommendations",
                "description": "Run recommendations again to include the latest corpus and feedback state.",
                "priority": 3,
                "target_run_id": recommendation_runs[0]["run_id"],
            }
        )

    if saved_jobs:
        top_saved_job = saved_jobs[0]
        snapshot = top_saved_job.get("job_snapshot") or {}
        actions.append(
            {
                "action": "apply_saved_job",
                "label": "Apply to a saved job",
                "description": f"Review and apply to {snapshot.get('title', top_saved_job['job_id'])}.",
                "priority": 1,
                "target_job_id": top_saved_job["job_id"],
                "target_run_id": top_saved_job.get("source_run_id"),
            }
        )

    if applied_jobs:
        top_applied_job = applied_jobs[0]
        snapshot = top_applied_job.get("job_snapshot") or {}
        actions.append(
            {
                "action": "review_applied_job",
                "label": "Review applied job",
                "description": f"Track follow-up for {snapshot.get('title', top_applied_job['job_id'])}.",
                "priority": 2,
                "target_job_id": top_applied_job["job_id"],
                "target_run_id": top_applied_job.get("source_run_id"),
            }
        )

    actions.sort(key=lambda item: (item["priority"], item["action"]))
    return [DashboardNextAction(**item) for item in actions[:3]]
