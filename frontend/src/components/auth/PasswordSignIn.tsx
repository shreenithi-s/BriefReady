"use client";

import { useEffect, useRef, useState } from "react";
import { ArrowUpRight } from "lucide-react";

export default function PasswordSignIn({ next, register = false }: { next: string; register?: boolean }) {
  const form = useRef<HTMLFormElement>(null);
  const [pending, setPending] = useState(false);

  useEffect(() => {
    function reset(event: PageTransitionEvent) {
      if (event.persisted) {
        form.current?.reset();
        setPending(false);
      }
    }
    window.addEventListener("pageshow", reset);
    return () => window.removeEventListener("pageshow", reset);
  }, []);

  const inputClass = "mt-2 w-full rounded-sm border border-border bg-background px-4 py-3 text-foreground focus:border-accent";
  return (
    <form
      ref={form}
      method="post"
      action={`/auth/${register ? "signup" : "password"}?${new URLSearchParams({ next })}`}
      onSubmit={() => setPending(true)}
      className="space-y-5"
    >
      <div>
        <label htmlFor="sign-in-email" className="text-sm font-medium">Email address</label>
        <input id="sign-in-email" name="email" type="email" autoComplete="username" maxLength={254} required className={inputClass} />
      </div>
      <div>
        <label htmlFor="sign-in-password" className="text-sm font-medium">Password</label>
        <input id="sign-in-password" name="password" type="password" autoComplete={register ? "new-password" : "current-password"}
          minLength={register ? 12 : undefined} maxLength={register ? 72 : 1024}
          aria-describedby={register ? "password-help" : undefined} required className={inputClass} />
        {register && <p id="password-help" className="mt-2 text-sm text-muted">Use at least 12 characters and a password unique to this demo.</p>}
      </div>
      <button
        type="submit"
        disabled={pending}
        className="flex w-full items-center justify-between gap-3 rounded-sm bg-accent px-5 py-4 text-left font-semibold text-background"
      >
        <span aria-live="polite">{register ? (pending ? "Creating account…" : "Create account") : (pending ? "Signing in…" : "Sign in")}</span>
        <ArrowUpRight size={19} aria-hidden="true" />
      </button>
    </form>
  );
}
