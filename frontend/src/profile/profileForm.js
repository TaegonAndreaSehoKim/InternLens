import { DEGREE_OPTIONS } from "../profileOptions";

export const MAX_PROJECTS = 40;
export const MAX_WEEKS = 52;
export const MAX_TERM_LENGTH = 80;

const defaultProfile = {
  ranking_version: "v3",
  sponsorship_status: "unknown",
  include_adjacent: false,
  strict_term: false,
  resume_text: "",
  degree_level: "",
  major: "",
  grad_date: "",
  preferred_roles: "",
  preferred_locations: "",
  target_industries: "",
  target_term: "",
  available_weeks: "",
  authorized_countries: "",
  prior_internship: null,
  projects: [],
  sponsorship_need: false,
  extracted_skills: "",
  years_of_experience: 0,
  notes: ""
};

export function projectKey(project) {
  return (project.text || project.title).trim().replace(/\s+/g, " ").toLowerCase();
}

export function uniqueProjects(projects = []) {
  const byText = new Map();
  for (const project of projects ?? []) {
    if (!project?.title?.trim() || !project?.text?.trim()) continue;
    const key = projectKey(project);
    if (!byText.has(key)) {
      // Preserve only what the user can review. Never forward upload metadata.
      byText.set(key, { title: project.title, text: project.text, skills: project.skills ?? [] });
    }
  }
  return [...byText.values()];
}

export function validWeeks(value) {
  if (value == null || value === "") return true;
  return Number.isInteger(Number(value)) && Number(value) >= 1 && Number(value) <= MAX_WEEKS;
}

export function draftFields(form, saved = null) {
  // The account-scoped draft persists across reloads. Project excerpts and
  // work authorization stay in memory until the user saves the profile.
  const fields = { ...form };
  delete fields.projects;
  delete fields.authorized_countries;
  if (form.ranking_version === "v4") {
    delete fields.sponsorship_status;
    delete fields.sponsorship_need;
    delete fields.resume_text;
    delete fields.notes;
  }
  if (saved && fields.resume_text === saved.resume_text) delete fields.resume_text;
  if (saved && fields.notes === saved.notes) delete fields.notes;
  return fields;
}

function csvToList(value) {
  return value
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}

function addCsvItems(value, items) {
  const unique = new Map();
  for (const item of [...csvToList(value), ...items]) {
    const key = item.trim().toLowerCase();
    if (key && !unique.has(key)) unique.set(key, item.trim());
  }
  return [...unique.values()].join(", ");
}

function removeCsvItem(value, item) {
  const normalizedItem = item.trim().toLowerCase();
  return csvToList(value).filter((entry) => entry.toLowerCase() !== normalizedItem).join(", ");
}

function hasCsvItem(value, item) {
  const normalizedItem = item.trim().toLowerCase();
  return csvToList(value).some((entry) => entry.toLowerCase() === normalizedItem);
}

function listToCsv(value) {
  return Array.isArray(value) ? value.join(", ") : value ?? "";
}

export function sponsorshipFields(status) {
  return { sponsorship_status: status, sponsorship_need: status === "required" };
}

function degreeOption(value) {
  const normalized = String(value ?? "").trim().toLowerCase();
  if (normalized === "jd" || normalized === "j.d.") return "JD";
  return DEGREE_OPTIONS.find((option) => option.toLowerCase() === normalized) ?? value ?? defaultProfile.degree_level;
}

function profileToForm(profile) {
  const majors = Array.isArray(profile.majors) && profile.majors.length > 0
    ? profile.majors
    : [profile.major].filter(Boolean);

  // A previously unchecked v3 checkbox cannot confirm that sponsorship is unnecessary.
  const sponsorship = profile.sponsorship_status ?? (profile.sponsorship_need ? "required" : "unknown");
  return {
    ranking_version: profile.ranking_version ?? "v3",
    sponsorship_status: sponsorship,
    include_adjacent: Boolean(profile.include_adjacent),
    strict_term: Boolean(profile.strict_term),
    resume_text: profile.resume_text ?? defaultProfile.resume_text,
    degree_level: degreeOption(profile.degree_level),
    major: listToCsv(majors) || defaultProfile.major,
    grad_date: profile.grad_date ?? defaultProfile.grad_date,
    preferred_roles: listToCsv(profile.preferred_roles),
    preferred_locations: listToCsv(profile.preferred_locations),
    target_industries: listToCsv(profile.target_industries),
    target_term: profile.target_term ?? "",
    available_weeks: profile.available_weeks ?? "",
    authorized_countries: listToCsv(profile.authorized_countries),
    prior_internship: profile.prior_internship ?? null,
    projects: uniqueProjects(profile.projects),
    sponsorship_need: sponsorship === "required",
    extracted_skills: listToCsv(profile.extracted_skills),
    years_of_experience: profile.years_of_experience ?? 0,
    notes: profile.notes ?? ""
  };
}

