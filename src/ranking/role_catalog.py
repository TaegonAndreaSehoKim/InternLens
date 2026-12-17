"""Shared V4 vocabulary for explicit user goals, resume suggestions and job titles."""

from __future__ import annotations

import re
from dataclasses import dataclass

CATALOG_VERSION = "4.0"


@dataclass(frozen=True)
class Role:
    id: str
    label: str
    aliases: str = ""


# Keys are stable identifiers. Labels can evolve independently of stored goals.
ROLES = (
    Role("software", "Software Engineering", "swe|software development|software developer|software"),
    Role("frontend", "Frontend Engineering", "frontend|front end|web frontend|web ui|ui engineer|react developer"),
    Role("backend", "Backend Engineering", "backend|back end|server side|api engineer|api developer"),
    Role("full_stack", "Full Stack Engineering", "full stack|fullstack"),
    Role("mobile", "Mobile Engineering", "mobile software|mobile app|mobile developer|mobile"),
    Role("ios", "iOS Engineering", "ios|ios developer|ios development"),
    Role("android", "Android Engineering", "android|android developer"),
    Role("games", "Game Development", "game developer|game programmer"),
    Role("sre", "Site Reliability Engineering", "site reliability|sre"),
    Role("platform", "Platform Engineering", "platform infrastructure"),
    Role("devops", "DevOps", "dev ops|continuous delivery|developer productivity"),
    Role("cloud", "Cloud Engineering", "cloud infrastructure|cloud operations|cloud automation"),
    Role("infra", "Infrastructure Engineering", "infrastructure software|infrastructure"),
    Role("security", "Cybersecurity", "information security|cyber security|security engineering|security engineer|application security|security operations|infosec"),
    Role("security_analyst", "Security Analyst"),
    Role("qa", "Software QA", "qa|software quality assurance|software testing|software test|software development in test|software development test|sdet|software quality"),
    Role("quality", "QA Engineering", "quality assurance"),
    Role("automation", "Test Automation", "automated testing|test automation engineering"),
    Role("data_engineering", "Data Engineering", "data infrastructure|data infra|data platform|data pipelines|data connectors|data warehouse|etl|bi engineer"),
    Role("analytics_engineering", "Analytics Engineering"),
    Role("hardware", "Hardware Engineering", "hardware"),
    Role("eda", "EDA Software", "eda|electronic design automation"),
    Role("chip", "Physical Design", "asic|vlsi|rtl|package layout|photonics layout|fpga|chip design|design verification"),
    Role("firmware", "Firmware Engineering", "firmware"),
    Role("embedded", "Embedded Software Engineering", "embedded software|embedded developer|embedded"),
    Role("embedded_systems", "Embedded Systems"),
    Role("mechanical", "Mechanical Engineering", "mechanical design|product design engineer|mechanical analysis|mechatronics"),
    Role("electrical", "Electrical Engineering", "electrical|electronics engineer|electrical design|circuit design|power electronics"),
    Role("aerospace", "Aerospace Engineering", "aerodynamics|aerospace"),
    Role("manufacturing", "Manufacturing Engineering", "manufacturing"),
    Role("civil", "Civil Engineering", "transportation engineering|geotechnical engineering|municipal engineering"),
    Role("environmental", "Environmental Engineering"),
    Role("industrial", "Industrial Engineering"),
    Role("systems", "Systems Engineering"),
    Role("ml", "Machine Learning Engineer", "machine learning|ml engineer|ml engineering|ml|computer vision|deep learning|nlp"),
    Role("ml_research", "Machine Learning Research", "ml research"),
    Role("ai", "AI Engineer", "applied ai|artificial intelligence|generative ai|llm"),
    Role("applied_science", "Applied Scientist", "applied science|applied research"),
    Role("ai_research", "AI Research", "artificial intelligence research|ai applied research"),
    Role("research", "Research Scientist", "research engineer"),
    Role("robotics", "Robotics Engineering", "robotics"),
    Role("science", "Data Science", "data scientist"),
    Role("analyst", "Data Analyst", "data analysis|data analytics|analytics|reporting analyst|business analytics|sales analytics|revenue operations analytics"),
    Role("product_analyst", "Product Analyst", "product analytics"),
    Role("marketing_analyst", "Marketing Analyst", "marketing analytics"),
    Role("bi", "Business Intelligence", "bi analyst|bi reporting"),
    Role("product", "Product Management"),
    Role("pm", "Product Manager", "product owner"),
    Role("apm", "Associate Product Manager", "apm"),
    Role("tpm", "Technical Program Manager", "technical program management"),
    Role("program", "Program Management", "program manager"),
    Role("ba", "Business Analyst", "business analysis"),
    Role("strategy", "Strategy"),
    Role("consulting", "Management Consulting"),
    Role("ops_analyst", "Operations Analyst"),
    Role("revops", "Revenue Operations"),
    Role("sales_ops", "Sales Operations"),
    Role("ux_research", "UX Research", "user research|user experience research"),
    Role("design", "Product Design", "product designer"),
    Role("ux", "UX Design", "ux designer|user experience design|interaction design|ux"),
    Role("ui", "UI Design", "ui designer|user interface design"),
    Role("ux_writing", "UX Writing"),
    Role("graphics", "Graphic Design", "graphic designer"),
    Role("brand_design", "Brand Design"),
    Role("motion", "Motion Design"),
    Role("content_design", "Content Design"),
    Role("product_marketing", "Product Marketing"),
    Role("marketing", "Marketing"),
    Role("growth", "Growth Marketing"),
    Role("digital", "Digital Marketing"),
    Role("content", "Content Marketing"),
    Role("social_media", "Social Media"),
    Role("brand", "Brand Marketing", "employer brand|employer branding"),
    Role("communications", "Communications"),
    Role("pr", "Public Relations"),
    Role("sales", "Sales", "sales development|account executive|inside sales"),
    Role("presales", "Sales Engineering", "technical sales|pre sales|presales"),
    Role("business_dev", "Business Development"),
    Role("partners", "Partnerships"),
    Role("success", "Customer Success"),
    Role("support", "Customer Support", "technical support"),
    Role("finance", "Finance"),
    Role("finance_analyst", "Financial Analyst", "financial analysis"),
    Role("investment_banking", "Investment Banking", "investment due diligence"),
    Role("corporate_finance", "Corporate Finance"),
    Role("fpa", "FP&A", "financial planning and analysis"),
    Role("accounting", "Accounting", "accountant|bookkeeping|accounts payable"),
    Role("audit", "Audit", "auditing"),
    Role("tax", "Tax", "taxation"),
    Role("investments", "Investment Analyst"),
    Role("risk", "Risk Analyst"),
    Role("actuarial", "Actuarial"),
    Role("economics", "Economics Research"),
    Role("operations", "Operations"),
    Role("supply", "Supply Chain", "sourcing|purchasing"),
    Role("procurement", "Procurement"),
    Role("logistics", "Logistics"),
    Role("hr", "Human Resources", "hr|human resource management|human resource|hr operations|people and culture|human capital"),
    Role("recruiting", "Talent Acquisition", "recruiting|recruitment|early talent|talent operations"),
    Role("people", "People Operations", "people ops"),
    Role("legal", "Legal", "law clerk|law intern|legal services|legal research|general counsel|paralegal"),
    Role("compliance", "Compliance"),
    Role("biology", "Biology Research", "biology|biological research|molecular biology|ecology research|biological sciences"),
    Role("clinical", "Clinical Research"),
    Role("bioinformatics", "Bioinformatics"),
    Role("biotech", "Biotech Research", "biotechnology"),
    Role("pharma", "Pharmaceutical Research"),
    Role("lab", "Lab Research", "laboratory research"),
    Role("public_health", "Public Health"),
    Role("epidemiology", "Epidemiology"),
    Role("policy", "Policy", "public policy|policy analysis"),
    Role("government", "Government Affairs"),
    Role("planning", "Urban Planning"),
    Role("education", "Education Program"),
    Role("instruction", "Instructional Design"),
    Role("nonprofit", "Nonprofit Program"),
    Role("impact", "Social Impact"),
    Role("journalism", "Journalism"),
    Role("editorial", "Editorial"),
    Role("video", "Video Production"),
    Role("sustainability", "Sustainability"),
    Role("esg", "ESG"),
    Role("environmental_research", "Environmental Research"),
    Role("energy", "Energy Analyst"),
)

