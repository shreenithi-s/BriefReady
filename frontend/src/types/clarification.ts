export type InputType =
  | "text"
  | "long_text"
  | "number"
  | "date"
  | "yes_no"
  | "single_choice"
  | "multiple_choice";

export type AnswerValue =
  | string
  | number
  | boolean
  | string[]
  | null;

export interface ClarificationQuestion {
  id: string;
  requirement_ids: string[];
  category: string;
  text: string;
  reason: string;
  priority: "high" | "medium" | "low";
  blocking: boolean;
  input_type: InputType;
  options: string[];
  allow_other: boolean;
}

export interface ClarificationForm {
  project_id: string;
  revision: string;
  questions: ClarificationQuestion[];
}

export interface ClarificationAnswer {
  question_id: string;
  value: AnswerValue;
  skipped: boolean;
  not_applicable: boolean;
  correction_of: string | null;
}

export interface ResponseSubmission {
  idempotency_key: string;
  form_revision: string;
  answers: ClarificationAnswer[];
}

export interface SubmissionResult {
  response_id: string;
  round_number: number;
  processing_state: string;
  duplicate: boolean;
  analysis_updated: boolean;
  detail: string;
}

export interface StoredAnswer extends ClarificationAnswer {
  requirement_ids: string[];
  question_snapshot: unknown;
}

export interface ResponseRecord {
  id: string;
  round_number: number;
  created_at: string;
  answers: {
    processing_state: string;
    answers: StoredAnswer[];
  };
}

export interface ResponseHistory {
  project_id: string;
  responses: ResponseRecord[];
}

export interface ReanalysisResult {
  project_id: string;
  processing_state: string;
}
