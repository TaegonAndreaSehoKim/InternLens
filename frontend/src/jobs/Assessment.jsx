import { displayLabel, jobLabel, titleCase } from "../format";
import { matchBreakdown, skillGapSignals, skillLabels, skillSignals, watchoutEvidence } from "./matchSignals";

const eligibilityLabels = {
  eligible: "Eligible",
  needs_verification: "Needs verification",
  blocked: "Blocked"
};

const relationLabels = {
  direct: "Direct match",
  adjacent: "Related work",
  unrelated: "Outside search goals",
  uncertain: "Role unconfirmed",
  explore: "Exploring"
};

const locationLabels = {
  open: "No preference",
  matched: "Matches preference",
  mismatch: "Outside preference",
  unknown: "Unknown"
};

const priorityFactors = [
  ["location", "Location"], ["freshness", "Posting age"], ["deadline", "Deadline"],
  ["verification", "Verification"], ["confidence", "Confidence"]
];

const formatDeadline = new Intl.DateTimeFormat("en-US", {
  dateStyle: "medium", timeStyle: "short", timeZone: "UTC"
});

function signed(value) {
  return value > 0 ? `+${value}` : value;
}

export function AssessmentSummary({ job }) {
  const band = job.priority_band;
  const hasPriority = Number.isFinite(job.priority_score);
  // Use the absolute cutoff even for a historical run. Its original
  // days_to_deadline would become misleading when opened again later.
  const deadline = Date.parse(job.application_deadline);
  return (
    <>
      {job.scoring_version === "v4" && relationLabels[job.role_relation] && (
        <p className={`role-relation ${job.role_relation}`}>
          <strong>{relationLabels[job.role_relation]}</strong>
          {job.matched_role && <span>{displayLabel(job.matched_role)}</span>}
        </p>
      )}
      <dl className="assessment" aria-label="Application assessment">
        <div>
          <dt>Application priority</dt>
          <dd>
            {band && <span className={`priority-band band-${band}`}>{band}</span>}
            {hasPriority ? `${job.priority_score}/100` : !band && "Unrated"}
          </dd>
        </div>
        <div>
          <dt>Eligibility</dt>
          <dd className={job.eligibility_status}>{eligibilityLabels[job.eligibility_status] ?? "Unknown"}</dd>
        </div>
        <div>
          <dt>Confidence</dt>
          <dd>{job.confidence ? titleCase(job.confidence) : "Unknown"}</dd>
        </div>
        <div>
          <dt>Location</dt>
          <dd>{locationLabels[job.location_status] ?? "Unknown"}</dd>
        </div>
      </dl>
      {Number.isFinite(deadline) && (
        <p className="posting-deadline">Application cutoff <time dateTime={job.application_deadline}>{formatDeadline.format(deadline)} UTC</time></p>
      )}
    </>
  );
}