function profilePayload(form) {
  const majors = csvToList(form.major);
  const roles = csvToList(form.preferred_roles);
  const term = (form.target_term ?? "").trim();

  return {
    ...form,
    major: majors[0] || (form.ranking_version === "v4" ? "" : "Other"),
    majors,
    preferred_roles: roles,
    include_adjacent: roles.length > 0 && Boolean(form.include_adjacent),
    strict_term: Boolean(term && form.strict_term),
    preferred_locations: csvToList(form.preferred_locations),
    target_industries: csvToList(form.target_industries),
    target_term: term,
    available_weeks: form.available_weeks ? Number(form.available_weeks) : null,
    authorized_countries: csvToList(form.authorized_countries ?? ""),
    prior_internship: form.prior_internship ?? null,
    projects: uniqueProjects(form.projects),
    extracted_skills: csvToList(form.extracted_skills),
    years_of_experience: Number(form.years_of_experience || 0)
  };
}

function profileQuality(form) {
  const v4 = form.ranking_version === "v4";
  const roleCount = csvToList(form.preferred_roles).length;
  const skillCount = new Set(csvToList(form.extracted_skills.toLowerCase())).size;
  const locationCount = csvToList(form.preferred_locations).length;
  const backgroundLength = String(form.resume_text ?? "").trim().length;
  const items = [
    {
      label: "Target role added",
      detail: "Optional. Leave blank to consider all internship roles.",
      complete: roleCount >= 1,
      required: false
    },
    {
      label: v4 ? "Three core skills" : "Core skills selected",
      detail: "Choose at least three skills.",
      complete: skillCount >= 3,
      required: true
    },
    {
      label: "Location preference added",
      detail: "Optional. Leave blank to consider all locations.",
      complete: locationCount >= 1,
      required: false
    },
    {
      label: "Education timeline set",
      detail: "Set degree and graduation month.",
      complete: Boolean(form.degree_level && form.grad_date),
      required: true
    },
    {
      label: "Major selected",
      detail: "Choose one or more majors, or Other if none fit.",
      complete: csvToList(form.major).length > 0,
      required: true
    },
    {
      label: "Background context added",
      detail: "Optional, but useful for projects and coursework.",
      complete: backgroundLength >= 30 || Boolean(form.projects?.length),
      required: false
    },
    {
      label: "Industry preference added",
      detail: "Optional, but helps break ties between similar roles.",
      complete: csvToList(form.target_industries).length >= 1,
      required: false
    }
  ];
  const requiredItems = items.filter((item) => item.required);
  const requiredComplete = requiredItems.filter((item) => item.complete).length;
  const completeCount = items.filter((item) => item.complete).length;
  return {
    items,
    completeCount,
    totalCount: items.length,
    requiredComplete,
    requiredTotal: requiredItems.length,
    v4,
    explore: v4 && roleCount === 0,
    isReady: (v4 || requiredComplete === requiredItems.length) && validWeeks(form.available_weeks)
      && (form.projects?.length ?? 0) <= MAX_PROJECTS && (form.target_term?.length ?? 0) <= MAX_TERM_LENGTH
      && Number.isInteger(Number(form.years_of_experience)) && Number(form.years_of_experience) >= 0
  };
}

function profileSummary(form) {
  return {
    degree: [form.degree_level, form.grad_date].filter(Boolean).join(" / ") || "Education not set",
    majors: csvToList(form.major),
    roles: csvToList(form.preferred_roles),
    skills: csvToList(form.extracted_skills),
    locations: csvToList(form.preferred_locations),
    industries: csvToList(form.target_industries),
    projects: form.projects ?? []
  };
}

function compactListLabel(items, emptyLabel) {
  if (!items.length) {
    return emptyLabel;
  }
  if (items.length <= 3) {
    return items.join(", ");
  }
  return `${items.slice(0, 3).join(", ")} +${items.length - 3}`;
}

export {
  addCsvItems, compactListLabel, csvToList, defaultProfile, degreeOption, hasCsvItem,
  profilePayload, profileQuality, profileSummary, profileToForm, removeCsvItem
};
