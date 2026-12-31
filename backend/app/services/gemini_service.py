import json
from pathlib import Path

from google import genai
from google.genai import types

from app.config import GEMINI_API_KEY, GEMINI_MODEL
from app.analysis_schemas import ProjectAnalysis
from app.services.knowledge_base import load_knowledge_base
from app.services.quality_review import review_analysis
from app.services.requirement_validation import refine_analysis


PROMPT_PATH = (
    Path(__file__).resolve().parents[1]
    / "prompts"
    / "requirement_analysis.txt"
)


class AnalysisError(Exception):
    pass


def validate_evidence(analysis, original_request):
    for requirement in analysis.requirements:
        for quote in requirement.evidence:
            if not quote.strip() or quote not in original_request:
                raise AnalysisError(
                    "AI returned unsupported evidence"
                )

    return analysis


def analyze_request(original_request: str) -> ProjectAnalysis:

    if not GEMINI_API_KEY or not GEMINI_MODEL:
        raise AnalysisError(
            "Gemini configuration is missing"
        )

    if not original_request.strip():
        raise AnalysisError("Project request is empty")

    knowledge_base = load_knowledge_base()

    system_prompt = PROMPT_PATH.read_text(
        encoding="utf-8-sig"
    )

    payload = {
        "original_client_request": original_request,
        "reference_knowledge_base": knowledge_base
    }

    client = genai.Client(api_key=GEMINI_API_KEY)

    try:
        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=json.dumps(
                payload,
                ensure_ascii=False
            ),
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                temperature=0.2,
                response_mime_type="application/json",
                response_schema=ProjectAnalysis
            )
        )

        if not response.text:
            raise AnalysisError(
                "Gemini returned an empty response"
            )

        draft = ProjectAnalysis.model_validate_json(
            response.text
        )

        reviewed = review_analysis(
            client=client,
            model=GEMINI_MODEL,
            original_request=original_request,
            knowledge_base=knowledge_base,
            draft_analysis=draft
        )

        reviewed = refine_analysis(draft, reviewed, original_request)

        return validate_evidence(
            reviewed,
            original_request
        )

    except AnalysisError:
        raise

    except Exception as exc:
        raise AnalysisError(
            "AI analysis failed: "
            + type(exc).__name__
        ) from exc

    finally:
        client.close()

