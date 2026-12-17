"""Audit fictional resumes on a fixed job panel. No personal files or external services."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from scripts.evaluate_resume_relevance import AS_OF
from src.preprocessing.job_parser import load_all_job_postings
from src.preprocessing.profile_parser import normalize_candidate_profile
from src.preprocessing.resume_parser import extract_resume_text, parse_resume_file
from src.ranking.pipeline import build_shortlist
from src.ranking.signals import canonical_skill, canonical_skill_v4

FIXTURES = ROOT / "tests/fixtures/general_resumes"


def fixtures(name: str) -> list[dict]:
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


def reference_profile(case: dict, imported: dict) -> dict:
    """Supply the independently written target fields. Keep the same project cards."""
    status = {None: "unknown", True: "required", False: "not_required"}[case["sponsorship"]]
    return dict(imported, preferred_roles=[case["role"]], major=case["major"], majors=[case["major"]],
                sponsorship_status=status,
                degree_level=case["degree"], grad_date=case["graduation"],
                sponsorship_need=bool(case["sponsorship"]), extracted_skills=case["skills"])


def extraction(case: dict, imported: dict) -> dict:
    canonical = canonical_skill_v4 if "sponsorship_status" in imported else canonical_skill
    expected = {canonical(s) for s in case["skills"]}
    found = {canonical(s) for s in imported["extracted_skills"]}
    targets = {case["role"], *case.get("role_aliases", [])}
    roles = set(imported["preferred_roles"])
    # A default false flag is not proof that "no sponsorship" was extracted.
    sponsorship = next((s["value"] for s in imported["suggestions"]["profile_flags"]
                        if s["field"] == "sponsorship_need"), None)
    return {
        "degree": imported["degree_level"] == case["degree"],
        "major": imported["major"] == case["major"],
        "graduation": imported["grad_date"] == case["graduation"],
        "skills_found": len(expected & found),
        "skills_expected": len(expected),
        "missing_skills": sorted(expected - found),
        "role_found": bool(roles & targets) if case["explicit_role"] else None,
        "exact_role": len(roles) == 1 and roles <= targets if case["explicit_role"] else None,
        "complete_fields": bool(imported["degree_level"] and imported["majors"] and imported["grad_date"]
                                and len(found) >= 3),
        "unexpected_roles": sorted(roles - targets if case["explicit_role"] else roles),
        "sponsorship": sponsorship == case["sponsorship"] if case["sponsorship"] is not None else None,
        "projects": len(imported["projects"]),
    }


def assess(profile: dict, jobs: list[dict], targets: set[str]) -> dict:
    profile = normalize_candidate_profile(dict(profile, profile_id="fictional", resume_text=""))
    run = build_shortlist(profile, jobs, applyable_only=True, now=AS_OF)
    by_fit = sorted(run.scored_jobs, key=lambda x: (-x["score"], x["job_id"]))
    visible = run.visible_jobs

    def hits(rows):
        return sum(j["job_id"] in targets for j in rows[:3]) if targets else None

    return {
        "fit_hits": hits(by_fit),
        "recommended_hits": hits(visible),
        "shown": min(3, len(visible)),
        "apply_now": sum(row["priority_band"] == "A" for row in visible),
        "apply_now_unmatched": sum(row["priority_band"] == "A" and row["job_id"] not in targets
                                   for row in visible),
        "fit_top": [row["job_id"] for row in by_fit[:3]],
        "recommended_top": [row["job_id"] for row in visible[:3]],
    }


def evaluate_public(directory: Path, version: str = 'v3') -> list[dict]:
    """Match public career-center samples by digest. Report fields without exporting text."""
    records = fixtures("university")
    samples = {r["sha256"]: r["id"] for r in records}
    parsed = {}
    words = {}
    for path in directory.iterdir():
        if path.suffix.lower() not in (".pdf", ".docx") or not path.is_file():
            continue
        raw = path.read_bytes()
        if key := samples.get(hashlib.sha256(raw).hexdigest()):
            parsed[key] = parse_resume_file(path.name, raw, version=version)
            words[key] = _words(extract_resume_text(path.name, raw))
    if missing := set(samples.values()) - parsed.keys():
        raise ValueError(f"Missing or revised university samples: {', '.join(sorted(missing))}")

    results = []
    for r in records:
        item = parsed[r["id"]]
        row = {"id": r["id"], "skills": len(item["extracted_skills"]), "projects": len(item["projects"])}
        if "compare_with" in r:
            pdf = parsed[r["compare_with"]]
            left, right = words[r["compare_with"]], words[r["id"]]
            row.update(
                pdf=r["compare_with"],
                same_word_counts=left == right,
                same_skills=set(pdf["extracted_skills"]) == set(item["extracted_skills"]),
                same_project_count=len(pdf["projects"]) == len(item["projects"]),
                same_projects=pdf["projects"] == item["projects"],
                same_education=all(pdf[k] == item[k] for k in ("degree_level", "major", "grad_date")),
            )
        else:
            row.update(
                degree=item["degree_level"] == r["degree"],
                major=item["major"] == r["major"] if r["major"] else None,
                graduation=item["grad_date"] == r["graduation"] if r["graduation"] else None,
                unexpected_date=not r["graduation"] and bool(item["grad_date"]),
            )
        results.append(row)
    return results


def _words(text: str) -> Counter:
    return Counter(re.findall(r"\w+", text.lower()))


def evaluate(directory: Path | None, version: str = "v3") -> list[dict]:
    labels = fixtures("jobs")
    jobs = []
    if directory is not None:
        available = {j["job_id"]: j for j in load_all_job_postings(directory, now=AS_OF)}
        if missing := {j["job_id"] for j in labels} - available.keys():
            raise ValueError(f"Missing {len(missing)} labeled postings. Use the December 16 snapshot.")
        jobs = [available[row["job_id"]] for row in labels]

    rows = []
    for group in ("tech", "other"):
        for case in fixtures(group):
            parsed = parse_resume_file("fictional.txt", case["text"].encode(), version=version)
            parsed["ranking_version"] = version
            targets = {row["job_id"] for row in labels if case["id"] in row["fields"]}
            row = {"id": case["id"], "group": group, "targets": len(targets),
                   "extraction": extraction(case, parsed)}
            if jobs:
                # This diagnostic deliberately accepts incomplete parses. It measures how
                # much signal is lost before ranking, not whether the UI can submit them.
                row["parsed"] = assess(parsed, jobs, targets)
                row["target_only"] = assess(dict(parsed, preferred_roles=[case["role"]]), jobs, targets)
                row["reference"] = assess(reference_profile(case, parsed), jobs, targets)
            rows.append(row)
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs-dir", type=Path, default=ROOT / "data/acquired/jobs")
    parser.add_argument("--parse-only", action="store_true", help="No job snapshot required.")
    parser.add_argument("--public-dir", type=Path, help="Also check the 25 university samples in this folder.")
    parser.add_argument("--version", choices=["v3", "v4"], default="v3")
    args = parser.parse_args()
    report = {"fictional": evaluate(None if args.parse_only else args.jobs_dir, args.version)}
    if args.public_dir:
        report["university"] = evaluate_public(args.public_dir, args.version)
    print(json.dumps(report, indent=2))
