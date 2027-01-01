import { sessionEvent, workspaceHeader } from "./paths";

export function workspaceAccount() {
  return document.querySelector<HTMLElement>("[data-workspace-account]")?.dataset.workspaceAccount;
}

export function accountHeaders(headers?: HeadersInit) {
  const result = new Headers(headers);
  const account = workspaceAccount();
  if (account) result.set(workspaceHeader, account);
  return result;
}

export function notifyInvalidSession(reason: "expired" | "changed" | "signed-out") {
  window.dispatchEvent(new CustomEvent(sessionEvent, { detail: reason }));
}

export function announceSessionChange() {
  if (typeof BroadcastChannel === "undefined") return;
  const channel = new BroadcastChannel(sessionEvent);
  channel.postMessage("check");
  channel.close();
}
