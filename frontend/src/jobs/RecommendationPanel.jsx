import { useEffect, useState } from "react";
import { ListFilter, Search, Telescope } from "lucide-react";
import {
  ACTION_FILTERS, JOB_SORT_OPTIONS, filterJobsByQuery, recommendationCounts, sortJobs,
  sourceFreshnessSummary, visibleRecommendations
} from "../recommendationHelpers";
import { DASHBOARD_JOB_VIEWS, storedJobStateToRecommendation } from "./jobState";
import { JobCard } from "./JobCard";

const RECOMMENDATION_PAGE_SIZE = 20;

export function RecommendationPanel({
  corpusReadiness = null,
  recommendations,
  dashboard,
  dashboardJobView,
  dashboardJobLists = {},
  selectedRun,
  filter = "all",
  onFilterChange,
  busy,
  onAddSkill,
  onOpenDetails,
  openedJobIds = new Set(),
  onOpenApplication,
  onAction
}) {
  const [page, setPage] = useState(1);
  const [sortValue, setSortValue] = useState("recommended");
  const [searchQuery, setSearchQuery] = useState("");
  const [expandedSignalJobIds, setExpandedSignalJobIds] = useState(() => new Set());
  const showingDashboardJobs = dashboardJobView !== "recommendations";
  const dashboardView = DASHBOARD_JOB_VIEWS[dashboardJobView] ?? DASHBOARD_JOB_VIEWS.recommendations;
  const dashboardStateJobs = showingDashboardJobs
    ? (dashboardJobLists[dashboardJobView] ?? dashboard?.[`${dashboardJobView}_jobs`] ?? []).map(storedJobStateToRecommendation)
    : [];
  const jobs = showingDashboardJobs ? dashboardStateJobs : recommendations?.results ?? [];
  const counts = recommendationCounts(jobs);
  const visibleJobs = showingDashboardJobs ? jobs : visibleRecommendations(jobs, filter);
  const searchedJobs = filterJobsByQuery(visibleJobs, searchQuery);
  const sortedJobs = sortJobs(searchedJobs, sortValue);
  const freshnessSummary = sourceFreshnessSummary(sortedJobs);
  const hasBoard = showingDashboardJobs ? Boolean(dashboard) : Boolean(recommendations);
  const heading = showingDashboardJobs
    ? dashboardView.heading
    : selectedRun ? DASHBOARD_JOB_VIEWS.recommendations.heading : "Your shortlist";
  const resultTotal = sortedJobs.length;
  const pageCount = Math.max(1, Math.ceil(sortedJobs.length / RECOMMENDATION_PAGE_SIZE));
  const currentPage = Math.min(page, pageCount);
  const pageStart = sortedJobs.length === 0 ? 0 : (currentPage - 1) * RECOMMENDATION_PAGE_SIZE + 1;
  const pageEnd = Math.min(currentPage * RECOMMENDATION_PAGE_SIZE, sortedJobs.length);
  const pagedJobs = sortedJobs.slice(pageStart === 0 ? 0 : pageStart - 1, pageEnd);

  useEffect(() => {
    setPage(1);
  }, [dashboardJobView, selectedRun, filter, searchQuery, sortValue]);

  useEffect(() => {
    setSearchQuery("");
    setExpandedSignalJobIds(new Set());
  }, [dashboardJobView, selectedRun]);

  function toggleJobSignals(jobId) {
    setExpandedSignalJobIds((current) => {
      const next = new Set(current);
      if (next.has(jobId)) {
        next.delete(jobId);
      } else {
        next.add(jobId);
      }
      return next;
    });
  }

  function changePage(page) {
    setPage(page);
    document.querySelector("#jobs")?.scrollIntoView?.({ block: "start" });
  }

  return (
    <section className="results-panel" id="jobs">
      <div className="panel-heading split">
        <div>
          <h2>{heading}</h2>
        </div>
        {hasBoard && (
          <span className="result-count">
            {pageStart}-{pageEnd} of {resultTotal} shown
          </span>
        )}
      </div>

      {!hasBoard ? (
        <div className="empty-state panel">
          <Telescope size={40} />
          <strong>{showingDashboardJobs ? dashboardView.heading : corpusReadiness?.status === "unavailable" ? "Waiting for current job data" : "No shortlist loaded"}</strong>
          <span>{!showingDashboardJobs && corpusReadiness?.status === "unavailable" ? "A new shortlist will be available after the job sources are refreshed." : dashboardView.empty}</span>
        </div>
      ) : (
        <>
          {!showingDashboardJobs && (
            <div className="filter-bar" aria-label="Recommendation filters">
              {ACTION_FILTERS.map((item) => (
                <button
                  key={item.value}
                  aria-pressed={filter === item.value}
                  onClick={() => onFilterChange(item.value)}
                >
                  <span>{item.label}</span>
                  <strong>{counts[item.value] ?? 0}</strong>
                </button>
              ))}
            </div>
          )}
          <div className="list-toolbar">
            <label className="list-search">
              <Search /><span className="sr-only">Search</span>
              <input
                value={searchQuery}
                placeholder="Company, role, location, skill"
                onChange={(event) => setSearchQuery(event.target.value)}
              />
            </label>
            <label>
              <ListFilter /><span className="sr-only">Sort</span>
              <select value={sortValue} onChange={(event) => setSortValue(event.target.value)}>
                {JOB_SORT_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <SourceFreshnessSummary summary={freshnessSummary} />

          {sortedJobs.length === 0 ? (
            <div className="empty-state panel">
              <Search size={32} />
              <strong>{jobs.length ? "No matching jobs" : dashboardView.empty}</strong>
              {jobs.length > 0 && (
                <button onClick={() => { setSearchQuery(""); onFilterChange("all"); }}>
                  Clear filters
                </button>
              )}
              {!jobs.length && !showingDashboardJobs && (
                <span>New shortlists exclude applied and hidden roles. Check those tabs or refine your profile.</span>
              )}
            </div>
          ) : (
            <>
              <PaginationControls
                currentPage={currentPage}
                pageCount={pageCount}
                pageStart={pageStart}
                pageEnd={pageEnd}
                total={sortedJobs.length}
                onPageChange={changePage}
              />
              <div className="job-list">
                {pagedJobs.map((job) => (
                  <JobCard
                    key={job.job_id}
                    job={job}
                    busy={busy}
                    expanded={expandedSignalJobIds.has(job.job_id)}
                    applicationOpened={openedJobIds.has(job.job_id)}
                    onToggleExpanded={() => toggleJobSignals(job.job_id)}
                    onAddSkill={onAddSkill}
                    onOpenDetails={() => onOpenDetails(job)}
                    onOpenApplication={() => onOpenApplication(job.job_id)}
                    onAction={(id, action) => onAction(id, action, showingDashboardJobs ? job.user_job_state_source_run_id ?? null : selectedRun)}
                  />
                ))}
              </div>
              <PaginationControls
                currentPage={currentPage}
                pageCount={pageCount}
                pageStart={pageStart}
                pageEnd={pageEnd}
                total={sortedJobs.length}
                onPageChange={changePage}
              />
            </>
          )}
        </>
      )}
    </section>
  );
}

function SourceFreshnessSummary({ summary }) {
  if (!summary?.total || summary.unknown === summary.total) {
    return null;
  }

  return (
    <div className="source-freshness-summary" aria-label="Source freshness summary">
      <div>
        <strong>Source freshness</strong>
        <span>{summary.latestCheckedLabel || "No refresh timestamp"}</span>
      </div>
      <dl>
        <div>
          <dt>Fresh</dt>
          <dd>{summary.fresh}</dd>
        </div>
        <div>
          <dt>Soon</dt>
          <dd>{summary.soon}</dd>
        </div>
        <div>
          <dt>Due</dt>
          <dd>{summary.stale}</dd>
        </div>
        {summary.unknown > 0 && (
          <div>
            <dt>Unknown</dt>
            <dd>{summary.unknown}</dd>
          </div>
        )}
      </dl>
    </div>
  );
}

function PaginationControls({ currentPage, pageCount, pageStart, pageEnd, total, onPageChange }) {
  if (pageCount <= 1) {
    return null;
  }

  return (
    <nav className="pagination" aria-label="Shortlist pages">
      <button type="button" disabled={currentPage === 1} onClick={() => onPageChange(currentPage - 1)}>
        Previous
      </button>
      <span>
        {pageStart}-{pageEnd} of {total} | Page {currentPage} / {pageCount}
      </span>
      <button type="button" disabled={currentPage === pageCount} onClick={() => onPageChange(currentPage + 1)}>
        Next
      </button>
    </nav>
  );
}
