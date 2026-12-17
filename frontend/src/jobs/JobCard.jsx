import { jobLabel } from "../format";
import { Bookmark, ChevronDown, EyeOff, MapPin, ArrowUpRight, Send, Undo2 } from "lucide-react";
import {
  actionClass, actionLabel, actionValue, checkedAgeLabel, displayScore, freshnessStatus, hasPriorityModel,
  postedAgeLabel, stateAgeLabel
} from "../recommendationHelpers";
import { clearActionLabel, JOB_STATE_LABELS } from "./jobState";
import {
  compactScoreSignals, eligibilityLabel, matchBreakdown, positiveEvidence, prioritizedSkillGaps,
  scoreExplanation, skillGapSignals, skillSignals, watchoutEvidence
} from "./matchSignals";
import { AssessmentEvidence, AssessmentSummary } from "./Assessment";

export function JobCard({
  job,
  busy,
  expanded,
  applicationOpened,
  onToggleExpanded,
  onAddSkill,
  onOpenDetails,
  onOpenApplication,
  onAction
}) {
  const score = displayScore(job);
  const showPriority = hasPriorityModel(job);
  const label = actionLabel(job);
  const action = actionValue(job);
  const postedAge = postedAgeLabel(job.posting_date);
  const checkedAge = checkedAgeLabel(job.fetched_at);
  const freshness = freshnessStatus(job.expires_at);
  const currentState = job.user_job_state;
  const stateAge = stateAgeLabel(currentState, job.user_job_state_updated_at);
  const positives = positiveEvidence(job);
  const watchouts = watchoutEvidence(job);
  const skills = skillSignals(job);
  const skillGaps = skillGapSignals(job);
  const skillGapItems = prioritizedSkillGaps(job);
  const breakdown = matchBreakdown(job);
  const compactSignals = showPriority ? [] : compactScoreSignals(breakdown);
  const explanation = scoreExplanation(job, breakdown);
  const eligibility = eligibilityLabel(job.eligibility_status);
  const blocked = job.eligibility_status === "blocked" || Boolean(job.blocking_issues?.length);
  const issue = blocked ? job.blocking_issues?.[0] || job.watchouts?.[0] : job.verification_issues?.[0];
  const isSaved = currentState === "saved";
  const isApplied = currentState === "applied";
  const isDismissed = currentState === "dismissed";

  return (
    <article className={`job-card panel ${actionClass(label ?? action)}`}>
      <div className="job-heading">
        <div className="monogram" aria-hidden="true">{job.company?.[0]?.toUpperCase()}</div>
        <div>
          <div className="job-meta">
            <strong>{jobLabel(job.company)}</strong>
            {label && <span className={`action-pill ${actionClass(label)}`}>{label}</span>}
            {currentState && <span className="state-pill">{JOB_STATE_LABELS[currentState]}</span>}
          </div>
          <h3>{jobLabel(job.title)}</h3>
          <div className="job-meta">
            {job.location && <span><MapPin />{jobLabel(job.location)}</span>}
            {postedAge && <span title={job.posting_date}>{postedAge}</span>}
            {freshness && <span className={freshness.tone} title={checkedAge}>{freshness.label}</span>}
            {stateAge && <span>{stateAge}</span>}
          </div>
        </div>
        <ScoreDial score={score} fitLevel={job.fit_level} />
      </div>
      {showPriority && <AssessmentSummary job={job} />}
      <SignalSnapshot skills={skills} skillGaps={skillGaps} compactSignals={compactSignals} />
      {explanation && explanation !== issue && <p className="score-explanation">{explanation}</p>}
      {issue && (
        <p className="blocker"><strong>{blocked ? "Eligibility check" : "Verify before applying"}</strong> {issue}</p>
      )}
      {expanded && showPriority && <AssessmentEvidence job={job} onAddSkill={onAddSkill} />}
      {expanded && !showPriority && (
        <div className="job-expanded-content">
          {job.summary && <p>{job.summary}</p>}
          {(skills.length > 0 || skillGaps.length > 0) && (
            <SkillSignalPanel skills={skills} gapItems={skillGapItems} onAddSkill={onAddSkill} />
          )}
          {eligibility && <strong>{eligibility}</strong>}
          {breakdown.length > 0 && <MatchBreakdown items={breakdown} />}
          {Boolean(job.feedback_adjustment) && (
            <section>
              <h4>Feedback adjustment {job.feedback_adjustment > 0 ? "+" : ""}{job.feedback_adjustment} points</h4>
              <p>Based on your activity on similar roles.</p>
              {job.feedback_explanations?.map((item) => (
                <div key={item.source_job_id}>
                  {jobLabel(item.source_job_title)} ({item.feedback_label}) · {item.adjustment > 0 ? "+" : ""}{item.adjustment}
                </div>
              ))}
            </section>
          )}
          <div className="evidence-grid">
            <EvidenceList title="Why it fits" items={positives} empty="No strong positive signals surfaced." />
            <EvidenceList title="What to check" items={watchouts} empty="No major watchouts surfaced." />
          </div>
        </div>
      )}
      <div className="job-actions">
        <button aria-expanded={expanded} onClick={onToggleExpanded}>
          {expanded ? "Less detail" : "More detail"} <ChevronDown />
        </button>
        <button onClick={onOpenDetails}>Details</button>
        {!isApplied && !isDismissed && (
          <button disabled={busy || isSaved} onClick={() => onAction(job.job_id, "save")}>
            <Bookmark />{isSaved ? "Saved" : "Save"}
          </button>
        )}
        {!isDismissed && (
          <button disabled={busy || isApplied} onClick={() => onAction(job.job_id, "apply")}>
            <Send />{isApplied ? "Applied" : "Mark applied"}
          </button>
        )}
        {!isApplied && (
          <button disabled={busy || isDismissed} onClick={() => onAction(job.job_id, "dismiss")}>
            <EyeOff />{isDismissed ? "Hidden" : "Hide role"}
          </button>
        )}
        {currentState && (
          <button disabled={busy} onClick={() => onAction(job.job_id, "clear")}>
            <Undo2 />{clearActionLabel(currentState)}
          </button>
        )}
        {job.application_link && (
          <a href={job.application_link} target="_blank" rel="noreferrer" onClick={onOpenApplication}>
            Open <ArrowUpRight />
          </a>
        )}
      </div>
      {applicationOpened && !isApplied && !isDismissed && (
        <div className="opened-followup">
          <strong>Application opened</strong>
          <span>Mark it applied after submitting your application.</span>
          {!isSaved && <button disabled={busy} onClick={() => onAction(job.job_id, "save")}>Save for later</button>}
        </div>
      )}
    </article>
  );
}

