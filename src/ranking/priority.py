"""Application priority is a policy over fit, constraints, timing and feedback."""

from __future__ import annotations

from datetime import datetime
from math import ceil

from src.ranking.eligibility import SPONSORSHIP_UNKNOWN


REVIEW_CEILING = 69


def priority(
    match: float, *, location: str, freshness: float, deadline: datetime | None,
    now: datetime, verification: list[str], confidence: str, blocked: bool,
    relevant: bool, strong_evidence: bool, require_verified: bool = False,
) -> dict:
    days = ceil((deadline - now).total_seconds() / 86400) if deadline else None
    factors = {
        "location": {"open": 0, "matched": 3, "mismatch": -6, "unknown": -2}[location],
        "freshness": round(4 * (freshness - 0.5), 2),
        "deadline": 4 if days is not None and 0 < days <= 7 else 0,
        "verification": -min(12, 4 * len(verification)),
        "confidence": {"high": 0, "medium": -2, "low": -5}[confidence],
    }
    # Personalization can move a role within its evidence ceiling. It cannot
    # make an ineligible job actionable or waive missing qualifications.
    limits = []
    if blocked:
        limits.append("An eligibility requirement rules out this application.")
    elif not relevant:
        limits.append("The posting lacks evidence of work in your target fields.")
    else:
        if not strong_evidence:
            limits.append("The role or required skills lack enough supporting evidence for Apply Now.")
        if confidence == "low":
            limits.append("Too few qualifications could be assessed reliably.")
        if match < 60:
            limits.append("Apply Now requires a match of at least 60 points.")
        if location == "mismatch":
            limits.append("The workplace falls outside your location preferences.")
        if verification and (require_verified or any(issue != SPONSORSHIP_UNKNOWN for issue in verification)):
            limits.append("Check the outstanding eligibility requirements before applying.")
    ceiling = 0 if blocked or not relevant else REVIEW_CEILING if limits else 100
    value = max(0.0, min(float(ceiling), match + sum(factors.values())))
    return {
        "priority_factors": factors, "priority_ceiling": ceiling, "priority_limit_reasons": limits,
        "application_deadline": deadline.isoformat() if deadline else None,
        "days_to_deadline": days,
        **priority_label(value),
    }


def priority_label(value: float) -> dict:
    value = round(value, 2)
    if value >= 70:
        band, label = "A", "Apply Now"
    elif value >= 55:
        band, label = "B", "Apply Later"
    elif value >= 35:
        band, label = "C", "Apply Later"
    else:
        band, label = "D", "Skip"
    return {"priority_score": value, "priority_band": band, "action_label": label}
