"""Audit fictional resumes and optional private cases on a fixed, labeled job panel."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from src.preprocessing.job_parser import load_all_job_postings
from src.preprocessing.profile_parser import normalize_candidate_profile
from src.preprocessing.resume_parser import parse_resume_file
from src.ranking.baseline_scorer import rank_jobs
from src.ranking.signals import canonical_skill, canonical_skill_v4

FIXTURES = ROOT / "tests/fixtures/resume_audit"
AS_OF = datetime.fromisoformat("2026-12-16T22:17:00+00:00")


def _panel(directory: Path) -> tuple[dict, dict, list[dict]]:
    profiles = json.loads((FIXTURES / "profiles.json").read_text(encoding="utf-8"))
    labels = json.loads((FIXTURES / "role_labels.json").read_text(encoding="utf-8"))
    fields = {row["job_id"]: set(row["fields"]) for row in labels}
    if len(fields) != len(labels) or any(targets - profiles.keys() for targets in fields.values()):
        raise ValueError("Duplicate job ID or unknown target in the evaluation panel")
    available = {job["job_id"]: job for job in load_all_job_postings(directory, now=AS_OF)}
    if missing := fields.keys() - available.keys():
        raise ValueError(f"Missing {len(missing)} labeled postings. Use the December 16 snapshot.")
    jobs = [available[job_id] for job_id in fields]
    return profiles, fields, jobs


def _ranking(profile: dict, relevant: set[str], jobs: list[dict]) -> dict:
    normalized = normalize_candidate_profile({**profile, "profile_id": "audit"})
    ranked = rank_jobs(normalized, jobs, now=AS_OF)
    by_fit = sorted(ranked, key=lambda item: (-item["score"], item["job_id"]))
    return {
        "fit_hits": sum(x["job_id"] in relevant for x in by_fit[:3]),
        "rank_hits": sum(x["job_id"] in relevant for x in ranked[:3]),
        "fit_top_three": [x["job_id"] for x in by_fit[:3]],
        "rank_top_three": [x["job_id"] for x in ranked[:3]],
    }


def _imported(detected: dict) -> dict:
    # Model accepting the structured suggestions and all project cards on
    # an empty form. The raw PDF body is never the saved background field.
    return {**detected, "resume_text": ""}


def evaluate(directory: Path, version: str = "v3") -> list[dict]:
    profiles, fields, jobs = _panel(directory)
    results = []
    canonical = canonical_skill_v4 if version == "v4" else canonical_skill
    for field, reference in profiles.items():
        reference = dict(reference, ranking_version=version)
        path = FIXTURES / f"{field}.txt"
        detected = parse_resume_file(path.name, path.read_bytes(), version=version)
        detected["ranking_version"] = version
        skills = {canonical(s) for s in reference["extracted_skills"]}
        found = {canonical(s) for s in detected["extracted_skills"]}
        relevant = {key for key, targets in fields.items() if field in targets}
        result = {
            "field": field,
            "skills_found": len(skills & found),
            "skills_expected": len(skills),
            "degree_correct": detected["degree_level"] == reference["degree_level"],
            "primary_major_correct": detected["major"] == reference["major"],
            "graduation_correct": detected["grad_date"] == reference["grad_date"],
        }
        result["roles_found"] = len(set(reference["preferred_roles"]) & set(detected["preferred_roles"]))
        result["roles_expected"] = len(reference["preferred_roles"])
        result["structured"] = _ranking({**reference, "resume_text": ""}, relevant, jobs)
        result["with_text"] = _ranking({**reference, "resume_text": detected["resume_text"]}, relevant, jobs)
        result["imported"] = _ranking(_imported(detected), relevant, jobs)
        results.append(result)
    return results


def evaluate_private(directory: Path, resumes: Path, checks: Path, version: str = "v3") -> list[dict]:
    """Only emit panel IDs, counters and failed field names, never personal values."""
    profiles, fields, jobs = _panel(directory)
    cases = json.loads(checks.read_text(encoding="utf-8"))
    if not isinstance(cases, list) or not cases:
        raise ValueError("Provide at least one local audit case")
    results = []
    for index, case in enumerate(cases, 1):
        field = case["field"]
        if field not in profiles:
            raise ValueError(f"Unknown target field for local case {index}")
        matches = [p for p in resumes.iterdir() if p.is_file() and p.match(case["pattern"])]
        if len(matches) != 1:
            raise ValueError(f"Local case {index} must select exactly one resume")
        path = matches[0]
        parsed = parse_resume_file(path.name, path.read_bytes(), version=version)
        parsed["ranking_version"] = version
        expected = case["expected"]
        failed = [name for name, value in expected.items() if name not in parsed or parsed[name] != value]
        if len(parsed["projects"]) < case.get("min_projects", 0):
            failed.append("projects")
        relevant = {key for key, targets in fields.items() if field in targets}
        metrics = _ranking(_imported(parsed), relevant, jobs)
        if metrics["fit_hits"] < case.get("min_fit_hits", 0):
            failed.append("fit_hits")
        if metrics["rank_hits"] < case.get("min_rank_hits", 0):
            failed.append("rank_hits")
        results.append({"case": index, "field": field, "failures": failed, **metrics})
    return results


def regression_failures(rows: list[dict]) -> list[str]:
    errors = []
    for row in rows:
        for key in ("degree_correct", "primary_major_correct", "graduation_correct"):
            if not row[key]:
                errors.append(f"{row['field']}/{key}")
        for key in ("skills", "roles"):
            if row[f"{key}_found"] < row[f"{key}_expected"]:
                errors.append(f"{row['field']}/{key}")
    # V2 reference profile baseline. Keep the input and ranking gates separate.
    for mode in ("with_text", "imported"):
        if sum(row[mode]["fit_hits"] for row in rows) < 19:
            errors.append(f"{mode}/fit_hits")
        if sum(row[mode]["rank_hits"] for row in rows) < 20:
            errors.append(f"{mode}/rank_hits")
    return errors


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs-dir", type=Path, default=ROOT / "data/acquired/jobs")
    parser.add_argument("--local-checks", type=Path, help="Explicit opt-in to a private audit manifest.")
    parser.add_argument("--resume-dir", type=Path, default=ROOT / "data/sample_resume")
    parser.add_argument("--version", choices=("v3", "v4"), default="v3")
    parser.add_argument("--check", action="store_true", help="Fail on an input or ranking regression.")
    args = parser.parse_args()
    rows = evaluate(args.jobs_dir, args.version)
    errors = regression_failures(rows)
    result = rows
    if args.local_checks:
        local = evaluate_private(args.jobs_dir, args.resume_dir, args.local_checks, args.version)
        result = {"synthetic": rows, "local": local}
        errors.extend(f"local/{r['case']}/{field}" for r in local for field in r["failures"])
    print(json.dumps(result, indent=2))
    if args.check and errors:
        raise SystemExit("Failed checks: " + ", ".join(errors))
