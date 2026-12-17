# Local workflows

[Project home](../../README.md) · [Architecture](../architecture/overview.md) · [Job acquisition](../architecture/source_acquisition_strategy.md) · [AWS staging](../deployment/aws_staging.md)

Run the PowerShell examples from the repository root. The demos use local servers, temporary profiles and either six sample files or a published snapshot. Use the development servers when your profile and run history should survive restarts.

## Install

The test matrix covers Python 3.12 and 3.13. The frontend CI job uses Node.js 24. Use `py -3.13` in the first command if that is your installed interpreter. Skip virtual environment creation if the project already has a working `.venv`.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
npm --prefix frontend ci
```

`requirements.txt` includes `requirements-runtime.txt` and adds test dependencies. Use the committed frontend lockfile with `npm ci`. On Linux or macOS, create the environment with `python3 -m venv .venv` and use `.venv/bin/python` in place of the Windows executable.

## Choose a workspace

| Workflow | Browser | API | Job directory | Profile storage |
| --- | --- | --- | --- | --- |
| Sample demo | [5178](http://127.0.0.1:5178) | [8017](http://127.0.0.1:8017/docs) | `data/sample_jobs` | Temporary |
| Live demo | [5180](http://127.0.0.1:5180) | [8018](http://127.0.0.1:8018/docs) | `data/acquired/jobs` | Temporary |
| Development | [5173](http://127.0.0.1:5173) | [8000](http://127.0.0.1:8000/docs) | Configured or auto-selected | `data/app/internlens.db` by default |

### Sample demo

```powershell
.\.venv\Scripts\python.exe scripts\run_demo.py
```

Open the sample workspace and choose **Fill example → Save profile → Find matches**. Expand **More detail** for match signals or **Details** for the posting. **Save**, **Mark applied** and **Hide role** update the tracker. **Open** follows the employer link. Marking a job applied does not submit a form.

Press Ctrl+C to stop the launcher. The demo database is temporary and both demo modes bypass the browser draft cache.

### Live demo

First publish a snapshot with [Refresh the corpus](#refresh-the-corpus). The launcher checks readiness before starting the UI.

```powershell
.\.venv\Scripts\python.exe scripts\run_demo.py --live
```

The badge counts all active jobs. A shortlist can be smaller after similar results and tracked states are filtered. The browser requests up to 1,000 matches and shows 20 per page. A new refresh updates the files. Choose **Find matches** again to generate a new shortlist.

### Try V4 matching

V3 is the default. In the profile editor, turn on **Role-focused matching** before importing a resume. To start a new demo with the switch already on, choose one of these commands. The ports and storage are the same as in the table above.

```powershell
.\.venv\Scripts\python.exe scripts\run_demo.py --v4
.\.venv\Scripts\python.exe scripts\run_demo.py --live --v4
```

1. Select **Choose resume** or **Import resume** to upload a TXT, Markdown, PDF or DOCX file up to 5 MiB. V4 shows only sections with new suggestions. You can also fill in the profile manually.
2. Review **Education**, **Skills** and **Experience**. Existing education entries stay in place until you change them. High-confidence skills start selected. Edit project cards or deselect them. **Skip step** excludes that section. **Back** lets you revisit choices.
3. In **Career goals**, check only preferences you want to change. You can add to or replace existing roles. To try the sample jobs, add **Machine Learning Engineer Intern**. Sponsorship changes require an explicit choice.
4. In **Review changes**, use **Edit** to revisit any section. **Cancel import** returns to your original form. **Save profile** saves your selections along with any earlier edits in that form. Reloading during review discards import selections.
5. Choose **Find matches** or **Explore internships**. V4 allows partial profiles. Leaving goals empty starts exploration without A grades. With goals selected, expand the counts under **Targeted search** to see direct matches, eligibility conflicts and filtered postings. Optionally enable **Include related roles in a separate group** in the profile editor, save and run again.

Save before reloading to retain projects, background and work eligibility details. For a return to V3, close any open resume review, turn off **Role-focused matching**, complete the required fields and save. Run **Find matches** again. Previously saved results retain their original assessments. See [ranking logic](../architecture/ranking_logic.md#v4-preview).

### Persistent development servers

In one terminal, start the API.

```powershell
.\.venv\Scripts\python.exe -m uvicorn src.api.app:app --reload
```

In a second terminal, start Vite.

```powershell
npm --prefix frontend run dev
```

The default dev account is `local_user`. The V3 editor requires a degree, graduation month, at least one major and three distinct skills. Use whole numbers for years of experience (zero or more) and available weeks (1–52 if supplied).

### Environment controls

Set backend variables in the API terminal before launching the process. Vite reads `frontend/.env.local` at startup. [The frontend example](../../frontend/.env.example) lists its settings.

| Variable | Default and use |
| --- | --- |
| `INTERNLENS_AUTH_MODE` | `dev` for local use. In `cognito` mode stored workflows require a verified bearer token. |
| `INTERNLENS_DB_PATH` | `data/app/internlens.db`. Use a separate file to isolate a development session. |
| `INTERNLENS_JOBS_DIR` | If unset, the API prefers `data/acquired/jobs` with a sibling `report.json`, then `data/processed/jobs`. |
| `INTERNLENS_CORS_ORIGINS` | Comma-separated browser origins. Defaults include `localhost` and `127.0.0.1` on port 5173. |
| `VITE_API_BASE_URL` | `http://127.0.0.1:8000` |
| `VITE_AUTH_MODE` | `dev` or `cognito`. Match the API's mode. |
| `VITE_RANKING_V4` | `false`. Set to `true` to start new forms in the V4 preview. Saved profiles and existing drafts retain their selected version. |

