# BriefReady Shared API Contract

## Backend

FastAPI
Local URL: http://127.0.0.1:8000

## Project authentication and ownership

Every `/api/projects` operation requires an `Authorization: Bearer <access_token>`
header. The backend validates the signature, expiration, issuer, audience and
subject, and accepts the `authenticated` user role. Supabase anonymous sessions
and service-role credentials are denied. The root and health probe are public.
Project responses use `Cache-Control: no-store`.

- `401` with `WWW-Authenticate: Bearer` indicates missing or invalid credentials.
- `404` with `{"detail":"Project not found"}` covers nonexistent projects, unassigned
  legacy projects and projects owned by another user.
- `503` with `{"detail":"Authentication unavailable"}` indicates that the backend
  cannot verify a bearer token because its configuration or signing keys are
  unavailable.

The backend derives ownership from the verified issuer and subject. Project
creation and listing use that identity, and project responses omit the stored
owner identifier. Confirmation, clarification history, Blueprint, briefs and PDF
export use the same ownership rule. Existing project and revision payloads apply.

Set `AUTH_ISSUER` to the exact trusted HTTPS issuer ending in `/auth/v1`.
The backend fetches `/.well-known/jwks.json` beneath that issuer over HTTPS without
redirects. Set `AUTH_AUDIENCE` to the expected audience (default `authenticated`)
and `AUTH_SIGNING_ALGORITHM` to the matching asymmetric signing algorithm
(`ES256` by default, or `RS256`). Cached keys expire after five minutes. A new
key ID can trigger an early refresh, with refresh attempts spaced by 30 seconds.
Keep the issuer stable for existing owners and retain overlapping published keys
during rotation. Match the configured signing algorithm when rotating keys.

Existing SQLite databases require a reviewed maintenance step before rollout.
The versioned migration can be rehearsed from `backend` with
`python migrations/0001_project_ownership.py --database <disposable-backup>`.
The script adds an indexed nullable `owner_id` in one transaction, and existing
rows remain private with a null owner. Assignment of existing projects requires
a separate approved administrative procedure with verified identities.

### Batch 51C browser integration

The browser calls the same-origin Next.js `/api/projects` routes. The Route Handler
allows the 18 documented project method and path combinations, verifies the
Supabase session, and forwards the access token to FastAPI. It passes through
project response status, JSON and PDF content, and the PDF attachment filename.
Private pages and API responses are marked `no-store`. FastAPI still enforces
ownership independently.

Next.js starts Google OAuth with PKCE and exchanges the returned code on the
server. First-time Google users can sign up through that flow when Supabase permits
new users. Session and verifier cookies are host-only, `HttpOnly`, and
`SameSite=Lax`. HTTPS uses `Secure` cookies and a `__Host-` session cookie name.
Write requests require the configured exact origin. Project requests also pass a
non-secret identifier for the session that loaded that page. A mismatch returns
`409 account_changed` before forwarding the request. Session expiry returns
`401`; the frontend asks for sign-in and leaves interrupted writes for explicit
resubmission. Brief notes are kept in memory for their original session and project.

For a future approved Google setup, create a Google OAuth Web application. Set its authorized
JavaScript origin to the app origin and its authorized redirect URI to
`https://<project-ref>.supabase.co/auth/v1/callback`. Configure the consent
screen and add the approved test accounts if the Google client is in Testing.
Put the Google client ID and secret in the Supabase Google provider settings.

In Supabase, set the Site URL to the app origin and allow the exact redirect
`<app-origin>/auth/callback`. Use the exact loopback origin in both places for a
local test site, for example `http://localhost:3000` and
`http://localhost:3000/auth/callback`. Set `BRIEFREADY_APP_ORIGIN` and
`BRIEFREADY_API_BASE_URL` to the exact origins without a trailing slash. Add
the matching `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY`, then enable
`SUPABASE_GOOGLE_ENABLED`. Set FastAPI’s `AUTH_ISSUER` to the same project’s
`/auth/v1`, `AUTH_AUDIENCE` to `authenticated`, and
`AUTH_SIGNING_ALGORITHM` to the matching asymmetric algorithm. Use HTTPS for
hosted app and API origins, preserve `no-store` through the hosting layer, and
omit authentication query strings and credential headers from access logs.

### Batch 51D demo password authentication

Enable `SUPABASE_EMAIL_PASSWORD_ENABLED` on the Next.js server to allow password
sign-in. Keep `SUPABASE_GOOGLE_ENABLED=false` for this demo. The existing Google
flow has its own independent flag.

