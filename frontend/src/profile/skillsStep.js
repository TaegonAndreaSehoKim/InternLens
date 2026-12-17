import { addCsvItems, csvToList, hasCsvItem } from "./profileForm.js";

export function initialSkills(base, suggestions) {
  const selected = suggestions
    .filter((skill) => skill.confidence === "high" && !hasCsvItem(base.extracted_skills, skill.value))
    .map((skill) => skill.value);
  return { selected, custom: [], input: "" };
}

// A typed skill can also be a suggestion that was unchecked earlier.
export function addTypedSkills(base, suggestions, value) {
  const options = [...suggestions.map((skill) => skill.value), ...value.custom];
  const labels = new Map(options.map((name) => [name.toLowerCase(), name]));
  const selected = new Set(value.selected);
  const custom = [...value.custom];
  for (const skill of csvToList(value.input)) {
    if (hasCsvItem(base.extracted_skills, skill)) continue;
    const key = skill.toLowerCase();
    if (!labels.has(key)) {
      labels.set(key, skill);
      custom.push(skill);
    }
    selected.add(labels.get(key));
  }
  return { selected: [...selected], custom, input: "" };
}

export function skillsPatch(base, value) {
  // Continue also commits the text still in the field, including pasted lists.
  const additions = [...value.selected, ...csvToList(value.input)]
    .filter((name) => !hasCsvItem(base.extracted_skills, name));
  if (!additions.length) return {};
  return { extracted_skills: addCsvItems(base.extracted_skills, additions) };
}
