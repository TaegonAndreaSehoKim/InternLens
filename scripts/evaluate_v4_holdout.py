"""Compare V3 and V4 on new resumes and employers absent from development panels."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from scripts.evaluate_general_resumes import AS_OF, FIXTURES, extraction, fixtures
from src.preprocessing.job_parser import load_all_job_postings
from src.preprocessing.profile_parser import normalize_candidate_profile
from src.preprocessing.resume_parser import parse_resume_file
from src.ranking.pipeline import build_shortlist, snapshot_id
from src.ranking.role_catalog import CATALOG_VERSION


def split_jobs(development: list[dict], later: list[dict]) -> list[dict]:
    panel = fixtures("jobs")
    for name in ("role_labels", "data_labels"):
        panel += json.loads((FIXTURES.parent / f"resume_audit/{name}.json").read_text(encoding="utf-8"))
    lookup = {job["job_id"]: job for job in development}
    ids = {row["job_id"] for row in panel}
    if not ids <= lookup.keys():
        raise ValueError("Incomplete development snapshot")
    employers = {lookup[key]["company"].strip().casefold() for key in ids}
    return [j for j in later if j["job_id"] not in ids and j["company"].strip().casefold() not in employers]


def run_case(case, jobs, instant, version):
    parsed = parse_resume_file("fictional.txt", case["text"].encode(), version=version)
    fields = extraction(case, parsed)
    # Controlled comparison. Supply the intended role in both versions, even
    # for a header without a stated goal. Include only parsed qualifications.
    profile = normalize_candidate_profile(dict(parsed, profile_id="audit", ranking_version=version,
                                               preferred_roles=[case["role"]], resume_text=""))
    run = build_shortlist(profile, jobs, applyable_only=True, suppress_similar_results=True,
                          top_k=3, now=instant)
    return {"extraction": fields, "top": [j["job_id"] for j in run.results],
            "immediate": [j["job_id"] for j in run.visible_jobs if j["priority_band"] == "A"],
            "blocked": [j["job_id"] for j in run.scored_jobs if j["blocking_issues"]]}


def compare(development: Path, snapshot: Path):
    manifest = json.loads((snapshot / "report.json").read_text(encoding="utf-8"))
    instant = datetime.fromisoformat(manifest["started_at"])
    if instant <= AS_OF:
        raise ValueError("Use a snapshot acquired after the development cutoff")
    initial = load_all_job_postings(development, now=AS_OF)
    jobs = split_jobs(initial, load_all_job_postings(snapshot / "jobs", now=instant))
    if not jobs:
        raise ValueError("No new employers remain after excluding the development panels")
    rows = []
    for case in fixtures("holdout"):
        row = {"id": case["id"], "field": case["field"]}
        for version in ("v3", "v4"):
            row[version] = run_case(case, jobs, instant, version)
        rows.append(row)
    return {"as_of": instant.isoformat(), "catalog": CATALOG_VERSION,
            "resumes_sha256": hashlib.sha256((FIXTURES / "holdout.json").read_text(encoding="utf-8").encode()).hexdigest(),
            "development_id": snapshot_id(initial), "jobs_id": snapshot_id(jobs),
            "jobs": len(jobs), "companies": len({j["company"].casefold() for j in jobs}), "rows": rows}


def summarize(comparison, judgments, version):
    if comparison["jobs_id"] != judgments["jobs_id"]:
        raise ValueError("Judgments belong to a different snapshot")
    for key in ("development_id", "resumes_sha256", "as_of"):
        if key in judgments and comparison.get(key) != judgments[key]:
            raise ValueError(f"Changed evaluation input ({key})")
    rows = comparison["rows"]
    if {row["field"] for row in rows} != set(judgments["fields"]):
        raise ValueError("Judgments must cover every role")
    if any(type(g) is not int or g not in (0, 1, 2) for values in judgments["fields"].values() for g in values.values()):
        raise ValueError("Use grades 0, 1 or 2")
    counts = {"direct": 0, "partial": 0, "irrelevant": 0, "empty": 0, "no_supply": 0,
              "immediate": 0, "wrong_immediate": 0, "available": 0, "found": 0,
              "available_jobs": 0, "shown_jobs": 0}
    for row in rows:
        scores = row[version]
        grades = judgments["fields"][row["field"]]
        if 2 not in grades.values():
            counts["no_supply"] += 1
        # A consistent, conservative proxy until eligibility is separately adjudicated.
        # Neither version can improve its denominator by blocking more roles.
        excluded = set(row["v3"]["blocked"]) | set(row["v4"]["blocked"])
        available = {key for key, g in grades.items() if g == 2 and key not in excluded}
        counts["available_jobs"] += len(available)
        counts["shown_jobs"] += len(available.intersection(scores["top"]))
        if available:
            counts["available"] += 1
            counts["found"] += bool(available.intersection(scores["top"]))
        counts["empty"] += 3 - len(scores["top"])
        for key in scores["top"]:
            counts[("irrelevant", "partial", "direct")[grades.get(key, 0)]] += 1
        for key in scores["immediate"]:
            counts["immediate"] += 1
            counts["wrong_immediate"] += grades.get(key, 0) != 2 or key in scores["blocked"]
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--development", type=Path, default=ROOT / "data/acquired/jobs")
    parser.add_argument("--snapshot", type=Path, required=True, help="Later acquisition directory (jobs + report.json)")
    parser.add_argument("--judgments", type=Path, help="Independent exhaustive duty judgments for this snapshot.")
    args = parser.parse_args()
    results = compare(args.development, args.snapshot)
    if args.judgments:
        labels = json.loads(args.judgments.read_text(encoding="utf-8"))
        results["summary"] = {v: summarize(results, labels, v) for v in ("v3", "v4")}
    print(json.dumps(results, indent=2))