For a persistent workspace with sample jobs, set `$env:INTERNLENS_JOBS_DIR = "data/sample_jobs"` before starting Uvicorn. Clear that override with `$env:INTERNLENS_JOBS_DIR = $null` and restart to resume automatic selection. Restart the API after the first successful acquisition if it originally selected the legacy root.

For Cognito, configure `INTERNLENS_COGNITO_REGION`, `INTERNLENS_COGNITO_USER_POOL_ID` and `INTERNLENS_COGNITO_APP_CLIENT_ID` on the backend. Set `VITE_COGNITO_USER_POOL_ID` and `VITE_COGNITO_APP_CLIENT_ID` to the same pool and app client. See the [staging runbook](../deployment/aws_staging.md) for account and deployment settings.

## Refresh the corpus

The default path combines active Greenhouse, Lever and Ashby registries with a daily selection of additional boards. A preview still makes network requests, downloads postings and evaluates the policy. It leaves the published snapshot unchanged.

```powershell
.\.venv\Scripts\python.exe scripts\refresh_job_corpus.py --dry-run --report-file outputs/corpus_refresh_report.json
Get-Content -Raw outputs/corpus_refresh_report.json | ConvertFrom-Json | Select-Object ok, published, verified_jobs, verified_companies, failed_source_count, violations
```

Publish and check the new directory explicitly. The second command runs only after a successful refresh.

```powershell
.\.venv\Scripts\python.exe scripts\refresh_job_corpus.py --report-file outputs/corpus_refresh_report.json
if ($LASTEXITCODE -ne 0) { throw "Refresh failed. Inspect the refresh report and console output." }
.\.venv\Scripts\python.exe scripts\check_corpus_health.py --jobs-dir data/acquired/jobs --min-active-jobs 10 --output-file outputs/corpus_health.json
```

| Goal | Option or command |
| --- | --- |
| Use only curated boards from all three providers | `--discovery-budget 0` |
| Change the number of extra boards | `--discovery-budget 12` for up to 12 additional checks |
| Adjust concurrency and per-request timeout | `--workers 4 --timeout 60`. Choose 1 to 8 workers. |
| Set publication thresholds | Defaults are `--min-active-jobs 10 --min-companies 3 --min-successful-sources 1 --max-failed-sources 2`. |
| Inspect the same root as the local API | `.\.venv\Scripts\python.exe scripts\check_corpus_health.py` in a shell with matching environment variables |
| Refresh the legacy Greenhouse and Lever tree | `--registry-only` writes under `data/raw/` and `data/processed/jobs/`. |

**Watch the destination.** `--greenhouse-only`, `--lever-only`, `--greenhouse-all-jobs`, `--include-inactive` and `--limit` also select the legacy workflow. These options cannot be combined with `--dry-run`. The [source guide](../architecture/source_acquisition_strategy.md) covers single-board fetches, seed discovery, validation, promotion and recovery.

The latest successful manifest stays in `data/acquired/report.json`. A separate `--report-file` can describe a failed attempt. Compare `verified_jobs`, `retained_jobs`, `verified_by_origin` and `failed_sources` to distinguish newly checked postings from cached jobs. A successful response with zero qualifying jobs replaces that board's old listings on publication.

## Run the ranking CLI

The default profile comes from `data/processed/candidate_profile_example.json`. The CLI uses sample jobs unless `--jobs-dir` is supplied. Use `--output-dir` to separate experiments because repeated runs with the same options can overwrite exports.

