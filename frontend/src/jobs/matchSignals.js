import { displayLabel, titleCase } from "../format";
import { hasPriorityModel } from "../recommendationHelpers";

const MATCH_COMPONENTS = [
  ["role_score", "Target role"],
  ["required_skill_score", "Required skills"],
  ["experience_score", "Experience"],
  ["preferred_skill_score", "Preferred skills"],
  ["major_score", "Major"],
  ["industry_score", "Industry"]
];

function eligibilityLabel(value) {
  if (!value) {
    return null;
  }
  return titleCase(value);
}

function sentenceCase(value = "") {
  const text = String(value).trim();
  return text ? text.charAt(0).toUpperCase() + text.slice(1) : "";
}

function cleanSignal(value = "") {
  return sentenceCase(String(value).replace(/[_-]/g, " ").replace(/\s+/g, " "));
}

function uniqueItems(items = []) {
  return [...new Set(items.map((item) => String(item).trim()).filter(Boolean))];
}

function scoreExplanation(job, breakdown = matchBreakdown(job)) {
  if (hasPriorityModel(job)) {
    return job.reasons?.[0] || job.why_apply?.[0] || job.summary || "";
  }
  const skills = skillSignals(job);
  const gaps = skillGapSignals(job);
  const strongSignals = breakdown
    .filter((item) => item.value === "Strong")
    .map((item) => item.label.toLowerCase().replace(/ signal$/, ""));
  const weakSignals = breakdown
    .filter((item) => typeof item.percent === "number" && item.percent < 35)
    .map((item) => item.label.toLowerCase().replace(/ signal$/, ""));

  if (skills.length === 0 && gaps.length === 0 && strongSignals.length === 0 && weakSignals.length === 0) {
    return "The score is based on the visible posting text and the saved profile signals.";
  }

  const parts = [];
  if (skills.length > 0) {
    parts.push(`matched ${skills.slice(0, 3).join(", ")}`);
  }
  if (strongSignals.length > 0) {
    parts.push(`strong ${strongSignals.slice(0, 2).join(" and ")} ${strongSignals.length === 1 ? "signal" : "signals"}`);
  }
  if (gaps.length > 0) {
    parts.push(`missing or unclear ${gaps.slice(0, 3).join(", ")}`);
  } else if (weakSignals.length > 0) {
    parts.push(`weaker ${weakSignals.slice(0, 2).join(" and ")} ${weakSignals.length === 1 ? "signal" : "signals"}`);
  }

  return `Score explanation: ${parts.join(" · ")}.`;
}

function compactScoreSignals(breakdown) {
  return breakdown
    .filter((item) => typeof item.percent === "number")
    .sort((a, b) => (b.percent ?? 0) - (a.percent ?? 0))
    .slice(0, 3);
}

function positiveEvidence(job) {
  const positives = uniqueItems([
    ...(job.why_apply ?? []),
    ...(job.reasons ?? [])
  ]);
  return hasPriorityModel(job) ? positives : positives.map(cleanSignal);
}

function watchoutEvidence(job) {
  const issues = uniqueItems([
    ...(job.blocking_issues ?? []),
    ...(job.verification_issues ?? []),
    ...(job.watchouts ?? [])
  ]);
  return hasPriorityModel(job) ? issues : issues.map(cleanSignal);
}

function skillLabels(values) {
  return uniqueItems(values ?? []).map(displayLabel);
}

function skillSignals(job) {
  if (hasPriorityModel(job)) {
    return skillLabels([...(job.required_matches ?? []), ...(job.preferred_matches ?? []), ...(job.matched_skills ?? [])]);
  }
  return uniqueItems(job.matched_skills ?? []).slice(0, 6).map((skill) => displayLabel(cleanSignal(skill)));
}

function skillGapSignals(job) {
  if (hasPriorityModel(job)) {
    return skillLabels([...(job.required_gaps ?? []), ...(job.preferred_gaps ?? []), ...(job.skill_gaps ?? [])]);
  }
  return uniqueItems(job.skill_gaps ?? []).slice(0, 6).map((skill) => displayLabel(cleanSignal(skill)));
}

function prioritizedSkillGaps(job) {
  return skillGapSignals(job).map((skill, index) => ({
    skill,
    priorityLabel: index === 0 ? "Highest priority" : `Priority ${index + 1}`
  }));
}

function hasEvidence(job, pattern) {
  return [
    ...(job.why_apply ?? []),
    ...(job.reasons ?? [])
  ].some((item) => pattern.test(String(item)));
}

