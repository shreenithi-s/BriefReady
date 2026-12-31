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
