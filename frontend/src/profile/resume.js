import { addCsvItems, csvToList, degreeOption, profileToForm, projectKey, sponsorshipFields, uniqueProjects } from "./profileForm";

export function prepareReview({ suggestions, projects, parsed_profile: profile }, existing = []) {
  const selected = new Set(existing.map(projectKey));
  const pending = uniqueProjects(projects).filter((project) => !selected.has(projectKey(project)));
  // Convert projects to the same explicit add/skip flow as the other
  // suggestions. Discard the document preview and unreviewed resume body.
  const groups = { ...suggestions };
  if (!suggestions && profile) {
    for (const field of ["majors", "preferred_roles", "preferred_locations", "target_industries", "extracted_skills"]) {
      groups[field] = (profile[field] ?? []).map((value) => ({ field, value }));
    }
    groups.education = ["degree_level", "grad_date", "target_term"]
      .filter((field) => profile[field]).map((field) => ({ field, value: profile[field] }));
  }
  // A missing sponsorship flag is unknown. Only surface an explicit answer.
  if (["required", "not_required"].includes(profile?.sponsorship_status)
    && !groups.profile_flags?.some((item) => ["sponsorship_need", "sponsorship_status"].includes(item.field))) {
    groups.profile_flags = [...(groups.profile_flags ?? []),
      { field: "sponsorship_status", value: profile.sponsorship_status }];
  }
  groups.projects = pending.map((value) => ({ field: "projects", value }));
  return { suggestions: groups };
}

function mergeParsedProfileForm(current, parsedProfile) {
  const imported = profileToForm(parsedProfile);
  return {
    ...current,
    degree_level: imported.degree_level || current.degree_level,
    major: addCsvItems(current.major, csvToList(imported.major)),
    grad_date: imported.grad_date || current.grad_date,
    target_term: imported.target_term || current.target_term,
    preferred_roles: addCsvItems(current.preferred_roles, csvToList(imported.preferred_roles)),
    preferred_locations: addCsvItems(current.preferred_locations, csvToList(imported.preferred_locations)),
    target_industries: addCsvItems(current.target_industries, csvToList(imported.target_industries)),
    extracted_skills: addCsvItems(current.extracted_skills, csvToList(imported.extracted_skills)),
    sponsorship_need: current.sponsorship_need || imported.sponsorship_need,
    years_of_experience: Math.max(Number(current.years_of_experience || 0), Number(imported.years_of_experience || 0))
  };
}

function applyResumeSuggestionToForm(current, suggestion) {
  const value = suggestion?.value;
  if (suggestion?.field === "projects") {
    return { ...current, projects: uniqueProjects([...(current.projects ?? []), value]) };
  }
  const textValue = String(value ?? "").trim();
  if (!suggestion?.field || (!textValue && typeof value !== "boolean")) {
    return current;
  }

  if (suggestion.field === "extracted_skills") {
    return { ...current, extracted_skills: addCsvItems(current.extracted_skills, [textValue]) };
  }
  if (suggestion.field === "majors" || suggestion.field === "major") {
    return { ...current, major: addCsvItems(current.major, [textValue]) };
  }
  if (suggestion.field === "preferred_roles") {
    return { ...current, preferred_roles: addCsvItems(current.preferred_roles, [textValue]) };
  }
  if (suggestion.field === "target_industries") {
    return { ...current, target_industries: addCsvItems(current.target_industries, [textValue]) };
  }
  if (suggestion.field === "preferred_locations") {
    return { ...current, preferred_locations: addCsvItems(current.preferred_locations, [textValue]) };
  }
  if (suggestion.field === "degree_level") {
    return { ...current, degree_level: degreeOption(textValue) };
  }
  if (suggestion.field === "grad_date") {
    return { ...current, grad_date: textValue };
  }
  if (suggestion.field === "target_term") {
    return { ...current, target_term: textValue };
  }
  if (suggestion.field === "sponsorship_status") {
    return { ...current, ...sponsorshipFields(value) };
  }
  if (suggestion.field === "sponsorship_need") {
    return { ...current, ...sponsorshipFields(value ? "required" : "not_required") };
  }
  if (suggestion.field === "years_of_experience") {
    return {
      ...current,
      years_of_experience: Math.max(Number(current.years_of_experience || 0), Number(value || 0))
    };
  }

  return current;
}

function resumeSuggestionKey(suggestion) {
  if (suggestion?.field === "projects") return projectKey(suggestion.value);
  return [
    suggestion?.field ?? "",
    String(suggestion?.value ?? ""),
    suggestion?.confidence ?? "",
    (suggestion?.evidence ?? []).join("|")
  ].join("::");
}

function removeResumeSuggestion(resumeImport, groupKey, suggestion) {
  if (!resumeImport?.suggestions?.[groupKey]) {
    return resumeImport;
  }

  const targetKey = resumeSuggestionKey(suggestion);
  return {
    ...resumeImport,
    suggestions: {
      ...resumeImport.suggestions,
      [groupKey]: resumeImport.suggestions[groupKey].filter((item) => resumeSuggestionKey(item) !== targetKey)
    }
  };
}

// Only objective facts can be approved in bulk in v4. Adding a newly
// introduced suggestion to the API must never broaden an existing search.
const FACTS = new Set(["degree_level", "grad_date", "major", "majors", "projects", "extracted_skills", "years_of_experience"]);

export function isProfileFact(suggestion) {
  return FACTS.has(suggestion.field);
}

export function remainingPreferences(review) {
  const suggestions = Object.fromEntries(Object.entries(review.suggestions)
    .map(([key, items]) => [key, items.filter((item) => !isProfileFact(item))])
    .filter(([, items]) => items.length));
  return Object.keys(suggestions).length ? { ...review, suggestions } : null;
}

export function acceptRemainingSuggestions(form, review) {
  const onlyFacts = form.ranking_version === "v4";
  if (!review.suggestions && !onlyFacts) return mergeParsedProfileForm(form, review.parsed_profile);
  const groups = review.suggestions ?? prepareReview(review, form.projects).suggestions;
  return Object.values(groups).flat().filter((item) => !onlyFacts || isProfileFact(item))
    .reduce(applyResumeSuggestionToForm, form);
}

export { applyResumeSuggestionToForm, mergeParsedProfileForm, removeResumeSuggestion };
