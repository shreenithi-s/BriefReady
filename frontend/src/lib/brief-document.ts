import type { BriefEntry, BriefRead, BriefStatus, ProjectBrief } from "@/types/brief";
import type { Requirement } from "@/types/project";

export const briefStatusLabels: Record<BriefStatus, string> = {
  not_generated: "No saved brief",
  draft: "Draft",
  finalized: "Finalized scope",
  stale: "Stale snapshot",
  legacy: "Legacy brief",
};

const provenanceLabels: Record<BriefEntry["provenance"], string> = {
  client_evidence: "Client evidence",
  analysis_candidate: "Analysis candidate",
  blueprint_plan: "Blueprint planning item",
};

const readinessLabels = {
  analysis_outdated: "Waiting for clarification analysis",
  needs_clarification: "Clarification needed",
  ready_for_confirmation: "Ready for scope confirmation",
  scope_confirmed: "Scope confirmed",
};

export const confirmationLabels = {
  confirmed: "Confirmed",
  unconfirmed: "Awaiting explicit confirmation",
  stale: "Confirmation is stale",
};

export interface BriefItem {
  title?: string;
  text?: string;
  meta?: string;
  evidence?: string[];
}

export interface BriefSection {
  title: string;
  items: BriefItem[];
  collapsible?: boolean;
  checklist?: boolean;
}

function entryItem(entry: BriefEntry): BriefItem {
  return {
    text: entry.text,
    meta: [provenanceLabels[entry.provenance], ...entry.requirement_ids].join(" · "),
    evidence: entry.evidence.filter((quote) => quote !== entry.text),
  };
}

function requirementItem(requirement: Requirement): BriefItem {
  return {
    title: `${requirement.id} · ${requirement.name}`,
    text: requirement.description,
    meta: [
      requirement.status, requirement.applicability.replaceAll("_", " "),
      requirement.category, `${requirement.importance} importance`,
      requirement.source.replaceAll("_", " "),
    ].join(" · "),
    evidence: requirement.evidence,
  };
}

