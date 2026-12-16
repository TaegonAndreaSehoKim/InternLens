import { useId, useState } from "react";
import { ArrowRight, Check, Circle, CircleCheck, CloudUpload, GraduationCap, Pencil, Plus, SlidersHorizontal, Sparkles, X } from "lucide-react";
import { DEGREE_OPTIONS, MAJOR_OPTIONS, ROLE_OPTIONS, SKILL_OPTIONS, LOCATION_OPTIONS, INDUSTRY_OPTIONS } from "../profileOptions";
import { addCsvItems, compactListLabel, csvToList, hasCsvItem, profileSummary, removeCsvItem } from "./profileForm";
import { displayLabel } from "../format";
import { ResumeImportReview } from "./ResumeImportReview";

function ResumeUpload({ busy, onUpload, children }) {
  return (
    <label className="resume-upload-control">
      <input type="file" accept=".pdf,.docx,.txt,.md" disabled={busy}
        onChange={(event) => {
          const file = event.target.files?.[0];
          if (file) onUpload(file);
          event.target.value = "";
        }}
      />
      {children}
    </label>
  );
}

export function ProfilePanel({
  form,
  setForm,
  profileState,
  quality,
  busy,
  onCancel,
  onSubmit,
  isEditing,
  onEditProfile,
  onResumeUpload,
  resumeImport,
  onResumeAcceptAll,
  onResumeAcceptSuggestion,
  onResumeSkipSuggestion,
  onResumeDismiss
}) {
  function update(field, value) {
    setForm((current) => ({ ...current, [field]: value }));
  }

  const remotePreferred = hasCsvItem(form.preferred_locations, "Remote");
  const locationValue = removeCsvItem(form.preferred_locations, "Remote");

  function updateLocations(value) {
    update("preferred_locations", remotePreferred ? addCsvItems(value, ["Remote"]) : value);
  }

  function updateRemotePreference(checked) {
    update(
      "preferred_locations",
      checked ? addCsvItems(form.preferred_locations, ["Remote"]) : removeCsvItem(form.preferred_locations, "Remote")
    );
  }

  if (!isEditing) {
    return <ProfileSummaryPanel {...{ form, busy, onEditProfile, onResumeUpload }} />;
  }

  return (
    <section className="profile-setup" id="profile">
      <div className="panel profile-editor">
        <section className="resume-import-panel" aria-label="Resume import">
          <CloudUpload size={28} />
          <div>
            <strong>Import resume</strong>
            <span>Review suggestions from a PDF, DOCX, TXT or Markdown file.</span>
          </div>
          <ResumeUpload busy={busy} onUpload={onResumeUpload}>Choose resume</ResumeUpload>
        </section>
        <fieldset disabled={busy}>
          <legend className="sr-only">Profile information</legend>
          <ResumeImportReview
            resumeImport={resumeImport}
            onAcceptAll={onResumeAcceptAll}
            onAcceptSuggestion={onResumeAcceptSuggestion}
            onSkipSuggestion={onResumeSkipSuggestion}
            onDismiss={onResumeDismiss}
          />
          <h2><GraduationCap /> Education and skills</h2>
          <div className="form-grid">
            <label>
              Graduation month
              <input type="month" required value={form.grad_date} onChange={(event) => update("grad_date", event.target.value)} />
            </label>
            <label>
              Degree
              <select value={form.degree_level} onChange={(event) => update("degree_level", event.target.value)}>
                <option value="">Select degree</option>
                {DEGREE_OPTIONS.map((degree) => (
                  <option key={degree} value={degree}>
                    {degree}
                  </option>
                ))}
              </select>
            </label>
            <ChipSelector
              title="Majors"
              value={form.major}
              options={MAJOR_OPTIONS}
              customPlaceholder="Search major"
              onChange={(value) => update("major", value)}
            />
            <ChipSelector
              title="Skills"
              value={form.extracted_skills}
              options={SKILL_OPTIONS}
              customPlaceholder="Search or add skill"
              onChange={(value) => update("extracted_skills", value)}
            />
          </div>
          <h2><SlidersHorizontal /> Preferences <small>Optional</small></h2>
          <div className="form-grid">
            <label>
              Experience in years
              <input
                type="number"
                min="0"
                value={form.years_of_experience}
                onChange={(event) => update("years_of_experience", event.target.value)}
              />
            </label>
            <ChipSelector
              title="Preferred roles"
              value={form.preferred_roles}
              options={ROLE_OPTIONS}
              customPlaceholder="Add another role"
              onChange={(value) => update("preferred_roles", value)}
            />
            <ChipSelector
              title="Locations"
              value={locationValue}
              options={LOCATION_OPTIONS}
              customPlaceholder="Add another location"
              onChange={updateLocations}
            />
            <label className="check-row location-remote-toggle">
              <input
                type="checkbox"
                checked={remotePreferred}
                onChange={(event) => updateRemotePreference(event.target.checked)}
              />
              Include remote roles
            </label>
            <ChipSelector
              title="Industries"
              value={form.target_industries}
              options={INDUSTRY_OPTIONS}
              customPlaceholder="Add another industry"
              onChange={(value) => update("target_industries", value)}
            />
            <label className="check-row">
              <input
                type="checkbox"
                checked={form.sponsorship_need}
                onChange={(event) => update("sponsorship_need", event.target.checked)}
              />
              Needs sponsorship
            </label>
            <label className="wide">
              Additional background
              <textarea
                value={form.resume_text}
                placeholder="Projects, coursework or research interests"
                onChange={(event) => update("resume_text", event.target.value)}
              />
            </label>
          </div>
          {(!Number.isInteger(Number(form.years_of_experience)) || Number(form.years_of_experience) < 0) &&
            <p role="alert">Use a whole number of years, starting at zero.</p>}
        </fieldset>
      </div>
      <aside className="panel readiness">
        <ProfileQuality quality={quality} />
        {import.meta.env.VITE_SAMPLE_MODE === "true" && profileState === "draft" && !quality.isReady && (
          <button type="button" disabled={busy} onClick={() => setForm((current) => ({
            ...current,
            degree_level: current.degree_level || "Bachelor's",
            grad_date: current.grad_date || `${new Date().getFullYear() + 2}-05`,
            major: current.major || "Computer Science",
            extracted_skills: addCsvItems(current.extracted_skills, ["Python", "SQL", "AWS", "Docker"])
          }))}>
            <Sparkles /> Fill example
          </button>
        )}
        <button type="button" className="primary-action" disabled={busy || !quality.isReady} onClick={onSubmit}>
          Save profile <ArrowRight />
        </button>
        {profileState !== "draft" && onCancel && (
          <button type="button" disabled={busy} onClick={onCancel}>
            {profileState === "changed" ? "Discard changes" : "Cancel"}
          </button>
        )}
      </aside>
    </section>
  );
}

