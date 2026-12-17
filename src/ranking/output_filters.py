from __future__ import annotations

import re
from collections import Counter
from typing import Any, Dict, List

from src.ranking.semantics import DIRECT_ROLE_THRESHOLD


TITLE_TOKEN_ALIASES = {
    "ops": "operations",
    "engineering": "engineer",
}

_SHORTLIST_WINDOW = 10


def _normalize_text(value: Any) -> str:
    return " ".join(str(value or "").strip().lower().split())


def _optional_fields_match(left: Dict[str, Any], right: Dict[str, Any], field: str) -> bool:
    left_value = _normalize_text(left.get(field, ""))
    right_value = _normalize_text(right.get(field, ""))
    return not left_value or not right_value or left_value == right_value


def _title_tokens(title: str) -> set[str]:
    return {
        TITLE_TOKEN_ALIASES.get(token, token)
        for token in re.findall(r"[a-z0-9]+", _normalize_text(title))
    }


def _title_similarity(left_title: str, right_title: str) -> float:
    left_tokens = _title_tokens(left_title)
    right_tokens = _title_tokens(right_title)

    if not left_tokens or not right_tokens:
        return 0.0

    overlap = len(left_tokens & right_tokens)
    union = len(left_tokens | right_tokens)
    return overlap / union


def _looks_like_similar_result(existing: Dict[str, Any], candidate: Dict[str, Any]) -> bool:
    if existing.get("scoring_version") == "v4":
        # Location, season and function variants have their own conditions.
        if any(_normalize_text(existing.get(key)) != _normalize_text(candidate.get(key))
               for key in ("location", "role_id", "title")):
            return False
    if _normalize_text(existing.get("company", "")) != _normalize_text(candidate.get("company", "")):
        return False

    if not _optional_fields_match(existing, candidate, "source"):
        return False

    if not _optional_fields_match(existing, candidate, "source_site"):
        return False

    if not _optional_fields_match(existing, candidate, "employment_type"):
        return False

    if not _optional_fields_match(existing, candidate, "remote_status"):
        return False

    if not _optional_fields_match(existing, candidate, "team"):
        return False

    existing_application_url = _normalize_text(existing.get("application_url", ""))
    candidate_application_url = _normalize_text(candidate.get("application_url", ""))
    if (
        existing_application_url
        and candidate_application_url
        and existing_application_url == candidate_application_url
    ):
        return True

    existing_source_url = _normalize_text(existing.get("source_url", ""))
    candidate_source_url = _normalize_text(candidate.get("source_url", ""))
    if existing_source_url and candidate_source_url and existing_source_url == candidate_source_url:
        return True

    return _title_similarity(existing.get("title", ""), candidate.get("title", "")) >= 0.9


def suppress_similar_results(results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    # Keep only the highest-ranked item when multiple visible results look like
    # the same posting repeated across locations or duplicate feeds.
    accepted: List[Dict[str, Any]] = []

    for candidate in results:
        if any(_looks_like_similar_result(existing, candidate) for existing in accepted):
            continue
        accepted.append(candidate)

    return accepted


def _can_pass(candidate: dict, earlier: dict) -> bool:
    """Only break near ties, including ties caused by a priority ceiling."""
    role = candidate.get("component_scores", {}).get("role_score", 0)
    previous_role = earlier.get("component_scores", {}).get("role_score", 0)
    if (
        candidate["priority_band"] != earlier["priority_band"]
        or candidate.get("role_relation") != earlier.get("role_relation")
        or candidate["action_label"] != earlier["action_label"]
        or role < DIRECT_ROLE_THRESHOLD <= previous_role
        or (earlier["eligibility_status"] == "eligible" and candidate["eligibility_status"] != "eligible")
        or candidate["priority_score"] < earlier["priority_score"] - 4
        or candidate["score"] < earlier["score"] - 5
        or candidate.get("feedback_adjustment", 0) < earlier.get("feedback_adjustment", 0)
    ):
        return False
    deadline = earlier.get("days_to_deadline")
    other = candidate.get("days_to_deadline")
    return deadline is None or (other is not None and other <= deadline)


def diversify_companies(results: list[dict]) -> list[dict]:
    """Prefer less represented employers in the first ten, preserving all scores and rows."""
    ordered = results.copy()
    counts: Counter[str] = Counter()
    for slot in range(min(_SHORTLIST_WINDOW, len(ordered))):
        head = ordered[slot]
        if head.get("priority_band") not in {"A", "B", "C"}:
            break
        company = _normalize_text(head.get("company"))
        choice = slot
        # Consider only the next ten. Check every displaced row so a
        # lower-priority but stronger fit in the middle stays protected.
        seen = {company}
        if company and counts[company]:
            end = min(slot + 1 + _SHORTLIST_WINDOW, len(ordered))
            for index in range(slot + 1, end):
                candidate = ordered[index]
                key = _normalize_text(candidate.get("company"))
                if not key or key in seen:
                    continue
                seen.add(key)
                if counts[key] < counts[company] and all(
                    counts[key] <= counts[_normalize_text(previous.get("company"))]
                    and _can_pass(candidate, previous) for previous in ordered[slot:index]
                ):
                    choice, company = index, key
                    if counts[company] == 0:
                        break
        if choice != slot:
            ordered.insert(slot, ordered.pop(choice))
        counts[company] += 1
    return ordered


def filter_results_for_output(
    results: List[Dict[str, Any]],
    *,
    eligible_only: bool,
    applyable_only: bool,
    suppress_similar: bool = False,
) -> List[Dict[str, Any]]:
    # Keep only results that satisfy the selected visibility filters.
    filtered = results

    if eligible_only:
        filtered = [job for job in filtered if not job.get("blocking_issues")]

    if applyable_only:
        filtered = [job for job in filtered if job.get("action_label") != "Skip"]

    if suppress_similar:
        filtered = suppress_similar_results(filtered)

    return filtered


def truncate_results(results: List[Dict[str, Any]], top_k: int | None) -> List[Dict[str, Any]]:
    # Apply optional top-k truncation after visibility filtering.
    if top_k is None:
        return results
    return results[:top_k]
