import json
from pathlib import Path

from google.genai import types

from app.analysis_schemas import ProjectAnalysis


REVIEW_PROMPT_PATH = (
    Path(__file__).resolve().parents[1]
    / "prompts"
    / "quality_review.txt"
)


def review_analysis(
    client,
    model,
    original_request,
    knowledge_base,
    draft_analysis
):
    prompt = REVIEW_PROMPT_PATH.read_text(
        encoding="utf-8-sig"
    )

    payload = {
        "original_client_request": original_request,
        "reference_knowledge_base": knowledge_base,
        "draft_analysis": draft_analysis.model_dump(
            mode="json"
        )
    }

    response = client.models.generate_content(
        model=model,
        contents=json.dumps(
            payload,
            ensure_ascii=False
        ),
        config=types.GenerateContentConfig(
            system_instruction=prompt,
            temperature=0.1,
            response_mime_type="application/json",
            response_schema=ProjectAnalysis
        )
    )

    if not response.text:
        raise ValueError(
            "Quality reviewer returned an empty response"
        )

    return ProjectAnalysis.model_validate_json(
        response.text
    )
