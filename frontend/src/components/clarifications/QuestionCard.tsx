"use client";

import type {
  ClarificationQuestion,
  ClarificationAnswer,
  ResponseRecord,
} from "@/types/clarification";
import AnswerInput from "./AnswerInput";

export default function QuestionCard({
  question,
  answer,
  history,
  onChange,
  disabled,
}: {
  question: ClarificationQuestion;
  answer: ClarificationAnswer;
  history: ResponseRecord[];
  onChange: (answer: ClarificationAnswer) => void;
  disabled: boolean;
}) {
  const previous = history.filter((record) =>
    record.answers.answers.some(
      (item) => item.question_id === question.id && !item.skipped,
    ),
  );

  return (
    <article className="border border-border bg-surface p-5 sm:p-6">
      <div className="flex flex-wrap justify-between gap-3">
        <p className="eyebrow">{question.category}</p>
        <p className={question.blocking ? "text-xs text-[#d9aa75]" : "text-xs text-muted"}>
          {question.blocking ? "BLOCKING" : "NON-BLOCKING"}
        </p>
      </div>

      <label
        htmlFor={question.id}
        className="mt-4 block break-words text-lg font-medium"
      >
        {question.text}
      </label>

      <p className="mt-2 text-sm leading-6 text-muted">
        {question.reason}
      </p>

      <p className="mt-2 break-words font-mono text-xs text-muted">
        {question.requirement_ids.join(", ")}
      </p>

      <div className="mt-5">
        <AnswerInput
          question={question}
          value={answer.value}
          notApplicable={answer.not_applicable}
          disabled={disabled || answer.skipped}
          onChange={(value) => onChange({ ...answer, value })}
        />
      </div>

      <div className="mt-4 flex flex-wrap gap-5 text-sm">
        <label className="flex items-center gap-2">
          <input
            type="checkbox"
            disabled={disabled}
            checked={answer.not_applicable}
            onChange={(event) =>
              onChange({
                ...answer,
                not_applicable: event.target.checked,
                skipped: false,
                value: null,
              })
            }
          />
          Not applicable
        </label>

        <label className="flex items-center gap-2">
          <input
            type="checkbox"
            disabled={disabled}
            checked={answer.skipped}
            onChange={(event) =>
              onChange({
                ...answer,
                skipped: event.target.checked,
                not_applicable: false,
                correction_of: null,
                value: null,
              })
            }
          />
          Skip for now
        </label>
      </div>

      {previous.length > 0 && !answer.skipped && (
        <div className="mt-4">
          <label htmlFor={`${question.id}-correction`} className="text-xs text-muted">
            Correct an earlier answer (optional)
          </label>
          <select
            id={`${question.id}-correction`}
            disabled={disabled}
            className="mt-2 w-full border border-border bg-background p-3 text-sm"
            value={answer.correction_of ?? ""}
            onChange={(event) =>
              onChange({
                ...answer,
                correction_of: event.target.value || null,
              })
            }
          >
            <option value="">New answer</option>
            {previous.map((record) => (
              <option key={record.id} value={record.id}>
                Correct round {record.round_number}
              </option>
            ))}
          </select>
        </div>
      )}
    </article>
  );
}
