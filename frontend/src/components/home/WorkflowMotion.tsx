"use client";

import { useEffect, useState } from "react";
import {
  AnimatePresence,
  motion,
  useReducedMotion,
} from "motion/react";
import {
  Check,
  Pause,
  Play,
  FileText,
  MessageSquare,
  ListChecks,
} from "lucide-react";

const stages = [
  "Incoming request",
  "Clarification",
  "Confirmed brief",
];

export default function WorkflowMotion() {
  const [stage, setStage] = useState(0);
  const [paused, setPaused] = useState(false);
  const reducedMotion = useReducedMotion();

  useEffect(() => {
    if (paused || reducedMotion) return;

    const timer = window.setInterval(() => {
      setStage((current) => (current + 1) % stages.length);
    }, 4200);

    return () => window.clearInterval(timer);
  }, [paused, reducedMotion]);

  return (
    <div className="technical-grid relative flex min-h-[410px] flex-col overflow-hidden border border-border p-5 sm:p-8">
      <div className="flex items-center justify-between gap-4">
        <span className="font-mono text-[10px] tracking-widest text-muted">
          FIG 01 / REQUEST TO ROADMAP
        </span>
        {!reducedMotion && (
          <button
            type="button"
            aria-label={paused ? "Play animation" : "Pause animation"}
            onClick={() => setPaused(!paused)}
            className="border border-border p-2 text-accent"
          >
            {paused ? <Play size={14} /> : <Pause size={14} />}
          </button>
        )}
      </div>

      <div className="flex flex-1 items-center justify-center py-6">
        <AnimatePresence mode="wait">
          <motion.div
            key={stage}
            initial={reducedMotion ? false : { opacity: 0, y: 14 }}
            animate={{ opacity: 1, y: 0 }}
            exit={reducedMotion ? { opacity: 1 } : { opacity: 0, y: -12 }}
            transition={{ duration: reducedMotion ? 0 : 0.35 }}
            className="w-full max-w-sm border border-[#59634b] bg-surface p-6 shadow-xl"
          >
            {stage === 0 && (
              <>
                <FileText className="mb-4 text-accent" size={24} />
                <p className="eyebrow">01 / Client message</p>
                <p className="editorial mt-5 text-2xl leading-relaxed">
                  &quot;We need a{" "}
                  <span className="border-b border-dashed border-[#d9aa75] text-[#d9aa75]">
                    modern website
                  </span>{" "}
                  with a few pages. Can you finish it quickly?&quot;
                </p>
                <p className="mt-5 text-xs text-muted">
                  Scope, content and timeline are unclear.
                </p>
              </>
            )}

            {stage === 1 && (
              <>
                <MessageSquare className="mb-4 text-accent" size={24} />
                <p className="eyebrow">02 / Client clarification</p>
                <div className="mt-5 space-y-3 text-sm">
                  {[
                    ["How many pages?", "Five pages"],
                    ["Who provides content?", "Client"],
                    ["What is the deadline?", "Four weeks"],
                  ].map(([question, answer]) => (
                    <div key={question} className="border-b border-border pb-3">
                      <p className="text-muted">{question}</p>
                      <p className="mt-1 text-accent">{answer}</p>
                    </div>
                  ))}
                </div>
              </>
            )}

            {stage === 2 && (
              <>
                <ListChecks className="mb-4 text-accent" size={24} />
                <p className="eyebrow">03 / Client-confirmed brief</p>
                <h3 className="mt-4 text-xl font-semibold">
                  Website redesign
                </h3>
                <div className="mt-4 space-y-3 text-sm">
                  {[
                    "Five-page website",
                    "Client-provided content",
                    "Four-week delivery timeline",
                  ].map((item) => (
                    <div
                      key={item}
                      className="flex items-center justify-between gap-3 border-b border-border pb-3"
                    >
                      <span>{item}</span>
                      <Check size={16} className="shrink-0 text-accent" />
                    </div>
                  ))}
                </div>
                <div className="mt-5 border border-[#59634b] p-3 text-xs text-accent">
                  Example: scope reviewed and explicitly confirmed.
                </div>
              </>
            )}
          </motion.div>
        </AnimatePresence>
      </div>

      <div className="grid grid-cols-3 gap-2">
        {stages.map((label, index) => (
          <button
            key={label}
            type="button"
            aria-pressed={stage === index}
            onClick={() => {
              setPaused(true);
              setStage(index);
            }}
            className="text-left"
          >
            <div
              className={`mb-2 h-0.5 ${
                stage === index ? "bg-accent" : "bg-border"
              }`}
            />
            <span className="text-[10px] text-muted">{label}</span>
          </button>
        ))}
      </div>

      <p className="mt-4 text-right font-mono text-[9px] text-muted">
        ILLUSTRATIVE WORKFLOW
      </p>
    </div>
  );
}
