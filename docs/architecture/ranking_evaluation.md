# Ranking evaluation

Use the labeled benchmark to catch regressions in [ranking logic](ranking_logic.md). Use the live report to inspect the distribution of scores and actions on a published snapshot. Run these PowerShell commands from the repository root after [local setup](../development/local_workflows.md).

## Check the labeled benchmark

```powershell
.\.venv\Scripts\python.exe scripts\evaluate_ranking.py --check --output-file outputs/ranking_benchmark.json
```

[`scripts/evaluate_ranking.py`](../../scripts/evaluate_ranking.py) reads [`internlens-curated-v1`](../../tests/fixtures/ranking_benchmark.json) by default. The fixture name identifies the dataset. The evaluator runs the current scorer against 15 synthetic jobs and four profiles covering software engineering, data and machine learning, marketing and finance. Each profile grades every job, yielding 60 judgments. Grades run from 0 (unsuitable) through 1 (adjacent), 2 (relevant) and 3 (strongly relevant).

[The evaluator](../../src/ranking/evaluation.py) calls `rank_jobs` at the fixture's fixed UTC timestamp. No stored feedback, application history or similar-result suppression participates. Shortlist metrics use the first two results remaining after [output filtering](../../src/ranking/output_filters.py) removes jobs with blockers and jobs labeled `Skip`. The action and score checks can detect mistakes anywhere in the ranking.

### Quality gates

| Metric | Calculation | Required for each profile |
| --- | --- | ---: |
| Precision@2 | Returned jobs graded 2 or 3 divided by 2. Empty slots contribute zero. | 1.00 |
| nDCG@2 | Discounted gain `(2^grade − 1) / log2(rank + 1)` summed over the first two results and divided by the ideal gain over eligible jobs. | ≥ 0.90 |
| Eligibility accuracy | Fraction of all jobs whose blocker presence agrees with the profile's ineligible IDs. | 1.00 |
| Blocked shortlist rate | Fraction of returned jobs labeled ineligible for the profile. | 0.00 |
| Non-internship shortlist rate | Fraction of returned jobs labeled as non-internships. | 0.00 |
| Apply Now precision | Fraction of **all** `Apply Now` jobs graded 2 or 3 and eligible according to the fixture. Includes jobs outside the shortlist and any contradictory recommendations with blockers. | 1.00 |
| Strong match recall | Fraction of eligible grade-3 jobs assigned `Apply Now`. A grade-3 result labeled `Apply Later` counts as a miss. | ≥ 0.50 |
| Score pair accuracy | Among fixture-eligible jobs, compare each grade-2 or grade-3 job to every grade-0 or grade-1 job. A higher base `score` for the relevant job earns 1, a tie earns 0.5 and a reversal earns 0. | ≥ 0.80 |

For example, if the top two jobs are relevant but two unrelated jobs below them also receive `Apply Now`, Precision@2 can reach 1.00 while Apply Now precision falls to 0.50. Giving every job the same match score earns 0.50 on comparable pairs even if priority or tie-breaking preserves the correct shortlist.

An empty shortlist receives zero for precision, nDCG and both shortlist rates. An empty `Apply Now` set scores zero precision. Zero ideal gain gives zero nDCG. If a custom fixture has no eligible strong match or no comparable pairs for a profile, the corresponding recall or pair metric is `null` and excluded from the threshold check and macro mean.

### Read the results

The console shows the unweighted mean of each metric across applicable profiles, per-profile action counts, false-positive IDs and missed strong matches. `--check` exits nonzero when **any profile** misses a threshold, including in [GitHub Actions](../../.github/workflows/python-tests.yml). The optional JSON report is written before a threshold failure exits.

| Report field | Use |
| --- | --- |
| `thresholds`, `failures` | Review the effective gates and the metric, actual value and threshold for each failure. |
| `profiles[].shortlist_job_ids`, `eligibility_errors` | Inspect the displayed IDs and jobs whose predicted blocker presence differs from the fixture. Eligibility accuracy alone cannot distinguish verified eligibility from unresolved questions. |
| `apply_now_job_ids`, `apply_now_false_positives`, `missed_strong_matches` | Inspect the full action set, unsuitable recommendations and omitted grade-3 jobs for each profile. |
| `score_pair_count`, `eligible_score_bands` | Check how much evidence supports the pair metric. Each populated band reports the count, mean base score, mean grade and proportion graded at least 2 among fixture-eligible jobs. |

The bands cover scores below 40, 40 to below 70 and 70 through 100. They group **base match** scores independently of `priority_score` and `priority_band`. A score of 80 carries no measured 80% probability of getting an interview. The hand-authored labels support regression checks only. Both the sample size and the lack of independent review limit claims about live performance.

### Extend the benchmark

