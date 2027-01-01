import type { RequirementStatus } from "@/types/project";

export const requirementStatuses: RequirementStatus[] = [
  "confirmed",
  "unclear",
  "missing",
  "conflicting",
];

export const statusStyles: Record<RequirementStatus, string> = {
  confirmed: "text-[#a9ce98]",
  unclear: "text-[#d9aa75]",
  missing: "text-[#d5cf90]",
  conflicting: "text-[#e28c85]",
};
