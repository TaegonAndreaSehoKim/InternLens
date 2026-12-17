"""V4 role matching. Classify the work independently of the applicant's tools."""

from __future__ import annotations

from dataclasses import dataclass

from src.ranking.role_catalog import BY_ID, goal_id, title_ids
from src.ranking.semantics import Alignment, Goal, align
from src.ranking.signals import normalize_words


# Direction matters. A mobile search can include iOS and Android. An iOS
# search requires actual evidence of an iOS path on a mixed mobile posting.
_SAME_WORK = (
    {"qa", "quality", "automation"}, {"embedded", "embedded_systems", "firmware"},
    {"security", "security_analyst"}, {"product", "pm", "apm"}, {"analyst", "bi"},
    {"platform", "infra", "devops", "sre", "cloud"},
    {"data_engineering", "analytics_engineering"}, {"ml_research", "ai_research", "research", "applied_science"},
    {"design", "ux", "ui"}, {"ml", "ai"}, {"finance", "finance_analyst", "corporate_finance", "fpa"},
    {"hr", "people", "recruiting"}, {"supply", "procurement", "logistics"},
)
_CHILDREN = {
    "mobile": {"ios", "android"},
    "marketing": {"digital", "brand", "social_media", "content", "growth", "product_marketing"},
    "analyst": {"marketing_analyst", "product_analyst", "ops_analyst"},
    "software": {"frontend", "backend", "full_stack", "mobile", "ios", "android"},
    "biology": {"biotech"},
}
_NEIGHBORS = (
    {"software", "embedded", "embedded_systems", "firmware", "qa", "automation", "quality"},
    {"backend", "full_stack", "platform", "infra", "sre", "devops", "cloud"},
    {"frontend", "full_stack"}, {"mobile", "ios", "android"},
    {"data_engineering", "analytics_engineering", "analyst", "bi", "science"},
    {"ml", "ai", "ml_research", "ai_research", "applied_science", "research", "science"},
    {"hardware", "chip", "electrical", "eda", "embedded", "firmware"},
    {"mechanical", "manufacturing", "industrial"},
    {"product", "pm", "apm", "tpm", "program", "product_analyst"},
    {"accounting", "finance", "finance_analyst", "audit", "tax"},
    {"sales", "presales", "sales_ops", "business_dev", "revops"},
    {"legal", "compliance", "policy"}, {"biology", "lab", "biotech", "clinical", "bioinformatics"},
)

# These phrases describe deliverables. Neither a degree nor a tool list is
# enough to establish occupational relevance.
_WORK = {
    "qa": ("automated tests", "test automation", "test suites", "automated test", "regression testing",
           "software testing", "software tests", "test scripts", "test cases", "end to end tests"),
    "embedded": ("embedded software", "embedded systems", "device drivers", "microcontrollers", "firmware"),
    "analyst": ("business intelligence", "performance indicators", "business metrics", "dashboards"),
    "data_engineering": ("etl processes", "data pipelines", "data pipeline", "data platform",
                         "data infrastructure", "analytics engineer intern", "data engineer intern"),
    "hr": ("employee onboarding", "employee relations", "recruiting process", "talent acquisition",
           "candidate screening", "interview scheduling", "recruiting metrics", "recruitment strategy"),
    "devops": ("deployment pipelines", "infrastructure as code", "continuous deployment", "continuous integration",
               "ci cd", "cloud deployments", "production clusters", "deployment automation"),
    "security": ("incident response", "threat detection", "security controls", "vulnerability management"),
    "frontend": ("web interfaces", "frontend components", "front end features", "browser interfaces"),
    "backend": ("backend services", "rest endpoints", "microservices", "api endpoints"),
    "product": ("product roadmap", "product requirements", "product strategy", "feature prioritization"),
    "accounting": ("journal entries", "general ledger", "accounts payable", "month end close"),
    "civil": ("roadway design", "stormwater", "drainage design", "traffic engineering", "site grading"),
    "biology": ("cell culture", "molecular biology", "biological samples", "genetic sequencing"),
}


@dataclass(frozen=True)
class Work:
    primary: tuple[str, ...]
    inferred: tuple[str, ...] = ()
    ambiguous: bool = False


def _secondary_roles(ids: list[str], duties: str) -> list[str]:
    """A second workstream needs an output and an action, not just a topic."""
    def has(*phrases):
        return any(f" {phrase} " in duties for phrase in phrases)

    secondary = []
    if {"ml", "ai"}.intersection(ids) and has("research intern", "conduct research", "research ideas"):
        if has("prototype", "implement the algorithms", "performing research", "experiments"):
            secondary.append("ml_research")
    if {"ml_research", "ai_research", "applied_science"}.intersection(ids):
        if has("machine learning", "deep learning", "reinforcement learning") and has(
                "production monitoring", "deploy models", "deploy them", "models in production"):
            secondary.append("ml")
    if {"analyst", "bi", "product_analyst"}.intersection(ids):
        if (has("data quality checks", "data validation", "data transformations") and
                has("build tooling", "production pipelines", "write code", "automating")):
            secondary.append("data_engineering")
        if (has("dashboards", "reporting models") and has("migration", "data modeling", "semantic layer")
                and has("test", "validate", "maintain")):
            secondary.append("analytics_engineering")
    if "software" in ids and has("internal tools", "internal tool") and has("backend", "backend services"):
        if has("build", "develop", "implement"):
            secondary.append("backend")
    return secondary


