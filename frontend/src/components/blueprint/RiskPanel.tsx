import type { BlueprintRisk } from "@/types/blueprint";

export default function RiskPanel({
  risks,
  recommendations,
}: {
  risks: BlueprintRisk[];
  recommendations: string[];
}) {
  return (
    <section className="space-y-6">
      <div className="space-y-4">
        <h3 className="text-xl">Risks and mitigation</h3>

        {risks.length === 0 && (
          <p className="text-sm text-muted">
            No risks recorded in this plan.
            This does not guarantee a risk-free project.
          </p>
        )}

        {risks.map((item, index) => (
          <article
            key={index}
            className="border border-border border-l-[#d9aa75] p-5"
          >
            <h4 className="text-[#d9aa75]">
              {item.risk}
            </h4>

            <p className="mt-3 text-sm leading-7 text-muted">
              Mitigation: {item.mitigation}
            </p>

            <p className="mt-3 break-words font-mono text-xs text-muted">
              {item.requirement_ids.join(", ")}
            </p>
          </article>
        ))}
      </div>

      {recommendations.length > 0 && (
        <div className="border border-border bg-surface p-6">
          <h3 className="text-xl">Recommendations</h3>

          <p className="mt-2 text-xs text-muted">
            Guidance only. These are not additional
            approved client requirements.
          </p>

          <ul className="mt-4 list-disc space-y-3 pl-5 text-sm">
            {recommendations.map((item, index) => (
              <li key={index}>{item}</li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
