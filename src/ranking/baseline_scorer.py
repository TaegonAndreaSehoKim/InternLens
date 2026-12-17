from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache
from typing import Any, Dict, List, Optional, Tuple

from src.preprocessing.internship_signals import INTERNSHIP_LABEL, INTERNSHIP_OFFER
from src.preprocessing.job_requirements import is_phd_degree, requires_phd, separate_preferences, sponsorship_is_unavailable
from src.ranking.eligibility import application_deadline, assess_eligibility
from src.ranking.evidence import (
    Interests, Skills, duties_text, experience_match, industry_match, interests, job_skills,
)
from src.ranking.location import location_status
from src.ranking.priority import REVIEW_CEILING, priority
from src.ranking.role_catalog import CATALOG_VERSION
from src.ranking.role_match import match_roles
from src.ranking.semantics import DIRECT_ROLE_THRESHOLD, align
from src.ranking.signals import extract_skills, extract_skills_v4
from src.ranking.signals import canonical_skill, normalize_words

WEAK_TECHNICAL_TITLE_KEYWORDS = [
    "infrastructure",
    "platform",
    "systems",
    "machine learning",
    "ml",
    "ai",
]

STRONG_TECHNICAL_TITLE_FALLBACK_KEYWORDS = [
    "data",
    "analytics",
    "analytic",
    "analyst",
    "engineer",
    "engineering",
    "developer",
    "software",
    "scientist",
    "research",
    "researcher",
    "security",
    "network",
    "automation",
]

NON_TECHNICAL_TITLE_FALLBACK_KEYWORDS = [
    "marketing",
    "people",
    "hr",
    "human resources",
    "sales",
    "revenue",
    "operations",
    "enablement",
    "audit",
    "legal",
    "tax",
    "finance",
    "account executive",
    "partnerships",
    "events",
    "brand",
    "product manager",
    "program manager",
    "customer success",
    "recruiter",
    "talent",
]

NON_CORE_BUSINESS_INTERNSHIP_KEYWORDS = [
    "business analyst",
    "content marketing",
    "digital marketing",
    "email marketing",
    "graphic design",
    "marketing",
    "revenue operations",
    "sales operations",
    "marketing operations",
    "people operations",
    "hr operations",
    "human resources",
    "communications",
    "social media",
    "product manager",
    "product management",
    "customer success",
    "recruiter",
    "talent",
    "finance",
    "tax",
    "legal",
    "audit",
    "partnerships",
    "brand",
    "events",
]

CORE_TECHNICAL_TITLE_OVERRIDE_KEYWORDS = [
    "engineer",
    "engineering",
    "developer",
    "software",
    "scientist",
    "research",
    "researcher",
    "network",
    "security",
    "infrastructure",
    "platform",
]

BUSINESS_PROFILE_KEYWORDS = [
    "business",
    "marketing",
    "communications",
    "finance",
    "accounting",
    "economics",
    "operations",
    "supply chain",
    "human resources",
    "policy",
    "political science",
    "public policy",
    "law",
    "education",
    "journalism",
    "design",
]

