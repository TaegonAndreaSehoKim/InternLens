import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";
import { JobCard } from "./jobs/JobCard";
import { JobDetailModal } from "./jobs/JobDetailModal";
import { ProfilePanel, ProfileQuality } from "./profile/ProfilePanel";
import { AuthDialog } from "./auth/AuthDialog";
import { RecommendationPanel } from "./jobs/RecommendationPanel";
import { ResumeImportReview } from "./profile/ResumeImportReview";
import { scoreExplanation } from "./jobs/matchSignals";
import {
  applyResumeSuggestionToForm, acceptRemainingSuggestions,
  mergeParsedProfileForm, removeResumeSuggestion
} from "./profile/resume";
import { clearStoredState, writeStoredState } from "./uiState";

const baseJob = {
  job_id: "job_1",
  company: "Acme",
  title: "Software Engineering Intern",
  location: "Atlanta",
  fit_level: "strong",
  recommendation: "apply_now",
  reranked_score: 88,
  posting_date: "2026-05-10",
  fetched_at: "2026-05-12T00:00:00Z",
  expires_at: "2026-05-20T00:00:00Z",
  matched_skills: ["Python", "React"],
  skill_gaps: ["AWS"],
  component_scores: {
    skill_score: 0.7,
    qualification_coverage_score: 0.55,
    role_score: 1,
    major_score: 0.8,
    location_score: 1,
    freshness_score: 1,
    internship_bonus: 1
  },
  why_apply: ["preferred role matches software engineering"],
  watchouts: ["AWS is not visible in the profile"],
  application_link: "https://example.com/apply"
};

const noop = () => {};

describe("workspace draft isolation", () => {
  afterEach(() => vi.unstubAllGlobals());

  function mockStorage() {
    const values = new Map();
    vi.stubGlobal("localStorage", {
      getItem: (key) => values.get(key) ?? null,
      setItem: (key, value) => values.set(key, value),
      removeItem: (key) => values.delete(key)
    });
  }

  it("shows an account's draft while a new account starts with an empty profile", () => {
    mockStorage();
    writeStoredState({ form: { resume_text: "Private resume for account A" } }, "account-a");

    const ownHtml = renderToStaticMarkup(<App accountUserId="account-a" />);
    const otherHtml = renderToStaticMarkup(<App accountUserId="account-b" />);

    expect(ownHtml).toContain("Private resume for account A");
    expect(otherHtml).not.toContain("Private resume for account A");
  });

  it("does not restore a cleared draft on a later login", () => {
    mockStorage();
    writeStoredState({ form: { resume_text: "Signed-out resume" } }, "account-a");
    clearStoredState("account-a");

    expect(renderToStaticMarkup(<App accountUserId="account-a" />)).not.toContain("Signed-out resume");
  });
});

