import { DEGREE_OPTIONS } from "../profileOptions";

const defaultProfile = {
  resume_text: "",
  degree_level: "",
  major: "",
  grad_date: "",
  preferred_roles: "",
  preferred_locations: "",
  target_industries: "",
  sponsorship_need: false,
  extracted_skills: "",
  years_of_experience: 0,
  notes: ""
};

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

function degreeOption(value) {
  const normalized = String(value ?? "").trim().toLowerCase();
  return DEGREE_OPTIONS.find((option) => option.toLowerCase() === normalized) ?? value ?? defaultProfile.degree_level;
}

function profileToForm(profile) {
  const majors = Array.isArray(profile.majors) && profile.majors.length > 0
    ? profile.majors
    : [profile.major].filter(Boolean);

  return {
    resume_text: profile.resume_text ?? defaultProfile.resume_text,
    degree_level: degreeOption(profile.degree_level),
    major: listToCsv(majors) || defaultProfile.major,
    grad_date: profile.grad_date ?? defaultProfile.grad_date,
    preferred_roles: listToCsv(profile.preferred_roles),
    preferred_locations: listToCsv(profile.preferred_locations),
    target_industries: listToCsv(profile.target_industries),
    sponsorship_need: Boolean(profile.sponsorship_need),
    extracted_skills: listToCsv(profile.extracted_skills),
    years_of_experience: profile.years_of_experience ?? 0,
    notes: profile.notes ?? ""
  };
}

function profilePayload(form) {
  const majors = csvToList(form.major);

  return {
    ...form,
    major: majors[0] || "Other",
    majors,
    preferred_roles: csvToList(form.preferred_roles),
    preferred_locations: csvToList(form.preferred_locations),
    target_industries: csvToList(form.target_industries),
    extracted_skills: csvToList(form.extracted_skills),
    years_of_experience: Number(form.years_of_experience || 0)
  };
}

function profileQuality(form) {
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
      label: "Core skills selected",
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
      complete: backgroundLength >= 30,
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
    isReady: requiredComplete === requiredItems.length && Number.isInteger(Number(form.years_of_experience)) && Number(form.years_of_experience) >= 0
  };
}

function profileSummary(form) {
  return {
    degree: [form.degree_level, form.grad_date].filter(Boolean).join(" / ") || "Education not set",
    majors: csvToList(form.major),
    roles: csvToList(form.preferred_roles),
    skills: csvToList(form.extracted_skills),
    locations: csvToList(form.preferred_locations),
    industries: csvToList(form.target_industries)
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