BUSINESS_ROLE_KEYWORDS = BUSINESS_PROFILE_KEYWORDS + NON_CORE_BUSINESS_INTERNSHIP_KEYWORDS
TECHNICAL_ROLE_KEYWORDS = [
    "engineer", "engineering", "developer", "scientist", "machine learning", "ml", "data science",
]
MAJOR_MATCH_KEYWORDS = {
    "computer science": ["computer science", "software", "developer", "backend", "frontend", "full stack",
                         "computer systems", "data science", "machine learning", "data engineer", "data analytics"],
    "software engineering": ["software", "developer", "backend", "frontend", "full stack", "testing", "devops"],
    "computer engineering": ["embedded", "firmware", "hardware", "systems", "electrical", "software", "robotics"],
    "data science": ["data", "analytics", "machine learning", "statistics", "experiment", "sql", "python", "model"],
    "artificial intelligence": ["ai", "machine learning", "deep learning", "llm", "computer vision", "model", "research"],
    "machine learning": ["machine learning", "deep learning", "model", "pytorch", "tensorflow", "ai", "research"],
    "information systems": ["systems", "business analyst", "data", "analytics", "process", "crm", "database"],
    "information technology": ["information technology", "it support", "systems", "network", "cloud", "security", "infrastructure"],
    "cybersecurity": ["security", "threat", "risk", "incident", "compliance", "network", "governance"],
    "electrical engineering": ["electrical", "electronics", "hardware", "circuit", "firmware", "embedded", "power"],
    "mechanical engineering": ["mechanical", "manufacturing", "cad", "thermal", "robotics", "hardware"],
    "civil engineering": ["civil", "construction", "structural", "transportation", "infrastructure"],
    "industrial engineering": ["operations", "process", "manufacturing", "supply chain", "quality", "optimization"],
    "aerospace engineering": ["aerospace", "flight", "avionics", "propulsion", "systems", "manufacturing"],
    "biomedical engineering": ["biomedical", "medical device", "clinical", "biology", "healthcare", "lab"],
    "chemical engineering": ["chemical", "process", "materials", "manufacturing", "energy", "lab"],
    "environmental engineering": ["environmental", "sustainability", "climate", "water", "energy"],
    "mathematics": ["math", "statistics", "quantitative", "modeling", "optimization", "analysis"],
    "statistics": ["statistics", "data", "analytics", "experiment", "forecast", "model", "risk"],
    "physics": ["physics", "research", "simulation", "modeling", "hardware", "quantum"],
    "chemistry": ["chemistry", "lab", "materials", "pharmaceutical", "research"],
    "biology": ["biology", "lab", "clinical", "research", "biotech", "life sciences"],
    "biochemistry": ["biochemistry", "biology", "chemistry", "lab", "biotech", "pharmaceutical"],
    "bioinformatics": ["bioinformatics", "biology", "genomics", "data", "python", "statistics", "research"],
    "neuroscience": ["neuroscience", "research", "clinical", "lab", "psychology", "biology"],
    "public health": ["public health", "clinical", "epidemiology", "healthcare", "policy", "research"],
    "nursing": ["nursing", "clinical", "patient", "healthcare", "medical"],
    "pharmacy": ["pharmacy", "pharmaceutical", "clinical", "drug", "regulatory"],
    "business administration": ["business", "strategy", "operations", "management", "sales", "customer"],
    "marketing": ["marketing", "content", "brand", "growth", "social media", "campaign", "seo"],
    "finance": ["finance", "financial", "investment", "valuation", "risk", "fp&a", "banking"],
    "accounting": ["accounting", "audit", "tax", "financial reporting", "compliance"],
    "economics": ["economics", "economic", "policy", "research", "market", "forecast", "quantitative"],
    "operations management": ["operations", "process", "program", "project", "supply chain", "logistics"],
    "supply chain management": ["supply chain", "logistics", "procurement", "inventory", "manufacturing"],
    "human resources": ["human resources", "people", "talent", "recruiting", "hr", "employee"],
    "psychology": ["psychology", "research", "user research", "people", "behavior", "clinical"],
    "sociology": ["sociology", "research", "policy", "community", "social impact"],
    "political science": ["policy", "government", "public affairs", "political", "regulatory"],
    "public policy": ["policy", "government", "regulatory", "public affairs", "advocacy"],
    "international relations": ["international", "policy", "government", "communications", "partnerships"],
    "law": ["legal", "law", "compliance", "policy", "contract", "regulatory"],
    "education": ["education", "curriculum", "instructional", "teaching", "program"],
    "communications": ["communications", "public relations", "media", "writing", "content"],
    "journalism": ["journalism", "editorial", "media", "writing", "content"],
    "english": ["writing", "editing", "content", "communications", "editorial"],
    "graphic design": ["graphic design", "visual design", "brand", "creative", "illustration"],
    "product design": ["product design", "ux", "ui", "prototype", "figma", "design"],
    "ux design": ["ux", "user research", "design", "prototype", "usability", "figma"],
    "architecture": ["architecture", "design", "construction", "urban", "planning"],
    "urban planning": ["urban", "planning", "policy", "transportation", "community"],
    "environmental science": ["environmental", "sustainability", "climate", "research", "energy"],
    "sustainability": ["sustainability", "climate", "esg", "environmental", "energy"],
}


