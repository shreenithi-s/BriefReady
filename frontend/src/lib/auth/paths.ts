const PROJECT_ID = "[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}";
export const projectIdPattern = new RegExp(`^${PROJECT_ID}$`, "i");
const workspacePath = new RegExp(`^/projects(?:/(?:new|${PROJECT_ID}))?$`, "i");

export function returnPath(value: unknown): string {
  return typeof value === "string" && workspacePath.test(value) && !/\s/.test(value)
    ? value
    : "/projects";
}

export function signInPath(next: string, reason?: "expired" | "callback" | "unavailable" | "invalid") {
  const query = new URLSearchParams({ next: returnPath(next) });
  if (reason) query.set("reason", reason);
  return `/sign-in?${query}`;
}

export function signUpPath(next: string, failed = false) {
  const query = new URLSearchParams({ next: returnPath(next), mode: "register" });
  if (failed) query.set("reason", "registration");
  return `/sign-in?${query}`;
}

export const workspaceHeader = "x-briefready-account";
export const sessionEvent = "briefready-session";
