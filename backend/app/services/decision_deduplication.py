import re
from app.analysis_schemas import ProjectAnalysis


def normalized(value):
    return re.sub(r"\W+", " ", value.casefold()).strip()



def _same_domain_decision(first, second):
    if first.status == "confirmed" or second.status == "confirmed":
        return False
    if first.applicability != second.applicability:
        return False
    first_question = normalized(first.clarification_question or "")
    second_question = normalized(second.clarification_question or "")
    if not first_question or first_question != second_question:
        return False

    def generated_placeholder(item):
        return (
            item.id.startswith("DOMAIN-")
            and item.source == "ai_discovery"
            and normalized(item.name)
                == normalized(item.clarification_question or "")
            and normalized(item.description)
                == normalized("A domain-specific decision requiring client clarification.")
        )

    return generated_placeholder(first) or generated_placeholder(second)


def same_decision(first, second):
    if _same_domain_decision(first, second):
        return True
    # Never merge confirmed goals with unresolved feasibility.
    if first.status == "confirmed" or second.status == "confirmed":
        return False

    if first.applicability != second.applicability:
        return False

    first_question = normalized(first.clarification_question or "")
    second_question = normalized(second.clarification_question or "")

    if not first_question or first_question != second_question:
        return False

    return (
        normalized(first.name) == normalized(second.name)
        and normalized(first.description) == normalized(second.description)
    )


def canonicalize_decisions(analysis: ProjectAnalysis) -> ProjectAnalysis:
    canonical = []
    aliases = dict(analysis.requirement_aliases)
    redirects = {}

    importance = {"low": 1, "medium": 2, "high": 3}
    status_rank = {"missing": 1, "unclear": 2, "conflicting": 3}

    for item in analysis.requirements:
        match = next(
            (old for old in canonical if same_decision(old, item)),
            None,
        )

        if match is None:
            canonical.append(item.model_copy(deep=True))
            continue

        redirects[item.id] = match.id

        match.evidence = list(dict.fromkeys(
            match.evidence + item.evidence
        ))

        if status_rank[item.status] > status_rank[match.status]:
            match.status = item.status
            match.description = item.description

        if importance[item.importance] > importance[match.importance]:
            match.importance = item.importance

        if item.source == "client_request":
            match.source = "client_request"

    aliases.update(redirects)
    canonical_ids = {item.id for item in canonical}

    aliases = {
        alias: redirects.get(target, target)
        for alias, target in aliases.items()
        if alias not in canonical_ids
        and redirects.get(target, target) in canonical_ids
    }

    groups = []
    assigned = set()

    for group in analysis.clarification_groups:
        members = sorted({
            redirects.get(identity, identity)
            for identity in group
            if redirects.get(identity, identity) in canonical_ids
        })

        if len(members) > 1 and not assigned.intersection(members):
            groups.append(members)
            assigned.update(members)

    data = analysis.model_dump()
    data["requirements"] = [item.model_dump() for item in canonical]
    data["requirement_aliases"] = aliases
    data["clarification_groups"] = groups

    return ProjectAnalysis.model_validate(data)
