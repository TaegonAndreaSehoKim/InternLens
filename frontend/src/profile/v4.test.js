import { describe, expect, it } from "vitest";
import { defaultProfile, draftFields, profilePayload, profileQuality, profileToForm } from "./profileForm";
import { acceptRemainingSuggestions, prepareReview } from "./resume";

const empty = { ...defaultProfile, ranking_version: "v4" };

describe("V4 drafts and imports", () => {
  it("keeps exploration optional while validating the fields that were provided", () => {
    expect(profileQuality(defaultProfile).isReady).toBe(false);
    expect(profileQuality(empty)).toMatchObject({ explore: true, isReady: true });
    const target = { ...empty, preferred_roles: "Biology Research Intern" };
    expect(profileQuality(target)).toMatchObject({ explore: false, isReady: true });
    for (const invalid of [{ years_of_experience: -1 }, { available_weeks: 53 }, { available_weeks: 0.5 }]) {
      expect(profileQuality({ ...target, ...invalid }).isReady).toBe(false);
    }
    expect(profilePayload({ ...empty, include_adjacent: true, strict_term: true })).toMatchObject({
      include_adjacent: false, strict_term: false, preferred_roles: [], major: ""
    });
  });

  it("keeps eligibility and excerpts out of the browser draft", () => {
    const draft = draftFields({
      ...empty, sponsorship_status: "required", sponsorship_need: true, authorized_countries: "Canada",
      projects: [{ title: "Private project" }], notes: "Private notes", resume_text: "Private context"
    });
    expect(draft.ranking_version).toBe("v4");
    for (const field of ["sponsorship_status", "sponsorship_need", "authorized_countries", "projects", "notes", "resume_text"]) {
      expect(draft).not.toHaveProperty(field);
    }
  });

  it("preserves manually added skills, degrees and unknown eligibility", () => {
    expect(profileToForm({ sponsorship_need: false }).sponsorship_status).toBe("unknown");
    expect(profileToForm({ sponsorship_need: true }).sponsorship_status).toBe("required");
    const form = profileToForm({
      ranking_version: "v4", extracted_skills: ["E-discovery"], degree_level: "J.D.", sponsorship_status: "not_required"
    });
    expect(profilePayload(form)).toMatchObject({
      ranking_version: "v4", extracted_skills: ["E-discovery"], degree_level: "JD", sponsorship_status: "not_required"
    });
  });

  it("never bulk applies goals or preferences even if only a parsed profile is available", () => {
    const upload = {
      filename: "private.txt", extracted_text_preview: "Private text",
      parsed_profile: {
        preferred_roles: ["Software QA Intern"], degree_level: "JD", sponsorship_status: "required",
        preferred_locations: ["Remote"], extracted_skills: ["SQL"], resume_text: "Private text", target_term: "Winter 2027"
      }
    };
    const review = prepareReview(upload);
    expect(JSON.stringify(review).toLowerCase()).not.toContain("private");
    expect(acceptRemainingSuggestions(empty, upload)).toEqual({ ...empty, degree_level: "JD", extracted_skills: "SQL" });
  });
});
