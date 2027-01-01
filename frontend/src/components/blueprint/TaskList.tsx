import type { BlueprintTask } from "@/types/blueprint";

export default function TaskList({
  tasks,
}: {
  tasks: BlueprintTask[];
}) {
  return (
    <section className="space-y-4">
      <h3 className="text-xl">
        Implementation tasks ({tasks.length})
      </h3>

      <div className="grid gap-4 lg:grid-cols-2">
        {tasks.map((task) => (
          <article
            key={task.id}
            className="min-w-0 border border-border bg-surface p-5"
          >
            <p className="eyebrow">{task.id}</p>

            <h4 className="mt-3 text-lg">
              {task.title}
            </h4>

            <p className="mt-3 whitespace-pre-wrap break-words text-sm leading-7 text-muted">
              {task.action}
            </p>

            <div className="mt-4 border-t border-border pt-4">
              <p className="text-xs text-muted">
                Linked requirements
              </p>

              <p className="mt-2 break-words font-mono text-xs text-accent">
                {task.requirement_ids.join(", ")}
              </p>

              <p className="mt-4 text-xs text-muted">
                Dependencies
              </p>

              <p className="mt-2 break-words text-sm">
                {task.depends_on.length
                  ? task.depends_on.join(", ")
                  : "No dependencies"}
              </p>
            </div>

            <details className="mt-4 border-t border-border pt-4">
              <summary className="cursor-pointer text-sm text-accent">
                Acceptance checks
              </summary>

              <ul className="mt-3 list-disc space-y-2 pl-5 text-sm text-muted">
                {task.acceptance_checks.map((check, index) => (
                  <li key={index}>{check}</li>
                ))}
              </ul>
            </details>
          </article>
        ))}
      </div>
    </section>
  );
}