describe("main UI components", () => {
  it("renders an in-app email and password login form", () => {
    const html = renderToStaticMarkup(
      <AuthDialog initialMode="signIn" onClose={noop} onAuthenticated={noop} />
    );

    expect(html).toContain("InternLens account");
    expect(html).toContain("Log in");
    expect(html).toContain('type="email"');
    expect(html).toContain('type="password"');
    expect(html).toContain("Create an account");
  });

  it("renders account creation without leaving the page", () => {
    const html = renderToStaticMarkup(
      <AuthDialog initialMode="signUp" onClose={noop} onAuthenticated={noop} />
    );

    expect(html).toContain("Create your account");
    expect(html).toContain("Confirm password");
    expect(html).toContain("Create account");
  });

  it("shows compact recommendation signals by default in the review panel", () => {
    const html = renderToStaticMarkup(
      <RecommendationPanel
        recommendations={{ results: [baseJob] }}
        dashboard={null}
        dashboardJobView="recommendations"
        dashboardJobLists={{}}
        selectedRun="run_1"
        filter="all"
        onFilterChange={noop}
        busy={false}
        onAddSkill={noop}
        onOpenDetails={noop}
        onAction={noop}
      />
    );

    expect(html).toContain("More detail");
    expect(html).toContain("Matched");
    expect(html).toContain("Python, React");
    expect(html).toContain("Check");
    expect(html).toContain("AWS");
    expect(html).toContain("Role");
    expect(html).toContain("Score explanation:");
    expect(html).not.toContain("Less detail");
  });

  it("explains eligibility concerns and the impact of previous feedback", () => {
    const job = {
      ...baseJob, blocking_issues: ["Requires a PhD"], feedback_adjustment: -3,
      feedback_explanations: [{ source_job_id: "earlier", source_job_title: "Prior role", feedback_label: "skipped", adjustment: -3 }]
    };
    const html = renderToStaticMarkup(<JobCard job={job} expanded />);
    expect(html).toContain("Requires a PhD");
    expect(html).toContain("Feedback adjustment -3 points");
    expect(html).toContain("Prior role (skipped)");
  });

  it("shows full recommendation evidence when expanded", () => {
    const html = renderToStaticMarkup(
      <JobCard
        job={baseJob}
        busy={false}
        expanded
        onToggleExpanded={noop}
        onAddSkill={noop}
        onOpenDetails={noop}
        onOpenApplication={noop}
        onAction={noop}
      />
    );

    expect(html).toContain("Less detail");
    expect(html).toContain("Matched skills");
    expect(html).toContain("Skill gaps");
    expect(html).toContain("Freshness");
    expect(html).toContain("Internship signal");
    expect(html).toContain("Highest priority");
  });

  it("can render a compact job card when signals are hidden", () => {
    const html = renderToStaticMarkup(
      <JobCard
        job={baseJob}
        busy={false}
        expanded={false}
        onToggleExpanded={noop}
        onAddSkill={noop}
        onOpenDetails={noop}
        onAction={noop}
      />
    );

    expect(html).toContain("More detail");
    expect(html).toContain("AWS");
    expect(html).not.toContain("Matched skills");
  });

  it("shows profile readiness as a concise summary", () => {
    const quality = {
      isReady: false,
      requiredComplete: 1,
      requiredTotal: 2,
      items: [
        { label: "Target role selected", detail: "Choose at least one role.", complete: true, required: true },
        { label: "Core skills selected", detail: "Add skills.", complete: false, required: true },
        { label: "Industry preference added", detail: "Optional tie-breaker.", complete: false, required: false }
      ]
    };

    const html = renderToStaticMarkup(<ProfileQuality quality={quality} />);

    expect(html).toContain("Matching readiness");
    expect(html).toContain("Core skills selected");
    expect(html).toContain("Optional signals");
  });

  it("renders resume import in profile setup", () => {
    const form = {
      resume_text: "",
      degree_level: "",
      major: "",
      grad_date: "",
      preferred_roles: "",
      preferred_locations: "",
      target_industries: "",
      sponsorship_need: false,
      extracted_skills: "",
      years_of_experience: 0,
      notes: ""
    };
    const quality = {
      isReady: false,
      requiredComplete: 0,
      requiredTotal: 3,
      items: []
    };

    const html = renderToStaticMarkup(
      <ProfilePanel
        form={form}
        setForm={noop}
        profileState="draft"
        quality={quality}
        busy={false}
        status={null}
        onSubmit={noop}
        isEditing={true}
        onEditProfile={noop}
        onResumeUpload={noop}
        resumeImport={null}
        onResumeAcceptAll={noop}
        onResumeAcceptSuggestion={noop}
        onResumeSkipSuggestion={noop}
        onResumeDismiss={noop}
      />
    );

    expect(html).toContain("Import resume");
    expect(html).toContain("Choose resume");
    expect(html).toContain(".pdf,.docx,.txt,.md");
  });

  it("collapses a saved profile into a compact summary", () => {
    const form = {
      resume_text: "",
      degree_level: "Master's",
      major: "Computer Science, Economics",
      grad_date: "2027-12",
      preferred_roles: "Software Engineering Intern, Data Science Intern",
      preferred_locations: "United States, Remote",
      target_industries: "",
      sponsorship_need: false,
      extracted_skills: "Python, SQL, AWS, React",
      years_of_experience: 1,
      notes: ""
    };
    const quality = {
      isReady: true,
      requiredComplete: 3,
      requiredTotal: 3,
      items: []
    };

    const html = renderToStaticMarkup(
      <ProfilePanel
        form={form}
        setForm={noop}
        profileState="saved"
        quality={quality}
        busy={false}
        status={null}
        onSubmit={noop}
        isEditing={false}
        onEditProfile={noop}
        onResumeUpload={noop}
        resumeImport={null}
        onResumeAcceptAll={noop}
        onResumeAcceptSuggestion={noop}
        onResumeSkipSuggestion={noop}
        onResumeDismiss={noop}
      />
    );

    expect(html).toContain("Saved candidate");
    expect(html).toContain("Edit profile");
    expect(html).toContain("Import resume");
    expect(html).toContain("4 selected");
    expect(html).not.toContain("Search major");
    expect(html).not.toContain("Additional background");
  });

  it("merges parsed resume fields into current profile form", () => {
    const merged = mergeParsedProfileForm(
      {
        resume_text: "",
        degree_level: "",
        major: "Computer Science",
        grad_date: "",
        preferred_roles: "Software Engineering Intern",
        preferred_locations: "",
        target_industries: "",
        sponsorship_need: false,
        extracted_skills: "Python",
        years_of_experience: 0,
        notes: ""
      },
      {
        resume_text: "Imported resume text",
        degree_level: "Master's",
        majors: ["data science"],
        grad_date: "2027-05",
        preferred_roles: ["Data Science Intern"],
        preferred_locations: ["Remote"],
        target_industries: ["AI"],
        sponsorship_need: true,
        extracted_skills: ["Python", "SQL"],
        years_of_experience: 2,
        notes: "Imported from resume."
      }
    );

    expect(merged.major).toContain("Computer Science");
    expect(merged.major).toContain("data science");
    expect(merged.preferred_roles).toContain("Software Engineering Intern");
    expect(merged.preferred_roles).toContain("Data Science Intern");
    expect(merged.extracted_skills).toContain("Python");
    expect(merged.extracted_skills).toContain("SQL");
    expect(merged.sponsorship_need).toBe(true);
    expect(merged.years_of_experience).toBe(2);
    expect(merged.resume_text).toBe("");
    expect(merged.notes).toBe("");
  });

  it("renders reviewable resume suggestions with confidence and evidence", () => {
    const resumeImport = {
      suggestions: {
        extracted_skills: [
          {
            field: "extracted_skills",
            value: "Python",
            confidence: "high",
            evidence: ["Skills: Python, SQL, AWS"]
          }
        ],
        education: [
          {
            field: "grad_date",
            value: "2027-05",
            confidence: "high",
            evidence: ["Education: Bachelor of Science, expected graduation May 2027"]
          }
        ]
      }
    };

    const html = renderToStaticMarkup(
      <ResumeImportReview
        resumeImport={resumeImport}
        onAcceptAll={noop}
        onAcceptSuggestion={noop}
        onSkipSuggestion={noop}
        onDismiss={noop}
      />
    );

    expect(html).toContain("Review imported suggestions");
    expect(html).toContain("Accept all");
    expect(html).toContain("Skip");
    expect(html).toContain("Python");
    expect(html).toContain("High confidence from Skills section");
    expect(html).toContain("Skills: Python, SQL, AWS");
  });

  it("applies individual resume suggestions without replacing existing fields", () => {
    const updated = applyResumeSuggestionToForm(
      {
        resume_text: "",
        degree_level: "",
        major: "Computer Science",
        grad_date: "",
        preferred_roles: "",
        preferred_locations: "",
        target_industries: "",
        sponsorship_need: false,
        extracted_skills: "Python",
        years_of_experience: 1,
        notes: ""
      },
      { field: "extracted_skills", value: "SQL" }
    );

    expect(updated.extracted_skills).toBe("Python, SQL");
    expect(updated.major).toBe("Computer Science");
  });

  it("preserves manual context and skips dismissed suggestions when accepting the rest", () => {
    const skipped = { field: "extracted_skills", value: "Java" };
    const review = {
      parsed_profile: { extracted_skills: ["Java", "SQL"] },
      suggestions: { extracted_skills: [skipped, { field: "extracted_skills", value: "SQL" }] }
    };
    const remaining = removeResumeSuggestion(review, "extracted_skills", skipped);
    const form = { resume_text: "My own background.", extracted_skills: "Python" };
    expect(acceptRemainingSuggestions(form, remaining)).toEqual({ ...form, extracted_skills: "Python, SQL" });
  });

  it("removes accepted or skipped resume suggestions from the review list", () => {
    const suggestion = {
      field: "extracted_skills",
      value: "Python",
      confidence: "high",
      evidence: ["Skills: Python, SQL"]
    };
    const updated = removeResumeSuggestion(
      {
        suggestions: {
          extracted_skills: [
            suggestion,
            { field: "extracted_skills", value: "SQL", confidence: "high", evidence: ["Skills: Python, SQL"] }
          ]
        }
      },
      "extracted_skills",
      suggestion
    );

    expect(updated.suggestions.extracted_skills).toHaveLength(1);
    expect(updated.suggestions.extracted_skills[0].value).toBe("SQL");
  });

  it("renders match context in the job detail modal", () => {
    const detail = {
      ...baseJob,
      description: "Full posting text with more detail.",
      short_description: "Short summary.",
      min_qualifications: "",
      preferred_qualifications: "React experience preferred.",
      possible_requirements: ["Currently enrolled"],
      possible_blockers: ["Sponsorship unclear"],
      internship_signals: ["Intern title"],
      source: "lever",
      source_url: "https://example.com/source",
      application_link: "https://example.com/apply",
      freshness_days: 7
    };

    const html = renderToStaticMarkup(
      <JobDetailModal detail={detail} summaryJob={baseJob} status={{ loading: false, error: "" }} onClose={noop} />
    );

    expect(html).toContain("Job details");
    expect(html).toContain("Posting summary");
    expect(html).toContain("Application decision");
    expect(html).toContain("Why it fits");
    expect(html).toContain("What to check");
    expect(html).toContain("Full posting text");
  });

  it("builds a plain-language score explanation from match signals", () => {
    expect(scoreExplanation(baseJob)).toContain("matched Python, React");
    expect(scoreExplanation(baseJob)).toContain("missing or unclear AWS");
    const openSearch = scoreExplanation({ component_scores: { role_score: 1, internship_bonus: 1 } });
    expect(openSearch).toContain("strong internship signal");
    expect(openSearch).not.toContain("signal signal");
    expect(openSearch).not.toContain("role");
  });

  it("keeps skill-gap add actions wired on cards", () => {
    const onAddSkill = vi.fn();
    const html = renderToStaticMarkup(
      <JobCard
        job={baseJob}
        busy={false}
        expanded
        onToggleExpanded={noop}
        onAddSkill={onAddSkill}
        onOpenDetails={noop}
        onOpenApplication={noop}
        onAction={noop}
      />
    );

    expect(html).toContain("title=\"Add AWS to profile skills\"");
    expect(html).toContain("Highest priority");
    expect(html).toContain(">Add</span>");
  });

  it("prompts for a follow-up after opening an application link", () => {
    const html = renderToStaticMarkup(
      <JobCard
        job={baseJob}
        busy={false}
        expanded={false}
        applicationOpened
        onToggleExpanded={noop}
        onAddSkill={noop}
        onOpenDetails={noop}
        onOpenApplication={noop}
        onAction={noop}
      />
    );

    expect(html).toContain("Application opened");
    expect(html).toContain("Save for later");
    expect(html).toContain("Mark applied");
  });
});
