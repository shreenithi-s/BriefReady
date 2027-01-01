import type { BlueprintDeliverable } from "@/types/blueprint";

export default function DeliverablesPanel({
  deliverables,
}: {
  deliverables: BlueprintDeliverable[];
}) {
  return (
    <section className="space-y-4">
      <h3 className="text-xl">
        Project deliverables ({deliverables.length})
      </h3>

      {deliverables.map((item, index) => (
        <article
          key={index}
          className="border border-border p-5"
        >
          <p className="eyebrow">
            Deliverable {String(index + 1).padStart(2, "0")}
          </p>

          <h4 className="mt-3 text-lg">
            {item.title}
          </h4>

          <p className="mt-3 break-words text-sm leading-7 text-muted">
            {item.description}
          </p>

          <p className="mt-3 break-words font-mono text-xs text-accent">
            {item.requirement_ids.join(", ")}
          </p>

          <h5 className="mt-5 text-sm font-medium">
            Acceptance criteria
          </h5>

          <ul className="mt-3 list-disc space-y-2 pl-5 text-sm text-muted">
            {item.acceptance_criteria.map((criterion, i) => (
              <li key={i}>{criterion}</li>
            ))}
          </ul>
        </article>
      ))}
    </section>
  );
}
