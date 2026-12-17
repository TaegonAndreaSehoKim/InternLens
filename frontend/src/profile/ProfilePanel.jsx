import { useId, useState } from "react";
import { ArrowRight, Check, Circle, CircleCheck, CloudUpload, GraduationCap, Pencil, Plus, SlidersHorizontal, Sparkles, Target, X } from "lucide-react";
import {
  COUNTRY_OPTIONS, DEGREE_OPTIONS, MAJOR_OPTIONS, ROLE_OPTIONS, SKILL_OPTIONS, LOCATION_OPTIONS, INDUSTRY_OPTIONS
} from "../profileOptions";
import {
  addCsvItems, compactListLabel, csvToList, hasCsvItem, profileSummary, removeCsvItem,
  MAX_TERM_LENGTH, MAX_WEEKS, validWeeks, sponsorshipFields
} from "./profileForm";
import { displayLabel } from "../format";
import { ResumeImportReview } from "./ResumeImportReview";
import { ProjectList } from "./ProjectList";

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
  catalog,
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
  onResumeReplaceRoles,
  onResumeDismiss
}) {
  function update(field, value) {
    setForm((current) => ({ ...current, [field]: value }));
  }

  const v4 = form.ranking_version === "v4";
  const roleOptions = v4 ? catalog?.roles ?? ROLE_OPTIONS : ROLE_OPTIONS;
  const skillOptions = v4 ? catalog?.skills ?? SKILL_OPTIONS : SKILL_OPTIONS;
  const customRoles = v4 && catalog?.roles
    ? csvToList(form.preferred_roles).filter((item) => !catalog.roles.some((role) => role.toLowerCase() === item.toLowerCase()))
    : [];
  const degrees = new Set(DEGREE_OPTIONS);
  if (v4) degrees.add("JD");
  if (form.degree_level) degrees.add(form.degree_level);

  function toggleVersion() {
    setForm((current) => ({
      ...current, ranking_version: v4 ? "v3" : "v4",
      sponsorship_status: current.sponsorship_need ? "required" : current.sponsorship_status ?? "unknown"
    }));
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
        <div className="matching-version">
          <div>
            <strong>Role-focused matching</strong> <span>V4 preview</span>
            <small id="matching-version-help">{resumeImport
              ? "Close the resume review before switching versions."
              : "Choose your own search goals and save an incomplete profile."}</small>
          </div>
          <button type="button" role="switch" aria-checked={v4} aria-label="Use V4 matching"
            aria-describedby="matching-version-help" disabled={busy || Boolean(resumeImport)} onClick={toggleVersion}>
            {v4 ? "On" : "Off"} <span aria-hidden="true" />
          </button>
        </div>
        <section className="resume-import-panel" aria-label="Resume import">
          <CloudUpload size={28} />
          <div>
            <strong>Import resume</strong>
            <span>{v4 ? "Review a PDF, DOCX, TXT or Markdown file one section at a time. Save at the end."
              : "Review suggestions from a PDF, DOCX, TXT or Markdown file."}</span>
          </div>
          <ResumeUpload busy={busy} onUpload={onResumeUpload}>Choose resume</ResumeUpload>
        </section>
        <fieldset disabled={busy}>
          <legend className="sr-only">Profile information</legend>
          <ResumeImportReview
            key={resumeImport?.id}
            resumeImport={resumeImport}
            projectCount={form.projects?.length}
            currentRoles={form.preferred_roles}
            onReplaceRoles={onResumeReplaceRoles}
            onAcceptAll={onResumeAcceptAll}
            onAcceptSuggestion={onResumeAcceptSuggestion}
            onSkipSuggestion={onResumeSkipSuggestion}
            onDismiss={onResumeDismiss}
          />
          <ProjectList projects={form.projects}
            onRemove={(project) => update("projects", form.projects.filter((item) => item !== project))} />
          {v4 && (
            <div className="search-goals">
              <h2><Target /> Search goals</h2>
              <div className="form-grid">
                <ChipSelector title="Preferred roles" value={form.preferred_roles} options={roleOptions}
                  hint="Add roles for targeted matches or leave this blank to explore."
                  customPlaceholder="Search or add a role"
                  onChange={(value) => setForm((current) => ({
                    ...current, preferred_roles: value, include_adjacent: Boolean(value && current.include_adjacent)
                  }))} />
                {catalog?.unavailable && (
                  <small role="status" className="wide">The latest role and skill lists are unavailable. You can still add your own.</small>
                )}
                {customRoles.length > 0 && (
                  <small className="wide" role="status">
                    Matching is uncertain for names outside the role list ({customRoles.join(", ")}).
                    Keep your wording or choose a listed role.
                  </small>
                )}
                {form.preferred_roles && (
                  <label className="check-row wide">
                    <input type="checkbox" checked={Boolean(form.include_adjacent)}
                      onChange={(event) => update("include_adjacent", event.target.checked)} />
                    Include related roles in a separate group
                  </label>
                )}
              </div>
            </div>
          )}
          <h2><GraduationCap /> Education and skills</h2>
          <div className="form-grid">
            <label>
              Graduation month
              <input type="month" required={!v4} value={form.grad_date} onChange={(event) => update("grad_date", event.target.value)} />
            </label>
            <label>
              Degree
              <select value={form.degree_level} onChange={(event) => update("degree_level", event.target.value)}>
                <option value="">Select degree</option>
                {[...degrees].map((degree) => (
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
              options={skillOptions}
              hint={v4 ? "Type a skill and press Enter to keep it, even if it’s missing from the list." : undefined}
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
            <label>
              Prior internship
              <select value={form.prior_internship == null ? "" : String(form.prior_internship)}
                onChange={(event) => update("prior_internship", event.target.value === "" ? null : event.target.value === "true")}>
                <option value="">Unspecified</option>
                <option value="true">Yes</option>
                <option value="false">No</option>
              </select>
            </label>
            <label>
              Target term
              <input placeholder="Summer 2027" maxLength={MAX_TERM_LENGTH} value={form.target_term ?? ""}
                onChange={(event) => {
                  const value = event.target.value;
                  setForm((current) => ({ ...current, target_term: value, strict_term: Boolean(value.trim() && current.strict_term) }));
                }} />
            </label>
            <label>
              Available weeks
              <input type="number" min="1" max={MAX_WEEKS} step="1" placeholder="12"
                value={form.available_weeks ?? ""} aria-invalid={!validWeeks(form.available_weeks)}
                onChange={(event) => update("available_weeks", event.target.value)} />
            </label>
            {!validWeeks(form.available_weeks) &&
              <p className="wide" role="alert">Enter a whole number from 1 to {MAX_WEEKS} weeks or leave this blank.</p>}
            {v4 ? (
              <label className="check-row wide">
                <input type="checkbox" disabled={!form.target_term?.trim()} checked={Boolean(form.strict_term)}
                  onChange={(event) => update("strict_term", event.target.checked)} />
                Only available during the target term
              </label>
            ) : (
              <ChipSelector
                title="Preferred roles"
                value={form.preferred_roles}
                options={ROLE_OPTIONS}
                customPlaceholder="Add another role"
                onChange={(value) => update("preferred_roles", value)}
              />
            )}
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
            <ChipSelector
              title="Work authorization"
              hint="Add only countries where you know you can work. Leave blank if unsure. Save these changes before reloading."
              value={form.authorized_countries ?? ""}
              options={COUNTRY_OPTIONS}
              customPlaceholder="Search or add country"
              onChange={(value) => update("authorized_countries", value)}
            />
            {v4 ? (
              <label>
                Visa sponsorship
                <select value={form.sponsorship_status ?? "unknown"} onChange={(event) => {
                  const fields = sponsorshipFields(event.target.value);
                  setForm((current) => ({ ...current, ...fields }));
                }}>
                  <option value="unknown">Unsure</option>
                  <option value="required">Required</option>
                  <option value="not_required">Not required</option>
                </select>
              </label>
            ) : (
              <label className="check-row">
                <input type="checkbox" checked={form.sponsorship_need} onChange={(event) => {
                  const fields = sponsorshipFields(event.target.checked ? "required" : "not_required");
                  setForm((current) => ({ ...current, ...fields }));
                }} />
                Needs sponsorship
              </label>
            )}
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
        {v4 && (
          <small className="draft-note">Save changes before reloading to keep projects, background and work eligibility details.</small>
        )}
        {import.meta.env.VITE_SAMPLE_MODE === "true" && profileState === "draft" && quality.requiredComplete < quality.requiredTotal && (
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
    ...(form.ranking_version === "v4" ? [
      ["Matching", summary.roles.length ? "V4 · Targeted" : "V4 · Explore"],
      ["Scope", summary.roles.length && (form.include_adjacent ? "Direct and related" : "Direct roles only")],
      ["Sponsor", { unknown: "Unsure", required: "Required", not_required: "Not required" }[form.sponsorship_status]]
    ] : []),
    ["Education", summary.degree],
    ["Majors", compactListLabel(summary.majors.map(displayLabel), "No major selected")],
    ["Roles", compactListLabel(summary.roles.map(displayLabel), "Any internship role")],
    ["Skills", `${summary.skills.length} selected`],
    ["Locations", compactListLabel(summary.locations.map(displayLabel), "Any location")],
    ["Industries", compactListLabel(summary.industries.map(displayLabel), "Any industry")],
    ["Term", form.target_term && (form.ranking_version === "v4" && form.strict_term ? `${form.target_term} only` : form.target_term)],
    ["Available", form.available_weeks && `${form.available_weeks} weeks`],
    ["Internship", form.prior_internship == null ? "" : form.prior_internship ? "Prior internship" : "No prior internship"],
    ["Work rights", form.authorized_countries]
  ];
  const featuredSkills = summary.skills.slice(0, 8);
  return (
    <section className="panel profile-summary" id="profile">
      <h2>Saved candidate</h2>
      <dl>
        {summaryItems.filter(([, value]) => value).map(([label, value]) => (
          <div key={label}><dt>{label}</dt><dd>{value}</dd></div>
        ))}
      </dl>
      <div className="tags">{featuredSkills.map((skill) => <span key={skill}>{displayLabel(skill)}</span>)}</div>
      <ProjectList projects={summary.projects} />
      <button disabled={busy} onClick={onEditProfile}><Pencil /> Edit profile</button>
      <ResumeUpload busy={busy} onUpload={onResumeUpload}><CloudUpload /> Import resume</ResumeUpload>
    </section>
  );
}

export function ProfileQuality({ quality }) {
  if (quality.v4) {
    return (
      <div className="quality-card v4-profile-quality">
        <p className="eyebrow">V4 preview</p>
        <h2>{quality.explore ? "Explore internships" : "Targeted matches"}</h2>
        <p>{quality.explore
          ? "Browse internships without a target. Add a preferred role to get Apply Now recommendations."
          : "We’ll prioritize your chosen roles and flag any requirements you still need to check."}</p>
        <p>Save now and add details later.</p>
        <details>
          <summary>Profile details · {quality.completeCount} of {quality.totalCount}</summary>
          <div className="quality-list">
            {quality.items.map((item) => (
              <div key={item.label} className={item.complete ? "complete" : ""}>
                {item.complete ? <CircleCheck /> : <Circle />}
                <div>{item.label}<small>{item.complete ? "Added" : "Optional"}</small></div>
              </div>
            ))}
          </div>
        </details>
      </div>
    );
  }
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

function ChipSelector({ title, hint, value, options = [], customPlaceholder, onChange }) {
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
      {hint && <small id={id + "-hint"}>{hint}</small>}
      <div className="search-select">
        <input id={id} role="combobox" aria-autocomplete="list" aria-expanded={expanded}
          aria-describedby={hint ? id + "-hint" : undefined}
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
