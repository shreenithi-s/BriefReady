import type { ResponseRecord } from "@/types/clarification";

export default function ResponseHistory({
  records,
}: {
  records: ResponseRecord[];
}) {
  return (
    <section className="space-y-4">
      <h3 className="text-xl font-medium">Response history</h3>

      {records.length === 0 && (
        <p className="text-sm text-muted">No saved responses yet.</p>
      )}

      {records.map((record) => (
        <details
          key={record.id}
          className="border border-border p-5"
        >
          <summary className="cursor-pointer">
            Round {record.round_number}
            {" / "}
            {record.answers.processing_state}
          </summary>

          <p className="mt-3 text-xs text-muted">
            {record.created_at}
          </p>

          <div className="mt-4 space-y-4">
            {record.answers.answers.map((answer, index) => (
              <div
                key={index}
                className="border-t border-border pt-4 text-sm"
              >
                <p className="font-mono text-xs text-muted">
                  {answer.question_id}
                </p>
                <p className="mt-2 whitespace-pre-wrap break-words">
                  {answer.skipped
                    ? "Skipped"
                    : Array.isArray(answer.value)
                      ? answer.value.join(", ")
                      : String(answer.value ?? "")}
                </p>

                {answer.not_applicable && (
                  <p className="mt-2 text-xs text-accent">
                    Non-applicability explanation submitted
                  </p>
                )}

                {answer.correction_of && (
                  <p className="mt-2 break-words text-xs text-muted">
                    Corrects response: {answer.correction_of}
                  </p>
                )}
              </div>
            ))}
          </div>
        </details>
      ))}
    </section>
  );
}
