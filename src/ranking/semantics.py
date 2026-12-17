"""Local explicit semantic analysis (ESA) over short, curated role documents.

A term is embedded by its TF-IDF association with every role document. Pool
those vectors and compare by cosine, so e.g. authentication endpoints and
server-side services can align without sharing keywords. No user text, corpus
ordering, network services or fitted state from an evaluation set are needed.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from math import log, sqrt

from src.ranking.signals import normalize_words, role_tokens


DIRECT_ROLE_THRESHOLD = .8

# Alias phrases give high-precision title evidence. The separate documents
# describe activities, artifacts and tools that provide softer evidence.
_CATALOG = {
    "Mobile": ("ios|android|mobile developer|mobile engineer|mobile software|mobile app|react native",
               "smartphone app swift kotlin mobile native swiftui appkit xcode ios android application store"),
    "Frontend": ("front end|frontend|web ui|ui engineer|ui developer",
                 "browser javascript typescript react css html web components responsive rendering accessibility"),
    "Full stack": ("full stack|fullstack", "backend frontend web applications react database api endpoints"),
    "Backend": ("backend|back end|server side|api engineer|api developer",
                "server side microservices endpoints backend api apis rest authentication authorization "
                "distributed services queues database transactions caching latency sql java grpc fastapi django"),
    "Embedded": ("firmware|embedded|microcontroller",
                 "hardware sensors microcontrollers drivers board real time embedded c firmware electronics"),
    "Chip design": ("physical design|chip design|asic|rtl|fpga|vlsi|eda|circuit design|package layout|"
                    "photonics layout|silicon engineering|analog design|design verification",
                    "silicon integrated circuits layout chips electronic design automation timing closure "
                    "verilog rtl fpga pcb eda cadence semiconductor synthesis photonics tapeout"),
    "UX and product design": ("ux|ui design|product designer|experience designer|interaction design|user experience",
                              "usability studies users interviews mockups prototyping interaction figma wireframes "
                              "navigation journeys accessibility personas interfaces prototypes user research"),
    "Mechanical engineering": ("mechanical|manufacturing|mechatronics|product design engineer|thermal|tooling",
                               "machines mechanical design hardware thermal enclosures mechanisms materials machining "
                               "tolerances fabrication 3d cad tooling assembly manufacturing solidworks fixtures testing"),
    "Imaging and optics": ("image quality|optical engineer|optics|imaging systems|camera engineering",
                           "optics sensors cameras optical lenses calibration image processing lighting resolution"),
    "ML research": ("research scientist|applied scientist|ml research|ai research|machine learning research|"
                    "applied research|research engineer",
                    "research publications machine learning algorithms experiments novel architectures benchmarks "
                    "deep learning train models inference pytorch transformers papers neural networks"),
    "Applied ML": ("machine learning|ml|ai engineer|ai engineering|applied ai|artificial intelligence|llm|"
                   "computer vision|deep learning|generative ai|nlp|ai agents",
                   "machine learning ai retrieval model evaluation training fine tuning large language models "
                   "agents inference prediction vision neural networks train embeddings pytorch classifiers deployment"),
    "Data engineering": ("data engineering|data engineer|data platform|analytics engineer|analytics engineering|"
                         "etl|elt engineer|data infrastructure|data infra|data warehouse|data pipeline|"
                         "data pipelines|data connectors|data integration engineer|bi engineer|bi developer",
                         "pipelines data warehouse etl ingestion orchestration sql analytics automation validation "
                         "quality joins datasets schema transformation airflow spark batch streaming lakehouse dbt"),
    "Data science": ("data science|data scientist", "data science statistical modeling causal inference experiments "
                     "predictive models regression statistics machine learning forecasting"),
    "Finance": ("finance|financial|investment|accounting|valuation|equity research|banking|audit|tax",
                "financial analysis modeling investment statements revenue portfolios risk valuation cash flow "
                "accounting budgets variance projections reporting transactions excel banking"),
    "Marketing": ("marketing|social media|employer brand|branding|paid search|advertising",
                  "creative campaigns brand audience social content copywriting communications engagement "
                  "advertising seo channels media conversion copy growth outreach"),
    "Analytics": ("data analyst|business intelligence|data analytics|data analysis|business analyst|analytics|"
                  "bi analyst|bi intern|reporting analyst",
                  "metrics insights dashboards business intelligence sql analytics trends reporting data "
                  "visualization tableau excel exploration customer segmentation"),
    "Security": ("cybersecurity|security|threat detection", "threat detection encryption identity permissions "
                 "access vulnerability incident response controls cyber security"),
    "Data center": ("data center|data centre|datacenter|datacentre",
                    "rack power cooling cabinets facilities servers deployment cabling operations"),
    "Platform": ("devops|infrastructure|site reliability|platform engineering|platform engineer|cloud engineer",
                 "services orchestration deployment infrastructure cloud reliability kubernetes linux observability "
                 "monitoring developer tooling pipelines docker containers systems terraform aws"),
    "Product management": ("product manager|product management", "roadmap strategy launch requirements stakeholders "
                           "customer discovery product prioritization metrics"),
    "Supply chain": ("supply chain|procurement|logistics", "procurement purchasing supplier sourcing inventory "
                     "demand shipping logistics vendor operations forecasts"),
    "Software": ("software engineer|software engineering|software development|software developer|swe|developer",
                 "software development programming maintain applications code testing debugging algorithms systems"),
}

_GENERIC = {"engineering", "engineer", "developer", "internship", "intern", "summer", "spring", "winter", "fall",
            "the", "and", "for", "to", "on", "in", "with", "a", "design", "of", "or", "research",
            "quality", "customer", "applications", "products", "testing", "systems"}
_TITLE_RULES = [(name, phrases.split("|")) for name, (phrases, _) in _CATALOG.items()]
Vector = tuple[float, ...]


def _terms(text: str) -> set[str]:
    words = normalize_words(text).split()
    return (set(words) - _GENERIC) | {a + " " + b for a, b in zip(words, words[1:])}


def _index() -> dict[str, list[tuple[int, float]]]:
    # Binary term frequency keeps repeated keywords from amplifying a score.
    docs = []
    for phrases, descriptions in _CATALOG.values():
        terms = _terms(descriptions)
        for phrase in phrases.split("|"):
            terms.update(_terms(phrase))
        docs.append(terms)
    frequency = Counter(term for terms in docs for term in terms)
    index = defaultdict(list)
    for i, terms in enumerate(docs):
        for term in terms:
            weight = log((len(docs) + 1) / (1 + frequency[term])) + 1
            index[term].append((i, weight ** 2 / sqrt(len(terms))))
    return dict(index)


_INDEX = _index()


def _unit(vector: list[float]) -> Vector:
    norm = sqrt(sum(x * x for x in vector)) or 1.0
    return tuple(x / norm for x in vector)


def embed(text: str) -> Vector:
    vector = [0.] * len(_CATALOG)
    for term in sorted(_terms(text)):
        for i, weight in _INDEX.get(term, ()):
            vector[i] += weight
    return _unit(vector)


def cosine(left: Vector, right: Vector) -> float:
    return min(1., sum(a * b for a, b in zip(left, right)))


def _family(title: str, context: str = "") -> str | None:
    words = normalize_words(title)
    if " product design " in words and not any(x in words for x in (" ux ", " ui ")):
        # Product design can mean fabricated hardware or digital interfaces.
        surroundings = normalize_words(title + " " + context)
        if any(f" {x} " in surroundings for x in ("mechanical", "solidworks", "machining", "cad", "tooling")):
            return "Mechanical engineering"
        return "UX and product design"
    # A specialty in the title is stronger than a sector or team modifier.
    # "Financial Data Analyst" describes the work more precisely than Finance.
    if any(f" {p} " in words for p in ("data analyst", "bi analyst", "business intelligence analyst")):
        return "Analytics"
    if any(f" {p} " in words for p in (
        "business intelligence engineer", "business intelligence developer", "data engineer",
        "data engineering", "analytics engineer", "analytics engineering",
    )):
        return "Data engineering"
    if " data scientist " in words or " data science " in words:
        return "Data science"
    for family, patterns in _TITLE_RULES:
        if any(f" {p} " in words for p in patterns):
            return family
    return None


def _job_family(title: str, duties: str, qualifications: str) -> str | None:
    family = _family(title, qualifications + " " + duties)
    # Resolve broad titles from the work itself. A tool in the qualifications
    # or a degree in data science cannot establish the function of the job.
    words = normalize_words(title)
    if family not in {None, "Software", "Platform"} or " data " not in words:
        return family
    work = normalize_words(duties)
    if any(f" {phrase} " in work for phrase in (
        "data engineer intern", "data engineering intern", "analytics engineer intern",
        "data pipelines", "data pipeline", "data infrastructure", "data platform", "etl pipelines",
    )):
        return "Data engineering"
    if any(f" {phrase} " in work for phrase in ("data analyst intern", "business intelligence intern")):
        return "Analytics"
    return family


def _analytics_duties(work: str) -> bool:
    # Look for complementary kinds of BI work. A single "dashboard" in
    # a company description or list of tools is not sufficient.
    groups = (
        ("dashboard", "dashboards", "reporting", "reports", "visualizations", "report on"),
        ("metrics", "kpi", "kpis", "performance indicators", "measure", "segmentation"),
        ("insights", "trends", "business analysis", "business intelligence", "decision making"),
    )
    return sum(any(f" {term} " in work for term in group) for group in groups) >= 2


def _anchor(text: str, family: str | None) -> Vector:
    evidence = embed(text)
    if not family:
        return evidence
    return _unit([x + (2 if name == family else 0) for x, name in zip(evidence, _CATALOG)])


@dataclass(frozen=True)
class Goal:
    title: str
    tokens: set[str]
    family: str | None
    vector: Vector


def goal(title: str) -> Goal:
    family = _family(title)
    return Goal(title, role_tokens(title), family, _anchor(title, family))


@dataclass(frozen=True)
class Alignment:
    score: float | None
    reason: str | None
    family: str
    similarity: float | None
    vector: Vector
    mismatch: bool = False
    supported_analysis: bool = False


_DEVELOPMENT = {"Backend", "Frontend", "Mobile", "Full stack", "Platform"}
_DATA = {"Data science", "Data engineering", "Analytics", "Applied ML", "ML research"}
_METHODS = {"Applied ML", "ML research"}
_GENERIC_TOKEN = {"engineer", "scientist", "analyst", "manager", "research", "associate", "specialist", "data"}


def _relationship(focus: str, family: str, shared: int) -> float:
    pair = {focus, family}
    if pair <= _METHODS or pair <= {"Backend", "Platform", "Full stack"}:
        return 0.76
    if pair <= {"Data engineering", "Analytics", "Data science"}:
        return .50 if pair == {"Data engineering", "Data science"} else .65
    if pair <= _DATA and shared >= 2:
        # A pipeline role can offer relevant infrastructure work to an ML
        # engineer. Model training alone offers less to a pipeline or BI search.
        return .30 if focus in {"Data engineering", "Analytics"} else .60
    if "Software" in pair and pair & _DEVELOPMENT:
        return 0.65
    if pair <= {"Embedded", "Chip design"} or pair <= {"Frontend", "Full stack"}:
        return 0.46
    return 0.0


def align(goals: tuple[Goal, ...], title: str, duties: str, qualifications: str, shared: int) -> Alignment:
    family = _job_family(title, duties, qualifications)
    title_vec = _anchor(title, family)
    work = embed(duties)
    vector = _unit([2 * a + b for a, b in zip(title_vec, work)])
    if not goals:
        return Alignment(None, None, family or "Other", None, vector)
    wanted = {g.family for g in goals if g.family}
    # A broad SWE target alongside backend/platform should not turn iOS into
    # a direct title match. A purely open SWE search can still explore it.
    specific = wanted & _DEVELOPMENT
    if specific and family in _DEVELOPMENT and family not in specific:
        goals = tuple(g for g in goals if g.family != "Software")
    tokens = role_tokens(title)
    analyst_title = bool(tokens & {"analyst", "analytics", "reporting"})
    bi_work = (analyst_title or family == "Data engineering") and _analytics_duties(normalize_words(duties))
    best, similarity, reason = 0., 0., None
    for g in goals:
        sim = cosine(g.vector, vector)
        similarity = max(similarity, sim)
        common = g.tokens & tokens
        overlap = len(common) / len(g.tokens) if g.tokens and (common == g.tokens or common - _GENERIC_TOKEN) else 0.
        if g.family == "Analytics" and family != "Analytics" and bi_work:
            # Keep the primary specialty (e.g. supply chain) for other
            # searches while surfacing a concrete secondary function.
            value = DIRECT_ROLE_THRESHOLD + .1 * sim
            why = "Responsibilities include reporting and business analysis"
        elif family and g.family and family != g.family:
            value = _relationship(g.family, family, shared)
            if not value and family == "Software" and cosine(g.vector, work) >= .5:
                value = .55
            if not value:
                continue
            value = min(.84, value + .08 * sim)
            why = f"Adjacent role in {family} for {g.title}"
        elif family and g.family == family:
            exact = overlap == 1
            if family == "Analytics" and analyst_title and not bi_work:
                # "Analytics" can describe a research team or data operations.
                # Keep it discoverable, behind roles with concrete BI duties.
                value = .70 + .04 * sim
                why = "Analytics title with limited evidence of reporting or business analysis"
            else:
                value = 1. if exact else DIRECT_ROLE_THRESHOLD + .18 * sim
                why = f"Title aligns with preferred role: {g.title}" if exact else f"Related role in {family}"
        else:
            # Unknown titles can still match by the work, without promoting
            # a weak cosine or a single generic title token into a match.
            value = max(overlap, .70 * sim if sim >= .45 else 0.)
            why = f"Title aligns with preferred role: {g.title}" if overlap >= .7 else f"Related responsibilities for {g.title}"
        if value > best:
            best, reason = value, why
    mismatch = bool(family and wanted and not best)
    supported_analysis = bi_work and "Analytics" in wanted and best >= DIRECT_ROLE_THRESHOLD
    return Alignment(best, reason, family or "Other", round(similarity, 4), vector, mismatch, supported_analysis)
