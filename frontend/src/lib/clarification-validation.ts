import type {
  ClarificationAnswer,
  ClarificationQuestion,
} from "@/types/clarification";

export function emptyAnswer(
  question: ClarificationQuestion,
): ClarificationAnswer {
  return {
    question_id: question.id,
    value: null,
    skipped: false,
    not_applicable: false,
    correction_of: null,
  };
}

export function hasAnswer(answer: ClarificationAnswer): boolean {
  const value = answer.value;

  if (typeof value === "string") return value.trim().length > 0;
  if (typeof value === "number") return Number.isFinite(value);
  if (typeof value === "boolean") return true;
  if (Array.isArray(value)) return value.some((item) => item.trim());
  return false;
}

export function normalizeAnswer(
  answer: ClarificationAnswer,
): ClarificationAnswer {
  if (answer.skipped) {
    return {
      ...answer,
      value: null,
      not_applicable: false,
      correction_of: null,
    };
  }

  return {
    ...answer,
    value:
      typeof answer.value === "string"
        ? answer.value.trim()
        : Array.isArray(answer.value)
          ? [...new Set(answer.value.map((item) => item.trim()).filter(Boolean))]
          : answer.value,
  };
}
