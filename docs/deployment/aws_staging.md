# AWS staging deployment

Amplify Hosting serves the InternLens React app. CloudFront routes API requests to the FastAPI backend on Elastic Beanstalk (EB). The staging host uses SQLite for account data. Build workers collect internships before deployment, so the API can serve a local set of postings without calling employers during a recommendation request.

This runbook describes the checked-in build files. The [recorded AWS resources](#recorded-aws-resources) identify environments from previous deployments. Confirm the account, region, branch, target environment and active versions before a release. A local test run or a GitHub Actions result alone cannot confirm what AWS is serving.

## Which workflow runs?

| Trigger | Definition | Checks and output |
| --- | --- | --- |
| Connected Amplify branch (`main` in staging) | [amplify.yml](../../amplify.yml) | Runs `npm ci` and `npm run build` in `frontend/`, then publishes `dist/`. |
| Connected CodePipeline branch (`main` in staging) | [buildspec.yml](../../buildspec.yml) | Runs pytest, refreshes the corpus, checks its health, packages the backend and extracts it to `eb-runtime/`. The deploy action receives the contents of this directory. |
| Scheduled or manual CodeBuild run | [buildspec.weekly-refresh.yml](../../buildspec.weekly-refresh.yml) | Refreshes, checks health, runs pytest, builds the ZIP, uploads it to S3, updates EB and checks the deployed version label. |
| Push or pull request to `main` | [python-tests.yml](../../.github/workflows/python-tests.yml) | Runs pytest and the curated ranking check on Python 3.12 and 3.13. The Node 24 job runs ESLint, Vitest, the Vite build and Playwright against a local sample API. |
| Daily at 14:00 UTC or manual dispatch | [refresh-job-corpus.yml](../../.github/workflows/refresh-job-corpus.yml) | Produces the `refreshed-job-corpus` GitHub artifact, including `data/acquired/` and available reports. It has no staging deploy step. |

The frontend build, backend pipeline and GitHub checks can finish at different times. Check the source revision in each service. GitHub's browser tests use a local API and cover the public preview without signing in to a real Cognito account.

## Staging configuration

Use the actual resource IDs from the selected environment. The values below show the recorded staging endpoints with placeholders for the account-specific settings.

### Elastic Beanstalk

```text
INTERNLENS_AUTH_MODE=cognito
INTERNLENS_COGNITO_REGION=us-east-2
INTERNLENS_COGNITO_USER_POOL_ID=<user-pool-id>
INTERNLENS_COGNITO_APP_CLIENT_ID=<public-app-client-id>
INTERNLENS_CORS_ORIGINS=https://main.d1d00e49guhewo.amplifyapp.com
INTERNLENS_JOBS_DIR=data/processed/jobs
INTERNLENS_DB_PATH=data/app/internlens.db
```

- The API resolves relative paths from the application root. Keep the host's `INTERNLENS_JOBS_DIR` aligned with the [bundle layout](#backend-bundle). Leave the variable unset in CodeBuild so the health check selects the new snapshot.
- `INTERNLENS_CORS_ORIGINS` accepts comma-separated origins. Include the deployed frontend origin exactly. If omitted, the API defaults to the two local Vite origins on port 5173.
- SQLite stores profiles, feedback, runs and actions by user. The application creates its parent directory and upgrades the schema when needed. The ZIP excludes the database. Preserve any data you need across a replacement or redeploy separately and check schema compatibility before rolling back code.
- The [Procfile](../../Procfile) starts `uvicorn src.api.app:app --host 0.0.0.0 --port ${PORT:-8000}`. A single-instance Python web server matches the recorded staging setup.

### Amplify and Cognito

```text
AMPLIFY_MONOREPO_APP_ROOT=frontend
VITE_API_BASE_URL=https://d187u93cen5bw8.cloudfront.net
VITE_AUTH_MODE=cognito
VITE_RANKING_V4=false
VITE_COGNITO_USER_POOL_ID=<same-user-pool-id>
VITE_COGNITO_APP_CLIENT_ID=<same-public-app-client-id>
```

Configure these values before the frontend build. Rebuild after changing them. Keep `VITE_SAMPLE_MODE` and `VITE_LIVE_MODE` unset in staging. They belong to the local demo launcher. Only put public configuration in `VITE_*` variables.

Leave `VITE_RANKING_V4` unset or false to start new profiles on V3. This controls the initial form only. The V4 switch remains available, and a saved V4 profile stays on V4. The [comparison](../architecture/ranking_evaluation.md#v4-comparison) explains why the default has not changed.

The in-app email/password flow uses a public Cognito client with SRP and self-service sign-up. The frontend requests an access token for the current user and retries a `401` once with a forced refresh. The [API verifier](../../src/api/auth.py) checks the issuer, token type, app client and subject. Both layers default to `dev` if the auth mode is absent. In that mode a stored-profile request without credentials can use `X-InternLens-User-Id` or the shared `local_user`. A request carrying an Authorization header to a protected route in dev mode returns `409`. Keep the browser and API modes in sync.

The recorded CloudFront distribution provided HTTPS to the browser and used the EB hostname as an HTTP origin with API caching disabled. When checking the distribution, verify the origin, request methods, OPTIONS preflight, authorization forwarding and CORS headers. Confirm the actual origin transport and access settings before using real account data.

## Refresh and release checks

Both AWS buildspecs create `.build-env` with Python 3.12, install [requirements.txt](../../requirements.txt) and run `python -m pip check`. This file includes [requirements-runtime.txt](../../requirements-runtime.txt) plus test dependencies. The GitHub artifact workflow installs only runtime dependencies.

The [acquisition workflow](../architecture/source_acquisition_strategy.md) reads active Greenhouse, Lever and Ashby registries and considers up to 36 additional boards from the public internship directory. It uses four workers by default. Jobs come from the employers' ATS responses. Retryable board requests get up to three attempts in total. If discovery fails, review `discovery.status` and `discovery.error` in the report. Registry boards and any available previous board candidates can still run.

| Check | Default for both AWS buildspecs | Meaning |
| --- | --- | --- |
| Request timeout | `REFRESH_TIMEOUT_SECONDS=180` | Passed to `refresh_job_corpus.py --timeout`. The standalone script defaults to 60 seconds. |
| Failed boards | `MAX_FAILED_SOURCES=2` | At most two final board failures after retries. |
| Productive boards | `--min-successful-sources 1` | At least one board must contribute a freshly verified job after deduplication. |
| Fresh jobs and employers | 10 jobs and 3 companies | Defaults of `refresh_job_corpus.py`. Retained jobs do not qualify. |
| Published corpus health | `MIN_ACTIVE_JOBS=1` | Separate post-refresh check of active jobs via `check_corpus_health.py`. The GitHub artifact workflow uses 10. |

Changing `MIN_ACTIVE_JOBS` in CodeBuild only changes the last check. The refresh itself still needs the policy minimums. A board that responds successfully with zero usable jobs increases `successful_source_count` but cannot increase `productive_source_count`.

On a successful publication, `data/acquired/` contains `jobs/`, compressed `raw/` responses and `report.json`. The two buildspecs also request `outputs/corpus_refresh_report.json` and `outputs/corpus_health.json`. Review `violations`, `failed_sources`, `verified_jobs`, `verified_companies`, `verified_by_origin` and `retained_jobs` when coverage changes.

- A confirmed empty board removes its previous jobs. Jobs from failed or rotated boards can survive only to their original expiry and only if a previous snapshot exists in that workspace. The buildspecs do not retrieve a previous snapshot from the running server.
- A failed publication policy exits unsuccessfully and leaves an existing snapshot unchanged. A policy failure can still produce a refresh report. The subsequent health report may be absent. GitHub artifact upload runs under `if: always()` to preserve available diagnostics.
- The default freshness period is seven days, sometimes shorter for a specific deadline. A weekly start time leaves no allowance for build time, deployment or retries. Monitor `/ready` independently and allow a refresh margin when configuring the schedule. The daily GitHub artifact never extends the validity of the deployed corpus.

## Backend bundle

Use [scripts/package_eb.py](../../scripts/package_eb.py) to build the deployable ZIP. Its default output is `outputs/internlens_eb_backend.zip` and its default size limit is 500 MiB. The archive root must contain the following files and directories.

```text
Procfile
requirements.txt
src/
data/processed/jobs/
```

The packager renames `requirements-runtime.txt` to `requirements.txt` inside the archive. It selects `data/acquired/jobs/` when that directory and its sibling `report.json` exist. Otherwise it selects `data/processed/jobs/`. Both inputs map to `data/processed/jobs/` in the ZIP. The packager ignores `INTERNLENS_JOBS_DIR`. Raw responses, registry files, acquisition reports, sample profiles, sample jobs, SQLite state and frontend files stay outside the runtime archive. Use inline `profile_data` for public API checks.

The [EB ignore file](../../.ebignore) excludes the local acquisition tree. Directly archiving the checkout bypasses the packager's path and dependency mappings. Use `--without-jobs` only when a separate process supplies a corpus at the configured runtime path.

### Reproduce a release locally

Run the following in PowerShell from the repository root with a prepared [local environment](../development/local_workflows.md). This performs a live refresh and replaces the local snapshot if the policy passes. It makes no AWS deployment. Stop on any failed command to avoid packaging a stale snapshot.

```powershell
$python = ".\.venv\Scripts\python.exe"
& $python -m pip check
if ($LASTEXITCODE) { throw "Dependency check failed" }
& $python -m pytest -q
if ($LASTEXITCODE) { throw "Backend tests failed" }
& $python scripts\refresh_job_corpus.py --timeout 180 --min-successful-sources 1 --max-failed-sources 2 --report-file outputs\corpus_refresh_report.json
if ($LASTEXITCODE) { throw "Refresh failed" }
& $python scripts\check_corpus_health.py --jobs-dir data/acquired/jobs --min-active-jobs 1 --output-file outputs\corpus_health.json
if ($LASTEXITCODE) { throw "Corpus health check failed" }
& $python scripts\package_eb.py
if ($LASTEXITCODE) { throw "Packaging failed" }
& $python -m zipfile -t outputs\internlens_eb_backend.zip
```

For a manual deployment, upload the ZIP as the EB application version. For CodePipeline, the buildspec extracts it into `eb-runtime/` and exports its contents with relative paths intact. Select this build output as the deploy input. Passing the original source artifact or a ZIP inside another ZIP breaks the expected root layout.

## Push deployment

1. In the staging account, check the configured CLI identity and region, for example with `aws sts get-caller-identity` and `aws configure get region`. The recorded region is `us-east-2`.
2. Connect CodePipeline's source to `TaegonAndreaSehoKim/InternLens` on `main`. Check the push filter and `DetectChanges`.
3. Point the build action at a Linux CodeBuild project with Python 3.12 and the root `buildspec.yml`. Connect its output artifact to the EB deploy action for the intended application and environment.
4. Follow Source, Build and Deploy for the target commit. Compare the deployed application version with the pipeline execution and run the [post-deploy checks](#post-deploy-checks).

If the frontend updated while the API stayed on an older commit, compare the CodePipeline source revision with `main`. Check that **AWS Connector for GitHub** still has access to this repository. Amplify has its own connection. A CodeConnections status of `Available` alone cannot establish that the GitHub app is receiving pushes. If a connection was replaced, check the source action's connection ARN and the pipeline role's scoped `UseConnection` permission.

## Scheduled refresh and deployment

The separate scheduled CodeBuild project builds the entire backend from its source revision. A manual start of this project also deploys to the configured environment. For an artifact-only run, use the GitHub refresh workflow.

Use a Linux build image with Python 3.12, Bash and the AWS CLI. Check the `main` source revision and select `buildspec.weekly-refresh.yml`. Allow time for ATS retries when choosing the build timeout. Configure the following variables on the refresh project.

```text
EB_APPLICATION_NAME=internlens
EB_ENVIRONMENT_NAME=Internlens-env
EB_ARTIFACT_BUCKET=<staging-artifact-bucket>
EB_ARTIFACT_PREFIX=internlens-backend
```

The buildspec checks the first three variables in `pre_build`. The prefix defaults to `internlens-backend`. Its `post_build` phase checks for the ZIP and creates a version label of the form `weekly-corpus-<UTC timestamp>-<first 12 source characters>`. It uploads the ZIP to `s3://<bucket>/<prefix>/weekly/<version-label>.zip`, creates an EB application version, updates the environment, waits for the update and compares the reported version label. Verify both build and post-build logs. The ZIP existence check alone cannot establish that a prior build phase passed. Start with a clean workspace.

Optional CodeBuild artifacts include the ZIP, both output reports, `data/acquired/jobs/` and `data/acquired/report.json`. The S3 upload in `post_build` runs independently of optional artifact collection.

### Access and notifications

- The EventBridge target role starts the scheduled project with `codebuild:StartBuild`.
- The build role uploads the versioned ZIP and calls EB to create an application version, update the environment and describe it. Check access to the artifact bucket and prefix, EB application and environment, and associated CloudFormation resources when diagnosing failures. Earlier staging notes recorded additional S3 object and ACL permissions, CloudFormation stack inspection and `AdministratorAccess-AWSElasticBeanstalk`. Treat these as historical permissions. Review the failing action and resource before changing a role.
- The recorded failure rule targeted an SNS topic. Check the target and subscription status in the account. The original email subscription was pending confirmation at creation. Verify delivery separately from a successful build.

## Post-deploy checks

Point `$api` at the intended CloudFront distribution. The example uses the recorded endpoint. Use a disposable test profile ID because the anonymous probe attempts profile creation, which could succeed if the service is misconfigured.

```powershell
$api = "https://d187u93cen5bw8.cloudfront.net"
Invoke-RestMethod -Uri "$api/health"
Invoke-RestMethod -Uri "$api/ready"
$catalog = Invoke-RestMethod -Uri "$api/catalog"
$catalog.version
$catalog.roles.Count
$catalog.skills.Count
.\.venv\Scripts\python.exe scripts\smoke_deployment.py --base-url $api --top-k 10 --expect-auth-required --output-file outputs\deployment_smoke_staging_auth.json
```

| Probe | Expected result |
| --- | --- |
| `GET /health` | HTTP 200 indicates API liveness. |
| `GET /ready` | HTTP 200 with active jobs. Check the active and total counts, `latest_fetched_at` and `latest_expires_at`. HTTP 503 indicates unavailable corpus data. For 404, check the deployed revision and route forwarding. |
| `GET /catalog` | HTTP 200. The V4 preview ships catalog 4.0 with 124 roles and 370 skills. A 404 can indicate an older backend or a routing issue. |
| Anonymous `POST /profiles` | The smoke script accepts 401 or 403. The API normally returns 401 when the bearer token is missing in Cognito mode. |
| `GET /openapi.json` | The smoke script checks the recommendation `top_k` maximum of 1000. |
| Public `POST /recommend` | The script sends an inline test profile and requires at least one result. See `summary.public_recommend_returned_jobs` in the report. |

[smoke_deployment.py](../../scripts/smoke_deployment.py) checks liveness and the last three probes when given `--expect-auth-required` without a token. Check `/ready` separately as shown above. In this mode the printed `Returned jobs` value refers to the unused stored-profile flow and can be `None`.

For a signed-in test, use a designated test account. Supplying `--bearer-token` switches the script to the stored-profile path. It creates or loads `smoke_deploy_user` unless `--profile-id` overrides it, saves a recommendation run, and retrieves the profile dashboard. This writes test data. Report files contain response bodies. Keep reports and tokens out of version control and shared logs.

Open the Amplify site to check CORS, sign-in, the active workspace, recommendation results and a job detail. A passing CLI check does not exercise these browser interactions. For a `409` on an authenticated profile request, check whether the API still uses dev mode. For a `422` inspect the response validation details and current schema.

### V4 preview check

After both revisions are live, use a designated test account and fictional details. Switch on **Role-focused matching**, save a partial profile and run with no goals. Confirm that the run indicates exploration. Add a target, save and run again. Check that coverage and the selected version survive a reload, including when the result list is empty.

To return that profile to V3, close the resume review, turn off the switch, complete the required fields and save. Check the earlier V4 run in history. A frontend rebuild alone cannot convert existing V4 profiles. Before reverting the backend, preserve SQLite and check that the intended release can read the stored profiles and run data.

## Failure recovery

| Symptom | Next action |
| --- | --- |
| Refresh failed its policy | Check the refresh report for rejected jobs, failed boards, discovery fallback and unique employer count. Re-run in a clean build after resolving the issue. Keep the previous working release in service. |
| Health check and packaged counts differ | Compare `jobs_dir` in the report with the selected snapshot. Look for a CodeBuild `INTERNLENS_JOBS_DIR` override, missing manifest or expired data. |
| Local publication failed | Check the PID in `data/.acquisition.lock` before treating the lock as stale. If the automatic restore failed, preserve the named `.acquisition-*/previous` backup and verify it before restoring the entire snapshot. |
| EB version updated but readiness failed | Check the deployed jobs path and expiry. Rebuild with fresh data if the bundled jobs have expired. An earlier version also contains its earlier corpus. |
| New backend code failed | Identify the last working EB application version and confirm its data is still usable. Check SQLite compatibility, redeploy that version to the intended environment, then repeat readiness and smoke checks. |
| New frontend failed | Check the Amplify revision, build settings and API compatibility. Redeploy a known working frontend build when needed and retest the browser flow. |

## Recorded AWS resources

The table preserves the staging inventory from earlier operations. Verify current values in the account before reusing them.

| Resource | Recorded value |
| --- | --- |
| Region | `us-east-2` |
| Amplify frontend | [Staging browser](https://main.d1d00e49guhewo.amplifyapp.com) |
| CloudFront API | [Staging health endpoint](https://d187u93cen5bw8.cloudfront.net/health) |
| EB application and environment | `internlens` and `Internlens-env` |
| EB origin hostname | `internlens-env.eba-dmbmusq3.us-east-2.elasticbeanstalk.com` |
| Cognito user pool and public client | `us-east-2_SV9to18Q1` and `e0p7dlk90s9bnbtqi4jvhi18i` |
| Backend pipeline and build | `internlens-backend-staging` and `internlens-backend-build` |
| GitHub connection restored on 2026-10-05 | `internlens-github-20261005`, connection ID `6524be88-af70-4c24-8c66-0ee60cd9c41e` |
| Weekly project and EventBridge rule | `internlens-weekly-corpus-refresh` |
| Recorded schedule | `cron(0 9 ? * MON *)`, Mondays at 09:00 UTC |
| Build role | `internlens-weekly-corpus-refresh-codebuild-role` |
| Artifact bucket | `elasticbeanstalk-us-east-2-195687035252` |
| Failure rule and SNS topic | `internlens-weekly-corpus-refresh-failures` and `internlens-weekly-refresh-alerts` |

The May 2026 manual weekly build `internlens-weekly-corpus-refresh:f49c06a9-0d55-4cf1-91a0-693012a6d635` deployed version `weekly-corpus-20260514031631-5d9ae2d3b1fa`. The [October 5 deployment record](../devlog/week9.md) documents the GitHub connection repair and successful push of `70368ea` in pipeline execution `d174f692-6ba4-4939-823a-69e877e76cae`. Both checkpoints predate the three-provider acquisition workflow. For any later commit, check its own pipeline execution, build report and running endpoints.