`POST /auth/password` accepts an email and password in a same-origin form
submission. The handler authenticates with Supabase on the server, verifies the
new session, and sets the existing session cookies before redirecting to a
validated workspace path. Credential failures use a generic message. Passwords
are excluded from URLs, application logs, and application browser storage.

`POST /auth/signup` is available only when `SUPABASE_DEMO_SIGNUP_ENABLED=true`,
password sign-in is enabled, and the app runs in development on a loopback
origin. Registration uses only the project's publishable key. The server
requires an already-issued Supabase session and verifies it before redirecting
to the private workspace. Existing account registrations receive a generic
error and direct the user to sign in.

For this isolated demo project, enable Email and new user signup, turn off
Confirm email, and keep anonymous sign-in, manual linking, and Google disabled.
The app stores no passwords and sends no confirmation mail in this mode. The
Supabase signup setting applies at the provider itself, independently of the
loopback-only Next.js route. Use synthetic data and disable provider signup when
the demo ends. Production self-service would require verified email and a
reliable recovery channel. Project ownership continues to use issuer and
subject.

## Existing Endpoints

GET /api/health
POST /api/projects
GET /api/projects
GET /api/projects/{project_id}
POST /api/projects/{project_id}/analyze

## Batch 52 API protection

Initial analysis, response-triggered analysis, explicit reanalysis, and Blueprint
generation require admission after ownership, input, and revision checks.
Cached results, idempotent replays, and explicit skips use no budget. Only one
AI workflow may be admitted per project at a time. A duplicate in-flight
workflow returns `409 ai_in_progress`; a repeated reanalysis whose answers
have already been processed returns the stored result. The Blueprint retains
its persisted revision lease.

Rate and concurrency denials return `429`, a numeric `Retry-After` header in
seconds, and `{"detail":{"code":"rate_limited","message":"..."}}`. The
browser forwards and displays the retry interval. Clarification requests
denied admission leave no response row and may be resubmitted with the same
idempotency key. Bodies above the byte limit return `413 request_too_large`.
Validation errors return `422` without echoing rejected client content.

| Environment variable | Default | Enforcement |
| --- | --- | --- |
| `BRIEFREADY_AI_USER_PER_MINUTE` | 12 | Rolling workflow starts per verified owner |
| `BRIEFREADY_AI_CALLS_PER_MINUTE` | 40 | Reserved SDK calls per rolling minute |
| `BRIEFREADY_AI_CALLS_PER_DAY` | 400 | Reserved SDK calls per rolling 24 hours |
| `BRIEFREADY_AI_CONCURRENCY` | 3 | Active AI workflows |
| `BRIEFREADY_GEMINI_TIMEOUT_MS` | 30000 | Timeout on each Gemini SDK client |
| `BRIEFREADY_PROJECT_BODY_BYTES` | 262144 | Streamed POST/PATCH bytes, enforced by both servers |
| `BRIEFREADY_REQUEST_CHARS` | 20000 | Original request, configurable down from the existing ceiling |
| `BRIEFREADY_ANSWER_CHARS` | 4000 | Characters per answer or choice |
| `BRIEFREADY_ANSWER_COUNT` | 100 | Answers per clarification submission |
| `BRIEFREADY_CHOICE_COUNT` | 32 | Choices per multiple-choice answer |
| `BRIEFREADY_AUTH_IP_PER_MINUTE` | 30 | Attempts per gateway-verified IP or shared unattributed bucket |
| `BRIEFREADY_AUTH_GLOBAL_PER_MINUTE` | 90 | Combined attempts on public auth routes |
| `BRIEFREADY_AUTH_BODY_BYTES` | 16384 | Streamed password and registration form bytes |

Global AI budgets reserve up to four calls for initial analysis, two for
reanalysis, and one for Blueprint generation, including application retries.
Keep both global caps at four or higher to allow initial analysis. The full
reservation stays charged even when fewer calls are used or a provider
operation fails. Align the body-byte setting on both servers. Brief narrative
fields retain their existing 4,000-character limit.

Password sign-in, demo registration, Google initiation and the OAuth callback
share a fixed one-minute auth window. The limiter ignores ordinary forwarding
headers. To distinguish clients, configure `BRIEFREADY_AUTH_INGRESS_SECRET`
with a random value of at least 32 characters on the app and a trusted
gateway. The gateway must strip inbound `X-BriefReady-Client-IP` and
`X-BriefReady-Ingress`, replace them with one verified IP and the shared
secret, and restrict direct access to the app. IPv6 clients are grouped by
/64. Unauthenticated assertions share the unattributed bucket. Keep the
ingress credential out of logs. Supabase retains control of requests sent
directly to its Auth API.

