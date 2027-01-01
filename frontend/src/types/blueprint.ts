import type { ConfirmationState } from "./confirmation";

export interface ScopeRequirement {
  id: string;
  name: string;
  description: string;
  category: string;
  importance: string;
  evidence: string[];
}

export interface BlueprintTask {
  id: string;
  title: string;
  action: string;
  requirement_ids: string[];
  depends_on: string[];
  acceptance_checks: string[];
}

export interface BlueprintMilestone {
  title: string;
  objective: string;
  task_ids: string[];
}

export interface BlueprintDeliverable {
  title: string;
  description: string;
  requirement_ids: string[];
  acceptance_criteria: string[];
}

export interface BlueprintRisk {
  risk: string;
  mitigation: string;
  requirement_ids: string[];
}

export interface BlueprintPlan {
  objective: string;
  implementation_strategy: string;
  tasks: BlueprintTask[];
  milestones: BlueprintMilestone[];
  deliverables: BlueprintDeliverable[];
  risks: BlueprintRisk[];
  recommendations: string[];
}

export interface BlueprintRecord {
  revision: string;
  generated_at: string;
  confirmed_scope: ScopeRequirement[];
  plan: BlueprintPlan;
}

export interface BlueprintStatus {
  project_id: string;
  revision: string;
  confirmation_state: ConfirmationState;
  blueprint_unlocked: boolean;
  state:
    | "locked"
    | "not_generated"
    | "generating"
    | "generated"
    | "stale";
  blocker_reasons: string[];
  blueprint: BlueprintRecord | null;
}