def _title_supports_fallback_skill_matching(title: str) -> bool:
    """
    Use title/description fallback skills only for roles that look technical,
    data-oriented, research-oriented, or engineering-oriented.

    Negative business/people/marketing signals should usually override weak
    AI-flavored wording such as "AI Innovation".
    """
    normalized_title = normalize_words(title)

    if _contains_keyword(normalized_title, STRONG_TECHNICAL_TITLE_FALLBACK_KEYWORDS):
        return True
    if _contains_keyword(normalized_title, NON_TECHNICAL_TITLE_FALLBACK_KEYWORDS):
        return False
    return _contains_keyword(normalized_title, WEAK_TECHNICAL_TITLE_KEYWORDS)


def _contains_keyword(text: str, keywords: List[str]) -> bool:
    return any(f" {keyword} " in text for keyword in keywords)


def _profile_supports_non_core_business(profile: Dict[str, Any]) -> bool:
    profile_context = normalize_words(" ".join([
        *_profile_majors(profile),
        *profile.get("preferred_roles", []),
    ]))
    return _contains_keyword(profile_context, BUSINESS_PROFILE_KEYWORDS)


def _is_unrelated_technical_role(profile: Dict[str, Any], job: Dict[str, Any]) -> bool:
    """Avoid recommending engineers to business-only searches on transferable skills alone."""
    title = normalize_words(job["title"])
    if not _contains_keyword(title, TECHNICAL_ROLE_KEYWORDS):
        return False
    roles = [normalize_words(role) for role in profile.get("preferred_roles", []) if role.strip()]
    if not roles or not all(_contains_keyword(role, BUSINESS_ROLE_KEYWORDS) for role in roles):
        return False
    if any(_contains_keyword(role, TECHNICAL_ROLE_KEYWORDS) for role in roles):
        return False
    majors = _profile_majors(profile)
    if not majors or not all(_contains_keyword(normalize_words(major), BUSINESS_PROFILE_KEYWORDS) for major in majors):
        return False
    # A finance department or a stated marketing qualification is stronger
    # evidence than references to "financial benefits" or "personal growth".
    context = normalize_words(f"{job['title']} {job.get('team', '')} {job['min_qualifications']}")
    return not any(f" {major} " in context for major in majors)


def _looks_like_non_core_business_internship(job: Dict[str, Any], profile: Dict[str, Any] | None = None) -> bool:
    """
    Identify internship titles that look adjacent to business/ops work rather
    than core engineering, research, or platform roles.

    This is intentionally conservative and is used to prevent noisy adjacent
    roles from outranking core engineering, research, or data internships.
    """
    normalized_context = normalize_words(f"{job.get('title', '')} {job.get('team', '')}")

    if " operations research " in normalized_context:
        return False

    has_non_core_signal = _contains_keyword(
        normalized_context, NON_CORE_BUSINESS_INTERNSHIP_KEYWORDS
    ) or " coordinator " in normalized_context
    has_core_technical_override = _contains_keyword(normalized_context, CORE_TECHNICAL_TITLE_OVERRIDE_KEYWORDS)

    if profile is not None and _profile_supports_non_core_business(profile):
        return False

    return has_non_core_signal and not has_core_technical_override

# Strong seniority indicators that should usually block internship recommendations.
SENIORITY_TITLE_PATTERNS = [
    r"\bsenior\b",
    r"\bsr\.?\b",
    r"\bstaff\b",
    r"\blead\b",
    r"\bmanager\b",
    r"\bdirector\b",
    r"\bprincipal\b",
    r"\bhead\b",
    r"\bvp\b",
    r"\bvice president\b",
    r"\bchief\b",
]

# Explicit internship indicators.
INTERNSHIP_TITLE_PATTERNS = [INTERNSHIP_LABEL.pattern]

# We keep description-based internship matching stricter than title matching.
INTERNSHIP_DESCRIPTION_PATTERNS = [
    INTERNSHIP_OFFER.pattern,
    r"\bthis internship\b",
    r"\binternship program\b",
    r"\bsummer internship\b",
    r"\bco[- ]?op program\b",
    r"\bintern class\b",
    r"\bintern cohort\b",
]

# Recommendation ordering should reflect strategy, not only raw fit score.
ACTION_PRIORITY = {
    "Apply Now": 0,
    "Apply Later": 1,
    "Skip": 2,
}

def _has_pattern_match(text: str, patterns: List[str]) -> bool:
    """Return True when any regex pattern matches the given text."""
    lowered = text.lower()
    return any(re.search(pattern, lowered) for pattern in patterns)


