export type RequirementStatus =
  | "confirmed"
  | "unclear"
  | "missing"
  | "conflicting";

export type Applicability =
  | "required"
  | "optional"
  | "not_applicable"
  | "undetermined";

export interface Requirement {
  id: string;
  category: string;
  name: string;
  description: string;
  status: RequirementStatus;
  applicability: Applicability;
  source: "client_request" | "knowledge_base" | "ai_discovery";
  importance: "high" | "medium" | "low";
  evidence: string[];
  clarification_question: string | null;
}

export interface ProjectAnalysis {
  project_type: string;
  domain: string;
  summary: string;
  domain_uncertainties: string[];
  requirements: Requirement[];
  deliverables: string[];
  clarification_groups: string[][];
  requirement_aliases: Record<string, string>;
}

export interface Project {
  id: string;
  title: string;
  original_request: string;
  status: string;
  analysis: ProjectAnalysis | null;
  readiness_score: number | null;
  blueprint: null;
  brief: string | null;
  created_at: string;
  updated_at: string;
}

export interface ProjectCreate {
  title: string;
  original_request: string;
}
