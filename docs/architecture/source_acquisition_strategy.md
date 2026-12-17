# Acquiring and refreshing internships

[The refresh command](../../scripts/refresh_job_corpus.py) combines reviewed boards with employers discovered in a public directory. It fetches current postings from the employer's applicant tracking system (ATS), checks eligibility for the corpus, and publishes a complete snapshot after validation. [Candidate ranking](ranking_logic.md) runs separately, so a verified internship may still be a poor match for an individual profile.

## Choose a workflow

| Goal | Command or option | Effect |
|---|---|---|
| Preview the next snapshot | `scripts/refresh_job_corpus.py --dry-run` | Makes live requests and runs all checks in temporary storage. Keeps the published snapshot unchanged. |
| Refresh all three providers | `scripts/refresh_job_corpus.py` | Publishes to `data/acquired/` if all checks pass. |
| Skip the public directory | `scripts/refresh_job_corpus.py --discovery-budget 0` | Fetches only active registry boards with the same admission, retention and publication rules. |
| Review potential permanent additions | [Company seed workflow](#review-and-promote-company-seeds) | Discovers and evaluates Greenhouse and Lever boards separately from scheduled acquisition. |
| Reproduce the original two-provider workflow | `scripts/refresh_job_corpus.py --registry-only` | Updates individual board folders in `data/processed/jobs/`. |

Run these PowerShell commands from the repository root after [local setup](../development/local_workflows.md). The preview report lets you inspect rejection counts, board failures and coverage before a separate live refresh.

```powershell
.\.venv\Scripts\python.exe scripts\refresh_job_corpus.py --dry-run --report-file outputs/corpus_refresh_report.json
Get-Content -Raw outputs/corpus_refresh_report.json | ConvertFrom-Json | Format-List discovery,verified_by_origin,verified_jobs,verified_companies,retained_jobs,rejected,failed_sources,violations
```

To publish, run the command without `--dry-run`. Check the resulting directory explicitly when testing the new snapshot.

```powershell
.\.venv\Scripts\python.exe scripts\refresh_job_corpus.py --report-file outputs/corpus_refresh_report.json
.\.venv\Scripts\python.exe scripts\check_corpus_health.py --jobs-dir data/acquired/jobs --min-active-jobs 10 --output-file outputs/corpus_health.json
```

**Compatibility flags change the destination.** Any of `--greenhouse-only`, `--lever-only`, `--greenhouse-all-jobs`, `--include-inactive` or `--limit` selects the legacy registry workflow. It writes raw files under `data/raw/`, supports Greenhouse and Lever only, and rejects `--dry-run`. It counts successful board fetches and allows zero failures by default. Its board updates can already be on disk when the overall command fails. Use `--discovery-budget` to bound the extra boards in the new workflow.

## How boards enter the plan

[The board planner](../../src/ingestion/board_plan.py) reads all three JSON arrays in `data/source_registry/`. Each row contains a provider-specific identifier and may specify `company_name` and `active` (defaults to true).

| Registry | Identifier | Directory posting URL pattern |
|---|---|---|
| [Greenhouse](../../data/source_registry/greenhouse_targets.json) | `board_token` | `boards.greenhouse.io/<board>/jobs/<number>` or `job-boards.greenhouse.io/<board>/jobs/<number>` |
| [Lever](../../data/source_registry/lever_targets.json) | `site_name` | `jobs.lever.co/<board>/<uuid>` with optional `/apply` |
| [Ashby](../../data/source_registry/ashby_targets.json) | `board` | `jobs.ashbyhq.com/<board>/<uuid>` with optional `/application` |

Board identity combines the provider and case-insensitive identifier. Requests retain the original identifier spelling. Board names must start with an ASCII letter or digit, contain only ASCII letters, digits, underscores and hyphens, and fit within 80 characters. Reserved device names are excluded.

- Active registry boards always enter the plan and take priority over matching directory entries. Their display name defaults to the board identifier. Every board uses the shared internship checks, even when a legacy Lever row has `internship_only: false`.
- An explicit `active: false` excludes the board from every source of candidates and removes its cached jobs on the next successful publication. Deleting the row alone lets the directory rediscover that board.
- Discovery never edits a registry. To make a productive board permanent, review its employer and identifier, then add it to the appropriate array.

### Directory selection and fallback

[The directory reader](../../src/discovery/internship_feed.py) requests the [Simplify and Pitt CSC internship directory](https://github.com/SimplifyJobs/Summer2027-Internships) through GitHub's contents API using repository ID `266417772`. It caps the download at 32 MiB and disallows redirects. It parses HTTPS posting paths on the listed hosts locally. It never follows directory-supplied URLs or archives the feed.

1. Group links by provider, board and posting ID. Use the newest update or posting timestamp. A closure or hidden entry wins an equal-timestamp tie. Keep only active, visible postings with a usable company name.
2. Order boards by the number of distinct open postings, then most recent posting, provider and identifier. Exclude boards already covered or disabled by the registry.
3. Allocate up to `--discovery-budget` extra boards. The default of 36 takes the top 24 and rotates 12 through the remaining candidates by UTC date. In general, one third of the budget rounded down goes to rotation. An unchanged directory yields the same selection within a UTC day.
4. Fetch each selected board's public listings, including eligible openings missing from the directory. Directory results supply board identifiers and company labels. For discovered Greenhouse boards, a usable ATS company name takes precedence after trimming common recruiting campaign suffixes.

Up to one third of rotating slots (four by default) go to employers advertising data engineering, data infrastructure, analytics or business intelligence internships. A current, visible title must explicitly identify both the specialty and an internship or co-op. The broad AI/ML/Data category alone cannot trigger this allocation. The reader retains a flag per board and discards the directory titles.

The focused rotation takes the highest-ranked qualifying board per case-insensitive employer name, excluding employers already covered by the registry or fixed selection. The general rotation advances through the entire remaining list, skipping boards already selected that day. It gets any unused slots. At the default budget, the general rotation advances by eight to twelve boards per day. This improves coverage of smaller data teams at the cost of a longer cycle for other boards. The report's `discovery.data_rotation_candidates` counts qualifying employers and `discovery.data_rotated` counts slots used within `discovery.rotated`. These are planning counts. Only the subsequent ATS check establishes whether the employer has qualifying openings.

If the directory is unavailable, unreadable or has no usable leads, `discovery.status` becomes `fallback`. The planner applies the budget to previously observed boards from the local snapshot, starting with the oldest fetches. Without a previous snapshot it can still refresh registry boards. A directory outage is reported separately from board failures. A zero budget sets the status to `disabled`.

## Which postings qualify

[Board fetching](../../src/ingestion/board_fetch.py) uses four workers by default (`--workers 1` through `8`) with a 60-second request timeout (`--timeout`). Results enter the merge in plan order regardless of response timing. [ATS request retries](../../src/ingestion/http_retry.py) allow three attempts for transport failures, invalid JSON, HTTP 408, 425, 429 and server errors. Backoff and numeric `Retry-After` delays are capped at 30 seconds. A 404 fails that board immediately.

The clients parse public board responses. Ashby requires explicit `isListed: true` and a matching board and posting identifier in the job URL. A malformed response or a nonempty board where every row is unreadable counts as a failure. A valid empty list counts as a successful check.

A quick text check limits expensive normalization. [Admission](../../src/ingestion/admission.py) then checks the [normalized job](schema.md) before any profile is involved.

| Check | What can exclude a posting |
|---|---|
| Identity and content | Malformed fields, missing company, title or identifier, unsafe filename, or no description or qualifications |
| Internship evidence | No recognized title or employment label and no direct internship offer in the description. Selected senior and recruiting titles cannot qualify from description alone. |
| Type of opening | Program staff, conversion roles, talent pools and general applications. For example, “Program Manager Intern” and “Intern Program Manager” have different meanings. |
| Links | Neither a usable HTTP(S) application URL nor a source URL. Invalid alternatives are cleared. |
| Availability | Explicit closure, expired structured dates, elapsed recognizable application deadlines or past terms in titles. The term rules account for graduation references, year ranges and selected seasons that cross calendar years. |

Verification establishes that the public board listed the role at fetch time. Link checks validate syntax locally. They cannot guarantee that every application form will still accept submissions. The title and deadline rules are heuristics, and boards on other platforms require a different adapter.

## Replacing a snapshot

The refresh reads previous jobs only from `data/acquired/jobs/`. A posting normally expires seven days after the fetch. Structured Greenhouse and Ashby deadlines can shorten that window. A date-only deadline includes the advertised day. A job retains its `first_seen_at` when the same ID survives consecutive snapshots.

| Board outcome | Effect if the run publishes |
|---|---|
| Successful board check | Replace previous jobs with the currently admitted set. A valid empty board or zero qualifying jobs removes the prior set. |
| Failed or unselected board | Keep prior postings only if they have an expiry, still pass admission and survive deduplication. Retain their original `fetched_at` and `expires_at`. |
| Disabled board | Remove previous jobs immediately from the new snapshot. |

[The merge](../../src/ingestion/acquisition.py) considers fresh jobs first. It suppresses duplicate IDs, normalized links and exact matches on case-folded, whitespace-normalized company, title, location and nonempty description. Link comparison drops tracking parameters such as `utm_*`, `gh_src` and `lever-source` while keeping identifying query parameters. [The shared loader](../../src/preprocessing/job_parser.py) also catches repeated source URLs and near-identical titles with at least 0.90 token overlap for the same provider, compatible board, company and location. Acquisition keeps the first surviving record.

### Publication thresholds

All four conditions must hold after deduplication. Retained jobs cannot satisfy the fresh-coverage requirements.

| CLI option | Default | Compared value |
|---|---:|---|
| `--min-successful-sources` | 1 | `productive_source_count` counts boards contributing a unique verified posting |
| `--max-failed-sources` | 2 | `failed_source_count` counts board failures after retries |
| `--min-active-jobs` | 10 | `verified_jobs` counts unique jobs confirmed during this run |
| `--min-companies` | 3 | `verified_companies` counts distinct case-folded company labels among verified jobs |

`data/.acquisition.lock` holds the writer's PID while it stages and reads back the candidate files under `data/.acquisition-*/`. A policy violation exits unsuccessfully and leaves the published tree unchanged. A passing dry run also leaves it unchanged. During installation the previous tree moves to a backup before the new tree replaces it. If installation fails, the writer attempts to restore the backup. If restoration also fails, the error identifies the preserved backup for recovery. An existing unrecognized `data/acquired/` directory blocks publication.

### Recover an interrupted refresh

1. If the writer lock exists, read the PID in `data/.acquisition.lock` and check whether that refresh is still running. Let an active refresh finish. Clear a stale lock only after confirming that the writer has stopped.
2. If the error reports an unsuccessful rollback, keep the named `previous/` directory. Inspect its `report.json` and run `scripts/check_corpus_health.py --jobs-dir` with the path to its `jobs/` subdirectory. Health checks cannot restore expired postings.
3. With the writer stopped, preserve any conflicting destination separately and restore the complete known-good directory as `data/acquired/`. Avoid mixing files from different runs. Check the restored jobs and `GET /ready`. Run a fresh acquisition if the restored snapshot has expired.

### Outputs and diagnostics

| Path | Contents |
|---|---|
| `data/acquired/jobs/<provider>/<board>/<job_id>.json` | Current normalized jobs, including any retained postings |
| `data/acquired/raw/<provider>/<board>.json.gz` | Compressed rows returned by the provider client for each successful board in this run, before internship admission |
| `data/acquired/report.json` | Last published manifest with `snapshot_version: 1` |
| `outputs/corpus_refresh_report.json` | Optional attempt report written with `--report-file`, including dry runs and completed policy failures. Keep it outside `data/acquired/`. |

Read these report fields together when diagnosing coverage.

- `entries_selected` includes all planned boards. `successful_source_count` includes empty and duplicate-only successes. Check `productive_source_count` for actual contributions.
- `scanned`, `rejected`, `total_filtered_jobs` and `provider_summaries` describe successful boards before deduplication. Each successful board records its own `admitted` and final `verified` counts. `failed_sources` includes board identifiers and errors.
- `verified_by_origin` splits verified jobs among `registry`, `directory` and fallback `previous` boards. A `previous` origin means the board was fetched again. `retained_jobs` counts postings carried forward without a fresh check.
- `verified_data_internships` and `verified_data_companies` count newly verified, deduplicated postings and distinct employers whose **official ATS titles** match the focused data engineering or analytics rule. They cover all board origins, exclude retained jobs and can miss roles described only in the body.
- `total_processed_jobs` equals `verified_jobs` plus `retained_jobs`. `by_provider` covers this total. `duplicates` tracks suppressed records. `new_jobs` and `removed_jobs` compare IDs against the previous local snapshot.
- `ok` reports policy success. `violations` lists failed checks. `published` distinguishes an installed result from a preview.

The API selects a published snapshot at startup when the jobs directory and manifest are present. Restart after the first publication to switch from the legacy fallback. An explicit `INTERNLENS_JOBS_DIR` overrides automatic selection. GitHub Actions runs a daily artifact refresh at 14:00 UTC and supports manual runs. [AWS staging](../deployment/aws_staging.md) refreshes during push builds and the weekly deployment. Retention and change counts require a previous snapshot in the same workspace. A clean runner starts without that history.

## Review and promote company seeds

The optional seed tools manage Greenhouse and Lever registry entries. Use a separate candidate file for experiments so validation can update it in place without altering the tracked list. The following sequence performs network requests, writes candidate and smoke reports and previews promotion.

```powershell
$review = "outputs/discovered_sources_probe_review.json"
.\.venv\Scripts\python.exe scripts\discover_sources.py --max-seeds 10 --checkpoint-size 5 --record-blocked-sources --output-file $review
.\.venv\Scripts\python.exe scripts\validate_sources.py --input-file $review --limit 100
.\.venv\Scripts\python.exe scripts\promote_sources.py --input-file $review --dry-run
.\.venv\Scripts\python.exe scripts\smoke_promotion_candidates.py --input-file $review
```

1. **Discover.** `discover_sources.py` reads `data/source_registry/company_seeds.json`, scans company and careers URLs sequentially and follows up to five high-intent same-site links per company by default. It merges checkpoints every 25 seeds by default. `--probe-direct-ats` optionally tries seed-derived board names when scanning yields no board. Blocked or rate-limited pages can become `manual_review` records with `blocked` status. These cannot be promoted.
2. **Validate.** `validate_sources.py` samples up to 100 postings per candidate by default. A successful, nonempty fetch needs at least one normalized job. The validator records internship title examples and an estimated internship fraction. Its score combines 0.60 times that fraction, 0.30 times the normalized fraction and 0.10, with a 0.15 deduction for an active registry duplicate. These sample scores guide permanent promotion only.
3. **Review.** `promote_sources.py` requires `validated` status and defaults to minimum score 0.45 and internship fraction 0.08. Direct probes must also meet 0.50 and 0.12 respectively. Check example titles and employer names before removing `--dry-run`, which updates the candidate file and both registries. Inactive entries require explicit `--reactivate-inactive-sources`.
4. **Smoke test.** `smoke_promotion_candidates.py` uses temporary registries, fetches promotable boards and ranks results against an example profile. To investigate the value of following priority links, run `compare_discovery_recall.py` and pass its report to the smoke script with `--input-format recall-added --validate-input`.

`scripts/run_source_pipeline.py` combines discovery, validation, promotion and legacy registry refresh. It can modify tracked registry files and generated job folders. Use `--skip-promotion --skip-refresh` and a dedicated `--discovered-file` to run just discovery and validation. For current three-provider publication, return to `scripts/refresh_job_corpus.py`.

## Regression coverage

The [acquisition integration tests](../../tests/test_acquisition.py) simulate board responses, rotation, retention, duplicate-only boards, policy failures and rollback in isolated workspaces. [Directory tests](../../tests/test_internship_feed.py) cover URL acceptance and duplicate resolution. [Admission tests](../../tests/test_admission.py) cover role evidence, expiry and availability rules.
