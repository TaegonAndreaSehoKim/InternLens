import { Pencil } from "lucide-react";
import { ProjectDetails } from "./ProjectList.jsx";
import { displayLabel } from "../format.js";
import { csvToList, hasCsvItem } from "./profileForm.js";
import { listFields, stepChanges } from "./importReview.js";

const labels = {
  degree_level: "Degree", grad_date: "Graduation month", major: "Majors", extracted_skills: "Skills",
  years_of_experience: "Years of experience", projects: "Projects", preferred_roles: "Target roles",
  preferred_locations: "Locations", target_industries: "Industries", target_term: "Target term",
  sponsorship_status: "Sponsorship"
};

function readable(field, value) {
  if (field === "sponsorship_status") {
    return { unknown: "Unsure", required: "Needs sponsorship", not_required: "No sponsorship needed" }[value];
  }
  return listFields.has(field) ? csvToList(value).map(displayLabel).join(", ") : String(value);
}

function Change({ field, before, after }) {
  const list = listFields.has(field);
  const replaces = list ? csvToList(before).some((item) => !hasCsvItem(after, item))
    : before !== "" && before != null && field !== "projects";
  const additions = field === "projects" ? after.slice(before.length)
    : list && !replaces ? csvToList(after).filter((item) => !hasCsvItem(before, item)).map(displayLabel) : null;
  return (
    <div className="wi-diff">
      <dt>{labels[field]} {additions && <span>+{additions.length}</span>}</dt>
      <dd>
        {replaces && <span className="wi-before">Before · {readable(field, before)}</span>}
        {field === "projects" ? additions.map((project) => (
          <details key={project.text} className="wi-summary-project">
            <summary>{project.title}</summary>
            <ProjectDetails project={project} />
          </details>
        )) : additions ? <div className="wi-chips">{additions.map((item, i) => <span key={i}>{item}</span>)}</div>
          : <strong>{replaces && "After · "}{readable(field, after)}</strong>}
      </dd>
    </div>
  );
}

export function ImportSummary({ steps, base, warnings, busy, onEdit }) {
  return (
    <div className="wi-summary">
      {steps.map((step, index) => {
        const patch = stepChanges(base, step);
        const fields = step.fields.filter((key) => key in patch);
        return (
          <section className="wi-summary-group" key={step.id}>
            <div className="wi-summary-hd">
              <h2>{step.title}</h2>
              <button type="button" className="wi-link" onClick={() => onEdit(index)}
                aria-label={"Edit " + step.title} disabled={busy}><Pencil aria-hidden="true" /> Edit</button>
            </div>
            {fields.length ? (
              <dl>
                {fields.map((field) => <Change key={field} field={field} before={base[field]} after={patch[field]} />)}
              </dl>
            ) : <p className="wi-muted">{step.skipped ? "Skipped" : "No changes selected"}</p>}
          </section>
        );
      })}
      {warnings.length > 0 && (
        <details className="wi-warnings" open={!steps.length}>
          <summary>Import notes ({warnings.length})</summary>
          <ul>{warnings.map((message) => <li key={message}>{message}</li>)}</ul>
        </details>
      )}
    </div>
  );
}
