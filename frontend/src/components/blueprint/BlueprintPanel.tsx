"use client";

import { useEffect, useRef, useState } from "react";
import {
  Lock,
  LoaderCircle,
  RefreshCw,
  Network,
} from "lucide-react";

import type { BlueprintStatus } from "@/types/blueprint";
import { blueprintApi } from "@/lib/blueprint-api";
import Button from "@/components/ui/Button";
import BlueprintView from "./BlueprintView";

export default function BlueprintPanel({
  projectId,
  expectedRevision,
  onGenerated,
}: {
  projectId: string;
  expectedRevision: string;
  onGenerated: () => void;
}) {
  const [status, setStatus] =
    useState<BlueprintStatus | null>(null);

  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const lock = useRef(false);

  useEffect(() => {
    const controller = new AbortController();

    blueprintApi.get(projectId, controller.signal)
      .then((result) => {
        if (!controller.signal.aborted) {
          setStatus(result);
        }
      })
      .catch((err: unknown) => {
        if (!controller.signal.aborted) {
          setError(
            err instanceof Error
              ? err.message
              : "Unable to load Blueprint.",
          );
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      });

    return () => controller.abort();
  }, [projectId, attempt]);

  function refresh() {
    setStatus(null);
    setError("");
    setLoading(true);
    setAttempt((value) => value + 1);
  }

  async function generate() {
    if (
      !status ||
      !status.blueprint_unlocked ||
      status.revision !== expectedRevision ||
      (status.state !== "not_generated" && status.state !== "stale") ||
      lock.current
    ) return;

    lock.current = true;
    setBusy(true);
    setError("");

    try {
      const result = await blueprintApi.generate(
        projectId,
        status.revision,
      );
      setStatus(result);
      onGenerated();
    } catch (err) {
      setStatus(null);

      setError(
        (err instanceof Error
          ? err.message
          : "Blueprint generation failed.") +
        " Refresh status before attempting generation again.",
      );
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }

  const revisionMatches =
    status?.revision === expectedRevision;

  const canGenerate =
    revisionMatches &&
    status?.blueprint_unlocked &&
    (status.state === "not_generated" || status.state === "stale");

  const currentBlueprint =
    revisionMatches &&
    status?.blueprint_unlocked &&
    status.state === "generated" &&
    status.blueprint?.revision === expectedRevision
      ? status.blueprint
      : null;

  return (
    <section
      id="blueprint"
      className="space-y-6 border-t border-border pt-10"
    >
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="eyebrow">06 / Execution Blueprint</p>

          <h2 className="mt-3 text-3xl">
            From clarity to execution.
          </h2>
        </div>

        <Button
          variant="secondary"
          disabled={loading || busy}
          onClick={refresh}
        >
          <RefreshCw size={16} />
          Refresh status
        </Button>
      </div>

      {loading && (
        <p role="status" className="text-sm text-muted">
          Loading Blueprint status...
        </p>
      )}

      {error && (
        <p role="alert" className="border border-[#e28c85] p-4 text-sm text-[#e28c85]">
          {error}
        </p>
      )}

      {!loading && status && !revisionMatches && (
        <p className="border border-border p-5 text-sm text-[#d9aa75]">
          Project requirements have changed.
          Refresh readiness and review the current scope.
        </p>
      )}

      {!loading && status && revisionMatches &&
        !status.blueprint_unlocked && (
          <div className="border border-border p-6">
            <div className="flex items-center gap-3">
              <Lock size={20} />
              <h3>Blueprint locked</h3>
            </div>

            <ul className="mt-4 list-disc space-y-2 pl-5 text-sm text-muted">
              {status.blocker_reasons.map((reason, index) => (
                <li key={index}>{reason}</li>
              ))}
            </ul>

            <p className="mt-4 text-sm text-muted">
              Resolve blockers and confirm the current
              project scope to continue.
            </p>
          </div>
        )}

      {canGenerate && (
        <div className="border border-border bg-surface p-6">
          <h3 className="text-xl">
            Build your execution plan.
          </h3>

          <p className="mt-3 max-w-xl text-sm leading-7 text-muted">
            Generate tasks, milestones, deliverables and
            acceptance criteria from the confirmed scope.
          </p>

          <Button
            className="mt-5"
            disabled={busy || loading}
            onClick={generate}
          >
            {busy ? (
              <LoaderCircle size={18} className="animate-spin" />
            ) : (
              <Network size={18} />
            )}

            {busy
              ? "Generating Blueprint..."
              : status?.state === "stale"
                ? "Regenerate Execution Blueprint"
                : "Generate Execution Blueprint"}
          </Button>
        </div>
      )}

      {(busy || status?.state === "generating") && (
        <p role="status" className="text-sm text-muted">
          Generation is in progress. Do not submit another
          request. Refresh status after it finishes.
        </p>
      )}

      {status?.state === "stale" && (
        <p className="text-sm text-[#d9aa75]">
          The previous Blueprint is no longer current.
          Refresh readiness and review the approved scope.
        </p>
      )}

      {currentBlueprint && (
        <BlueprintView blueprint={currentBlueprint} />
      )}
    </section>
  );
}
