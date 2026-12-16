import { INDUSTRY_OPTIONS, LOCATION_OPTIONS, MAJOR_OPTIONS, ROLE_OPTIONS, SKILL_OPTIONS } from "./profileOptions";

const labels = new Map(
  [...INDUSTRY_OPTIONS, ...LOCATION_OPTIONS, ...MAJOR_OPTIONS, ...ROLE_OPTIONS, ...SKILL_OPTIONS, "Remote", "LLM", "VLM"]
    .map((item) => [item.toLowerCase(), item])
);

export function displayLabel(value) {
  return labels.get(value.toLowerCase()) ?? value;
}

export function jobLabel(value = "") {
  if (!value || value !== value.toLowerCase()) return value;
  return titleCase(value).replace(/, ([a-z]{2})$/i, (suffix) => suffix.toUpperCase());
}

export function titleCase(value = "") {
  return String(value)
    .replace(/[_-]/g, " ")
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}
