import type {
  Requirement,
  RequirementStatus,
} from "./project";

export interface RadarCounts {
  total: number;
  confirmed: number;
  unclear: number;
  missing: number;
  conflicting: number;
  not_applicable: number;
  blocking: number;
  unresolved_optional: number;
  undetermined: number;
}

export interface UncertaintyRadar {
  project_id: string;
  project_type: string;
  domain: string;
  counts: RadarCounts;
  groups: Record<RequirementStatus, Requirement[]>;
  blocking_requirements: Requirement[];
  optional_unresolved: Requirement[];
  undetermined_requirements: Requirement[];
  not_applicable_requirements: Requirement[];
  domain_uncertainties: string[];
  has_unresolved_decisions: boolean;
  has_blockers: boolean;
}