Run one backend worker and one Next.js instance for shared demo limits.
The in-memory budgets and initial-analysis/reanalysis admissions reset with
the process. Instances do not share them, and the budget cannot account
for other applications using the Gemini key. Before scaling, implement
shared atomic budgets and recoverable project leases. Keep durable
idempotency and Blueprint revision checks. The limiter itself has no SQL
dependency or schema change. Revisit transaction locking during the
PostgreSQL migration.

Next.js development access logging is disabled. Backend access logs redact
request targets and addresses. Hosting and ingress logs need their own
credential, body, and query-string redaction.

## Project Creation

{
  "title": "Project title",
  "original_request": "Original client request"
}

The backend stores `original_request` exactly as received, including line breaks,
Unicode, and surrounding whitespace. It requires at least three characters after
trimming for validation and limits the submitted value to 20,000 characters.
Batch 41 submits the request text directly from the web form and uses trimming
only to validate the meaningful length. Whitespace removed from historical
requests cannot be recovered.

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

## Phase 9 Batch 40 – Structured project briefs

All three operations use `/api/projects/{project_id}/brief`. Successful responses
return HTTP 200 and use `Cache-Control: no-store`. Generation uses validated
stored data and makes zero Gemini calls.

| Method | Request |
| --- | --- |
| GET | Read the current brief state and revisions. An unanalyzed project returns a null current source revision. |
| POST | Pass `expected_source_revision`, `expected_edit_revision`, and optionally `acknowledge_regeneration`. The edit revision is null on first generation. A JSON boolean `true` is required to regenerate a saved snapshot or convert legacy text. |
| PATCH | Pass both expected revisions and `narrative` with at least one of `overview_notes` and `objective_notes`. Each is plain text up to 4,000 characters. Omit a field to keep it or send null to clear it. |

`BriefRead` contains `project_id`, `status`, `current_source_revision`,
`edit_revision`, `brief`, and `legacy_text`. Revisions are 64-character
lowercase hexadecimal strings. A structured `brief` contains its saved
`source_revision`, `edit_revision`, `generated_as`, `generated_at`,
`updated_at`, `snapshot`, and `narrative`. Narrative is labeled
`user_authored`. Scope confirmation covers the authoritative scope snapshot.

| Response status | Meaning |
| --- | --- |
| `not_generated` | No saved brief. `edit_revision` and `brief` are null. |
| `legacy` | Unversioned text is available in `legacy_text`. Use the returned edit revision to acknowledge conversion of that exact value. |
| `draft` | The saved snapshot is current and final confirmation is absent or no longer valid. |
| `finalized` | The saved snapshot matches the current source and the existing readiness and explicit confirmation checks pass. A Blueprint is optional. |
| `stale` | The saved snapshot is historical. Read the top-level status when presenting it. `generated_as` describes its status at generation. Regeneration is required before editing. |

The snapshot contains the exact stored request, title, project type and domain,
analysis overview, objectives, four requirement classifications, outstanding
questions, domain uncertainties, deliverables, constraints, budget, timeline,
definition of done, acceptance criteria, readiness, confirmation, confirmed scope,
any validated Blueprint summary, and clarification responses. Tracked requirement
IDs, classifications, applicability, and evidence come from validated analysis.
When readiness reports pending responses, `readiness.analysis_current` is false,
the draft readiness status is `analysis_outdated`, and affected previously
confirmed entries appear in `requirements.pending_review` with their recorded
classification. The score describes the last saved analysis. Response history
retains processing state and correction links and does not include internal
submission metadata.

Brief entries identify `client_evidence`, `analysis_candidate`, or
`blueprint_plan` provenance. Blueprint acceptance criteria are planning checks.
Dedicated budget and timeline entries require explicit evidence with a supported
unambiguous format. Other relevant terms remain visible in the requirement groups.

### Storage and revisions

The existing `Project.brief` SQLite text column stores the reserved
`BRIEFREADY_STRUCTURED_BRIEF` marker, a newline, and a JSON envelope with
`storage_version: 1`, `document`, and `legacy_text`. Explicit conversion
archives legacy text verbatim. The general project reads still return
`brief: string | null`. Unconverted legacy text remains a string and structured
storage returns null. Use the dedicated brief endpoint for structured content
and freshness.

The source revision uses canonical serialization of the validated snapshot and
the Phase 7 revision, with current confirmation and Blueprint data. Requirement
changes, updated clarification state, new confirmation, or a newly available
valid Blueprint can invalidate the snapshot. The project update timestamp, brief
edits, and transient Blueprint generation reservations do not change its source
revision.

