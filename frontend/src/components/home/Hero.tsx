"use client";

import Link from "next/link";
import { motion, useReducedMotion } from "motion/react";
import { ArrowUpRight, ArrowDown } from "lucide-react";
import WorkflowMotion from "./WorkflowMotion";

export default function Hero() {
  const reducedMotion = useReducedMotion();

  return (
    <section className="container-main grid items-center gap-12 py-16 lg:grid-cols-[1.05fr_1fr] lg:py-24">
      <motion.div
        initial={reducedMotion ? false : { opacity: 0, y: 18 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: reducedMotion ? 0 : 0.65 }}
      >
        <p className="eyebrow flex items-center gap-3">
          <span className="h-1.5 w-1.5 bg-accent" />
          Built for better beginnings
        </p>

        <h1 className="mt-7 text-[clamp(3.3rem,7vw,6.5rem)] font-medium leading-[0.99] tracking-[-0.065em]">
          Great work
          <br />
          starts with
          <br />
          <span className="editorial text-accent">clarity.</span>
        </h1>

        <p className="mt-7 max-w-lg text-base leading-8 text-muted sm:text-lg">
          Turn scattered client requests into clear requirements,
          confident decisions and actionable project blueprints.
        </p>

        <div className="mt-8 flex flex-wrap items-center gap-6">
          <Link
            href="/sign-in"
            prefetch={false}
            className="inline-flex items-center gap-3 rounded-sm bg-accent px-6 py-4 text-sm font-semibold text-background transition-colors hover:bg-[#dce8bf]"
          >
            Get started <ArrowUpRight size={18} />
          </Link>

          <Link
            href="#process"
            className="inline-flex items-center gap-2 text-sm text-muted hover:text-foreground"
          >
            Explore process <ArrowDown size={16} />
          </Link>
        </div>

        <p className="mt-7 text-xs text-muted">
          For freelancers, agencies and project teams.
        </p>
      </motion.div>

      <WorkflowMotion />
    </section>
  );
}
