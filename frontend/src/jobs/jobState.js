import { titleCase } from "../format";

const JOB_STATE_LABELS = {
  saved: "Saved",
  applied: "Applied",
  dismissed: "Hidden"
};

const DASHBOARD_JOB_VIEWS = {
  recommendations: {
    label: "Shortlists",
    heading: "Current shortlist",
    empty: "Find matches or open a previous shortlist to review ranked internship leads."
  },
  saved: {
    label: "Saved",
    heading: "Saved jobs",
    endpoint: "saved-jobs",
    empty: "No saved jobs yet."
  },
  applied: {
    label: "Applied",
    heading: "Applied jobs",
    endpoint: "applied-jobs",
    empty: "No applied jobs yet."
  },
  dismissed: {
    label: "Hidden",
    heading: "Hidden jobs",
    endpoint: "dismissed-jobs",
    empty: "No hidden jobs yet."
  }
};
function clearActionLabel(state) {
  const labels = {
    applied: "Undo applied",
    dismissed: "Show again",
    saved: "Unsave"
  };
  return labels[state] ?? "Undo";
}
function storedJobStateToRecommendation(item) {
  const snapshot = item.job_snapshot ?? {};
  return {
    job_id: item.job_id,
    score: snapshot.score,
    reranked_score: snapshot.reranked_score,
    posting_date: snapshot.posting_date,
    company: snapshot.company ?? "Unknown company",
    title: snapshot.title ?? "Tracked role",
    location: snapshot.location ?? "Location not listed",
    recommendation: snapshot.recommendation ?? "apply_later",
    fit_level: snapshot.fit_level ?? "tracked",
    eligibility_status: snapshot.eligibility_status ?? "",
    summary: snapshot.summary ?? `${JOB_STATE_LABELS[item.state] ?? titleCase(item.state)} role from your dashboard.`,
    why_apply: snapshot.why_apply ?? [],
    watchouts: snapshot.watchouts ?? [],
    matched_skills: snapshot.matched_skills ?? [],
    skill_gaps: snapshot.skill_gaps ?? [],
    component_scores: snapshot.component_scores ?? null,
    fetched_at: snapshot.fetched_at ?? null,
    expires_at: snapshot.expires_at ?? null,
    freshness_days: snapshot.freshness_days ?? null,
    application_link: snapshot.application_link ?? null,
    user_job_state: item.state,
    user_job_state_source_run_id: item.source_run_id,
    user_job_state_updated_at: item.updated_at
  };
}

function updateRecommendationJobState(recommendations, jobId, state, sourceRunId, updatedAt) {
  if (!recommendations) {
    return recommendations;
  }

  return {
    ...recommendations,
    results: (recommendations.results ?? []).map((job) => {
      if (job.job_id !== jobId) {
        return job;
      }
      const updatedJob = { ...job };
      if (state) {
        updatedJob.user_job_state = state;
        updatedJob.user_job_state_source_run_id = sourceRunId ?? null;
        updatedJob.user_job_state_updated_at = updatedAt ?? null;
      } else {
        delete updatedJob.user_job_state;
        delete updatedJob.user_job_state_source_run_id;
        delete updatedJob.user_job_state_updated_at;
      }
      return updatedJob;
    })
  };
}

export {
  DASHBOARD_JOB_VIEWS, JOB_STATE_LABELS, clearActionLabel,
  storedJobStateToRecommendation, updateRecommendationJobState
};