// Group skills by the employer's requirements. Never infer a requirement
// from its position in the combined list.
function SkillAlternatives({ job }) {
  const groups = (job.required_skill_groups ?? []).filter((group) => group.length >= 2);
  if (!groups.length) return null;
  const matches = new Set((job.required_matches ?? []).map((skill) => skill.toLowerCase()));
  return (
    <div>
      <strong>Alternative requirements</strong>
      <p>One skill from each group is enough.</p>
      <ul className="evidence-rows">
        {groups.map((skills) => {
          const met = skills.some((s) => matches.has(s.toLowerCase()));
          return (
            <li key={skills.join("|")}>
              <span>{skillLabels(skills).join(" or ")}</span>
              <strong className={met ? "met" : "review"}>{met ? "Matched" : "Check"}</strong>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function RoleEvidence({ job }) {
  const similarity = job.semantic_similarity;
  if (!job.role_family && !Number.isFinite(similarity)) return null;
  return (
    <div>
      <dl className="role-evidence">
        {job.role_family && <div><dt>Role family</dt><dd>{titleCase(job.role_family)}</dd></div>}
        {Number.isFinite(similarity) && (
          <div><dt>Local role similarity</dt><dd>{Math.round(similarity * 100)}%</dd></div>
        )}
      </dl>
      {Number.isFinite(similarity) &&
        <p>Local role similarity compares your career goals with the title and responsibilities.</p>}
    </div>
  );
}

function ProjectEvidence({ projects }) {
  if (!projects?.length) return null;
  return (
    <div>
      <strong>Relevant projects</strong>
      <ul className="evidence-rows">
          {projects.map(({ title, strength, skills, outcomes }, index) => (
          <li key={`${title}-${index}`}>
            <div>
              <strong>{title}</strong>
              {skills?.length > 0 && <p>{skillLabels(skills).join(", ")}</p>}
                {outcomes?.length > 0 && <p>Reported measurements · {outcomes.join(", ")}</p>}
            </div>
            {Number.isFinite(strength) && <strong className="met">{Math.round(strength * 100)}% strength</strong>}
          </li>
        ))}
      </ul>
    </div>
  );
}

function SkillEvidence({ job, onAddSkill }) {
  const required = skillLabels(job.required_matches);
  const preferred = skillLabels(job.preferred_matches);
  const requiredGaps = skillLabels(job.required_gaps);
  const preferredGaps = skillLabels(job.preferred_gaps);
  const otherMatches = skillSignals(job).filter((s) => !required.includes(s) && !preferred.includes(s));
  const otherGaps = skillGapSignals(job).filter((s) => !requiredGaps.includes(s) && !preferredGaps.includes(s));
  const groups = [
    ["Required skills matched", required],
    ["Preferred skills matched", preferred],
    ["Other skills matched", otherMatches],
    ["Required skills to check", requiredGaps, true],
    ["Preferred skills to check", preferredGaps, true],
    ["Other skills to check", otherGaps, true]
  ].filter(([, skills]) => skills.length);

  return (
    <>
      {groups.length > 0 && (
        <div className="evidence-grid">
          {groups.map(([title, skills, gap]) => (
            <div key={title}>
              <strong>{title}</strong>
              <div className={`skill-chip-row${gap ? " gaps" : ""}`}>
                {skills.map((skill) => gap && onAddSkill ? (
                  <button type="button" key={skill} aria-label={`Add ${skill} to profile skills`}
                    onClick={() => onAddSkill(skill)}>Add {skill}</button>
                ) : <span key={skill}>{skill}</span>)}
              </div>
            </div>
          ))}
        </div>
      )}
      <SkillAlternatives job={job} />
      <ProjectEvidence projects={job.project_evidence} />
      {job.experience_matches?.length > 0 && (
        <div>
          <strong>Experience evidence</strong>
          <ul>{job.experience_matches.map((item) => <li key={item}>{item}</li>)}</ul>
        </div>
      )}
    </>
  );
}

function PriorityEvidence({ job }) {
  const factors = priorityFactors.map(([key, label]) => [label, job.priority_factors?.[key]])
    .filter(([, value]) => Number.isFinite(value) && value !== 0);
  const adjusted = job.feedback_adjustment ?? job.priority_factors?.feedback;
  const capped = Number.isFinite(job.priority_ceiling) && job.priority_ceiling < 100;
  if (!factors.length && !capped && !adjusted) return null;
  return (
    <div>
      <strong>Application priority factors</strong>
      <div className="priority-factors">
        {factors.map(([label, value]) => <span key={label}>{label} {signed(value)}</span>)}
        {capped && <span>Priority cap {job.priority_ceiling}/100</span>}
      </div>
      {job.priority_limit_reasons?.map((reason) => <p key={reason}>{reason}</p>)}
      {Boolean(adjusted) && (
        <div className="feedback-adjustment">
          <strong>Priority adjustment {signed(adjusted)} points</strong>
          <p>Your activity on similar roles changed application priority. Your match score stays the same.</p>
          {job.feedback_explanations?.map((item) => (
            <div key={item.source_job_id}>
              {jobLabel(item.source_job_title)} ({item.feedback_label}) · {signed(item.adjustment)}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function CoverageNote({ coverage }) {
  if (!Number.isFinite(coverage)) return null;
  if (coverage === 0) return <p>No match criteria could be assessed. The score defaults to zero.</p>;
  return (
    <p>
      Evidence covers {Math.round(coverage * 100)}% of the match weight.
      {coverage < 1 && " Unassessed criteria receive half their weight."}
    </p>
  );
}

export function AssessmentEvidence({ job, onAddSkill }) {
  const components = matchBreakdown(job);
  const reasons = [...new Set([...(job.reasons ?? []), ...(job.why_apply ?? [])])];
  const issues = watchoutEvidence(job);
  return (
    <div className="assessment-evidence">
      <div>
        <div className="match-breakdown-heading">
          <strong>Match breakdown</strong>
          {Number.isFinite(job.score) && <strong>{job.score}/100</strong>}
        </div>
        <CoverageNote coverage={job.evidence_coverage} />
        {components.length > 0 ? (
          <div className="match-signal-grid">
            {components.map(({ label, value, percent }) => (
              <div key={label}>
                <div className="match-signal-top"><span>{label}</span><strong>{value}</strong></div>
                <div className="signal-meter" aria-hidden="true"><span style={{ width: `${percent}%` }} /></div>
              </div>
            ))}
          </div>
        ) : job.evidence_coverage !== 0 && <p>Component scores are unavailable for this result.</p>}
      </div>
      <RoleEvidence job={job} />
      <PriorityEvidence job={job} />
      <SkillEvidence job={job} onAddSkill={onAddSkill} />
      {(reasons.length > 0 || issues.length > 0) && (
        <div className="evidence-grid">
          {reasons.length > 0 && (
            <div>
              <strong>Ranking reasons</strong>
              <ul>{reasons.map((item) => <li key={item}>{item}</li>)}</ul>
            </div>
          )}
          {issues.length > 0 && (
            <div>
              <strong>What to check</strong>
              <ul>{issues.map((item) => <li key={item}>{item}</li>)}</ul>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