def _has_explicit_internship_signal(job: Dict[str, Any]) -> bool:
    """
    Detect explicit internship signals from the title or employment type.

    We intentionally treat title/employment_type as stronger evidence than
    general description text because descriptions may contain noisy boilerplate.
    """
    title = job["title"]
    employment_type = job["employment_type"]

    return _has_pattern_match(title, INTERNSHIP_TITLE_PATTERNS) or _has_pattern_match(
        employment_type, INTERNSHIP_TITLE_PATTERNS
    )


def _has_description_internship_signal(job: Dict[str, Any]) -> bool:
    """
    Detect stronger internship phrases from the description text only.

    This is kept stricter than title matching to reduce false positives in large
    public boards such as Cloudflare or Waymo.
    """
    return _has_pattern_match(job["description"], INTERNSHIP_DESCRIPTION_PATTERNS)

def _has_any_internship_signal(job: Dict[str, Any]) -> bool:
    """
    Return True when the posting has either explicit or strong description-based
    internship signals.
    """
    return _has_explicit_internship_signal(job) or _has_description_internship_signal(job)

def _looks_like_senior_role(job: Dict[str, Any]) -> bool:
    """
    Flag obviously senior titles so they do not crowd out true internship targets.

    If a role is explicitly labeled as an internship, we do not apply the
    seniority blocker even if some unusual wording is present.
    """
    if _has_explicit_internship_signal(job):
        return False

    return _has_pattern_match(job["title"], SENIORITY_TITLE_PATTERNS)

def _profile_majors(profile: Dict[str, Any]) -> List[str]:
    majors = profile.get("majors", [])
    if isinstance(majors, list):
        normalized_majors = [
            canonical_skill(str(major))
            for major in majors
            if str(major).strip()
        ]
        if normalized_majors:
            return normalized_majors

    major = canonical_skill(str(profile.get("major", "")))
    return [major] if major else []


def _compute_major_match(profile: Dict[str, Any], job: Dict[str, Any]) -> Tuple[float, List[str]]:
    majors = [major for major in _profile_majors(profile) if major and major != "other"]
    if not majors:
        return 0.50, []

    keywords = sorted({
        keyword
        for major in majors
        for keyword in MAJOR_MATCH_KEYWORDS.get(major, [])
    })
    if not keywords:
        return 0.0, []

    primary = normalize_words(" ".join(str(job.get(field, "")) for field in (
        "title", "team", "min_qualifications", "preferred_qualifications", "employment_type",
    )))
    description = normalize_words(job.get("description", ""))
    # Boilerplate like "career growth" alone is not a marketing major match.
    if not _contains_keyword(primary, keywords) and not _contains_keyword(description, majors):
        return 0.0, []
    matches = [keyword for keyword in keywords if f" {keyword} " in primary or f" {keyword} " in description]
    if not matches:
        return 0.0, []

    # Major is an important directional signal, but it should not overpower
    # explicit skills and preferred-role alignment.
    return (1.0 if _contains_keyword(primary, majors) else min(0.85, 0.35 + 0.13 * len(matches))), matches


def _parse_datetime(value: str) -> Optional[datetime]:
    normalized = value.strip()
    if not normalized:
        return None

    if normalized.endswith("Z"):
        normalized = f"{normalized[:-1]}+00:00"

    for candidate in (normalized, normalized[:10]):
        try:
            parsed = datetime.fromisoformat(candidate)
        except ValueError:
            continue

        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed

    return None


def _compute_freshness_score(job: Dict[str, Any], *, now: datetime | None = None) -> float:
    """
    Return a small tie-breaker score for newer postings.

    `freshness_days` is the corpus TTL, not the age of the posting. Use the
    posting timestamp and an injectable evaluation time for deterministic tests.
    """
    posted_at = _parse_datetime(str(job.get("posting_date", "")))
    if posted_at is None:
        return 0.50
    current_time = now or datetime.now(timezone.utc)
    if current_time.tzinfo is None:
        current_time = current_time.replace(tzinfo=timezone.utc)
    days_old = max(0, (current_time - posted_at).days)

    if days_old <= 14:
        return 1.0
    if days_old <= 45:
        return 0.75
    if days_old <= 90:
        return 0.45
    if days_old <= 180:
        return 0.20
    return 0.0



