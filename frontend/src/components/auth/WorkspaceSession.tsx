"use client";

import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { accountHeaders } from "@/lib/auth/browser";
import { sessionEvent, signInPath } from "@/lib/auth/paths";

const WorkspaceAccount = createContext("");

export function useWorkspaceAccount() {
  return useContext(WorkspaceAccount);
}

export default function WorkspaceSession({ account, children }: { account: string; children: ReactNode }) {
  const content = useRef<HTMLDivElement>(null);
  const retry = useRef<() => void>(() => {});
  const [unavailable, setUnavailable] = useState(false);

  useEffect(() => {
    const element = content.current;
    if (!element) return;
    let active: AbortController | undefined;
    let leaving = false;
    let disposed = false;

    function conceal() {
      if (!element) return;
      element.style.visibility = "hidden";
      element.inert = true;
    }

    function leave(reason: "expired" | "changed" | "signed-out") {
      leaving = true;
      active?.abort();
      conceal();
      const destination = reason === "signed-out" ? "/"
        : reason === "changed" ? "/projects" : signInPath(window.location.pathname, "expired");
      window.location.replace(destination);
    }

    async function verify() {
      if (leaving || disposed || document.visibilityState === "hidden") return;
      if (active && !active.signal.aborted) return;
      const controller = new AbortController();
      active = controller;
      conceal();
      try {
        const response = await fetch("/api/session", {
          headers: accountHeaders(), signal: controller.signal, cache: "no-store",
        });
        if (controller.signal.aborted || leaving || disposed) return;
        if (response.status === 401 || response.status === 409) {
          leave(response.status === 401 ? "expired" : "changed");
        } else if (response.status === 204 && element) {
          element.style.visibility = "";
          element.inert = false;
          setUnavailable(false);
        } else {
          setUnavailable(true);
        }
      } catch {
        if (!controller.signal.aborted && !disposed) setUnavailable(true);
      } finally {
        if (active === controller) active = undefined;
      }
    }

    function onHide() {
      active?.abort();
      conceal();
    }
    function onVisibility() {
      if (document.visibilityState === "hidden") onHide();
      else void verify();
    }
    function onFocus() {
      void verify();
    }
    function onRestore(event: PageTransitionEvent) {
      if (event.persisted) void verify();
    }
    function onInvalid(event: Event) {
      const reason = (event as CustomEvent).detail;
      if (reason === "changed" || reason === "expired" || reason === "signed-out") leave(reason);
    }

    const channel = typeof BroadcastChannel === "undefined" ? undefined : new BroadcastChannel(sessionEvent);
    if (channel) {
      channel.onmessage = () => { void verify(); };
      channel.postMessage("check");
    }
    retry.current = () => { void verify(); };
    window.addEventListener(sessionEvent, onInvalid);
    window.addEventListener("pagehide", onHide);
    window.addEventListener("pageshow", onRestore);
    window.addEventListener("focus", onFocus);
    document.addEventListener("visibilitychange", onVisibility);
    if (document.visibilityState === "hidden") conceal();
    return () => {
      disposed = true;
      active?.abort();
      channel?.close();
      window.removeEventListener(sessionEvent, onInvalid);
      window.removeEventListener("pagehide", onHide);
      window.removeEventListener("pageshow", onRestore);
      window.removeEventListener("focus", onFocus);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [account]);

  return (
    <>
      {unavailable && (
        <div className="container-main py-16" role="status">
          <p>BriefReady couldn’t verify your session. Your workspace is hidden until it reconnects.</p>
          <button className="mt-4 text-accent underline" type="button" onClick={() => retry.current()}>Try again</button>
        </div>
      )}
      <div data-workspace-account={account} ref={content}>
        <WorkspaceAccount.Provider value={account}>{children}</WorkspaceAccount.Provider>
      </div>
    </>
  );
}
