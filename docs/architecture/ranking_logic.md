# Ranking logic

InternLens answers three questions for each job. How closely does it match the profile? Does the posting contain an eligibility blocker? Where should it appear among the other recommendations? A high fit score can coexist with a `Skip` label.

The CLI and API both call [`build_shortlist`](../../src/ranking/pipeline.py). It ranks the loaded jobs, optionally applies feedback, filters the list, excludes specified IDs and finally takes the first `top_k` results. [Acquisition](source_acquisition_strategy.md) decides which openings enter a published snapshot. The [loader](../../src/preprocessing/job_parser.py) handles duplicate records and excludes expired jobs by default.

## Fit score

[`score_job`](../../src/ranking/baseline_scorer.py) computes a weighted sum of seven values between 0 and 1. It bounds the sum to that interval, multiplies by 100 and rounds to two decimal places. The `component_scores` object contains the individual values rounded to four decimal places.

| Component | Weight | Evidence |
| --- | ---: | --- |
| `skill_score` | 35% | The share of weighted job skills in the candidate's skill set. |
| `qualification_coverage_score` | 17% | Coverage of recognized required and preferred skills. |
| `role_score` | 18% | The best match between the title and a preferred role. |
| `major_score` | 12% | Distinct keywords associated with the candidate's majors. |
| `location_score` | 8% | Any matching geographic or work arrangement preference. |
| `freshness_score` | 4% | Age of the posting at the shared evaluation time. |
| `internship_bonus` | 6% | Explicit internship label (1), description evidence alone (0.33) or neither (0). |

### Skills and qualifications

[Shared text matching](../../src/ranking/signals.py) recognizes whole terms, prefers the longest phrase and maps aliases to canonical skills. For example, `ML` maps to `machine learning` and `Torch` to `pytorch`. In a profile `CV` means computer vision. Free text can use the same abbreviation for a résumé, so a mention of `CV` alone contributes no job skill.

1. If a qualification field contains recognized skills, use those fields alone for skill matching. Each required skill weighs 1.00 and each preferred skill weighs 0.55. A repeated skill keeps its highest weight.
2. Otherwise, a technical, data, engineering or research title can enable fallback matching. Title skills weigh 0.70 and description skills weigh 0.35. Without usable evidence the skill score is zero.
3. Compute qualification coverage separately. When both sets contain skills, required coverage contributes 80% and preferred coverage 20%. A single populated set supplies the entire value. Both sets empty gives 0.50.
4. Order matches and gaps by decreasing weight, then alphabetically. Report at most four gaps. In fallback mode, only missing title skills appear as gaps.

For example, a job requires Python and SQL and prefers Docker. A candidate with Python and Docker covers `1.55 / 2.55` of the skill weight (0.6078). The separate qualification score is `0.8 × 0.5 + 0.2 × 1 = 0.60`. SQL appears as a gap.

### Role, major and location

- **Role.** The scorer measures the fraction of each preferred role's tokens present in the title. It removes terms such as `intern`, seasons and years, and normalizes variants such as `engineering` and `developer` to `engineer`. Partial overlap consisting only of generic terms like `engineer` or `analyst` earns no credit. An open role search receives 1.0.
- **Major.** The scorer uses `majors` with `major` as a fallback. It looks for a mapped keyword in the title, team, qualifications or employment type, or a named major in the description. With this evidence, matching keywords across those fields and the description score `min(1, 0.35 + 0.13 × distinct matches)`. No matches gives zero. Missing majors or `other` alone gives 0.50.
- **Location.** Any matching preference scores 1.0. A geographic preference must match a normalized sequence of whole words. Work modes such as `hybrid` use `remote_status` or a location consisting of a work mode. No preferences gives 1.0 and a mismatch gives zero.

### Posting age and availability

Greenhouse uses `first_published` with `updated_at` as a fallback. Lever uses `createdAt` and Ashby uses `publishedAt`. All jobs in one ranking run share an evaluation time.

| Age in whole days | 0–14 | 15–45 | 46–90 | 91–180 | 181+ | Missing or unreadable date |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `freshness_score` | 1.00 | 0.75 | 0.45 | 0.20 | 0.00 | 0.50 |