function ProfileSummaryPanel({ form, busy, onEditProfile, onResumeUpload }) {
  const summary = profileSummary(form);
  const summaryItems = [
    ["Education", summary.degree],
    ["Majors", compactListLabel(summary.majors.map(displayLabel), "No major selected")],
    ["Roles", compactListLabel(summary.roles.map(displayLabel), "Any internship role")],
    ["Skills", `${summary.skills.length} selected`],
    ["Locations", compactListLabel(summary.locations.map(displayLabel), "Any location")],
    ["Industries", compactListLabel(summary.industries.map(displayLabel), "Any industry")]
  ];
  const featuredSkills = summary.skills.slice(0, 8);
  return (
    <section className="panel profile-summary" id="profile">
      <h2>Saved candidate</h2>
      <dl>
        {summaryItems.map(([label, value]) => (
          <div key={label}><dt>{label}</dt><dd>{value}</dd></div>
        ))}
      </dl>
      <div className="tags">{featuredSkills.map((skill) => <span key={skill}>{displayLabel(skill)}</span>)}</div>
      <button disabled={busy} onClick={onEditProfile}><Pencil /> Edit profile</button>
      <ResumeUpload busy={busy} onUpload={onResumeUpload}><CloudUpload /> Import resume</ResumeUpload>
    </section>
  );
}

