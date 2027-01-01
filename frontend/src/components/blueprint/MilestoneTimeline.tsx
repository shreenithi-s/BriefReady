import type { BlueprintMilestone } from "@/types/blueprint";

export default function MilestoneTimeline({
  milestones,
}: {
  milestones: BlueprintMilestone[];
}) {
  return (
    <section className="border border-border bg-surface p-6">
      <h3 className="text-xl">Project milestones</h3>

      <ol className="mt-6 space-y-7 border-l border-border pl-6">
        {milestones.map((milestone, index) => (
          <li key={index} className="relative">
            <span className="absolute -left-[31px] top-1 h-3 w-3 rounded-full bg-accent" />

            <p className="eyebrow">
              Milestone {String(index + 1).padStart(2, "0")}
            </p>

            <h4 className="mt-2 text-lg">
              {milestone.title}
            </h4>

            <p className="mt-2 text-sm leading-7 text-muted">
              {milestone.objective}
            </p>

            <p className="mt-3 break-words font-mono text-xs text-accent">
              Tasks: {milestone.task_ids.join(", ")}
            </p>
          </li>
        ))}
      </ol>
    </section>
  );
}
