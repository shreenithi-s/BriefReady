"use client";

import { useRef, useState } from "react";
import {
  CheckCircle,
  Lock,
  LoaderCircle,
} from "lucide-react";

import type { ConfirmationStatus } from "@/types/confirmation";
import type { Requirement } from "@/types/project";
import { readinessApi } from "@/lib/readiness-api";
import Button from "@/components/ui/Button";

export default function ConfirmationPanel({
  projectId,
  status,
  scope,
  eligible,
  onConfirmed,
}: {
  projectId: string;
  status: ConfirmationStatus;
  scope: Requirement[];
  eligible: boolean;
  onConfirmed: (result: ConfirmationStatus) => void;
}) {
  const [approved, setApproved] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const lock = useRef(false);

  const canConfirm =
    eligible &&
    status.eligible_for_final_confirmation &&
    scope.length > 0;

  async function confirm() {
    if (!approved || !canConfirm || lock.current) return;

    lock.current = true;
    setBusy(true);
    setError("");

    try {
      const result = await readinessApi.confirm(projectId, {
        revision: status.revision,
        confirmed: true,
      });

      setApproved(false);
      onConfirmed(result);
    } catch (err) {
      setApproved(false);
      setError(
        err instanceof Error
          ? err.message
          : "Confirmation failed.",
      );
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }

  if (
    status.confirmation_state === "confirmed" &&
    status.blueprint_unlocked
  ) {
    return (
      <section className="border border-accent p-6">
        <div className="flex items-center gap-3 text-accent">
          <CheckCircle size={24} />
          <h3 className="text-xl">Project scope confirmed</h3>
        </div>

        <p className="mt-3 text-sm text-muted">
          The current confirmed scope is eligible for
          Execution Blueprint generation.
        </p>

        {status.confirmation && (
          <p className="mt-3 text-xs text-muted">
            Confirmed at: {status.confirmation.confirmed_at}
          </p>
        )}
      </section>
    );
  }

  return (
    <section className="space-y-5 border border-border bg-surface p-6">
      <div>
        <p className="eyebrow">05 / Final approval</p>
        <h3 className="mt-3 text-2xl">Confirm the scope.</h3>
      </div>

      {status.confirmation_state === "stale" && (
        <p className="text-sm text-[#d9aa75]">
          Requirements have changed since the previous
          confirmation. Review the updated scope.
        </p>
      )}

      {!canConfirm ? (
        <div className="flex items-start gap-3 text-sm text-muted">
          <Lock size={18} className="shrink-0" />
          <p>
            Confirmation is locked until all backend
            eligibility checks pass.
          </p>
        </div>
      ) : (
        <>
          <p className="text-sm text-muted">
            Review the confirmed required scope below.
            Optional and non-applicable requirements are
            not included as commitments.
          </p>

          <div className="max-h-96 space-y-3 overflow-y-auto border border-border p-4">
            {scope.map((requirement) => (
              <article
                key={requirement.id}
                className="border-b border-border pb-3 last:border-0"
              >
                <p className="font-mono text-xs text-muted">
                  {requirement.id}
                </p>

                <h4 className="mt-1 text-sm font-medium">
                  {requirement.name}
                </h4>

                <p className="mt-2 text-sm leading-6 text-muted">
                  {requirement.description}
                </p>
              </article>
            ))}
          </div>

          <label className="flex items-start gap-3 text-sm leading-6">
            <input
              type="checkbox"
              className="mt-1 accent-accent"
              checked={approved}
              disabled={busy}
              onChange={(event) => setApproved(event.target.checked)}
            />

            <span>
              I have reviewed the confirmed requirements
              and approve this project scope.
            </span>
          </label>

          <Button
            disabled={!approved || busy}
            onClick={confirm}
          >
            {busy && (
              <LoaderCircle size={16} className="animate-spin" />
            )}
            {busy ? "Confirming..." : "Confirm project scope"}
          </Button>
        </>
      )}

      {error && (
        <p role="alert" className="text-sm text-[#e28c85]">
          {error}
          {" "}Refresh readiness before trying again.
        </p>
      )}
    </section>
  );
}
