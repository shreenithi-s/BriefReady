import { apiRequest, apiResponse, ApiError } from "./api";
import type { BriefNarrative, BriefRead } from "@/types/brief";

function briefPath(id: string) {
  return `/api/projects/${encodeURIComponent(id)}/brief`;
}

export const briefApi = {
  get: (id: string, signal: AbortSignal) =>
    apiRequest<BriefRead>(briefPath(id), { signal }),

  generate: (
    id: string,
    sourceRevision: string,
    editRevision: string | null,
    acknowledge: boolean,
    signal: AbortSignal,
  ) => apiRequest<BriefRead>(briefPath(id), {
    method: "POST",
    signal,
    body: JSON.stringify({
      expected_source_revision: sourceRevision,
      expected_edit_revision: editRevision,
      acknowledge_regeneration: acknowledge,
    }),
  }),

  save: (
    id: string,
    sourceRevision: string,
    editRevision: string,
    narrative: Partial<BriefNarrative>,
    signal: AbortSignal,
  ) => apiRequest<BriefRead>(briefPath(id), {
    method: "PATCH",
    signal,
    body: JSON.stringify({
      expected_source_revision: sourceRevision,
      expected_edit_revision: editRevision,
      narrative,
    }),
  }),

  download: async (id: string, sourceRevision: string, editRevision: string, signal: AbortSignal) => {
    const query = new URLSearchParams({
      expected_source_revision: sourceRevision,
      expected_edit_revision: editRevision,
    });
    const response = await apiResponse(`${briefPath(id)}/pdf?${query}`, { signal });
    const mediaType = response.headers.get("Content-Type")?.split(";")[0].trim().toLowerCase();
    if (mediaType !== "application/pdf") {
      throw new ApiError("The server did not return a PDF. Try downloading again.", 502);
    }
    const disposition = response.headers.get("Content-Disposition") ?? "";
    const filename = /^attachment;\s*filename="(briefready-[a-z0-9-]{1,72}\.pdf)"$/i.exec(disposition)?.[1]
      ?? "briefready-project.pdf";
    const blob = await response.blob();
    if (blob.size === 0) throw new ApiError("The server returned an empty PDF. Try downloading again.", 502);
    return { blob, filename };
  },
};