Writes check both expected revisions within the same SQLite write transaction.
Generation carries saved narrative notes forward. Regeneration of an unchanged
current snapshot and unchanged narrative updates reuse the existing edit
revision when preconditions pass. After an effective write, retries with the
previous edit revision receive a conflict. Reload to reconcile the saved state.

### HTTP errors

New brief-specific errors use `detail.code` and `detail.message`.

| HTTP | Code or cause |
| --- | --- |
| 404 | Project does not exist. |
| 409 | `missing_analysis` when analysis is required for a write. |
| 409 | `source_revision_conflict` when the source changed or an edit targets a stale snapshot. |
| 409 | `edit_revision_conflict` when the saved brief changed after it was read. |
| 409 | `acknowledgement_required` for regeneration or legacy conversion. |
| 409 | `brief_not_generated` when editing legacy text with a current revision. |
| 422 | Invalid revisions, invalid narrative, or unexpected request fields. |
| 500 | `invalid_brief_storage` for invalid or unsupported structured storage. Invalid stored project analysis also returns 500. |

Structured storage errors return a generic message and preserve the stored data.

## Phase 9 Batch 41 – Brief workspace

The project workspace reads the dedicated brief endpoint on open, on explicit
refresh, and after analysis, clarification submission or reanalysis, scope
confirmation, and Blueprint generation. The editor stays mounted during source
refreshes. Unsaved notes are scoped to the current browser tab and retained when
reopening a project through the workspace. Full-page navigation or reload uses
the browser's unsaved-changes warning.

Generation and note saves carry both expected revisions. Regeneration and legacy
conversion require user confirmation. After an edit conflict, Refresh brief
loads the latest saved notes. The editor shows the saved values next to the
local changes, preserves the user's edited fields during reconciliation, and
requires a separate Save notes action. Stale snapshots require regeneration
before saving. A failed connection keeps the local notes and offers a refresh.

Copy rechecks the saved source and edit revisions before writing readable plain
text to the clipboard. Draft, stale, and legacy copies carry their status.
Structured copies include analysis freshness, provenance, and separately labeled
user-authored notes. Unsaved notes must be saved or discarded before copying.
If browser clipboard access fails, the workspace offers selectable text and a
separate copy action.

## Phase 9 Batch 42 – Brief PDF download

`GET /api/projects/{project_id}/brief/pdf` accepts two required query parameters.

- `expected_source_revision` identifies the validated project source.
- `expected_edit_revision` identifies the exact saved brief and narrative.

Use the revisions returned by the brief GET endpoint. Each revision is a
64-character lowercase hexadecimal string. Current draft and finalized briefs are
eligible. The route validates both revisions and captures the saved snapshot in one
SQLite read transaction. ReportLab renders it in memory after the transaction
ends. The response describes the saved snapshot at validation time. PDF export
issues no writes and makes zero Gemini calls.

A successful response returns HTTP 200 with `Content-Type: application/pdf`,
`Content-Disposition: attachment; filename="briefready-<project>.pdf"`,
`Cache-Control: no-store`, and `X-Content-Type-Options: nosniff`. Filename
characters are limited to ASCII letters, digits, and hyphens in the project slug.
The API exposes `Content-Disposition` to allowed browser origins.

| HTTP | Code or cause |
| --- | --- |
| 404 | Project does not exist. |
| 409 | `brief_not_generated` for an absent structured brief or legacy text. |
| 409 | `source_revision_conflict` for a stale snapshot or mismatched source revision. |
| 409 | `edit_revision_conflict` for a mismatched saved brief revision. |
| 422 | Missing or malformed query revisions. |
| 422 | `pdf_unsupported_text` when available typography cannot render the text faithfully. The message includes a short list of affected code points. |
| 500 | `invalid_brief_storage` for corrupt or unsupported saved brief storage. |
| 500 | `pdf_generation_failed` when PDF rendering fails. The response contains a generic message. |

The A4 export uses a light BriefReady layout with repeating headers and page
numbers. It includes the original request, saved analysis and requirements,
readiness and confirmation, current Blueprint details where present, clarification
history, and separately labeled user-authored notes. User input is escaped before
ReportLab markup processing. Tabs are displayed as spacing and line endings as
line breaks.

The renderer embeds subsets from an available Arial pair on Windows, a DejaVu
Sans pair at the standard Linux path, or ReportLab's bundled Bitstream Vera.
It checks font embedding flags and character coverage. The Windows setup verified
`₹`, curly quotes, em dashes, and accented Latin text. Vera does not cover the
rupee sign. Complex-script shaping, bidirectional text, and unsupported glyphs
return a clear error. Copy remains available for the complete Unicode text.

