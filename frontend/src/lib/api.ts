import type { Project, ProjectCreate } from "@/types/project";
import { accountHeaders, notifyInvalidSession } from "./auth/browser";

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
  if (path !== "/api/projects" && !path.startsWith("/api/projects/")) {
    throw new ApiError("Unknown project API path.", 404);
  }
  const headers = accountHeaders(options.headers);
  headers.delete("Authorization");

  if (options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  let response: Response;

  try {
    response = await fetch(path, {
      ...options,
      headers,
      cache: "no-store",
      credentials: "same-origin",
      redirect: "error",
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
    if (response.status === 429) {
      const seconds = Number(response.headers.get("Retry-After"));
      const unit = seconds >= 3600 ? "hour" : seconds >= 60 ? "minute" : "second";
      const duration = Math.ceil(seconds / (unit === "hour" ? 3600 : unit === "minute" ? 60 : 1));
      const wait = new Intl.NumberFormat("en", { style: "unit", unit, unitDisplay: "long" }).format(duration);
      throw new ApiError(
        Number.isSafeInteger(seconds) && seconds > 0
          ? `AI usage is temporarily limited. Try again in ${wait}.`
          : "AI usage is temporarily limited. Try again shortly.",
        429,
        "rate_limited",
      );
    }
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

    if (response.status === 401) notifyInvalidSession("expired");
    if (code === "account_changed") notifyInvalidSession("changed");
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
