from __future__ import annotations

import math
from collections import defaultdict
from datetime import datetime
from statistics import fmean
from typing import Any, Callable

from src.preprocessing.job_parser import REQUIRED_JOB_FIELDS
from src.preprocessing.profile_parser import normalize_candidate_profile
from src.ranking.baseline_scorer import rank_jobs
from src.ranking.output_filters import filter_results_for_output

HIGHER_IS_BETTER = {"precision_at_k", "ndcg_at_k", "eligibility_accuracy"}
LOWER_IS_BETTER = {"blocked_shortlist_rate", "non_internship_shortlist_rate"}
# Extend the original five-metric fixture format without changing its labels.
# Benchmarks can override these minima in their thresholds object.
AUDIT_MINIMA = {
    "apply_now_precision": 1.0,
    "strong_match_recall": 0.5,
    "score_pair_accuracy": 0.8,
}


def _dcg(grades: list[int]) -> float:
    return sum((2 ** grade - 1) / math.log2(index + 2) for index, grade in enumerate(grades))


def score_band(score: float) -> str:
    """Group base match scores for inspection, independently of action cutoffs."""
    if isinstance(score, bool) or not isinstance(score, (int, float)) or not 0 <= score <= 100:
        raise ValueError("Every base match score must be a finite number between 0 and 100")
    return "70-100" if score >= 70 else "40-<70" if score >= 40 else "0-<40"


def _audit_scores(
    ranked: list[dict], labels: dict[str, int], ineligible: set[str],
) -> tuple[dict[str, float | None], dict]:
    # Use independent eligibility judgments, never the ranker's own predictions,
    # to define the comparison pool. A mistaken blocker cannot hide a missed job.
    eligible = labels.keys() - ineligible
    relevant = {job_id for job_id in eligible if labels[job_id] >= 2}
    strong = {job_id for job_id in eligible if labels[job_id] == 3}
    actions = [job["job_id"] for job in ranked if job["action_label"] == "Apply Now"]
    false_positives = [job_id for job_id in actions if job_id not in relevant]
    missed = sorted(strong.difference(actions))

    buckets = defaultdict(list)
    positives, negatives = [], []
    for job in ranked:
        job_id = job["job_id"]
        score = job.get("score")
        band = score_band(score)
        if job_id in eligible:
            buckets[band].append((score, labels[job_id]))
            (positives if job_id in relevant else negatives).append(score)

    # Match is an ordinal signal. Separate relevant from less relevant openings
    # even if the action tier or priority score masks a bad base-score ordering.
    pair_count = len(positives) * len(negatives)
    wins = sum((pos > neg) + 0.5 * (pos == neg) for pos in positives for neg in negatives)
    metrics = {
        "apply_now_precision": (len(actions) - len(false_positives)) / max(1, len(actions)),
        "strong_match_recall": 1 - len(missed) / len(strong) if strong else None,
        "score_pair_accuracy": wins / pair_count if pair_count else None,
    }
    audit = {
        "apply_now_job_ids": actions,
        "apply_now_false_positives": false_positives,
        "missed_strong_matches": missed,
        "score_pair_count": pair_count,
        "eligible_score_bands": {
            band: {
                "count": len(pairs),
                "mean_score": fmean(score for score, _ in pairs),
                "mean_grade": fmean(grade for _, grade in pairs),
                "relevant_rate": fmean(grade >= 2 for _, grade in pairs),
            }
            for band, pairs in sorted(buckets.items())
        },
    }
    return metrics, audit


