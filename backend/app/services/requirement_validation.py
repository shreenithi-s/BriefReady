import re

from app.analysis_schemas import ProjectAnalysis


def normalize_text(value):
    return re.sub(r"\W+", " ", value.lower()).strip()


def normalize_requirement(item):
    data = item.model_dump()

    if data["status"] == "unclear" and not data["evidence"]:
        data["status"] = "missing"

    if (
        data["source"] != "client_request"
        and not data["evidence"]
        and data["applicability"] == "required"
    ):
        data["applicability"] = "undetermined"

    if data["status"] == "missing":
        data["evidence"] = []

    return data


def refine_analysis(draft, reviewed, original_request):
    requirements = []
    used_ids = set()
    used_names = set()

    def add_requirement(data):
        name = normalize_text(data["name"])

        if name in used_names:
            return

        if data["id"] in used_ids:
            number = 1
            while f"EXTRA-{number:03d}" in used_ids:
                number += 1
            data["id"] = f"EXTRA-{number:03d}"

        used_ids.add(data["id"])
        used_names.add(name)
        requirements.append(data)

    for item in reviewed.requirements:
        add_requirement(normalize_requirement(item))

    for item in draft.requirements:
        if normalize_text(item.name) in used_names:
            continue

        if item.status == "confirmed":
            continue

        if not item.clarification_question:
            continue

        if any(
            quote not in original_request
            for quote in item.evidence
        ):
            continue

        data = normalize_requirement(item)

        data["applicability"] = "undetermined"

        add_requirement(data)

    existing_questions = {
        normalize_text(item["clarification_question"])
        for item in requirements
        if item["clarification_question"]
    }

    uncertainties = list(dict.fromkeys(
        reviewed.domain_uncertainties
        + draft.domain_uncertainties
    ))

    for index, uncertainty in enumerate(uncertainties, 1):
        if not uncertainty.strip():
            continue

        if normalize_text(uncertainty) in existing_questions:
            continue

        if uncertainty.strip().endswith("?"):
            question = uncertainty.strip()
        else:
            question = (
                "Could you clarify the following project decision: "
                + uncertainty.rstrip(".")
                + "?"
            )

        add_requirement({
            "id": f"DOMAIN-{index:03d}",
            "category": "Domain clarification",
            "name": uncertainty,
            "description": (
                "A domain-specific decision requiring client clarification."
            ),
            "status": "missing",
            "applicability": "undetermined",
            "source": "ai_discovery",
            "importance": "medium",
            "evidence": [],
            "clarification_question": question
        })

    result = reviewed.model_dump()
    result["requirements"] = requirements
    result["domain_uncertainties"] = uncertainties

    return ProjectAnalysis.model_validate(result)
