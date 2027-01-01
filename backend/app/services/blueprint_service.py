from app.services.provider_fallback import generate_with_fallback
import json
import logging
from pathlib import Path

from google import genai
from google.genai import types

from app.config import GEMINI_API_KEY, GEMINI_MODEL
from app.protection import limits
from app.blueprint_schemas import BlueprintPlan, ScopeRequirement


logger = logging.getLogger(__name__)

PROMPT_PATH = (
    Path(__file__).resolve().parents[1]
    / "prompts"
    / "execution_blueprint.txt"
)


class BlueprintError(Exception):
    pass


def build_confirmed_scope(analysis):
    scope = []

    for requirement in analysis.requirements:
        if (
            requirement.status != "confirmed"
            or requirement.applicability != "required"
        ):
            continue

        if not requirement.evidence:
            raise BlueprintError(
                "Confirmed requirement has no evidence"
            )

        scope.append(
            ScopeRequirement(
                id=requirement.id,
                name=requirement.name,
                description=requirement.description,
                category=requirement.category,
                importance=requirement.importance,
                evidence=list(requirement.evidence),
            )
        )

    ids = [requirement.id for requirement in scope]

    if not ids:
        raise BlueprintError("Confirmed scope is empty")

    if len(ids) != len(set(ids)):
        raise BlueprintError("Duplicate scope requirement IDs")

    return scope


def require_text(value):
    if not value.strip():
        raise BlueprintError("Blueprint contains empty text")


def require_text_list(values):
    if not values:
        raise BlueprintError("Blueprint checklist is empty")

    for value in values:
        require_text(value)


def validate_requirement_links(values, allowed_ids):
    if not values:
        raise BlueprintError("Requirement links are missing")

    if len(values) != len(set(values)):
        raise BlueprintError("Duplicate requirement links")

    if not set(values).issubset(allowed_ids):
        raise BlueprintError(
            "Blueprint references an unconfirmed requirement"
        )


def validate_blueprint(plan, scope):
    require_text(plan.objective)
    require_text(plan.implementation_strategy)

    if not plan.tasks:
        raise BlueprintError("Blueprint has no tasks")

    if not plan.milestones:
        raise BlueprintError("Blueprint has no milestones")

    if not plan.deliverables:
        raise BlueprintError("Blueprint has no deliverables")

    allowed_ids = {item.id for item in scope}

    task_ids = [task.id for task in plan.tasks]

    if len(task_ids) != len(set(task_ids)):
        raise BlueprintError("Duplicate task IDs")

    all_task_ids = set(task_ids)
    task_coverage = set()
    dependencies = {}

    for task in plan.tasks:
        require_text(task.id)
        require_text(task.title)
        require_text(task.action)

        validate_requirement_links(
            task.requirement_ids,
            allowed_ids,
        )

        require_text_list(task.acceptance_checks)

        task_coverage.update(task.requirement_ids)

        if len(task.depends_on) != len(set(task.depends_on)):
            raise BlueprintError("Duplicate task dependencies")

        if not set(task.depends_on).issubset(all_task_ids):
            raise BlueprintError("Unknown task dependency")

        if task.id in task.depends_on:
            raise BlueprintError("Task depends on itself")

        dependencies[task.id] = set(task.depends_on)

    if task_coverage != allowed_ids:
        logger.warning("Missing task coverage for %d requirements", len(allowed_ids - task_coverage))
        raise BlueprintError(
            "Tasks do not cover every confirmed requirement"
        )

    completed = set()
    remaining = set(all_task_ids)

    while remaining:
        available = {
            task_id
            for task_id in remaining
            if dependencies[task_id].issubset(completed)
        }

        if not available:
            raise BlueprintError("Circular task dependencies")

        completed.update(available)
        remaining.difference_update(available)

    milestone_positions = {}

    for index, milestone in enumerate(plan.milestones):
        require_text(milestone.title)
        require_text(milestone.objective)

        if not milestone.task_ids:
            raise BlueprintError("Milestone is empty")

        for task_id in milestone.task_ids:
            if task_id not in all_task_ids:
                raise BlueprintError("Unknown milestone task")

            if task_id in milestone_positions:
                raise BlueprintError(
                    "Task appears in multiple milestones"
                )

            milestone_positions[task_id] = index

    if set(milestone_positions) != all_task_ids:
        raise BlueprintError("Milestones omit tasks")

    for task_id, required_tasks in dependencies.items():
        for dependency in required_tasks:
            if (
                milestone_positions[dependency]
                > milestone_positions[task_id]
            ):
                raise BlueprintError(
                    "Milestone depends on a later milestone"
                )

    deliverable_coverage = set()

    for deliverable in plan.deliverables:
        require_text(deliverable.title)
        require_text(deliverable.description)

        validate_requirement_links(
            deliverable.requirement_ids,
            allowed_ids,
        )

        require_text_list(deliverable.acceptance_criteria)

        deliverable_coverage.update(
            deliverable.requirement_ids
        )

    if deliverable_coverage != allowed_ids:
        logger.warning("Missing deliverable coverage for %d requirements", len(allowed_ids - deliverable_coverage))
        raise BlueprintError(
            "Deliverables do not cover every confirmed requirement"
        )

    for risk in plan.risks:
        require_text(risk.risk)
        require_text(risk.mitigation)

        validate_requirement_links(
            risk.requirement_ids,
            allowed_ids,
        )

    for recommendation in plan.recommendations:
        require_text(recommendation)

    return plan


def generate_blueprint(project_type, domain, scope):
    if not GEMINI_API_KEY or not GEMINI_MODEL:
        raise BlueprintError("Gemini configuration is missing")

    prompt = PROMPT_PATH.read_text(
        encoding="utf-8-sig"
    )

    payload = {
        "project_type": project_type,
        "domain": domain,
        "mandatory_requirement_ids": [item.id for item in scope],
        "mandatory_requirement_count": len(scope),
        "confirmed_requirements": [
            item.model_dump(mode="json")
            for item in scope
        ],
    }

    client = None

    try:
        client = genai.Client(
            api_key=GEMINI_API_KEY,
            http_options=types.HttpOptions(timeout=limits().gemini_timeout_ms),
        )

        response = generate_with_fallback(client,
            model=GEMINI_MODEL,
            contents=json.dumps(
                payload,
                ensure_ascii=False,
            ),
            config=types.GenerateContentConfig(
                system_instruction=prompt,
                temperature=0.2,
                response_mime_type="application/json",
                response_schema=BlueprintPlan,
            ),
        )

        if not response.text:
            raise BlueprintError("Empty Gemini blueprint")

        plan = BlueprintPlan.model_validate_json(
            response.text
        )

        return validate_blueprint(plan, scope)

    except BlueprintError:
        logger.warning("Blueprint validation failed")
        raise

    except Exception as exc:
        status = getattr(exc, "code", None)

        logger.warning(
            "Blueprint generation failed type=%s status=%s",
            type(exc).__name__,
            status if isinstance(status, int) else "unknown",
        )

        raise BlueprintError(
            "Blueprint generation or validation failed"
        ) from exc

    finally:
        if client is not None:
            client.close()