In the workspace, **Download PDF** uses the saved brief's current revisions.
Pending narrative edits must be saved or discarded, and stale briefs must be
regenerated. The button shows download progress, prevents duplicate requests,
and uses the server's safe filename. Revision errors direct users to refresh
before retrying.

## Phase 9 Batch 43 – Project history and reopening

`GET /api/projects` remains the single request for the project list. Cards use
stored analysis availability and the readiness value derived from that analysis.
Open a project to check current clarification processing, readiness, scope
confirmation, Blueprint validity, and brief freshness. The workspace continues
to use the existing project detail, Radar, responses, readiness, confirmation,
Blueprint, and brief endpoints. Reopening reads these saved records and does
not start AI work.

The response history displays the stored question snapshots, original answers,
round numbers, processing states, and correction links. A failed or pending
correction is labeled as submitted. A successfully analyzed correction marks
the referenced answer as superseded. The historical entries document what was
submitted, while the Radar and readiness endpoints report the latest saved
analysis and its freshness. Older responses without question text display their
question ID.

Confirmation and Blueprint generation use their revision-validated mutation
responses to update the workspace. The readiness view retains the confirmation
revision checks around separately fetched analysis and score. The workspace
loads a Blueprint only for the current confirmed revision and offers
regeneration when an older Blueprint is stale and the backend still permits it.
The dedicated brief endpoint supplies draft, finalized, stale, and legacy status.

Projects, responses, confirmation, Blueprints, and saved briefs and revisions
persist in SQLite across backend restarts. Unsaved brief narrative is scoped
to its project in the current browser tab. Workspace navigation and recoverable
connection failures retain it there. New tabs load the saved narrative.

## Phase 9 Batch 44 – Final verification notes

Project requests retain their stored text independently of the requirement
analysis. The analysis prompts direct Gemini to consider explicit budgets and
timelines, preserve supporting quotations, and leave unresolved decisions open.
The saved analysis determines which requirements appear in the brief. A confirmed
budget or timeline with supported, unambiguous evidence appears in its dedicated
section and the PDF. Text omitted by analysis remains in the original request.
Unclear or missing decisions remain in their requirement groups. Mocked
verification fixtures exercised all three outcomes.

Normal and fallback Copy were verified in Chromium. The fallback presents
selectable text and supports the browser copy shortcut when Clipboard API writes
fail. The copied snapshot carries its draft, finalized, or historical status.
Confirmed evidence, Blueprint planning entries, and user-authored notes keep
their labels. Unsaved edits require a save or discard decision before copying.

Phase 9 verification used loopback servers, temporary SQLite databases, and
mocked AI. The API provides local development access without production
authentication, ownership checks, or per-project authorization. CORS settings
control browser origins. Production deployment requires authenticated access,
authorization, and privacy controls.

The Windows Arial pair was verified with the rupee sign, accented text, and
Unicode punctuation. The Linux renderer looks for the regular and bold DejaVu
Sans files under `/usr/share/fonts/truetype/dejavu`. A deployment without the
selected system pair falls back to bundled Vera, which lacks the rupee glyph.
Unsupported text returns `pdf_unsupported_text`. Copy provides the complete
saved text while deployment font licensing, coverage, and shaping are evaluated
in Phase 10.

## Phase 10 Batch 50 security inventory

This inventory describes the pre-authentication baseline. See Project
authentication and ownership above for the current backend contract.

The following describes the current API. Every project route lacks authentication
and an ownership check. The proposed policy requires an authenticated owner for
every project ID, including downloads. Creation assigns the owner on the server
and listing filters by that owner in the query. UUIDs, CORS, and revisions are
not access controls. The severity ratings assume an Internet-reachable deployment.

### Routes and proposed controls

Paths beginning with `/{id}` are relative to `/api/projects`. Limits below are
proposed. Rate-limit health checks at the edge with a probe allowance.

