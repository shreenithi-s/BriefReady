"use client";

import { useState } from "react";
import { accountHeaders, announceSessionChange, notifyInvalidSession } from "@/lib/auth/browser";

export default function SignOut() {
  const [pending, setPending] = useState(false);
  const [failed, setFailed] = useState(false);

  async function logout() {
    setPending(true);
    setFailed(false);
    try {
      const response = await fetch("/auth/logout", {
        method: "POST", headers: accountHeaders(), cache: "no-store", redirect: "error",
      });
      if (response.status === 409) {
        notifyInvalidSession("changed");
        return;
      }
      if (response.status !== 204) throw new Error("Sign-out failed");
      announceSessionChange();
      notifyInvalidSession("signed-out");
    } catch {
      setPending(false);
      setFailed(true);
    }
  }

  return (
    <div>
      <button type="button" onClick={logout} disabled={pending} className="text-left text-accent hover:underline">
        {pending ? "Signing out…" : "Sign out"}
      </button>
      {failed && <p className="mt-2 text-sm text-[var(--danger)]" role="alert">Couldn’t sign out. Try again.</p>}
    </div>
  );
}
