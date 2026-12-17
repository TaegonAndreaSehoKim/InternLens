// @vitest-environment jsdom

import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { JobCard } from "./JobCard";
import { RecommendationPanel } from "./RecommendationPanel";
import { JobDetailModal } from "./JobDetailModal";
import { storedJobStateToRecommendation } from "./jobState";
import { matchBreakdown } from "./matchSignals";
import { displayScore, sortJobs } from "../recommendationHelpers";

const job = {
  scoring_version: "v2",
  job_id: "compiler", company: "Example", title: "Compiler Intern", location: "Atlanta, GA",
  score: 69.92, reranked_score: 81.32, priority_score: 69, priority_band: "B",
  recommendation: "apply_later", fit_level: "moderate", confidence: "medium",
  eligibility_status: "needs_verification", verification_issues: ["Check graduation month"],
  blocking_issues: [], location_status: "matched", feedback_adjustment: 2.08, evidence_coverage: 0.6,
  priority_ceiling: 69, priority_factors: { location: 3, verification: -4, confidence: -2, feedback: 2.08 },
  priority_limit_reasons: ["Check outstanding eligibility requirements."],
  application_deadline: "2027-02-17T23:30:00Z",
  reasons: ["Relevant project work", "Experience with testing", "Matches degree field"],
  component_scores: { required_skill_score: 0.5, preferred_skill_score: 0, experience_score: 0.8 },
  required_matches: ["Python"], preferred_matches: [], required_gaps: ["C++"], preferred_gaps: ["Rust"],
  experience_matches: ["Open-source compiler project"]
};

afterEach(cleanup);

