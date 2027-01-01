"use client";

import { useState } from "react";
import type { RequirementStatus } from "@/types/project";
import type { UncertaintyRadar } from "@/types/radar";
import { requirementStatuses } from "@/lib/requirement-status";
import RadarSummary from "./RadarSummary";
import RequirementCard from "./RequirementCard";

type Filter = RequirementStatus | "all" | "blocking";

export default function RadarPanel({
  radar,
}: {
  radar: UncertaintyRadar;
}) {
  const [filter, setFilter] = useState<Filter>("all");

  const all = requirementStatuses.flatMap(
    (status) => radar.groups[status],
  );

  const blockingIds = new Set(
    radar.blocking_requirements.map((item) => item.id),
  );

  const visible =
    filter === "all"
      ? all
      : filter === "blocking"
        ? radar.blocking_requirements
        : radar.groups[filter];

  const filters: Filter[] = [
    "all",
    "blocking",
    ...requirementStatuses,
  ];

  return (
    <section className="space-y-6">
      <div>
        <p className="eyebrow">02 / Requirement intelligence</p>
        <h2 className="mt-3 text-3xl font-medium">
          Uncertainty Radar
        </h2>
        <p className="mt-2 text-sm text-muted">
          {radar.project_type} / {radar.domain}
        </p>
      </div>

      <RadarSummary counts={radar.counts} />

      <div className="border border-border p-5">
        <p className="text-lg text-accent">
          {radar.counts.blocking} blocking requirements
        </p>
        <p className="mt-2 text-sm leading-6 text-muted">
          {radar.counts.undetermined} undetermined applicability,
          {" "}{radar.counts.unresolved_optional} unresolved optional,
          {" "}{radar.counts.not_applicable} confirmed non-applicable.
        </p>
        <p className="mt-2 text-xs text-muted">
          Confirmed counts include confirmed non-applicable decisions.
        </p>
      </div>

      {radar.domain_uncertainties.length > 0 && (
        <div className="border border-[#d9aa75] p-5">
          <h3 className="text-[#d9aa75]">
            Domain-specific uncertainties
          </h3>
          <ul className="mt-3 list-disc space-y-2 pl-5 text-sm">
            {radar.domain_uncertainties.map((item, index) => (
              <li key={index} className="break-words">{item}</li>
            ))}
          </ul>
        </div>
      )}

      <div className="flex flex-wrap gap-2">
        {filters.map((item) => (
          <button
            key={item}
            type="button"
            aria-pressed={filter === item}
            onClick={() => setFilter(item)}
            className={`border px-3 py-2 text-xs capitalize ${
              filter === item
                ? "border-accent bg-accent text-background"
                : "border-border text-muted"
            }`}
          >
            {item}
          </button>
        ))}
      </div>

      <p className="text-xs text-muted">
        Showing {visible.length} of {radar.counts.total} requirements
      </p>

      <div className="grid gap-4 lg:grid-cols-2">
        {visible.map((requirement) => (
          <RequirementCard
            key={requirement.id}
            requirement={requirement}
            blocking={blockingIds.has(requirement.id)}
          />
        ))}
      </div>

      {visible.length === 0 && (
        <p className="border border-border p-6 text-muted">
          No requirements in this category.
        </p>
      )}

      <p className="text-sm text-muted">
        {radar.has_blockers
          ? "Resolve the remaining blockers before final confirmation."
          : "No radar blockers reported. Final confirmation checks are still required."}
      </p>
    </section>
  );
}
