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
    empty: "Start a search or open a previous shortlist to review ranked internship leads."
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
    // Use the evidence that was saved with this role, including its scoring version.
    ...snapshot,
    job_id: item.job_id,
    company: snapshot.company ?? "Unknown company",
    title: snapshot.title ?? "Tracked role",
    location: snapshot.location ?? "Location not listed",
    fit_level: snapshot.fit_level ?? "tracked",
    eligibility_status: snapshot.eligibility_status ?? "",
    summary: snapshot.summary ?? `${JOB_STATE_LABELS[item.state] ?? titleCase(item.state)} role from your dashboard.`,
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
