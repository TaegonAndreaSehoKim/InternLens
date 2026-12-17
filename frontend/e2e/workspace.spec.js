import { test, expect } from "@playwright/test";
import { Buffer } from "node:buffer";

async function checkLayout(page, name) {
  await page.evaluate(() => document.fonts.ready);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(page.viewportSize().width);
  await page.screenshot({ path: test.info().outputPath(name + ".png") });
}

test("public preview, account dialog and mobile navigation", async ({ page }) => {
  await page.goto("http://127.0.0.1:5179");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await checkLayout(page, "home");
  await page.getByRole("button", { name: "Save Data Science Intern" }).click();
  await expect(page.getByText("1 saved")).toBeVisible();
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Log in" })).toBeFocused();
  await page.setViewportSize({ width: 375, height: 812 });
  await checkLayout(page, "home-mobile");
  await page.getByRole("button", { name: "Build my shortlist" }).click();
  await expect(page.getByLabel("Confirm password")).toBeVisible();
});

test("reviews all V4 sections and cancels without changing a new profile", async ({ page }) => {
  await page.goto("/");
  const button = (name) => page.getByRole("button", { name, exact: true });
  const heading = (name) => page.getByRole("heading", { name, level: 1, exact: true });
  await page.getByRole("switch", { name: "Use V4 matching" }).click();
  await page.locator("input[type=file]").setInputFiles({
    name: "student.txt", mimeType: "text/plain",
    buffer: Buffer.from([
      "Seeking a Machine Learning Engineer Intern role in Seattle for Summer 2027.",
      "No visa sponsorship required.",
      "Education", "Example University", "Master of Science in Computer Science, Expected May 2028",
      "Skills", "Python, SQL, Java, Git, PyTorch, React, Docker, PostgreSQL, TypeScript",
      "Projects", "Campus Map", "- Built an accessible route planner with React and FastAPI."
    ].join("\n"))
  });
  await expect(heading("Education")).toBeVisible();
  await expect(page.getByLabel("Graduation month", { exact: true })).toHaveValue("2028-05");
  await checkLayout(page, "v4-education");
  await button("Continue").click();
  await expect(heading("Skills")).toBeVisible();
  await expect(page.getByRole("checkbox", { name: "FastAPI" })).not.toBeChecked();
  await checkLayout(page, "v4-skills");
  await button("Continue").click();
  await expect(heading("Experience")).toBeVisible();
  await button("Edit Campus Map").click();
  await page.getByLabel("Project title").fill("Campus routes");
  await checkLayout(page, "v4-experience");
  await button("Continue").click();
  await expect(heading("Career goals")).toBeVisible();
  await expect(page.getByRole("checkbox", { name: "No sponsorship needed" })).not.toBeChecked();
  await button("Skip step").click();
  await expect(heading("Review changes")).toBeVisible();
  await page.getByText("Campus routes", { exact: true }).click();
  await expect(page.getByText(/Built an accessible route planner/)).toBeVisible();
  await button("Edit Skills").click();
  await page.setViewportSize({ width: 320, height: 740 });
  await checkLayout(page, "v4-skills-small");
  await page.getByRole("checkbox", { name: "FastAPI" }).check();
  await button("Apply edits").click();
  await expect(page.getByText("FastAPI", { exact: true }).filter({ visible: true })).toBeVisible();
  await button("Cancel import").click();
  await expect(page.getByLabel("Graduation month")).toHaveValue("");
  await expect(button("Remove Python")).toHaveCount(0);
});

