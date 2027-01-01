import type { ProjectReadiness } from "@/types/readiness";

export default function ReadinessBlockers({
  readiness,
}: {
  readiness: ProjectReadiness;
}) {
  return (
    <section className="border border-border p-6">
      <h3 className="text-xl font-medium">
        Outstanding decisions
      </h3>

      {readiness.eligible_for_final_confirmation ? (
        <p className="mt-4 text-sm text-accent">
          The backend reports that this project is eligible
          for final confirmation.
        </p>
      ) : (
        <ul className="mt-4 list-disc space-y-3 pl-5 text-sm text-[#d9aa75]">
          {readiness.blocker_reasons.map((reason, index) => (
            <li key={index}>{reason}</li>
          ))}
        </ul>
      )}

      {readiness.blocking_requirements.map((requirement) => (
        <article
          key={requirement.id}
          className="mt-4 border border-border bg-surface p-4"
        >
          <p className="font-mono text-xs text-muted">
            {requirement.id} / {requirement.category}
          </p>

          <h4 className="mt-2 font-medium">
            {requirement.name}
          </h4>

          <p className="mt-2 text-sm text-muted">
            {requirement.clarification_question
              ?? requirement.description}
          </p>
        </article>
      ))}

      {readiness.domain_uncertainties.length > 0 && (
        <div className="mt-5">
          <h4 className="text-sm text-[#d9aa75]">
            Domain uncertainties
          </h4>

          <ul className="mt-3 list-disc space-y-2 pl-5 text-sm">
            {readiness.domain_uncertainties.map((item, index) => (
              <li key={index}>{item}</li>
            ))}
          </ul>
        </div>
      )}

      {readiness.pending_response_ids.length > 0 && (
        <p className="mt-4 text-sm text-[#d9aa75]">
          {readiness.pending_response_ids.length} saved response
          records require processing.
        </p>
      )}

      {readiness.optional_unresolved.length > 0 && (
        <div className="mt-5">
          <h4 className="text-sm text-muted">
            Optional unresolved requirements
          </h4>

          <ul className="mt-3 list-disc space-y-2 pl-5 text-sm">
            {readiness.optional_unresolved.map((item) => (
              <li key={item.id}>{item.name}</li>
            ))}
          </ul>

          <p className="mt-3 text-xs text-muted">
            These are not confirmed project commitments.
          </p>
        </div>
      )}

      {!readiness.eligible_for_final_confirmation && (
        <a
          href="#clarifications"
          className="mt-5 inline-block text-sm text-accent underline"
        >
          Return to clarifications
        </a>
      )}
    </section>
  );
}
