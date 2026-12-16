from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

from src.preprocessing.internship_signals import INTERNSHIP_LABEL, INTERNSHIP_OFFER
from src.preprocessing.job_requirements import is_phd_degree, requires_phd, sponsorship_is_unavailable
from src.ranking.signals import canonical_skill, extract_skills, normalize_words, role_tokens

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
GENERIC_ROLE_WORDS = {"engineer", "scientist", "analyst", "manager"}
WORK_MODES = {
    "remote": "remote",
    "hybrid": "hybrid",
    "onsite": "onsite",
    "on-site": "onsite",
    "on site": "onsite",
    "in-office": "onsite",
    "in office": "onsite",
}

MAJOR_MATCH_KEYWORDS = {
    "computer science": ["computer science", "software", "developer", "backend", "frontend", "full stack", "systems", "python", "java", "javascript"],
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
        *profile.get("target_industries", []),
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

# Skill signals are not equal. A required qualification should count more than
# a broad description mention, and repeated signals should keep the strongest
# priority instead of double-counting noisy text.
SKILL_SIGNAL_WEIGHTS = {
    "required": 1.00,
    "title": 0.70,
    "preferred": 0.55,
    "description": 0.35,
}


def _safe_ratio(numerator: float, denominator: float) -> float:
    """Avoid division-by-zero when overlap sets are empty."""
    if denominator == 0:
        return 0.0
    return numerator / denominator


def _add_skill_weights(
    skill_weights: Dict[str, float],
    skills: Set[str],
    source: str,
) -> None:
    weight = SKILL_SIGNAL_WEIGHTS[source]
    for skill in skills:
        skill_weights[skill] = max(skill_weights.get(skill, 0.0), weight)


def _score_weighted_skill_match(
    candidate_skills: Set[str],
    skill_weights: Dict[str, float],
) -> Tuple[float, List[str]]:
    if not skill_weights:
        return 0.0, []

    matched_skills = candidate_skills & set(skill_weights)
    total_weight = sum(skill_weights.values())
    matched_weight = sum(skill_weights[skill] for skill in matched_skills)
    score = _safe_ratio(matched_weight, total_weight)
    ordered_matches = sorted(
        matched_skills,
        key=lambda skill: (-skill_weights[skill], skill),
    )

    return min(1.0, score), ordered_matches


def _compute_qualification_coverage(
    candidate: Set[str],
    required: Set[str],
    preferred: Set[str],
) -> float:
    """Measure structured skills separately, with neutral coverage for sparse postings."""
    if not required and not preferred:
        return 0.50

    required_score = _safe_ratio(len(candidate & required), len(required))
    preferred_score = _safe_ratio(len(candidate & preferred), len(preferred))
    if required and preferred:
        return required_score * 0.80 + preferred_score * 0.20
    return required_score if required else preferred_score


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


def _compute_internship_signal_bonus(job: Dict[str, Any]) -> float:
    """
    Score whether a posting identifies itself as an internship.

    This helps real internship postings surface above generic non-intern roles
    that happen to share location or title overlap.
    """
    if _has_explicit_internship_signal(job):
        return 1.0

    if _has_description_internship_signal(job):
        return 0.33

    return 0.0


def _compute_skill_match(
    profile: Dict[str, Any], job: Dict[str, Any],
) -> Tuple[float, float, List[str], List[str]]:
    """Extract evidence once for the score, qualification coverage, and gaps."""
    candidate = {canonical_skill(skill) for skill in profile["skill_set"]}
    required = extract_skills(job["min_qualifications"])
    preferred = extract_skills(job["preferred_qualifications"])
    coverage = _compute_qualification_coverage(candidate, required, preferred)

    weights: Dict[str, float] = {}
    if required or preferred:
        _add_skill_weights(weights, required, "required")
        _add_skill_weights(weights, preferred, "preferred")
        gap_candidates = required | preferred
    elif _title_supports_fallback_skill_matching(job["title"]):
        # Description-only mentions are too weak to report as missing skills.
        gap_candidates = extract_skills(job["title"])
        _add_skill_weights(weights, gap_candidates, "title")
        _add_skill_weights(weights, extract_skills(job["description"]), "description")
    else:
        return 0.0, coverage, [], []

    score, matches = _score_weighted_skill_match(candidate, weights)
    gaps = sorted(gap_candidates - candidate, key=lambda skill: (-weights[skill], skill))
    return score, coverage, matches, gaps[:4]


def _compute_role_match(profile: Dict[str, Any], job: Dict[str, Any]) -> Tuple[float, List[str], Optional[str]]:
    """
    Compare the job title to each preferred role and keep the best match.

    We return the best preferred role string so explanation text can use the
    full role instead of a single token like "applied" or "machine".
    If no preferred roles are provided, treat title fit as neutral so the
    candidate can search across all internship roles without a title penalty.
    """
    title_tokens = role_tokens(job["title"])

    preferred_roles = [
        str(role)
        for role in profile.get("preferred_roles", [])
        if str(role).strip()
    ]

    if not preferred_roles:
        return 1.0, [], None

    best_score = 0.0
    best_overlap_tokens: List[str] = []
    best_preferred_role: Optional[str] = None

    for preferred_role in preferred_roles:
        preferred_tokens = role_tokens(preferred_role)
        overlap = title_tokens & preferred_tokens
        # A shared generic job title is not evidence of the requested specialty.
        if overlap != preferred_tokens and overlap <= GENERIC_ROLE_WORDS:
            continue
        score = _safe_ratio(len(overlap), len(preferred_tokens))

        if score > best_score:
            best_score = score
            best_overlap_tokens = sorted(overlap)
            best_preferred_role = preferred_role

    return best_score, best_overlap_tokens, best_preferred_role


def _compute_location_match(profile: Dict[str, Any], job: Dict[str, Any]) -> float:
    """
    Check whether the job location matches one of the candidate's preferences.

    Match work arrangements against the structured status, and geographic
    targets against whole words in the posting location.
    """
    job_location = job["location"].lower().strip()
    remote_status = job.get("remote_status", "").lower().strip()
    preferred_locations = [
        str(location).lower().strip()
        for location in profile.get("preferred_locations", [])
        if str(location).strip()
    ]

    if not preferred_locations:
        return 1.0

    status = WORK_MODES.get(remote_status) or WORK_MODES.get(job_location)
    location_words = normalize_words(job_location)
    for preferred in preferred_locations:
        if preferred in WORK_MODES:
            if WORK_MODES[preferred] == status:
                return 1.0
        elif normalize_words(preferred) in location_words:
            return 1.0

    return 0.0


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
    return min(1.0, 0.35 + (0.13 * len(matches))), matches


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


def _extract_grad_year(grad_date: str) -> Optional[int]:
    """Extract a four-digit graduation year from strings like '2027-12'."""
    match = re.search(r"(20\d{2})", grad_date)
    if match:
        return int(match.group(1))
    return None


def _check_blocking_constraints(profile: Dict[str, Any], job: Dict[str, Any]) -> List[str]:
    """
    Detect hard constraints that should override a strong fit score.

    The key design choice is to keep blockers separate from fit scoring.
    A job can still be relevant on paper while being unrealistic to apply to.
    """
    blockers: List[str] = []

    combined_text = " ".join(
        [
            job["title"],
            job["description"],
            job["min_qualifications"],
            job["preferred_qualifications"],
            job["employment_type"],
        ]
    ).lower()

    degree_level = profile["degree_level"].lower()
    grad_year = _extract_grad_year(profile["grad_date"])

    if profile["sponsorship_need"] and sponsorship_is_unavailable(job):
        blockers.append("Sponsorship is not available for this role")

    # Require explicit or strong internship evidence instead of a loose substring check.
    if not _has_any_internship_signal(job):
        blockers.append("This role does not appear to be an internship")

    if _looks_like_senior_role(job):
        blockers.append("This role appears to be a senior-level position")

    if requires_phd(job) and not is_phd_degree(degree_level):
        blockers.append("This role appears to require a PhD")

    if grad_year is not None:
        year_matches = re.findall(r"20\d{2}", combined_text)
        mentioned_years = {int(year) for year in year_matches}

        if mentioned_years:
            close_year_match = (
                grad_year in mentioned_years
                or (grad_year - 1) in mentioned_years
                or (grad_year + 1) in mentioned_years
            )
            mentions_graduation = any(
                keyword in combined_text
                for keyword in ["graduate", "graduation", "graduating", "expected to graduate"]
            )
            if mentions_graduation and not close_year_match:
                blockers.append("Graduation timing may not match this role")

    return blockers


def _generate_reasons(
    skill_score: float,
    qualification_coverage_score: float,
    role_score: float,
    best_preferred_role: Optional[str],
    location_score: float,
    has_location_preferences: bool,
    major_score: float,
    major_matches: List[str],
    freshness_score: float,
    internship_bonus: float,
    matched_skills: List[str],
    blockers: List[str],
) -> List[str]:
    """
    Build short, product-style explanation text for the recommendation output.
    """
    reasons: List[str] = []

    if skill_score >= 0.15 and matched_skills:
        reasons.append(f"Matched on key skills: {', '.join(matched_skills[:4])}")

    if qualification_coverage_score >= 0.67:
        reasons.append("Covers core qualification signals")

    if role_score >= 0.34 and best_preferred_role:
        reasons.append(f"Title aligns with preferred role: {best_preferred_role}")

    if major_score >= 0.35 and major_matches:
        reasons.append(f"Major aligns with posting signals: {', '.join(major_matches[:3])}")

    if internship_bonus > 0:
        reasons.append("Posting explicitly identifies this as an internship")

    if has_location_preferences and location_score >= 1.0:
        reasons.append("Location matches a preferred target")

    if freshness_score >= 0.85:
        reasons.append("Recently posted role")

    if blockers:
        reasons.append("Blocked by eligibility constraints in the posting")

    if not reasons:
        reasons.append("Limited match signals beyond the current baseline heuristics")

    return reasons[:3]


def score_job(profile: Dict[str, Any], job: Dict[str, Any], *, now: datetime | None = None) -> Dict[str, Any]:
    """
    Score one job, derive a recommendation label, and attach explanations.
    """
    skill_score, qualification_coverage_score, matched_skills, skill_gaps = _compute_skill_match(profile, job)
    role_score, _, best_preferred_role = _compute_role_match(profile, job)
    has_role_preferences = any(
        str(role).strip() for role in profile.get("preferred_roles", [])
    )
    location_score = _compute_location_match(profile, job)
    has_location_preferences = any(
        str(location).strip() for location in profile.get("preferred_locations", [])
    )
    major_score, major_matches = _compute_major_match(profile, job)
    freshness_score = _compute_freshness_score(job, now=now)
    internship_bonus = _compute_internship_signal_bonus(job)
    blockers = _check_blocking_constraints(profile, job)

    # Fit score is intentionally separated from blockers.
    raw_score = (
        (skill_score * 0.35)
        + (qualification_coverage_score * 0.17)
        + (role_score * 0.18)
        + (major_score * 0.12)
        + (location_score * 0.08)
        + (freshness_score * 0.04)
        + (internship_bonus * 0.06)
    )

    bounded_score = max(0.0, min(1.0, raw_score))
    final_score = round(bounded_score * 100, 2)

    has_explicit_internship = _has_explicit_internship_signal(job)
    direct_role_match = has_role_preferences and role_score == 1.0
    outside_target = not direct_role_match and (
        _looks_like_non_core_business_internship(job, profile) or _is_unrelated_technical_role(profile, job)
    )
    has_relevance_signal = (
        bool(matched_skills)
        or (has_role_preferences and role_score >= 0.20)
        or (bool(major_matches) and major_score >= 0.35)
    )

    if blockers or outside_target:
        action_label = "Skip"
    elif final_score >= 70 and has_relevance_signal:
        action_label = "Apply Now"
    elif final_score >= 45 and has_relevance_signal:
        action_label = "Apply Later"
    elif has_explicit_internship and has_relevance_signal:
        # A clear internship can still be Apply Later even when the baseline
        # score is modest, but only if we see some role or skill relevance.
        action_label = "Apply Later"
    else:
        action_label = "Skip"

    reasons = _generate_reasons(
        skill_score=skill_score,
        qualification_coverage_score=qualification_coverage_score,
        role_score=role_score,
        best_preferred_role=best_preferred_role,
        location_score=location_score,
        has_location_preferences=has_location_preferences,
        major_score=major_score,
        major_matches=major_matches,
        freshness_score=freshness_score,
        internship_bonus=internship_bonus,
        matched_skills=matched_skills,
        blockers=blockers,
    )

    if outside_target and not blockers:
        reasons = ["Role is outside the profile's target fields", *reasons[:2]]

    return {
        "job_id": job["job_id"],
        "company": job["company"],
        "title": job["title"],
        "location": job["location"],
        "source": job.get("source"),
        "source_site": job.get("source_site"),
        "source_job_id": job.get("source_job_id"),
        "source_url": job.get("source_url"),
        "application_url": job.get("application_url"),
        "remote_status": job.get("remote_status"),
        "team": job.get("team"),
        "employment_type": job.get("employment_type"),
        "posting_date": job.get("posting_date"),
        "fetched_at": job.get("fetched_at"),
        "expires_at": job.get("expires_at"),
        "freshness_days": job.get("freshness_days"),
        "score": final_score,
        "action_label": action_label,
        "matched_skills": matched_skills,
        "skill_gaps": skill_gaps,
        "reasons": reasons,
        "blocking_issues": blockers,
        "component_scores": {
            "skill_score": round(skill_score, 4),
            "qualification_coverage_score": round(qualification_coverage_score, 4),
            "role_score": round(role_score, 4),
            "major_score": round(major_score, 4),
            "location_score": round(location_score, 4),
            "freshness_score": round(freshness_score, 4),
            "internship_bonus": round(internship_bonus, 4),
        },
    }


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


def ranking_sort_key(job: Dict[str, Any]) -> tuple[int, int, int, float, float, float, str]:
    """
    Sort by recommendation priority, then blocker bucket, then blocker count,
    then internship signal strength, then score.

    This keeps:
    - blocker-free internships first
    - internship-like but blocked-by-PhD roles next
    - obvious non-intern or senior roles lower
    """
    scores = job.get("component_scores", {})
    internship_bonus = float(scores.get("internship_bonus", 0.0))
    freshness_score = float(scores.get("freshness_score", 0.0))

    return (
        ACTION_PRIORITY.get(job["action_label"], 99),
        _blocking_sort_bucket(job),
        len(job["blocking_issues"]),
        -internship_bonus,
        -job.get("reranked_score", job["score"]),
        -freshness_score,
        job["title"],
    )


def rank_jobs(profile: Dict[str, Any], jobs: List[Dict[str, Any]], *, now: datetime | None = None) -> List[Dict[str, Any]]:
    """Score all jobs and return them in final recommendation order."""
    evaluation_time = now or datetime.now(timezone.utc)
    scored_jobs = [score_job(profile, job, now=evaluation_time) for job in jobs]
    return sorted(scored_jobs, key=ranking_sort_key)
