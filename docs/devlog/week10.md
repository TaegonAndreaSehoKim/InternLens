# Week 10 development log

[All entries](README.md) · [Previous checkpoint](week9.md) · [Project home](../../README.md)

## December 16, 2026

[Implementation bf31355](https://github.com/TaegonAndreaSehoKim/InternLens/commit/bf31355243909012eafbaeeae34c39b8e10b0adf) changed how InternLens finds internships, publishes them and presents recommendations. The previous registry refresh could report a successful board even when it produced no usable internships. The new publication checks count distinct jobs and employers confirmed in the current run.

### Collecting and verifying jobs

- Added Ashby alongside Greenhouse and Lever. The default plan combines curated boards with a rotating selection from the public internship directory. Public employer APIs supply the postings.
- Separated the new snapshot in `data/acquired/` from the original processed corpus. Rechecks preserve the first observation of a job. A failed board can keep a still-valid job without extending its expiry. The publisher stages the whole snapshot, checks it and attempts rollback if installation fails.
- Reviewed actual false positives. Graduate roles inviting students to apply elsewhere, an intern program management job and general-interest pages exposed gaps in admission. Added regression cases for these patterns and for malformed board responses.
- Split board requests, productive boards, distinct jobs and cached postings in the report. [The acquisition guide](../architecture/source_acquisition_strategy.md) describes the policy and the separate legacy tools.

### Observed local refresh

The run starting at 16:14 UTC used a 25-second request timeout and the default discovery budget of 36. These numbers describe one local snapshot. Board availability and the rotating selection change over time.

| Measure | Result |
| --- | ---: |
| Candidate boards in the directory | 434 |
| Selected boards, including 31 curated boards | 67 |
| Successful responses | 66 |
| Boards contributing a distinct job | 60 |
| Postings scanned | 12,635 |
| Admitted before deduplication | 854 |
| Duplicates removed | 5 |
| Freshly verified jobs | 849 |
| Retained from older checks | 0 |
| Employers represented | 60 |

Greenhouse supplied 539 jobs, Lever 111 and Ashby 199. By discovery method, 296 came from curated boards and 553 from directory leads. One Ashby board, `atomicsemi`, returned HTTP 404. The run met publication policy. Three IDs disappeared between the previous snapshot and this one. The report counted zero newly added IDs on the repeat run.

### Matching and workspace

The CLI and API now share one shortlist pipeline. Internship signals are shared across admission and ranking. Account state changes and their feedback events use a single SQLite transaction. The React workspace separates the profile, dashboard and job detail flows. The sample and live demo launchers isolate their temporary profile data.

The [dashboard capture](../assets/internlens-dashboard.png) used **Fill example** with the published local snapshot. The header showed 849 active jobs and the shortlist showed 780 results after filtering. The built-in browser example and the CLI's example profile have different preferences.

### Validation

- Local validation passed 484 Python tests and 75 frontend tests, frontend lint, the production build and 60 judgments across 4 profiles in the [fixed ranking evaluation](../architecture/ranking_evaluation.md).
- [GitHub Actions run 49865787253](https://github.com/TaegonAndreaSehoKim/InternLens/actions/runs/49865787253) completed successfully for Python 3.12, Python 3.13 and the frontend including Playwright.
- With the same file-based profile and filters, the live API and CLI returned the same first five job IDs in order. The five application URLs returned HTTP 200 during the check. An HTTP response alone cannot establish whether an employer will accept a submission.
- The local backend bundle passed its integrity check with 849 normalized jobs at the expected runtime path. The release steps and cloud checks are tracked separately in the [AWS runbook](../deployment/aws_staging.md).

### Follow-up

Monitor directory coverage, repeated board failures and misclassified roles as the selection rotates. Compare future snapshots using the report's verification and retention counts. Confirm deployed readiness separately from local validation and GitHub Actions.
