import type { BlueprintRecord } from "@/types/blueprint";
import MilestoneTimeline from "./MilestoneTimeline";
import TaskList from "./TaskList";
import DeliverablesPanel from "./DeliverablesPanel";
import RiskPanel from "./RiskPanel";
import ScopeTraceability from "./ScopeTraceability";

export default function BlueprintView({
  blueprint,
}: {
  blueprint: BlueprintRecord;
}) {
  const plan = blueprint.plan;

  const stats = [
    { label: "Requirements", value: blueprint.confirmed_scope.length },
    { label: "Tasks", value: plan.tasks.length },
    { label: "Milestones", value: plan.milestones.length },
    { label: "Deliverables", value: plan.deliverables.length },
  ];

  return (
    <div className="space-y-8">
      <p className="text-xs text-muted">
        Generated: {blueprint.generated_at}
      </p>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {stats.map((item) => (
          <div
            key={item.label}
            className="border border-border bg-surface p-5"
          >
            <p className="text-xs text-muted">{item.label}</p>

            <p className="mt-3 text-3xl text-accent">
              {item.value}
            </p>
          </div>
        ))}
      </div>

      <section className="border border-border p-6">
        <p className="eyebrow">Project objective</p>

        <p className="mt-4 text-xl leading-8">
          {plan.objective}
        </p>

        <h3 className="mt-6 text-lg">
          Implementation strategy
        </h3>

        <p className="mt-3 whitespace-pre-wrap break-words text-sm leading-7 text-muted">
          {plan.implementation_strategy}
        </p>
      </section>

      <MilestoneTimeline milestones={plan.milestones} />

      <TaskList tasks={plan.tasks} />

      <DeliverablesPanel deliverables={plan.deliverables} />

      <RiskPanel
        risks={plan.risks}
        recommendations={plan.recommendations}
      />

      <ScopeTraceability blueprint={blueprint} />
    </div>
  );
}
