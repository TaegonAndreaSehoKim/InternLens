from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.append(str(PROJECT_ROOT))

from src.preprocessing.job_parser import load_all_job_postings
from src.preprocessing.profile_parser import load_candidate_profile
from src.ranking.feedback_reranker import load_feedback_profile
from src.ranking.pipeline import build_shortlist


def parse_args() -> argparse.Namespace:
    # Parse command-line arguments for baseline ranking runs.
    parser = argparse.ArgumentParser(description="Run the InternLens baseline ranking pipeline.")
    parser.add_argument(
        "--profile-path",
        default="data/processed/candidate_profile_example.json",
        help="Path to the candidate profile JSON file, relative to the project root.",
    )
    parser.add_argument(
        "--jobs-dir",
        default="data/sample_jobs",
        help="Path to the directory containing job posting JSON files, relative to the project root.",
    )
    parser.add_argument(
        "--feedback-path",
        default=None,
        help="Optional path to a feedback JSON file, relative to the project root.",
    )
    parser.add_argument(
        "--output-dir",
        default="outputs",
        help="Directory where JSON and CSV outputs should be written, relative to the project root.",
    )
    parser.add_argument(
        "--top-k",
        type=int,
        default=None,
        help="Optional number of results to print and export after filtering.",
    )
    parser.add_argument(
        "--eligible-only",
        action="store_true",
        help="Show and export only jobs with no blocking issues.",
    )
    parser.add_argument(
        "--applyable-only",
        action="store_true",
        help="Show and export only jobs with action_label other than Skip.",
    )
    parser.add_argument(
        "--suppress-similar-results",
        action="store_true",
        help="Suppress near-duplicate ranked jobs that look like the same posting.",
    )
    parser.add_argument("--ranking-version", choices=("v3", "v4"), help="Override the profile's ranking version.")
    parser.add_argument("--include-adjacent", action="store_true", help="Include adjacent V4 roles after direct matches.")
    parser.add_argument("--strict-term", action="store_true", help="Exclude conflicting internship terms in V4.")
    return parser.parse_args()


def _stringify_list(values: List[Any]) -> str:
    # Convert list-like values into a readable string for CSV export.
    if not values:
        return ""
    return " | ".join(str(value) for value in values)


def _feedback_explanations_to_text(job: Dict[str, Any]) -> str:
    # Flatten feedback explanation items into one readable string for CSV export.
    explanations = job.get("feedback_explanations") or []
    if not explanations:
        return ""

    parts: List[str] = []
    for item in explanations:
        parts.append(
            (
                f"{item.get('feedback_label', '')}:{item.get('source_job_title', '')}"
                f":sim={item.get('similarity', 0)}"
                f":adj={item.get('adjustment', 0)}"
            )
        )

    return " | ".join(parts)


def _export_results_json(results: List[Dict[str, Any]], output_path: Path) -> None:
    # Save ranked results as JSON.
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)


def _export_results_csv(results: List[Dict[str, Any]], output_path: Path) -> None:
    # Save ranked results as CSV.
    output_path.parent.mkdir(parents=True, exist_ok=True)

    evidence_lists = ["verification_issues", "required_matches", "preferred_matches", "required_gaps",
                      "preferred_gaps", "experience_matches", "priority_limit_reasons"]
    assessment = ["scoring_version", "role_family", "semantic_similarity",
                  "priority_score", "priority_band", "priority_ceiling", "confidence", "evidence_coverage",
                  "eligibility_status", "location_status", "application_deadline", "days_to_deadline"]
    if any(row.get("scoring_version") == "v4" for row in results):
        assessment.extend(("role_relation", "role_id", "catalog_version", "matched_role"))
    components = ["required_skill_score", "experience_score", "preferred_skill_score", "major_score", "industry_score"]
    fieldnames = [
        "job_id",
        "company",
        "title",
        "location",
        "score",
        "action_label",
        "blocking_issues",
        "matched_skills",
        "skill_gaps",
        "reasons",
        "skill_score",
        "role_score",
        "location_score",
        "internship_bonus",
        "feedback_adjustment",
        "reranked_score",
        "feedback_explanations",
        "required_skill_groups", "project_evidence", *assessment, *components, *evidence_lists,
    ]

    with output_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        for job in results:
            component_scores = job.get("component_scores", {})
            writer.writerow(
                {
                    "job_id": job.get("job_id", ""),
                    "company": job.get("company", ""),
                    "title": job.get("title", ""),
                    "location": job.get("location", ""),
                    "score": job.get("score", ""),
                    "action_label": job.get("action_label", ""),
                    "blocking_issues": _stringify_list(job.get("blocking_issues", [])),
                    "matched_skills": _stringify_list(job.get("matched_skills", [])),
                    "skill_gaps": _stringify_list(job.get("skill_gaps", [])),
                    "reasons": _stringify_list(job.get("reasons", [])),
                    "skill_score": component_scores.get("skill_score", ""),
                    "role_score": component_scores.get("role_score", ""),
                    "location_score": component_scores.get("location_score", ""),
                    "internship_bonus": component_scores.get("internship_bonus", ""),
                    "feedback_adjustment": job.get("feedback_adjustment", ""),
                    "reranked_score": job.get("reranked_score", ""),
                    "feedback_explanations": _feedback_explanations_to_text(job),
                    "required_skill_groups": json.dumps(job["required_skill_groups"], ensure_ascii=False),
                    "project_evidence": json.dumps(job["project_evidence"], ensure_ascii=False),
                    **{key: job.get(key, "") for key in assessment},
                    **{key: component_scores.get(key, "") for key in components},
                    **{key: _stringify_list(job.get(key, [])) for key in evidence_lists},
                }
            )


