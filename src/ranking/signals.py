"""Text signals shared by the baseline and feedback rankers."""

from __future__ import annotations

import re


# Keep ambiguous words (Go, R, Excel, etc.) out of free-text matching.
SKILLS = {
    "python", "sql", "java", "javascript", "typescript", "c++", "c#", "rust",
    "kotlin", "scala", "matlab", "bash", "html", "css", "react", "node.js",
    "fastapi", "django", "graphql", "rest apis", "software engineering",
    "aws", "azure", "google cloud", "docker", "kubernetes", "linux", "git",
    "ci/cd", "terraform", "airflow", "spark", "kafka", "postgresql", "mongodb",
    "redis", "distributed systems", "embedded systems",
    "pytorch", "tensorflow", "scikit-learn", "pandas", "numpy", "machine learning",
    "deep learning", "generative ai", "natural language processing", "computer vision",
    "recommendation systems", "llm", "vlm", "simulation", "data analysis", "statistics",
    "data visualization", "a/b testing", "etl", "tableau", "power bi", "google analytics",
    "market research", "financial modeling", "accounting", "valuation", "risk management",
    "figma", "user research", "wireframing", "prototyping", "seo", "email marketing",
    "content strategy", "brand strategy", "social media strategy", "clinical research",
    "bioinformatics", "biostatistics", "epidemiology", "policy analysis", "legal research",
}

SKILL_ALIASES = {
    "ml": "machine learning",
    "machine-learning": "machine learning",
    "torch": "pytorch",
    "pytorch lightning": "pytorch",
    "stats": "statistics",
    "statistical analysis": "statistics",
    "recsys": "recommendation systems",
    "recommender systems": "recommendation systems",
    "recommendation system": "recommendation systems",
    "recommendation engine": "recommendation systems",
    "analytics": "data analysis",
    "software engineer": "software engineering",
    "software engineering intern": "software engineering",
    "software development": "software engineering",
    "vision language model": "vlm",
    "vision language models": "vlm",
    "large language model": "llm",
    "large language models": "llm",
    "llms": "llm",
    "vlms": "vlm",
    "nlp": "natural language processing",
    "sklearn": "scikit-learn",
    "pyspark": "spark",
    "postgres": "postgresql",
    "nodejs": "node.js",
    "react.js": "react",
    "rest api": "rest apis",
}

# Match once, longest phrase first. Replacing substrings in sequence can turn
# "laws" into AWS, "enrollment" into LLM, or "pytorch" into "pypytorch".
_SKILL_PATTERN = re.compile(
    r"(?<!\w)(?:"
    + "|".join(re.escape(term) for term in sorted(SKILLS.union(SKILL_ALIASES), key=len, reverse=True))
    + r")(?!\w)"
)


def canonical_skill(skill: str) -> str:
    normalized = " ".join(skill.lower().split())
    # In a job description, "CV" often refers to a document, not a skill.
    if normalized == "cv":
        return "computer vision"
    return SKILL_ALIASES.get(normalized, normalized)


def extract_skills(text: str) -> set[str]:
    normalized = " ".join(text.lower().split())
    return {SKILL_ALIASES.get(term, term) for term in _SKILL_PATTERN.findall(normalized)}


def normalize_words(text: str) -> str:
    """Pad words for exact phrase checks across common ATS separators."""
    words = re.findall(r"\w+(?:&\w+)?", text.lower())
    return " " + " ".join(words) + " "


def role_tokens(text: str) -> set[str]:
    text = re.sub(r"\bco[- ]?op\b", " ", text.lower())
    words = normalize_words(text).replace(" ml ", " machine learning ")
    words = words.replace(" data science ", " data scientist ")
    words = words.replace(" front end ", " frontend ").replace(" back end ", " backend ")
    return {
        "engineer" if word in {"developer", "engineering"} else word
        for word in words.split()
        if word not in {"intern", "internship", "summer", "fall", "winter", "spring", "and", "in"}
        and not word.isdigit()
    }