export function ProfileQuality({ quality }) {
  function checklist(required) {
    return quality.items.filter((item) => item.required === required).map((item) => (
      <div key={item.label} className={item.complete ? "complete" : ""}>
        {item.complete ? <CircleCheck /> : <Circle />}
        <div>
          <strong>{item.label}</strong>
          {!item.complete && <small>{item.detail}</small>}
        </div>
      </div>
    ));
  }
  return (
    <div className="quality-card">
      <h2>Matching readiness</h2>
      <progress max={quality.requiredTotal} value={quality.requiredComplete} aria-label="Matching readiness" />
      <p role="status">{quality.requiredComplete} of {quality.requiredTotal} essentials complete</p>
      <div className="quality-list">{checklist(true)}</div>
      <details>
        <summary>Optional signals</summary>
        <div className="quality-list">{checklist(false)}</div>
      </details>
    </div>
  );
}

function ChipSelector({ title, value, options = [], customPlaceholder, onChange }) {
  const [query, setQuery] = useState("");
  const selectedItems = csvToList(value);
  const normalizedSelected = new Set(selectedItems.map((item) => item.toLowerCase()));
  const normalizedQuery = query.trim().toLowerCase();
  const suggestions = options
    .filter((item) => !normalizedSelected.has(item.toLowerCase()))
    .filter((item) => !normalizedQuery || item.toLowerCase().includes(normalizedQuery))
    .slice(0, 10);

  function removeItem(item) {
    onChange(removeCsvItem(value, item));
  }

  function addItems(items) {
    if (items.length === 0) {
      return;
    }
    onChange(addCsvItems(value, items));
    setQuery("");
  }

  function addQuery() {
    addItems(csvToList(query));
  }

  const id = useId();
  const [active, setActive] = useState(-1);
  const [open, setOpen] = useState(false);
  const expanded = open && suggestions.length > 0;
  function choose(item) {
    addItems([item]);
    setActive(-1);
    setOpen(false);
  }

  return (
    <div className="selector-field wide" onBlur={(event) => {
      if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false);
    }}>
      <label htmlFor={id}>{title}</label>
      <div className="search-select">
        <input id={id} role="combobox" aria-autocomplete="list" aria-expanded={expanded}
          aria-controls={expanded ? id + "-options" : undefined}
          aria-activedescendant={expanded && active >= 0 ? id + "-" + active : undefined}
          value={query} placeholder={customPlaceholder}
          onFocus={() => setOpen(true)}
          onClick={() => setOpen(true)}
          onChange={(event) => { setQuery(event.target.value); setOpen(true); setActive(-1); }}
          onKeyDown={(event) => {
            if (event.nativeEvent.isComposing) return;
            if (event.key === "Escape") { setOpen(false); setActive(-1); }
            if (event.key === "Enter") {
              event.preventDefault();
              if (expanded && suggestions[active]) choose(suggestions[active]);
              else { addQuery(); setOpen(false); }
            }
            if (["ArrowDown", "ArrowUp"].includes(event.key) && suggestions.length) {
              event.preventDefault();
              setOpen(true);
              const index = event.key === "ArrowDown" ? (active + 1) % suggestions.length
                : active <= 0 ? suggestions.length - 1 : active - 1;
              setActive(index);
              document.getElementById(id + "-" + index)?.scrollIntoView?.({ block: "nearest" });
            }
          }}
        />
        <button type="button" disabled={!query.trim()} onClick={() => { addQuery(); setOpen(false); }}>
          <Plus /> Add
        </button>
        {expanded && (
          <div role="listbox" id={id + "-options"} className="suggestion-menu" aria-label={title}>
            {suggestions.map((item, index) => (
              <button type="button" role="option" aria-selected={index === active} id={id + "-" + index} key={item}
                tabIndex={-1} onMouseDown={(event) => event.preventDefault()} onClick={() => choose(item)}>
                {item}{index === active && <Check />}
              </button>
            ))}
          </div>
        )}
      </div>
      {selectedItems.length > 0 && (
        <div className="selected-chip-row" aria-label={`Selected ${title.toLowerCase()}`}>
          {selectedItems.map((item) => (
            <button key={item} type="button" onClick={() => removeItem(item)} aria-label={`Remove ${item}`}>
              {displayLabel(item)}<X />
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
