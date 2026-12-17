# Resume audit

Each text file is a fictional resume. The eight scenarios span backend software, data engineering, ML research, marketing, finance, electronic design automation, mechanical engineering and UX. They include first-time applicants, returning students and candidates with earlier degrees. The six-month co-op counts as zero completed years in the integer experience field.

`profiles.json` records intended structured values before parsing or scoring. Current degree and major refer to the active program. Preferences and skills come from the authored scenario. `role_labels.json` contains 28 public posting IDs, short role descriptions and topical judgments made separately from the resumes and rankings. Several jobs span fields. Four distractors have no target field. Labels measure role relevance only. They do not certify eligibility, individual fit or interview outcomes.

Run the following from the repository root using the December 16, 2026 snapshot, or supply its path with `--jobs-dir`.

```powershell
.\.venv\Scripts\python.exe scripts\evaluate_resume_relevance.py
```

The evaluation time is fixed at 22:17 UTC. A refresh may change the underlying job content or remove labeled records. The script rejects missing IDs. Use the original snapshot for comparisons.

- Compare parsed degree, first major, graduation month and canonical skills against the structured reference. Unhandled aliases can reduce skill counts.
- Score the 28 jobs with the reference profile, first without background text and then with the text. This isolates project evidence from parsing errors.
- `fit_hits` counts in-field postings among the three highest fit scores. Ties use ascending job ID. `rank_hits` counts in-field postings in the first three positions after priority ordering, including any Skip items. Neither view uses feedback, history or similarity suppression.
- Treat the panel as a small, deliberately selected challenge set. It does not represent the production distribution. Check specific mistakes against the posting before changing weights.

The default run reads fictional candidates only. The `imported` variant uses parsed values and all extracted projects with an empty background. Use `--check` to enforce the baseline. [Optional local regression checks](../../../docs/architecture/ranking_evaluation.md#resume-regression-panel) can exercise personal PDFs without adding them to the repository.
