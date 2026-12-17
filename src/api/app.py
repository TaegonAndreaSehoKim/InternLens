from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.append(str(PROJECT_ROOT))

from src.api.dashboard import build_dashboard_next_actions, build_profile_activity, build_profile_summary
from src.api.models import (
    DEFAULT_API_JOBS_DIR,
    CandidateProfilePayload,
    AccountProfilePayload,
    CatalogResponse,
    RankingVersion,
    ResumeParseResponse,
    FeedbackProfilePayload,
    RecommendRequest,
    ProfileUpdatePayload,
    StoredFeedbackEvent,
    StoredProfileResponse,
    StoredFeedbackResponse,
    JobStateRequest,
    JobActionRequest,
    ProfileRecommendRequest,
    JobResult,
    RecommendOverview,
    CorpusReadinessResponse,
    RecommendResponse,
    RecommendationRunSummary,
    RecommendationRunListResponse,
    StoredJobState,
    StoredJobStateListResponse,
    JobActionResponse,
    ProfileSummaryResponse,
    ProfileActivityResponse,
    ProfileDashboardResponse,
    JobDetailResponse,
)
from src.preprocessing.job_parser import load_all_job_postings
from src.preprocessing.corpus_health import build_corpus_health_report
from src.preprocessing.job_requirements import requires_phd, sponsorship_is_unavailable
from src.preprocessing.profile_parser import (
    load_candidate_profile,
    normalize_candidate_profile,
)
from src.preprocessing.resume_parser import MAX_RESUME_BYTES, parse_resume_file
from src.storage.job_index import job_index
from src.storage.profile_store import (
    DEFAULT_USER_ID,
    ProfileHistory,
    ProfileNotFound,
    get_profile_history,
    add_feedback_events,
    clear_profile_job_state,
    create_recommendation_run,
    create_profile,
    default_database_path,
    get_recommendation_run,
    get_feedback_events,
    get_job_annotations,
    get_profile_job_state,
    get_profile,
    list_profile_job_states,
    list_recommendation_runs,
    upsert_profile_job_state,
    update_profile,
)
from src.api.auth import current_user_id
from src.ranking.pipeline import build_shortlist
from src.ranking.role_catalog import CATALOG_VERSION, role_options
from src.ranking.signals import V4_SKILLS, skill_label_v4
from src.ranking.baseline_scorer import (
    _has_description_internship_signal,
    _has_explicit_internship_signal,
    _looks_like_senior_role,
)
from src.ranking.feedback_reranker import (
    load_feedback_profile,
    normalize_feedback_profile,
)
from src.api.settings import (
    DEFAULT_CORS_ORIGINS,
    SAMPLE_FEEDBACK,
    SAMPLE_PROFILE,
    env_list,
    env_value,
    resolve_jobs_directory,
    resolve_project_path,
    resolve_sample_file,
)


CORS_ORIGINS = env_list("INTERNLENS_CORS_ORIGINS", DEFAULT_CORS_ORIGINS)