def classify_work(title: str, duties: str) -> Work:
    words = normalize_words(title)
    ids = list(title_ids(title))
    work = normalize_words(duties)
    if " human factors " in words or " civil liberties " in words:
        # These are not human resources or civil engineering functions.
        ids = [k for k in ids if k not in {"hr", "civil"}]
    if " early talent " in words and not any(f" {p} " in work for p in _WORK["hr"]):
        ids = [k for k in ids if k != "recruiting"]
    if " sales and trading " in words or " sales trading " in words:
        ids = [k for k in ids if k != "sales"]
    if " legal " in words and "legal" in ids:
        ids = ["legal"]
    if any(p in words for p in (" data center ", " data centre ")):
        ids = [k for k in ids if k != "data_engineering"]
    if " data " in words and set(ids) <= {"software", "platform", "ai", "infra"}:
        if any(f" {p} " in work for p in _WORK["data_engineering"]):
            ids = ["data_engineering"]
    if "mobile" in ids:
        for platform, language in (("ios", "swift"), ("android", "kotlin")):
            if f" {platform} " in work or f" {language} " in work:
                ids.append(platform)
    if {"quality", "qa", "automation"}.intersection(ids):
        physical = ("inspection", "metrology", "manufacturing quality", "supplier quality", "calibration")
        software = ("software", "api", "selenium", "playwright", "sdet", "ui tests", "qa automation")
        context = words + work
        if any(f" {p} " in context for p in physical) and not any(f" {p} " in work for p in software):
            return Work((), ambiguous=True)
        if "quality" in ids and " qa " not in words and not any(
                f" {p} " in context for p in software + _WORK["qa"]):
            return Work((), ambiguous=True)
    if "analyst" in ids and " research " in words and " data analyst " not in words:
        if not any(f" {p} " in work for p in _WORK["analyst"]):
            return Work((), ambiguous=True)
    if "accounting" in ids and "finance" in ids:
        ids.remove("finance")
    # An umbrella title may hide a specialist — only a pair of distinct
    # responsibilities can establish a specialty without a title anchor.
    inferred = []
    if set(ids) <= {"software", "operations", "systems", "hardware"}:
        inferred = [key for key, phrases in _WORK.items()
                    if sum(f" {p} " in work for p in phrases) >= 2]
        if "qa" in inferred and not any(f" {p} " in words + work for p in (
                "software", "web", "mobile", "backend", "api", "selenium", "playwright", "ui tests")):
            inferred.remove("qa")
        if len(inferred) > 1:
            return Work(tuple(ids), ambiguous=True)
    inferred.extend(_secondary_roles(ids, work))
    return Work(tuple(dict.fromkeys(ids)), tuple(dict.fromkeys(inferred)))


def _related(target: str, candidate: str, groups: tuple[set[str], ...]) -> bool:
    return any(target in group and candidate in group for group in groups)


@dataclass(frozen=True)
class Match:
    alignment: Alignment
    relation: str
    matched_role: str | None
    role_id: str | None


def match_roles(goals: tuple[Goal, ...], title: str, duties: str, qualifications: str, shared: int) -> Match:
    # The local vector remains useful for comparing projects. It cannot alone
    # turn a title conflict into an immediate recommendation.
    semantic = align(goals, title, duties, qualifications, shared)
    work = classify_work(title, duties)
    primary = next(iter(work.primary + work.inferred), None)
    declared = [(goal_id(g.title), g.title) for g in goals]
    relation = "explore" if not goals else "unrelated"
    best = 0.
    matched = reason = None
    if goals and (work.ambiguous or not primary or not any(k for k, _ in declared)):
        relation = "uncertain"
        reason = "There is not enough evidence to identify the target work."
    if not work.ambiguous:
        for target, name in declared:
            if not target:
                continue
            for category in work.primary + work.inferred:
                field = BY_ID[category].label
                if category == target or _related(target, category, _SAME_WORK) or category in _CHILDREN.get(target, ()):
                    source = "Responsibilities" if category in work.inferred else "Role"
                    score = .86 if category in work.inferred else 1. if target == category else .94
                    why = f"{source} in {field} match your {name} goal"
                    kind = "direct"
                elif _related(target, category, _NEIGHBORS):
                    score, kind = .52, "adjacent"
                    why = f"{field} is adjacent to your {name} goal"
                else:
                    continue
                if score > best:
                    best, matched, reason, relation, primary = score, name, why, kind, category
    family = BY_ID[primary].label if primary else "Other"
    a = Alignment(best if goals else None, reason, family, semantic.similarity, semantic.vector,
                  mismatch=relation in {"unrelated", "uncertain"})
    return Match(a, relation, matched, primary)
