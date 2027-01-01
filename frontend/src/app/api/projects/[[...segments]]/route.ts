import { NextRequest, NextResponse } from "next/server";
import { projectIdPattern } from "@/lib/auth/paths";
import { boundedBody, positiveLimit, requestTooLarge } from "@/lib/request-protection";
import {
  matchingAccount, privateError, requestAuth, sameOriginWrite, verifySession,
} from "@/lib/auth/server";

const operations: ReadonlyMap<string, readonly string[]> = new Map([
  ["collection", ["GET", "POST"]],
  ["", ["GET"]],
  ["analyze", ["POST"]],
  ["radar", ["GET"]],
  ["readiness", ["GET"]],
  ["clarifications", ["GET"]],
  ["responses", ["GET", "POST"]],
  ["reanalyze", ["POST"]],
  ["confirmation", ["GET", "POST"]],
  ["blueprint", ["GET", "POST"]],
  ["brief", ["GET", "POST", "PATCH"]],
  ["brief/pdf", ["GET"]],
]);

function backendOrigin() {
  try {
    const url = new URL(process.env.BRIEFREADY_API_BASE_URL
      ?? (process.env.NODE_ENV === "development" ? "http://127.0.0.1:8000" : ""));
    const local = process.env.NODE_ENV === "development" && ["127.0.0.1", "localhost"].includes(url.hostname);
    if (url.href !== `${url.origin}/` || (url.protocol !== "https:" && !(local && url.protocol === "http:"))) {
      return null;
    }
    return url.origin;
  } catch {
    return null;
  }
}

async function forward(
  request: NextRequest,
  context: { params: Promise<{ segments?: string[] }> },
) {
  const { segments = [] } = await context.params;
  const [projectId, ...suffix] = segments;
  const resource = projectId === undefined ? "collection" : suffix.join("/");
  if ((projectId !== undefined && (resource === "collection" || projectId.length !== 36 || !projectIdPattern.test(projectId)))
    || suffix.some((part) => part.includes("/")) || !operations.get(resource)?.includes(request.method)) {
    return privateError(404, "unknown_operation", "Project operation not found.");
  }
  const write = request.method !== "GET";
  if (write && !sameOriginWrite(request)) {
    return privateError(403, "invalid_origin", "This request must come from BriefReady.");
  }

  const auth = requestAuth(request);
  const result = await verifySession(auth.client);
  if (result.status === "unavailable") {
    return auth.finish(privateError(503, "session_unavailable", "Sign-in is temporarily unavailable."));
  }
  if (result.status !== "valid") {
    return auth.finish(privateError(401, "session_expired", "Sign in again to continue."));
  }
  if (!matchingAccount(request, result.session)) {
    return auth.finish(privateError(409, "account_changed", "The active account changed."));
  }
  const origin = backendOrigin();
  if (!origin) return auth.finish(privateError(503, "backend_unavailable", "The workspace is temporarily unavailable."));

  const target = new URL(["/api/projects", ...segments].join("/"), origin);
  if (resource === "brief/pdf") {
    for (const key of ["expected_source_revision", "expected_edit_revision"]) {
      for (const value of request.nextUrl.searchParams.getAll(key)) target.searchParams.append(key, value);
    }
  }
  const headers = new Headers({ Authorization: `Bearer ${result.session.accessToken}` });
  try {
    const body = write && request.body
      ? await boundedBody(request, positiveLimit(process.env.BRIEFREADY_PROJECT_BODY_BYTES, 262144, 2097152))
      : undefined;
    if (body === null) return auth.finish(requestTooLarge());
    if (body?.byteLength) {
      if (request.headers.get("content-type")?.split(";")[0].trim().toLowerCase() !== "application/json") {
        return auth.finish(privateError(415, "invalid_content_type", "Send project data as JSON."));
      }
      headers.set("Content-Type", "application/json");
    }
    const upstream = await fetch(target, {
      method: request.method,
      headers,
      body: body?.byteLength ? body : undefined,
      signal: request.signal,
      cache: "no-store",
      redirect: "error",
    });
    const responseHeaders = new Headers();
    for (const name of ["Content-Type", "Content-Disposition", "Retry-After"]) {
      const value = upstream.headers.get(name);
      if (value) responseHeaders.set(name, value);
    }
    responseHeaders.set("X-Content-Type-Options", "nosniff");
    return auth.finish(new NextResponse(upstream.body, { status: upstream.status, headers: responseHeaders }));
  } catch {
    return auth.finish(privateError(502, "backend_unavailable", "Could not reach BriefReady. Check the workspace and try again."));
  }
}

export { forward as GET, forward as POST, forward as PATCH };
