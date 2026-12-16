# InternLens

InternLens finds internships and co-ops on Greenhouse, Lever and Ashby. It ranks them against your profile, explains each match and keeps your shortlists, saved roles and application history in one workspace.

[Staging app](https://main.d1d00e49guhewo.amplifyapp.com) · [Local guide](docs/development/local_workflows.md) · [Architecture](docs/architecture/overview.md) · [Latest changes](docs/devlog/week10.md)

![InternLens showing ranked jobs, match reasons, a saved role and the example profile](docs/assets/internlens-dashboard.png)

*Local demo on December 16, 2026. The header counts all active jobs. The shortlist reflects the profile, filters and duplicate suppression.*

## Quick start

Use Python 3.12 or 3.13 and Node.js 24. Run these commands once from the project root in PowerShell. Substitute `py -3.13` if needed.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm --prefix frontend ci
```

### Try the sample jobs

```powershell
.\.venv\Scripts\python.exe scripts\run_demo.py
```

Open [the sample workspace](http://127.0.0.1:5178), then choose **Fill example → Save profile → Find matches**. Try opening a job's details, saving it and returning to an earlier shortlist. **Mark applied** records your progress. You submit the application on the employer's site.

### Use current postings

```powershell
.\.venv\Scripts\python.exe scripts\refresh_job_corpus.py --report-file outputs/corpus_refresh_report.json
.\.venv\Scripts\python.exe scripts\check_corpus_health.py
.\.venv\Scripts\python.exe scripts\run_demo.py --live
```

Open [the live workspace](http://127.0.0.1:5180). The demo reads the last published snapshot. Rerun the refresh command to check employers for changes. Both demos use temporary profile databases. For persistent profiles or CLI exports, see [local workflows](docs/development/local_workflows.md).

## How it works

```mermaid
flowchart LR
    R["Active registries"] --> Plan["Select boards"]
    D["Internship directory"] --> Plan
    Plan --> ATS["Greenhouse · Lever · Ashby"]
    ATS --> Verify["Filter, deduplicate and validate"]
    Verify --> Jobs["Published jobs"]
    Jobs --> Rank["Shared ranking pipeline"]
    Rank --> CLI["CLI exports"]
    Rank --> API["FastAPI"]
    API <--> DB["SQLite"]
    UI["React workspace"] <--> API
```

- **Discovery.** Each refresh checks active registries and up to 36 extra boards from the [Simplify and Pitt CSC directory](https://github.com/SimplifyJobs/Summer2027-Internships). Employer boards supply the postings. The default plan prioritizes 24 boards and rotates 12 daily.
- **Publication.** A refresh needs at least 10 distinct, freshly verified jobs from 3 employers and tolerates 2 board failures. A failed policy check preserves the previous snapshot. Local output lives in `data/acquired/`. The API prefers its published `jobs/` directory and falls back to `data/processed/jobs` at startup.
- **Matching.** The CLI and API share an explainable scorer. The workspace shows skills, gaps, eligibility concerns and source freshness. You can review resume suggestions before saving, filter matches and track jobs across runs.

## AWS staging

Amplify hosts the frontend. CloudFront serves the Elastic Beanstalk API, and Cognito scopes account access. The push and weekly CodeBuild paths refresh and check job data before packaging. The daily GitHub Actions refresh produces a downloadable artifact. See the [staging runbook](docs/deployment/aws_staging.md) for deployment and rollback.

## Quality checkpoint

On December 16, 2026, local checks passed **484 Python tests**, **75 frontend tests**, lint, the production build and **60 curated ranking judgments**. [GitHub Actions for the implementation](https://github.com/TaegonAndreaSehoKim/InternLens/actions/runs/49865787253) passed on Python 3.12 and 3.13 and ran the browser tests. The [dated refresh report](docs/devlog/week10.md) explains how 12,635 postings yielded 849 distinct internships across 60 employers.

## Documentation

| To understand or change | Start here |
| --- | --- |
| Installation, demos, CLI, API calls and tests | [Local workflows](docs/development/local_workflows.md) |
| Components, account boundaries and data flow | [System overview](docs/architecture/overview.md) |
| Job files, profiles, feedback and stored runs | [Data contracts](docs/architecture/schema.md) |
| Board selection, admission, expiry and recovery | [Source acquisition](docs/architecture/source_acquisition_strategy.md) |
| Scores, blockers and reranking | [Ranking logic](docs/architecture/ranking_logic.md) |
| Regression fixtures and thresholds | [Ranking evaluation](docs/architecture/ranking_evaluation.md) |
| AWS rollout and operational checks | [AWS staging](docs/deployment/aws_staging.md) |
| Changes and historical checkpoints | [Development log](docs/devlog/README.md) |
