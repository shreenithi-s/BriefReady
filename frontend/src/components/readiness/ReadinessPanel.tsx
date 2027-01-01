"use client";

import { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";

import type { ProjectReadiness } from "@/types/readiness";
import type { ConfirmationStatus } from "@/types/confirmation";
import type { Project } from "@/types/project";

import { readinessApi } from "@/lib/readiness-api";
import { projectsApi } from "@/lib/api";

import Button from "@/components/ui/Button";
import ReadinessGauge from "./ReadinessGauge";
import CategoryBreakdown from "./CategoryBreakdown";
import ReadinessBlockers from "./ReadinessBlockers";
import ConfirmationPanel from "@/components/confirmation/ConfirmationPanel";
import BlueprintPanel from "@/components/blueprint/BlueprintPanel";

export default function ReadinessPanel({
  projectId,
  onSourceChanged,
}: {
  projectId: string;
  onSourceChanged: () => void;
}) {
  const [readiness, setReadiness] =
    useState<ProjectReadiness | null>(null);

  const [confirmation, setConfirmation] =
    useState<ConfirmationStatus | null>(null);

  const [project, setProject] =
    useState<Project | null>(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();

    async function load() {
      try {
        const before = await readinessApi.confirmation(
          projectId,
          controller.signal,
        );

        const [current, report] = await Promise.all([
          projectsApi.get(projectId, controller.signal),
          readinessApi.get(projectId, controller.signal),
        ]);

        const after = await readinessApi.confirmation(
          projectId,
          controller.signal,
        );

        if (before.revision !== after.revision) {
          throw new Error(
            "Requirements changed while loading. Refresh readiness.",
          );
        }

        if (controller.signal.aborted) return;

        setProject(current);
        setReadiness(report);
        setConfirmation(after);
      } catch (err) {
        if (!controller.signal.aborted) {
          setError(
            err instanceof Error
              ? err.message
              : "Unable to load readiness.",
          );
        }
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    }

    void load();
    return () => controller.abort();
  }, [projectId, attempt]);

  function refresh() {
    setLoading(true);
    setError("");
    setReadiness(null);
    setConfirmation(null);
    setProject(null);
    setAttempt((value) => value + 1);
  }

  const scope =
    project?.analysis?.requirements.filter(
      (item) =>
        item.status === "confirmed" &&
        item.applicability === "required",
    ) ?? [];

  return (
    <section
      id="readiness"
      className="space-y-6 border-t border-border pt-10"
    >
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="eyebrow">04 / Project readiness</p>
          <h2 className="mt-3 text-3xl">
            Measure the clarity.
          </h2>
        </div>

        <Button
          variant="secondary"
          disabled={loading}
          onClick={refresh}
        >
          <RefreshCw size={16} />
          Refresh readiness
        </Button>
      </div>

      {loading && (
        <p role="status" className="text-sm text-muted">
          Loading readiness...
        </p>
      )}

      {error && (
        <p role="alert" className="text-sm text-[#e28c85]">
          {error}
        </p>
      )}

      {!loading && !error && readiness && confirmation && (
        <>
          <div className="grid items-center gap-6 border border-border bg-surface p-6 md:grid-cols-[220px_1fr]">
            <ReadinessGauge score={readiness.score} />

            <div>
              <h3 className="text-2xl">
                {readiness.eligible_for_final_confirmation
                  ? "Ready for review."
                  : "More clarity needed."}
              </h3>

              <p className="mt-3 text-sm leading-7 text-muted">
                {readiness.earned_weight} of
                {" "}{readiness.possible_weight}
                {" weighted points confirmed."}
              </p>

              <p className="mt-3 text-sm text-accent">
                {readiness.confirmed_required}
                {" confirmed required decisions"}
              </p>

              <p className="mt-2 text-sm text-muted">
                {readiness.unresolved_required} unresolved required
                {" | "}
                {readiness.undetermined} undetermined
              </p>

              <p className="mt-4 text-xs leading-6 text-muted">
                Readiness measures requirement completeness,
                not the probability of project success.
                Final approval remains mandatory.
              </p>
            </div>
          </div>

          {!readiness.analysis_current && (
            <p role="status" className="border border-[#d9aa75] p-4 text-sm text-[#d9aa75]">
              Clarification analysis is pending. This score reflects the last saved analysis.
            </p>
          )}

          <CategoryBreakdown categories={readiness.categories} />

          <ReadinessBlockers readiness={readiness} />

          <ConfirmationPanel
            key={"confirmation-" + confirmation.revision}
            projectId={projectId}
            status={confirmation}
            scope={scope}
            eligible={readiness.eligible_for_final_confirmation}
            onConfirmed={(result) => {
              setConfirmation((current) => current?.revision === result.revision ? result : current);
              onSourceChanged();
            }}
          />

          <BlueprintPanel
            key={`${confirmation.revision}-${confirmation.blueprint_unlocked}`}
            projectId={projectId}
            expectedRevision={confirmation.revision}
            onGenerated={onSourceChanged}
          />
        </>
      )}
    </section>
  );
}