test("creates a profile, ranks sample jobs and tracks an application across reloads", async ({ page }) => {
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto("/");
  await expect(page.getByLabel("Degree")).toBeEnabled();
  await checkLayout(page, "setup");
  await page.setViewportSize({ width: 375, height: 812 });
  await checkLayout(page, "setup-mobile");
  await page.getByLabel("Degree").selectOption("Bachelor's");
  await page.getByLabel("Graduation month").fill("2028-05");
  const majors = page.getByRole("combobox", { name: "Majors" });
  await majors.fill("Computer");
  await majors.press("ArrowDown");
  await majors.press("Enter");
  await expect(page.getByRole("button", { name: "Remove Computer Science" })).toBeVisible();
  const skills = page.getByRole("combobox", { name: "Skills" });
  await skills.fill("Python, SQL, AWS, Docker");
  await skills.press("Enter");
  await expect(page.getByRole("button", { name: "Save profile" })).toBeEnabled();
  await page.reload();
  await page.getByRole("button", { name: "Fill example" }).click();
  await page.locator("input[type=file]").setInputFiles({
    name: "project-example.txt", mimeType: "text/plain",
    buffer: Buffer.from([
      "Private contact details", "Seeking a Software Engineering Intern position in Summer 2027.",
      "Projects", "Campus Search", "- Built a Python and SQL search service for the campus library.",
      "Course Notes", "- Designed a private notebook."
    ].join("\n"))
  });
  await page.getByRole("button", { name: "Skip project Course Notes" }).click();
  await page.getByRole("button", { name: "Add project Campus Search" }).scrollIntoViewIfNeeded();
  await checkLayout(page, "project-review-mobile");
  await page.getByRole("button", { name: "Accept all" }).click();
  await expect(page.getByLabel("Target term")).toHaveValue("Summer 2027");
  await expect(page.getByLabel("Additional background")).toHaveValue("");
  await page.getByLabel("Available weeks").fill("12");
  await page.getByLabel("Prior internship").selectOption("false");
  await checkLayout(page, "projects-mobile");
  const saved = page.waitForResponse((response) => response.url().endsWith("/me/profile") && response.request().method() === "PUT");
  await page.getByRole("button", { name: "Save profile" }).click();
  const profile = await (await saved).json();
  expect(profile.projects.map((project) => project.title)).toEqual(["Campus Search"]);
  expect(profile.available_weeks).toBe(12);
  expect(profile.prior_internship).toBe(false);
  expect(profile.resume_text).toBe("");
  await page.reload();
  await expect(page.getByLabel("Selected projects").getByText("Campus Search")).toBeVisible();
  await page.getByRole("button", { name: "Find matches" }).click();
  const jobs = page.locator("#jobs");
  const first = jobs.locator("article").first();
  await expect(first.getByRole("heading")).toBeVisible();
  const title = await first.getByRole("heading").innerText();
  await expect(first.getByText("Application priority", { exact: true })).toBeVisible();
  await expect(first.getByText("Confidence", { exact: true })).toBeVisible();
  const sort = jobs.getByRole("combobox", { name: "Sort" });
  await sort.selectOption({ label: "More companies" });
  await expect(sort).toHaveValue("companies");
  await checkLayout(page, "matches-mobile");
  await sort.selectOption("recommended");
  await expect(first.getByRole("heading")).toHaveText(title);
  await page.setViewportSize({ width: 1400, height: 950 });
  await checkLayout(page, "matches");
  await first.getByRole("button", { name: "Details", exact: true }).click();
  await expect(page.getByRole("dialog").getByText("Posting summary")).toBeVisible();
  await expect(page.getByRole("dialog").getByText("Match breakdown", { exact: true })).toBeVisible();
  await expect(page.getByRole("dialog").getByText("Local role similarity", { exact: true })).toBeVisible();
  await expect(page.getByRole("dialog").getByText("Campus Search", { exact: true })).toBeVisible();
  await page.getByRole("dialog").getByText("Local role similarity", { exact: true }).scrollIntoViewIfNeeded();
  await checkLayout(page, "project-evidence");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await first.getByRole("button", { name: "Save", exact: true }).click();
  await page.getByRole("button", { name: "Saved 1" }).click();
  await expect(jobs.getByRole("heading", { name: title })).toBeVisible();
  await expect(first.getByText("Application priority", { exact: true })).toBeVisible();
  await jobs.getByRole("button", { name: "Mark applied" }).click();
  await page.getByRole("button", { name: "Applied 1" }).click();
  await expect(jobs.getByRole("heading", { name: title })).toBeVisible();
  await page.reload();
  await expect(jobs.getByRole("heading", { name: title })).toBeVisible();
  await first.getByRole("button", { name: "Undo applied" }).click();
  await expect(page.getByRole("button", { name: "Applied 0" })).toBeVisible();
  await first.getByRole("button", { name: "Hide role" }).click();
  await page.getByRole("button", { name: "Hidden 1" }).click();
  await jobs.getByRole("button", { name: "Show again" }).click();
  await expect(jobs.getByText("No hidden jobs yet.")).toBeVisible();
  expect(errors).toEqual([]);
});

