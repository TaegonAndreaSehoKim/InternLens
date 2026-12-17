# Ranking logic

The [CLI](../../scripts/run_baseline.py) and [API](../../src/api/app.py) share [the shortlist pipeline](../../src/ranking/pipeline.py). Version `v3` answers three separate questions for every active job.

| Question | Result | How to interpret it |
| --- | --- | --- |
| Does this work suit the candidate? | `score`, `confidence`, `evidence_coverage` | Profile fit on a 0–100 scale and the evidence behind it. The score has no probabilistic interpretation. |
| Can the candidate apply? | `eligibility_status`, `blocking_issues`, `verification_issues` | Explicit conflicts and requirements the candidate needs to confirm. |
| What should the candidate do first? | `priority_score`, `priority_band`, `action_label` | Application order after practical constraints, timing and feedback. |

These are local rules. They use the supplied profile and job snapshot without sending résumé text to a model. [Acquisition](source_acquisition_strategy.md) and [loading](../../src/preprocessing/job_parser.py) control availability, expiration and duplicate suppression before ranking.

## V4 preview

V3 remains the default. Turn on **Role-focused matching** in the profile editor or run `scripts/run_demo.py --v4` with the project interpreter. To return to V3, turn off the switch, complete the required profile fields and save. Existing runs retain their original results. See [evaluation notes](ranking_evaluation.md#v4-comparison).

- **Confirm goals separately.** The [V4 parser](../../src/preprocessing/resume_parser.py) reads education, skills and experience across TXT, Markdown, PDF and DOCX. The [import review](../../frontend/src/profile/ResumeImportWizard.jsx) preselects high-confidence skills and project cards that fit the profile limit. Changing search goals, location, industry, term or sponsorship requires an explicit selection. An empty set of goals starts exploration. Partial profiles can be saved.
- **Identify work.** The [catalog](../../src/ranking/role_catalog.py) maps explicit goals, aliases and titles to stable IDs. [Work classification](../../src/ranking/role_match.py) uses title specificity and combinations of duty phrases. A general developer opening does not satisfy an embedded goal just because the applicant knows C++. Mixed duties can support a second specialty. Ambiguous work is counted separately. These rules primarily cover English.
- **Limit scope.** Targeted runs retain direct matches by default. Users can include adjacent work in a separate group. Feedback respects the chosen scope. V4 removes blocked and previously excluded postings before similar-result suppression. Location and title variants stay distinct.
- **Set priority.** V4 keeps the six weights below. An A requires a direct match, sufficient evidence, all recognized mandatory skill groups and no outstanding verification. An unconfirmed sponsorship policy for a candidate needing sponsorship, or missing education for a degree-specific role, requires review. A term conflict blocks only in strict mode. A season alone in a title can establish a conflict. An undated season mentioned only in the description may go undetected. Verification, exploration and adjacent matches cap priority at 69.
- **Reuse public evidence.** Bounded process-local caches index posting text, including qualification and sponsorship clauses. Applicant facts, feedback, timing checks and eligibility decisions are evaluated per request.

The remaining sections describe V3 unless a V4 override is specified above. See [V4 profile and run fields](schema.md#v4-profile-and-run-fields).

## Profile fit

The [scorer](../../src/ranking/baseline_scorer.py) combines six components. Each observed component ranges from 0 to 1. Weights stay fixed so that one recognizable preferred skill can contribute at most ten points even when a posting has few details.

| Component | Points | Evidence |
| --- | ---: | --- |
| `role_score` | 30 | Best alignment with a stated target role, using title terms, job families and work described in responsibilities. |
| `required_skill_score` | 25 | Share of independent mandatory requirements covered. An explicit group of alternatives counts once. |
| `experience_score` | 20 | 10 neutral points plus up to 10 points for the strongest project that supports this particular opening. |
| `preferred_skill_score` | 10 | Fraction of distinct recognized preferred skills matched after excluding repeats from the required set. |
| `major_score` | 10 | An explicit match in the title, team, qualifications or employment type gets full credit. Related terms score up to 0.85. |
| `industry_score` | 5 | An explicit matching industry scores 1. A matching team, department or title can supply weaker evidence worth 0.6 when metadata is unavailable. |

### Missing evidence

`evidence_coverage` is the share of total weight with an observed value. An unknown dimension contributes half its weight. Known mismatches contribute zero. When nothing can be evaluated, both coverage and fit are zero. The scorer rounds the final sum to two decimals.

For example, a candidate matches the exact target role, two out of three required skills and the stated major. They match no listed preferences and have no project or industry evidence. The score is `30 + 25 × 2/3 + 10 + 0 + 20/2 + 5/2 = 69.17`. Coverage is 75%. Leaving the role blank removes it from coverage and replaces its 30 points with 15.

`confidence` describes how much evidence was available. High requires at least 60% coverage and two recognized required skills. Medium requires two required skills, one required skill plus an assessed role, or 45% coverage plus matched project evidence. Other cases are low. A high-confidence mismatch is possible.

### Text evidence

- [Shared skill matching](../../src/ranking/signals.py) recognizes whole phrases and aliases. It distinguishes the SKILL programming language from the noun “skill.” [Qualification processing](../../src/preprocessing/job_requirements.py) separates embedded preference sections before scoring. A field of study alone supplies major evidence. Technical titles and descriptions can provide fallback matches when structured skills are absent. These cannot establish required skill coverage.
- [Role matching](../../src/ranking/semantics.py) combines title rules with local explicit semantic analysis. Each role has a short reference document covering responsibilities, tools and artifacts. Binary word and word-pair frequencies and inverse document frequency project text onto these role dimensions. The scorer combines normalized title and duty vectors at a 2:1 ratio and compares them with career goals by cosine. `semantic_similarity` exposes the strongest similarity on a 0–1 scale. This fixed English vocabulary requires no external service or model downloads.
- The strongest compatible role determines the role score. A matching family and complete title overlap earn 1. A family match otherwise earns 0.8 plus up to 0.18 for similarity. Adjacent fields receive smaller scores. Unclassified roles can earn partial credit from responsibilities. Specific goals take precedence over a generic software title for specialized openings such as iOS. Conflicting specialties can result in Skip even with shared programming languages. A role mismatch is separate from an eligibility blocker.
- Data platform, warehouse, BI development and infrastructure titles count as data engineering. A broad data title needs concrete work evidence, such as pipeline development. A data center role is a separate specialty. Model training gets limited adjacent credit for engineering or BI searches. An analyst title with little supporting work stays below the immediate application threshold. Complementary reporting, metrics and analysis tasks can support a secondary analytics match even when the primary specialty differs.
- [Resume extraction](../../src/preprocessing/resume_projects.py) groups project, research and work entries before identifying tools. Saved project selections take precedence over a manually entered background. For each entry, [evidence scoring](../../src/ranking/evidence.py) combines the cosine similarity of its work to the posting (55%) with shared tools (45%, up to three). An entry without a shared tool requires cosine similarity of 0.65 and has a strength cap of 0.45. The three strongest can appear in details. The highest strength determines experience credit. Missing or unrelated projects remain neutral. The UI identifies reported measurements like latency reductions without awarding points for the presence of numbers.
- A profile's overall employment duration cannot establish time spent in a specific domain. Specialized experience requirements may still need verification.
- Empty role preferences, unrecognized qualification sets, no project evidence, an unspecified major and unavailable industry context can all leave components unassessed. `component_scores` omits unavailable fit dimensions. Legacy diagnostics such as `skill_score`, `qualification_coverage_score`, `location_score`, `freshness_score` and `internship_bonus` add no points to fit.

## Eligibility and application timing

The [eligibility checks](../../src/ranking/eligibility.py) separate explicit exclusions from unresolved questions. A blocker takes precedence. Both lists remain available when both occur.

| Status | Examples |
| --- | --- |
| `blocked` | Non-internship, senior role, sponsorship explicitly unavailable when required, incompatible degree or graduation window, confirmed experience shortfall against a mandatory minimum, passed deadline. |
| `needs_verification` | Unknown sponsorship policy when required, enrollment or return to school, GPA, work authorization, unclear experience, on-site availability or a required duration. |
| `eligible` | No detected blocker or outstanding check. The original posting remains authoritative. |

Graduation dates bind to graduation or class-year phrases. Internship start years do not set graduation limits. Zero years of experience is also the profile default, so an apparent shortfall with this value prompts a check.

An optional target term, available weeks, prior internship history and declared work-authorized countries refine eligibility. A positive country match can resolve a basic work-authorization check. Citizenship, residency, security clearances and permits are evaluated separately. Missing confirmations prompt review. A definite term or duration conflict can block a job.

The scorer uses `application_deadline` or `valid_through` first, then explicit deadline phrases in the description. Date-only cutoffs include the full day and are returned as the next midnight UTC. `expires_at` controls snapshot availability separately. A run uses one shared evaluation time.

## Application priority

[Priority](../../src/ranking/priority.py) starts with fit and adds the following adjustments. `priority_factors` records the individual values.

| Factor | Points |
| --- | --- |
| [Location or work mode](../../src/ranking/location.py) | Matched +3, open 0, unknown −2, mismatch −6. State codes and names share a representation. A limited city lookup handles common US locations. |
| Posting age | +2 for 0–14 days, +1 for 15–45, −0.2 for 46–90, −1.2 for 91–180, −2 thereafter. Missing dates give 0. |
| Deadline | +4 with up to seven days remaining. |
| Verification | −4 per outstanding question, up to a 12-point reduction. |
| Confidence | High 0, medium −2, low −5. |

The scorer clamps priority to the range from zero through `priority_ceiling`. `priority_limit_reasons` explains each restriction.

- A blocker, an unrelated field or insufficient relevance sets a ceiling of 0. Shared generic tools alone cannot qualify a job for a different target field.
- The ceiling is 69 for low confidence, fit below 60, a location mismatch, insufficient role or qualification evidence, or unresolved checks beyond sponsorship. Unknown sponsorship alone still reduces priority and stays visible even on an A result.
- Otherwise the ceiling is 100. Strong evidence requires a role signal of at least 0.75, or an open role preference with major or project alignment and two matched required skills. It also requires at least 60% required skill coverage and either two matched requirements, supporting project evidence, or an exact role match with major alignment.

| Final priority | Band | Action |
| ---: | --- | --- |
| 70–100 | A | Apply Now |
| 55 to below 70 | B | Apply Later |
| 35 to below 55 | C | Apply Later |
| Below 35 | D | Skip |

### Feedback and ordering

[Feedback](../../src/ranking/feedback_reranker.py) uses the last event per known posting and ignores a job's own event. Similarity combines distinctive title tokens (40%) and recognized skills (60%). The multipliers for applied, saved and skipped are 1, 0.5 and −0.75.

`adjustment = 15 × sum(similarity × multiplier) / max(1, sum(similarity))`

The adjustment respects the priority ceiling and zero floor. The ranker recalculates the band and action after feedback, preserving fit and eligibility. `reranked_score` is a compatibility alias for adjusted priority on V2, V3 and V4 results. Up to three contributions appear in `feedback_explanations`.

The underlying order starts with the action, then blocker category and count, descending priority, fit and posting freshness, then title and ID. At 69, the review ceiling, a direct role score of at least 0.8 breaks ties before fit. [Filters](../../src/ranking/output_filters.py) operate on that order. `--eligible-only` keeps jobs without blockers, including open verification questions. `--applyable-only` removes every `Skip`. V3 similar-result suppression can merge roles across locations. V4 keeps differing location, role ID and title variants separate. Stored-profile runs exclude dismissed and applied jobs by default. Overview counts cover the filtered list before `top_k`.

The CLI and API apply a final employer diversity pass after exclusions and before truncation. In each of the first ten positions, a repeat employer can give way to a less frequent one among the next ten. Every displaced job must be within four priority points and five fit points of the candidate or score lower. A move preserves band and action. It cannot displace a direct match with an adjacent match, replace confirmed eligibility with uncertainty, override stronger feedback or pass an earlier known deadline. Scores, counts, skipped jobs and the order within an employer stay intact.

The optional **More companies** sort cycles through employers within each priority band of the returned results. It can make larger tradeoffs than **Recommended**. Choose **Highest priority** for numerical order. The curated benchmark and eight-resume audit measure the underlying ranker before the diversity pass. The general and later employer panels use the shared shortlist pipeline.

The dashboard shows the original assessment on stored runs. Older results use their saved version and omit unavailable evidence. Run a new search to evaluate a saved profile with the current rules. See the [API schema](schema.md) and [evaluation protocol](ranking_evaluation.md).
