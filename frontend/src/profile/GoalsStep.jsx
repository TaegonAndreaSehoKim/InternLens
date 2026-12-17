import { useId } from "react";
import { Compass, Plus, Target, X } from "lucide-react";
import { displayLabel } from "../format.js";
import { ROLE_OPTIONS } from "../profileOptions.js";
import { addCsvItems, csvToList, hasCsvItem } from "./profileForm.js";
import { goalsPatch } from "./goalsStep.js";
import "./goalsStep.css";

const sponsorship = {
  required: "Needs sponsorship",
  not_required: "No sponsorship needed",
  unknown: "Unsure"
};

function sponsorAnswer(item) {
  if (item.field === "sponsorship_status") return item.value;
  if (item.field === "sponsorship_need" && typeof item.value === "boolean") {
    return item.value ? "required" : "not_required";
  }
}

function Choices({ title, items, selected, onSelect, current, label = displayLabel }) {
  if (!items.length) return null;
  return (
    <fieldset className="wi-goals-group">
      <legend>{title}</legend>
      {current && <p className="wi-muted">Current · {current}</p>}
      <div className="wi-goals-choices">
        {items.map((item) => (
          <label className="wi-goals-choice" key={item}>
            <input type="checkbox" checked={selected.includes(item)} onChange={() => onSelect(item)} />
            <span>{label(item)}</span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

export function GoalsStep({ base, suggestions, value, onChange, catalog }) {
  const id = useId();
  const roles = catalog?.roles ?? ROLE_OPTIONS;
  const currentRoles = base.preferred_roles?.trim() ?? "";
  const selected = value.preferred_roles;
  const preview = goalsPatch(base, value).preferred_roles ?? currentRoles;
  const available = roles.filter((role) => !hasCsvItem(currentRoles, role) && !selected.includes(role));
  const entered = csvToList(value.query).filter((role) => !hasCsvItem(currentRoles, role));
  const statuses = [...new Set(suggestions.map(sponsorAnswer).filter((answer) =>
    answer === "required" || answer === "not_required"))];

  function options(field) {
    return suggestions.filter((item) => item.field === field).map((item) => item.value);
  }

  function toggle(field, item) {
    const items = value[field];
    const next = items.includes(item) ? items.filter((entry) => entry !== item) : [...items, item];
    const resetMode = field === "preferred_roles" && !next.length;
    onChange({ ...value, [field]: next, replace: resetMode ? false : value.replace });
  }

  function pickOne(field, item) {
    onChange({ ...value, [field]: value[field] === item ? "" : item });
  }

  function addRole() {
    if (!entered.length) return;
    const known = [...value.roleOptions, ...roles];
    const additions = entered.map((name) => known.find((role) => role.toLowerCase() === name.toLowerCase()) ?? name);
    const next = csvToList(addCsvItems(selected.join(", "), additions));
    const roleOptions = csvToList(addCsvItems(value.roleOptions.join(", "), additions));
    onChange({ ...value, query: "", preferred_roles: next, roleOptions });
  }

  return (
    <div className="wi-goals">
      <div className="wi-goals-roles">
        <Choices title="Target roles" current={csvToList(currentRoles).map(displayLabel).join(", ")}
          items={value.roleOptions} selected={selected} onSelect={(item) => toggle("preferred_roles", item)} />
        <div className="wi-goals-search">
          <input aria-label="Add a role" placeholder="Search or add a role" list={id} value={value.query}
            onChange={(event) => onChange({ ...value, query: event.target.value })}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.nativeEvent.isComposing) {
                event.preventDefault();
                addRole();
              }
            }} />
          <datalist id={id}>
            {available.map((role) => <option key={role} value={role} />)}
          </datalist>
          {value.query && (
            <button type="button" className="wi-link" aria-label="Clear role search"
              onClick={() => onChange({ ...value, query: "" })}><X /></button>
          )}
          <button type="button" aria-label="Add role" disabled={!entered.length} onClick={addRole}>
            <Plus aria-hidden="true" /> Add
          </button>
        </div>
        {currentRoles && selected.length > 0 && (
          <div role="radiogroup" aria-label="Update current roles" className="wi-goals-mode">
            {[false, true].map((replace) => (
              <label key={String(replace)}>
                <input type="radio" name={id + "-mode"} checked={value.replace === replace}
                  onChange={() => onChange({ ...value, replace })} />
                {replace ? "Replace current roles" : "Add to current roles"}
              </label>
            ))}
          </div>
        )}
        <div className="wi-goals-preview" aria-live="polite">
          {preview ? <Target aria-hidden="true" /> : <Compass aria-hidden="true" />}
          <div>
            <strong>{preview ? "After import" : "Explore all roles"}</strong>
            <p>{preview ? csvToList(preview).map(displayLabel).join(", ")
              : "Leave roles blank to browse internships without a target."}</p>
          </div>
        </div>
      </div>
      <Choices title="Locations" items={options("preferred_locations")} selected={value.preferred_locations}
        current={base.preferred_locations} onSelect={(item) => toggle("preferred_locations", item)} />
      <Choices title="Industries" items={options("target_industries")} selected={value.target_industries}
        current={base.target_industries} onSelect={(item) => toggle("target_industries", item)} />
      <Choices title="Target term" items={options("target_term")} selected={[value.target_term]}
        current={base.target_term} onSelect={(item) => pickOne("target_term", item)} />
      <Choices title="Visa sponsorship" items={statuses} selected={[value.sponsorship_status]}
        current={sponsorship[base.sponsorship_status ?? "unknown"]} label={(answer) => sponsorship[answer]}
        onSelect={(item) => pickOne("sponsorship_status", item)} />
    </div>
  );
}