def _print_job(job: Dict[str, Any], index: int) -> None:
    # Print one ranked job in a readable console format.
    print(f"[{index}] {job['title']} @ {job['company']}")
    print(f"    Location: {job['location']}")
    print(f"    Match: {job['score']} ({job['confidence']} confidence)")
    if job.get("semantic_similarity") is not None:
        print(f"    Role: {job['role_family']} (semantic similarity {job['semantic_similarity']:.0%})")
    for group in job["required_skill_groups"]:
        print(f"    One of: {' or '.join(group)}")
    for project in job["project_evidence"]:
        print(f"    Project: {project['title']} ({project['strength']:.0%} evidence strength)")
    print(f"    Priority: {job['priority_band']} ({job['priority_score']})")
    for reason in job["priority_limit_reasons"]:
        print(f"    Priority limit: {reason}")
    print(f"    Eligibility: {job['eligibility_status']}")
    for issue in job["verification_issues"]:
        print(f"    Check: {issue}")
    if job.get("application_deadline"):
        print(f"    Application cutoff: {job['application_deadline']}")

    if job.get("feedback_adjustment") is not None:
        print(f"    Feedback Adjustment: {job['feedback_adjustment']}")

    feedback_explanations = job.get("feedback_explanations") or []
    if feedback_explanations:
        print("    Feedback Explanations:")
        for item in feedback_explanations:
            shared_title_tokens = item.get("shared_title_tokens") or []
            shared_skill_tokens = item.get("shared_skill_tokens") or []
            shared_title_text = ", ".join(shared_title_tokens) if shared_title_tokens else "None"
            shared_skill_text = ", ".join(shared_skill_tokens) if shared_skill_tokens else "None"

            print(
                "      - "
                f"{item.get('feedback_label', '')} -> {item.get('source_job_title', '')} "
                f"| similarity={item.get('similarity', 0)} "
                f"| adjustment={item.get('adjustment', 0)}"
            )
            print(
                f"        shared_title_tokens={shared_title_text}; "
                f"shared_skill_tokens={shared_skill_text}"
            )

    print(f"    Action: {job['action_label']}")

    blocking_issues = job.get("blocking_issues") or []
    print(f"    Blocking Issues: {', '.join(blocking_issues) if blocking_issues else 'None'}")

    matched_skills = job.get("matched_skills") or []
    print(f"    Matched Skills: {', '.join(matched_skills) if matched_skills else 'None'}")

    skill_gaps = job.get("skill_gaps") or []
    print(f"    Skill Gaps: {', '.join(skill_gaps) if skill_gaps else 'None'}")

    print("    Reasons:")
    for reason in job.get("reasons", []):
        print(f"      - {reason}")

    print()


def main() -> None:
    args = parse_args()

    profile_path = PROJECT_ROOT / args.profile_path
    jobs_dir = PROJECT_ROOT / args.jobs_dir
    output_dir = PROJECT_ROOT / args.output_dir

    profile = load_candidate_profile(profile_path, ranking_version=args.ranking_version)
    if args.include_adjacent or args.strict_term:
        if profile.get("ranking_version") != "v4":
            raise SystemExit("--include-adjacent and --strict-term require V4.")
        if args.include_adjacent:
            profile["include_adjacent"] = True
        if args.strict_term:
            profile["strict_term"] = True
    jobs = load_all_job_postings(jobs_dir)
    feedback = load_feedback_profile(PROJECT_ROOT / args.feedback_path) if args.feedback_path else None
    shortlist = build_shortlist(
        profile,
        jobs,
        feedback_profile=feedback,
        eligible_only=args.eligible_only,
        applyable_only=args.applyable_only,
        suppress_similar_results=args.suppress_similar_results,
        top_k=args.top_k,
    )
    output_prefix = "reranked_results" if shortlist.reranking_applied else "ranked_results"
    visible_jobs = shortlist.results

    print("\n=== InternLens Baseline Ranking Results ===\n")

    if shortlist.coverage:
        print("Coverage", json.dumps(shortlist.coverage))
    if args.eligible_only:
        print("(eligible_only=True: showing only jobs with no blocking issues)\n")

    if args.applyable_only:
        print("(applyable_only=True: showing only jobs with action_label != Skip)\n")

    if not visible_jobs:
        print("No jobs matched the current output filter.")
    else:
        for index, job in enumerate(visible_jobs, start=1):
            _print_job(job, index)

    if args.eligible_only:
        output_prefix += "_eligible_only"

    if args.applyable_only:
        output_prefix += "_applyable_only"

    json_output_path = output_dir / f"{output_prefix}.json"
    csv_output_path = output_dir / f"{output_prefix}.csv"

    _export_results_json(visible_jobs, json_output_path)
    _export_results_csv(visible_jobs, csv_output_path)

    if shortlist.reranking_applied:
        print(f"Saved reranked JSON results to: {json_output_path}")
        print(f"Saved reranked CSV results to: {csv_output_path}")
    else:
        print(f"Saved baseline JSON results to: {json_output_path}")
        print(f"Saved baseline CSV results to: {csv_output_path}")


if __name__ == "__main__":
    main()
