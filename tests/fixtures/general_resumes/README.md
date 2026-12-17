# General resume audit

The [audit script](../../../scripts/evaluate_general_resumes.py) checks three distinct inputs. It does not call remote services or read personal resumes.

- [tech.json](tech.json) and [other.json](other.json) hold 16 fictional resumes with independent reference fields. Four omit the intended role in their text. Skill recovery compares sets after the production alias mapping. It measures recall of named reference skills, not precision. An explicit negative sponsorship statement counts as detected only if there is a corresponding suggestion.
- [jobs.json](jobs.json) records the duties-based review of 46 public postings from the December 16 snapshot. The review was AI-assisted and had no human adjudication. Fourteen goals have three direct matches each. Civil engineering and biology research have no positives. Their hit counts are null. The panel tests occupational relevance, independent of eligibility. It does not estimate hiring outcomes or candidate demand.
- [university.json](university.json) lists public instructional samples from [UC Riverside](https://careers.ucr.edu/resources/job-search-strategies/resumes) and [Santa Clara University](https://www.scu.edu/careercenter/toolkit/resumes/sample-resumes/). The repository includes links, checksums and reference fields only. The 20 PDFs cover 19 declared majors and nine concrete graduation months. Specializations are grouped by the primary field. The five Word files are alternate versions of PDF examples. The comparison checks exact normalized word counts, recognized skills, education, project counts and the full extracted project lists. Place matching originals in a dedicated folder to run this optional check. Templates with placeholder dates do not enter graduation recall or job ranking.

Run from the repository root.

```powershell
.\.venv\Scripts\python.exe scripts/evaluate_general_resumes.py --parse-only
.\.venv\Scripts\python.exe scripts/evaluate_general_resumes.py --jobs-dir data/acquired/jobs
.\.venv\Scripts\python.exe scripts/evaluate_general_resumes.py --parse-only --public-dir "$env:LOCALAPPDATA\InternLens\eval-public"
```

The fixed panel compares the parsed profile, the same profile with just the role corrected, and the independently specified fields with the same projects. All modes use an empty background and no feedback. Unspecified sponsorship uses V3's false default or V4's unknown status. The diagnostic runs accept incomplete profiles to isolate extraction errors and simulate accepting any suggested roles. The V4 editor allows partial saves and requires separate goal confirmation.

`fit_hits` counts direct matches in the top three by fit. `recommended_hits` examines the first three after removing Skip results and applying employer diversity. Each of the 14 supported roles has three possible slots. An empty slot earns no credit. `shown` reports how many were filled. Recheck the interface and a full live snapshot separately before drawing conclusions about actual imports or general accuracy.

## Later employer panel

[holdout.json](holdout.json) contains two additional fictional resumes per field. Twenty-four state their target. [holdout_judgments.json](holdout_judgments.json) records a separate AI review of 141 job descriptions across 16 fields, without access to the rankings. Grade 2 denotes direct work and 1 partial relevance. Omitted IDs have grade 0 within this exact snapshot. No human adjudication was performed.

[The comparison](../../../scripts/evaluate_v4_holdout.py) excludes companies in earlier labeled panels by normalized name and excludes labeled job IDs. It checks the acquisition time, snapshot hashes and resume digest before reporting a labeled summary. A refreshed dataset needs new judgments. Use the original development and later acquisitions in [these commands](../../../docs/architecture/ranking_evaluation.md#v4-comparison).