# Job match is independent of internship status, posting age, work location
# and prior actions. Only these six components can contribute to it.
FIT_WEIGHTS = {
    "role_score": 30,
    "required_skill_score": 25,
    "experience_score": 20,
    "preferred_skill_score": 10,
    "major_score": 10,
    "industry_score": 5,
}


def _fit(values: dict[str, float | None]) -> tuple[float, float]:
    """Shrink unknown dimensions toward the midpoint without reallocating their weight."""
    observed = sum(w for k, w in FIT_WEIGHTS.items() if values[k] is not None)
    if not observed:
        return 0.0, 0.0
    points = sum(w * values[k] for k, w in FIT_WEIGHTS.items() if values[k] is not None)
    return round(points + (100 - observed) * 0.5, 2), observed / 100


def _confidence(coverage: float, required: int, role: float | None, experience: list) -> str:
    # Strength of the evidence is distinct from how well a candidate fits it.
    if coverage >= .60 and required >= 2:
        return "high"
    if required >= 2 or (required and role is not None) or (coverage >= .45 and experience):
        return "medium"
    return "low"


@dataclass(frozen=True)
class PostingEvidence:
    skills: Skills
    duties: str
    requires_phd: bool
    no_sponsorship: bool


@lru_cache(maxsize=1536)
def _posting_evidence(title: str, description: str, minimum: str, preferred: str, sponsorship: str) -> PostingEvidence:
    """Reuse only public text. Edits invalidate the entry even if the posting ID stays the same."""
    job = {"title": title, "description": description, "min_qualifications": minimum,
           "preferred_qualifications": preferred, "sponsorship_info": sponsorship}
    skills = job_skills(job, allow_fallback=_title_supports_fallback_skill_matching(title), extract=extract_skills_v4)
    # A Juris Doctorate is a JD. Preserve any separately stated PhD requirement.
    degree_text = {k: re.sub(r"\bjuris doctorate\b", "JD", v, flags=re.I)
                   for k, v in job.items() if k != "sponsorship_info"}
    return PostingEvidence(skills, duties_text(job, v4=True), requires_phd(degree_text), sponsorship_is_unavailable(job))


def _constraints(profile: dict, job: dict, now: datetime, internship: float, deadline: datetime | None,
                 posting: PostingEvidence | None = None):
    unavailable = posting.no_sponsorship if posting else (
        bool(profile.get("sponsorship_need")) and sponsorship_is_unavailable(job)
    )
    blockers = []
    if unavailable and profile.get("sponsorship_need"):
        blockers.append("Sponsorship is not available for this role")
    if not internship:
        blockers.append("This role does not appear to be an internship")
    if _looks_like_senior_role(job):
        blockers.append("This role appears to be a senior-level position")
    v4 = profile.get("ranking_version") == "v4"
    missing_degree = v4 and profile.get("degree_level", "") in ("", "other")
    phd = posting.requires_phd if posting else requires_phd(job)
    if phd and not missing_degree and not is_phd_degree(profile.get("degree_level", "")):
        blockers.append("This role appears to require a PhD")
    extra, verification = assess_eligibility(
        profile, job, now=now, deadline=deadline, sponsorship_unavailable=unavailable,
    )
    if missing_degree and phd:
        verification.append("Confirm eligibility for the PhD requirement")
    return blockers + extra, verification


