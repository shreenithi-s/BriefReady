# BriefReady Shared API Contract

## Backend

FastAPI
Local URL: http://127.0.0.1:8000

## Existing Endpoints

GET /api/health
POST /api/projects
GET /api/projects
GET /api/projects/{project_id}
POST /api/projects/{project_id}/analyze

## Project Creation

{
  "title": "Project title",
  "original_request": "Original client request"
}

## Project Analysis Structure

- project_type: string
- domain: string
- summary: string
- domain_uncertainties: array of strings
- requirements: array of Requirement objects
- deliverables: array of strings

Project type, domain and requirement categories are open-ended.

## Requirement Object

- id: unique string
- category: string
- name: string
- description: string
- status: confirmed, unclear, missing, conflicting
- applicability: required, optional, not_applicable, undetermined
- source: client_request, knowledge_base, ai_discovery
- importance: high, medium, low
- evidence: array of exact client quotations
- clarification_question: string or null

## Dynamic Discovery

Knowledge base templates are non-exhaustive references.

The AI must discover relevant domain-specific requirements
even for unfamiliar, hybrid or highly specialized projects.

Never restrict project types or categories to fixed enums.

## Uncertainty Radar

Use requirement status and applicability to identify
unresolved decisions.

## Dynamic Forms

Generate questions from clarification_question.

Use requirement IDs to associate answers with requirements.

Support repeated clarification rounds and discovery of
additional requirements.

Preserve requirement identity and client response history.

## Readiness Score

The score measures weighted requirement completeness.

The score is informational and must never independently
unlock the final execution blueprint.

## Blueprint Eligibility

The final execution blueprint remains locked while:

- Any applicable required requirement is unresolved.
- Any requirement has undetermined applicability.
- Any unresolved domain decision could affect required scope.

Optional requirements must not silently become commitments.

Non-applicability must be established explicitly.

Client confirmation is mandatory.

## Evidence and Limitations

AI-generated analysis is provisional.

Exact quotation matching does not guarantee that a
requirement is semantically supported by the quotation.

Never invent client decisions.

## Future Features

- Iterative client responses
- Dynamic clarification forms
- Uncertainty Radar
- Readiness Score
- Execution Blueprint
- Editable project briefs
- PDF export
- Project history

These features are not yet implemented.

Coordinate schema changes with all team members.

## Phase 5 - Dynamic Clarification API

