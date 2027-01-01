"use client";

import { motion, useReducedMotion } from "motion/react";

export default function ReadinessGauge({
  score,
}: {
  score: number | null;
}) {
  const reduceMotion = useReducedMotion();
  const value = score === null
    ? 0
    : Math.max(0, Math.min(100, score));

  return (
    <div
      className="relative mx-auto h-48 w-48 shrink-0"
      role="img"
      aria-label={
        score === null
          ? "Readiness score unavailable"
          : `Readiness score ${score} percent`
      }
    >
      <svg
        viewBox="0 0 120 120"
        className="h-full w-full -rotate-90"
        aria-hidden="true"
      >
        <circle
          cx="60"
          cy="60"
          r="50"
          fill="none"
          stroke="var(--border)"
          strokeWidth="6"
        />

        <motion.circle
          cx="60"
          cy="60"
          r="50"
          fill="none"
          stroke="var(--accent)"
          strokeWidth="6"
          strokeLinecap="round"
          initial={reduceMotion ? false : { pathLength: 0 }}
          animate={{ pathLength: value / 100 }}
          transition={{
            duration: reduceMotion ? 0 : 0.9,
            ease: "easeOut",
          }}
        />
      </svg>

      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="text-4xl font-medium text-accent">
          {score === null ? "N/A" : `${score}%`}
        </span>

        <span className="mt-2 font-mono text-[10px] uppercase tracking-widest text-muted">
          Readiness
        </span>
      </div>
    </div>
  );
}
