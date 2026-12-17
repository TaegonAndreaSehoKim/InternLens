import { useId } from "react";
import { Plus, RotateCcw } from "lucide-react";
import { csvToList } from "./profileForm.js";
import { addTypedSkills, initialSkills } from "./skillsStep.js";
import "./skillsStep.css";

function SkillGroup({ label, skills, selected, onToggle }) {
  if (!skills.length) return null;
  return (
    <div className="wi-skills-group" role="group" aria-label={label}>
      <h3>{label}</h3>
      <div className="wi-skills-options">
        {skills.map((name) => (
          <label key={name}>
            <input type="checkbox" checked={selected.includes(name)} onChange={() => onToggle(name)} />
            <span>{name}</span>
          </label>
        ))}
      </div>
    </div>
  );
}

export function SkillsStep({ base, suggestions, value, onChange, catalog }) {
  const id = useId();
  const { selected, custom, input } = value;
  const high = initialSkills(base, suggestions).selected;
  const review = suggestions.filter((skill) => skill.confidence !== "high").map((skill) => skill.value);
  const sources = suggestions.filter((skill) => skill.evidence?.length);
  const existing = csvToList(base.extracted_skills);
  const pending = csvToList(input).length > 0;

  function toggle(name) {
    const next = selected.includes(name) ? selected.filter((item) => item !== name) : [...selected, name];
    // A later uncheck must also override the same skill in a pending paste.
    const typed = csvToList(input);
    const rest = typed.filter((item) => item.toLowerCase() !== name.toLowerCase());
    onChange({ ...value, selected: next, input: typed.length === rest.length ? input : rest.join(", ") });
  }

  function selectGroup(names) {
    // Keep manually entered options available even after clearing the selection.
    const next = addTypedSkills(base, suggestions, value);
    onChange({ ...next, selected: names ?? [...high, ...review, ...next.custom] });
  }

  function add() {
    onChange(addTypedSkills(base, suggestions, value));
  }

  return (
    <div className="wi-skills">
      <div className="wi-skills-bar">
        <strong aria-live="polite">{selected.length} selected</strong>
        <div className="wi-skills-actions">
          <button type="button" className="wi-link" onClick={() => selectGroup()}>Select all</button>
          <button type="button" className="wi-link" onClick={() => selectGroup([])}>Clear all</button>
          <button type="button" className="wi-link" onClick={() => selectGroup(high)}>
            <RotateCcw aria-hidden="true" /> Restore defaults
          </button>
        </div>
      </div>
      {existing.length > 0 && (
        <details className="wi-skills-existing">
          <summary>Keeping {existing.length} existing {existing.length === 1 ? "skill" : "skills"}</summary>
          <p>{existing.join(", ")}</p>
        </details>
      )}
      <SkillGroup label="High confidence" skills={high} selected={selected} onToggle={toggle} />
      <SkillGroup label="Needs review" skills={review} selected={selected} onToggle={toggle} />
      {sources.length > 0 && (
        <details className="wi-skills-evidence">
          <summary>View evidence</summary>
          <dl>
            {sources.map((skill) => (
              <div key={skill.value}>
                <dt>{skill.value}</dt>
                <dd>{skill.evidence.join(" · ")}</dd>
              </div>
            ))}
          </dl>
        </details>
      )}
      <SkillGroup label="Added by you" skills={custom} selected={selected} onToggle={toggle} />
      <div className="wi-skills-entry">
        <label htmlFor={id}>Add a skill</label>
        <div>
          <input id={id} list={id + "-options"} placeholder="Type or search skills" autoComplete="off"
            value={input} onChange={(event) => onChange({ ...value, input: event.target.value })}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.nativeEvent.isComposing) {
                event.preventDefault();
                add();
              }
            }} />
          <datalist id={id + "-options"}>
            {catalog?.skills?.map((name) => <option key={name} value={name} />)}
          </datalist>
          <button type="button" onClick={add} disabled={!pending}><Plus aria-hidden="true" /> Add</button>
        </div>
        <p className="wi-muted">Separate multiple skills with commas. Typed skills are included when you continue.</p>
      </div>
    </div>
  );
}