def _score(profile: dict, target: Interests, job: dict, now: datetime) -> dict:
    job = separate_preferences(job)
    v4 = profile.get("ranking_version") == "v4"
    extract = extract_skills_v4 if v4 else extract_skills
    posting = _posting_evidence(job["title"], job["description"], job["min_qualifications"],
                                job["preferred_qualifications"], job.get("sponsorship_info") or "") if v4 else None
    evidence = posting.skills if posting else job_skills(
        job, allow_fallback=_title_supports_fallback_skill_matching(job["title"]), extract=extract,
    )
    matches = evidence.matches(target.skills)
    required_matches = sorted(evidence.required & target.skills)
    preferred_matches = sorted(evidence.preferred & target.skills)
    required_gaps = sorted(evidence.mandatory - target.skills)
    preferred_gaps = sorted(evidence.preferred - target.skills)
    gaps = required_gaps + preferred_gaps + sorted((evidence.fallback & evidence.title) - target.skills)

    duties = ""
    if target.roles or target.projects:
        duties = posting.duties if posting else duties_text(job)
    satisfied = evidence.satisfied(target.skills)
    shared = satisfied if evidence.required else len(evidence.fallback & target.skills)
    args = target.roles, job["title"], duties, job["min_qualifications"], shared
    work = match_roles(*args) if v4 else None
    alignment = work.alignment if work else align(*args)
    role, role_reason = alignment.score, alignment.reason
    project_evidence = experience_match(target, alignment, evidence, duties, extract=extract)
    # Missing experience is neutral. Evidence above this floor is earned by
    # the strongest coherent project, independent of resume length.
    experience = .5 + .5 * project_evidence[0]["strength"] if project_evidence else None
    projects = list(dict.fromkeys(s for item in project_evidence for s in item["skills"]))
    industry, sector = industry_match(target, job)
    major, major_matches = _compute_major_match(profile, job)
    required = satisfied / evidence.requirement_count if evidence.requirement_count else None
    preferred = len(preferred_matches) / len(evidence.preferred) if evidence.preferred else None
    values = {
        "role_score": role, "required_skill_score": required, "experience_score": experience,
        "preferred_skill_score": preferred,
        "major_score": major if any(m != "other" for m in _profile_majors(profile)) else None,
        "industry_score": industry,
    }
    match, coverage = _fit(values)
    confidence = _confidence(coverage, evidence.requirement_count, role, project_evidence)
    location = location_status(profile, job)
    freshness = _compute_freshness_score(job, now=now)
    internship = 1.0 if _has_explicit_internship_signal(job) else 0.33 if _has_description_internship_signal(job) else 0.0
    deadline = application_deadline(job)
    blockers, verification = _constraints(profile, job, now, internship, deadline, posting)
    status = "blocked" if blockers else "needs_verification" if verification else "eligible"

    outside = alignment.mismatch or (not work and role != 1 and not alignment.supported_analysis and (
        _looks_like_non_core_business_internship(job, profile) or _is_unrelated_technical_role(profile, job)
    ))
    # A stated role needs independent support. Generic transferable skills
    # alone cannot turn a marketing position into a finance recommendation.
    supporting_project = bool(project_evidence and project_evidence[0]["strength"] >= .4)
    field_match = bool(role or major_matches or supporting_project)
    relevant = not outside and (field_match or (role is None and bool(matches)))
    # Adjacent roles and duty-only evidence can surface for review, but
    # transferable tools alone should not grant immediate priority.
    role_supported = (role is not None and role >= 0.75) or (
        role is None and bool(major_matches or supporting_project) and satisfied >= 2
    )
    strong = role_supported and required is not None and required >= 0.60 and (
        satisfied >= 2 or supporting_project or (role == 1 and bool(major_matches))
    )
    if work:
        # Apply role boundaries before priority, including for transferable
        # skills and broad exploratory searches. Feedback respects the ceiling.
        outside = work.relation in {"unrelated", "uncertain"}
        relevant = not outside and (work.relation != "adjacent" or profile.get("include_adjacent", False))
        strong = bool(strong and work.relation == "direct"
                      and satisfied == evidence.requirement_count)
    decision = priority(
        match, location=location, freshness=freshness, deadline=deadline, now=now,
        verification=verification, confidence=confidence, blocked=bool(blockers),
        relevant=relevant, strong_evidence=strong, require_verified=v4,
    )
    reasons = []
    if work and work.relation == "explore":
        reasons.append("Exploring all roles until you select a target")
    elif outside and not (work and role_reason):
        reasons.append("Role is outside the profile's target fields")
    elif not relevant and not outside:
        reasons.append("Limited evidence of a match to your target work")
    if role_reason:
        reasons.append(role_reason)
    if required_matches:
        reasons.append(f"Matched on key skills in required qualifications: {', '.join(required_matches[:4])}")
    elif evidence.fallback and matches:
        reasons.append(f"Matched on key skills in the title or description: {', '.join(matches[:4])}")
    if projects:
        reasons.append(f"Related project experience: {', '.join(projects[:4])}")
    elif project_evidence:
        reasons.append("Project work aligns with the responsibilities in this posting")
    for group in evidence.alternatives:
        if not group & target.skills:
            reasons.append(f"Check one required alternative: {' or '.join(sorted(group))}")
    if major_matches:
        reasons.append(f"Major aligns with posting signals: {', '.join(major_matches[:3])}")
    if preferred_matches:
        reasons.append(f"Preferred skills matched: {', '.join(preferred_matches[:4])}")
    if sector:
        reasons.append(f"Industry signal: {sector}")
    if location == "matched":
        reasons.append("Location matches a preferred target")
    if internship == 1:
        reasons.append("Posting explicitly identifies this as an internship")

    skill, qualification = evidence.coverage(target.skills)
    components = {k: round(v, 4) for k, v in values.items() if v is not None}
    # Legacy diagnostics remain available to existing clients. The fit
    # formula never uses these a second time.
    components.update(
        skill_score=round(skill, 4), qualification_coverage_score=round(qualification, 4),
        freshness_score=freshness, internship_bonus=internship,
        location_score=float(location == "matched"),
    )
    metadata = {k: job.get(k) for k in (
        "job_id", "company", "title", "location", "source", "source_site", "source_job_id",
        "source_url", "application_url", "remote_status", "team", "employment_type",
        "posting_date", "fetched_at", "expires_at", "freshness_days",
    )}
    return {
        **metadata, **decision, "scoring_version": "v4" if v4 else "v3", "score": match,
        **({"role_relation": work.relation, "matched_role": work.matched_role,
            "role_id": work.role_id, "catalog_version": CATALOG_VERSION} if work else {}),
        "role_family": alignment.family, "semantic_similarity": alignment.similarity,
        "project_evidence": project_evidence,
        "required_skill_groups": [sorted(group) for group in evidence.alternatives],
        "confidence": confidence, "evidence_coverage": coverage,
        "eligibility_status": status, "verification_issues": verification, "blocking_issues": blockers,
        "matched_skills": matches, "skill_gaps": gaps[:4],
        "required_matches": required_matches, "required_gaps": required_gaps,
        "preferred_matches": preferred_matches, "preferred_gaps": preferred_gaps,
        "experience_matches": projects, "location_status": location,
        "component_scores": components, "reasons": reasons,
    }


