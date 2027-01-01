import type { Requirement } from "@/types/project";
import RequirementStatus from "./RequirementStatus";

export default function RequirementCard({
  requirement,
  blocking,
}: {
  requirement: Requirement;
  blocking: boolean;
}) {
  return (
    <article className="min-w-0 border border-border bg-surface p-5 sm:p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="font-mono text-xs text-muted">
          {requirement.id} / {requirement.category}
        </p>
        <RequirementStatus status={requirement.status} />
      </div>

      <h3 className="mt-4 break-words text-lg font-medium">
        {requirement.name}
      </h3>

      <p className="mt-3 whitespace-pre-wrap break-words text-sm leading-7 text-muted">
        {requirement.description}
      </p>

      <div className="mt-4 flex flex-wrap gap-2 text-xs">
        <span className="border border-border px-2 py-1">
          {requirement.applicability.replaceAll("_", " ")}
        </span>
        <span className="border border-border px-2 py-1">
          {requirement.importance} importance
        </span>
        {blocking && (
          <span className="border border-[#d9aa75] px-2 py-1 text-[#d9aa75]">
            Blocking decision
          </span>
        )}
      </div>

      <details className="mt-5 border-t border-border pt-4">
        <summary className="cursor-pointer text-sm text-accent">
          Evidence and decision details
        </summary>

        <div className="mt-4 space-y-3 text-sm">
          <p className="text-muted">
            Source: {requirement.source.replaceAll("_", " ")}
          </p>

          {requirement.evidence.length === 0 && (
            <p className="text-muted">
              No supporting client evidence recorded.
            </p>
          )}

          {requirement.evidence.map((quote, index) => (
            <blockquote
              key={index}
              className="whitespace-pre-wrap break-words border-l-2 border-accent pl-4 italic"
            >
              {quote}
            </blockquote>
          ))}

          {requirement.clarification_question && (
            <div className="border border-border p-3">
              <p className="eyebrow">Clarification needed</p>
              <p className="mt-2 break-words">
                {requirement.clarification_question}
              </p>
            </div>
          )}
        </div>
      </details>
    </article>
  );
}
