from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List


def _normalize_text(text: str) -> str:
    """
    Convert text to lowercase and collapse extra whitespace.
    Example:
        "  Machine   Learning Intern " -> "machine learning intern"
    """
    return " ".join(text.lower().strip().split())


def _normalize_list(values: List[str]) -> List[str]:
    """Normalize a list of strings and drop empty values."""
    normalized = []
    for value in values:
        if isinstance(value, str) and value.strip():
            normalized.append(_normalize_text(value))
    return normalized


def _normalize_majors(profile: Dict[str, Any]) -> List[str]:
    majors = _normalize_list(profile.get("majors", []))
    if majors:
        return majors

    major = _normalize_text(profile.get("major", "other") or "other")
    return [major] if major else ["other"]


def _assessment_fields(profile: dict) -> dict:
    weeks = profile.get("available_weeks")
    if weeks is not None and (type(weeks) is not int or not 1 <= weeks <= 52):
        raise ValueError("available_weeks must be an integer between 1 and 52")
    prior = profile.get("prior_internship")
    if prior is not None and not isinstance(prior, bool):
        raise ValueError("prior_internship must be a boolean or null")
    term = str(profile.get("target_term") or "").strip()
    projects = profile.get("projects") or []
    if not isinstance(projects, list) or len(projects) > 40 or len(term) > 80:
        raise ValueError("Provide up to 40 projects and an internship term of at most 80 characters")
    cleaned = []
    for project in projects:
        if not isinstance(project, dict) or not all(isinstance(project.get(k), str) for k in ("title", "text")):
            raise ValueError("Each project requires a title and text")
        skills = project.get("skills", [])
        if not isinstance(skills, list):
            raise ValueError("Project skills must be a list")
        cleaned.append({"title": project["title"].strip(), "text": project["text"].strip(),
                        "skills": [s.strip() for s in skills if isinstance(s, str) and s.strip()]})
    countries = profile.get("authorized_countries", [])
    if not isinstance(countries, list):
        raise ValueError("authorized_countries must be a list")
    return {
        "projects": cleaned, "target_term": term, "available_weeks": weeks,
        "authorized_countries": [s.strip() for s in countries if isinstance(s, str) and s.strip()],
        "prior_internship": prior,
    }


def normalize_candidate_profile(profile: Dict[str, Any]) -> Dict[str, Any]:
    """
    Normalize a candidate profile dictionary so both file-based input
    and inline API payloads follow the same schema and rules.
    """
    version = profile.get("ranking_version", "v3")
    if version not in ("v3", "v4"):
        raise ValueError("ranking_version must be v3 or v4")
    if version == "v4":
        # Missing facts are valid in a saved draft. Never invent education
        # or infer authorization from a country, school or previous role.
        profile = dict({"resume_text": "", "degree_level": "", "grad_date": "",
                        "preferred_roles": [], "preferred_locations": [], "extracted_skills": [],
                        "sponsorship_need": False}, **profile)
    required_fields = [
        "profile_id",
        "resume_text",
        "degree_level",
        "grad_date",
        "preferred_roles",
        "preferred_locations",
        "sponsorship_need",
        "extracted_skills",
    ]

    missing_fields = [field for field in required_fields if field not in profile]
    if missing_fields:
        raise ValueError(f"Missing required profile fields: {missing_fields}")

    # Normalize the profile once so every downstream module sees consistent values.
    majors = _normalize_majors(profile)
    if version == "v4" and not _normalize_list(profile.get("majors", [])) and not str(profile.get("major") or "").strip():
        majors = []
    parsed_profile = {
        **_assessment_fields(profile),
        "profile_id": profile["profile_id"],
        "resume_text": profile["resume_text"],
        "degree_level": _normalize_text(profile["degree_level"]),
        "major": majors[0] if majors else "",
        "majors": majors,
        "grad_date": str(profile["grad_date"]).strip(),
        "preferred_roles": _normalize_list(profile.get("preferred_roles", [])),
        "preferred_locations": _normalize_list(profile.get("preferred_locations", [])),
        "target_industries": _normalize_list(profile.get("target_industries", [])),
        "sponsorship_need": bool(profile["sponsorship_need"]),
        "extracted_skills": _normalize_list(profile.get("extracted_skills", [])),
        "years_of_experience": profile.get("years_of_experience", 0),
        "notes": profile.get("notes", ""),
    }

    if version == "v4":
        from src.ranking.role_catalog import goal_id

        status = profile.get("sponsorship_status")
        if status is None:
            status = "required" if profile["sponsorship_need"] else "unknown"
        if status not in ("unknown", "required", "not_required"):
            raise ValueError("Invalid sponsorship_status")
        for key in ("strict_term", "include_adjacent"):
            if not isinstance(profile.get(key, False), bool):
                raise ValueError(f"{key} must be a boolean")
            parsed_profile[key] = profile.get(key, False)
        ids = [key for title in parsed_profile["preferred_roles"] if (key := goal_id(title))]
        parsed_profile.update(ranking_version=version, sponsorship_status=status,
                              sponsorship_need=status == "required", target_role_ids=list(dict.fromkeys(ids)))

    # This cached set makes repeated skill overlap checks cheaper and simpler.
    parsed_profile["skill_set"] = set(parsed_profile["extracted_skills"])
    return parsed_profile


def load_candidate_profile(file_path: str | Path, *, ranking_version: str | None = None) -> Dict[str, Any]:
    """
    Load a candidate profile JSON file and return a normalized dictionary
    that is easy to use for downstream scoring and ranking.
    """
    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(f"Candidate profile file not found: {path}")

    with path.open("r", encoding="utf-8") as f:
        profile = json.load(f)

    if ranking_version is not None:
        profile["ranking_version"] = ranking_version
    return normalize_candidate_profile(profile)
