import { addCsvItems, csvToList, MAX_PROJECTS, projectKey } from "./profileForm";

export function initialExperience(base, suggestions) {
  const available = MAX_PROJECTS - (base.projects?.length ?? 0);
  const years = suggestions.find((item) => item.field === "years_of_experience");
  return {
    years: years ? String(base.years_of_experience ?? years.value) : null,
    projects: suggestions.filter((item) => item.field === "projects").map(({ value }, index) => ({
      selected: index < available,
      title: value.title,
      text: value.text,
      skills: (value.skills ?? []).join(", ")
    }))
  };
}

export function experienceError(base, value) {
  if (value.years !== null && (!value.years.trim() || !Number.isInteger(Number(value.years)) || Number(value.years) < 0)) {
    return "Enter a whole number of years, starting at zero.";
  }
  const original = base.projects ?? [];
  const seen = new Set(original.map(projectKey));
  const selected = value.projects.filter((item) => item.selected);
  if (selected.length + original.length > MAX_PROJECTS) {
    return `Keep up to ${MAX_PROJECTS} projects in your profile.`;
  }
  for (const project of selected) {
    if (!project.title.trim() || !project.text.trim()) {
      return "Give each selected project a title and a description, or deselect it.";
    }
    const key = projectKey(project);
    if (seen.has(key)) {
      return `“${project.title}” repeats another project's description. Edit or deselect it.`;
    }
    seen.add(key);
  }
  return "";
}

export function experiencePatch(base, value) {
  const patch = {};
  if (value.years !== null && Number(value.years) !== Number(base.years_of_experience ?? 0)) {
    patch.years_of_experience = Number(value.years);
  }
  const additions = value.projects.filter((item) => item.selected).map((item) => ({
    title: item.title.trim(), text: item.text.trim(),
    skills: csvToList(addCsvItems(item.skills, []))
  }));
  if (additions.length) patch.projects = [...(base.projects ?? []), ...additions];
  return patch;
}
