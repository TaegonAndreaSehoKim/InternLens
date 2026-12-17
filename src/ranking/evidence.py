"""Interpretable job-family, project and industry evidence, computed locally."""

from __future__ import annotations

import re
from dataclasses import dataclass

from src.preprocessing.resume_projects import extract_projects
from src.ranking.semantics import Alignment, Goal, Vector, cosine, embed, goal
from src.ranking.signals import canonical_skill, canonical_skill_v4, extract_skills, extract_skills_v4, normalize_words


_INDUSTRIES = {
    "technology": ("tech", "technology", "software", "saas", "cloud computing", "information technology"),
    "ai": ("ai", "artificial intelligence", "machine learning", "deep learning", "generative ai"),
    "finance": ("finance", "financial services", "banking", "fintech", "investment management"),
    "healthcare": ("healthcare", "health care", "health tech", "medical devices", "biotech"),
    "hardware": ("hardware", "semiconductors", "semiconductor", "electronics", "chip design"),
    "automotive": ("automotive", "autonomous vehicles", "self driving"),
}
_INDUSTRY_ALIASES = {term: group for group, terms in _INDUSTRIES.items() for term in terms}
_WORK = re.compile(
    r"\b(?:design|develop|build|implement|deploy|train|optimize|evaluate|create|support|"
    r"maintain|analyze|write|automate|test|research|prototype|manage|improve|work on|responsible for|"
    r"designing|developing|building|implementing|training|analyzing|evaluating|deploying|"
    r"define|track|synthesize|uncover|visualize|quantify|measure|investigate|forecast|report on)\b",
    re.I,
)
_OPTIONAL = re.compile(r"\b(?:preferably|preferred|nice to have|a plus|bonus points?|ideally|optional)\b", re.I)
_OPTIONAL_PREFIX = re.compile(r"\b(?:preferably|ideally|nice to have|bonus points? for)\b", re.I)
_SECTIONS = re.compile(r"\n+|(?<=[.!?;])\s+")
_END = re.compile(r"^(?:benefits|perks|equal opportunity|compensation|salary range|about us)\b", re.I)
_DEGREE_FIELDS = re.compile(
    r"\b(?:degree|major(?:ing)?|bachelor(?:['’]s)?|master(?:['’]s)?|bs|ms|phd)\s+in\s+"
    r".*?(?=\b(?:with|plus|experience|proficien\w*|familiar\w*|knowledge|skills?|strong|ability)\b|$)",
    re.I,
)


_DUTY_START = re.compile(
    r"^[ \t]*(?:this role|the role|responsibilities|what you['’]ll do|your responsibilities|"
    r"what you will do|about the role|job description|your impact)\b", re.I | re.M,
)


def duties_text(job: dict, *, v4: bool = False) -> str:
    selected = []
    body = job.get("description", "")[:10000]
    # Some boards open with the employer biography. Resume at the first
    # actual work heading without counting company history as a duty.
    if v4 and _END.match(body.strip()) and (start := _DUTY_START.search(body)):
        body = body[start.start():]
    for sentence in _SECTIONS.split(body):
        if _END.match(sentence.strip()):
            break
        if _WORK.search(sentence) and not re.search(r"\b(?:our company|our mission|we are|our clients)\b", sentence, re.I):
            selected.append(sentence)
        if len(selected) >= 10:
            break
    return normalize_words(" ".join(selected))


_OUTCOMES = {
    "Performance": r"latency|response time|throughput|runtime|execution time",
    "Quality": r"accuracy|precision|recall|error rate|defects?|failure rate|regressions?",
    "Cost": r"costs?|savings?|expenses?|spending",
    "Adoption": r"retention|conversion|engagement|active users",
}
_CHANGE = re.compile(r"\b(?:reduced|lowered|increased|cut|raised|improved|decreased|saved|boosted)\b", re.I)
_QUANTITY = re.compile(r"\d+(?:\.\d+)?\s*(?:%|ms\b|seconds?\b|hours?\b|times\b|percentage points?\b)|\$\d+", re.I)


