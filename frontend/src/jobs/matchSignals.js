import { displayLabel, titleCase } from "../format";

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
  return uniqueItems([
    ...(job.why_apply ?? []),
    ...(job.reasons ?? [])
  ]).map(cleanSignal);
}

function watchoutEvidence(job) {
  return uniqueItems([
    ...(job.watchouts ?? []),
    ...(job.blocking_issues ?? [])
  ]).map(cleanSignal);
}

function skillSignals(job) {
  return uniqueItems(job.matched_skills ?? []).slice(0, 6).map((skill) => displayLabel(cleanSignal(skill)));
}

function skillGapSignals(job) {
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

  const matchedSkills = skillSignals(job);
  const skillPercent = scorePercent(scores.skill_score);
  const qualificationPercent = scorePercent(scores.qualification_coverage_score);
  const rolePercent = scorePercent(scores.role_score);
  const majorPercent = scorePercent(scores.major_score);
  const locationPercent = scorePercent(scores.location_score);
  const freshnessPercent = scorePercent(scores.freshness_score);
  const internshipPercent = scorePercent(scores.internship_bonus);
  const roleOpen = rolePercent === 100 && !hasEvidence(job, /preferred role/i);
  const locationOpen = locationPercent === 100 && !hasEvidence(job, /location matches/i);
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
      value: roleOpen ? "Open search" : signalStrength(rolePercent),
      detail: roleOpen ? "No preferred job title filter" : "Title compared with preferred roles",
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
      value: locationOpen ? "Any location" : signalStrength(locationPercent),
      detail: locationOpen ? "No location filter applied" : "Compared with location preferences",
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
  scoreExplanation, skillGapSignals, skillSignals, watchoutEvidence
};