function SignalSnapshot({ skills, skillGaps, compactSignals }) {
  if (!skills.length && !skillGaps.length && !compactSignals.length) return null;
  const visibleSkills = skills.slice(0, 4);
  const visibleGaps = skillGaps.slice(0, 2);

  return (
    <div className="signal-snapshot" aria-label="Recommendation signal summary">
      {visibleSkills.length > 0 && (
        <div>
          <span>Matched</span>
          <strong>{visibleSkills.join(", ")}{skills.length > visibleSkills.length ? ` +${skills.length - visibleSkills.length}` : ""}</strong>
        </div>
      )}
      {visibleGaps.length > 0 && (
        <div>
          <span>Check</span>
          <strong>{visibleGaps.join(", ")}{skillGaps.length > visibleGaps.length ? ` +${skillGaps.length - visibleGaps.length}` : ""}</strong>
        </div>
      )}
      {compactSignals.map((item) => (
        <div key={item.label}>
          <span>{item.label}</span>
          <strong>{item.value}</strong>
        </div>
      ))}
    </div>
  );
}

function SkillSignalPanel({ skills, gapItems, onAddSkill }) {
  const gaps = gapItems ?? [];

  return (
    <div className="skill-signal-panel" aria-label="Skill match and gap signals">
      {skills.length > 0 && (
        <div>
          <strong>Matched skills</strong>
          <div className="skill-chip-row matched" aria-label="Matched skills">
            {skills.map((skill) => (
              <span key={skill}>{skill}</span>
            ))}
          </div>
        </div>
      )}
      {gaps.length > 0 && (
        <div>
          <strong>Skill gaps</strong>
          <p>Shown in the priority order used by the scorer.</p>
          <div className="skill-chip-row gaps" aria-label="Skill gaps">
            {gaps.map((item) => (
              <button key={item.skill} type="button" onClick={() => onAddSkill(item.skill)} title={`Add ${item.skill} to profile skills`}>
                <strong>{item.skill}</strong>
                <small>{item.priorityLabel}</small>
                <span>Add</span>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
function MatchBreakdown({ items }) {
  return (
    <div className="match-breakdown" aria-label="Match breakdown">
      <div className="match-breakdown-heading">
        <strong>Match breakdown</strong>
        <span>signals used for ranking</span>
      </div>
      <div className="match-signal-grid">
        {items.map((item) => (
          <div key={item.label} className="match-signal">
            <div className="match-signal-top">
              <span>{item.label}</span>
              <strong>{item.value}</strong>
            </div>
            <div className="signal-meter" aria-hidden="true">
              <span style={{ width: `${item.percent ?? 0}%` }} />
            </div>
            <small>{item.detail}</small>
          </div>
        ))}
      </div>
    </div>
  );
}

function ScoreDial({ score, fitLevel }) {
  return (
    <div className={`score-dial ${fitLevel}`} style={{ "--score": `${score ?? 0}%` }}
      role="img" aria-label={score === null ? "Match score unavailable" : `Match score ${score} out of 100`}>
      <strong>{score ?? "--"}</strong>
      <span>{score === null ? "No score" : "Match"}</span>
    </div>
  );
}

function EvidenceList({ title, items = [], empty }) {
  const visibleItems = items.filter(Boolean).slice(0, 3);

  return (
    <div className="evidence-list">
      <h4>{title}</h4>
      {visibleItems.length === 0 ? (
        <p>{empty}</p>
      ) : (
        <ul>
          {visibleItems.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      )}
    </div>
  );
}
