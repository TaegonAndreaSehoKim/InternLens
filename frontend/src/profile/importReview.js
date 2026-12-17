import { addCsvItems, csvToList, degreeOption, hasCsvItem, projectKey } from "./profileForm.js";
import { initialSkills, skillsPatch } from "./skillsStep.js";
import { initialExperience, experiencePatch, experienceError } from "./experienceStep.js";
import { initialGoals, goalsPatch, goalsError } from "./goalsStep.js";

function initialEducation(base, suggestions) {
  const values = {};
  for (const { field, value } of suggestions) {
    if (field === "major") values.major = addCsvItems(values.major ?? "", [value]);
    else values[field] = value;
  }
  return Object.fromEntries(Object.entries(values).map(([key, value]) => [key, base[key] || value]));
}

function educationPatch(base, value) {
  const patch = {};
  for (const [key, input] of Object.entries(value)) {
    const next = key === "major" ? addCsvItems("", csvToList(input)) : input.trim();
    if (next && !sameText(next, base[key])) patch[key] = next;
  }
  return patch;
}

const categories = [
  {
    id: "education", title: "Education", fields: ["degree_level", "grad_date", "major"],
    init: initialEducation, patch: educationPatch
  },
  {
    id: "skills", title: "Skills", fields: ["extracted_skills"],
    init: initialSkills, patch: skillsPatch
  },
  {
    id: "experience", title: "Experience", fields: ["years_of_experience", "projects"],
    init: initialExperience, patch: experiencePatch, error: experienceError
  },
  {
    id: "goals", title: "Career goals",
    fields: ["preferred_roles", "preferred_locations", "target_industries", "target_term", "sponsorship_status"],
    init: initialGoals, patch: goalsPatch, error: goalsError
  }
];

export const listFields = new Set(["major", "extracted_skills", "preferred_roles", "preferred_locations", "target_industries"]);

function sameText(a, b) {
  return String(a).trim().toLowerCase() === String(b ?? "").trim().toLowerCase();
}

function normalize(item) {
  let { field, value } = item;
  if (field === "projects") return item;
  if (field === "majors") field = "major";
  if (field === "sponsorship_need" && typeof value === "boolean") {
    field = "sponsorship_status";
    value = value ? "required" : "not_required";
  }
  if (field === "sponsorship_status" && !["required", "not_required"].includes(value)) return null;
  if (field === "degree_level") value = degreeOption(value);
  if (field === "years_of_experience") {
    return Number.isInteger(value) && value >= 0 ? item : null;
  }
  if (typeof value !== "string" || !value.trim()) return null;
  return { ...item, field, value: value.trim() };
}

// Freeze the set of pages at upload. Toggling a choice never moves the other
// items or makes a category disappear when the user goes back.
export function reviewSteps(base, groups) {
  const unique = new Map();
  const projects = new Set((base.projects ?? []).map(projectKey));
  for (const raw of Object.values(groups).flat()) {
    const item = normalize(raw);
    if (!item) continue;
    const { field, value } = item;
    const fingerprint = field === "projects" ? projectKey(value) : String(value).toLowerCase();
    if (field === "projects") {
      if (projects.has(fingerprint)) continue;
    } else if (listFields.has(field) ? hasCsvItem(base[field], value) : sameText(value, base[field])) {
      continue;
    }
    const key = field + ":" + fingerprint;
    if (!unique.has(key) || item.confidence === "high") unique.set(key, item);
  }
  const items = [...unique.values()];
  return categories.flatMap((category) => {
    const suggestions = items.filter((item) => category.fields.includes(item.field));
    return suggestions.length
      ? [{ ...category, suggestions, value: category.init(base, suggestions), skipped: false }]
      : [];
  });
}

export function stepChanges(base, step) {
  return step.skipped ? {} : step.patch(base, step.value);
}
