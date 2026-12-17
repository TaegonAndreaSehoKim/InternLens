// @vitest-environment jsdom

import { useState } from "react";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import { MAX_PROJECTS } from "./profileForm";
import { ExperienceStep } from "./ExperienceStep.jsx";
import { experienceError, experiencePatch, initialExperience } from "./experienceStep.js";

const base = {
  projects: [{ title: "Original", text: "Original content", skills: [] }],
  years_of_experience: 2
};
const suggestions = [
  { field: "projects", value: { title: "Map", text: "Tested a map", skills: ["Java"] } },
  { field: "projects", value: { title: "Library", text: "Built an index", skills: ["SQL"] } },
  { field: "years_of_experience", value: 3 }
];

function Review({ profile = base }) {
  const [value, setValue] = useState(() => initialExperience(profile, suggestions));
  return (
    <>
      <ExperienceStep base={profile} suggestions={suggestions} value={value} onChange={setValue} />
      <output data-testid="error">{experienceError(profile, value)}</output>
      <output data-testid="patch">{JSON.stringify(experiencePatch(profile, value))}</output>
    </>
  );
}

function patch() {
  return JSON.parse(screen.getByTestId("patch").textContent);
}

afterEach(cleanup);

describe("V4 experience step", () => {
  it("only changes an existing duration on request and keeps edits when toggling projects", async () => {
    const user = userEvent.setup();
    render(<Review />);
    expect(patch()).toEqual({ projects: [...base.projects, suggestions[0].value, suggestions[1].value] });
    await user.click(screen.getByRole("button", { name: "Use 3 years" }));
    await user.click(screen.getByRole("button", { name: "Edit Map" }));
    const title = screen.getByLabelText("Project title");
    await user.clear(title);
    expect(screen.getByTestId("error").textContent).toContain("title");
    await user.type(title, "Campus map");
    await user.type(screen.getByLabelText("Description"), " for students");
    await user.type(screen.getByLabelText(/Skills/), ", Java, Python");
    await user.click(screen.getByRole("button", { name: "Done editing Campus map" }));
    await user.click(screen.getByRole("button", { name: "Clear all" }));
    expect(patch()).toEqual({ years_of_experience: 3 });
    await user.click(screen.getByRole("button", { name: "Select all" }));
    await user.click(screen.getByRole("checkbox", { name: "Library" }));
    expect(patch().projects).toEqual([
      base.projects[0], { title: "Campus map", text: "Tested a map for students", skills: ["Java", "Python"] }
    ]);
    expect(screen.getByTestId("error").textContent).toBe("");
    await user.click(screen.getByRole("button", { name: "Edit Campus map" }));
    await user.click(screen.getByRole("button", { name: "Restore original" }));
    expect(patch().projects[1]).toEqual({ title: "Map", text: "Tested a map", skills: ["Java"] });
  });

  it("allows changing the last available slot without dropping an existing card", async () => {
    const user = userEvent.setup();
    const projects = Array.from({ length: MAX_PROJECTS - 1 }, (_, i) => ({ title: "Job", text: String(i), skills: [] }));
    render(<Review profile={{ ...base, projects }} />);
    const first = screen.getByRole("checkbox", { name: "Map" });
    const second = screen.getByRole("checkbox", { name: "Library" });
    expect(first.checked).toBe(true);
    expect(second.disabled).toBe(true);
    await user.click(first);
    expect(patch()).toEqual({});
    await user.click(second);
    expect(first.disabled).toBe(true);
    expect(patch().projects).toEqual([...projects, suggestions[1].value]);
  });

  it("detects duplicate descriptions in both saved and newly selected projects", () => {
    const state = initialExperience(base, suggestions);
    for (const text of [" original   CONTENT ", "TESTED A MAP"]) {
      state.projects[1].text = text;
      expect(experienceError(base, state)).toContain("Library");
    }
    state.projects[1].selected = false;
    expect(experienceError(base, state)).toBe("");
    for (const years of ["", "-1", "2.5"]) {
      expect(experienceError(base, { ...state, years })).toContain("years");
    }
  });
});