| Method and path | Frontend caller | Data and Gemini | Existing validation | Required policy and primary risk |
| --- | --- | --- | --- | --- |
| GET `/`, GET `/api/health` | None | Service metadata and DB probe. No Gemini. | Fixed routes and SQL probe | Minimal public probe or private readiness. Cap probe traffic and keep internal errors private. |
| GET `/docs`, `/redoc`, `/openapi.json`, `/docs/oauth2-redirect` | None | Default FastAPI documentation routes. No Gemini. | Framework defaults | Restrict or disable in production as appropriate and edge-limit. Schema discovery increases exposure. |
| POST `/api/projects` | api.ts | Creates project and raw request. No Gemini. | Bounded title and request, meaningful length | Authenticated creation, server-assigned owner, per-user creation and body caps. Storage growth. |
| GET `/api/projects` | api.ts | Lists project data including original requests and analysis. No Gemini. | Response schema, unbounded query | Owner-filtered pagination and user read limit. Bulk private data exposure. |
| GET `/{id}` | api.ts | Project details, request and analysis. No Gemini. | Existence and response schema | Owner read check and read cap. Private data exposure. |
| POST `/{id}/analyze` | analysis-api.ts | Analyzes raw request and persists results. Gemini on cache miss. | Project lookup, structured model validation and write recheck | Owner write check, shared quota and in-flight claim. Duplicate spend and data processing. |
| GET `/{id}/radar` | analysis-api.ts | Classifies saved analysis. No Gemini. | Valid stored analysis required | Owner read check and read cap. Reveals scope and evidence. |
| GET `/{id}/clarifications` | clarification-api.ts | Builds questions and form revision from project and history. No Gemini. | Existing project and analyzable state | Owner read check and read cap. Reveals outstanding decisions. |
| GET `/{id}/responses` | clarification-api.ts | Reads saved responses, corrections and JSON metadata. No Gemini. | Existing project and response envelope | Owner read check, projection and pagination. Sensitive responses and internal metadata. |
| POST `/{id}/responses` | clarification-api.ts | Saves answers, invalidates scope, may update analysis. Gemini when reanalysis is needed. | Form revision, question IDs and types, correction targets, unique questions and idempotency key | Owner write check, payload and answer caps, shared AI quota. Unauthorized mutations and spend. |
| POST `/{id}/reanalyze` | clarification-api.ts | Reprocesses stored responses and invalidates scope on update. Gemini. | Existing analysis/history and snapshot recheck | Owner write check, cooldown, shared quota and in-flight claim. Replay spend. |
| GET `/{id}/readiness` | readiness-api.ts | Calculates weighted readiness and confirmation-linked state. No Gemini. | Valid analysis and snapshot read | Owner read check and read cap. Sensitive blockers. |
| GET `/{id}/confirmation` | readiness-api.ts | Reads Phase 7 revision and confirmation. No Gemini. | Valid stored analysis and snapshot read | Owner read check and read cap. Reveals approval state. |
| POST `/{id}/confirmation` | readiness-api.ts | Confirms eligible scope. No Gemini. | Exact revision, explicit confirmation and eligibility | Owner write check and write cap. Otherwise an unrelated caller can approve scope. |
| GET `/{id}/blueprint` | blueprint-api.ts | Reads current plan or status. No Gemini. | Scope revision and stored plan validation | Owner read check and read cap. Private plan disclosure. |
| POST `/{id}/blueprint` | blueprint-api.ts | Claims generation lease and saves plan. Gemini on generation. | Exact revision, confirmation gate, cache/lease and final token recheck | Owner write check and shared AI quota. Unauthorized spend or private plan creation. |
| GET `/{id}/brief` | brief-api.ts | Reads saved draft, finalized, stale or legacy document. No Gemini. | Storage, freshness and snapshot validation | Owner read check and read cap. Sensitive historical text. |
| POST `/{id}/brief` | brief-api.ts | Generates or regenerates saved brief. No Gemini. | Source/edit revisions and acknowledgement where required | Owner write check and write cap. Unauthorized replacement or conversion. |
| PATCH `/{id}/brief` | brief-api.ts | Changes narrative notes. No Gemini. | Current source/edit revisions, permitted bounded fields | Owner write check and write cap. Unauthorized note edits. |
| GET `/{id}/brief/pdf` | brief-api.ts | Renders an existing saved snapshot. No Gemini. | Both revisions and current document required, escaped content and restricted filename | Owner download check, bounded concurrency and render size. Disclosure and resource use. |

Frontend callers above live under `frontend/src/lib`. Route definitions are in
`backend/app/main.py` and `backend/app/routes/{projects,clarifications,confirmation,blueprints,briefs}.py`.
CORS preflight is handled by middleware and authorizes no project data.

### Findings and acceptance tests

