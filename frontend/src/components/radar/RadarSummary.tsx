import type { RadarCounts } from "@/types/radar";
import {
  requirementStatuses,
  statusStyles,
} from "@/lib/requirement-status";

export default function RadarSummary({
  counts,
}: {
  counts: RadarCounts;
}) {
  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      {requirementStatuses.map((status) => (
        <div
          key={status}
          className="border border-border bg-surface p-5"
        >
          <p className="text-xs capitalize text-muted">
            {status}
          </p>
          <p className={`mt-3 text-4xl ${statusStyles[status]}`}>
            {counts[status]}
          </p>
        </div>
      ))}
    </div>
  );
}
