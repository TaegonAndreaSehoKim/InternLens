# InternLens

InternLens is a demoable internship discovery product prototype.

It discovers employers and verifies internship postings on Greenhouse, Lever and Ashby boards, normalizes them into a shared corpus, ranks them against a structured candidate profile, and exposes the workflow through a FastAPI backend and a Vite/React frontend.

Live staging app:

```text
https://main.d1d00e49guhewo.amplifyapp.com
```

<img src="docs/assets/internlens-dashboard.png" alt="InternLens dashboard showing a saved candidate profile, pipeline overview, shortlist history, and workspace health" width="100%">

Representative dashboard view from the redesigned application workspace. The shortlist review continues below this profile and pipeline overview.

## Project Diagram

```mermaid
flowchart LR
    user["User"] --> frontend["React Frontend<br/>Profile, Dashboard, Shortlist"]
    frontend --> auth["Cognito Auth<br/>In-app form + JWT"]
    frontend --> api["FastAPI Backend<br/>Recommendation + Profile APIs"]

    api --> store["SQLite Store<br/>Profiles, Runs, Job Actions"]
    api --> ranker["Ranking Engine<br/>Signals, Blockers, Skill Gaps"]
    ranker --> corpus["Verified Job Corpus<br/>data/acquired/jobs"]

    sources["Curated boards + public internship directory"] --> ats["Greenhouse, Lever and Ashby"]
    ats --> ingest["Ingestion Scripts<br/>Fetch + Normalize"]
    ingest --> raw["Board snapshots<br/>data/acquired/raw"]
    ingest --> corpus

    schedule["EventBridge Weekly Schedule"] --> codebuild["CodeBuild Refresh Job"]
    codebuild --> ingest
    codebuild --> eb["Elastic Beanstalk Backend Deploy"]
    eb --> cloudfront["CloudFront HTTPS API"]
    cloudfront --> api

    amplify["AWS Amplify Hosting"] --> frontend
```

## How Ranking Works

```mermaid
flowchart LR
    profile["Candidate Profile<br/>skills, roles, majors, locations, graduation"] --> scorer["Ranking Engine"]
    job["Job Posting<br/>title, description, qualifications, location"] --> scorer

    scorer --> skill["Skill Match<br/>35%"]
    scorer --> quals["Qualification Coverage<br/>17%"]
    scorer --> role["Preferred Role Match<br/>18%"]
    scorer --> major["Major Match<br/>12%"]
    scorer --> location["Location Fit<br/>8%"]
    scorer --> fresh["Freshness<br/>4%"]
    scorer --> intern["Internship Signal<br/>6%"]

    skill --> score["Fit Score<br/>0-100"]
    quals --> score
    role --> score
    major --> score
    location --> score
    fresh --> score
    intern --> score

    scorer --> blockers["Eligibility Blockers<br/>not internship, senior role, PhD-only, sponsorship, grad timing"]
    scorer --> guard["Noise Guardrails<br/>non-core business role checks"]

    score --> action["Action Label<br/>Apply Now / Apply Later / Skip"]
    blockers --> action
    guard --> action

    action --> card["Job Card<br/>score, reasons, matched skills, skill gaps"]
```

For the detailed scoring rules, see [docs/architecture/ranking_logic.md](docs/architecture/ranking_logic.md).

## What It Does

- Maintains a refreshed internship corpus from public ATS job boards.
- Scores roles with an explainable heuristic ranking model.
- Lets users save a structured profile behind Cognito-backed account scope.
- Shows searchable, paginated shortlists with visible match signals.
- Tracks saved, applied, and hidden jobs per user.
- Runs a weekly AWS refresh/deploy path so the staging backend can pick up newer job data automatically.

## Current Product Surface

The browser workflow supports:

- public landing page with sign-in entry
- account-scoped Profile Setup
- reviewable resume upload import with confidence and evidence for skills, majors, roles, industries, locations, education timeline, and background text
- searchable role, skill, major, location, and industry selectors
- recommendation runs over the current processed corpus
- shortlist search, sorting, and 20-item pagination
- visible-by-default match signals with optional hiding
- score explanations, matched skills, skill gaps, and job detail modals
- save, mark applied, hide role, and undo actions
- dashboard views for shortlists, saved, applied, and hidden jobs

## Architecture At A Glance

Main runtime pieces:

- Backend: `src/api/app.py`
- API contracts: `src/api/models.py`
- Resume parser: `src/preprocessing/resume_parser.py`
- Ranking: `src/ranking/baseline_scorer.py`
- Job loading: `src/preprocessing/job_parser.py`
- Indexed job detail lookup: `src/storage/job_index.py`
- Profile persistence: `src/storage/profile_store.py`
- Employer discovery and publication: `src/ingestion/board_plan.py`, `src/ingestion/acquisition.py`
- Frontend: `frontend/src/main.jsx`, `frontend/src/App.jsx`
- Account form and profile options: `frontend/src/auth/AuthDialog.jsx`, `frontend/src/profileOptions.js`
- AWS backend packaging: `scripts/package_eb.py`
- Weekly refresh deploy: `buildspec.weekly-refresh.yml`
- Ranking quality report: `scripts/generate_ranking_quality_report.py`

## Quick Start

Backend:

