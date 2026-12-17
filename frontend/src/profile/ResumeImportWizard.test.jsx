// @vitest-environment jsdom

import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ResumeImportWizard } from "./ResumeImportWizard.jsx";
import { defaultProfile } from "./profileForm.js";
import { reviewSteps } from "./importReview.js";

const base = { ...defaultProfile, ranking_version: "v4" };
const button = (name) => screen.getByRole("button", { name });

function setup(suggestions, profile = base) {
  const save = vi.fn();
  const cancel = vi.fn();
  render(<ResumeImportWizard base={profile} review={{ suggestions }} onSave={save} onCancel={cancel} />);
  return { user: userEvent.setup(), save, cancel };
}

afterEach(cleanup);

describe("V4 review pages", () => {
  it("keeps current education on conflicts and allows selective edits from the summary", async () => {
    const initial = { ...base, degree_level: "Bachelor's", major: "English", grad_date: "2026-05" };
    const { user, save } = setup({
      education: [{ field: "degree_level", value: "Master's" }, { field: "grad_date", value: "2028-05" }],
      majors: [{ field: "majors", value: "Economics" }]
    }, initial);
    expect(screen.getByLabelText("Degree").value).toBe("Bachelor's");
    expect(screen.getByLabelText("Graduation month").value).toBe("2026-05");
    expect(screen.getByLabelText("Major(s)").value).toBe("English");
    await user.click(button("Review changes"));
    expect(button("Return to profile")).toBeTruthy();
    await user.click(button("Edit Education"));
    await user.click(button("Use Master's"));
    await user.click(button("Add Economics"));
    await user.click(button("Apply edits"));
    expect(screen.getByText("Before · Bachelor's")).toBeTruthy();
    expect(screen.getByText("After · Master's")).toBeTruthy();
    await user.click(button("Edit Education"));
    await user.click(button("Use 2028-05"));
    await user.click(button("Cancel edit"));
    expect(save).not.toHaveBeenCalled();
    await user.click(button("Save profile"));
    expect(save).toHaveBeenCalledWith({ ...initial, degree_level: "Master's", major: "English, Economics" });
  });

  it("can restore a skipped section and omit an individual imported value", async () => {
    const { user, save } = setup({
      education: [{ field: "degree_level", value: "JD" }, { field: "grad_date", value: "2028-05" }],
      flags: [{ field: "sponsorship_need", value: false }]
    });
    await user.click(button("Omit Graduation month"));
    await user.click(button("Skip step"));
    const sponsor = screen.getByRole("checkbox", { name: "No sponsorship needed" });
    expect(sponsor.checked).toBe(false);
    await user.click(sponsor);
    await user.click(button("Review changes"));
    expect(screen.queryByText("JD")).toBeNull();
    await user.click(button("Edit Education"));
    expect(screen.getByLabelText("Graduation month").value).toBe("");
    await user.click(button("Apply edits"));
    await user.click(button("Save profile"));
    expect(save).toHaveBeenCalledWith({ ...base, degree_level: "JD", sponsorship_status: "not_required" });
  });

  it("skips an invalid project without allowing its incomplete edits to leak into a save", async () => {
    const { user, save, cancel } = setup({
      projects: [{ field: "projects", value: { title: "Runner", text: "Built a test runner." } }]
    });
    await user.click(button("Edit Runner"));
    await user.clear(screen.getByLabelText("Description"));
    expect(button("Review changes").disabled).toBe(true);
    await user.click(button("Skip step"));
    expect(screen.queryByRole("button", { name: "Save profile" })).toBeNull();
    await user.click(button("Return to profile"));
    expect(save).not.toHaveBeenCalled();
    expect(cancel).toHaveBeenCalledOnce();
  });

  it("deduplicates values across groups and ignores fields the user cannot review", () => {
    const profile = {
      ...base, major: "Law", sponsorship_status: "not_required", extracted_skills: "SQL",
      projects: [{ title: "Map", text: "Built a map." }]
    };
    const steps = reviewSteps(profile, {
      education: [{ field: "major", value: "law" }],
      extra: [
        { field: "sponsorship_need", value: false },
        { field: "projects", value: { title: "Different title", text: "built a  map." } },
        { field: "notes", value: "private" }, { field: "target_role_ids", value: "ignored" },
        { field: "extracted_skills", value: "git", confidence: "low" }
      ],
      extracted_skills: [
        { field: "extracted_skills", value: "sql" },
        { field: "extracted_skills", value: "Git", confidence: "high" }
      ]
    });
    expect(steps.map((step) => step.id)).toEqual(["skills"]);
    expect(steps[0].suggestions).toHaveLength(1);
    expect(steps[0].value.selected).toEqual(["Git"]);
  });
});
