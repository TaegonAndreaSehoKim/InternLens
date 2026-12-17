import { useEffect, useMemo, useState } from "react";
import { createApiClient, friendlyErrorMessage } from "./apiClient";
import { fetchCorpusReadiness } from "./corpusReadiness";
import { DASHBOARD_JOB_VIEWS, updateRecommendationJobState } from "./jobs/jobState";
import { useProfile } from "./profile/useProfile";
import { readStoredState, writeStoredState } from "./uiState";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";
const RECOMMENDATION_FETCH_LIMIT = 1000;

export function useWorkspace(accountUserId, getAccessToken, onUnauthorized) {
  const api = useMemo(() => createApiClient({ baseUrl: API_BASE, getAccessToken, onUnauthorized }), [getAccessToken, onUnauthorized]);
  const [storedState] = useState(() => import.meta.env.VITE_SAMPLE_MODE === "true" ? {} : readStoredState(accountUserId));
  const [dashboard, setDashboard] = useState(null);
  const [recommendations, setRecommendations] = useState(null);
  const [selectedRun, setSelectedRun] = useState(() => storedState.selectedRun ?? null);
  const [recommendationFilter, setRecommendationFilter] = useState(() => storedState.recommendationFilter ?? "all");
  const [dashboardJobView, setDashboardJobView] = useState("recommendations");
  const [dashboardJobLists, setDashboardJobLists] = useState({});
  const [matchProgress, setMatchProgress] = useState("");
  const [apiHealth, setApiHealth] = useState("checking");
  const [corpusReadiness, setCorpusReadiness] = useState({ status: "checking" });
  const [busy, setBusy] = useState(false);
  const [profileStatus, setProfileStatus] = useState(null);
  const [restoring, setRestoring] = useState(true);
  const [restoreFailed, setRestoreFailed] = useState(false);
  const profile = useProfile(api, storedState, runTask, loadDashboard, setProfileStatus);
  const { draft, profileState } = profile;

  async function runTask(task, options = {}) {
    if (busy || restoring) return;
    setBusy(true);
    setProfileStatus(null);
    try {
      await task();
      setApiHealth("online");
      if (options.successMessage) {
        setProfileStatus({ type: "success", message: options.successMessage });
      }
    } catch (error) {
      if (error.status === 503) {
        setApiHealth("online");
      } else if (String(error.message).includes("fetch")) {
        setApiHealth("offline");
      } else {
        setApiHealth("error");
      }
      setProfileStatus({ type: "error", message: friendlyErrorMessage(error) });
    } finally {
      setBusy(false);
    }
  }

  async function loadDashboard() {
    const data = await api("/me/dashboard");
    setDashboard(data);
    return data;
  }

  async function loadCorpusReadiness() {
    setCorpusReadiness({ status: "checking" });
    try {
      const data = await fetchCorpusReadiness(api);
      setCorpusReadiness(data);
      return data;
    } catch (error) {
      setCorpusReadiness({ status: "error" });
      throw error;
    }
  }

  async function loadDashboardJobView(view) {
    const endpoint = DASHBOARD_JOB_VIEWS[view]?.endpoint;
    if (!endpoint) {
      return [];
    }

    const data = await api(`/me/${endpoint}`);
    setDashboardJobLists((current) => ({ ...current, [view]: data.jobs }));
    return data.jobs;
  }

  async function showDashboardJobView(view) {
    if (view !== "recommendations") await loadDashboardJobView(view);
    setDashboardJobView(view);
  }

  async function runRecommendations() {
    setMatchProgress("Loading current profile and job corpus");
    try {
      const readiness = await loadCorpusReadiness();
      if (readiness.status !== "ready") {
        throw Object.assign(new Error(readiness.message), { status: 503 });
      }
      setMatchProgress("Scoring roles and applying feedback");
      const data = await api("/me/recommend", {
        method: "POST",
        body: JSON.stringify({
          top_k: RECOMMENDATION_FETCH_LIMIT,
          include_feedback: true,
          exclude_dismissed: true,
          exclude_applied: true,
          include_debug: true,
          suppress_similar_results: true,
          save_run: true
        })
      });
      setMatchProgress("Saving shortlist and refreshing dashboard");
      setDashboardJobView("recommendations");
      setRecommendationFilter("all");
      setRecommendations(data);
      setSelectedRun(data.run_id);
      await loadDashboard();
    } finally {
      setMatchProgress("");
    }
  }

  async function loadRun(runId) {
    const data = await api(`/me/recommendations/${encodeURIComponent(runId)}`);
    setRecommendations(data);
    setSelectedRun(runId);
    setDashboardJobView("recommendations");
  }

  async function actOnJob(jobId, action, runId) {
    const response = await api(`/me/jobs/${encodeURIComponent(jobId)}/action`, {
      method: "POST",
      body: JSON.stringify({ action, run_id: runId })
    });
    setRecommendations((current) => updateRecommendationJobState(
      current,
      jobId,
      response.job_state?.state ?? null,
      response.job_state?.source_run_id,
      response.job_state?.updated_at
    ));
    // The action response is authoritative. Keep it even if the dashboard refresh fails.
    if (dashboardJobView !== "recommendations") {
      setDashboardJobLists((lists) => ({
        ...lists,
        [dashboardJobView]: lists[dashboardJobView].filter((item) => item.job_id !== jobId)
      }));
    }
    await loadDashboard();
  }

  async function restore(signal, { retry = false } = {}) {
    setRestoring(true);
    setRestoreFailed(false);
    setProfileStatus(null);
    try {
      if (!retry) await api("/health", { signal });
      if (signal.aborted) return;
      setApiHealth("online");
      const readiness = fetchCorpusReadiness(api).catch(() => ({ status: "error" }));
      const saved = await api("/me/profile", { signal }).catch((error) => {
        if (error.status === 404) return null;
        throw error;
      });
      const ready = await readiness;
      if (signal.aborted) return;
      setCorpusReadiness(ready);
      if (!saved) {
        setSelectedRun(null);
        return;
      }
      profile.restoreProfile(saved);
      const board = await api("/me/dashboard", { signal });
      if (signal.aborted) return;
      setDashboard(board);
      const runId = storedState.selectedRun ?? board.recent_runs?.[0]?.run_id;
      if (runId) {
        const run = await api(`/me/recommendations/${encodeURIComponent(runId)}`, { signal })
          .catch((error) => {
            if (error.status === 404) return null;
            throw error;
          });
        if (signal.aborted) return;
        setRecommendations(run);
        setSelectedRun(run ? runId : null);
      }
    } catch (error) {
      if (signal.aborted) return;
      setRestoreFailed(true);
      setApiHealth(error.status ? "error" : "offline");
      setCorpusReadiness({ status: "error" });
      setProfileStatus({ type: "error", message: friendlyErrorMessage(error) });
    } finally {
      if (!signal.aborted) setRestoring(false);
    }
  }

  useEffect(() => {
    const controller = new AbortController();
    restore(controller.signal);
    return () => controller.abort();
  }, [api]);

  useEffect(() => {
    if (restoring || restoreFailed) return;
    const dirty = profileState === "changed";
    if (import.meta.env.VITE_SAMPLE_MODE === "true") return;
    writeStoredState({
      ...(profileState === "saved" ? {} : { form: draft, dirty }),
      selectedRun, recommendationFilter
    }, accountUserId);
  }, [accountUserId, draft, profileState, selectedRun, recommendationFilter, restoring, restoreFailed]);

  const pending = busy || restoring;
  return {
    api, apiHealth, profile, dashboard, selectedRun, corpusReadiness, busy: pending, profileStatus, restoreFailed,
    clearStatus: () => setProfileStatus(null),
    retry: () => restoreFailed
      ? restore(new AbortController().signal, { retry: true })
      : runTask(loadCorpusReadiness),
    dashboardProps: {
      dashboard, profileState, profileReady: profile.quality.isReady, exploring: profile.quality.explore,
      corpusReady: corpusReadiness.status === "ready",
      busy: pending, matchProgress, activeJobView: dashboardJobView,
      onRefresh: () => runTask(async () => {
        await loadCorpusReadiness();
        await loadDashboard();
        if (selectedRun) {
          const run = await api(`/me/recommendations/${encodeURIComponent(selectedRun)}`);
          setRecommendations(run);
        }
        await loadDashboardJobView(dashboardJobView);
      }),
      onRun: () => runTask(runRecommendations),
      onShowJobView: (view) => runTask(() => showDashboardJobView(view))
    },
    onLoadRun: (runId) => runTask(() => loadRun(runId)),
    resultsProps: {
      corpusReadiness, recommendations, dashboard, dashboardJobView, dashboardJobLists, selectedRun,
      busy: pending, filter: recommendationFilter, onFilterChange: setRecommendationFilter,
      onAddSkill: profile.addSkillToProfile,
      onAction: (...args) => runTask(() => actOnJob(...args))
    }
  };
}