| Severity / confidence | Evidence and impact | Remediation and tests |
| --- | --- | --- |
| Critical / confirmed in source | `routes/projects.py` returns an unscoped list. The five project routers use database access without a principal or owner predicate. A reachable API exposes data, PDF downloads and mutation paths across users. | Require a verified principal and owner-scoped queries before reading, writing, rendering or Gemini calls. Test anonymous 401, uniform cross-owner/missing 404, owner-only listing, every detail and write route, and zero side effects for rejected calls. |
| High / confirmed controls absent, spend unmeasured | `routes/projects.py` starts initial AI before the last write lock. `routes/clarifications.py` deduplicates a submitted key, but reanalysis has no equivalent claim spanning the external call. Blueprint cache and lease are project-scoped. No shared request or token budgets are configured. | Add durable in-flight claims, per-user/project AI budgets, an overall budget and edge IP limits with trusted proxy config. Keep retries bounded. Test parallel requests across workers, reused and different keys, timeout/lease recovery and 429 without upstream calls. |
| High / confirmed configuration blockers | `database.py` fixes the URL to local SQLite, `main.py` runs create_all and allows only localhost browser origins, and `frontend/src/lib/api.ts` defaults to loopback. Production persistence, HTTPS, readiness and migrations have not been exercised. | Add validated environment-specific config, explicit origins, migrations and durable managed storage. Test startup fail-closed, origin/preflight behavior, trusted HTTPS routing, probes and restart persistence. |
| Medium / confirmed missing ceilings, capacity unmeasured | `schemas.py` caps request fields and `brief_schemas.py` caps narrative fields. `clarification_schemas.py` has an unbounded answer list and general value field before contextual checks. History/list responses and PDF work lack resource ceilings. | Enforce request bytes before JSON parsing, answer/item/history ceilings, pagination and PDF concurrency/time limits. Test oversized, deeply nested, chunked and repeated requests plus valid boundary values. |
| Medium / potential model behavior | `services/gemini_service.py`, `services/iterative_analysis.py`, and the prompts use structured outputs and evidence checks; `services/blueprint_service.py` applies plan checks. A matching quote does not prove semantic support or prompt-injection resistance. | Keep input as untrusted data, validate evidence and provenance, preserve human confirmation, and test injected instructions, invented budgets, misleading quotations and corrections using mocks before approved live evaluation. |
| Medium / confirmed broad response shape; log leakage risk | `clarification_schemas.py` exposes answer JSON through history; `routes/clarifications.py` saves submission metadata there. Default validation errors can echo rejected inputs, and `blueprint_service.py` logs validation exception text. Gemini's initial failure log records stage/type/status. No actual secret leak was demonstrated. | Project public response DTOs explicitly, sanitize validation errors and logs, redact access-log queries, and keep trace details internal. Test redaction with synthetic markers in invalid input, captured logs and error bodies. |
| Medium / deployment risk | `services/brief_pdf.py` escapes text, uses fixed font paths and sanitized filenames. `routes/briefs.py` commits the read snapshot before rendering. Large exports and deployment font mismatch remain risks. | Keep literal rendering and strict headers, limit export work and verify licensed Linux fonts. Test render stress, escaped markup, headers, Unicode and unsupported glyph errors. |
| Medium / compatibility risk | `database.py` and write routes use SQLite-specific locking. Changing only the URL would break writes or weaken ordering and consistent checks. | Follow the transaction and migration plan below. Run the same conflict and recovery matrix on both engines. |
| Low / hygiene and unverified dependency posture | `config.py` loads backend dotenv; frontend exposes the public API base URL. Ignore rules cover local env and DB paths. Lock files were reviewed locally; advisory freshness, hosting policies and plan availability were not checked over the network. | Validate startup env, keep server secrets out of NEXT_PUBLIC, lock dependencies and add approved CI advisory checks. Test ignored artifacts, no secret in bundles/logs, and clean deployment builds. |

### Batch 51 recommendation and approval gates

| Option | Trade-off |
| --- | --- |
| Managed OIDC with hosted login | Moderate integration, little credential-handling code, provider-managed sessions and recovery. Needs tenant approval and a current review of limits, costs, allowed callbacks and outage handling. |
| Existing organization OIDC | Similar validation and strong managed identity if a suitable tenant already exists. Guest enrollment and external access policy may complicate judge access. |
| Self-hosted identity using an established framework | More operational effort, session and recovery responsibilities, and infrastructure. Can operate independently of a hosted identity vendor. Avoid custom password storage. |

Prefer managed OIDC with hosted login, Authorization Code with PKCE and a
server-managed session where deployment permits a same-origin authentication
boundary. Verify issuer, signature, audience and expiration, and bind project
ownership to stable issuer and subject. Use Secure, HttpOnly cookies, review
SameSite and CSRF for mutations, and keep tokens and secrets out of browser
storage and frontend environment variables. Verify the session on every API
request, independently of frontend routing. Evaluate the provider and plan
after obtaining approval for external research. No free tier is assumed.

