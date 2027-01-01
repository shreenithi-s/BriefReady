"use client";

import { useState } from "react";
import Link from "next/link";
import { ArrowUpRight, Menu, X } from "lucide-react";
import Logo from "@/components/ui/Logo";
import SignOut from "@/components/auth/SignOut";

export default function Navbar({ workspace = false }: { workspace?: boolean }) {
  const [open, setOpen] = useState(false);

  return (
    <header className="sticky top-0 z-50 border-b border-border bg-background">
      <nav
        aria-label="Main navigation"
        className="container-main flex h-20 items-center justify-between"
      >
        <Logo />

        <div className="hidden items-center gap-8 text-sm text-muted md:flex">
          <Link href="/#process" className="hover:text-foreground">
            How it works
          </Link>
          <Link href="/#features" className="hover:text-foreground">
            Features
          </Link>
          {workspace && <Link href="/projects" prefetch={false} className="hover:text-foreground">Workspace</Link>}
          {workspace ? <SignOut /> : <Link href="/sign-in" className="hover:text-foreground">Sign in</Link>}
        </div>

        <Link
          href={workspace ? "/projects/new" : "/sign-in"}
          prefetch={false}
          className="hidden items-center gap-2 rounded-sm bg-accent px-5 py-3 text-sm font-semibold text-background md:flex"
        >
          {workspace ? "New project" : "Get started"} <ArrowUpRight size={16} />
        </Link>

        <button
          type="button"
          className="p-2 md:hidden"
          aria-label={open ? "Close navigation" : "Open navigation"}
          aria-expanded={open}
          aria-controls="mobile-navigation"
          onClick={() => setOpen(!open)}
        >
          {open ? <X /> : <Menu />}
        </button>
      </nav>

      {open && (
        <div
          id="mobile-navigation"
          className="container-main flex flex-col gap-5 border-t border-border py-6 md:hidden"
        >
          <Link href="/#process" onClick={() => setOpen(false)}>
            How it works
          </Link>
          <Link href="/#features" onClick={() => setOpen(false)}>
            Features
          </Link>
          {workspace && <Link href="/projects" prefetch={false} onClick={() => setOpen(false)}>Previous projects</Link>}
          <Link
            href={workspace ? "/projects/new" : "/sign-in"}
            prefetch={false}
            onClick={() => setOpen(false)}
            className="text-accent"
          >
            {workspace ? "New project" : "Get started"}
          </Link>
          {workspace ? <SignOut /> : <Link href="/sign-in" onClick={() => setOpen(false)}>Sign in</Link>}
        </div>
      )}
    </header>
  );
}
