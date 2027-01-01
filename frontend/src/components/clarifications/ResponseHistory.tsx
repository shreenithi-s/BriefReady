import type { ResponseRecord, StoredAnswer } from "@/types/clarification";

const stateLabels = new Map([
  ["analyzed", "Analyzed"],
  ["failed", "Analysis failed"],
  ["processing", "Analysis in progress"],
  ["saved", "Saved for analysis"],
]);

function processingLabel(record: ResponseRecord) {
  const { processing_state: state, answers } = record.answers;
  if (state === "saved" && answers.length > 0 && answers.every((answer) => answer.skipped)) {
    return "Skips recorded";
  }
  return stateLabels.get(state) ?? "Processing state unknown";
}

function savedQuestion(answer: StoredAnswer) {
  const question = answer.question_snapshot;
  if (typeof question === "object" && question && "text" in question &&
      typeof question.text === "string" && question.text.trim()) return question.text;
  return `Question ${answer.question_id}`;
}

function correctionKey(responseId: string, questionId: string) {
  return JSON.stringify([responseId, questionId]);
}

export default function ResponseHistory({
  records,
}: {
  records: ResponseRecord[];
}) {
  const rounds = new Map(records.map((record) => [record.id, record.round_number]));
  const corrections = new Map<string, ResponseRecord[]>();
  for (const record of records) {
    for (const answer of record.answers.answers) {
      if (!answer.correction_of || answer.skipped) continue;
      const key = correctionKey(answer.correction_of, answer.question_id);
      const later = corrections.get(key) ?? [];
      later.push(record);
      corrections.set(key, later);
    }
  }

  return (
    <section id="response-history" aria-labelledby="response-history-heading" className="space-y-4">
      <div>
        <h3 id="response-history-heading" className="text-xl font-medium">Response history</h3>
        <p className="mt-1 text-sm text-muted">Saved questions and answers by round. The Uncertainty Radar shows the latest saved analysis.</p>
      </div>

      {records.length === 0 && (
        <p className="text-sm text-muted">No saved responses yet.</p>
      )}

      {records.map((record) => (
        <details
          key={record.id}
          className="border border-border p-5"
        >
          <summary className="cursor-pointer">
            <span className="font-medium">Round {record.round_number}</span>
            {" · "}
            <span className={record.answers.processing_state === "failed" ? "text-[#d9aa75]" : "text-muted"}>
              {processingLabel(record)}
            </span>
          </summary>

          <time dateTime={record.created_at} className="mt-3 block break-words text-xs text-muted">
            {record.created_at}
          </time>

          <div className="mt-4 space-y-4">
            {record.answers.answers.map((answer) => (
              <div
                key={answer.question_id}
                className="border-t border-border pt-4 text-sm"
              >
                <h4 className="whitespace-pre-wrap break-words font-medium">{savedQuestion(answer)}</h4>
                <p className="mt-2 whitespace-pre-wrap break-words">
                  {answer.skipped
                    ? "Skipped"
                    : Array.isArray(answer.value)
                      ? answer.value.join(", ")
                      : String(answer.value ?? "No answer recorded")}
                </p>

                {answer.not_applicable && (
                  <p className="mt-2 text-xs text-accent">
                    Non-applicability explanation submitted
                  </p>
                )}

                {answer.correction_of && !answer.skipped && (
                  <p className="mt-2 break-words text-xs text-muted">
                    {rounds.has(answer.correction_of)
                      ? `Correction to round ${rounds.get(answer.correction_of)}`
                      : `Correction to response ${answer.correction_of}`}
                  </p>
                )}
                {corrections.get(correctionKey(record.id, answer.question_id))?.map((later) => (
                  <p key={later.id} className="mt-2 text-xs text-muted">
                    {later.answers.processing_state === "analyzed"
                      ? `Superseded in round ${later.round_number}`
                      : `Correction submitted in round ${later.round_number} · ${processingLabel(later)}`}
                  </p>
                ))}
              </div>
            ))}
          </div>
        </details>
      ))}
    </section>
  );
}