function scorePercent(value) {
  if (typeof value !== "number" || Number.isNaN(value)) {
    return null;
  }
  const percent = value <= 1 ? value * 100 : value;
  return Math.round(Math.max(0, Math.min(percent, 100)));
}

function signalStrength(percent) {
  if (percent === null) {
    return "No data";
  }
  if (percent >= 75) {
    return "Strong";
  }
  if (percent >= 35) {
    return "Partial";
  }
  if (percent > 0) {
    return "Light";
  }
  return "No signal";
}

function componentDetail(label, percent, fallback) {
  if (percent === null) {
    return fallback;
  }
  if (percent >= 75) {
    return `${label} is a strong contributor`;
  }
  if (percent >= 35) {
    return `${label} is a partial contributor`;
  }
  if (percent > 0) {
    return `${label} is a light contributor`;
  }
  return fallback;
}

function matchBreakdown(job) {
  const scores = job.component_scores;
  if (!scores) {
    return [];
  }

  if (hasPriorityModel(job)) {
    // Sparse inputs are unassessed. A measured zero is a different result.
    return MATCH_COMPONENTS.filter(([key]) => Number.isFinite(scores[key])).map(([key, label]) => {
      const percent = Math.round(scores[key] * 100);
      return { label, value: `${percent}%`, percent };
    });
  }

  const matchedSkills = skillSignals(job);
  const skillPercent = scorePercent(scores.skill_score);
  const qualificationPercent = scorePercent(scores.qualification_coverage_score);
  const rolePercent = scorePercent(scores.role_score);
  const majorPercent = scorePercent(scores.major_score);
  const locationPercent = scorePercent(scores.location_score);
  const freshnessPercent = scorePercent(scores.freshness_score);
  const internshipPercent = scorePercent(scores.internship_bonus);
  // Legacy reasons were capped at three. A missing reason cannot establish
  // whether a preference was open or matched.
  const roleUnspecified = rolePercent === 100 && !hasEvidence(job, /preferred role/i);
  const locationUnspecified = locationPercent === 100 && !hasEvidence(job, /location matches/i);
  const majorOpen = majorPercent === 50 && !hasEvidence(job, /major aligns/i);
  const qualificationNeutral = qualificationPercent === 50 && matchedSkills.length === 0 && skillGapSignals(job).length === 0;

  return [
    {
      label: "Skills",
      value: signalStrength(skillPercent),
      detail: matchedSkills.length > 0 ? matchedSkills.slice(0, 3).join(", ") : "No matched skills surfaced",
      percent: skillPercent
    },
    {
      label: "Qualification coverage",
      value: qualificationNeutral ? "Sparse posting" : signalStrength(qualificationPercent),
      detail: qualificationNeutral ? "No structured qualification text found" : componentDetail("Qualification coverage", qualificationPercent, "No qualification coverage"),
      percent: qualificationPercent
    },
    {
      label: "Role",
      value: roleUnspecified ? "Unspecified" : signalStrength(rolePercent),
      detail: roleUnspecified ? "Role preference unavailable in this run" : "Title compared with preferred roles",
      percent: rolePercent
    },
    {
      label: "Major",
      value: majorOpen ? "Open major" : signalStrength(majorPercent),
      detail: majorOpen ? "No specific major signal required" : hasEvidence(job, /major aligns/i) ? "Posting mentions related field signals" : "No clear major signal",
      percent: majorPercent
    },
    {
      label: "Location",
      value: locationUnspecified ? "Unspecified" : signalStrength(locationPercent),
      detail: locationUnspecified ? "Location preference unavailable in this run" : "Compared with location preferences",
      percent: locationPercent
    },
    {
      label: "Freshness",
      value: signalStrength(freshnessPercent),
      detail: componentDetail("Freshness", freshnessPercent, "Posting date is missing or stale"),
      percent: freshnessPercent
    },
    {
      label: "Internship signal",
      value: signalStrength(internshipPercent),
      detail: internshipPercent >= 75 ? "Explicit internship wording found" : internshipPercent > 0 ? "Internship wording found in description" : "No internship signal found",
      percent: internshipPercent
    }
  ];
}

export {
  compactScoreSignals, eligibilityLabel, matchBreakdown, positiveEvidence, prioritizedSkillGaps,
  scoreExplanation, skillGapSignals, skillLabels, skillSignals, watchoutEvidence
};