BY_ID = {r.id: r for r in ROLES}


def _words(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.casefold()))


def _aliases() -> dict[str, str]:
    aliases = {}
    for role in ROLES:
        names = [role.label, *role.aliases.split("|")]
        if role.label.endswith(" Engineering"):
            names.append(role.label.removesuffix("ing"))
        elif role.label.endswith(" Engineer"):
            names.append(role.label + "ing")
        for name in names:
            if name:
                aliases[_words(name)] = role.id
    return aliases


_ALIASES = _aliases()
_NAMES = re.compile(r"\b(?:" + "|".join(sorted(_ALIASES, key=len, reverse=True)) + r")\b")
_UMBRELLAS = {
    "software": {"frontend", "backend", "mobile", "full_stack", "ios", "android", "embedded", "firmware",
                 "embedded_systems", "qa", "quality", "automation", "infra", "devops", "platform", "security",
                 "sre", "cloud", "data_engineering", "ml", "ai"},
    "mobile": {"ios", "android"}, "sales": {"analyst", "presales", "sales_ops"},
    "operations": {"sales_ops", "hr", "people", "revops", "analyst", "legal"},
    "finance": {"accounting", "tax", "audit"}, "tax": {"legal"},
}


def role_options() -> list[dict[str, str]]:
    return [{"id": r.id, "label": r.label + " Intern"} for r in ROLES]


def title_ids(title: str) -> tuple[str, ...]:
    """Prefer a concrete specialty over its parent in a single composite title."""
    words = _words(title)
    ids = list(dict.fromkeys(_ALIASES[m[0]] for m in _NAMES.finditer(words)))
    return tuple(k for k in ids if not _UMBRELLAS.get(k, set()).intersection(ids))


def role_suggestions(goals: list[str]) -> list[str]:
    """Only called on explicit objectives and title headers. Never adds a parent role."""
    found = {}
    for goal in goals:
        # Handle shared trailing nouns such as 'backend and frontend engineering'.
        goal = re.sub(r"\b(data|analytics|ml|ai|platform)(?=(?:,| and | or |/).{0,44}\bengineer(?:ing)?\b)",
                      r"\1 engineering", goal, flags=re.I)
        positive = re.split(r"\b(?:but not|excluding|except|not interested in|without)\b", goal, flags=re.I)[0]
        # An enumerated goal can intentionally include the parent. Keep
        # punctuation in a single title ("Software Engineer, iOS") intact.
        separator = (
            r"(?<=intern)\s+(?:and|or)\s+|(?<=internship)\s+(?:and|or)\s+"
            r"|(?<=software)(?:,\s*|\s+(?:and|or)\s+)(?=(?:front.?end|back.?end|platform|mobile|embedded)\b)"
        )
        parts = re.split(separator, positive, flags=re.I)
        for part in parts:
            for key in title_ids(part):
                found[key] = BY_ID[key].label + " Intern"
    return list(found.values())


def goal_id(title: str) -> str | None:
    if title in BY_ID:
        return title
    keys = title_ids(title)
    return keys[0] if keys else None
