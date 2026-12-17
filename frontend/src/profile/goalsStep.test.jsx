// @vitest-environment jsdom

import { useState } from "react";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import { defaultProfile } from "./profileForm.js";
import { GoalsStep } from "./GoalsStep.jsx";
import { goalsError, goalsPatch, initialGoals } from "./goalsStep.js";

const role = "Software QA Intern";
const base = {
  ...defaultProfile, ranking_version: "v4", preferred_roles: "Sales Intern",
  preferred_locations: "Remote", target_term: "Fall 2027",
  sponsorship_status: "required", sponsorship_need: true
};
const suggestions = [
  { field: "preferred_roles", value: role },
  { field: "preferred_locations", value: "Boston" },
  { field: "target_industries", value: "Software" },
  { field: "target_term", value: "Summer 2027" },
  { field: "sponsorship_need", value: false }
];

function setup(profile = base, items = suggestions) {
  let current;
  function Page() {
    const [value, onChange] = useState(() => initialGoals(profile, items));
    current = value;
    return <GoalsStep base={profile} suggestions={items} catalog={{ roles: [role] }}
      value={value} onChange={onChange} />;
  }
  render(<Page />);
  const user = userEvent.setup();
  return {
    user, toggle: (name) => user.click(screen.getByRole("checkbox", { name })),
    changes: () => goalsPatch(profile, current),
    error: () => goalsError(profile, current)
  };
}

afterEach(cleanup);

describe("V4 career goals", () => {
  it("preserves current roles unless a replacement and at least one role are selected", async () => {
    const { user, toggle, changes } = setup();
    expect(changes()).toEqual({});
    await toggle(role);
    expect(changes()).toEqual({ preferred_roles: "Sales Intern, Software QA Intern" });
    await user.click(screen.getByRole("radio", { name: "Replace current roles" }));
    expect(changes()).toEqual({ preferred_roles: role });
    await toggle(role);
    expect(changes()).toEqual({});
    await toggle(role);
    expect(screen.getByRole("radio", { name: "Add to current roles" }).checked).toBe(true);
  });

  it("keeps term and sponsorship changes independent and reversible", async () => {
    const { toggle, changes } = setup();
    await toggle("Summer 2027");
    await toggle("Boston");
    await toggle("Software");
    expect(changes()).toEqual({
      target_term: "Summer 2027", preferred_locations: "Remote, Boston", target_industries: "Software"
    });
    await toggle("No sponsorship needed");
    expect(changes()).toMatchObject({ sponsorship_need: false, sponsorship_status: "not_required" });
    await toggle("No sponsorship needed");
    expect(changes()).not.toHaveProperty("sponsorship_status");
    expect(changes()).not.toHaveProperty("sponsorship_need");
  });

  it("requires confirmation of a manual role and deduplicates the suggested spelling", async () => {
    const { user, toggle, changes, error } = setup({ ...base, preferred_roles: "" });
    expect(screen.getByText("Explore all roles")).toBeTruthy();
    const search = screen.getByRole("combobox", { name: "Add a role" });
    await user.type(search, "software qa intern");
    expect(error()).toBeTruthy();
    expect(changes()).toEqual({});
    await user.keyboard("{Enter}");
    expect(error()).toBe("");
    expect(changes()).toEqual({ preferred_roles: role });
    await user.type(search, "New specialty");
    await user.click(screen.getByRole("button", { name: "Add role" }));
    expect(changes()).toEqual({ preferred_roles: "Software QA Intern, New specialty" });
    await toggle("New specialty");
    expect(screen.getByRole("checkbox", { name: "New specialty" }).checked).toBe(false);
    expect(changes()).toEqual({ preferred_roles: role });
  });

  it("distinguishes unknown status from a confirmed negative, changing only the necessary fields", async () => {
    const { toggle, changes } = setup(defaultProfile, [{ field: "sponsorship_status", value: "not_required" }]);
    expect(changes()).toEqual({});
    await toggle("No sponsorship needed");
    expect(changes()).toEqual({ sponsorship_status: "not_required" });
  });
});
