"use client";

import type {
  AnswerValue,
  ClarificationQuestion,
} from "@/types/clarification";

export default function AnswerInput({
  question,
  value,
  onChange,
  disabled,
  notApplicable,
}: {
  question: ClarificationQuestion;
  value: AnswerValue;
  onChange: (value: AnswerValue) => void;
  disabled: boolean;
  notApplicable: boolean;
}) {
  const style =
    "w-full border border-border bg-background px-4 py-3 text-sm focus:border-accent";

  const common = {
    id: question.id,
    disabled,
    className: style,
  };

  if (notApplicable || question.input_type === "long_text") {
    return (
      <textarea
        {...common}
        rows={4}
        value={typeof value === "string" ? value : ""}
        onChange={(event) => onChange(event.target.value)}
        placeholder={notApplicable ? "Explain why this does not apply" : "Enter the client's answer"}
      />
    );
  }

  if (question.input_type === "yes_no") {
    return (
      <select
        {...common}
        value={value === true ? "yes" : value === false ? "no" : ""}
        onChange={(event) =>
          onChange(
            event.target.value === ""
              ? null
              : event.target.value === "yes",
          )
        }
      >
        <option value="">Select an answer</option>
        <option value="yes">Yes</option>
        <option value="no">No</option>
      </select>
    );
  }

  if (question.input_type === "number") {
    return (
      <input
        {...common}
        type="number"
        step="any"
        value={typeof value === "number" ? value : ""}
        onChange={(event) =>
          onChange(
            event.target.value === ""
              ? null
              : event.target.valueAsNumber,
          )
        }
      />
    );
  }

  if (question.input_type === "date") {
    return (
      <input
        {...common}
        type="date"
        value={typeof value === "string" ? value : ""}
        onChange={(event) => onChange(event.target.value)}
      />
    );
  }

  if (question.input_type === "multiple_choice") {
    const selected = Array.isArray(value) ? value : [];

    return (
      <fieldset disabled={disabled} className="space-y-3">
        {question.options.map((option) => (
          <label key={option} className="flex items-center gap-3">
            <input
              type="checkbox"
              checked={selected.includes(option)}
              onChange={(event) =>
                onChange(
                  event.target.checked
                    ? [...selected, option]
                    : selected.filter((item) => item !== option),
                )
              }
            />
            {option}
          </label>
        ))}
        {(question.allow_other || question.options.length === 0) && (
          <input
            className={style}
            aria-label="Other choices separated by commas"
            placeholder="Other choices, separated by commas"
            value={selected.filter((item) => !question.options.includes(item)).join(",")}
            onChange={(event) =>
              onChange([
                ...selected.filter((item) => question.options.includes(item)),
                ...event.target.value.split(",").filter((item) => item.trim()),
              ])
            }
          />
        )}
      </fieldset>
    );
  }

  if (
    question.input_type === "single_choice" &&
    question.options.length > 0 &&
    !question.allow_other
  ) {
    return (
      <select
        {...common}
        value={typeof value === "string" ? value : ""}
        onChange={(event) => onChange(event.target.value)}
      >
        <option value="">Select an answer</option>
        {question.options.map((option) => (
          <option key={option} value={option}>{option}</option>
        ))}
      </select>
    );
  }

  return (
    <div className="space-y-2">
      {question.input_type === "single_choice" &&
        question.options.length > 0 && (
          <p className="text-xs text-muted">
            Suggested options: {question.options.join(", ")}
          </p>
        )}

      <input
        {...common}
        type="text"
        value={typeof value === "string" ? value : ""}
        placeholder="Enter the client's answer"
        onChange={(event) => onChange(event.target.value)}
      />
    </div>
  );
}