export function briefSections(brief: ProjectBrief): BriefSection[] {
  const snapshot = brief.snapshot;
  const { readiness, requirements, blueprint_summary: blueprint } = snapshot;
  const sections: BriefSection[] = [
    {
      title: "Project overview",
      items: [
        { title: "Analysis overview", text: snapshot.analysis_overview },
        ...snapshot.objectives.map(entryItem),
      ],
    },
    {
      title: "Readiness and confirmation at generation",
      items: [
        {
          title: readiness.score === null ? "Score unavailable" : `${readiness.score}% requirements completeness`,
          text: readinessLabels[readiness.status],
          meta: `${readiness.earned_weight} of ${readiness.possible_weight} weighted points · scoring v${readiness.scoring_version}`,
        },
        { title: "Scope confirmation", text: confirmationLabels[snapshot.confirmation_state] },
        ...readiness.blocker_reasons.map((text) => ({ text })),
      ],
    },
    {
      title: "Original client request",
      items: [{ text: snapshot.original_request }],
      collapsible: true,
    },
    { title: "Confirmed requirements", items: requirements.confirmed.map(requirementItem), collapsible: true },
    { title: "Unclear requirements", items: requirements.unclear.map(requirementItem), collapsible: true },
    { title: "Missing decisions", items: requirements.missing.map(requirementItem), collapsible: true },
    { title: "Conflicting requirements", items: requirements.conflicting.map(requirementItem), collapsible: true },
    { title: "Requirements pending review", items: requirements.pending_review.map(requirementItem), collapsible: true },
    { title: "Domain uncertainties", items: snapshot.domain_uncertainties.map((text) => ({ text })), collapsible: true },
    {
      title: "Outstanding clarification questions",
      items: snapshot.outstanding_questions.map((question) => ({
        title: question.text,
        text: question.reason,
        meta: [question.blocking ? "Blocking" : "Optional", ...question.requirement_ids].join(" · "),
      })),
      collapsible: true,
    },
    { title: "Deliverables checklist", items: snapshot.deliverables.map(entryItem), checklist: true },
    { title: "Client constraints", items: snapshot.constraints.map(entryItem) },
    { title: "Budget", items: snapshot.budget.map(entryItem) },
    { title: "Timeline", items: snapshot.timeline.map(entryItem) },
    { title: "Definition of done", items: snapshot.definition_of_done.map(entryItem) },
    { title: "Acceptance criteria", items: snapshot.acceptance_criteria.map(entryItem) },
    {
      title: "Confirmed scope",
      items: (snapshot.confirmed_scope ?? []).map((item) => ({
        title: `${item.id} · ${item.name}`, text: item.description,
        meta: `${item.category} · ${item.importance} importance`, evidence: item.evidence,
      })),
      collapsible: true,
    },
  ];

  if (blueprint) {
    sections.push({
      title: "Execution Blueprint summary",
      items: [
        { title: "Objective", text: blueprint.objective, meta: "Blueprint plan" },
        { title: "Implementation strategy", text: blueprint.implementation_strategy },
        { title: "Milestones", text: blueprint.milestones.join("\n"), meta: `${blueprint.task_count} planned tasks` },
        ...blueprint.deliverables.map(entryItem),
      ],
      collapsible: true,
    });
  }

  sections.push({
    title: "Clarification history at generation",
    items: snapshot.clarification_responses.flatMap((response) => [
      {
        title: `Round ${response.round_number} · ${response.processing_state}`,
        meta: response.pending_analysis ? "Pending analysis" : undefined,
      },
      ...response.answers.map((answer) => ({
        title: answer.question_text ?? answer.question_id,
        text: answer.skipped ? "Skipped" : Array.isArray(answer.value)
          ? answer.value.join(", ") : String(answer.value ?? "No answer"),
        meta: [
          ...answer.requirement_ids,
          answer.not_applicable ? "Client marked as not applicable" : "",
          answer.correction_of ? `Corrects response ${answer.correction_of}` : "",
        ].filter(Boolean).join(" · "),
      })),
    ]),
    collapsible: true,
  });

  return sections.filter((section) => section.items.length > 0);
}

export function briefToText(current: BriefRead, projectTitle: string): string {
  const brief = current.brief;
  const lines = [`BriefReady | ${brief?.snapshot.title ?? projectTitle}`, `Status: ${briefStatusLabels[current.status]}`];
  if (current.status === "legacy") {
    return [...lines, "Historical text. Analysis freshness is unknown.", "", current.legacy_text ?? ""].join("\n");
  }
  if (!brief) return lines.join("\n");

  if (current.status === "stale") {
    lines.push("Historical snapshot. The project source has changed since generation.");
    lines.push(`Status at generation: ${briefStatusLabels[brief.generated_as]}`);
  }
  lines.push(
    `Analysis at generation: ${brief.snapshot.readiness.analysis_current ? "Current at generation" : "Potentially outdated — clarification analysis pending"}`,
    `Generated: ${brief.generated_at}`,
    `Project type: ${brief.snapshot.project_type} | Domain: ${brief.snapshot.domain}`,
  );
  for (const section of briefSections(brief)) {
    lines.push("", section.title);
    for (const item of section.items) {
      if (item.title) lines.push(item.title);
      if (item.meta) lines.push(item.meta);
      if (item.text !== undefined) lines.push(section.checklist ? `[ ] ${item.text}` : item.text);
      for (const quote of item.evidence ?? []) lines.push(`Evidence: ${quote}`);
    }
  }
  lines.push("", "User-authored notes (outside client-confirmed scope)");
  lines.push("Overview notes", brief.narrative.overview_notes ?? "None");
  lines.push("Objective notes", brief.narrative.objective_notes ?? "None");
  if (current.legacy_text !== null) lines.push("", "Archived legacy brief", current.legacy_text);
  return lines.join("\n");
}