```powershell
.\.venv\Scripts\python.exe -m uvicorn src.api.app:app --reload
```

Frontend:

```powershell
cd frontend
npm run dev
```

Useful validation:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
cd frontend
npm run lint
npm test -- --run
npm run build
```

### Refresh internships and open the local demo

```powershell
.\.venv\Scripts\python.exe scripts\refresh_job_corpus.py --report-file outputs/corpus_refresh_report.json
.\.venv\Scripts\python.exe scripts\check_corpus_health.py
.\.venv\Scripts\python.exe scripts\run_demo.py --live
```

The refresh combines active boards in `data/source_registry` with up to 36 boards from the [Simplify and Pitt CSC internship directory](https://github.com/SimplifyJobs/Summer2027-Internships). Only employer ATS responses supply jobs. The top 24 candidates are checked each run and 12 rotate daily. Use `--discovery-budget 0` to skip the directory or `--dry-run` to preview without publishing.

Publication requires at least 10 distinct freshly verified jobs across 3 employers and at most 2 failed boards. A successful check replaces that board's listings. Failed or rotated boards keep their previous jobs until the original expiry. Local output in `data/acquired/` includes compressed responses in `raw/`, per-board JSON in `jobs/` and a `report.json` manifest. A failed check of the overall policy keeps the previous snapshot.

Open [the live demo](http://127.0.0.1:5180) after installing frontend dependencies. Demo profiles are temporary. For CLI ranking use `--jobs-dir data/acquired/jobs`. The API selects the published snapshot on startup unless `INTERNLENS_JOBS_DIR` is set. The original `data/processed/jobs` is the fallback and remains the destination of the legacy `--registry-only` workflow. Deployment bundles map the selected jobs to that same runtime path.

For full local commands, source refresh commands, CLI ranking examples, and API examples, see [docs/development/local_workflows.md](docs/development/local_workflows.md).

## AWS Staging

Current staging shape:

- Frontend: AWS Amplify Hosting
- Backend: Elastic Beanstalk behind CloudFront
- Auth: in-app Cognito email/password / JWT mode
- Backend deploy: CodePipeline + CodeBuild
- Weekly corpus refresh: EventBridge -> CodeBuild -> Elastic Beanstalk
- Failure notification topic: SNS

GitHub Actions `refresh-job-corpus` is artifact-only: it refreshes data on the GitHub runner and uploads a `refreshed-job-corpus` artifact, but it does not update a local checkout, commit generated data, or deploy staging. AWS CodeBuild refreshes the staging corpus during both push deployments and the weekly refresh/deploy path below. These paths retry transient ATS failures, preserve per-source diagnostics, tolerate at most two final board failures, and run `scripts/check_corpus_health.py` so a green run still requires a healthy non-expired corpus.

Weekly refresh configuration:

```text
EventBridge rule: internlens-weekly-corpus-refresh
Schedule: cron(0 9 ? * MON *)
CodeBuild project: internlens-weekly-corpus-refresh
Elastic Beanstalk environment: internlens / Internlens-env
```

See [docs/deployment/aws_staging.md](docs/deployment/aws_staging.md) for setup, permissions, smoke checks, and credential guidance.

## Documentation Map

- [Architecture overview](docs/architecture/overview.md)
- [Ranking logic](docs/architecture/ranking_logic.md)
- [Ranking evaluation](docs/architecture/ranking_evaluation.md)
- [Data schema](docs/architecture/schema.md)
- [Source acquisition strategy](docs/architecture/source_acquisition_strategy.md)
- [Local workflows](docs/development/local_workflows.md)
- [AWS staging deployment](docs/deployment/aws_staging.md)
- [Latest development log](docs/devlog/week9.md)

## Quality Checkpoint

Recent validation checkpoints:

- Local validation passed 484 Python tests and 75 frontend tests, plus frontend lint and the production build.
- GitHub Actions also runs browser tests and a deterministic [ranking evaluation](docs/architecture/ranking_evaluation.md) over 60 curated judgments.
- The default refresh requires 10 unique, freshly verified internships at 3 or more companies. Cached jobs do not count toward those thresholds.
- Runtime readiness: `/ready` reports unavailable job data separately from API liveness; the UI retains access to saved jobs and prior shortlists
- Deployment smoke now checks `health`, auth protection, OpenAPI schema, and the public recommendation corpus

## Project Status

InternLens is a strong prototype, not a production system.

What is solid:

- public ATS ingestion and normalized corpus generation
- account-scoped profile, recommendation, dashboard, and job-action APIs
- explainable heuristic ranking
- usable frontend shortlist workflow
- AWS staging deployment and weekly corpus refresh automation
- regression coverage across ingestion, ranking, API, packaging, and frontend helpers/components

Main limitations:

- SQLite is still single-host prototype persistence.
- Ranking is heuristic, not learned or embedding-based.
- Public ATS data is noisy and sometimes sparse.
- Source discovery and promotion remain operator-reviewed.
- Frontend tests are still mostly helper and server-rendered component checks, not full browser interaction tests.

## Next Priorities

- Move persistence to managed database storage before production use.
- Add browser-level frontend interaction tests.
- Continue reducing false positives in broader non-CS shortlists.
- Improve company/team/location normalization.
- Add better operational alerts and dashboard visibility for scheduled refresh runs.