Use `--benchmark path/to/fixture.json` to select another dataset. Give each job a unique ID, complete [normalized job fields](schema.md#normalized-job) after applying `job_defaults` and a Boolean `is_internship`. For each profile, grade every job and list only known IDs in `ineligible_job_ids`. Supply a timezone-aware `evaluated_at` and a positive integer `top_k`. The evaluator checks that the ranker returns every job exactly once with a finite base score from 0 to 100.

The `thresholds` object must include `precision_at_k`, `ndcg_at_k`, `eligibility_accuracy`, `blocked_shortlist_rate` and `non_internship_shortlist_rate`. The evaluator adds the table's default minima for `apply_now_precision`, `strong_match_recall` and `score_pair_accuracy` unless the fixture specifies them. All thresholds range from 0 to 1. See the [benchmark tests](../../tests/test_ranking_evaluation.py) and [score and action tests](../../tests/test_ranking_audit.py).

## Inspect a refreshed corpus

After a [successful refresh](source_acquisition_strategy.md), point the report at the published jobs explicitly. The script's default remains `data/processed/jobs`. Use `data/sample_jobs` for an offline check.

```powershell
.\.venv\Scripts\python.exe scripts\generate_ranking_quality_report.py --jobs-dir data/acquired/jobs --top-k 20
```

[The report generator](../../scripts/generate_ranking_quality_report.py) ranks the selected active jobs for four built-in profiles at a common current timestamp, without feedback. It counts actions, base score bands, priority bands, confidence and eligibility across the full ranking. `--top-k` limits the displayed table, which can include `Skip` results.

- `outputs/ranking_quality_report.md` shows distributions, the top jobs and up to five flagged `Apply Now` examples per profile. Use `--output-file` to change the path.
- `outputs/ranking_quality_report.json` adds scoring version, priority, confidence, eligibility, verification issues, reasons, blockers and available component values. Use `--json-output-file` to change this path.

Review flags cover every `Apply Now` decision, even below the display limit. Flags identify blockers, verification issues, low confidence and cases where both role and major scores are explicitly zero. A job can trigger multiple flags. Missing component evidence remains distinct from a zero score.

Check flagged jobs against the original posting. Also sample `Apply Later` and `Skip` jobs to look for missed matches, especially when a profile has few immediate recommendations. Hold the snapshot and profiles fixed when comparing revisions and account for changes in posting age or expiry. Measuring live precision or recall requires independently labeled examples.

## Resume regression panel

Run `.\.venv\Scripts\python.exe scripts\evaluate_resume_relevance.py --check` with the December 16 snapshot. The [fixture guide](../../tests/fixtures/resume_audit/README.md) describes eight fictional inputs and 28 separately classified public openings. A missing job ends the check. Keep the original snapshot for comparable measurements.

For each case compare `structured` (reviewed fields alone), `with_text` (reviewed fields plus the original narrative) and `imported` (parser suggestions and project selections without the raw body). Fit order and priority order are measured separately. The minimum totals are 19 and 20 in-field hits respectively across 24 positions in both the reviewed-with-text and imported runs. The check also requires recovery of each reference degree, current major, graduation month, target role and listed skill. The panel informed design decisions. It is a regression set and cannot establish performance on unseen openings.

Private checks require explicit `--local-checks PATH`. The optional `--resume-dir` defaults to the ignored `data/sample_resume` directory. Keep the manifest outside version control. Each item selects one local file, a role label and the fields to compare. For example, the following uses a fictional input.

```json
[
  {
    "field": "backend",
    "pattern": "backend.txt",
    "expected": {"major": "Computer Science", "sponsorship_need": false},
    "min_projects": 1,
    "min_fit_hits": 2,
    "min_rank_hits": 1
  }
]
```

With `--check`, a failed private assertion returns a nonzero exit code. The report identifies cases by number and role, reports failed field names and lists public job IDs. It omits resume file names, contact details and project descriptions. Profile import and saved-state behavior are covered separately by browser and API tests.

## V4 comparison

**Checks available on a fresh checkout.** The first command runs the default CI benchmark. The second reports the V4 scores. Adding `--check` to the V4 command currently returns a nonzero status for the two failures explained below. The parse-only check reads fictional resumes from the repository.

```powershell
.\.venv\Scripts\python.exe scripts/evaluate_ranking.py --check
.\.venv\Scripts\python.exe scripts/evaluate_ranking.py --version v4
.\.venv\Scripts\python.exe scripts/evaluate_general_resumes.py --version v4 --parse-only
```

**Checks requiring archived job text.** The [fixtures](../../tests/fixtures/general_resumes/README.md) include labels and IDs. The original public snapshots are stored separately. Set the two paths to saved acquisition directories, each containing `report.json` and `jobs/`. Development jobs were evaluated at 2026-12-16 22:17 UTC. The later acquisition started on December 17 at 03:18 UTC.

```powershell
$development = 'D:\snapshots\development\acquired'
$later = 'D:\snapshots\later\acquired'
foreach ($version in 'v3', 'v4') {
    .\.venv\Scripts\python.exe scripts/evaluate_resume_relevance.py --version $version --jobs-dir "$development\jobs" --check
    .\.venv\Scripts\python.exe scripts/evaluate_general_resumes.py --version $version --jobs-dir "$development\jobs"
}
.\.venv\Scripts\python.exe scripts/evaluate_v4_holdout.py --development "$development\jobs" --snapshot $later --judgments tests/fixtures/general_resumes/holdout_judgments.json
```

The development comparison uses 14 fields with direct supply out of 16. The suggested-target run simulates accepting proposed goals. Real V4 users confirm goals separately. The later evaluation excludes employers in the earlier labeled panels and compares both versions using the same intended target. All three slots per resume count even if left empty. A common availability estimate excludes jobs blocked by either version. It is a proxy pending independent eligibility review. Missing direct supply is counted separately from eligibility.

| December 16 local comparison | V3 | V4 |
| --- | ---: | ---: |
| Explicit target sets on 16 development resumes | 2/12 | 12/12 |
| Reference skills on development resumes | 40/104 | 104/104 |
| Development resumes meeting the original form requirements | 5/16 | 16/16 |
| Direct slots on 46 jobs with suggested targets | 21/42 | 33/42 |
| Same jobs with intended target | 30/42 | 38/42 |
| Explicit target sets on 32 additional resumes | 7/24 | 19/24 |
| Reference skills on additional resumes | 40/192 | 102/192 |
| Degree / major / graduation month, each out of 32 | 28 / 27 / 23 | 28 / 26 / 22 |
| Additional resumes meeting the original form requirements | 2/32 | 15/32 |
| Direct / partial / unrelated / empty slots on 141 later jobs | 21 / 11 / 32 / 32 | 34 / 0 / 0 / 62 |
| Profiles with a direct result among those with common availability | 13/20 | 17/20 |

The local browser-form and API check saved and reloaded all 48 V4 fictional profiles without assigning a goal through bulk acceptance. Public university samples improved from 19/20 to 20/20 degrees, 14/19 to 19/19 majors and 8/9 to 9/9 concrete graduation months. All 11 documents without a concrete graduation month kept that field empty. The complete project lists matched between five PDF and Word pairs in V4 and two in V3. These measures cover extraction and consistency, independent of job relevance.

**V4 remains opt-in.** The V4 curated benchmark command fails both Apply Now gates for `data_ml`. Its strong matches remain under review while sponsorship is unresolved. The benchmark scores an empty Apply Now list as zero precision. Macro strong-match recall fell from 87.5% to 75%. The additional resumes also lost one correct major and one correct graduation month. Keep the existing thresholds and V3 default. The later panel has six fields without direct supply and no final A grades. Review of the initial run revealed an unverified year-of-study requirement on its only V4 A. After the check was added, the three-slot counts were unchanged. Treat this as a revisited evaluation panel. A separate AI reviewer assigned the duty grades without seeing the rankings. These results do not establish real-world eligibility or hiring outcomes. See the [breakdown by field in Korean](../decisions/resume-ranking-v4.ko.md).

## Role retrieval and optional local embeddings

[compare_role_embeddings.py](../../scripts/compare_role_embeddings.py) measures role relevance only. There is no profile history, personal resume, eligibility assessment or employer diversification in this comparison. The general public panel uses eight sets of target roles and 28 jobs with binary judgments. The data panel covers engineering, analytics and science with [35 additional public jobs](../../tests/fixtures/resume_audit/data_labels.json). The [24 fictional jobs](../../tests/fixtures/resume_audit/data_holdout.json) were written separately without reviewing model output. Their three graded labels use 2 for direct work, 1 for adjacent work and 0 for incidental overlap. A separate AI review assigned the public judgments using responsibilities. There was no human adjudication. Treat the public panel as a development set. Reserve new examples for future independent evaluations.

`direct` counts grade 2 among the top three per general goal or five per data goal. `ndcg` uses gain `2^grade - 1`, logarithmic discounts and ascending job ID to resolve ties. The local controls are ESA cosine alone and the production role rules including ESA. Each goal uses its strongest title match. The optional comparison encodes the same titles and extracted duties separately with [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2), pools non-padding tokens, normalizes and combines title and duties at 2 to 1. The hybrid uses 70% of the production role score and 30% nonnegative MiniLM similarity. No model runs in the API or the recommendation CLI.

```powershell
# The first command also needs the Dec 16 public snapshot.
.\.venv\Scripts\python.exe scripts/compare_role_embeddings.py
.\.venv\Scripts\python.exe scripts/compare_role_embeddings.py --holdout-only
```

To reproduce the optional comparison, place `onnx/model.onnx` and `tokenizer.json` from the [pinned revision](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41) directly in one local directory. The script checks both SHA-256 digests before loading. The following example keeps analysis packages separate from the application's virtual environment.

```powershell
$dir = Join-Path $env:LOCALAPPDATA 'InternLens\eval-minilm'
.\.venv\Scripts\python.exe -m pip install --target "$dir\dependencies" onnxruntime==1.32.0 tokenizers==0.22.2 numpy==2.5.5
$prior = $env:PYTHONPATH
try {
    $env:PYTHONPATH = "$dir\dependencies"
    .\.venv\Scripts\python.exe scripts/compare_role_embeddings.py --model-dir $dir
} finally {
    $env:PYTHONPATH = $prior
}
```

To measure employer coverage, use the same postings and time, suppress similar jobs, compare the raw top ten to the first ten after `diversify_companies`, and run the UI sort on the returned shortlist. Count distinct employers per candidate and also report mean fit and priority to show the tradeoff.
