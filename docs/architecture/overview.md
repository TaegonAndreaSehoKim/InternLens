# InternLens architecture

[Project home](../../README.md) · [Local workflows](../development/local_workflows.md) · [Data contracts](schema.md) · [Deployment](../deployment/aws_staging.md)

InternLens has two independent workflows. A scheduled or manual refresh builds a snapshot of internship postings. Each recommendation request reads a snapshot and scores its active jobs against a candidate profile. Users can view previous shortlists even when a refresh fails or the current jobs expire.

## What runs where

```mermaid
flowchart TD
    subgraph Refresh
        Registry["Active registries"] --> Plan["Select boards"]
        Feed["Public internship directory"] --> Plan
        Plan --> Adapters["Greenhouse, Lever and Ashby clients"]
        Adapters --> Filter["Admission and deduplication"]
        Filter --> Gate{"Publication policy met?"}
        Gate -->|yes| Publish["Install snapshot"]
        Gate -->|no| Keep["Keep previous snapshot"]
    end
    Publish --> Files["Selected job directory"]
    Keep --> Files
    subgraph Application
        Files --> Loader["Active job loader"]
        Files --> Index["Detail index"]
        Loader --> Ranking["Scoring, feedback and filters"]
        Ranking --> CLI["CLI and exports"]
        Ranking --> API["FastAPI"]
        Index --> API
        DB[("SQLite")] <--> API
        API <--> UI["React workspace"]
    end
```

The two workflows share normalized job files. Refreshing a board does not update saved recommendations, an applicant's profile or their job states. A browser request for matches does not start a crawl.

## From a board hint to a published job

1. [Board planning](../../src/ingestion/board_plan.py) reads three curated registries. The [directory reader](../../src/discovery/internship_feed.py) extracts provider and board identifiers from visible, active postings. Explicitly inactive registrations take precedence. The default discovery budget adds 24 high-volume boards and 12 rotating candidates when the pool is large enough.
2. [Board fetching](../../src/ingestion/board_fetch.py) uses the providers' public APIs. The directory can suggest an employer, but only an official board response can supply a posting. A cheap prefilter limits expensive normalization. [Admission rules](../../src/ingestion/admission.py) check for credible internship evidence, identity, details, usable links, deadlines and closure signals before candidate-specific scoring.
3. [Acquisition](../../src/ingestion/acquisition.py) merges results in plan order. A successful board replaces its old jobs, even if empty. Failed or unselected boards can contribute still-valid jobs until their original expiry. Explicitly disabled boards are dropped. Fresh records take precedence during duplicate suppression.
4. Only freshly verified, distinct jobs qualify for the publication thresholds. The defaults require **10 jobs, 3 employers, at least 1 productive board and at most 2 failed boards**. On success the publisher installs `data/acquired/` with job files, compressed board responses and a manifest. A dry run or rejected refresh leaves the current snapshot in place.

The writer uses `data/.acquisition.lock` and stages outside the active directory. Directory replacement has a short interval during which a reader may miss the path. A failed install attempts rollback and preserves the backup if restoration fails. The [acquisition guide](source_acquisition_strategy.md) documents fallback, storage, diagnostics and the separate seed-review pipeline.

## Which jobs a reader sees

| Reader | Source selection |
| --- | --- |
| API and `GET /ready` | Read `INTERNLENS_JOBS_DIR` at startup. Otherwise prefer `data/acquired/jobs` with its sibling `report.json`, then fall back to `data/processed/jobs`. |
| `scripts/check_corpus_health.py` | Same choice at invocation. An explicit `--jobs-dir` takes precedence. |
| Demo launcher | Sample mode selects `data/sample_jobs`. Live mode selects `data/acquired/jobs`. Both use temporary SQLite databases. |
| `scripts/run_baseline.py` | Defaults to `data/sample_jobs`. Pass `--jobs-dir` for a published snapshot or subdirectory. |
| `scripts/package_eb.py` | Selects the published local corpus or the legacy fallback and places only the selected job tree under `data/processed/jobs` in the bundle. |