Offer judges individually assigned demo identities or provider-supported guest
access with separate private fixture projects. Rehearse sign-in and logout,
including recovery from an expired session. Keep existing unowned projects
private and inaccessible until an approved administrative mapping assigns them
to verified principals. Never claim ownership from an email, UUID, or a first
visit. Approval is required for provider selection/registration, dependency
changes, the ownership schema and migration, and any external deployment.

### PostgreSQL transaction and migration plan

`BEGIN IMMEDIATE` sites are `projects.py:70`, `clarifications.py:169,255,277,298`,
`confirmation.py:114`, `blueprints.py:134,183,264`, and `briefs.py:144,173`.
Explicit snapshot `BEGIN` sites are `projects.py:151`, `confirmation.py:95`,
`blueprints.py:161`, and `briefs.py:86,106`. Engine creation, SQLite connection
options and startup `create_all` also need environment-specific handling.

Use managed SQLAlchemy transactions and PostgreSQL row locks on the owned
project, with the same lock order for all paths updating project state or
response history. Add a database-backed unique constraint for response
idempotency per project and allocate round numbers under the project lock.
Confirmation and brief generation/editing must verify the revision and perform
the conditional write inside the lock. Claim Blueprint generation in a short
transaction, release before Gemini, then publish only if the lease token and
revision still match. Apply the same claim/recheck pattern to analysis and
reanalysis while retaining deduplication and safe retries. For multi-query
readiness, Blueprint, brief and PDF checks, use a consistent transaction snapshot
or a single consistent read. PostgreSQL READ COMMITTED alone can observe multiple
versions across statements. Close the PDF snapshot before rendering.

After approval, introduce versioned migrations and a PostgreSQL driver in an
isolated environment. Back up SQLite and rehearse the import against disposable
PostgreSQL. Preserve IDs, UTC timestamp meaning, JSON, response ordering and
both brief revisions. Compare row counts, foreign keys and revision fixtures.
Leave old records private until ownership is verified. Test parallel submits,
revision conflicts, rollback, lease expiry and concurrent render reads with
independent connections. Plan a write freeze, final backup, cutover validation
and explicit rollback before importing or changing real project records.

## Batch 53 - Database configuration

Set DATABASE_URL to a PostgreSQL connection URL to use PostgreSQL.
Leave DATABASE_URL unset to retain the SQLite fallback.

For a new PostgreSQL database, run Alembic upgrade head from the backend directory before starting the application.

Existing SQLite databases require an explicit backup and schema upgrade using migrations/0002_response_idempotency.py with the --database argument.

Do not run migration utilities against active production databases.
The synthetic migration rehearsal does not constitute production data migration.

## Batch 54 - Production configuration

BRIEFREADY_ENV=production requires PostgreSQL and explicit HTTPS
frontend origins in BRIEFREADY_CORS_ORIGINS.

Configure multiple frontend origins as a comma-separated list.

BRIEFREADY_PDF_FONT_REGULAR and BRIEFREADY_PDF_FONT_BOLD optionally
select an approved embeddable TrueType font pair.

Production startup checks required PDF glyph coverage and database
migration state. Run Alembic upgrade head before starting PostgreSQL.

Existing SQLite databases require the documented legacy migrations.
No automatic destructive schema upgrades are performed.

Unsupported complex scripts retain the existing PDF error behavior.
Copy remains available for complete Unicode text.

## Batch 55 - Requirement intelligence

Explicit client capabilities are distinguished from unresolved
implementation decisions. Evidence remains subject to exact quotation
validation. Conservative deduplication preserves canonical requirement
identities and aliases. Clarification questions are ordered by blocking
status and importance; grouped questions use the highest member priority.

No API schema changes or additional normal Gemini calls are introduced.
Semantic accuracy remains probabilistic and requires client review.

## AI provider fallback

BriefReady uses Gemini as its primary AI provider and optionally
Groq as its standby provider.

The backup applies to initial analysis, quality review, clarification
grouping, iterative analysis and execution blueprint generation.

Fallback is attempted for supported transient provider failures.
Both providers must pass the application's existing validation rules.
If neither provider succeeds, existing saved project data is retained.

Backend environment variables:
- GEMINI_API_KEY
- GEMINI_MODEL
- GROQ_API_KEY (optional, secret)
- GROQ_MODEL (optional)

Never expose provider keys in frontend code or commit them to GitHub.
Client data may be processed by either configured AI provider.
Review provider privacy terms and free-tier limits before deployment.

Live provider availability and output quality are not guaranteed.
