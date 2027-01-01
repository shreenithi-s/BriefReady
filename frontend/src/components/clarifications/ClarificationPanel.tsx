"use client";

import { useEffect, useRef, useState } from "react";
import { LoaderCircle, ArrowRight, RefreshCw } from "lucide-react";
import type {
  ClarificationAnswer,
  ClarificationForm,
  ResponseRecord,
  ResponseSubmission,
} from "@/types/clarification";
import { clarificationApi } from "@/lib/clarification-api";
import { ApiError } from "@/lib/api";
import {
  emptyAnswer,
  hasAnswer,
  normalizeAnswer,
} from "@/lib/clarification-validation";
import Button from "@/components/ui/Button";
import QuestionCard from "./QuestionCard";
import ResponseHistory from "./ResponseHistory";

export default function ClarificationPanel({
  projectId,
  onUpdated,
}: {
  projectId: string;
  onUpdated: () => void;
}) {
  const [form, setForm] = useState<ClarificationForm | null>(null);
  const [history, setHistory] = useState<ResponseRecord[]>([]);
  const [answers, setAnswers] = useState<Record<string, ClarificationAnswer>>({});
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [stale, setStale] = useState(false);
  const lock = useRef(false);
  const pending = useRef<ResponseSubmission | null>(null);
  const [hasPending, setHasPending] = useState(false);

  useEffect(() => {
    const controller = new AbortController();

    Promise.all([
      clarificationApi.form(projectId, controller.signal),
      clarificationApi.history(projectId, controller.signal),
    ])
      .then(([currentForm, currentHistory]) => {
        if (controller.signal.aborted) return;
        setForm(currentForm);
        setHistory(currentHistory.responses);
      })
      .catch((err: unknown) => {
        if (!controller.signal.aborted) {
          setError(err instanceof Error ? err.message : "Unable to load clarifications.");
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });

    return () => controller.abort();
  }, [projectId, attempt]);

  function reload() {
    if (busy || lock.current) return;
    setLoading(true);
    setError("");
    setNotice("");
    setStale(false);
    setAnswers({});
    pending.current = null; setHasPending(false);
    setAttempt((value) => value + 1);
  }

  async function submit() {
    if (!form || lock.current || stale || loading) return;

    setError("");
    setNotice("");

    const entries = Object.values(answers);

    if (
      entries.some(
        (answer) =>
          (answer.not_applicable || answer.correction_of) &&
          !hasAnswer(answer),
      )
    ) {
      setError("Provide an explanation or corrected answer before submitting.");
      return;
    }

    const submitted = entries
      .filter((answer) => answer.skipped || hasAnswer(answer))
      .map(normalizeAnswer);

    if (!submitted.length) {
      setError("Answer or explicitly skip at least one question.");
      return;
    }

    if (!pending.current) {
      setHasPending(true);
      pending.current = {
        idempotency_key: crypto.randomUUID(),
        form_revision: form.revision,
        answers: submitted,
      };
    }

    lock.current = true;
    setBusy(true);

    try {
      const result = await clarificationApi.submit(
        projectId,
        pending.current,
      );

      pending.current = null; setHasPending(false);
      setAnswers({});

      setNotice(
        result.detail ||
          `Response saved. State: ${result.processing_state}`,
      );

      setStale(true);
      onUpdated();
    } catch (err) {
      if (err instanceof ApiError && (err.status === 429 || err.code === "ai_in_progress")) {
        setError(err.message);
      } else if (err instanceof ApiError && err.status === 409) {
        pending.current = null; setHasPending(false);
        setStale(true);
        setError("The project changed. Reload the form before submitting again.");
      } else if (err instanceof ApiError && (err.status === 422 || err.status === 413)) {
        pending.current = null; setHasPending(false);
        setError(err.message);
      } else {
        setError(
          "Submission outcome is uncertain. Retry the same submission without editing it, or reload and check saved history.",
        );
      }
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }

  async function retryAnalysis() {
    if (lock.current || stale || loading || pending.current) return;

    lock.current = true;
    setBusy(true);
    setError("");
    setNotice("");

    try {
      const result = await clarificationApi.reanalyze(projectId);

      setNotice(
        result.processing_state === "analyzed"
          ? "Saved responses were analyzed."
          : "Reanalysis did not complete. Saved responses are retained.",
      );

      setStale(true);
      onUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reanalysis failed.");
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }

  if (loading) {
    return <p role="status" className="text-muted">Loading clarification form...</p>;
  }

  const answeredCount = Object.values(answers).filter(
    (answer) => !answer.skipped && hasAnswer(answer),
  ).length;

  const pendingAnalysis = history.some(
    (record) =>
      record.answers.processing_state !== "analyzed" &&
      record.answers.answers.some((answer) => !answer.skipped),
  );

  return (
    <section id="clarifications" className="space-y-6 border-t border-border pt-10">
      <div>
        <p className="eyebrow">03 / Client clarifications</p>
        <h2 className="mt-3 text-3xl font-medium">
          Resolve the unknowns.
        </h2>
        <p className="mt-3 text-sm text-muted">
          Answer only what the client has established.
          Unanswered decisions remain unresolved.
        </p>
      </div>

      {error && (
        <p role="alert" className="border border-[#e28c85] p-4 text-sm text-[#e28c85]">
          {error}
        </p>
      )}

      {notice && (
        <p role="status" className="border border-accent p-4 text-sm text-accent">
          {notice}
        </p>
      )}

      {pendingAnalysis && (
        <div className="border border-[#d9aa75] p-5">
          <p className="text-sm text-[#d9aa75]">
            Some saved responses have not been fully analyzed.
          </p>
          <Button
            className="mt-4"
            variant="secondary"
            disabled={busy || stale || hasPending}
            onClick={retryAnalysis}
          >
            <RefreshCw size={16} /> Reanalyze saved responses
          </Button>
        </div>
      )}

      {form && (
        <>
          <p className="text-sm text-muted">
            {answeredCount} answered / {form.questions.length} questions
          </p>

          {form.questions.map((question) => (
            <QuestionCard
              key={question.id}
              question={question}
              answer={answers[question.id] ?? emptyAnswer(question)}
              history={history}
              disabled={busy || stale || hasPending}
              onChange={(answer) =>
                setAnswers((current) => ({
                  ...current,
                  [question.id]: answer,
                }))
              }
            />
          ))}

          {form.questions.length === 0 && (
            <p className="border border-border p-5 text-muted">
              No clarification questions currently available.
              Final readiness checks are still required.
            </p>
          )}

          {form.questions.length > 0 && (
            <Button disabled={busy || stale} onClick={submit}>
              {busy ? (
                <><LoaderCircle size={18} className="animate-spin" /> Processing...</>
              ) : (
                <>Submit answers and update analysis <ArrowRight size={18} /></>
              )}
            </Button>
          )}
        </>
      )}

      <Button
        variant="secondary"
        disabled={busy}
        onClick={() => {
          if (
            Object.keys(answers).length > 0 &&
            !window.confirm("Reloading discards unsent answers. Continue?")
          ) return;
          reload();
        }}
      >
        <RefreshCw size={16} /> Reload form and history
      </Button>

      <ResponseHistory records={history} />
    </section>
  );
}
