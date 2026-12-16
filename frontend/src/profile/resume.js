import { addCsvItems, csvToList, degreeOption, profileToForm } from "./profileForm";

function mergeParsedProfileForm(current, parsedProfile) {
  const imported = profileToForm(parsedProfile);
  return {
    ...current,
    degree_level: imported.degree_level || current.degree_level,
    major: addCsvItems(current.major, csvToList(imported.major)),
    grad_date: imported.grad_date || current.grad_date,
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
  if (suggestion.field === "sponsorship_need") {
    return { ...current, sponsorship_need: Boolean(value) };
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

export function acceptRemainingSuggestions(form, review) {
  if (!review.suggestions) return mergeParsedProfileForm(form, review.parsed_profile);
  return Object.values(review.suggestions).flat().reduce(applyResumeSuggestionToForm, form);
}

export { applyResumeSuggestionToForm, mergeParsedProfileForm, removeResumeSuggestion };
