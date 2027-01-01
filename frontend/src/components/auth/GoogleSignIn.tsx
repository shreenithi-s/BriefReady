"use client";

import { useEffect, useState } from "react";
import { ArrowUpRight } from "lucide-react";

export default function GoogleSignIn({ next }: { next: string }) {
  const [pending, setPending] = useState(false);
  useEffect(() => {
    function reset(event: PageTransitionEvent) {
      if (event.persisted) setPending(false);
    }
    window.addEventListener("pageshow", reset);
    return () => window.removeEventListener("pageshow", reset);
  }, []);
  return (
    <form
      method="post"
      action={`/auth/google?${new URLSearchParams({ next })}`}
      onSubmit={() => setPending(true)}
    >
      <button
        type="submit"
        disabled={pending}
        className="flex w-full items-center justify-between gap-3 rounded-sm bg-accent px-5 py-4 text-left font-semibold text-background"
      >
        {pending ? "Opening Google…" : "Continue with Google"}
        <ArrowUpRight size={19} aria-hidden="true" />
      </button>
    </form>
  );
}
