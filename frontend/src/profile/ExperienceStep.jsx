import { useId, useState } from "react";
import { Check, Pencil, RotateCcw } from "lucide-react";
import { addCsvItems, csvToList, MAX_PROJECTS } from "./profileForm";
import { ProjectDetails } from "./ProjectList";
import "./experienceStep.css";

function ProjectCard({ project, original, atLimit, onChange }) {
  const [editing, setEditing] = useState(false);
  const id = useId();
  const title = project.title.trim() || original.title;
  const originalSkills = (original.skills ?? []).join(", ");
  const edited = original.title !== project.title || original.text !== project.text || originalSkills !== project.skills;

  return (
    <article className="wi-exp-card" aria-label={title} data-selected={project.selected}>
      <div className="wi-exp-row">
        <label className="wi-exp-select">
          <input type="checkbox" checked={project.selected} disabled={atLimit && !project.selected}
            onChange={(event) => onChange({ selected: event.target.checked })} />
          <span>{title}</span>
        </label>
        <button type="button" className="wi-link" onClick={() => setEditing(!editing)}
          aria-label={`${editing ? "Done editing" : "Edit"} ${title}`} aria-expanded={editing} aria-controls={id}>
          {editing ? <Check aria-hidden="true" /> : <Pencil aria-hidden="true" />}
          {editing ? "Done" : "Edit"}
        </button>
      </div>
      <div id={id} className="wi-exp-content">
        {editing ? (
          <div className="wi-exp-fields">
            {!project.selected && <p className="wi-muted">Select this project to include your edits.</p>}
            <label className="wi-field">Project title
              <input value={project.title} onChange={(event) => onChange({ title: event.target.value })} />
            </label>
            <label className="wi-field">Description
              <textarea rows={4} value={project.text} onChange={(event) => onChange({ text: event.target.value })} />
            </label>
            <label className="wi-field">Skills (comma-separated)
              <input value={project.skills} onChange={(event) => onChange({ skills: event.target.value })} />
            </label>
            <button type="button" className="wi-link" disabled={!edited}
              onClick={() => onChange({ title: original.title, text: original.text, skills: originalSkills })}>
              <RotateCcw aria-hidden="true" /> Restore original
            </button>
          </div>
        ) : (
          <ProjectDetails project={{ text: project.text, skills: csvToList(addCsvItems(project.skills, [])) }} />
        )}
      </div>
    </article>
  );
}

export function ExperienceStep({ base, suggestions, value, onChange }) {
  const years = suggestions.find((item) => item.field === "years_of_experience");
  const originals = suggestions.filter((item) => item.field === "projects");
  const { projects } = value;
  const selected = projects.filter((item) => item.selected).length;
  const available = MAX_PROJECTS - (base.projects?.length ?? 0);
  const limited = available < projects.length;

  function updateProject(index, patch) {
    onChange({ ...value, projects: projects.map((item, i) => i === index ? { ...item, ...patch } : item) });
  }

  function selectAll() {
    // Fill remaining slots without displacing projects the user explicitly chose.
    let remaining = available - selected;
    const updated = projects.map((item) => {
      if (item.selected || remaining <= 0) return item;
      remaining -= 1;
      return { ...item, selected: true };
    });
    onChange({ ...value, projects: updated });
  }

  return (
    <div className="wi-exp">
      {years && (
        <div className="wi-exp-years">
          <label className="wi-field">Years of experience
            <input type="number" min="0" step="1" inputMode="numeric" value={value.years}
              onChange={(event) => onChange({ ...value, years: event.target.value })} />
          </label>
          <div>
            <span className="wi-muted">Resume estimate</span>
            <button type="button" className="wi-link" disabled={value.years === String(years.value)}
              onClick={() => onChange({ ...value, years: String(years.value) })}>
              Use {years.value} {Number(years.value) === 1 ? "year" : "years"}
            </button>
          </div>
        </div>
      )}
      {projects.length > 0 && (
        <section aria-label="Imported projects">
          <div className="wi-exp-row">
            <strong aria-live="polite">{selected} of {projects.length} selected</strong>
            {projects.length > 1 && (
              <div className="wi-exp-actions">
                <button type="button" className="wi-link" onClick={selectAll}
                  disabled={selected >= available || selected === projects.length}>
                  {limited ? "Fill available slots" : "Select all"}
                </button>
                <button type="button" className="wi-link" disabled={!selected}
                  onClick={() => onChange({ ...value, projects: projects.map((item) => ({ ...item, selected: false })) })}>
                  Clear all
                </button>
              </div>
            )}
          </div>
          {base.projects?.length > 0 && (
            <details className="wi-exp-kept">
              <summary>Keeping {base.projects.length} existing {base.projects.length === 1 ? "project" : "projects"}</summary>
              <p>{base.projects.map((project) => project.title).join(" · ")}</p>
            </details>
          )}
          {limited && (
            <p className="wi-muted">Your profile holds up to {MAX_PROJECTS} projects. You can add {available} more.</p>
          )}
          {projects.map((item, index) => (
            <ProjectCard key={index} project={item} original={originals[index].value}
              atLimit={selected >= available} onChange={(patch) => updateProject(index, patch)} />
          ))}
        </section>
      )}
    </div>
  );
}
