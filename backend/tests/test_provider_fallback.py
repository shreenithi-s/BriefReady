from types import SimpleNamespace
from unittest.mock import Mock, patch
import pytest
from pydantic import BaseModel, ValidationError
from app.services.provider_fallback import generate_with_fallback


class Output(BaseModel):
    status: str


class Unavailable(Exception):
    code = 503


@pytest.fixture
def setup(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "synthetic-test-key")
    monkeypatch.setenv("GROQ_MODEL", "synthetic-test-model")

    client = Mock()
    config = SimpleNamespace(
        response_schema=Output,
        system_instruction="Return JSON.",
        temperature=0.2,
    )

    return client, config


def run(setup):
    client, config = setup
    return generate_with_fallback(
        client,
        model="test-primary",
        contents="Synthetic request",
        config=config,
    )


def test_primary_success(setup):
    client, _ = setup
    client.models.generate_content.return_value = SimpleNamespace(
        text='{"status":"primary"}'
    )

    with patch("app.services.provider_fallback.httpx.Client") as backup:
        assert Output.model_validate_json(run(setup).text).status == "primary"
        backup.assert_not_called()


def test_disabled_backup(setup, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY")
    setup[0].models.generate_content.side_effect = Unavailable()

    with pytest.raises(Unavailable):
        run(setup)


@pytest.mark.parametrize(
    "status,content,error",
    [
        (200, '{"status":"backup"}', None),
        (503, '{}', RuntimeError),
        (200, '{"wrong":"field"}', ValidationError),
    ],
)
def test_backup_results(setup, status, content, error):
    setup[0].models.generate_content.side_effect = Unavailable()

    with patch("app.services.provider_fallback.httpx.Client") as backup:
        post = backup.return_value.__enter__.return_value.post
        post.return_value.status_code = status
        post.return_value.json.return_value = {
            "choices": [{"message": {"content": content}}]
        }

        if error:
            with pytest.raises(error):
                run(setup)
        else:
            assert Output.model_validate_json(run(setup).text).status == "backup"

        post.assert_called_once()
