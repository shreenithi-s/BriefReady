import { apiRequest } from "./api";
import type { BlueprintStatus } from "@/types/blueprint";

function blueprintPath(id: string) {
  return `/api/projects/${encodeURIComponent(id)}/blueprint`;
}

export const blueprintApi = {
  get: (id: string, signal?: AbortSignal) =>
    apiRequest<BlueprintStatus>(
      blueprintPath(id),
      { signal },
    ),

  generate: (id: string, revision: string) =>
    apiRequest<BlueprintStatus>(
      blueprintPath(id),
      {
        method: "POST",
        body: JSON.stringify({ revision }),
      },
    ),
};
