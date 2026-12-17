import { useState } from "react";
import { titleCase } from "../format";
import { addCsvItems, MAX_PROJECTS, projectKey } from "./profileForm";
import { isProfileFact } from "./resume";
import { ProjectDetails } from "./ProjectList";

function resumeSuggestionLabel(suggestion) {
  if (suggestion.field === "sponsorship_status") {
    return suggestion.value === "required" ? "Needs sponsorship" : "No sponsorship needed";
  }
  if (suggestion.field === "sponsorship_need") {
    return suggestion.value ? "Needs sponsorship" : "No sponsorship needed";
  }
  if (suggestion.field === "years_of_experience") {
    return `${suggestion.value} years of experience`;
  }
  if (suggestion.field === "target_term") return `Target term · ${suggestion.value}`;
  return String(suggestion.value ?? "");
}

function resumeSuggestionQuality(suggestion) {
  const evidence = String(suggestion.evidence?.[0] ?? "");
  const section = evidence.includes(":") ? evidence.split(":")[0] : "";
  const source = section ? ` from ${section} section` : "";
  return `${titleCase(suggestion.confidence ?? "unknown")} confidence${source}`;
}

function ResumeGoals({ currentRoles, choices, onSelect }) {
  const [selected, setSelected] = useState([]);
  const existing = Boolean(currentRoles?.trim());
  const withAdditions = addCsvItems(currentRoles ?? "", selected);
  const replacement = addCsvItems("", selected);
  return (
    <div className="resume-goals" role="group" aria-label="Review search goals">
      <h3>Choose search goals</h3>
      <p>{existing ? `Current roles · ${currentRoles}` : "You’re exploring all roles."}</p>
      {choices.map((item) => (
        <label key={item.value}>
          <input type="checkbox" checked={selected.includes(item.value)} aria-label={item.value}
            onChange={(event) => setSelected(event.target.checked
              ? [...selected, item.value] : selected.filter((name) => name !== item.value))} />
          <span>{item.value}{item.evidence?.[0] && <small>{item.evidence[0]}</small>}</span>
        </label>
      ))}
      {selected.length > 0 && existing && (
        <div aria-live="polite">
          <p><b>Add</b> · {withAdditions}</p>
          <p><b>Replace</b> · {replacement}</p>
        </div>
      )}
      <div className="resume-review-actions">
        <button type="button" onClick={() => onSelect("keep", [])}>
          {existing ? "Keep current roles" : "Keep exploring"}
        </button>
        <button type="button" disabled={!selected.length} onClick={() => onSelect("add", selected)}>
          {existing ? "Add selected" : "Use selected roles"}
        </button>
        {existing && (
          <button type="button" disabled={!selected.length} onClick={() => onSelect("replace", selected)}>
            Replace current roles
          </button>
        )}
      </div>
    </div>
  );
}

export function ResumeImportReview({
  resumeImport, projectCount = 0, currentRoles, onReplaceRoles, onSelectRoles, v4 = false,
  onAcceptAll, onAcceptSuggestion, onSkipSuggestion, onDismiss
}) {
  if (!resumeImport) {
    return null;
  }

  const labels = {
    projects: "Projects", extracted_skills: "Skills", majors: "Majors",
    preferred_roles: "Roles", target_industries: "Industries", preferred_locations: "Locations",
    education: "Education", target_term: "Internship term", profile_flags: "Profile flags"
  };
  const suggestions = resumeImport.suggestions ?? {};
  const hasFacts = Object.values(suggestions).flat().some(isProfileFact);
  const first = v4 || onReplaceRoles ? ["preferred_roles"] : [];
  const groups = [...new Set([...first, ...Object.keys(labels), ...Object.keys(suggestions)])]
    .filter((key) => suggestions[key]?.length)
    .map((key) => ({ key, label: labels[key] ?? titleCase(key), suggestions: suggestions[key] }));
  const tooManyProjects = projectCount + (suggestions.projects?.length ?? 0) > MAX_PROJECTS;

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
          <span>{v4 ? "Add education, skills and experience together. Confirm roles, preferences and sponsorship separately." :
            "Review each excerpt before adding it. Accept all includes every remaining project and suggestion."}</span>
          <span>Save your profile to keep your selections. The full resume stays out of your profile.</span>
          {tooManyProjects && <p role="alert">Keep up to {MAX_PROJECTS} projects. Skip extras before adding the rest.</p>}
        </div>
        <div className="resume-review-actions">
          {(!v4 || hasFacts) && (
            <button type="button" disabled={tooManyProjects} onClick={onAcceptAll}>
              {v4 ? "Add profile details" : "Accept all"}
            </button>
          )}
          <button type="button" onClick={onDismiss}>Dismiss</button>
        </div>
      </div>
      <div className="resume-suggestion-groups">
        {groups.map((group) => v4 && group.key === "preferred_roles" ? (
          <ResumeGoals key={group.key} currentRoles={currentRoles} choices={group.suggestions} onSelect={onSelectRoles} />
        ) : (
          <div className="resume-suggestion-group" key={group.key}>
            <h3>{group.label}</h3>
            {group.key === "preferred_roles" && currentRoles?.trim() && onReplaceRoles && (
              <div className="resume-suggestion">
                <div className="resume-suggestion-body">
                  <strong>Current roles</strong>
                  <p>{currentRoles}</p>
                  <small>Accept all keeps your current roles. Replace uses only the remaining roles below.</small>
                </div>
                <button type="button" onClick={onReplaceRoles}>Replace existing roles</button>
              </div>
            )}
            {group.suggestions.map((suggestion, index) => group.key === "projects" ? (
              <div className="resume-suggestion project-suggestion" key={projectKey(suggestion.value)}>
                <div className="resume-suggestion-body">
                  <strong>{suggestion.value.title}</strong>
                  <ProjectDetails project={suggestion.value} />
                </div>
                <div className="resume-suggestion-actions">
                  <button type="button" disabled={projectCount >= MAX_PROJECTS}
                    aria-label={`Add project ${suggestion.value.title}`}
                    onClick={() => onAcceptSuggestion(group.key, suggestion)}>Add project</button>
                  <button type="button" aria-label={`Skip project ${suggestion.value.title}`}
                    onClick={() => onSkipSuggestion(group.key, suggestion)}>Skip</button>
                </div>
              </div>
            ) : (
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
