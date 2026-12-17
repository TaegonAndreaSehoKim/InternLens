const groups = {
  direct: "Direct roles",
  adjacent: "Related roles",
  uncertain: "Needs review",
  unrelated: "Outside goals"
};

export function roleGroups(jobs, coverage) {
  if (coverage?.mode !== "targeted") return [];
  const counts = {};
  for (const job of jobs) {
    const key = job.role_relation;
    if (!groups[key]) return [];
    counts[key] = (counts[key] ?? 0) + 1;
  }
  return Object.entries(groups).filter(([key]) => counts[key]).map(([key, name]) => ({
    key, name, count: counts[key]
  }));
}

function scopeSummary(coverage, empty) {
  if (empty && coverage.mode === "explore") {
    return "No internships were available to explore. Review your requirements and check previously applied or hidden jobs.";
  }
  if (coverage.mode === "explore") {
    return "You explored internships without a target. Choose a role in your profile to get Apply Now recommendations.";
  }
  if (!coverage.direct) {
    return coverage.uncertain
      ? "No direct roles were confirmed. Some postings had too little detail to classify."
      : "No direct openings matched your chosen roles in this search.";
  }
  if (coverage.blocked_direct === coverage.direct) {
    return "All direct roles had an eligibility conflict. Review your availability and requirements.";
  }
  if (coverage.hidden_direct && coverage.hidden_direct + coverage.blocked_direct === coverage.direct) {
    return "All remaining direct roles were filtered out. Check your applied and hidden jobs.";
  }
  return coverage.include_adjacent
    ? "This search included related roles. Review them separately from direct matches."
    : "This search focused on your chosen roles. You can include related roles in your profile.";
}

export function RoleCoverage({ coverage, choices, selected, onChange, empty }) {
  const exploring = coverage.mode === "explore";
  return (
    <section className="role-coverage" aria-label="Search coverage">
      <strong>{exploring ? "Explore" : "Targeted search"} · V4</strong>
      <p>{scopeSummary(coverage, empty)}</p>
      {empty && !coverage.include_adjacent && coverage.adjacent > 0 && (
        <p>This search also found {coverage.adjacent} related {coverage.adjacent === 1 ? "role" : "roles"} before eligibility checks.
          Enable related roles in your profile to include them in your next search.</p>
      )}
      {!exploring && (
        <details>
          <summary>{coverage.direct} direct · {coverage.blocked_direct} blocked · {coverage.hidden_direct} filtered</summary>
          <p>Counts describe the original search before display filters. Filtering includes duplicates and previously applied or hidden jobs.</p>
          <p>{coverage.adjacent} related roles · {coverage.uncertain} unclassified</p>
          <p>{coverage.include_adjacent ? "Direct and related roles" : "Direct roles only"}
            {coverage.strict_term && " · Target term required"}
            {coverage.catalog_version && ` · Role catalog ${coverage.catalog_version}`}
          </p>
        </details>
      )}
      {empty && <a href="#profile">Review profile</a>}
      {choices.length > 1 && (
        <div className="role-groups" role="group" aria-label="Role groups">
          {choices.map(({ key, name, count }) => (
            <button key={key} type="button" aria-pressed={key === selected}
              onClick={() => onChange(key)}>{name} <strong>{count}</strong></button>
          ))}
        </div>
      )}
    </section>
  );
}
