import { useEffect, useRef } from "react";
import { LogOut, UserRound, X } from "lucide-react";
import { Brand } from "./ui/Brand";
import { LOCAL_USER_ID } from "./uiState";
import { useWorkspace } from "./useWorkspace";
import { useJobDetail } from "./jobs/useJobDetail";
import { JobDetailModal } from "./jobs/JobDetailModal";
import { RecommendationPanel } from "./jobs/RecommendationPanel";
import { ProfilePanel } from "./profile/ProfilePanel";
import { ResumeImportWizard } from "./profile/ResumeImportWizard";
import { CorpusReadinessNotice, DashboardHistory, DashboardPanel } from "./dashboard/DashboardPanel";

const SERVER_STATUS_LABELS = {
  checking: "Checking",
  online: "Healthy",
  offline: "Offline",
  error: "Issue"
};

function workspaceLabels(accountEmail, readiness) {
  if (import.meta.env.VITE_LIVE_MODE === "true") {
    const count = readiness.active_job_count;
    return {
      account: readiness.status === "ready" && Number.isInteger(count)
        ? `${count.toLocaleString()} live ${count === 1 ? "job" : "jobs"}`
        : "Live jobs",
      intro: "Match your profile to live internships from company job boards. Your profile and job actions reset when the demo stops."
    };
  }
  if (import.meta.env.VITE_SAMPLE_MODE === "true") {
    return {
      account: "Sample data",
      intro: "Try the sample jobs with an example profile. Your demo data resets when the server stops."
    };
  }
  return {
    account: accountEmail,
    intro: "Tell us what you study and what you can do. We’ll use it to rank internships."
  };
}

export function App({ accountUserId = LOCAL_USER_ID, getAccessToken = null, onUnauthorized = null, accountEmail = "Local demo user", onSignOut = null }) {
  const workspace = useWorkspace(accountUserId, getAccessToken, onUnauthorized);
  const { apiHealth, dashboard, corpusReadiness, busy, profile, profileStatus, selectedRun } = workspace;
  const details = useJobDetail(workspace.api);
  const editing = profile.showProfileEditor;
  const importing = Boolean(profile.wizard);
  const labels = workspaceLabels(accountEmail, corpusReadiness);
  const heading = useRef(null);

  useEffect(() => {
    heading.current?.scrollIntoView?.({ block: "start" });
  }, [editing, importing, selectedRun]);

  if (profile.wizard) {
    return (
      <ResumeImportWizard key={profile.wizard.review.id} {...profile.wizard} busy={busy}
        saveError={profileStatus?.type === "error" ? profileStatus.message : ""} />
    );
  }

  const panel = <ProfilePanel {...profile.panel} busy={busy || workspace.restoreFailed} />;
  return (
    <div id="top" ref={heading}>
      <header className="app-header">
        <div className="wrap">
          <Brand />
          <nav aria-label="Workspace">
            <a href="#profile">{editing ? "Profile" : "My profile"}</a>
            {dashboard && <><a href="#jobs">Jobs</a><a href="#history">History</a></>}
          </nav>
          <div className="account">
            <span className={`health ${apiHealth}`} title={`Server ${SERVER_STATUS_LABELS[apiHealth]}`}>
              <UserRound />
            </span>
            <span>{labels.account}</span>
            {onSignOut && <button onClick={onSignOut} aria-label="Sign out"><LogOut /></button>}
          </div>
        </div>
      </header>
      <main className="wrap workspace">
        <CorpusReadinessNotice readiness={corpusReadiness} busy={busy} onCheck={workspace.retry} />
        {profileStatus && (
          <div className={`feedback ${profileStatus.type}`} role={profileStatus.type === "error" ? "alert" : "status"}>
            {profileStatus.message}
            <button aria-label="Dismiss message" onClick={workspace.clearStatus}><X /></button>
          </div>
        )}
        {editing && (
          <>
            <div className="page-heading">
              <div>
                <h1>{dashboard ? "Edit your profile" : "Build your profile"}</h1>
                <p>{labels.intro}</p>
              </div>
            </div>
            {panel}
          </>
        )}
        {!editing && !dashboard && panel}
        {dashboard && (
          <>
            <DashboardPanel {...workspace.dashboardProps} />
            <div className="board">
              <RecommendationPanel
                {...workspace.resultsProps}
                openedJobIds={details.opened}
                onOpenApplication={details.markOpened}
                onOpenDetails={details.open}
              />
              <aside>
                {!editing && panel}
                <DashboardHistory {...{ dashboard, selectedRun, busy }} onLoadRun={workspace.onLoadRun} />
              </aside>
            </div>
          </>
        )}
      </main>
      {details.selected && (
        <JobDetailModal {...details.selected} onClose={details.close}
          onOpenApplication={() => details.markOpened(details.selected.summaryJob.job_id)} />
      )}
    </div>
  );
}
