import type { Project, ProjectCreate } from "@/types/project";

const API_BASE = (
  process.env.NEXT_PUBLIC_API_BASE_URL ||
  "http://127.0.0.1:8000"
).replace(/\/+$/, "");

export class ApiError extends Error {
  constructor(
    message: string,
    public readonly status: number,
    public readonly code?: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export async function apiResponse(
  path: string,
  options: RequestInit = {},
): Promise<Response> {
  const headers = new Headers(options.headers);

  if (options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  let response: Response;

  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers,
      cache: "no-store",
    });
  } catch (error) {
    if (error instanceof Error && error.name === "AbortError") {
      throw error;
    }

    throw new ApiError(
      "Cannot connect to BriefReady. Check that the backend is running.",
      0,
    );
  }

  if (!response.ok) {
    let message = `Request failed (${response.status}).`;
    let code: string | undefined;

    try {
      const body = await response.json();

      if (typeof body.detail === "string") {
        message = body.detail;
      } else if (Array.isArray(body.detail)) {
        message = body.detail
          .map((item: { msg?: string }) => item.msg || "Invalid input")
          .join("; ");
      } else if (body.detail && typeof body.detail === "object") {
        if (typeof body.detail.message === "string") message = body.detail.message;
        if (typeof body.detail.code === "string") code = body.detail.code;
      }
    } catch {
      // Keep the fallback error message.
    }

    throw new ApiError(message, response.status, code);
  }

  return response;
}

export async function apiRequest<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await apiResponse(path, options);
  return (await response.json()) as T;
}

export const projectsApi = {
  list: (signal?: AbortSignal) =>
    apiRequest<Project[]>("/api/projects", { signal }),

  get: (id: string, signal?: AbortSignal) =>
    apiRequest<Project>(
      `/api/projects/${encodeURIComponent(id)}`,
      { signal },
    ),

  create: (data: ProjectCreate) =>
    apiRequest<Project>("/api/projects", {
      method: "POST",
      body: JSON.stringify(data),
    }),
};
