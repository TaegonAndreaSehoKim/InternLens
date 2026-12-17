import { useEffect, useState } from "react";
import { ListFilter, Search, Telescope } from "lucide-react";
import {
  ACTION_FILTERS, JOB_SORT_OPTIONS, filterJobsByQuery, hasPriorityModel, recommendationCounts, sortJobs,
  sourceFreshnessSummary, visibleRecommendations
} from "../recommendationHelpers";
import { DASHBOARD_JOB_VIEWS, storedJobStateToRecommendation } from "./jobState";
import { JobCard } from "./JobCard";
import { RoleCoverage, roleGroups } from "./RoleCoverage";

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
  const [roleGroup, setRoleGroup] = useState("");
  const [sortValue, setSortValue] = useState("recommended");
  const [searchQuery, setSearchQuery] = useState("");
  const [expandedSignalJobIds, setExpandedSignalJobIds] = useState(() => new Set());
  const showingDashboardJobs = dashboardJobView !== "recommendations";
  const dashboardView = DASHBOARD_JOB_VIEWS[dashboardJobView] ?? DASHBOARD_JOB_VIEWS.recommendations;
  const dashboardStateJobs = showingDashboardJobs
    ? (dashboardJobLists[dashboardJobView] ?? dashboard?.[`${dashboardJobView}_jobs`] ?? []).map(storedJobStateToRecommendation)
    : [];
  const jobs = showingDashboardJobs ? dashboardStateJobs : recommendations?.results ?? [];
  const showPriority = jobs.some(hasPriorityModel);
  const selectedSort = !showPriority && sortValue === "priority" ? "recommended" : sortValue;
  const coverage = showingDashboardJobs ? null : recommendations?.coverage;
  const groups = roleGroups(jobs, coverage);
  const selectedGroup = groups.some((item) => item.key === roleGroup) ? roleGroup : groups[0]?.key;
  const groupJobs = selectedGroup ? jobs.filter((job) => job.role_relation === selectedGroup) : jobs;
  const counts = recommendationCounts(groupJobs);
  const visibleJobs = showingDashboardJobs ? jobs : visibleRecommendations(groupJobs, filter);
  const searchedJobs = filterJobsByQuery(visibleJobs, searchQuery);
  const sortedJobs = sortJobs(searchedJobs, selectedSort);
  const freshnessSummary = sourceFreshnessSummary(sortedJobs);
  const hasBoard = showingDashboardJobs ? Boolean(dashboard) : Boolean(recommendations);
  const emptySearch = coverage && jobs.length === 0;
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
  }, [dashboardJobView, selectedRun, filter, searchQuery, sortValue, selectedGroup]);

  useEffect(() => {
    setSearchQuery("");
    setRoleGroup("");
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
        {hasBoard && !emptySearch && (
          <span className="result-count">
            {resultTotal ? `${pageStart}-${pageEnd} of ${resultTotal} shown` : "0 results"}
          </span>
        )}
      </div>

      {coverage && (
        <RoleCoverage coverage={coverage} choices={groups} selected={selectedGroup} empty={emptySearch}
          onChange={(key) => { setRoleGroup(key); onFilterChange("all"); }} />
      )}

      {!hasBoard ? (
        <div className="empty-state panel">
          <Telescope size={40} />
          <strong>{showingDashboardJobs ? dashboardView.heading : corpusReadiness?.status === "unavailable" ? "Waiting for current job data" : "No shortlist loaded"}</strong>
          <span>{!showingDashboardJobs && corpusReadiness?.status === "unavailable" ? "A new shortlist will be available after the job sources are refreshed." : dashboardView.empty}</span>
        </div>
      ) : !emptySearch && (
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
              <select value={selectedSort} onChange={(event) => setSortValue(event.target.value)}>
                {JOB_SORT_OPTIONS.filter((option) => showPriority || option.value !== "priority").map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </label>
          </div>
          {showPriority && (
            <details className="score-guide">
              <summary>How match and priority work</summary>
              <p><strong>Match</strong> combines role (30 points), required skills (25), project experience (20), preferred skills (10), major (10) and industry (5). It does not predict interview chances.</p>
              <p><strong>Application priority</strong> combines match, location, timing, eligibility, confidence and feedback. Apply Now is band A (70+). Apply Later includes B (55+) and C (35+). Skip is D (below 35).</p>
              {coverage && <p>In V4, Apply Now also requires a direct role match, strong evidence and no outstanding eligibility checks. Related roles and exploration results stay below band A.</p>}
              <p><strong>Confidence</strong> reflects the available evidence. Open More detail to see which requirements affect the result. Confirm eligibility and sponsorship details before applying.</p>
              <p>On new shortlists, <strong>Recommended</strong> favors a wider mix of employers in the first 10 results when scores are close. <strong>More companies</strong> shows one role per employer in each priority band before showing a second. Both keep scores unchanged.</p>
              <p>More companies, Highest match and Highest priority keep blocked roles last.</p>
            </details>
          )}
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