describe("Application priority and match evidence", () => {
  it("shows v3 role, project and alternative-skill evidence without exposing project text", () => {
    const result = {
      ...job, scoring_version: "v3", role_family: "software_engineering", semantic_similarity: 0.58,
      project_evidence: [{ title: "Parser", text: "private details", skills: ["python", "sql"], strength: 0.75 }],
      required_skill_groups: [["python", "java"], ["go", "ruby"]]
    };
    expect(displayScore(result)).toBe(70);
    render(<JobCard job={result} expanded />);
    expect(screen.getByText("Software Engineering")).toBeTruthy();
    expect(screen.getByText("Local role similarity")).toBeTruthy();
    expect(screen.getByText("58%")).toBeTruthy();
    expect(screen.getByText("Parser")).toBeTruthy();
    expect(screen.getByText("75% strength")).toBeTruthy();
    expect(screen.queryByText("private details")).toBeNull();
    expect(screen.getByText("Python or Java").parentElement.textContent).toContain("Matched");
    expect(screen.getByText("Go or Ruby").parentElement.textContent).toContain("Check");
    expect(screen.queryByText("Add Java")).toBeNull();
  });

  it("separates raw match, priority, certainty and eligibility on a collapsed card", () => {
    render(<JobCard job={job} />);
    expect(screen.getByRole("img", { name: "Match score 70 out of 100" })).toBeTruthy();
    expect(screen.getByText("Application priority")).toBeTruthy();
    expect(screen.getByText("B")).toBeTruthy();
    expect(screen.getByText("69/100")).toBeTruthy();
    expect(screen.getByText("Medium")).toBeTruthy();
    expect(screen.getByText("Needs verification")).toBeTruthy();
    expect(screen.getByText("Check graduation month")).toBeTruthy();
    expect(screen.getByText("Matches preference")).toBeTruthy();
    expect(screen.getByText(/Feb 17, 2027.*UTC/)).toBeTruthy();
    expect(screen.queryByText("Any location")).toBeNull();
    expect(displayScore({ ...job, score: null })).toBeNull();
    expect(displayScore({ ...job, score: 0 })).toBe(0);
  });

  it("shows only scored components and preserves a known zero", () => {
    expect(matchBreakdown(job).map(({ label, percent }) => [label, percent])).toEqual([
      ["Required skills", 50], ["Experience", 80], ["Preferred skills", 0]
    ]);
    render(<JobCard job={{ ...job, component_scores: {}, location_status: "unknown" }} expanded />);
    expect(screen.getByText("Component scores are unavailable for this result.")).toBeTruthy();
    expect(screen.getByText("Check outstanding eligibility requirements.")).toBeTruthy();
    expect(screen.queryByText("Strong")).toBeNull();
    expect(screen.getByText("Unknown")).toBeTruthy();
  });

  it("explains a zero caused by missing evidence without claiming missing skills", () => {
    render(<JobCard job={{ scoring_version: "v2", score: 0, evidence_coverage: 0 }} expanded />);
    expect(screen.getByText(/No match criteria could be assessed/)).toBeTruthy();
    expect(screen.queryByText(/receive half their weight/)).toBeNull();
    expect(screen.queryByText("Required skills to check")).toBeNull();
    expect(screen.queryByText(/Score explanation/)).toBeNull();
  });

  it("retains score context and skill actions when a saved snapshot is expanded", async () => {
    const user = userEvent.setup();
    const addSkill = vi.fn();
    const saved = storedJobStateToRecommendation({ job_snapshot: job, job_id: job.job_id, state: "saved" });
    render(<JobCard job={saved} expanded onAddSkill={addSkill} />);
    expect(screen.getByText("69.92/100")).toBeTruthy();
    expect(screen.getByText("Priority adjustment +2.08 points")).toBeTruthy();
    expect(screen.getByText("Priority cap 69/100")).toBeTruthy();
    expect(screen.getByText("Location +3")).toBeTruthy();
    expect(screen.getByText("Verification -4")).toBeTruthy();
    expect(screen.getByText(/60% of the match weight.*receive half their weight/)).toBeTruthy();
    expect(screen.getByText("Open-source compiler project")).toBeTruthy();
    const required = within(screen.getByText("Required skills to check").parentElement);
    const preferred = within(screen.getByText("Preferred skills to check").parentElement);
    expect(preferred.getByRole("button", { name: "Add Rust to profile skills" })).toBeTruthy();
    await user.click(required.getByRole("button", { name: "Add C++ to profile skills" }));
    expect(addSkill).toHaveBeenCalledWith("C++");
  });

  it("uses the shortlist assessment in the detail dialog even when posting metadata differs", () => {
    const blocked = { ...job, eligibility_status: "blocked", blocking_issues: ["Requires doctoral enrollment"],
      recommendation: "skip", priority_band: "D", priority_score: 0, location_status: "mismatch" };
    render(<JobDetailModal detail={{ title: job.title }} summaryJob={blocked} status={{}} />);
    const dialog = within(screen.getByRole("dialog"));
    expect(dialog.getByText("0/100")).toBeTruthy();
    expect(dialog.getByText("Blocked")).toBeTruthy();
    expect(dialog.getByText("Requires doctoral enrollment")).toBeTruthy();
    expect(dialog.getByText("Outside preference")).toBeTruthy();
    expect(dialog.getByText("Check graduation month")).toBeTruthy();
  });

  it("sorts by the requested unrounded value with blocked roles last", async () => {
    const user = userEvent.setup();
    const blocked = { ...job, job_id: "blocked", title: "Blocked role", score: 95,
      priority_score: 0, eligibility_status: "blocked", recommendation: "skip" };
    const similar = { ...job, job_id: "similar", title: "Similar role", score: 70.1, priority_score: 65 };
    const results = [job, similar, blocked];
    render(<RecommendationPanel recommendations={{ results }} dashboardJobView="recommendations" />);
    const titles = () => screen.getAllByRole("heading", { level: 3 }).map((item) => item.textContent);
    const sort = screen.getByRole("combobox", { name: "Sort" });
    await user.selectOptions(sort, "score");
    expect(titles()).toEqual([similar.title, job.title, blocked.title]);
    await user.selectOptions(sort, "priority");
    expect(titles()).toEqual([job.title, similar.title, blocked.title]);
    expect(sortJobs([blocked, similar], "recommended")).toEqual([blocked, similar]);
  });

  it("avoids inferring location preferences from truncated legacy explanations", () => {
    const legacy = { job_id: "old", component_scores: { location_score: 1 }, score: 64, reranked_score: 69 };
    expect(displayScore(legacy)).toBe(69);
    expect(matchBreakdown(legacy).find(({ label }) => label === "Location").value).toBe("Unspecified");
    render(<RecommendationPanel recommendations={{ results: [legacy] }} dashboardJobView="recommendations" />);
    expect(screen.queryByText("Application priority")).toBeNull();
    expect(screen.queryByText("Highest priority")).toBeNull();
  });
});