def _outcomes(text: str) -> tuple[str, ...]:
    # Surface the kind of measurement, never its value or the original
    # sentence. A number alone (e.g. course ID or employer dates) earns no credit.
    measured = [s for s in _SECTIONS.split(text) if _CHANGE.search(s) and _QUANTITY.search(s)]
    return tuple(label for label, pattern in _OUTCOMES.items()
                 if any(re.search(rf"\b(?:{pattern})\b", s, re.I) for s in measured))


@dataclass(frozen=True)
class Project:
    title: str
    skills: frozenset[str]
    vector: Vector
    outcomes: tuple[str, ...]


@dataclass(frozen=True)
class Interests:
    roles: tuple[Goal, ...]
    industries: tuple[str, ...]
    projects: tuple[Project, ...]
    skills: frozenset[str]


def interests(profile: dict) -> Interests:
    extract = extract_skills_v4 if profile.get("ranking_version") == "v4" else extract_skills
    canonical = canonical_skill_v4 if profile.get("ranking_version") == "v4" else canonical_skill
    roles = tuple(goal(role) for role in profile.get("preferred_roles", []) if role.strip())
    industries = tuple(normalize_words(term).strip() for term in profile.get("target_industries", []) if term.strip())
    skills = frozenset(canonical(s) for s in profile.get("skill_set", profile.get("extracted_skills", [])))
    # Explicitly selected projects take precedence over free-form background.
    entries = profile.get("projects") or extract_projects(profile.get("resume_text") or "")
    projects = []
    for entry in entries:
        title = entry["title"].strip()[:150] or "Project"
        text = f"{title} {entry['text'][:3000]}"
        tools = extract(text) | {canonical(k) for k in entry.get("skills", [])}
        projects.append(Project(title, frozenset(tools), embed(text), _outcomes(entry["text"][:3000])))
    return Interests(roles, industries, tuple(projects), skills)


def industry_match(target: Interests, job: dict) -> tuple[float | None, str | None]:
    if not target.industries:
        return None, None
    metadata = normalize_words(" ".join(str(job.get(k) or "") for k in ("industry", "industries")))
    context = normalize_words(" ".join(str(job.get(k) or "") for k in ("title", "team", "department")))
    for term in target.industries:
        category = _INDUSTRY_ALIASES.get(term, term)
        aliases = _INDUSTRIES.get(category, (term,))
        if any(f" {a} " in metadata for a in aliases):
            return 1.0, category
    if metadata.strip():
        return 0.0, None
    # A team or title is weaker evidence than an explicit industry field.
    for term in target.industries:
        category = _INDUSTRY_ALIASES.get(term, term)
        if any(f" {a} " in context for a in _INDUSTRIES.get(category, (term,))):
            return 0.6, category
    return None, None


@dataclass(frozen=True)
class Skills:
    required: set[str]
    preferred: set[str]
    fallback: set[str]
    title: set[str]

    alternatives: tuple[frozenset[str], ...] = ()

    @property
    def mandatory(self) -> set[str]:
        return self.required.difference(*self.alternatives)

    @property
    def requirement_count(self) -> int:
        return len(self.mandatory) + len(self.alternatives)

    def satisfied(self, candidate: frozenset[str]) -> int:
        return len(self.mandatory & candidate) + sum(bool(group & candidate) for group in self.alternatives)

    def matches(self, candidate: frozenset[str]) -> list[str]:
        return [s for group in (self.required, self.preferred, self.title & self.fallback, self.fallback - self.title)
                for s in sorted(candidate & group)]

    def coverage(self, candidate: frozenset[str]) -> tuple[float, float]:
        """Read-only compatibility diagnostics for v1 exports. Never added to fit."""
        weights = [(self.required, 1.0), (self.preferred, 0.55),
                   (self.title & self.fallback, 0.7), (self.fallback - self.title, 0.35)]
        total = sum(len(group) * w for group, w in weights)
        score = sum(len(group & candidate) * w for group, w in weights) / total if total else 0.0
        direct = [(group, w) for group, w in ((self.required, .8), (self.preferred, .2)) if group]
        coverage = (sum(w * len(group & candidate) / len(group) for group, w in direct)
                    / sum(w for _, w in direct)) if direct else 0.5
        return score, coverage


