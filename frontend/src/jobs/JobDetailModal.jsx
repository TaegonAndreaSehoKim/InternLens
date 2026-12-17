import { jobLabel } from "../format";
import { Modal } from "../ui/Modal";
import { checkedAgeLabel, hasPriorityModel, postedAgeLabel } from "../recommendationHelpers";
import { positiveEvidence, skillGapSignals, skillSignals, watchoutEvidence } from "./matchSignals";
import { AssessmentEvidence, AssessmentSummary } from "./Assessment";

export function JobDetailModal({ detail, summaryJob, status, onClose, onOpenApplication }) {
  const isOpen = status.loading || status.error || detail || summaryJob;
  if (!isOpen) {
    return null;
  }

  const visibleJob = detail ?? summaryJob;
  const showPriority = hasPriorityModel(summaryJob);
  const matchedSkills = skillSignals(summaryJob ?? {});
  const skillGaps = skillGapSignals(summaryJob ?? {});
  const positives = positiveEvidence(summaryJob ?? {});
  const watchouts = watchoutEvidence(summaryJob ?? {});
  const fullDescription = detail?.description && detail.description !== detail.short_description
    ? detail.description
    : "";
  const metaItems = visibleJob
    ? [
        jobLabel(visibleJob.company),
        jobLabel(visibleJob.location),
        visibleJob.team,
        visibleJob.department !== visibleJob.team ? visibleJob.department : "",
        visibleJob.remote_status,
        postedAgeLabel(visibleJob.posting_date),
        visibleJob.source ? `Source: ${visibleJob.source}` : ""
      ].filter(Boolean)
    : [];
  const requirements = detail?.possible_requirements?.filter(Boolean) ?? [];
  const blockers = detail?.possible_blockers?.filter(Boolean) ?? [];
  const signals = detail?.internship_signals?.filter(Boolean) ?? [];

  return (
    <Modal className="job-detail-modal" labelledBy="job-detail-title" onClose={onClose}>
      <div className="modal-heading">
        <div>
          <p className="eyebrow">Job details</p>
          <h2 id="job-detail-title">{jobLabel(visibleJob?.title ?? "Loading job")}</h2>
          {metaItems.length > 0 && (
            <div className="detail-meta">
              {[...new Set(metaItems)].map((item) => (
                <span key={item}>{item}</span>
              ))}
            </div>
          )}
        </div>
        <button type="button" onClick={onClose}>
          Close
        </button>
      </div>

      {status.loading ? (
        <div className="detail-loading">Loading details...</div>
      ) : status.error ? (
        <div className="detail-error">{status.error}</div>
      ) : (
        detail && (
          <div className="detail-content">
            <div className="detail-actions">
              {detail.application_link && (
                <a href={detail.application_link} onClick={onOpenApplication} target="_blank" rel="noreferrer">
                  Apply
                </a>
              )}
              {detail.source_url && (
                <a href={detail.source_url} target="_blank" rel="noreferrer">
                  Source posting
                </a>
              )}
            </div>

            <section>
              <h3>Posting summary</h3>
              <p>{detail.short_description || summaryJob?.summary || detail.description || "No description available."}</p>
              {fullDescription && (
                <details className="detail-description">
                  <summary>Full posting text</summary>
                  <p>{fullDescription}</p>
                </details>
              )}
            </section>

            <section>
              <h3>Application decision</h3>
              {showPriority ? (
                <>
                  <AssessmentSummary job={summaryJob} />
                  <AssessmentEvidence job={summaryJob} />
                </>
              ) : (
                <>
                  <div className="detail-signal-columns">
                    <DetailList title="Why it fits" items={positives} empty="No strong positive signals surfaced." />
                    <DetailList title="What to check" items={watchouts} empty="No major watchouts surfaced." />
                  </div>
                  {(matchedSkills.length > 0 || skillGaps.length > 0) && (
                    <div className="detail-decision-tags">
                      {matchedSkills.slice(0, 6).map((skill) => <span key={`match-${skill}`}>{skill}</span>)}
                      {skillGaps.slice(0, 4).map((skill) => <span className="gap" key={`gap-${skill}`}>Check {skill}</span>)}
                    </div>
                  )}
                </>
              )}
            </section>

            <section>
              <h3>Requirements</h3>
              {requirements.length > 0 ? (
                <ul>
                  {requirements.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              ) : (
                <p>{detail.min_qualifications || "No structured requirements found."}</p>
              )}
            </section>

            {detail.preferred_qualifications && (
              <section>
                <h3>Preferred qualifications</h3>
                <p>{detail.preferred_qualifications}</p>
              </section>
            )}

            <section>
              <h3>Posting signals</h3>
              {signals.length > 0 || blockers.length > 0 ? (
                <div className="detail-signal-columns">
                  <DetailList title="Internship signals" items={signals} empty="No strong internship signals found." />
                  <DetailList title="Possible blockers" items={blockers} empty="No additional restrictions identified in the posting." />
                </div>
              ) : (
                <p>No extra signals found.</p>
              )}
            </section>

            <section>
              <h3>Source freshness</h3>
              <div className="detail-meta">
                {detail.fetched_at && <span>{checkedAgeLabel(detail.fetched_at)}</span>}
                {detail.expires_at && <span>Refresh by {detail.expires_at}</span>}
                {detail.freshness_days !== null && detail.freshness_days !== undefined && (
                  <span>Valid for {detail.freshness_days} days after the source check</span>
                )}
              </div>
            </section>
          </div>
        )
      )}
    </Modal>
  );
}

function DetailList({ title, items, empty }) {
  return (
    <div>
      <strong>{title}</strong>
      {items.length > 0 ? (
        <ul>
          {items.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      ) : (
        <p>{empty}</p>
      )}
    </div>
  );
}