test("opts into focused matching and confirms the resume goal before running V4", async ({ page }) => {
  // The demo uses one temporary account. Start from its saved profile or a
  // fresh draft so this case can also run on its own.
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto("/");
  const edit = page.getByRole("button", { name: "Edit profile" });
  const version = page.getByRole("switch", { name: "Use V4 matching" });
  await expect(edit.or(version)).toBeEnabled();
  if (await edit.isVisible()) await edit.click();
  if (await version.getAttribute("aria-checked") !== "true") await version.click();
  const goals = page.getByLabel("Selected preferred roles").getByRole("button");
  for (let count = await goals.count(); count > 0; count--) await goals.first().click();
  await page.getByLabel("Visa sponsorship").selectOption("unknown");
  await checkLayout(page, "v4-goals-mobile");

  let writes = 0;
  page.on("request", (request) => {
    if (request.method() === "PUT" && request.url().endsWith("/me/profile")) writes++;
  });
  const parsed = page.waitForResponse((res) => res.url().endsWith("/me/profile/resume?version=v4") && res.request().method() === "POST");
  const resume = {
    name: "embedded.txt", mimeType: "text/plain",
    buffer: Buffer.from([
      "Seeking an Embedded Software Engineering Intern role for Summer 2027.",
      "Skills", "Python, SQL, C++"
    ].join("\n"))
  };
  await page.locator("input[type=file]").setInputFiles(resume);
  expect((await parsed).ok()).toBe(true);
  await expect(page.getByRole("heading", { name: "Skills", exact: true })).toBeVisible();
  const skill = page.getByRole("checkbox", { name: "C++", exact: true });
  await expect(skill).toBeChecked();
  await checkLayout(page, "v4-resume-skills-mobile");
  await skill.uncheck();
  const next = page.getByRole("button", { name: "Continue", exact: true });
  await next.click();
  await expect(page.getByRole("heading", { name: "Career goals", exact: true })).toBeVisible();
  const role = "Embedded Software Engineering Intern";
  const target = page.getByRole("checkbox", { name: role, exact: true });
  await expect(page.getByRole("checkbox", { name: "Software Engineering Intern", exact: true })).toHaveCount(0);
  await expect(target).not.toBeChecked();
  await target.check();
  // A fresh profile also gets these suggestions. Existing values are filtered out.
  for (const name of ["Software", "Summer 2027"]) {
    const option = page.getByRole("checkbox", { name, exact: true });
    if (await option.isVisible()) await option.check();
  }
  await checkLayout(page, "v4-resume-goals-mobile");
  await page.getByRole("button", { name: "Back", exact: true }).click();
  await expect(skill).not.toBeChecked();
  await skill.check();
  await next.click();
  await expect(target).toBeChecked();
  await page.getByRole("button", { name: "Review changes", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Review changes", exact: true })).toBeVisible();
  await checkLayout(page, "v4-resume-review-mobile");
  expect(writes).toBe(0);
  const saved = page.waitForResponse((res) => res.url().endsWith("/me/profile") && res.request().method() === "PUT");
  await page.getByRole("button", { name: "Save profile", exact: true }).click();
  const profile = await (await saved).json();
  expect(writes).toBe(1);
  expect(profile.ranking_version).toBe("v4");
  expect(profile.extracted_skills.map((item) => item.toLowerCase())).toContain("c++");
  expect(profile.preferred_roles.map((item) => item.toLowerCase())).toEqual([role.toLowerCase()]);
  expect(profile.sponsorship_status).toBe("unknown");
  await page.reload();
  await expect(page.getByText("V4 · Targeted")).toBeVisible();
  await page.getByRole("button", { name: "Find matches" }).click();
  await expect(page.getByLabel("Search coverage")).toContainText("Targeted search");
  await checkLayout(page, "v4-coverage-mobile");

  // Re-importing the same document must leave the single target intact.
  await page.locator("input[type=file]").setInputFiles(resume);
  await page.getByRole("button", { name: "Return to profile", exact: true }).click();
  await edit.click();
  expect(writes).toBe(1);
  await expect(goals).toHaveCount(1);

  // The sample corpus has ML openings. Broaden the search by hand and
  // verify the actual V4 decision survives a history reload.
  const added = "Machine Learning Engineer Intern";
  await page.getByRole("combobox", { name: "Preferred roles" }).fill(added);
  await page.getByRole("option", { name: added, exact: true }).click();
  await expect(goals).toHaveCount(2);
  await page.getByRole("button", { name: "Save profile" }).click();
  await page.getByRole("button", { name: "Find matches" }).click();
  const first = page.locator("#jobs article").first();
  await expect(first.getByText("Direct match")).toBeVisible();
  await expect(first.getByText("Application priority", { exact: true })).toBeVisible();
  await page.reload();
  await expect(first.getByText("Direct match")).toBeVisible();
  await expect(first.getByText(added, { exact: true })).toBeVisible();
  await first.scrollIntoViewIfNeeded();
  await checkLayout(page, "v4-direct-mobile");
});
