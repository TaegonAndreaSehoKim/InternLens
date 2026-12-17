import { addCsvItems, csvToList, hasCsvItem, sponsorshipFields } from "./profileForm.js";

// Importing a resume never implies consent to change search preferences.
export function initialGoals(base, suggestions) {
  return {
    query: "",
    replace: false,
    roleOptions: suggestions
      .filter((item) => item.field === "preferred_roles" && !hasCsvItem(base.preferred_roles ?? "", item.value))
      .map((item) => item.value),
    preferred_roles: [],
    preferred_locations: [],
    target_industries: [],
    target_term: "",
    sponsorship_status: ""
  };
}

export function goalsError(base, value) {
  if (!value.query.trim()) return "";
  const entries = csvToList(value.query);
  if (!entries.length) return "Enter a role name or clear the search.";
  if (entries.every((role) => hasCsvItem(base.preferred_roles ?? "", role))) {
    return "You already have this role. Clear the search to continue.";
  }
  return "Add the role or clear the search before continuing.";
}

export function goalsPatch(base, value) {
  const patch = {};
  for (const field of ["preferred_roles", "preferred_locations", "target_industries"]) {
    if (!value[field].length) continue;
    const replace = field === "preferred_roles" && value.replace;
    const next = addCsvItems(replace ? "" : base[field] ?? "", value[field]);
    if (next !== base[field]) patch[field] = next;
  }
  if (value.target_term && value.target_term !== base.target_term) patch.target_term = value.target_term;
  if (value.sponsorship_status) {
    for (const [field, answer] of Object.entries(sponsorshipFields(value.sponsorship_status))) {
      if (base[field] !== answer) patch[field] = answer;
    }
  }
  return patch;
}
