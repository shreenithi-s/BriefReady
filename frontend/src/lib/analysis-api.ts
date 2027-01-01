import { apiRequest } from "./api";
import type { Project } from "@/types/project";
import type { UncertaintyRadar } from "@/types/radar";

export const analysisApi = {
  analyze: (id: string) =>
    apiRequest<Project>(
      `/api/projects/${encodeURIComponent(id)}/analyze`,
      { method: "POST" },
    ),

  radar: (id: string, signal?: AbortSignal) =>
    apiRequest<UncertaintyRadar>(
      `/api/projects/${encodeURIComponent(id)}/radar`,
      { signal },
    ),
};
