from collections import defaultdict

from app.analysis_schemas import ProjectAnalysis, Requirement
from app.readiness_schemas import (
    WeightedScore,
    CategoryReadiness,
    ProjectReadiness,
)
from app.services.uncertainty_radar import build_uncertainty_radar


IMPORTANCE_WEIGHTS = {
    "high": 3,
    "medium": 2,
    "low": 1,
}


def calculate_weighted_score(
    requirements: list[Requirement],
) -> WeightedScore:
    earned = 0
    possible = 0
    scored = 0
    confirmed = 0
    unresolved = 0
    undetermined = 0

    for requirement in requirements:
        if requirement.applicability not in (
            "required", "undetermined"
        ):
            continue

        weight = IMPORTANCE_WEIGHTS[requirement.importance]

        possible += weight
        scored += 1

        if requirement.applicability == "undetermined":
            undetermined += 1
            continue

        if requirement.status == "confirmed":
            earned += weight
            confirmed += 1
        else:
            unresolved += 1

    score = (
        round(earned / possible * 100, 2)
        if possible > 0
        else None
    )

    return WeightedScore(
        score=score,
        earned_weight=earned,
        possible_weight=possible,
        scored_requirements=scored,
        confirmed_required=confirmed,
        unresolved_required=unresolved,
        undetermined=undetermined,
    )


def build_project_readiness(
    project_id: str,
    analysis: ProjectAnalysis,
    response_records: list[dict] | None = None,
) -> ProjectReadiness:

    # Stored requirements are already canonical.
    # Aliases and clarification groups are metadata,
    # not additional scored requirements.
    requirements = analysis.requirements

    overall = calculate_weighted_score(requirements)

    radar = build_uncertainty_radar(
        project_id,
        analysis,
    )

    grouped = defaultdict(list)

    for requirement in requirements:
        grouped[requirement.category].append(requirement)

    categories = []

    for category, items in sorted(
        grouped.items(),
        key=lambda pair: pair[0].casefold(),
    ):
        category_score = calculate_weighted_score(items)

        categories.append(
            CategoryReadiness(
                category=category,
                **category_score.model_dump(),
                optional_count=sum(
                    item.applicability == "optional"
                    for item in items
                ),
                unresolved_optional=sum(
                    item.applicability == "optional"
                    and item.status != "confirmed"
                    for item in items
                ),
                not_applicable_count=sum(
                    item.applicability == "not_applicable"
                    for item in items
                ),
            )
        )

    pending_response_ids = []

    for record in response_records or []:
        payload = record.get("answers", {})
        state = payload.get("processing_state")
        answers = payload.get("answers", [])

        if state == "analyzed":
            continue

        # Explicit skips do not require AI reanalysis.
        if (
            state == "saved"
            and answers
            and all(
                answer.get("skipped") is True
                for answer in answers
            )
        ):
            continue

        pending_response_ids.append(record["id"])

    reasons = []

    if overall.possible_weight == 0:
        reasons.append(
            "No applicable required requirements have been established."
        )

    if radar.blocking_requirements:
        reasons.append(
            "Required or undetermined requirements remain unresolved."
        )

    if radar.domain_uncertainties:
        reasons.append(
            "Domain-specific uncertainties remain unresolved."
        )

    if pending_response_ids:
        reasons.append(
            "Saved client responses still require successful analysis."
        )

    eligible = (
        not reasons
        and overall.possible_weight > 0
        and overall.earned_weight == overall.possible_weight
    )

    return ProjectReadiness(
        project_id=project_id,
        project_type=analysis.project_type,
        domain=analysis.domain,
        importance_weights=dict(IMPORTANCE_WEIGHTS),
        **overall.model_dump(),
        total_requirements=len(requirements),
        canonical_alias_count=len(
            analysis.requirement_aliases
        ),
        categories=categories,
        blocking_requirements=radar.blocking_requirements,
        optional_unresolved=radar.optional_unresolved,
        domain_uncertainties=radar.domain_uncertainties,
        pending_response_ids=pending_response_ids,
        not_applicable_count=len(
            radar.not_applicable_requirements
        ),
        has_blockers=bool(reasons),
        analysis_current=not pending_response_ids,
        eligible_for_final_confirmation=eligible,
        blueprint_unlocked=False,
        blocker_reasons=reasons,
    )
