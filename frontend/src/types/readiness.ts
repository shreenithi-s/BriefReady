import type { Requirement } from "./project";

export interface WeightedScore {
  score: number | null;
  earned_weight: number;
  possible_weight: number;
  scored_requirements: number;
  confirmed_required: number;
  unresolved_required: number;
  undetermined: number;
}

export interface CategoryReadiness extends WeightedScore {
  category: string;
  optional_count: number;
  unresolved_optional: number;
  not_applicable_count: number;
}

export interface ProjectReadiness extends WeightedScore {
  project_id: string;
  project_type: string;
  domain: string;
  scoring_version: string;
  importance_weights: Record<string, number>;
  total_requirements: number;
  canonical_alias_count: number;
  categories: CategoryReadiness[];
  blocking_requirements: Requirement[];
  optional_unresolved: Requirement[];
  domain_uncertainties: string[];
  pending_response_ids: string[];
  not_applicable_count: number;
  has_blockers: boolean;
  analysis_current: boolean;
  eligible_for_final_confirmation: boolean;
  blueprint_unlocked: boolean;
  blocker_reasons: string[];
}
