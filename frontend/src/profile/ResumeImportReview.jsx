import { titleCase } from "../format";

function resumeSuggestionLabel(suggestion) {
  if (suggestion.field === "sponsorship_need") {
    return suggestion.value ? "Needs sponsorship" : "No sponsorship needed";
  }
  if (suggestion.field === "years_of_experience") {
    return `${suggestion.value} years of experience`;
  }
  return String(suggestion.value ?? "");
}

function resumeSuggestionQuality(suggestion) {
  const evidence = String(suggestion.evidence?.[0] ?? "");
  const section = evidence.includes(":") ? evidence.split(":")[0] : "";
  const source = section ? ` from ${section} section` : "";
  return `${titleCase(suggestion.confidence ?? "unknown")} confidence${source}`;
}

export function ResumeImportReview({ resumeImport, onAcceptAll, onAcceptSuggestion, onSkipSuggestion, onDismiss }) {
  if (!resumeImport) {
    return null;
  }

  const groups = [
    ["extracted_skills", "Skills"],
    ["majors", "Majors"],
    ["preferred_roles", "Roles"],
    ["target_industries", "Industries"],
    ["preferred_locations", "Locations"],
    ["education", "Education"],
    ["profile_flags", "Profile flags"]
  ]
    .map(([key, label]) => ({
      key,
      label,
      suggestions: resumeImport.suggestions?.[key] ?? []
    }))
    .filter((group) => group.suggestions.length > 0);

  if (groups.length === 0) {
    return (
      <section className="resume-review-panel">
        <div className="resume-review-heading">
          <div>
            <strong>No suggestions left</strong>
            <span>All imported suggestions have been added or skipped. Review the profile fields before saving.</span>
          </div>
          <button type="button" onClick={onDismiss}>Close</button>
        </div>
      </section>
    );
  }

  return (
    <section className="resume-review-panel" aria-label="Resume import suggestions">
      <div className="resume-review-heading">
        <div>
          <strong>Review imported suggestions</strong>
          <span>Only add suggestions that match the profile you want to use for ranking.</span>
        </div>
        <div className="resume-review-actions">
          <button type="button" onClick={onAcceptAll}>Accept all</button>
          <button type="button" onClick={onDismiss}>Dismiss</button>
        </div>
      </div>
      <div className="resume-suggestion-groups">
        {groups.map((group) => (
          <div className="resume-suggestion-group" key={group.key}>
            <h3>{group.label}</h3>
            {group.suggestions.map((suggestion, index) => (
              <div className="resume-suggestion" key={`${group.key}-${suggestion.field}-${suggestion.value}-${index}`}>
                <div className="resume-suggestion-body">
                  <strong>{resumeSuggestionLabel(suggestion)}</strong>
                  <span className={`confidence-chip ${suggestion.confidence}`}>{resumeSuggestionQuality(suggestion)}</span>
                  {suggestion.evidence?.[0] && <small>{suggestion.evidence[0]}</small>}
                </div>
                <div className="resume-suggestion-actions">
                  <button type="button" onClick={() => onAcceptSuggestion(group.key, suggestion)}>Add</button>
                  <button type="button" onClick={() => onSkipSuggestion(group.key, suggestion)}>Skip</button>
                </div>
              </div>
            ))}
          </div>
        ))}
      </div>
    </section>
  );
}
