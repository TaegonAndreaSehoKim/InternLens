# Data contracts

[System overview](overview.md) · [Source acquisition](source_acquisition_strategy.md) · [Local API examples](../development/local_workflows.md#exercise-the-api)

Use [`src/api/models.py`](../../src/api/models.py) for HTTP field types and [`src/api/app.py`](../../src/api/app.py) for routes and response construction. A running API exposes `GET /openapi.json` and interactive documentation at `/docs`. The on-disk job schema and the subset returned on recommendation cards serve different purposes.

## Published snapshot

The default [refresh command](../../scripts/refresh_job_corpus.py) installs a complete directory on successful publication.

```text
data/
  source_registry/
    greenhouse_targets.json
    lever_targets.json
    ashby_targets.json
  acquired/
    report.json
    raw/<provider>/<board>.json.gz
    jobs/<provider>/<board>/<job_id>.json
  sample_jobs/*.json
  processed/candidate_profile_example.json
  feedback/sample_feedback.json
  app/internlens.db
```

| Artifact | Format and lifetime |
| --- | --- |
| Registries | JSON arrays. The board key is `board_token` for Greenhouse, `site_name` for Lever and `board` for Ashby. Entries can include `company_name` and `active`. |
| `acquired/raw/` | One compressed JSON array per successful board in the latest refresh. The arrays contain provider posting objects before normalization. Ashby keeps only listed jobs. There is no per-row InternLens envelope. |
| `acquired/jobs/` | One normalized JSON object per accepted, deduplicated job. Jobs carried forward from a previous run may have no corresponding raw response in the new snapshot. |
| `acquired/report.json` | The manifest for the installed snapshot. `snapshot_version` is currently `1`. |
| `--report-file` | Optional external report for the attempted refresh, including dry runs and policy failures. Store it outside `data/acquired/` so it cannot replace the manifest. |

The original registry scripts write timestamped arrays in `data/raw/` and job JSON under `data/processed/jobs/`. The latter remains the API fallback and the runtime path in backend bundles. Point job loaders at the **jobs directory**. The manifest is a separate JSON contract.

### Reading a refresh report

| Question | Fields |
| --- | --- |
| What was attempted? | `started_at`, `completed_at`, `policy`, `discovery`, `entries_selected` |
| Which requests worked? | `successful_source_count`, `failed_source_count`, `successful_sources`, `failed_sources`, `provider_summaries` |
| What survived admission? | `scanned`, `rejected` by reason and `total_filtered_jobs` before deduplication |
| What qualified for publication? | `productive_source_count`, `verified_jobs`, `verified_companies`, `verified_by_origin` |
| What is in the proposed snapshot? | `total_processed_jobs`, `by_provider`, `retained_jobs`, `duplicates`, `new_jobs`, `removed_jobs` |
| Did it replace the previous snapshot? | `ok`, `violations`, `dry_run`, `published` |

`total_processed_jobs` equals `verified_jobs + retained_jobs`. `new_jobs` and `removed_jobs` count differences in job IDs relative to the prior snapshot. A posting can be verified again without being new. A dry run can meet all policy checks with `ok=true` and `published=false`. A successful board with no surviving jobs contributes nothing to `productive_source_count`.

## Normalized job

[`REQUIRED_JOB_FIELDS`](../../src/preprocessing/job_parser.py) defines eleven keys. The loader checks their presence, converts their values to trimmed text and preserves additional metadata. The acquisition policy imposes further requirements before publication. Manual fixtures can legitimately omit the optional fields.

```json
{
  "job_id": "manual_001",
  "source": "manual",
  "company": "Example Labs",
  "title": "Software Engineering Intern",
  "location": "Atlanta, GA",
  "description": "Build and test Python services.",
  "min_qualifications": "Python and SQL",
  "preferred_qualifications": "Git",
  "posting_date": "2026-12-01",
  "sponsorship_info": "",
  "employment_type": "Internship"
}
```

| Field group | Meaning |
| --- | --- |
| `job_id`, `source` | A stable application key and the originating provider. Provider adapters construct IDs from source, board and native posting identifier. Use the full `job_id` for actions and feedback. |
| `company`, `title`, `location` | Display strings. The acquisition path can use the employer's Greenhouse name for discovered boards. A Lever department remains separate from the employer. |
| `description`, `min_qualifications`, `preferred_qualifications` | Cleaned text. Qualification sections can be empty when a board has no reliable section boundaries. |
| `posting_date` | Provider date when available, typically `YYYY-MM-DD`. Greenhouse prefers `first_published` and falls back to `updated_at`. Lever uses `createdAt` and Ashby uses `publishedAt`. |
| `sponsorship_info`, `employment_type` | Source evidence and employment label. The loader can infer sponsorship evidence from text. An empty policy field leaves sponsorship unknown. |

### Optional metadata and time

| Field | Meaning |
| --- | --- |
| `source_site`, `source_job_id` | Board or site token and provider-native ID. |
| `source_url`, `application_url` | Posting and application URLs. Acquisition needs at least one usable URL. The API chooses `application_url` first, then `source_url`. |
| `department`, `team`, `remote_status` | Organization and work mode. `remote_status` can be `remote`, `hybrid`, `onsite` or empty. |
| `first_seen_at` | First observation preserved while the job ID remains in successive snapshots. A removed job that later returns can receive a new timestamp. |
| `fetched_at` | UTC refresh timestamp of the last successful source verification. It stays unchanged when an old job is retained. |
| `freshness_days` | Integer source-check window, normally 7 days. |
| `application_deadline`, `expires_at` | A supplied deadline can shorten the verification window. The active loader excludes a job when its parsed `expires_at` is at or before the current time. |

The posting date influences ranking. The verification window controls eligibility for a fresh run. Missing or unparsable `expires_at` alone does not expire a legacy fixture. [Job details](../../src/storage/job_index.py) can still resolve expired records present on disk. `first_seen_at` and `application_deadline` are snapshot metadata and are absent from the current `JobDetailResponse`.

## Candidate profile and resume

A complete example for file-based ranking or `POST /recommend` under `profile_data` follows.

```json
{
  "profile_id": "example",
  "resume_text": "",
  "degree_level": "Bachelor's",
  "majors": ["Computer Science"],
  "grad_date": "2028-05",
  "preferred_roles": ["Software Engineering Intern"],
  "preferred_locations": ["Atlanta"],
  "target_industries": ["Software"],
  "sponsorship_need": false,
  "extracted_skills": ["Python", "SQL", "Git"],
  "years_of_experience": 0,
  "notes": ""
}
```

- The [profile parser](../../src/preprocessing/profile_parser.py) requires `profile_id`, `resume_text`, `degree_level`, `grad_date`, `preferred_roles`, `preferred_locations`, `sponsorship_need` and `extracted_skills` in a file. Use JSON arrays for lists and a boolean for sponsorship.
- HTTP profile models supply empty lists for omitted list fields. `PUT /me/profile` uses the account's `default` ID. Omit `profile_id` from its request. Named profiles use `POST /profiles` and `PATCH /profiles/{profile_id}`. A patch must contain at least one non-null field.
- Normalization lowercases matching fields and collapses whitespace. A nonempty `majors` list takes precedence over legacy `major`. The first entry becomes `major`, with `other` as fallback. `skill_set` is an internal Python set. Stored profile responses include `created_at` and `updated_at`.
- `POST /me/profile/resume` accepts a multipart `file` up to 5 MiB in TXT, Markdown, PDF or DOCX format. The [parser](../../src/preprocessing/resume_parser.py) returns `filename`, `parsed_profile`, grouped `suggestions`, `warnings` and `extracted_text_preview` through the API. Parsing alone leaves the saved profile unchanged.

## Recommendations and feedback

`POST /recommend` needs `profile_data` or the bundled `profile_path`. Optional feedback follows the same inline or bundled-file pattern. Inline data takes precedence. Stored-profile requests obtain the profile and feedback from SQLite. HTTP job paths are limited to the configured corpus, the sample directory and their subdirectories.

| Request option | Default | Effect |
| --- | --- | --- |
| `top_k` | `10` | Integer from 1 to 1,000. Limits returned results after filtering. |
| `eligible_only`, `applyable_only` | `false` | Require no blockers or remove `Skip` results respectively. |
| `suppress_similar_results` | `false` | Apply the optional shortlist similarity filter. |
| `include_debug` | `false` | Include scores, reasons, skills, blockers, component scores and applicable feedback details. |
| `include_feedback`, `exclude_dismissed`, `exclude_applied`, `save_run` | `true` | Stored-profile requests only. Control feedback, current state exclusions and persistence. |

`RecommendResponse` distinguishes `total_jobs_scored` from `returned_jobs`. The `overview` covers filtered results before the limit. Each result includes identity, `recommendation` (`apply_now`, `apply_later`, `skip`), `fit_level`, `eligibility_status`, `summary`, `why_apply` and `watchouts`. When available it also carries a link, freshness and user state. A persisted run adds `run_id`. See [ranking logic](ranking_logic.md) for the scoring rules.

The [feedback reader](../../src/ranking/feedback_reranker.py) accepts a profile identifier and a list of events. For a named-profile feedback request, the ID must match the URL.

```json
{
  "profile_id": "example",
  "events": [
    { "job_id": "manual_001", "feedback_label": "saved" }
  ]
}
```

### Actions and persistence

The unified `POST /me/jobs/{job_id}/action` and `POST /profiles/{profile_id}/jobs/{job_id}/action` routes accept `action` and an optional `run_id`. A supplied run must belong to the profile and contain the job when a snapshot is created.

| Action | Current state | Feedback on transition |
| --- | --- | --- |
| `save` | `saved` | `saved` |
| `apply` | `applied` | `applied` |
| `dismiss` | `dismissed` (Hidden in the UI) | `skipped` |
| `clear` | Remove state | No new event. Existing feedback remains. |

[SQLite storage](../../src/storage/profile_store.py) uses `profiles`, `feedback_events`, `recommendation_runs`, `recommendation_run_results` and `profile_job_states`. A user and profile can have only one current state for a job. State writes and corresponding feedback share a transaction. Repeating the same action for the same run avoids a second feedback event.

Run history stores ordered result snapshots and a summary. Reopening a run overlays current job states. A tracked job can retain its result snapshot even after the posting leaves the current corpus. The dashboard combines recent runs, tracked jobs, summary counts, activity and suggested next actions.
