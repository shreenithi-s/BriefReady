import logging
import os
from types import SimpleNamespace

import httpx

logger = logging.getLogger(__name__)


def fallback_enabled():
    return bool(
        os.getenv("GROQ_API_KEY", "").strip()
        and os.getenv("GROQ_MODEL", "").strip()
    )


def transient_failure(exc):
    status = getattr(exc, "status_code", None)
    if status is None:
        status = getattr(exc, "code", None)

    return (
        status in (429, 500, 502, 503, 504)
        or isinstance(exc, (TimeoutError, httpx.TransportError))
        or "timeout" in type(exc).__name__.lower()
    )


def generate_with_fallback(client, *, model, contents, config):
    try:
        return client.models.generate_content(
            model=model,
            contents=contents,
            config=config,
        )
    except Exception as exc:
        if not fallback_enabled() or not transient_failure(exc):
            raise

        logger.warning(
            "Primary AI unavailable; attempting configured backup"
        )

    schema = config.response_schema

    if not hasattr(schema, "model_json_schema"):
        raise ValueError("Unsupported backup response schema")

    messages = [
        {
            "role": "system",
            "content": (
                str(config.system_instruction)
                + "\nReturn only a valid JSON object matching this schema: "
                + str(schema.model_json_schema())
            ),
        },
        {"role": "user", "content": contents},
    ]

    with httpx.Client(
        timeout=30.0,
        follow_redirects=False,
    ) as backup:
        response = backup.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={
                "Authorization": "Bearer " + os.environ["GROQ_API_KEY"],
                "Content-Type": "application/json",
            },
            json={
                "model": os.environ["GROQ_MODEL"],
                "messages": messages,
                "temperature": config.temperature or 0,
                "response_format": {"type": "json_object"},
            },
        )

        if response.status_code != 200:
            raise RuntimeError(
                "Backup AI unavailable: HTTP "
                + str(response.status_code)
            )

        data = response.json()
        text = data["choices"][0]["message"]["content"]

        validated = schema.model_validate_json(text)

        return SimpleNamespace(
            text=validated.model_dump_json()
        )