Future dates count as zero days old. A new source check updates `fetched_at`. It leaves the age calculation tied to `posting_date`. The snapshot fields `freshness_days` and `expires_at` govern how long the record stays available.

## Blockers

The scorer records each applicable constraint in `blocking_issues`. Any blocker forces `Skip` while preserving the fit score.

- A candidate needs sponsorship and the posting explicitly rules it out. Unknown policy and phrases such as “no sponsorship required” leave this check clear.
- The posting lacks both an internship label and a recognized description signal. [Shared patterns](../../src/preprocessing/internship_signals.py) cover internships, co-ops, multilingual labels and direct offers. The scorer also recognizes phrases such as “intern cohort.”
- The title signals seniority and neither title nor employment type explicitly identifies an internship. Description evidence alone cannot override this blocker.
- A required PhD conflicts with the candidate's degree. [Degree and sponsorship checks](../../src/preprocessing/job_requirements.py) distinguish explicit requirements from preferences, incidental mentions and alternative degrees such as a master's or PhD.
- The posting mentions graduation and years, but none of the years falls within one year of the candidate's graduation year. This check uses years and skips missing candidate dates.

## Action labels

The scorer requires at least one matched skill, a stated preferred role with a score of at least 0.20, or a major keyword match scoring at least 0.35. Defaults from an open search cannot satisfy that rule on their own.

It also checks whether the role falls outside the candidate's target fields. For example, a marketing internship can fall outside an engineering search, while a software internship can fall outside a business-only search even when the candidate knows SQL. Majors, preferred roles and target industries inform these checks. A complete match to a stated preferred role bypasses the field checks. Eligibility blockers still apply.

| First applicable condition | Label |
| --- | --- |
| A blocker, a role outside the target fields, or no relevance evidence | `Skip` |
| Base score of at least 70 | `Apply Now` |
| Base score of at least 45, or an explicit internship label at a lower score | `Apply Later` |
| All remaining roles | `Skip` |

## Feedback and ordering

[Feedback reranking](../../src/ranking/feedback_reranker.py) uses the last supplied event per known job. It ignores events for jobs outside the loaded corpus and skips a job's own event when scoring that job. The CLI accepts `--feedback-path`. Stored-profile recommendations use available feedback by default.

For each feedback job, similarity combines the share of its distinctive title tokens (40%) and skill tokens (60%) shared with the current posting. Skill extraction uses the title, both qualification fields and description on both sides. Each similarity receives a multiplier of 1.0 for `applied`, 0.5 for `saved` or −0.75 for `skipped`.

`adjustment = 15 × sum(similarity × multiplier) / max(1, sum(similarity))`

The adjustment is limited to keep `reranked_score` within 0–100. The three strongest contributions can appear in `feedback_explanations`. The base score, action label and blockers stay unchanged.

Sort order starts with `Apply Now`, `Apply Later` and `Skip`. Within a label, the scorer groups results by blocker category (clear, degree or timing, non-internship, seniority, other), then fewer blockers. It next prefers stronger internship evidence, higher reranked or base score, greater freshness and finally alphabetical title order.

## Filters and explanations

[Output filters](../../src/ranking/output_filters.py) run after sorting. `--eligible-only` removes jobs with blockers. `--applyable-only` removes every `Skip`, including eligible roles with weak relevance. `--suppress-similar-results` keeps the first matching result for an employer when source and role metadata are compatible and URLs match or title token similarity reaches 0.90. This option can collapse roles across locations.

Stored-profile requests exclude dismissed and applied jobs by default after filtering. The API computes the overview from the full visible list before truncation. Its typical response includes `recommendation`, `fit_level`, `eligibility_status`, `summary`, `why_apply` and `watchouts`. Set `include_debug` to `true` to inspect the underlying score, component values, action label, matches, gaps, reasons, blockers and any feedback adjustments. The CLI JSON export also contains scoring details.

See [ranking evaluation](ranking_evaluation.md) for deterministic checks and live corpus review.
