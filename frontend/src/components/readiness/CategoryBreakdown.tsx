"use client";

import { motion, useReducedMotion } from "motion/react";
import type { CategoryReadiness } from "@/types/readiness";

export default function CategoryBreakdown({
  categories,
}: {
  categories: CategoryReadiness[];
}) {
  const reduceMotion = useReducedMotion();

  return (
    <section className="border border-border bg-surface p-6">
      <h3 className="text-xl font-medium">
        Readiness by category
      </h3>

      <div className="mt-6 space-y-6">
        {categories.map((category) => {
          const score = category.score;

          return (
            <div key={category.category}>
              <div className="flex flex-wrap justify-between gap-2 text-sm">
                <span>{category.category}</span>
                <span className="text-accent">
                  {score === null ? "N/A" : `${score}%`}
                </span>
              </div>

              <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-border">
                <motion.div
                  className="h-full rounded-full bg-accent"
                  initial={reduceMotion ? false : { width: 0 }}
                  animate={{
                    width: `${Math.max(0, Math.min(100, score ?? 0))}%`,
                  }}
                  transition={{
                    duration: reduceMotion ? 0 : 0.7,
                  }}
                />
              </div>

              <p className="mt-2 text-xs leading-6 text-muted">
                {category.earned_weight} / {category.possible_weight}
                {" weighted points | "}
                {category.unresolved_required} unresolved required
                {" | "}
                {category.undetermined} undetermined
              </p>
            </div>
          );
        })}

        {categories.length === 0 && (
          <p className="text-sm text-muted">
            No category scores available.
          </p>
        )}
      </div>
    </section>
  );
}
