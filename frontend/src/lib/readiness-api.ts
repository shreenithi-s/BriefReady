import { apiRequest } from "./api";
import type { ProjectReadiness } from "@/types/readiness";
import type {
  ConfirmationRequest,
  ConfirmationStatus,
} from "@/types/confirmation";

function projectPath(id: string) {
  return `/api/projects/${encodeURIComponent(id)}`;
}

export const readinessApi = {
  get: (id: string, signal?: AbortSignal) =>
    apiRequest<ProjectReadiness>(
      `${projectPath(id)}/readiness`,
      { signal },
    ),

  confirmation: (id: string, signal?: AbortSignal) =>
    apiRequest<ConfirmationStatus>(
      `${projectPath(id)}/confirmation`,
      { signal },
    ),

  confirm: (id: string, data: ConfirmationRequest) =>
    apiRequest<ConfirmationStatus>(
      `${projectPath(id)}/confirmation`,
      {
        method: "POST",
        body: JSON.stringify(data),
      },
    ),
};