def _utc(now: datetime | None) -> datetime:
    now = now or datetime.now(timezone.utc)
    return now.astimezone(timezone.utc) if now.tzinfo else now.replace(tzinfo=timezone.utc)


def score_job(profile: dict, job: dict, *, now: datetime | None = None) -> dict:
    return _score(profile, interests(profile), job, _utc(now))


def _blocking_sort_bucket(job: Dict[str, Any]) -> int:
    """
    Group blocked jobs into more useful buckets for display order.

    Bucket order:
    0 = no blockers
    1 = internship-like roles blocked only by degree timing / PhD constraints
    2 = roles blocked because they are not internships
    3 = roles blocked because they are senior-level
    4 = all other blocked roles
    """
    blockers = job["blocking_issues"]

    if not blockers:
        return 0

    blocker_text = " | ".join(blockers).lower()

    has_non_intern = "does not appear to be an internship" in blocker_text
    has_senior = "senior-level position" in blocker_text
    has_phd = "require a phd" in blocker_text
    has_grad_timing = "graduation timing may not match this role" in blocker_text

    if (has_phd or has_grad_timing) and not has_non_intern and not has_senior:
        return 1

    if has_non_intern and not has_senior:
        return 2

    if has_senior:
        return 3

    return 4



def ranking_sort_key(job: dict) -> tuple:
    scores = job.get("component_scores", {})
    priority_score = job.get("priority_score")
    direct_role = scores.get("role_score", 0) >= DIRECT_ROLE_THRESHOLD
    return (
        ACTION_PRIORITY.get(job["action_label"], 99),
        int(job.get("role_relation") == "adjacent"),
        _blocking_sort_bucket(job),
        len(job["blocking_issues"]),
        # Historical rows have neither a priority nor a version.
        -scores.get("internship_bonus", 0) if priority_score is None else 0,
        -priority_score if priority_score is not None else -job.get("reranked_score", job["score"]),
        # Capped review items tie at 69 even when one matches a specific
        # career goal and the other only shares tools. Keep direct work first.
        0 if priority_score == REVIEW_CEILING and direct_role else 1,
        -job["score"], -scores.get("freshness_score", 0),
        job["title"], job.get("job_id", ""),
    )


def rank_jobs(profile: dict, jobs: list[dict], *, now: datetime | None = None) -> list[dict]:
    evaluation_time, target = _utc(now), interests(profile)
    return sorted((_score(profile, target, job, evaluation_time) for job in jobs), key=ranking_sort_key)
