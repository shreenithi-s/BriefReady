import type { BlueprintRecord } from "@/types/blueprint";

export default function ScopeTraceability({
  blueprint,
}: {
  blueprint: BlueprintRecord;
}) {
  return (
    <details className="border border-border p-6">
      <summary className="cursor-pointer text-lg">
        Confirmed scope traceability
        {" "}({blueprint.confirmed_scope.length})
      </summary>

      <p className="mt-3 text-xs text-muted">
        Requirement links show how the plan maps to
        approved scope. They do not independently
        prove that every task is semantically complete.
      </p>

      <div className="mt-5 space-y-4">
        {blueprint.confirmed_scope.map((item) => {
          const tasks = blueprint.plan.tasks.filter(
            (task) => task.requirement_ids.includes(item.id),
          );

          const deliverables = blueprint.plan.deliverables.filter(
            (deliverable) =>
              deliverable.requirement_ids.includes(item.id),
          );

          return (
            <article
              key={item.id}
              className="border-t border-border pt-4"
            >
              <p className="eyebrow">{item.id}</p>

              <h4 className="mt-2">{item.name}</h4>

              <p className="mt-2 text-sm text-muted">
                {item.description}
              </p>

              <p className="mt-3 text-xs text-accent">
                Tasks: {tasks.map((task) => task.id).join(", ") || "None"}
              </p>

              <p className="mt-2 text-xs text-muted">
                Deliverables: {deliverables.map((d) => d.title).join("; ") || "None"}
              </p>

              {item.evidence.map((quote, index) => (
                <blockquote
                  key={index}
                  className="mt-3 border-l border-accent pl-3 text-sm italic"
                >
                  {quote}
                </blockquote>
              ))}
            </article>
          );
        })}
      </div>
    </details>
  );
}
