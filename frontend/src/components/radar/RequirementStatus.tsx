import type {
  RequirementStatus as Status,
} from "@/types/project";
import { statusStyles } from "@/lib/requirement-status";

export default function RequirementStatus({
  status,
}: {
  status: Status;
}) {
  return (
    <span
      className={`font-mono text-xs uppercase tracking-wider ${statusStyles[status]}`}
    >
      {status}
    </span>
  );
}
