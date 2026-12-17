# InternLens

InternLens finds internships and co-ops on Greenhouse, Lever and Ashby. It ranks them against your profile, explains each match and keeps your shortlists, saved roles and application history in one workspace.

[Staging app](https://main.d1d00e49guhewo.amplifyapp.com) · [Local guide](docs/development/local_workflows.md) · [Architecture](docs/architecture/overview.md) · [Latest changes](docs/devlog/week10.md#role-focused-matching-preview)

![V4 frontend search showing four direct matches, one related role and a job card with fit, priority and eligibility](docs/assets/internlens-v4.png)

*V4 preview, December 16, 2026. Of 880 active postings, six directly matched a fictional frontend candidate's goal. Two had eligibility conflicts, leaving four direct matches. The candidate also chose to see related roles.*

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

### Try the V4 preview

**V3 is the default.** Turn on **Role-focused matching** in the editor or start a fresh sample demo with `scripts\run_demo.py --v4` using the project interpreter. V4 can save a partial profile. Import a resume, review its details and choose your goals separately. Leave goals blank to explore, or try **Machine Learning Engineer Intern** with the sample jobs. [Walk through V4](docs/development/local_workflows.md#try-v4-matching).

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

- **Discovery.** Each refresh checks active registries and up to 36 extra boards from the [Simplify and Pitt CSC directory](https://github.com/SimplifyJobs/Summer2027-Internships). Employer boards supply the postings. The default plan prioritizes 24 boards and rotates 12 daily, reserving up to four rotating slots for data and analytics employers.
- **Publication.** A refresh needs at least 10 distinct, freshly verified jobs from 3 employers and tolerates 2 board failures. A failed policy check preserves the previous snapshot. Local output lives in `data/acquired/`. The API prefers its published `jobs/` directory and falls back to `data/processed/jobs` at startup.
- **Matching.** The CLI and API share a scorer that separates profile fit, eligibility and application priority. Review the supporting skills, project evidence and remaining checks before applying.

## AWS staging

Amplify hosts the frontend. CloudFront serves the Elastic Beanstalk API, and Cognito scopes account access. The push and weekly CodeBuild paths refresh and check job data before packaging. The daily GitHub Actions refresh produces a downloadable artifact. See the [staging runbook](docs/deployment/aws_staging.md) for deployment and rollback.

## Quality checkpoint

December 16, 2026 · Local checks passed **820 Python tests**, **103 frontend tests**, **3 browser tests**, lint and the production build. V3 passed the 60-judgment benchmark. V4 found more direct matches on a separate job panel but left more slots empty and missed two Apply Now thresholds. See the [comparison and rollout decision](docs/architecture/ranking_evaluation.md#v4-comparison).

## Documentation

| To understand or change | Start here |
| --- | --- |
| Installation, demos, CLI, API calls and tests | [Local workflows](docs/development/local_workflows.md) |
| Components, account boundaries and data flow | [System overview](docs/architecture/overview.md) |
| Job files, profiles, feedback and stored runs | [Data contracts](docs/architecture/schema.md) |
| Board selection, admission, expiry and recovery | [Source acquisition](docs/architecture/source_acquisition_strategy.md) |
| Scores, blockers and reranking | [Ranking logic](docs/architecture/ranking_logic.md) |
| Regression fixtures and thresholds | [Ranking evaluation](docs/architecture/ranking_evaluation.md) |
| V4 design, results and remaining gaps in Korean | [V4 설계와 검증 결과](docs/decisions/resume-ranking-v4.ko.md) |
| AWS rollout and operational checks | [AWS staging](docs/deployment/aws_staging.md) |
| Changes and historical checkpoints | [Development log](docs/devlog/README.md) |
