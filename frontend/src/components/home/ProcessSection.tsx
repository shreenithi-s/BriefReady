"use client";

import { motion, useReducedMotion } from "motion/react";
import {
  FileSearch,
  MessageSquare,
  ClipboardCheck,
  ListTree,
} from "lucide-react";

const steps = [
  {
    title: "Understand the request.",
    description:
      "Identify confirmed requirements, ambiguous wording, missing information and conflicting decisions.",
    icon: FileSearch,
  },
  {
    title: "Ask the right questions.",
    description:
      "Generate project-specific clarification forms and refine the analysis with client responses.",
    icon: MessageSquare,
  },
  {
    title: "Confirm the scope.",
    description:
      "Review weighted readiness, resolve blockers and obtain explicit client confirmation.",
    icon: ClipboardCheck,
  },
  {
    title: "Execute with direction.",
    description:
      "Generate a structured execution blueprint with tasks, milestones and acceptance criteria.",
    icon: ListTree,
  },
];

export default function ProcessSection() {
  const reducedMotion = useReducedMotion();

  return (
    <section id="process" className="container-main py-20">
      <p className="eyebrow">The BriefReady method</p>
      <h2 className="mt-4 max-w-3xl text-4xl font-medium tracking-tight sm:text-5xl">
        Less uncertainty.
        <br />
        <span className="editorial text-accent">
          Better outcomes.
        </span>
      </h2>

      <div className="mt-10 grid border-l border-t border-border sm:grid-cols-2 lg:grid-cols-4">
        {steps.map((step, index) => (
          <motion.article
            key={step.title}
            initial={reducedMotion ? false : { opacity: 0, y: 15 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true }}
            transition={{
              duration: reducedMotion ? 0 : 0.4,
              delay: reducedMotion ? 0 : index * 0.08,
            }}
            className="border-b border-r border-border p-7 transition-colors hover:bg-surface"
          >
            <p className="eyebrow">0{index + 1}</p>
            <step.icon
              size={38}
              strokeWidth={1.3}
              className="my-8 text-accent"
            />
            <h3 className="text-lg font-medium">{step.title}</h3>
            <p className="mt-4 text-sm leading-7 text-muted">
              {step.description}
            </p>
          </motion.article>
        ))}
      </div>
    </section>
  );
}
