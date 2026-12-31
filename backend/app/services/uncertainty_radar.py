from app.analysis_schemas import ProjectAnalysis
from app.radar_schemas import (
    RadarCounts,
    RadarGroups,
    UncertaintyRadar
)


def build_uncertainty_radar(
    project_id: str,
    analysis: ProjectAnalysis
) -> UncertaintyRadar:

    requirements = analysis.requirements

    groups = {
        "confirmed": [],
        "unclear": [],
        "missing": [],
        "conflicting": []
    }

    blocking = []
    optional_unresolved = []
    undetermined = []
    not_applicable = []

    for requirement in requirements:

        groups[requirement.status].append(requirement)

        if requirement.applicability == "not_applicable":
            not_applicable.append(requirement)
            continue

        if requirement.applicability == "undetermined":
            undetermined.append(requirement)
            blocking.append(requirement)

        elif requirement.status != "confirmed":

            if requirement.applicability == "required":
                blocking.append(requirement)

            elif requirement.applicability == "optional":
                optional_unresolved.append(requirement)

    domain_uncertainties = list(dict.fromkeys(
        item.strip()
        for item in analysis.domain_uncertainties
        if item.strip()
    ))

    counts = RadarCounts(
        total=len(requirements),
        confirmed=len(groups["confirmed"]),
        unclear=len(groups["unclear"]),
        missing=len(groups["missing"]),
        conflicting=len(groups["conflicting"]),
        not_applicable=len(not_applicable),
        blocking=len(blocking),
        unresolved_optional=len(optional_unresolved),
        undetermined=len(undetermined)
    )

    return UncertaintyRadar(
        project_id=project_id,
        project_type=analysis.project_type,
        domain=analysis.domain,
        counts=counts,
        groups=RadarGroups(**groups),
        blocking_requirements=blocking,
        optional_unresolved=optional_unresolved,
        undetermined_requirements=undetermined,
        not_applicable_requirements=not_applicable,
        domain_uncertainties=domain_uncertainties,
        has_unresolved_decisions=bool(
            blocking
            or optional_unresolved
            or domain_uncertainties
        ),
        has_blockers=bool(
            blocking or domain_uncertainties
        )
    )