def evaluate_benchmark(benchmark: dict[str, Any], *, ranker: Callable = rank_jobs) -> dict[str, Any]:
    """Compare actual shortlists against independently specified fixture labels."""
    top_k = benchmark["top_k"]
    if type(top_k) is not int or top_k < 1:
        raise ValueError("top_k must be a positive integer")
    evaluated_at = datetime.fromisoformat(benchmark["evaluated_at"])
    if evaluated_at.tzinfo is None:
        raise ValueError("evaluated_at must include a timezone")
    jobs = [benchmark.get("job_defaults", {}) | job for job in benchmark["jobs"]]
    jobs_by_id = {job["job_id"]: job for job in jobs}
    if not jobs or len(jobs_by_id) != len(jobs):
        raise ValueError("Benchmark jobs must be nonempty and have unique IDs")
    if any(not set(REQUIRED_JOB_FIELDS).issubset(job) or type(job.get("is_internship")) is not bool for job in jobs):
        raise ValueError("Benchmark jobs require complete job fields and an explicit internship label")
    thresholds = {**benchmark["thresholds"]}
    for metric, minimum in AUDIT_MINIMA.items():
        thresholds.setdefault(metric, minimum)
    higher_metrics = HIGHER_IS_BETTER | AUDIT_MINIMA.keys()
    if set(thresholds) != higher_metrics | LOWER_IS_BETTER or any(not 0 <= value <= 1 for value in thresholds.values()):
        raise ValueError("Provide the five original metric thresholds and only known metrics between 0 and 1")
    profiles = benchmark["profiles"]
    if not profiles or len({profile["profile_name"] for profile in profiles}) != len(profiles):
        raise ValueError("Benchmark profiles must be nonempty and unique")

    reports, failures = [], []
    for case in profiles:
        name = case["profile_name"]
        labels = case["relevance"]
        ineligible = set(case["ineligible_job_ids"])
        if set(labels) != set(jobs_by_id) or not ineligible.issubset(jobs_by_id):
            raise ValueError(f"Incomplete or unknown labels for {name}")
        if any(type(grade) is not int or not 0 <= grade <= 3 for grade in labels.values()):
            raise ValueError("Relevance grades must be integers from 0 to 3")
        profile = normalize_candidate_profile(benchmark["candidate_profiles"][name])
        ranked = ranker(profile, jobs, now=evaluated_at)
        if len(ranked) != len(jobs) or {job["job_id"] for job in ranked} != set(jobs_by_id):
            raise ValueError("Ranker must return every benchmark job exactly once")
        shortlist = filter_results_for_output(ranked, eligible_only=True, applyable_only=True)[:top_k]
        ids = [job["job_id"] for job in shortlist]
        grades = [labels[job_id] for job_id in ids]
        ideal = sorted((grade for job_id, grade in labels.items() if job_id not in ineligible), reverse=True)[:top_k]
        ideal_dcg = _dcg(ideal)
        audit_metrics, audit = _audit_scores(ranked, labels, ineligible)
        metrics = {
            "precision_at_k": sum(grade >= 2 for grade in grades) / top_k,
            "ndcg_at_k": _dcg(grades) / ideal_dcg if ideal_dcg else 0.0,
            "eligibility_accuracy": sum(bool(job.get("blocking_issues")) == (job["job_id"] in ineligible) for job in ranked) / len(ranked),
            "blocked_shortlist_rate": sum(job_id in ineligible for job_id in ids) / max(len(ids), 1),
            "non_internship_shortlist_rate": sum(not jobs_by_id[job_id]["is_internship"] for job_id in ids) / max(len(ids), 1),
            **audit_metrics,
        }
        for metric, value in metrics.items():
            if value is None:  # No strong labels or no cross-class pairs in a custom fixture.
                continue
            threshold = thresholds[metric]
            if (value < threshold if metric in higher_metrics else value > threshold):
                failures.append({"profile_name": name, "metric": metric, "actual": value, "threshold": threshold})
        eligibility_errors = [job["job_id"] for job in ranked if bool(job.get("blocking_issues")) != (job["job_id"] in ineligible)]
        reports.append({
            "profile_name": name, "metrics": metrics, "shortlist_job_ids": ids,
            "eligibility_errors": eligibility_errors, **audit,
        })

    macro = {}
    for metric in thresholds:
        values = [report["metrics"][metric] for report in reports if report["metrics"][metric] is not None]
        macro[metric] = fmean(values) if values else None
    return {
        "benchmark": benchmark["name"], "description": benchmark["description"],
        "evaluated_at": evaluated_at.isoformat(), "top_k": top_k,
        "job_count": len(jobs), "judgment_count": len(jobs) * len(reports),
        "macro_metrics": macro,
        "profiles": reports, "thresholds": thresholds, "failures": failures, "passed": not failures,
    }
