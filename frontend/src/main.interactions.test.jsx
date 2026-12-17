// @vitest-environment jsdom

import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";
import { RecommendationPanel } from "./jobs/RecommendationPanel";
import { readStoredState, writeStoredState } from "./uiState";

const candidate = {
  profile_id: "candidate", degree_level: "Bachelor's", major: "Computer Science", majors: ["Computer Science"],
  grad_date: "2027-05", preferred_roles: ["Software Engineering Intern"], preferred_locations: ["Remote"],
  target_industries: ["Technology"], extracted_skills: ["Python", "SQL", "AWS"], resume_text: "Private candidate resume",
  sponsorship_need: false, years_of_experience: 0, notes: "",
};
const job = {
  job_id: "job-1", company: "Acme", title: "Software Engineering Intern", location: "Remote",
  recommendation: "apply_now", fit_level: "strong", action_label: "Apply Now", score: 90,
  matched_skills: ["Python"], skill_gaps: [], blocking_issues: [], component_scores: {},
};
const run = { run_id: "run-1", results: [job] };

function workspaceApi({ readiness = "ready", failedAction = false, missingProfile = false, healthOffline = false, resume, profile = candidate } = {}) {
  let state = null;
  const dashboard = () => ({
    summary: { recommendation_run_count: 1, saved_jobs_count: Number(state === "saved"), applied_jobs_count: Number(state === "applied"), dismissed_jobs_count: Number(state === "dismissed") },
    recent_runs: [{ run_id: "run-1", created_at: "2026-10-05T00:00:00Z", returned_jobs: 1 }],
    saved_jobs: [], applied_jobs: [], dismissed_jobs: [], recommended_next_actions: [], activity: { activities: [] },
  });
  const fetchMock = vi.fn(async (url, options = {}) => {
    const path = new URL(url).pathname;
    let status = 200;
    let body;
    if (path === "/health") {
      if (healthOffline) throw new TypeError("Failed to fetch");
      body = { status: "ok" };
    }
    else if (path === "/ready") {
      status = readiness === "ready" ? 200 : 503;
      body = { status: readiness, active_job_count: readiness === "ready" ? 1 : 0, message: "Job sources need a refresh." };
    } else if (path === "/me/profile/resume") body = resume;
    else if (path === "/catalog") body = { version: "v4", roles: [{ id: "qa", label: "Software QA Intern" }], skills: ["Selenium"] };
    else if (path === "/me/profile") {
      status = missingProfile && options.method !== "PUT" ? 404 : 200;
      body = status === 404 ? { detail: "Profile not found" } : options.body ? { ...profile, ...JSON.parse(options.body) } : profile;
    } else if (path === "/me/dashboard") body = dashboard();
    else if (path === "/me/recommend" || path === "/me/recommendations/run-1") body = { ...run, results: [{ ...job, user_job_state: state }] };
    else if (path === "/me/saved-jobs") {
      body = { jobs: [{ state: "saved", job_id: "job-1", job_snapshot: { ...job, score: 71 },
        source_run_id: "earlier-run" }] };
    } else if (path === "/me/jobs/job-1/action") {
      if (failedAction) { status = 500; body = { detail: "Could not save this job" }; }
      else {
        const action = JSON.parse(options.body).action;
        state = { save: "saved", apply: "applied", dismiss: "dismissed", clear: null }[action];
        body = { job_state: state ? { state, source_run_id: "run-1" } : null };
      }
    } else throw new Error(`Unexpected API path: ${path}`);
    return { ok: status < 400, status, json: async () => body };
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

async function openWorkspace(options = {}) {
  const user = userEvent.setup();
  writeStoredState({ selectedRun: "run-1" }, "account-a");
  const fetchMock = workspaceApi(options);
  const rendered = render(<App accountUserId="account-a" />);
  await screen.findByRole("heading", { name: job.title });
  return { user, fetchMock, ...rendered };
}

beforeEach(() => localStorage.clear());
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.unstubAllEnvs(); });

describe("workspace interactions", () => {
  it("keeps a new role selection additive when the profile started without roles", async () => {
    const profile = { ...candidate, preferred_roles: [] };
    const resume = { suggestions: { preferred_roles: [
      { field: "preferred_roles", value: "Data Analyst Intern" },
      { field: "preferred_roles", value: "Data Engineering Intern" }
    ] } };
    const { user } = await openWorkspace({ profile, resume });
    await user.upload(document.querySelector("input[type=file]"), new File(["Sample"], "data.txt"));
    const row = (await screen.findByText("Data Analyst Intern")).closest(".resume-suggestion");
    await user.click(within(row).getByRole("button", { name: "Add" }));
    expect(screen.queryByRole("button", { name: "Replace existing roles" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Accept all" }));
    expect(screen.getByRole("button", { name: "Remove Data Analyst Intern" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Remove Data Engineering Intern" })).toBeTruthy();
  });

  it.each([true, false])("only replaces existing roles on explicit request (replace=%s)", async (replace) => {
    const roles = ["Data Engineering Intern", "Analytics Engineering Intern"];
    const profile = { ...candidate, projects: [{ title: "Saved app", text: "Built a Python tool.", skills: ["Python"] }] };
    const resume = { suggestions: {
      preferred_roles: roles.map((value) => ({ field: "preferred_roles", value })),
      extracted_skills: [{ field: "extracted_skills", value: "dbt" }]
    } };
    const { user, fetchMock } = await openWorkspace({ profile, resume });
    await user.upload(document.querySelector("input[type=file]"), new File(["Sample"], "data.txt"));
    const button = await screen.findByRole("button", { name: "Replace existing roles" });
    if (replace) {
      const skipped = screen.getByText(roles[1]).closest(".resume-suggestion");
      await user.click(within(skipped).getByRole("button", { name: "Skip" }));
      await user.click(button);
      expect(screen.queryByRole("button", { name: "Replace existing roles" })).toBeNull();
    }
    await user.click(screen.getByRole("button", { name: "Accept all" }));
    expect(screen.getByRole("button", { name: "Remove project Saved app" })).toBeTruthy();
    await user.click(screen.getAllByRole("button", { name: "Save profile" })[0]);
    await screen.findByText("Profile saved. Dashboard is ready.");
    const [, request] = fetchMock.mock.calls.find(([url, options]) => url.endsWith("/me/profile") && options.method === "PUT");
    expect(JSON.parse(request.body)).toMatchObject({
      preferred_roles: replace ? [roles[0]] : [...candidate.preferred_roles, ...roles],
      extracted_skills: [...candidate.extracted_skills, "dbt"], projects: profile.projects
    });
  });

  it("keeps only selected projects, respects skipped projects and never copies a resume upload", async () => {
    const selected = { title: "Platform", text: "Built a Python service.", skills: ["python"] };
    const batch = { title: "Storage", text: "Developed a SQL view.", skills: ["sql"] };
    const skipped = { title: "Lab", text: "Private lab notes.", skills: [] };
    const resume = {
      parsed_profile: { resume_text: "Raw upload", projects: [skipped] },
      extracted_text_preview: "Raw preview",
      projects: [selected, { ...selected, text: " BUILT  a PYTHON service. " }, skipped, batch],
      suggestions: { profile_flags: [{ field: "target_term", value: "Summer 2027", confidence: "high" }] }
    };
    const { user, fetchMock } = await openWorkspace({ resume });
    const upload = () => user.upload(document.querySelector("input[type=file]"), new File(["Sample"], "resume.txt"));
    await upload();
    await user.click(await screen.findByRole("button", { name: "Skip project Lab" }));
    await user.click(screen.getByRole("button", { name: "Add project Platform" }));
    await user.click(screen.getByRole("button", { name: "Accept all" }));
    expect(screen.getByLabelText("Target term").value).toBe("Summer 2027");
    expect(screen.getByLabelText("Additional background").value).toBe(candidate.resume_text);
    expect(screen.queryByText("Private lab notes.")).toBeNull();
    await upload();
    await screen.findByRole("button", { name: "Add project Lab" });
    expect(screen.queryByRole("button", { name: "Add project Platform" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Dismiss" }));
    await user.click(screen.getByRole("button", { name: "Remove project Storage" }));
    await user.selectOptions(screen.getByLabelText("Prior internship"), "false");
    const weeks = screen.getByLabelText("Available weeks");
    await user.type(weeks, "53");
    expect(screen.getAllByRole("button", { name: "Save profile" }).every((b) => b.disabled)).toBe(true);
    await user.clear(weeks);
    await user.type(weeks, "12");
    await user.type(screen.getByRole("combobox", { name: "Work authorization" }), "Canada{enter}");
    const draft = readStoredState("account-a").form;
    expect(draft.projects).toBeUndefined();
    expect(draft.authorized_countries).toBeUndefined();
    expect(draft.resume_text).toBeUndefined();
    await user.click(screen.getAllByRole("button", { name: "Save profile" })[0]);
    await screen.findByText("Profile saved. Dashboard is ready.");
    const [, request] = fetchMock.mock.calls.find(([url, options]) => url.endsWith("/me/profile") && options.method === "PUT");
    expect(JSON.parse(request.body)).toMatchObject({
      projects: [selected], resume_text: candidate.resume_text, target_term: "Summer 2027", available_weeks: 12,
      authorized_countries: ["Canada"], prior_internship: false
    });
    expect(request.body).not.toMatch(/Raw upload|Private lab notes|Raw preview/);
    expect(within(screen.getByLabelText("Selected projects")).getByText("Platform")).toBeTruthy();
  });

  it("merges a local edit with saved projects and work rights when restoring an account", async () => {
    const profile = {
      ...candidate, projects: [{ title: "Saved tool", text: "Built internal tools.", skills: [] }],
      authorized_countries: ["Canada"], prior_internship: true, available_weeks: 12
    };
    const { user, unmount } = await openWorkspace({ profile });
    await user.click(screen.getByRole("button", { name: "Edit profile" }));
    await user.type(screen.getByLabelText("Target term"), "Fall 2027");
    unmount();
    render(<App accountUserId="account-a" />);
    await screen.findByRole("heading", { name: "Edit your profile" });
    expect(screen.getByLabelText("Target term").value).toBe("Fall 2027");
    expect(screen.getByRole("button", { name: "Remove project Saved tool" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Remove Canada" })).toBeTruthy();
    expect(screen.getByLabelText("Prior internship").value).toBe("true");
    expect(screen.getByLabelText("Available weeks").value).toBe("12");
  });

  it.each(["true", "false"])("identifies demo jobs and keeps example profiles temporary (live=%s)", async (live) => {
    vi.stubEnv("VITE_SAMPLE_MODE", "true");
    vi.stubEnv("VITE_LIVE_MODE", live);
    const user = userEvent.setup();
    workspaceApi({ missingProfile: true });
    render(<App accountUserId="account-a" />);
    await waitFor(() => expect(screen.getByRole("button", { name: "Fill example" }).disabled).toBe(false));
    if (live === "true") {
      expect(screen.getByText("1 live job")).toBeTruthy();
      expect(screen.getByText(/Your profile and job actions reset when the demo stops/)).toBeTruthy();
      expect(screen.queryByText(/sample jobs/i)).toBeNull();
    } else {
      expect(screen.getByText("Sample data")).toBeTruthy();
      expect(screen.getByText(/Try the sample jobs/)).toBeTruthy();
    }
    await user.click(screen.getByRole("button", { name: "Fill example" }));
    expect(screen.getByRole("button", { name: "Save profile" }).disabled).toBe(false);
    expect(localStorage.length).toBe(0);
  });

  it("offers a readiness retry after an initial connection failure", async () => {
    const user = userEvent.setup();
    workspaceApi({ healthOffline: true });
    render(<App accountUserId="account-a" />);
    await screen.findByText("Could not check job availability");
    const retry = screen.getByRole("button", { name: "Check again" });
    expect(retry.disabled).toBe(false);
    await user.click(retry);
    await waitFor(() => expect(screen.queryByLabelText("Job data status")).toBeNull());
  });

  it("saves, applies, hides and restores a job through the API", async () => {
    const { user, fetchMock } = await openWorkspace();
    const card = within(screen.getByRole("heading", { name: job.title }).closest("article"));
    await user.click(card.getByRole("button", { name: "Save", exact: true }));
    await waitFor(() => expect(card.getByRole("button", { name: "Saved", exact: true }).disabled).toBe(true));
    await user.click(card.getByRole("button", { name: "Mark applied", exact: true }));
    await waitFor(() => expect(card.getByRole("button", { name: "Applied", exact: true }).disabled).toBe(true));
    await user.click(card.getByRole("button", { name: "Undo applied" }));
    await waitFor(() => expect(card.getByRole("button", { name: "Hide role" }).disabled).toBe(false));
    await user.click(card.getByRole("button", { name: "Hide role" }));
    await waitFor(() => expect(card.getByRole("button", { name: "Hidden", exact: true }).disabled).toBe(true));
    await user.click(card.getByRole("button", { name: "Show again" }));
    await waitFor(() => expect(card.getByRole("button", { name: "Save", exact: true }).disabled).toBe(false));
    const actions = fetchMock.mock.calls.filter(([url]) => url.endsWith("/action")).map(([, options]) => JSON.parse(options.body).action);
    expect(actions).toEqual(["save", "apply", "clear", "dismiss", "clear"]);
  });

  it("uses the saved job's score and source even with another shortlist open", async () => {
    const { user, fetchMock } = await openWorkspace();
    await user.click(screen.getByRole("button", { name: /Saved 0/ }));
    await screen.findByRole("heading", { name: "Saved jobs" });
    expect(screen.getByText("71")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Mark applied" }));
    await screen.findByText("No saved jobs yet.");
    const [, request] = fetchMock.mock.calls.find(([url]) => url.endsWith("/action"));
    expect(JSON.parse(request.body)).toEqual({ action: "apply", run_id: "earlier-run" });
    expect(fetchMock.mock.calls.filter(([url]) => url.endsWith("/recommendations/run-1"))).toHaveLength(1);
  });

  it("recovers unsaved profile edits, with an explicit way back to the saved profile", async () => {
    const { user, unmount } = await openWorkspace();
    expect(readStoredState("account-a").form).toBeUndefined();
    await user.click(screen.getByRole("button", { name: "Edit profile" }));
    const field = screen.getByLabelText("Additional background");
    await user.clear(field);
    await user.type(field, "Unsaved draft");
    unmount();
    render(<App accountUserId="account-a" />);
    await screen.findByRole("heading", { name: "Edit your profile" });
    expect(screen.getByLabelText("Additional background").value).toBe("Unsaved draft");
    await user.click(screen.getByRole("button", { name: "Discard changes" }));
    await user.click(screen.getByRole("button", { name: "Edit profile" }));
    expect(screen.getByLabelText("Additional background").value).toBe(candidate.resume_text);
  });

  it("ignores a late job response after its dialog was closed", async () => {
    const { user, fetchMock } = await openWorkspace();
    let finish;
    fetchMock.mockImplementationOnce(() => new Promise((resolve) => { finish = resolve; }));
    await user.click(screen.getByRole("button", { name: "Details" }));
    await user.click(screen.getByRole("button", { name: "Close" }));
    expect(fetchMock.mock.calls.at(-1)[1].signal.aborted).toBe(true);
    finish({ ok: true, json: async () => job });
    await user.click(screen.getByRole("button", { name: "More detail" }));
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("keeps a failed job action retryable without displaying a saved state", async () => {
    const { user } = await openWorkspace({ failedAction: true });
    const card = within(screen.getByRole("heading", { name: job.title }).closest("article"));
    await user.click(card.getByRole("button", { name: "Save", exact: true }));
    await screen.findByText("Could not save this job");
    expect(card.queryByRole("button", { name: "Saved", exact: true })).toBeNull();
    expect(card.getByRole("button", { name: "Save", exact: true }).disabled).toBe(false);
  });

  it("keeps historical results available while blocking new matches for expired data", async () => {
    const { user, fetchMock } = await openWorkspace({ readiness: "unavailable" });
    expect(screen.getByRole("button", { name: "Find matches" }).disabled).toBe(true);
    expect(screen.getByRole("heading", { name: job.title })).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Check again" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Check again" }).disabled).toBe(false));
    expect(fetchMock.mock.calls.filter(([url]) => url.endsWith("/ready"))).toHaveLength(2);
    expect(fetchMock.mock.calls.some(([url]) => url.endsWith("/me/recommend"))).toBe(false);
  });

  it("remounts with the next account's draft instead of displaying the previous resume", async () => {
    workspaceApi({ missingProfile: true });
    writeStoredState({ form: { resume_text: "Account A private draft" } }, "account-a");
    const view = render(<App key="a" accountUserId="account-a" />);
    await screen.findByDisplayValue("Account A private draft");
    view.rerender(<App key="b" accountUserId="account-b" />);
    await waitFor(() => expect(screen.queryByDisplayValue("Account A private draft")).toBeNull());
    await waitFor(() => expect(readStoredState("account-b").form?.resume_text).toBe(""));
  });

  it("runs a new shortlist only after checking current job data", async () => {
    const { user, fetchMock } = await openWorkspace();
    await user.click(screen.getByRole("button", { name: "Find matches" }));
    await waitFor(() => expect(fetchMock.mock.calls.some(([url]) => url.endsWith("/me/recommend"))).toBe(true));
    const calls = fetchMock.mock.calls.map(([url]) => new URL(url).pathname);
    expect(calls.lastIndexOf("/ready")).toBeLessThan(calls.indexOf("/me/recommend"));
  });

  it("offers electronic design skills and saves them alongside existing skills", async () => {
    const { user, fetchMock } = await openWorkspace();
    await user.click(screen.getByRole("button", { name: "Edit profile" }));
    const picker = screen.getByRole("combobox", { name: "Skills" });
    const skills = ["EDA", "SKILL", "Cadence", "PCB"];
    for (const name of skills) {
      await user.type(picker, name.toLowerCase());
      await user.click(screen.getByRole("option", { name }));
    }
    await user.click(screen.getAllByRole("button", { name: "Save profile" })[0]);
    await screen.findByText("Profile saved. Dashboard is ready.");
    const [, request] = fetchMock.mock.calls.find(([url, options]) => url.endsWith("/me/profile") && options.method === "PUT");
    expect(JSON.parse(request.body).extracted_skills).toEqual([...candidate.extracted_skills, ...skills]);
  });

  it("saves profile edits before allowing another recommendation run", async () => {
    const { user, fetchMock } = await openWorkspace();
    await user.click(screen.getByRole("button", { name: "Edit profile" }));
    await user.clear(screen.getByRole("textbox", { name: "Additional background" }));
    await user.type(screen.getByRole("textbox", { name: "Additional background" }), "Interested in distributed systems");
    expect(screen.getByRole("button", { name: "Save changes first" }).disabled).toBe(true);
    await user.click(screen.getAllByRole("button", { name: "Save profile" })[0]);
    await screen.findByText("Profile saved. Dashboard is ready.");
    expect(screen.getByRole("button", { name: "Find matches" }).disabled).toBe(false);
    const save = fetchMock.mock.calls.find(([url, options]) => url.endsWith("/me/profile") && options.method === "PUT");
    expect(JSON.parse(save[1].body).resume_text).toBe("Interested in distributed systems");
  });
});

describe("shortlist navigation", () => {
  it("searches results and navigates pages without losing the filter", async () => {
    const user = userEvent.setup();
    const jobs = Array.from({ length: 21 }, (_, index) => ({ ...job, score: 100 - index, job_id: `job-${index}`, title: `Engineering Intern ${index + 1}` }));
    render(<RecommendationPanel recommendations={{ results: jobs }} dashboardJobView="recommendations" selectedRun="run-1" filter="all" onFilterChange={() => {}} />);
    expect(screen.queryByRole("heading", { name: "Engineering Intern 21" })).toBeNull();
    await user.click(screen.getAllByRole("button", { name: "Next" })[0]);
    expect(screen.getByRole("heading", { name: "Engineering Intern 21" })).toBeTruthy();
    await user.type(screen.getByRole("textbox", { name: "Search" }), "Intern 3");
    expect(screen.getByRole("heading", { name: "Engineering Intern 3" })).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "Engineering Intern 21" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Next" })).toBeNull();
  });
});

describe("V4 matching preview", () => {
  const goals = ["Software QA Intern", "Product Management Intern"];
  const profile = { ...candidate, ranking_version: "v4", sponsorship_status: "unknown" };
  const resume = { suggestions: {
    preferred_roles: goals.map((value) => ({ value, field: "preferred_roles" })),
    extracted_skills: [{ field: "extracted_skills", value: "Selenium", confidence: "high" }],
    profile_flags: [
      { field: "sponsorship_status", value: "required", confidence: "high" },
      { field: "target_term", value: "Summer 2027", confidence: "high" }
    ]
  } };

  const button = (name) => screen.getByRole("button", { name });
  const choice = (name) => screen.getByRole("checkbox", { name });
  const profileWrites = (fetchMock) => fetchMock.mock.calls
    .filter(([url, options]) => url.endsWith("/me/profile") && options.method === "PUT")
    .map(([, request]) => JSON.parse(request.body));

  async function startImport(user, firstStep) {
    await user.upload(document.querySelector("input[type=file]"), new File(["Sample"], "resume.txt"));
    await screen.findByRole("heading", { name: firstStep });
    expect(screen.queryByRole("button", { name: "Save profile" })).toBeNull();
    expect(screen.queryByRole("heading", { name: job.title })).toBeNull();
  }

  async function saveProfile(user, fetchMock) {
    await user.click(button("Save profile"));
    await screen.findByText("Profile saved. Dashboard is ready.");
    return profileWrites(fetchMock).at(-1);
  }

  it.each([
    ["keep", candidate.preferred_roles],
    ["add", [...candidate.preferred_roles, goals[0]]],
    ["replace", [goals[0]]]
  ])("previews skills before asking how to update roles (%s)", async (action, expected) => {
    const { user, fetchMock } = await openWorkspace({ profile, resume });
    await startImport(user, "Skills");
    expect(fetchMock.mock.calls.some(([url]) => url.endsWith("/me/profile/resume?version=v4"))).toBe(true);
    expect(choice("Selenium").checked).toBe(true);
    expect(screen.queryByRole("checkbox", { name: goals[0] })).toBeNull();
    await user.click(button("Continue"));
    expect(screen.getByRole("heading", { name: "Career goals" })).toBeTruthy();
    for (const name of [...goals, "Needs sponsorship", "Summer 2027"]) {
      expect(choice(name).checked).toBe(false);
    }
    if (action !== "keep") await user.click(choice(goals[0]));
    if (action === "replace") await user.click(screen.getByRole("radio", { name: "Replace current roles" }));
    await user.click(button("Review changes"));
    expect(screen.getByRole("heading", { name: "Review changes" })).toBeTruthy();
    expect(profileWrites(fetchMock)).toEqual([]);
    expect(await saveProfile(user, fetchMock)).toMatchObject({
      ranking_version: "v4", preferred_roles: expected, sponsorship_status: "unknown", target_term: "",
      extracted_skills: [...candidate.extracted_skills, "Selenium"]
    });
    expect(profileWrites(fetchMock)).toHaveLength(1);
  });

  it("cancels a review without changing preexisting profile edits or the browser draft", async () => {
    const { user, fetchMock } = await openWorkspace({ profile, resume });
    await user.click(button("Edit profile"));
    await user.type(screen.getByLabelText("Target term"), "Fall 2027");
    await user.selectOptions(screen.getByLabelText("Visa sponsorship"), "not_required");
    const before = readStoredState("account-a");
    expect(before.form.target_term).toBe("Fall 2027");
    await startImport(user, "Skills");
    await user.click(button("Continue"));
    await user.click(choice(goals[0]));
    await user.click(choice("Summer 2027"));
    await user.click(choice("Needs sponsorship"));
    await user.click(button("Review changes"));
    expect(readStoredState("account-a")).toEqual(before);
    await user.click(button("Cancel import"));
    expect(screen.getByLabelText("Target term").value).toBe("Fall 2027");
    expect(screen.getByLabelText("Visa sponsorship").value).toBe("not_required");
    expect(screen.queryByRole("button", { name: "Remove Selenium" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Remove " + goals[0] })).toBeNull();
    expect(readStoredState("account-a")).toEqual(before);
    expect(profileWrites(fetchMock)).toEqual([]);
  });

  it("keeps skipped steps and reviewed projects intact through navigation and a failed save", async () => {
    const project = { title: "Automation", text: "Built a test runner.", skills: ["Selenium"] };
    const { user, fetchMock } = await openWorkspace({ profile, resume: {
      projects: [project], parsed_profile: { resume_text: "Private upload" },
      suggestions: { ...resume.suggestions, majors: [{ field: "majors", value: "Statistics", confidence: "high" }] }
    } });
    await startImport(user, "Education");
    await user.click(button("Skip step"));
    await user.click(button("Continue"));
    expect(screen.getByRole("heading", { name: "Experience" })).toBeTruthy();
    await user.click(button("Edit Automation"));
    await user.type(screen.getByLabelText("Project title"), " suite");
    await user.click(button("Continue"));
    await user.click(choice("Needs sponsorship"));
    await user.click(button("Back"));
    expect(choice("Automation suite").checked).toBe(true);
    await user.click(button("Continue"));
    expect(choice("Needs sponsorship").checked).toBe(true);
    await user.click(button("Review changes"));
    expect(profileWrites(fetchMock)).toEqual([]);
    fetchMock.mockResolvedValueOnce({ ok: false, status: 500, json: async () => ({ detail: "Save failed" }) });
    await user.click(button("Save profile"));
    await screen.findByText(/Save failed/);
    expect(screen.getByRole("heading", { name: "Review changes" })).toBeTruthy();
    expect(readStoredState("account-a").form).toBeUndefined();
    const saved = await saveProfile(user, fetchMock);
    expect(profileWrites(fetchMock)).toEqual([saved, saved]);
    expect(saved).toMatchObject({
      majors: candidate.majors, resume_text: candidate.resume_text, projects: [{ ...project, title: "Automation suite" }],
      sponsorship_status: "required", sponsorship_need: true, extracted_skills: [...candidate.extracted_skills, "Selenium"]
    });
  });

  it("returns to the saved profile without a PUT when every suggestion already matches", async () => {
    const { user, fetchMock } = await openWorkspace({ profile, resume: { suggestions: {
      preferred_roles: [{ field: "preferred_roles", value: candidate.preferred_roles[0] }],
      extracted_skills: [{ field: "extracted_skills", value: "python", confidence: "high" }]
    } } });
    await user.upload(document.querySelector("input[type=file]"), new File(["Sample"], "resume.txt"));
    await screen.findByRole("button", { name: "Return to profile" });
    expect(screen.queryByRole("button", { name: "Save profile" })).toBeNull();
    await user.click(button("Return to profile"));
    expect(screen.getByRole("heading", { name: "Saved candidate" })).toBeTruthy();
    expect(profileWrites(fetchMock)).toEqual([]);
  });

  it("allows partial profiles and exploration after opting in", async () => {
    const fetchMock = workspaceApi({ missingProfile: true });
    const user = userEvent.setup();
    render(<App accountUserId="account-a" />);
    const toggle = screen.getByRole("switch", { name: "Use V4 matching" });
    await waitFor(() => expect(toggle.disabled).toBe(false));
    expect(toggle.getAttribute("aria-checked")).toBe("false");
    expect(screen.getByRole("button", { name: "Save profile" }).disabled).toBe(true);
    await user.click(toggle);
    await user.selectOptions(screen.getByLabelText("Visa sponsorship"), "not_required");
    expect(readStoredState("account-a").form.sponsorship_status).toBeUndefined();
    expect(await saveProfile(user, fetchMock)).toMatchObject({
      ranking_version: "v4", preferred_roles: [], extracted_skills: [], majors: [], grad_date: "",
      sponsorship_need: false, sponsorship_status: "not_required", strict_term: false, include_adjacent: false
    });
    expect(screen.getByRole("button", { name: "Explore internships" })).toBeTruthy();
  });

  it("can default new drafts to V4 without upgrading an existing V3 profile", async () => {
    vi.stubEnv("VITE_RANKING_V4", "true");
    const { user, unmount } = await openWorkspace();
    await user.click(screen.getByRole("button", { name: "Edit profile" }));
    expect(screen.getByRole("switch").getAttribute("aria-checked")).toBe("false");
    unmount();

    workspaceApi({ missingProfile: true });
    render(<App accountUserId="account-b" />);
    const toggle = screen.getByRole("switch");
    await waitFor(() => expect(toggle.disabled).toBe(false));
    expect(toggle.getAttribute("aria-checked")).toBe("true");
    await user.type(screen.getByRole("combobox", { name: "Preferred roles" }), "Marine Cartography Intern{enter}");
    expect(screen.getByText(/Matching is uncertain/).textContent).toContain("Marine Cartography Intern");
  });

  it("can explicitly save a return to V3 on an existing profile", async () => {
    const { user, fetchMock } = await openWorkspace({ profile });
    await user.click(screen.getByRole("button", { name: "Edit profile" }));
    await user.click(screen.getByRole("switch"));
    expect(await saveProfile(user, fetchMock)).toMatchObject({
      ranking_version: "v3", preferred_roles: candidate.preferred_roles
    });
  });

  it("loads catalog choices and saves only explicitly expanded scope", async () => {
    const { user, fetchMock } = await openWorkspace({ profile });
    await user.click(screen.getByRole("button", { name: "Edit profile" }));
    await user.click(screen.getByRole("combobox", { name: "Preferred roles" }));
    await user.click(await screen.findByRole("option", { name: goals[0] }));
    const expand = screen.getByLabelText("Include related roles in a separate group");
    const strict = screen.getByLabelText("Only available during the target term");
    expect(expand.checked).toBe(false);
    expect(strict.disabled).toBe(true);
    await user.click(expand);
    await user.type(screen.getByLabelText("Target term"), "Summer 2027");
    await user.click(strict);
    expect(await saveProfile(user, fetchMock)).toMatchObject({
      preferred_roles: [...candidate.preferred_roles, goals[0]], include_adjacent: true,
      strict_term: true, target_term: "Summer 2027"
    });
    expect(fetchMock.mock.calls.some(([url]) => url.endsWith("/catalog"))).toBe(true);
  });

  it("separates direct and related results and explains empty searches", async () => {
    const user = userEvent.setup();
    const coverage = { mode: "targeted", direct: 1, blocked_direct: 0, hidden_direct: 0, adjacent: 1, uncertain: 0, include_adjacent: true };
    const direct = { ...job, scoring_version: "v4", priority_band: "B", priority_score: 66, role_relation: "direct", matched_role: "Software QA Intern" };
    const related = { ...direct, job_id: "job-2", title: "Related role", role_relation: "adjacent" };
    const renderPanel = (results, counts) => <RecommendationPanel dashboardJobView="recommendations"
      selectedRun="run-2" onFilterChange={vi.fn()} recommendations={{ coverage: counts, results }} />;
    const { rerender } = render(renderPanel([related, direct], coverage));
    expect(screen.getByText("Direct match")).toBeTruthy();
    expect(within(screen.getByRole("article")).getByText("Application priority")).toBeTruthy();
    expect(screen.queryByText("Related work")).toBeNull();
    await user.click(screen.getByRole("button", { name: /Related roles/ }));
    expect(screen.getByText("Related work")).toBeTruthy();
    expect(screen.queryByText("Direct match")).toBeNull();
    rerender(renderPanel([], { ...coverage, blocked_direct: 1 }));
    expect(screen.getByText(/All direct roles had an eligibility conflict/)).toBeTruthy();
    rerender(renderPanel([], { ...coverage, direct: 0, include_adjacent: false }));
    expect(screen.getByText(/No direct openings/)).toBeTruthy();
    expect(screen.getByText(/Enable related roles/)).toBeTruthy();
    expect(screen.queryByLabelText("Recommendation filters")).toBeNull();
    rerender(renderPanel([], { ...coverage, mode: "explore" }));
    expect(screen.getByText(/No internships were available/)).toBeTruthy();
    rerender(renderPanel([{ ...direct, role_relation: "explore", matched_role: null }], { ...coverage, mode: "explore" }));
    expect(screen.getByText(/without a target/)).toBeTruthy();
  });
});