The API resolves its default root once. Restart it after publishing the first acquired snapshot if the process started on the legacy path. Subsequent refreshes at the same root are visible to new reads. An expired snapshot does not trigger an automatic switch back to older data.

[Job loading](../../src/preprocessing/job_parser.py) recursively validates JSON files, removes expired jobs and resolves duplicate IDs and content. [JobIndex](../../src/storage/job_index.py) serves details by ID from a bounded process-local cache. It scans a file metadata fingerprint to detect changes and retains expired records and distinct IDs if those files still exist. A removed file can produce a detail `404` even though a saved run still contains the result.

## From a profile to a shortlist

The CLI and API normalize profile input through the [profile parser](../../src/preprocessing/profile_parser.py) and call [`build_shortlist`](../../src/ranking/pipeline.py). The pipeline scores the active jobs, optionally reranks with feedback, applies output filters, removes excluded job IDs and takes the requested number of results. The API builds the overview from the complete filtered list before truncation. See [ranking logic](ranking_logic.md) and the [evaluation protocol](ranking_evaluation.md).

| Request | Behavior |
| --- | --- |
| `POST /recommend` | Stateless ranking with inline inputs or the bundled examples when present. |
| `POST /me/recommend` | Loads the account's `default` profile, feedback and current state. Saves a run by default. |
| `POST /profiles/{profile_id}/recommend` | Same stored-profile workflow with an explicit profile ID within the current account. |
| `GET /me/recommendations/{run_id}` | Reads stored results and overlays current job states without rescoring. |

[FastAPI routes](../../src/api/app.py) translate the shared output into [Pydantic responses](../../src/api/models.py). The [dashboard module](../../src/api/dashboard.py) assembles activity, next actions, recent runs and tracked jobs from [SQLite history](../../src/storage/profile_store.py). Changing a job state and recording the corresponding feedback share one transaction. Clearing the state leaves prior feedback events in history.

## Browser and identity

[The React entry point](../../frontend/src/main.jsx) selects the authentication mode. [App](../../frontend/src/App.jsx) composes profile editing, dashboard, shortlist and detail views. [`useWorkspace`](../../frontend/src/useWorkspace.js) restores the account, checks readiness, runs recommendations and coordinates job actions.

- In development, the API uses `local_user` or the `X-InternLens-User-Id` header. This is a local testing convention. A bearer request to a dev API returns `409` to prevent accidental writes to a shared profile.
- In Cognito mode, the [API verifier](../../src/api/auth.py) scopes stored data by the verified token's `sub`. The browser refreshes access tokens as needed and retries a `401` once. Sign-out clears the account's browser cache.
- The normal workspace scopes its draft, selected run and recommendation filter to the account. Both demo modes skip browser draft persistence. Resume parsing returns suggestions for review. Saving the profile persists the selected fields.
- The workspace requests up to 1,000 results with debug details and similar-result suppression, excludes applied and hidden jobs by default and paginates locally in groups of 20. Search, sorting and action filters operate on the returned results. Following an application link and marking a job applied are separate actions.

## Availability and deployment

`GET /health` reports liveness. `GET /ready` checks for at least one active job in the configured corpus. It returns `503` if the corpus is missing, invalid, empty or fully expired. Users can retry readiness and still inspect stored runs and job states. The stricter publication thresholds protect the refresh process.

The [test workflow](../../.github/workflows/python-tests.yml) covers backend tests, ranking regression cases, frontend checks and browser flows. The [daily refresh workflow](../../.github/workflows/refresh-job-corpus.yml) uploads artifacts on GitHub. AWS staging uses separate push and weekly CodeBuild paths. [The deployment runbook](../deployment/aws_staging.md) describes those paths and recovery.

SQLite stores account state on the configured filesystem. It provides no replication across application instances. Job data is a point-in-time snapshot, and employers can close roles between checks. The ranking model is heuristic and cannot determine final hiring eligibility.
