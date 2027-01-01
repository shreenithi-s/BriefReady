import { apiRequest } from "./api";
import type {
  ClarificationForm,
  ResponseSubmission,
  SubmissionResult,
  ResponseHistory,
  ReanalysisResult,
} from "@/types/clarification";

function projectPath(id: string) {
  return `/api/projects/${encodeURIComponent(id)}`;
}

export const clarificationApi = {
  form: (id: string, signal?: AbortSignal) =>
    apiRequest<ClarificationForm>(
      `${projectPath(id)}/clarifications`,
      { signal },
    ),

  history: (id: string, signal?: AbortSignal) =>
    apiRequest<ResponseHistory>(
      `${projectPath(id)}/responses`,
      { signal },
    ),

  submit: (id: string, data: ResponseSubmission) =>
    apiRequest<SubmissionResult>(
      `${projectPath(id)}/responses`,
      {
        method: "POST",
        body: JSON.stringify(data),
      },
    ),

  reanalyze: (id: string) =>
    apiRequest<ReanalysisResult>(
      `${projectPath(id)}/reanalyze`,
      { method: "POST" },
    ),
};