app = FastAPI(
    title="InternLens API",
    description="Internship application strategy optimizer API",
    version="0.3.2",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def unexpected_server_error(request: Request, exc: Exception) -> JSONResponse:
    # ASGI logs the exception. Keep filesystem, parser and database details private.
    return JSONResponse(status_code=500, content={"detail": "Unexpected server error. Please try again."})


PROFILE_FIELDS = (
    "profile_id",
    "ranking_version",
    "sponsorship_status",
    "include_adjacent",
    "strict_term",
    "resume_text",
    "degree_level",
    "major",
    "majors",
    "grad_date",
    "preferred_roles",
    "preferred_locations",
    "target_industries",
    "sponsorship_need",
    "extracted_skills",
    "years_of_experience",
    "notes",
    "projects",
    "target_term",
    "available_weeks",
    "authorized_countries",
    "prior_internship",
)
ACCOUNT_PROFILE_ID = "default"


def _database_path() -> Path:
    configured_path = env_value("INTERNLENS_DB_PATH", "")
    if configured_path:
        return resolve_project_path(PROJECT_ROOT, configured_path)
    return default_database_path(PROJECT_ROOT)


def _build_profile_from_payload(profile_data: CandidateProfilePayload) -> Dict[str, Any]:
    # Reuse the shared normalization logic so file-based and inline inputs behave the same way.
    return normalize_candidate_profile(profile_data.model_dump())


def _merge_profile_fields(profile: dict, changes: dict) -> dict:
    """Preserve omitted fields, including V4 settings unknown to older clients."""
    merged = _profile_input_payload(profile) | changes
    if "major" in changes and "majors" not in changes:
        merged["majors"] = []
    elif "majors" in changes and "major" not in changes:
        merged["major"] = ""
    if merged.get("ranking_version") == "v4":
        if "sponsorship_status" in changes:
            merged["sponsorship_status"] = changes["sponsorship_status"] or "unknown"
        elif changes.get("sponsorship_need") is True:
            merged["sponsorship_status"] = "required"
    return normalize_candidate_profile(merged)


def _build_feedback_from_payload(feedback_data: FeedbackProfilePayload) -> Dict[str, Any]:
    # Reuse the shared normalization logic so file-based and inline inputs behave the same way.
    return normalize_feedback_profile(feedback_data.model_dump())


def _profile_response_payload(profile: Dict[str, Any]) -> Dict[str, Any]:
    return _profile_input_payload(profile) | {
        "target_role_ids": profile.get("target_role_ids"),
        "created_at": profile["created_at"],
        "updated_at": profile["updated_at"],
    }


def _profile_input_payload(profile: Dict[str, Any]) -> Dict[str, Any]:
    return {field: profile[field] for field in PROFILE_FIELDS if field in profile}


def _recommendation_code(action_label: str) -> str:
    return action_label.lower().replace(" ", "_")


def _fit_level(score: float) -> str:
    if score >= 70:
        return "strong"
    if score >= 40:
        return "moderate"
    return "weak"


def _eligibility_status(blocking_issues: List[str]) -> str:
    return "blocked" if blocking_issues else "eligible"


def _application_link(job: Dict[str, Any]) -> Optional[str]:
    return str(job.get("application_url") or job.get("source_url") or "") or None


def _build_watchouts(job: Dict[str, Any]) -> List[str]:
    blockers = job.get("blocking_issues") or []
    if blockers:
        return blockers[:3]

    watchouts = list(job.get("verification_issues") or [])
    if job.get("location_status") == "mismatch":
        watchouts.append("Location differs from your preferences")

    if not watchouts:
        skill_gaps = job.get("skill_gaps", [])
        if skill_gaps:
            watchouts.append(f"Skill gaps to review: {', '.join(skill_gaps[:3])}")

    return watchouts[:3]


def _build_user_summary(job: Dict[str, Any]) -> str:
    fit_level = _fit_level(float(job.get("score", 0)))
    eligibility_status = _eligibility_status(job.get("blocking_issues", []))
    reasons = job.get("reasons", [])

    if eligibility_status == "blocked":
        return f"{fit_level.capitalize()} fit. Eligibility concern — {job['blocking_issues'][0]}"

    if job.get("verification_issues"):
        return f"{fit_level.capitalize()} fit. {job['verification_issues'][0]}."

    if reasons:
        return f"{fit_level.capitalize()} fit for this internship search: {reasons[0]}"

    return f"{fit_level.capitalize()} fit based on the current baseline signals."


def _enrich_job_result(job: Dict[str, Any], *, include_debug: bool) -> Dict[str, Any]:
    enriched = dict(job)
    enriched["recommendation"] = _recommendation_code(job["action_label"])
    enriched["fit_level"] = _fit_level(float(job["score"]))
    enriched.setdefault("eligibility_status", _eligibility_status(job.get("blocking_issues", [])))
    enriched["summary"] = _build_user_summary(job)
    enriched["why_apply"] = list(job.get("reasons", []))[:3]
    enriched["watchouts"] = _build_watchouts(job)
    enriched["application_link"] = _application_link(job)

    if not include_debug:
        for field in (
            "score",
            "action_label",
            "matched_skills",
            "skill_gaps",
            "reasons",
            "blocking_issues",
            "component_scores",
            "feedback_adjustment",
            "reranked_score",
            "feedback_explanations",
            "required_matches",
            "preferred_matches",
            "required_gaps",
            "preferred_gaps",
            "experience_matches",
            "project_evidence",
            "required_skill_groups",
            "priority_factors",
            "priority_ceiling",
        ):
            enriched[field] = None

    return enriched


def _annotate_results_with_job_state(
    jobs: List[Dict[str, Any]],
    job_state_by_id: Dict[str, Dict[str, Any]],
) -> List[Dict[str, Any]]:
    annotated_jobs: List[Dict[str, Any]] = []
    for job in jobs:
        enriched_job = dict(job)
        enriched_job.pop("user_job_state", None)
        enriched_job.pop("user_job_state_source_run_id", None)
        enriched_job.pop("user_job_state_updated_at", None)
        job_state = job_state_by_id.get(str(job.get("job_id")))
        if job_state is not None:
            enriched_job["user_job_state"] = job_state["state"]
            enriched_job["user_job_state_source_run_id"] = job_state.get("source_run_id")
            enriched_job["user_job_state_updated_at"] = job_state.get("updated_at")
        annotated_jobs.append(enriched_job)
    return annotated_jobs


def _top_locations(jobs: List[Dict[str, Any]]) -> List[str]:
    location_counts = Counter(
        job["location"]
        for job in jobs
        if str(job.get("location", "")).strip()
    )
    return [location for location, _count in location_counts.most_common(3)]


def _common_blockers(jobs: List[Dict[str, Any]]) -> List[str]:
    blocker_counts = Counter(
        blocker
        for job in jobs
        for blocker in job.get("blocking_issues", [])
    )
    return [blocker for blocker, _count in blocker_counts.most_common(3)]


def _highlighted_titles(jobs: List[Dict[str, Any]]) -> List[str]:
    highlighted = [
        job["title"]
        for job in jobs
        if job.get("action_label") != "Skip"
    ]
    return highlighted[:3]


def _build_recommend_overview(jobs: List[Dict[str, Any]]) -> RecommendOverview:
    action_counts = Counter(job.get("action_label", "") for job in jobs)
    total_blocked = sum(1 for job in jobs if job.get("blocking_issues"))
    needs_verification = sum(job.get("eligibility_status") == "needs_verification" for job in jobs)
    total_eligible = len(jobs) - total_blocked - needs_verification

    return RecommendOverview(
        total_apply_now=action_counts.get("Apply Now", 0),
        total_apply_later=action_counts.get("Apply Later", 0),
        total_skip=action_counts.get("Skip", 0),
        total_eligible=total_eligible,
        total_blocked=total_blocked,
        total_needs_verification=needs_verification,
        top_locations=_top_locations(jobs),
        common_blockers=_common_blockers(jobs),
        highlighted_titles=_highlighted_titles(jobs),
    )


def _stored_overview(run: Dict[str, Any]) -> RecommendOverview:
    if run.get("overview") is not None:
        return RecommendOverview(**run["overview"])

    # Older snapshots only stored the top-k results. Their public fields still
    # contain the recommendation and eligibility even when debug output was off.
    jobs = []
    for result in run["results"]:
        job = dict(result)
        if not job.get("action_label"):
            job["action_label"] = job["recommendation"].replace("_", " ").title()
        if not job.get("blocking_issues"):
            job["blocking_issues"] = job["watchouts"] if job["eligibility_status"] == "blocked" else []
        jobs.append(job)
    return _build_recommend_overview(jobs)


def _short_description(description: str, *, max_length: int = 220) -> str:
    normalized = " ".join(str(description or "").split())
    if len(normalized) <= max_length:
        return normalized
    return normalized[: max_length - 3].rstrip() + "..."


def _internship_signals(job: Dict[str, Any]) -> List[str]:
    signals: List[str] = []

    if _has_explicit_internship_signal(job):
        signals.append("Explicit internship wording in title or employment type")
    if _has_description_internship_signal(job):
        signals.append("Internship program wording in description")
    if str(job.get("remote_status", "")).strip():
        signals.append(f"Work mode: {job['remote_status']}")
    if str(job.get("team", "")).strip():
        signals.append(f"Team: {job['team']}")

    return signals[:4]


def _extract_requirement_items(job: Dict[str, Any]) -> List[str]:
    combined_parts = [
        str(job.get("min_qualifications", "")),
        str(job.get("preferred_qualifications", "")),
    ]
    normalized = "\n".join(part for part in combined_parts if part.strip())

    raw_items = [
        item.strip(" -")
        for item in normalized.replace("\r", "\n").split("\n")
        if item.strip()
    ]
    if raw_items:
        return raw_items[:4]

    description = " ".join(str(job.get("description", "")).split())
    sentences = [
        sentence.strip()
        for sentence in description.split(".")
        if sentence.strip()
    ]
    return sentences[:2]


def _possible_posting_blockers(job: Dict[str, Any]) -> List[str]:
    blockers: List[str] = []

    if not (_has_explicit_internship_signal(job) or _has_description_internship_signal(job)):
        blockers.append("This posting may not be an internship")
    if _looks_like_senior_role(job):
        blockers.append("This posting looks senior-level")
    if requires_phd(job):
        blockers.append("This posting may require a PhD")
    if sponsorship_is_unavailable(job):
        blockers.append("This posting states sponsorship is not available")

    return blockers[:4]


def _build_feedback_profile_from_events(profile_id: str, events: List[Dict[str, Any]]) -> Dict[str, Any]:
    return normalize_feedback_profile(
        {
            "profile_id": profile_id,
            "events": [
                {
                    "job_id": event["job_id"],
                    "feedback_label": event["feedback_label"],
                }
                for event in events
            ],
        }
    )


def _apply_job_action(
    profile_id: str,
    job_id: str,
    action: str,
    run_id: Optional[str],
    *,
    user_id: str = DEFAULT_USER_ID,
) -> JobActionResponse:
    if action in {"save", "dismiss", "apply"}:
        state_by_action = {
            "save": "saved",
            "dismiss": "dismissed",
            "apply": "applied",
        }
        feedback_label_by_action = {
            "save": "saved",
            "dismiss": "skipped",
            "apply": "applied",
        }
        state = state_by_action[action]
        try:
            stored_state = upsert_profile_job_state(
                _database_path(),
                profile_id=profile_id,
                user_id=user_id,
                job_id=job_id,
                state=state,
                source_run_id=run_id,
                feedback_label=feedback_label_by_action[action],
            )
        except ValueError as e:
            detail = str(e)
            if "Profile not found" in detail or "Recommendation run not found" in detail:
                raise HTTPException(status_code=404, detail=detail) from e
            raise HTTPException(status_code=400, detail=detail) from e

        return JobActionResponse(
            profile_id=profile_id,
            job_id=job_id,
            action=action,
            job_state=StoredJobState.model_validate(stored_state),
            feedback_synced=stored_state["feedback_synced"],
            feedback_label=feedback_label_by_action[action] if stored_state["feedback_synced"] else None,
        )

    if not clear_profile_job_state(_database_path(), profile_id, job_id, user_id=user_id):
        if get_profile(_database_path(), profile_id, user_id=user_id) is None:
            raise HTTPException(status_code=404, detail=f"Profile not found: {profile_id}")
        raise HTTPException(status_code=404, detail=f"Job state not found: {job_id}")

    return JobActionResponse(
        profile_id=profile_id,
        job_id=job_id,
        action=action,
        job_state=None,
    )


def _build_recommend_response(
    *,
    profile: Dict[str, Any],
    profile_source: str,
    jobs_dir: str,
    eligible_only: bool,
    applyable_only: bool,
    include_debug: bool,
    suppress_similar_results: bool,
    top_k: int,
    feedback_profile: Optional[Dict[str, Any]] = None,
    feedback_source: Optional[str] = None,
    excluded_job_ids: Optional[set[str]] = None,
    job_state_by_id: Optional[Dict[str, Dict[str, Any]]] = None,
    run_id: Optional[str] = None,
) -> RecommendResponse:
    jobs_dir_path = resolve_jobs_directory(PROJECT_ROOT, jobs_dir, DEFAULT_API_JOBS_DIR)

    try:
        jobs = load_all_job_postings(jobs_dir_path)
    except ValueError as error:
        raise HTTPException(
            status_code=503,
            detail="Current job data is unavailable. Please try again after the next source refresh.",
        ) from error
    shortlist = build_shortlist(
        profile,
        jobs,
        feedback_profile=feedback_profile,
        eligible_only=eligible_only,
        applyable_only=applyable_only,
        suppress_similar_results=suppress_similar_results,
        excluded_job_ids=excluded_job_ids,
        top_k=top_k,
    )
    top_results = shortlist.results
    if job_state_by_id:
        top_results = _annotate_results_with_job_state(top_results, job_state_by_id)
    enriched_results = [
        _enrich_job_result(job, include_debug=include_debug)
        for job in top_results
    ]
    job_results = [JobResult(**job) for job in enriched_results]

    return RecommendResponse(
        run_id=run_id,
        profile_source=profile_source,
        jobs_dir=jobs_dir,
        feedback_source=feedback_source,
        reranking_applied=shortlist.reranking_applied,
        total_jobs_scored=shortlist.total_jobs_scored,
        returned_jobs=len(job_results),
        overview=_build_recommend_overview(shortlist.visible_jobs),
        coverage=shortlist.coverage,
        results=job_results,
    )


@app.get("/health")
def health() -> Dict[str, str]:
    return {"status": "ok"}


@app.get("/catalog", response_model=CatalogResponse)
def catalog() -> CatalogResponse:
    """Public choices from the same vocabulary the V4 parser and ranker use."""
    return CatalogResponse(
        version=CATALOG_VERSION,
        roles=role_options(),
        skills=sorted({skill_label_v4(s) for s in V4_SKILLS}, key=str.casefold),
    )


@app.get("/ready", response_model=CorpusReadinessResponse, responses={503: {"model": CorpusReadinessResponse}})
def readiness(response: Response) -> CorpusReadinessResponse:
    report = build_corpus_health_report(DEFAULT_API_JOBS_DIR, project_root=PROJECT_ROOT)
    ready = report["ok"]
    if not ready:
        response.status_code = 503
    return CorpusReadinessResponse(
        status="ready" if ready else "unavailable",
        **{field: report[field] for field in (
            "checked_at", "active_job_count", "all_job_count", "expired_or_filtered_job_count",
            "latest_fetched_at", "latest_expires_at",
        )},
        message="Current job data is ready." if ready else
        "Current job data is unavailable. Please try again after the next source refresh.",
    )


@app.put("/me/profile", response_model=StoredProfileResponse)
def upsert_account_profile_endpoint(
    profile_data: AccountProfilePayload,
    user_id: str = Depends(current_user_id),
) -> StoredProfileResponse:
    try:
        existing_profile = get_profile(_database_path(), ACCOUNT_PROFILE_ID, user_id=user_id)
        # Treat partial V4 saves as updates. A legacy PUT cannot silently opt a
        # profile out of V4 just because its client has no ranking_version field.
        if profile_data.ranking_version == "v4" or (existing_profile or {}).get("ranking_version") == "v4":
            normalized_profile = _merge_profile_fields(
                existing_profile or {"profile_id": ACCOUNT_PROFILE_ID},
                profile_data.model_dump(exclude_unset=True),
            )
        else:
            normalized_profile = normalize_candidate_profile(
                profile_data.model_dump() | {"profile_id": ACCOUNT_PROFILE_ID}
            )
        if existing_profile is None:
            stored_profile = create_profile(_database_path(), normalized_profile, user_id=user_id)
        else:
            stored_profile = update_profile(_database_path(), normalized_profile, user_id=user_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    return StoredProfileResponse(**_profile_response_payload(stored_profile))


@app.get("/me/profile", response_model=StoredProfileResponse)
def get_account_profile_endpoint(
    user_id: str = Depends(current_user_id),
) -> StoredProfileResponse:
    return get_profile_endpoint(ACCOUNT_PROFILE_ID, user_id=user_id)


@app.patch("/me/profile", response_model=StoredProfileResponse)
def update_account_profile_endpoint(
    profile_update: ProfileUpdatePayload,
    user_id: str = Depends(current_user_id),
) -> StoredProfileResponse:
    return update_profile_endpoint(ACCOUNT_PROFILE_ID, profile_update, user_id=user_id)


@app.post("/me/profile/resume", response_model=ResumeParseResponse)
def parse_account_resume_endpoint(
    file: UploadFile = File(...),
    version: RankingVersion = "v3",
    user_id: str = Depends(current_user_id),
) -> ResumeParseResponse:
    filename = file.filename or "resume"
    try:
        content = file.file.read(MAX_RESUME_BYTES + 1)
        if version == "v4":
            parsed = parse_resume_file(filename, content, version=version)
            # Offer candidate goals for review without declaring search intent.
            parsed.update(ranking_version="v4", resume_text="", preferred_roles=[])
            filename = "resume" + Path(filename).suffix.lower()
        else:
            parsed = parse_resume_file(filename, content)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=400, detail="Could not parse this resume. Check the file and try again.") from e

    warnings = parsed.pop("warnings", [])
    suggestions = parsed.pop("suggestions", {})
    projects = parsed.pop("projects", [])
    payload = AccountProfilePayload(**parsed)
    preview = " ".join(payload.resume_text.split())[:360]
    return ResumeParseResponse(
        filename=filename,
        projects=projects,
        parsed_profile=payload,
        suggestions=suggestions,
        warnings=warnings,
        extracted_text_preview=preview,
    )


@app.get("/me/dashboard", response_model=ProfileDashboardResponse)
def get_account_dashboard_endpoint(
    activity_limit: int = 10,
    run_limit: int = 5,
    saved_job_limit: int = 5,
    dismissed_job_limit: int = 5,
    applied_job_limit: int = 5,
    user_id: str = Depends(current_user_id),
) -> ProfileDashboardResponse:
    return get_profile_dashboard_endpoint(
        ACCOUNT_PROFILE_ID,
        activity_limit=activity_limit,
        run_limit=run_limit,
        saved_job_limit=saved_job_limit,
        dismissed_job_limit=dismissed_job_limit,
        applied_job_limit=applied_job_limit,
        user_id=user_id,
    )


@app.get("/me/saved-jobs", response_model=StoredJobStateListResponse)
def list_account_saved_jobs_endpoint(
    user_id: str = Depends(current_user_id),
) -> StoredJobStateListResponse:
    return list_saved_jobs_endpoint(ACCOUNT_PROFILE_ID, user_id=user_id)


@app.get("/me/dismissed-jobs", response_model=StoredJobStateListResponse)
def list_account_dismissed_jobs_endpoint(
    user_id: str = Depends(current_user_id),
) -> StoredJobStateListResponse:
    return list_dismissed_jobs_endpoint(ACCOUNT_PROFILE_ID, user_id=user_id)


@app.get("/me/applied-jobs", response_model=StoredJobStateListResponse)
def list_account_applied_jobs_endpoint(
    user_id: str = Depends(current_user_id),
) -> StoredJobStateListResponse:
    return list_applied_jobs_endpoint(ACCOUNT_PROFILE_ID, user_id=user_id)


@app.post("/me/jobs/{job_id}/action", response_model=JobActionResponse)
def account_job_action_endpoint(
    job_id: str,
    job_action: JobActionRequest,
    user_id: str = Depends(current_user_id),
) -> JobActionResponse:
    return job_action_endpoint(ACCOUNT_PROFILE_ID, job_id, job_action, user_id=user_id)


@app.get("/me/recommendations/{run_id}", response_model=RecommendResponse, response_model_exclude_none=True)
def get_account_recommendation_run_endpoint(
    run_id: str,
    user_id: str = Depends(current_user_id),
) -> RecommendResponse:
    return get_profile_recommendation_run(ACCOUNT_PROFILE_ID, run_id, user_id=user_id)


@app.post("/me/recommend", response_model=RecommendResponse, response_model_exclude_none=True)
def recommend_for_account_endpoint(
    request: ProfileRecommendRequest,
    user_id: str = Depends(current_user_id),
) -> RecommendResponse:
    return recommend_for_profile(ACCOUNT_PROFILE_ID, request, user_id=user_id)


@app.post("/profiles", response_model=StoredProfileResponse, status_code=201)
def create_profile_endpoint(
    profile_data: CandidateProfilePayload,
    user_id: str = Depends(current_user_id),
) -> StoredProfileResponse:
    try:
        normalized_profile = _build_profile_from_payload(profile_data)
        stored_profile = create_profile(_database_path(), normalized_profile, user_id=user_id)
    except ValueError as e:
        detail = str(e)
        if "already exists" in detail:
            raise HTTPException(status_code=409, detail=detail) from e
        raise HTTPException(status_code=400, detail=detail) from e

    return StoredProfileResponse(**_profile_response_payload(stored_profile))


@app.get("/profiles/{profile_id}", response_model=StoredProfileResponse)
def get_profile_endpoint(
    profile_id: str,
    user_id: str = Depends(current_user_id),
) -> StoredProfileResponse:
    stored_profile = get_profile(_database_path(), profile_id, user_id=user_id)

    if stored_profile is None:
        raise HTTPException(status_code=404, detail=f"Profile not found: {profile_id}")

    return StoredProfileResponse(**_profile_response_payload(stored_profile))


@app.patch("/profiles/{profile_id}", response_model=StoredProfileResponse)
def update_profile_endpoint(
    profile_id: str,
    profile_update: ProfileUpdatePayload,
    user_id: str = Depends(current_user_id),
) -> StoredProfileResponse:
    try:
        existing_profile = get_profile(_database_path(), profile_id, user_id=user_id)
        if existing_profile is None:
            raise HTTPException(status_code=404, detail=f"Profile not found: {profile_id}")

        normalized_profile = _merge_profile_fields(existing_profile, profile_update.changes())
        stored_profile = update_profile(_database_path(), normalized_profile, user_id=user_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    return StoredProfileResponse(**_profile_response_payload(stored_profile))


@app.get("/profiles/{profile_id}/feedback", response_model=StoredFeedbackResponse)
def get_profile_feedback_endpoint(
    profile_id: str,
    user_id: str = Depends(current_user_id),
) -> StoredFeedbackResponse:
    stored_profile = get_profile(_database_path(), profile_id, user_id=user_id)
    if stored_profile is None:
        raise HTTPException(status_code=404, detail=f"Profile not found: {profile_id}")
    events = get_feedback_events(_database_path(), profile_id, user_id=user_id)

    return StoredFeedbackResponse(profile_id=profile_id, events=[StoredFeedbackEvent(**event) for event in events])


def _profile_history(profile_id: str, user_id: str, limit: int) -> ProfileHistory:
    try:
        return get_profile_history(_database_path(), profile_id, user_id=user_id, limit=limit)
    except ProfileNotFound as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@app.get("/profiles/{profile_id}/summary", response_model=ProfileSummaryResponse)
def get_profile_summary_endpoint(
    profile_id: str,
    user_id: str = Depends(current_user_id),
) -> ProfileSummaryResponse:
    return build_profile_summary(_profile_history(profile_id, user_id, 1))


@app.get("/profiles/{profile_id}/activity", response_model=ProfileActivityResponse)
def get_profile_activity_endpoint(
    profile_id: str,
    limit: int = 20,
    user_id: str = Depends(current_user_id),
) -> ProfileActivityResponse:
    if limit < 1 or limit > 100:
        raise HTTPException(status_code=400, detail="limit must be between 1 and 100.")

    return build_profile_activity(_profile_history(profile_id, user_id, limit), limit)


@app.get("/profiles/{profile_id}/dashboard", response_model=ProfileDashboardResponse)
def get_profile_dashboard_endpoint(
    profile_id: str,
    activity_limit: int = 10,
    run_limit: int = 5,
    saved_job_limit: int = 5,
    dismissed_job_limit: int = 5,
    applied_job_limit: int = 5,
    user_id: str = Depends(current_user_id),
) -> ProfileDashboardResponse:
    if activity_limit < 1 or activity_limit > 100:
        raise HTTPException(status_code=400, detail="activity_limit must be between 1 and 100.")
    if run_limit < 1 or run_limit > 50:
        raise HTTPException(status_code=400, detail="run_limit must be between 1 and 50.")
    if saved_job_limit < 1 or saved_job_limit > 50:
        raise HTTPException(status_code=400, detail="saved_job_limit must be between 1 and 50.")
    if dismissed_job_limit < 1 or dismissed_job_limit > 50:
        raise HTTPException(status_code=400, detail="dismissed_job_limit must be between 1 and 50.")
    if applied_job_limit < 1 or applied_job_limit > 50:
        raise HTTPException(status_code=400, detail="applied_job_limit must be between 1 and 50.")

    limit = max(activity_limit, run_limit, saved_job_limit, dismissed_job_limit, applied_job_limit)
    history = _profile_history(profile_id, user_id, limit)
    return ProfileDashboardResponse(
        profile_id=profile_id,
        summary=build_profile_summary(history),
        recommended_next_actions=build_dashboard_next_actions(history),
        activity=build_profile_activity(history, activity_limit),
        recent_runs=[RecommendationRunSummary(**run) for run in history.runs[:run_limit]],
        saved_jobs=[StoredJobState.model_validate(job) for job in history.jobs["saved"][:saved_job_limit]],
        dismissed_jobs=[StoredJobState.model_validate(job) for job in history.jobs["dismissed"][:dismissed_job_limit]],
        applied_jobs=[StoredJobState.model_validate(job) for job in history.jobs["applied"][:applied_job_limit]],
    )


@app.post("/profiles/{profile_id}/feedback", response_model=StoredFeedbackResponse, status_code=201)
def add_profile_feedback_endpoint(
    profile_id: str,
    feedback_data: FeedbackProfilePayload,
    user_id: str = Depends(current_user_id),
) -> StoredFeedbackResponse:
    if feedback_data.profile_id != profile_id:
        raise HTTPException(status_code=400, detail="Feedback payload profile_id must match the URL profile_id.")

    try:
        normalized_feedback = _build_feedback_from_payload(feedback_data)
        events = add_feedback_events(_database_path(), profile_id, normalized_feedback["events"], user_id=user_id)
    except ValueError as e:
        detail = str(e)
        if "Profile not found" in detail:
            raise HTTPException(status_code=404, detail=detail) from e
        raise HTTPException(status_code=400, detail=detail) from e

    return StoredFeedbackResponse(profile_id=profile_id, events=[StoredFeedbackEvent(**event) for event in events])


def _list_tracked_jobs(profile_id: str, state: str, user_id: str) -> StoredJobStateListResponse:
    if get_profile(_database_path(), profile_id, user_id=user_id) is None:
        raise HTTPException(status_code=404, detail=f"Profile not found: {profile_id}")
    jobs = list_profile_job_states(_database_path(), profile_id, state, user_id=user_id)
    return StoredJobStateListResponse(
        profile_id=profile_id,
        state=state,
        jobs=[StoredJobState.model_validate(job) for job in jobs],
    )


@app.get("/profiles/{profile_id}/saved-jobs", response_model=StoredJobStateListResponse)
def list_saved_jobs_endpoint(
    profile_id: str,
    user_id: str = Depends(current_user_id),
) -> StoredJobStateListResponse:
    return _list_tracked_jobs(profile_id, "saved", user_id)


@app.get("/profiles/{profile_id}/dismissed-jobs", response_model=StoredJobStateListResponse)
def list_dismissed_jobs_endpoint(
    profile_id: str,
    user_id: str = Depends(current_user_id),
) -> StoredJobStateListResponse:
    return _list_tracked_jobs(profile_id, "dismissed", user_id)


@app.get("/profiles/{profile_id}/applied-jobs", response_model=StoredJobStateListResponse)
def list_applied_jobs_endpoint(
    profile_id: str,
    user_id: str = Depends(current_user_id),
) -> StoredJobStateListResponse:
    return _list_tracked_jobs(profile_id, "applied", user_id)


@app.post("/profiles/{profile_id}/jobs/{job_id}/action", response_model=JobActionResponse)
def job_action_endpoint(
    profile_id: str,
    job_id: str,
    job_action: JobActionRequest,
    user_id: str = Depends(current_user_id),
) -> JobActionResponse:
    return _apply_job_action(profile_id, job_id, job_action.action, job_action.run_id, user_id=user_id)


@app.post("/profiles/{profile_id}/jobs/{job_id}/save", response_model=StoredJobState, status_code=201)
def save_job_endpoint(
    profile_id: str,
    job_id: str,
    job_state: JobStateRequest,
    user_id: str = Depends(current_user_id),
) -> StoredJobState:
    response = _apply_job_action(profile_id, job_id, "save", job_state.run_id, user_id=user_id)
    if response.job_state is None:
        raise HTTPException(status_code=500, detail="Saved job state was not returned.")

    return response.job_state


@app.post("/profiles/{profile_id}/jobs/{job_id}/dismiss", response_model=StoredJobState, status_code=201)
def dismiss_job_endpoint(
    profile_id: str,
    job_id: str,
    job_state: JobStateRequest,
    user_id: str = Depends(current_user_id),
) -> StoredJobState:
    response = _apply_job_action(profile_id, job_id, "dismiss", job_state.run_id, user_id=user_id)
    if response.job_state is None:
        raise HTTPException(status_code=500, detail="Dismissed job state was not returned.")

    return response.job_state


@app.delete("/profiles/{profile_id}/jobs/{job_id}/save", response_model=StoredJobState)
def unsave_job_endpoint(
    profile_id: str,
    job_id: str,
    user_id: str = Depends(current_user_id),
) -> StoredJobState:
    try:
        existing_state = get_profile_job_state(_database_path(), profile_id, job_id, user_id=user_id)
        if existing_state is None or not clear_profile_job_state(
            _database_path(), profile_id, job_id, "saved", user_id=user_id
        ):
            raise HTTPException(status_code=404, detail=f"Saved job not found: {job_id}")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    return StoredJobState.model_validate(existing_state)


@app.delete("/profiles/{profile_id}/jobs/{job_id}/dismiss", response_model=StoredJobState)
def undismiss_job_endpoint(
    profile_id: str,
    job_id: str,
    user_id: str = Depends(current_user_id),
) -> StoredJobState:
    try:
        existing_state = get_profile_job_state(_database_path(), profile_id, job_id, user_id=user_id)
        if existing_state is None or not clear_profile_job_state(
            _database_path(), profile_id, job_id, "dismissed", user_id=user_id
        ):
            raise HTTPException(status_code=404, detail=f"Dismissed job not found: {job_id}")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    return StoredJobState.model_validate(existing_state)


@app.get("/profiles/{profile_id}/recommendations", response_model=RecommendationRunListResponse)
def list_profile_recommendations(
    profile_id: str,
    user_id: str = Depends(current_user_id),
) -> RecommendationRunListResponse:
    stored_profile = get_profile(_database_path(), profile_id, user_id=user_id)
    if stored_profile is None:
        raise HTTPException(status_code=404, detail=f"Profile not found: {profile_id}")
    runs = list_recommendation_runs(_database_path(), profile_id, user_id=user_id)

    return RecommendationRunListResponse(
        profile_id=profile_id,
        runs=[RecommendationRunSummary(**run) for run in runs],
    )


@app.get("/profiles/{profile_id}/recommendations/{run_id}", response_model=RecommendResponse, response_model_exclude_none=True)
def get_profile_recommendation_run(
    profile_id: str,
    run_id: str,
    user_id: str = Depends(current_user_id),
) -> RecommendResponse:
    stored_profile = get_profile(_database_path(), profile_id, user_id=user_id)
    if stored_profile is None:
        raise HTTPException(status_code=404, detail=f"Profile not found: {profile_id}")
    run = get_recommendation_run(_database_path(), profile_id, run_id, user_id=user_id)
    if run is None:
        raise HTTPException(status_code=404, detail=f"Recommendation run not found: {run_id}")
    job_state_by_id = get_job_annotations(_database_path(), profile_id, user_id=user_id)

    return RecommendResponse(
        run_id=run["run_id"],
        profile_source=f"stored_profile:{profile_id}",
        jobs_dir=run["jobs_dir"],
        feedback_source=run["feedback_source"],
        reranking_applied=run["reranking_applied"],
        total_jobs_scored=run["total_jobs_scored"],
        returned_jobs=run["returned_jobs"],
        overview=_stored_overview(run),
        coverage=(run.get("overview") or {}).get("coverage"),
        results=[
            JobResult(**result)
            for result in _annotate_results_with_job_state(run["results"], job_state_by_id)
        ],
    )


@app.post("/recommend", response_model=RecommendResponse, response_model_exclude_none=True)
def recommend(request: RecommendRequest) -> RecommendResponse:
    try:
        if request.profile_data is not None:
            profile = _build_profile_from_payload(request.profile_data)
            profile_source = "inline_profile_payload"
        else:
            profile_path = resolve_sample_file(PROJECT_ROOT, str(request.profile_path), SAMPLE_PROFILE)
            profile = load_candidate_profile(profile_path)
            profile_source = str(request.profile_path)

        feedback_profile: Optional[Dict[str, Any]] = None
        feedback_source: Optional[str] = None
        if request.feedback_data is not None:
            feedback_profile = _build_feedback_from_payload(request.feedback_data)
            feedback_source = "inline_feedback_payload"
        elif request.feedback_path is not None:
            feedback_path = resolve_sample_file(PROJECT_ROOT, request.feedback_path, SAMPLE_FEEDBACK)
            feedback_profile = load_feedback_profile(feedback_path)
            feedback_source = str(request.feedback_path)

    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    try:
        return _build_recommend_response(
            profile=profile,
            profile_source=profile_source,
            jobs_dir=request.jobs_dir,
            eligible_only=request.eligible_only,
            applyable_only=request.applyable_only,
            include_debug=request.include_debug,
            suppress_similar_results=request.suppress_similar_results,
            top_k=request.top_k,
            feedback_profile=feedback_profile,
            feedback_source=feedback_source,
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail="Job directory not found.") from e
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@app.post("/profiles/{profile_id}/recommend", response_model=RecommendResponse, response_model_exclude_none=True)
def recommend_for_profile(
    profile_id: str,
    request: ProfileRecommendRequest,
    user_id: str = Depends(current_user_id),
) -> RecommendResponse:
    try:
        stored_profile = get_profile(_database_path(), profile_id, user_id=user_id)
        if stored_profile is None:
            raise HTTPException(status_code=404, detail=f"Profile not found: {profile_id}")

        normalized_profile = normalize_candidate_profile(_profile_input_payload(stored_profile))

        feedback_profile: Optional[Dict[str, Any]] = None
        feedback_source: Optional[str] = None
        if request.include_feedback:
            stored_events = get_feedback_events(_database_path(), profile_id, user_id=user_id)
            if stored_events:
                feedback_profile = _build_feedback_profile_from_events(profile_id, stored_events)
                feedback_source = "stored_feedback_events"

        job_state_by_id = get_job_annotations(_database_path(), profile_id, user_id=user_id)
        excluded_job_ids = {
            job_id for job_id, item in job_state_by_id.items()
            if (request.exclude_dismissed and item["state"] == "dismissed")
            or (request.exclude_applied and item["state"] == "applied")
        }

        response = _build_recommend_response(
            profile=normalized_profile,
            profile_source=f"stored_profile:{profile_id}",
            jobs_dir=request.jobs_dir,
            eligible_only=request.eligible_only,
            applyable_only=request.applyable_only,
            include_debug=request.include_debug,
            suppress_similar_results=request.suppress_similar_results,
            top_k=request.top_k,
            feedback_profile=feedback_profile,
            feedback_source=feedback_source,
            excluded_job_ids=excluded_job_ids,
            job_state_by_id=job_state_by_id,
        )

        if request.save_run:
            # Snapshot diagnostics alongside the aggregate counts, even when
            # there is no first result from which to recover the ranking version.
            overview = response.overview.model_dump()
            if response.coverage is not None:
                overview["coverage"] = response.coverage.model_dump()
            persisted_run = create_recommendation_run(
                _database_path(),
                profile_id=profile_id,
                user_id=user_id,
                jobs_dir=request.jobs_dir,
                top_k=request.top_k,
                eligible_only=request.eligible_only,
                applyable_only=request.applyable_only,
                suppress_similar_results=request.suppress_similar_results,
                include_feedback=request.include_feedback,
                include_debug=request.include_debug,
                reranking_applied=response.reranking_applied,
                feedback_source=response.feedback_source,
                total_jobs_scored=response.total_jobs_scored,
                returned_jobs=response.returned_jobs,
                overview=overview,
                results=[result.model_dump(exclude_none=True) for result in response.results],
            )
            response.run_id = persisted_run["run_id"]

        return response
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail="Job directory not found.") from e
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@app.get("/jobs/{job_id}", response_model=JobDetailResponse)
def get_job(job_id: str, jobs_dir: str = DEFAULT_API_JOBS_DIR) -> JobDetailResponse:
    # Read one job from the processed jobs directory tree.
    try:
        jobs_dir_path = resolve_jobs_directory(PROJECT_ROOT, jobs_dir, DEFAULT_API_JOBS_DIR)
        job = job_index.get(jobs_dir_path, job_id)
    except (FileNotFoundError, ValueError) as e:
        raise HTTPException(status_code=404, detail="Job not found in the selected corpus.") from e

    if job is None:
        raise HTTPException(status_code=404, detail=f"Job not found: {job_id}")

    return JobDetailResponse(
        job_id=job["job_id"],
        company=job["company"],
        title=job["title"],
        location=job["location"],
        description=job["description"],
        min_qualifications=job["min_qualifications"],
        preferred_qualifications=job["preferred_qualifications"],
        posting_date=job["posting_date"],
        sponsorship_info=job["sponsorship_info"],
        employment_type=job["employment_type"],
        source=job["source"],
        source_site=job.get("source_site"),
        source_job_id=job.get("source_job_id"),
        source_url=job.get("source_url"),
        application_url=job.get("application_url"),
        remote_status=job.get("remote_status"),
        team=job.get("team"),
        department=job.get("department"),
        fetched_at=job.get("fetched_at"),
        expires_at=job.get("expires_at"),
        freshness_days=job.get("freshness_days"),
        short_description=_short_description(job.get("description", "")),
        internship_signals=_internship_signals(job),
        possible_requirements=_extract_requirement_items(job),
        possible_blockers=_possible_posting_blockers(job),
        application_link=_application_link(job),
    )