```powershell
.\.venv\Scripts\python.exe scripts\run_baseline.py --top-k 5 --output-dir outputs/sample
.\.venv\Scripts\python.exe scripts\run_baseline.py --ranking-version v4 --top-k 5 --output-dir outputs/sample-v4
.\.venv\Scripts\python.exe scripts\run_baseline.py --feedback-path data/feedback/sample_feedback.json --output-dir outputs/feedback
.\.venv\Scripts\python.exe scripts\run_baseline.py --jobs-dir data/acquired/jobs --applyable-only --suppress-similar-results --top-k 20 --output-dir outputs/live
```

`--eligible-only` excludes blockers. `--applyable-only` removes `Skip`. `--suppress-similar-results` groups similar recommendations conservatively. Baseline and feedback runs write JSON and CSV files starting with `ranked_results` and `reranked_results` respectively. Use `--profile-path` to try another [candidate profile](../architecture/schema.md#candidate-profile-and-resume).

The CLI uses the profile's `ranking_version` or V3 if absent. `--ranking-version` overrides it for one run. V4 excludes blocked jobs and prints a `Coverage` summary with counts calculated before the top-k limit. Use `--include-adjacent` to admit related roles or `--strict-term` to exclude explicit conflicts with the profile's `target_term`. Both options require V4.

For a comparative report over four example profiles, explicitly select the new corpus. The report script defaults to the legacy path.

```powershell
.\.venv\Scripts\python.exe scripts\generate_ranking_quality_report.py --jobs-dir data/acquired/jobs --top-k 20 --output-file outputs/ranking_quality_report.md --json-output-file outputs/ranking_quality_report.json
```

## Exercise the API

These examples use a local dev API on port 8000. For a running sample demo, substitute port 8017. The live demo uses 8018. The [interactive API reference](http://127.0.0.1:8000/docs) lists the request schemas.

### Stateless sample request

```powershell
$api = "http://127.0.0.1:8000"
Invoke-RestMethod "$api/health"
$exampleBody = @{
  profile_path = "data/processed/candidate_profile_example.json"
  jobs_dir = "data/sample_jobs"
  include_debug = $true
  top_k = 3
} | ConvertTo-Json
$matchesResponse = Invoke-RestMethod "$api/recommend" -Method Post -ContentType "application/json" -Body $exampleBody
$matchesResponse.results | Select-Object job_id, company, title, recommendation, score
```

The HTTP API accepts the bundled profile and feedback paths or inline `profile_data` and `feedback_data`. It permits the configured job root, the sample jobs and their subdirectories. The local CLI can use custom paths. Deployment bundles omit the local examples.

### Compare exploration and targeted matching

Use the same `$api` as above. This example starts with a partial V4 profile, then selects a goal from the shared catalog. Neither request changes your saved profile.

```powershell
$catalog = Invoke-RestMethod "$api/catalog"
$draft = @{ profile_id = "preview"; ranking_version = "v4"; extracted_skills = @("Python", "PyTorch") }
$query = @{ profile_data = $draft; jobs_dir = "data/sample_jobs"; top_k = 3 }
$explore = Invoke-RestMethod "$api/recommend" -Method Post -ContentType "application/json" -Body ($query | ConvertTo-Json -Depth 5)
$draft.preferred_roles = @($catalog.roles | Where-Object id -eq "ml" | Select-Object -ExpandProperty label)
$targeted = Invoke-RestMethod "$api/recommend" -Method Post -ContentType "application/json" -Body ($query | ConvertTo-Json -Depth 5)
$explore.coverage, $targeted.coverage | Select-Object mode, direct, blocked_direct, hidden_direct, adjacent
$targeted.results | Select-Object title, matched_role, role_relation, priority_band, verification_issues
```

The first response should report `explore` and the second `targeted`. On the six sample jobs, the targeted run finds two direct matches and counts three adjacent roles outside the selected scope.

For a resume upload, send a multipart `file` to `POST /me/profile/resume?version=v4`. Read proposed goals from `suggestions.preferred_roles` and submit only confirmed choices in `preferred_roles`. Set `ranking_version` on the profile independently of the upload version. See [V4 profile and run fields](../architecture/schema.md#v4-profile-and-run-fields).

### Save a profile and track a job

Continue in the same shell. The following requests write a profile, run and saved job under the separate dev identity `docs_example`. Repeating the example updates that profile and creates another run.

```powershell
$headers = @{ "X-InternLens-User-Id" = "docs_example" }
$candidate = Get-Content -Raw data/processed/candidate_profile_example.json | ConvertFrom-Json
$accountBody = $candidate | Select-Object -Property * -ExcludeProperty profile_id | ConvertTo-Json -Depth 5
Invoke-RestMethod "$api/me/profile" -Headers $headers -Method Put -ContentType "application/json" -Body $accountBody
$runBody = @{ jobs_dir = "data/sample_jobs"; top_k = 3; include_debug = $true } | ConvertTo-Json
$run = Invoke-RestMethod "$api/me/recommend" -Headers $headers -Method Post -ContentType "application/json" -Body $runBody
$jobId = $run.results[0].job_id
$actionBody = @{ action = "save"; run_id = $run.run_id } | ConvertTo-Json
Invoke-RestMethod "$api/me/jobs/$jobId/action" -Headers $headers -Method Post -ContentType "application/json" -Body $actionBody
Invoke-RestMethod "$api/me/recommendations/$($run.run_id)" -Headers $headers
Invoke-RestMethod "$api/jobs/$($jobId)?jobs_dir=data/sample_jobs"
Invoke-RestMethod "$api/me/dashboard" -Headers $headers
```

Use `save_run=false` for a one-off stored-profile request. Set `jobs_dir` to the same value on detail lookups as on the recommendation request. [Data contracts](../architecture/schema.md) describes actions, state transitions and feedback.

| Task | Routes |
| --- | --- |
| Account profile and resume | `GET /catalog`, `GET /me/profile`, `PUT /me/profile`, `PATCH /me/profile`, `POST /me/profile/resume` with multipart field `file` |
| Account recommendations | `POST /me/recommend`, `GET /me/recommendations/{run_id}`, `GET /me/dashboard` |
| Track applications | `POST /me/jobs/{job_id}/action`, `GET /me/saved-jobs`, `GET /me/applied-jobs`, `GET /me/dismissed-jobs` |
| Named profiles | `POST /profiles`, `GET /profiles/{profile_id}`, `PATCH /profiles/{profile_id}` |
| Named profile runs | `POST /profiles/{profile_id}/recommend`, `GET /profiles/{profile_id}/recommendations`, `GET /profiles/{profile_id}/recommendations/{run_id}` |
| Named profile activity | `GET /profiles/{profile_id}/dashboard`, `GET /profiles/{profile_id}/summary`, `GET /profiles/{profile_id}/activity`, `GET /profiles/{profile_id}/feedback`, `POST /profiles/{profile_id}/feedback` |

## Validate changes

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts\evaluate_ranking.py --check
npm --prefix frontend run lint
npm --prefix frontend test
npm --prefix frontend run build
```

The [ranking evaluation](../architecture/ranking_evaluation.md) checks a fixed fixture independently of current boards. For a V4 review without a downloaded snapshot, run the following diagnostics.

```powershell
.\.venv\Scripts\python.exe scripts\evaluate_general_resumes.py --version v4 --parse-only
.\.venv\Scripts\python.exe scripts\evaluate_ranking.py --version v4
```

The second command reports the existing benchmark thresholds. Adding `--check` returns a nonzero exit code if any threshold is missed. See the [V4 comparison](../architecture/ranking_evaluation.md#v4-comparison) for the current failures and the separate snapshot-based checks.

For browser tests, stop any sample demo using ports 5178 and 8017. The [Playwright configuration](../../frontend/playwright.config.js) also starts a separate account preview on port 5179. The live demo uses other ports.

```powershell
Push-Location frontend
try {
    npx playwright install chromium
    npm run test:e2e
} finally {
    Pop-Location
}
```

To use installed Microsoft Edge instead, set `$env:PLAYWRIGHT_CHANNEL = "msedge"` and run `npm --prefix frontend run test:e2e`. Clear the override with `$env:PLAYWRIGHT_CHANNEL = $null`. GitHub Actions runs browser tests against a local API and sample corpus. The tests cover V4 goal confirmation and saved recommendations as well as the account preview. For remote readiness, authentication and deployment smoke checks, use the [staging runbook](../deployment/aws_staging.md#post-deploy-checks).

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| `GET /health` returns 200 and `GET /ready` returns 503 | Check the selected root and its expiry with `check_corpus_health.py`. The API can serve saved runs while new matches are unavailable. |
| The API still shows old jobs | Check `INTERNLENS_JOBS_DIR`, restart after the first publication and create a fresh shortlist. Stored runs retain their original results. |
| An API request returns 409 in dev mode | Check whether the frontend is sending a bearer token to a dev API. Match both auth modes. |
| A refresh reports a lock or failed rollback | Follow the [snapshot recovery steps](../architecture/source_acquisition_strategy.md#recover-an-interrupted-refresh). Preserve any named backup. |
| A recommendation card exists but job details return 404 | Confirm `jobs_dir`. The posting may have left the latest snapshot since the run was saved. |

Keep personal files in the ignored `data/sample_resume/` directory. Keep `data/app/`, `data/acquired/`, staging workspaces and generated reports out of commits. Some legacy data and files in `outputs/` are tracked. Check `git status` after running legacy refreshes or exports.
