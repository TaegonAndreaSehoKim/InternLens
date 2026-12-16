import { test, expect } from "@playwright/test";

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
  await page.getByRole("button", { name: "Save profile" }).click();
  await page.getByRole("button", { name: "Find matches" }).click();
  const jobs = page.locator("#jobs");
  const first = jobs.locator("article").first();
  await expect(first.getByRole("heading")).toBeVisible();
  const title = await first.getByRole("heading").innerText();
  await checkLayout(page, "matches-mobile");
  await page.setViewportSize({ width: 1400, height: 950 });
  await checkLayout(page, "matches");
  await first.getByRole("button", { name: "Details", exact: true }).click();
  await expect(page.getByRole("dialog").getByText("Posting summary")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await first.getByRole("button", { name: "Save", exact: true }).click();
  await page.getByRole("button", { name: "Saved 1" }).click();
  await expect(jobs.getByRole("heading", { name: title })).toBeVisible();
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
