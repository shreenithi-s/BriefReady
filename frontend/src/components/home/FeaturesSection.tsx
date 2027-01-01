import {
  Radar,
  ClipboardList,
  Gauge,
  Network,
} from "lucide-react";

const features = [
  {
    title: "Uncertainty Radar",
    description:
      "See exactly which requirements are confirmed, unclear, missing or conflicting.",
    icon: Radar,
  },
  {
    title: "Dynamic Clarifications",
    description:
      "Ask relevant questions based on the actual project, not a fixed questionnaire.",
    icon: ClipboardList,
  },
  {
    title: "Project Readiness",
    description:
      "Measure weighted requirement completeness and identify remaining blockers.",
    icon: Gauge,
  },
  {
    title: "Execution Blueprint",
    description:
      "Convert explicitly confirmed scope into a traceable implementation plan.",
    icon: Network,
  },
];

export default function FeaturesSection() {
  return (
    <section id="features" className="border-y border-border bg-surface">
      <div className="container-main grid gap-12 py-20 lg:grid-cols-[0.8fr_1.2fr]">
        <div>
          <p className="eyebrow">Designed around decisions</p>
          <h2 className="mt-5 text-4xl font-medium tracking-tight sm:text-5xl">
            Know what you are building.
          </h2>
          <p className="mt-6 max-w-md leading-8 text-muted">
            BriefReady helps teams resolve uncertainty before
            committing time, resources and effort to a project.
          </p>
        </div>

        <div className="grid gap-px border border-border bg-border sm:grid-cols-2">
          {features.map((feature) => (
            <article
              key={feature.title}
              className="bg-background p-7 transition-colors hover:bg-surface"
            >
              <feature.icon
                size={28}
                strokeWidth={1.4}
                className="text-accent"
              />
              <h3 className="mt-6 text-lg font-medium">
                {feature.title}
              </h3>
              <p className="mt-3 text-sm leading-7 text-muted">
                {feature.description}
              </p>
            </article>
          ))}
        </div>
      </div>
    </section>
  );
}
