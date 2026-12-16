# Ranking evaluation

Use the labeled benchmark to detect regressions in [ranking logic](ranking_logic.md). Use the live report to inspect the actual jobs visible to different profiles. Run these PowerShell commands from the repository root after [local setup](../development/local_workflows.md).

## Check the labeled benchmark

```powershell
.\.venv\Scripts\python.exe scripts\evaluate_ranking.py --check
```

[`scripts/evaluate_ranking.py`](../../scripts/evaluate_ranking.py) reads [`internlens-curated-v1`](../../tests/fixtures/ranking_benchmark.json) by default. Its 15 synthetic jobs and four profiles give 60 judgments across software engineering, data and machine learning, marketing and finance. The fixture fixes the evaluation clock, posting dates, candidate profiles, eligibility labels and relevance grades. These hand-authored examples measure regression behavior. Estimating precision on real boards requires independently reviewed ATS examples.

[The evaluator](../../src/ranking/evaluation.py) scores each profile with `rank_jobs` at the fixture time. It checks blockers across every job, then applies `eligible_only=True` and `applyable_only=True` and takes the first two results. It runs without feedback, stored actions or similar-result suppression. Grades range from 0 (unsuitable) through 1 (adjacent), 2 (relevant) and 3 (strongly relevant).

| Metric | Calculation | Required for each profile |
| --- | --- | ---: |
| Precision@2 | Returned jobs graded 2 or 3 divided by 2. Empty slots contribute zero. | 1.00 |
| nDCG@2 | Discounted gain `(2^grade − 1) / log2(rank + 1)` summed over the first two results and divided by the ideal gain over eligible jobs. | ≥ 0.90 |
| Eligibility accuracy | Fraction of all jobs whose blocker presence agrees with the profile's ineligible IDs. | 1.00 |
| Blocked shortlist rate | Fraction of returned jobs labeled ineligible for the profile. | 0.00 |
| Non-internship shortlist rate | Fraction of returned jobs labeled as non-internships. | 0.00 |

An empty shortlist receives zero for precision, nDCG and both shortlist rates. The evaluator also returns zero nDCG if ideal gain is zero.

The console shows the mean of each metric across profiles and lists individual threshold failures. `--check` causes a nonzero exit when **any profile** misses a threshold, including in [GitHub Actions](../../.github/workflows/python-tests.yml). Add `--output-file outputs/ranking_benchmark.json` to inspect `profiles[].shortlist_job_ids`, `profiles[].eligibility_errors` and `failures`. The CLI writes the requested report before exiting on a threshold failure.

To evaluate another fixture, supply `--benchmark path/to/fixture.json`. Give each job a unique ID and an explicit Boolean `is_internship`. For each profile, grade every job and list only known IDs in `ineligible_job_ids`. Supply a timezone-aware `evaluated_at`, a positive integer `top_k` and all five thresholds. Validation also checks that each job appears exactly once in the ranking. [Regression tests](../../tests/test_ranking_evaluation.py) cover malformed inputs, incorrect blockers, empty shortlists and failure reporting.

## Inspect a refreshed corpus

After a [successful refresh](source_acquisition_strategy.md), point the report at the published jobs explicitly. The script's default remains `data/processed/jobs`. Use `data/sample_jobs` for an offline check.

```powershell
.\.venv\Scripts\python.exe scripts\generate_ranking_quality_report.py --jobs-dir data/acquired/jobs --top-k 20
```

[The report generator](../../scripts/generate_ranking_quality_report.py) ranks active jobs for four built-in profiles at the current time. It counts actions across the full ranking and includes the first `top_k` jobs per profile, including `Skip` if it falls within that range. It uses the baseline without feedback.

- `outputs/ranking_quality_report.md` shows actions, scores, titles, locations, matches and gaps. Use `--output-file` to change the path.
- `outputs/ranking_quality_report.json` adds reasons, blockers and component values. Use `--json-output-file` to change this path.

Check unusually broad matches, unexpected blockers and missing skills against the original posting. To compare scoring changes, hold the input snapshot fixed and account for changes in posting age or expiry. This report contains no relevance labels, so it cannot calculate the benchmark metrics.
