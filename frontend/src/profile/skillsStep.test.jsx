// @vitest-environment jsdom

import { useState } from "react";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import { initialSkills, skillsPatch } from "./skillsStep.js";
import { SkillsStep } from "./SkillsStep.jsx";

const base = { extracted_skills: "SQL, C++" };
const suggestions = [
  { value: "Python", confidence: "high", evidence: ["Skills: Python (line 5)"] },
  { value: "Docker", confidence: "medium" },
  { value: "Git", confidence: "low" },
  { value: "Azure" }
];

function renderSkills() {
  let value;
  function Wrapper() {
    const [state, setState] = useState(() => initialSkills(base, suggestions));
    value = state;
    return <SkillsStep base={base} suggestions={suggestions} value={state} onChange={setState}
      catalog={{ skills: ["SQL", "Python", "Git", "Redis"] }} />;
  }
  render(<Wrapper />);
  return {
    user: userEvent.setup(),
    changes: () => skillsPatch(base, value),
    chip: (name) => screen.getByRole("checkbox", { name }),
    input: screen.getByLabelText("Add a skill")
  };
}

afterEach(cleanup);

describe("V4 import skills", () => {
  it("preselects only high-confidence skills and keeps toggled chips in place", async () => {
    const { user, chip, changes } = renderSkills();
    expect(changes()).toEqual({ extracted_skills: "SQL, C++, Python" });
    const docker = chip("Docker");
    await user.click(docker);
    expect(chip("Docker")).toBe(docker);
    expect(changes().extracted_skills).toBe("SQL, C++, Python, Docker");
    await user.keyboard("[Space]");
    expect(docker.checked).toBe(false);
    await user.click(screen.getByText("View evidence"));
    expect(screen.getByText("Skills: Python (line 5)").closest("details").open).toBe(true);
  });

  it("supports bulk changes without clearing existing skills or losing manual options", async () => {
    const { user, chip, input, changes } = renderSkills();
    await user.type(input, "git, SQL, Redis, redis{Enter}");
    expect(chip("Git").checked).toBe(true);
    expect(changes().extracted_skills).toBe("SQL, C++, Python, Git, Redis");
    await user.click(screen.getByRole("button", { name: "Clear all" }));
    expect(changes()).toEqual({});
    expect(chip("Redis").checked).toBe(false);
    await user.click(screen.getByRole("button", { name: "Select all" }));
    expect(changes().extracted_skills).toBe("SQL, C++, Python, Docker, Git, Azure, Redis");
    await user.click(screen.getByRole("button", { name: "Restore defaults" }));
    expect(changes().extracted_skills).toBe("SQL, C++, Python");
  });

  it("includes pending custom skills in the final patch with or without an Add click", async () => {
    const { user, input, changes } = renderSkills();
    await user.type(input, "C#, python, Go");
    expect(changes().extracted_skills).toBe("SQL, C++, Python, C#, Go");
    await user.click(screen.getByRole("button", { name: "Add" }));
    expect(input.value).toBe("");
    expect(changes().extracted_skills).toBe("SQL, C++, Python, C#, Go");
  });

  it("respects a later uncheck even if the same skill is pending in a pasted list", async () => {
    const { user, input, chip, changes } = renderSkills();
    await user.type(input, "python, Go");
    await user.click(chip("Python"));
    expect(changes().extracted_skills).toBe("SQL, C++, Go");
  });
});
