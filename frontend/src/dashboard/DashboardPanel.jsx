import { Bookmark, EyeOff, History, Layers, RefreshCw, Send, Sparkles } from "lucide-react";
import { activityBadgeLabel, activityTitle, compactTimestamp } from "../dashboardHelpers";
import { actionClass } from "../recommendationHelpers";

export function CorpusReadinessNotice({ readiness, busy, onCheck }) {
  if (readiness.status === "ready") return null;
  const checking = readiness.status === "checking";
  return (
    <section className="notice" aria-label="Job data status" role="status">
      <div>
        <strong>{checking ? "Checking job availability" : readiness.status === "unavailable" ? "Current job data is unavailable" : "Could not check job availability"}</strong>
        <span>{checking ? "Checking whether current jobs are ready for a new shortlist." : "New matches need current job data. Your saved jobs and earlier shortlists are still available."}</span>
        {readiness.latest_fetched_at && <span>Last source check: {compactTimestamp(readiness.latest_fetched_at)}</span>}
      </div>
      <button type="button" disabled={busy || checking} onClick={onCheck}>Check again</button>
    </section>
  );
}

const views = [
  ["recommendations", "Shortlists", "recommendation_run_count", Layers],
  ["saved", "Saved", "saved_jobs_count", Bookmark],
  ["applied", "Applied", "applied_jobs_count", Send],
  ["dismissed", "Hidden", "dismissed_jobs_count", EyeOff]
];

export function DashboardPanel({
  dashboard,
  profileState,
  profileReady,
  exploring,
  corpusReady = true,
  busy,
  matchProgress,
  onRefresh,
  onRun,
  activeJobView,
  onShowJobView
}) {
  const summary = dashboard?.summary;
  const canFindMatches = Boolean(dashboard) && profileState === "saved" && profileReady && corpusReady;
  return (
    <section className="dashboard" aria-label="Application dashboard">
      <div className="page-heading">
        <div>
          <h1>Internship tracker</h1>
          <p>Review your matches and keep track of applications.</p>
        </div>
        <div className="actions">
          <button disabled={busy || !dashboard} onClick={onRefresh} aria-label="Refresh dashboard">
            <RefreshCw />
          </button>
          <button className="primary-action" disabled={busy || !canFindMatches} onClick={onRun}>
            <Sparkles />
            {!profileReady ? "Complete profile first" : profileState === "changed" ? "Save changes first"
              : exploring ? "Explore internships" : "Find matches"}
          </button>
        </div>
      </div>
      {matchProgress && <p className="match-progress" role="status">{matchProgress}…</p>}
      {summary && (
        <div className="metrics">
          {views.map(([key, label, count, Icon]) => (
            <button type="button" key={key} className={key}
              aria-label={`${label} ${summary[count]}`} aria-pressed={activeJobView === key} disabled={busy} onClick={() => onShowJobView(key)}>
              <span className="metric-icon"><Icon /></span>
              {label}
              <strong>{summary[count]}</strong>
            </button>
          ))}
        </div>
      )}
    </section>
  );
}

export function DashboardHistory({ dashboard, selectedRun, busy, onLoadRun }) {
  if (!dashboard) return null;

  return (
    <div className="panel history" id="history">
      <section className="run-list">
        <h2><History /> Previous shortlists</h2>
        {!dashboard.recent_runs.length && <p>Start a search to save your first shortlist.</p>}
        {dashboard.recent_runs.map((run, index) => (
          <button key={run.run_id} onClick={() => onLoadRun(run.run_id)} disabled={busy}
            aria-current={run.run_id === selectedRun ? "true" : undefined}>
            <span>Shortlist {Math.max(dashboard.summary.recommendation_run_count - index, 1)}</span>
            <small>{run.returned_jobs} roles · {compactTimestamp(run.created_at)}</small>
          </button>
        ))}
      </section>
      {dashboard.recommended_next_actions?.map((action) => (
        <article key={action.action + (action.target_job_id ?? action.target_run_id ?? "")}>
          <strong>{action.label}</strong>
          <p>{action.description}</p>
        </article>
      ))}
      <ActivityList activities={dashboard.activity.activities} jobLookup={jobStateLookup(dashboard)} />
    </div>
  );
}

function jobStateLookup(dashboard) {
  const entries = [
    ...(dashboard?.saved_jobs ?? []),
    ...(dashboard?.dismissed_jobs ?? []),
    ...(dashboard?.applied_jobs ?? [])
  ];
  return Object.fromEntries(entries.map((item) => [item.job_id, item]));
}

function ActivityList({ activities, jobLookup }) {
  return (
    <section className="activity-list">
      <h3>Activity</h3>
      {activities.length === 0 ? (
        <p className="muted">No recent activity yet.</p>
      ) : (
        activities.map((activity) => (
          <article key={`${activity.activity_type}-${activity.created_at}-${activity.job_id ?? activity.run_id ?? "none"}`}>
            <span className={`activity-badge ${actionClass(activityBadgeLabel(activity))}`}>
              {activityBadgeLabel(activity)}
            </span>
            <div>
              <strong>{activityTitle(activity, jobLookup).replaceAll("_", " · ")}</strong>
              <small>{compactTimestamp(activity.created_at)}</small>
            </div>
          </article>
        ))
      )}
    </section>
  );
}
