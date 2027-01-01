import type { ScopeRequirement } from "./blueprint";
import type { AnswerValue, ClarificationQuestion } from "./clarification";
import type { ConfirmationState } from "./confirmation";
import type { Requirement, RequirementStatus } from "./project";

export type BriefStatus = "not_generated" | "draft" | "finalized" | "stale" | "legacy";

export interface BriefNarrative {
  overview_notes: string | null;
  objective_notes: string | null;
}

export interface BriefEntry {
  text: string;
  provenance: "client_evidence" | "analysis_candidate" | "blueprint_plan";
  requirement_ids: string[];
  evidence: string[];
}

export interface BriefReadiness {
  score: number | null;
  scoring_version: string;
  earned_weight: number;
  possible_weight: number;
  status: "analysis_outdated" | "needs_clarification" | "ready_for_confirmation" | "scope_confirmed";
  analysis_current: boolean;
  pending_response_ids: string[];
  blocker_reasons: string[];
}

interface BriefClarificationAnswer {
  question_id: string;
  question_text: string | null;
  requirement_ids: string[];
  value: AnswerValue;
  skipped: boolean;
  not_applicable: boolean;
  correction_of: string | null;
}

interface BriefClarificationResponse {
  response_id: string;
  round_number: number;
  processing_state: "saved" | "processing" | "analyzed" | "failed" | "unknown";
  pending_analysis: boolean;
  answers: BriefClarificationAnswer[];
}

interface BriefBlueprintSummary {
  revision: string;
  generated_at: string;
  objective: string;
  implementation_strategy: string;
  milestones: string[];
  deliverables: BriefEntry[];
  task_count: number;
}

export interface BriefSnapshot {
  title: string;
  original_request: string;
  project_type: string;
  domain: string;
  analysis_overview: string;
  objectives: BriefEntry[];
  requirements: Record<RequirementStatus | "pending_review", Requirement[]>;
  domain_uncertainties: string[];
  outstanding_questions: ClarificationQuestion[];
  deliverables: BriefEntry[];
  constraints: BriefEntry[];
  budget: BriefEntry[];
  timeline: BriefEntry[];
  definition_of_done: BriefEntry[];
  acceptance_criteria: BriefEntry[];
  readiness: BriefReadiness;
  confirmation_state: ConfirmationState;
  confirmed_scope: ScopeRequirement[] | null;
  blueprint_summary: BriefBlueprintSummary | null;
  clarification_responses: BriefClarificationResponse[];
}

export interface ProjectBrief {
  source_revision: string;
  edit_revision: string;
  generated_as: "draft" | "finalized";
  generated_at: string;
  updated_at: string;
  snapshot: BriefSnapshot;
  narrative: BriefNarrative & { provenance: "user_authored" };
}

export interface BriefRead {
  project_id: string;
  status: BriefStatus;
  current_source_revision: string | null;
  edit_revision: string | null;
  brief: ProjectBrief | null;
  legacy_text: string | null;
}