Phase 4 was merged into `main` at commit `55cda30` (merge pull request #2).

The endpoints below use the stored `Project.analysis`. Reading a form does not
call Gemini. Form revision is a SHA-256 fingerprint over the current analysis
and saved response state; clients must submit the revision they received.

### GET /api/projects/{project_id}/clarifications

Returns `project_id`, `revision`, and questions. Each question contains a
stable `id`, linked `requirement_ids`, `category`, `text`, `reason`, `priority`,
`blocking`, `input_type`, `options`, and `allow_other`. Supported input types
are `text`, `long_text`, `number`, `date`, `single_choice`,
`multiple_choice`, and `yes_no`. Conservative questions use text. An empty
options list means the answer is free text. Suggested options are never
confirmed answers.

Returns 404 when the project does not exist, 409 before initial analysis, and
500 when saved analysis is invalid.

### POST /api/projects/{project_id}/responses

Example:

```json
{
  "idempotency_key": "client-session-001-round-2",
  "form_revision": "<revision returned by GET clarifications>",
  "answers": [
    {
      "question_id": "Q-<stable-id>",
      "value": "The research institution owns the collected data.",
      "skipped": false,
      "not_applicable": false,
      "correction_of": null
    }
  ]
}
```

Submissions may answer only some questions. Explicit skips are stored but do
not trigger Gemini. Empty answer arrays are rejected. Non-applicability must
include a client-written explanation, which is validated as answer evidence;
the flag alone cannot resolve a requirement. `correction_of`
references an earlier response record ID and is valid only for the same
question; all earlier answers remain in history. Different answers without
such a correction are retained and the linked decision becomes conflicting.

Successful acceptance returns 202 and a result containing `response_id`,
`round_number`, `processing_state` (`saved`, `processing`, `analyzed`, or
`failed`), `duplicate`, `analysis_updated`, and `detail`. `processing_state`
describes the stored submission's processing result. `analysis_updated` is
true only when this HTTP request committed a new analysis. It is always false
for duplicate submissions, even when the original submission successfully
updated analysis. A repeated
idempotency key returns the existing record without another Gemini request.
The server persists the response before AI processing. If Gemini fails, the
answer remains available and the result is `failed`; use POST reanalyze to
resume. A stale form returns 409. Invalid question IDs or answer formats
return 422. Missing projects return 404.

### GET /api/projects/{project_id}/responses

Returns `{ "project_id": "...", "responses": [...] }` in round and creation
order. Each response includes its record ID, round number, timestamp, and
stored answer/question snapshots, including processing state and correction
links. Missing projects return 404.

### POST /api/projects/{project_id}/reanalyze

Uses the current analysis and complete saved response history; it does not
create another response record. Returns 202 with `processing_state` and the
analysis. A temporary upstream failure leaves the previous analysis intact
and saved responses retryable. Concurrent changes are checked before write;
stale reanalysis returns 409. No live AI call is performed by GET endpoints.

### Iterative analysis and identity rules

Initial explicit analysis batches semantic question grouping into one
structured Gemini operation. Groups affect form prompts only: requirements
remain present for radar counts and retain their IDs. Exactly equivalent
duplicate requirement records can be represented by `requirement_aliases`
mapping the additional ID to its canonical ID. Similar wording/category is
not enough to merge decisions. Uncertain groups are kept separate. AI
reanalysis sees the original request, prior analysis, and complete response
history as untrusted data. Exact evidence quotes must appear in the original
request or a submitted answer. AI question text, options and reference
knowledge are not evidence. Existing unresolved requirements omitted by AI
are conservatively retained.

Any future readiness score must count an aliased requirement only through its
canonical ID; it must not score both the canonical requirement and alias.
Aliases do not independently confirm a decision, and grouped clarification
prompts never reduce requirement or blocker counts.

Client responses are stored in the existing `client_responses.answers` JSON
field. No database schema migration was introduced. SQLite `BEGIN IMMEDIATE`
transactions protect the idempotency check/insert and final analysis write
across workers. AI retries are bounded to one retry for transient reanalysis
failures; invalid credentials and invalid requests are not retried.

Limitations: evidence quotation validation proves source presence but cannot
fully establish semantic support. The independent model analysis is still
provisional, so final client confirmation remains necessary. Input type
inference is conservative and does not yet create non-empty choice lists.
Semantic grouping can still make an incorrect equivalence judgment. A
successful mocked model transition from an explained non-applicability answer
to a confirmed not-applicable requirement is not covered by the automated
suite; live or later integration verification is still needed for that path.

`docs/analysis_schema.json` contains both the Gemini wire schema and the
persisted analysis schema. Phase 5 grouping and alias metadata belong only to
the persisted schema.

## Phase 4 - Uncertainty Radar API

GET /api/projects/{project_id}/radar

Returns a deterministic uncertainty report from the stored
ProjectAnalysis. No additional Gemini calls are required.

### Response Fields

- project_id: string
- project_type: string
- domain: string
- counts: object
- groups: object containing confirmed, unclear, missing and conflicting
- blocking_requirements: array of Requirement objects
- optional_unresolved: array of Requirement objects
- undetermined_requirements: array of Requirement objects
- not_applicable_requirements: array of Requirement objects
- domain_uncertainties: array of strings
- has_unresolved_decisions: boolean
- has_blockers: boolean

### Count Fields

- total
- confirmed
- unclear
- missing
- conflicting
- not_applicable
- blocking
- unresolved_optional
- undetermined

### HTTP Responses

- 200: Radar generated successfully
- 404: Project not found
- 409: Project must be analyzed first
- 500: Stored analysis is invalid

### Blocking Rules

- Unresolved required requirements are blockers.
- Undetermined applicability is always blocking.
- Unresolved optional requirements are reported separately.
- Confirmed non-applicable requirements are excluded from blockers.
- Remaining domain uncertainties conservatively block completion.
- Radar status does not replace final client confirmation.
- No numeric threshold may unlock the final blueprint.

### Integration Notes

Status groups are mutually exclusive.

Applicability groups can overlap with status groups.

Confirmed counts include explicitly non-applicable decisions.
Phase 6 must exclude non-applicable requirements from scoring.

Blocking counts represent requirement entries, not necessarily
semantically unique client decisions.

Phase 5 must consolidate overlapping questions, preserve requirement
identity, resolve domain uncertainties and retain response history.

The radar endpoint is read-only and does not modify stored analysis.


## Phase 6 - Project Readiness Score

### Endpoint

GET /api/projects/{project_id}/readiness

Returns deterministic readiness information calculated from the
latest stored project analysis and client response processing states.

No Gemini calls or database writes are performed by this endpoint.

### Scoring version

Version: 1.0

Importance weights:

- High: 3
- Medium: 2
- Low: 1

Formula:

Readiness = (earned weight / possible weight) * 100

The result is rounded to two decimal places.

### Scoring rules

- Confirmed required requirements earn their full importance weight.
- Missing, unclear and conflicting required requirements earn zero.
- Undetermined requirements enter the denominator but earn zero,
  even when their status is confirmed.
- Optional requirements are tracked separately and excluded from
  the core score.
- Confirmed non-applicable requirements are excluded.
- If possible weight is zero, score is null, not 100.
- Stored canonical requirements are counted once.
- Requirement aliases are metadata and do not add scoring entries.
- Clarification groups do not merge or remove scored requirements.
- Dynamically discovered requirements participate in scoring.

### Response fields

| Field | Meaning |
| --- | --- |
| project_id | Project identifier |
| project_type | Dynamically identified project type |
| domain | Project domain |
| scoring_version | Version of scoring policy |
| importance_weights | Configured importance weights |
| score | Weighted percentage or null |
| earned_weight | Confirmed required weighted points |
| possible_weight | Total required and undetermined weight |
| scored_requirements | Number of requirements included in scoring |
| confirmed_required | Confirmed required requirement count |
| unresolved_required | Unresolved required requirement count |
| undetermined | Requirements with unresolved applicability |
| total_requirements | Total canonical stored requirements |
| canonical_alias_count | Number of stored alias mappings |
| categories | Category-wise scores and requirement counts |
| blocking_requirements | Required and undetermined blockers |
| optional_unresolved | Unresolved optional requirements |
| domain_uncertainties | Outstanding domain-specific uncertainties |
| pending_response_ids | Responses requiring successful analysis |
| not_applicable_count | Confirmed non-applicable requirement count |
| analysis_current | No outstanding response-processing blockers |
| has_blockers | Whether readiness blockers exist |
| eligible_for_final_confirmation | Whether final client confirmation may proceed |
| blueprint_unlocked | Always false during Phase 6 |
| blocker_reasons | Human-readable blocker explanations |

### Eligibility and safety

The readiness percentage is informational, not an approval threshold.

Eligibility requires:

- A nonzero possible weight.
- Exact equality of earned and possible weights.
- No unresolved required requirements.
- No undetermined applicability.
- No unresolved domain uncertainties.
- No outstanding client response processing blockers.

Rounded percentages must never override blocker validation.

A failed, processing or saved non-skip response blocks eligibility
until successfully analyzed. Unknown processing states are treated
conservatively. Explicit skip-only saved responses do not introduce
a processing blocker but do not resolve missing requirements.

When analysis_current is false, the score represents the last
stored analysis and must be displayed as potentially outdated.

Final client confirmation and execution blueprint generation are
reserved for Phase 7.

### HTTP status codes

- 200: Readiness calculated successfully.
- 404: Project not found.
- 409: Project has not been analyzed.
- 500: Stored project analysis is invalid.

### Existing project endpoints

ProjectRead.readiness_score is calculated from stored analysis.
The legacy database readiness_score column is retained for
compatibility but is not authoritative.

The project list and detail percentages are informational only.
Use the dedicated readiness endpoint for blocker validation.

### Limitations

The score measures completeness of discovered requirements,
not guaranteed completeness of all possible project requirements.

Scoring depends on the accuracy of the stored analysis and its
importance and applicability classifications.

Semantic equivalence and evidence interpretation remain dependent
on the upstream analysis pipeline.

A successful readiness result is a point-in-time snapshot.
Phase 7 must revalidate eligibility and bind client confirmation
to the current analysis before generating a blueprint.

## Phase 7 - Final Confirmation and Execution Blueprint

### Final confirmation

GET /api/projects/{project_id}/confirmation

Returns the current requirement revision, confirmation state,
eligibility, blockers and blueprint unlock state.

POST /api/projects/{project_id}/confirmation

Request:
{
  "revision": "<current revision>",
  "confirmed": true
}

Confirmation requires an eligible project and the exact current
revision. A readiness score alone cannot unlock a blueprint.
Only a real JSON boolean true is accepted.

Changes to stored analysis, original request or saved clarification
history invalidate the previous confirmation.

### Execution blueprint

GET /api/projects/{project_id}/blueprint

Returns:
- project_id
- revision
- confirmation_state
- blueprint_unlocked
- state
- blocker_reasons
- blueprint

Possible blueprint states:
- locked
- not_generated
- generating
- generated
- stale

POST /api/projects/{project_id}/blueprint

Request:
{
  "revision": "<current confirmed revision>"
}

The response contains the generated blueprint with confirmed scope,
objective, implementation strategy, tasks, dependencies, milestones,
deliverables, acceptance criteria, risks and recommendations.

Generation requires the explicitly confirmed current revision.

HTTP 409 indicates a locked project, stale revision or generation
already in progress.

HTTP 503 indicates unavailable or invalid AI generation.
Confirmation remains saved and generation may be retried.

Valid generated blueprints are cached by revision.
GET endpoints do not call Gemini.

Generation does not hold a database write lock during the AI call.
A ten-minute generation reservation prevents ordinary duplicate
requests and permits recovery after an interrupted request.
Outdated AI results cannot overwrite a newer revision.

### Scope and traceability

Only confirmed mandatory requirements enter the execution scope.
Optional requirements must be promoted to mandatory scope through
clarification if the client wants them included as commitments.

Tasks and deliverables must cover every confirmed scope requirement.
All linked requirement IDs must belong to confirmed scope.
Task dependency cycles and invalid milestone ordering are rejected.

Blueprint generation is domain-independent.
AI recommendations are proposed implementation decisions, not
additional client-approved requirements.

The existing blueprint JSON column stores confirmation and generation
metadata. No database migration is required.

The general project detail and history endpoints return blueprint
as null. Consumers must use the dedicated blueprint GET endpoint
to retrieve a current, revision-validated execution plan.

Final confirmation is an application-level acknowledgement in the
current MVP. It is not authenticated identity verification or a
digital signature.

Structural validation does not guarantee semantic correctness,
technical feasibility or completeness of the AI-generated plan.

### Phase 7 cross-phase safety

- Initial analysis checks again under a database write lock before
  saving a newly generated analysis.
- Clarification submission and retry reanalysis check conflicting
  active answers across saved response history.
- Explicit corrections are evaluated per question.
- New accepted clarification responses invalidate stored confirmation
  and blueprint data.
- Successful reanalysis requires fresh final confirmation.
- Failed blueprint generation preserves current confirmation.
- Repeated generation requests reuse a valid cached blueprint.
- Requirement ID coverage is necessary but does not establish
  semantic completeness or technical feasibility.
- Final confirmation records an application-level acknowledgement;
  authenticated client identity verification is not yet implemented.


## Phase 8 - Frontend Integration Notes

### Environment

The frontend reads NEXT_PUBLIC_API_BASE_URL.

Local development:
- Frontend: http://localhost:3000
- Backend: http://127.0.0.1:8000

The public frontend environment variable contains only
the backend base URL. Gemini credentials remain server-side.

### Frontend endpoint usage

- GET /api/projects
- POST /api/projects
- GET /api/projects/{id}
- POST /api/projects/{id}/analyze
- GET /api/projects/{id}/radar
- GET /api/projects/{id}/clarifications
- GET /api/projects/{id}/responses
- POST /api/projects/{id}/responses
- POST /api/projects/{id}/reanalyze
- GET /api/projects/{id}/readiness
- GET /api/projects/{id}/confirmation
- POST /api/projects/{id}/confirmation
- GET /api/projects/{id}/blueprint
- POST /api/projects/{id}/blueprint

### Clarification safety

Clarification submissions include an idempotency key,
a form revision and structured answers.

The form revision includes a schema version so that changes
to input classification invalidate previously loaded forms.

Ambiguous and compound questions use flexible text inputs.
Input classification is conservative and heuristic-based.

### Confirmation and Blueprint safety

A readiness score alone does not authorize generation.

The frontend requires explicit user approval and sends
the current confirmation revision.

The backend independently validates eligibility,
revision consistency and confirmed scope.

Blueprint generation is explicit and is never triggered
automatically by opening a project.

Current cached Blueprints are reused.
Stale revisions and blocked generation requests are rejected.

The frontend must refresh its state after conflicts,
failed submissions or changed requirements.

### Pending functionality

Editable project briefs, PDF downloads and public deployment
are not part of the completed Phase 8 frontend scope.
