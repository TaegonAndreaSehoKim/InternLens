import { DEGREE_OPTIONS } from "../profileOptions.js";
import { addCsvItems, csvToList, hasCsvItem } from "./profileForm.js";

const labels = { degree_level: "Degree", grad_date: "Graduation month", major: "Major(s)" };

export function EducationStep({ base, suggestions, value, onChange }) {
  const degrees = new Set([...DEGREE_OPTIONS, "JD", base.degree_level, value.degree_level]);
  return (
    <div className="wi-education">
      {Object.entries(labels).map(([field, label]) => {
        if (!(field in value)) return null;
        const imported = suggestions.filter((item) => item.field === field).map((item) => item.value);
        const additions = imported.filter((item) => field !== "major" || !hasCsvItem(value.major, item));
        const proposal = field === "major" ? addCsvItems(value.major, additions) : imported[0];
        const input = {
          id: "wi-" + field, value: value[field],
          onChange: (event) => onChange({ ...value, [field]: event.target.value })
        };
        const changed = base[field] && value[field] && base[field] !== value[field];
        return (
          <div className="wi-edu-field" key={field}>
            <label htmlFor={input.id}>{label}</label>
            {field === "degree_level" ? (
              <select {...input}>
                <option value="">Leave unchanged</option>
                {[...degrees].filter(Boolean).map((degree) => <option key={degree}>{degree}</option>)}
              </select>
            ) : <input {...input} type={field === "grad_date" ? "month" : "text"} />}
            {field === "major" && <span className="wi-muted">Separate multiple majors with commas.</span>}
            <div className="wi-edu-options">
              {additions.length > 0 && value[field] !== proposal && (
                <button className="wi-link" type="button" onClick={() => onChange({ ...value, [field]: proposal })}>
                  {field === "major" && value.major ? "Add " : "Use "}{additions.join(", ")}
                </button>
              )}
              {changed && (
                <button className="wi-link" type="button" onClick={() => onChange({ ...value, [field]: base[field] })}>
                  Keep {base[field]}
                </button>
              )}
              {!base[field] && (field === "major" ? csvToList(value[field]).length > 0 : value[field]) && (
                <button className="wi-link" type="button" aria-label={"Omit " + label}
                  onClick={() => onChange({ ...value, [field]: "" })}>Omit</button>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}