_OPTION_SET = re.compile(
    r"\b(?:one of|either|any of|one or more(?:\s+\w+){0,3},?\s+(?:such as|including))\b", re.I,
)
_OR = re.compile(r"\s+or\s+", re.I)


def _requirements(line: str, extract=extract_skills) -> tuple[set[str], list[frozenset[str]]]:
    """Count a disjunction once. Preserve adjacent independent requirements."""
    tools = extract(line)
    if len(tools) < 2:
        return tools, []
    alternatives = []
    if prefix := _OPTION_SET.search(line):
        choices = re.split(r"\s+(?:and )?(?:experience|proficiency|knowledge|familiarity) (?:with|of|in)\b",
                           line[prefix.end():], maxsplit=1, flags=re.I)[0]
        if _OR.search(choices):
            choices = re.split(r"\s+and\s+", choices, maxsplit=1, flags=re.I)[0]
        group = extract(choices)
        if len(group) > 1:
            alternatives.append(frozenset(group))
    else:
        for clause in re.split(r"\s+and\s+", line, flags=re.I):
            if not _OR.search(clause):
                continue
            # Enforce actual alternatives, not "Python and SQL or equivalent".
            parts = _OR.split(clause)
            if extract(parts[-1]) and extract(parts[0]):
                group = extract(clause)
                if len(group) > 1:
                    alternatives.append(frozenset(group))
    return tools, alternatives


def job_skills(job: dict, *, allow_fallback: bool, extract=extract_skills) -> Skills:
    preferred, mandatory = set(), set()
    groups: list[frozenset[str]] = []
    for line in _SECTIONS.split(job["preferred_qualifications"]):
        preferred.update(extract(_DEGREE_FIELDS.sub("", line)))
    for line in _SECTIONS.split(job["min_qualifications"]):
        line = _DEGREE_FIELDS.sub("", line)
        if prefix := _OPTIONAL_PREFIX.search(line):
            preferred.update(extract(line[prefix.start():]))
            line = line[:prefix.start()]
        elif _OPTIONAL.search(line):
            preferred.update(extract(line))
            continue
        tools, choices = _requirements(line, extract)
        mandatory.update(tools.difference(*choices))
        groups.extend(choices)
    # If Python is independently mandatory, "Python or Java" is redundant.
    alternatives = tuple(g for g in dict.fromkeys(groups) if not g & mandatory)
    required = mandatory.union(*alternatives)
    preferred.difference_update(required)
    title = extract(job["title"])
    fallback = set()
    if not required and not preferred and allow_fallback:
        fallback = title | extract(job["description"])
    return Skills(required, preferred, fallback, title, alternatives)


def experience_match(target: Interests, alignment: Alignment, skills: Skills, duties: str, *,
                     extract=extract_skills) -> list[dict]:
    """Compare each project independently. Never pool unrelated work into proficiency."""
    if not target.projects or alignment.mismatch:
        return []
    relevant = skills.title | skills.required | skills.preferred | extract(duties)
    results = []
    for project in target.projects:
        shared = project.skills & relevant
        similarity = cosine(project.vector, alignment.vector)
        if not shared and similarity < .65:
            continue
        # A concrete tool is weak evidence without related work. A close
        # contextual match can provide evidence without identical vocabulary.
        strength = .55 * similarity + .45 * min(1., len(shared) / 3)
        if not shared:
            strength = min(.45, strength)
        results.append({"title": project.title, "skills": sorted(shared), "strength": round(strength, 4),
                        "outcomes": list(project.outcomes)})
    return sorted(results, key=lambda item: -item["strength"])[:3]
