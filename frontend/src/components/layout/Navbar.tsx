"use client";

import { useState } from "react";
import Link from "next/link";
import { ArrowUpRight, Menu, X } from "lucide-react";
import Logo from "@/components/ui/Logo";

export default function Navbar() {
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
          <Link href="/projects" className="hover:text-foreground">
            Workspace
          </Link>
        </div>

        <Link
          href="/projects/new"
          className="hidden items-center gap-2 rounded-sm bg-accent px-5 py-3 text-sm font-semibold text-background md:flex"
        >
          Start a project <ArrowUpRight size={16} />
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
          <Link href="/projects" onClick={() => setOpen(false)}>
            Workspace
          </Link>
          <Link
            href="/projects/new"
            onClick={() => setOpen(false)}
            className="text-accent"
          >
            Start a project
          </Link>
        </div>
      )}
    </header>
  );
}
