import pytest

from fixture_identity import TEST_OWNER


@pytest.fixture(autouse=True)
def reset_protection():
    from app.protection import ai_protection, limits

    ai_protection.cache_clear()
    limits.cache_clear()
    yield
    ai_protection.cache_clear()
    limits.cache_clear()


@pytest.fixture
def test_identity(monkeypatch):
    from app.auth import require_owner
    from app.main import app

    monkeypatch.setitem(app.dependency_overrides, require_owner, lambda: TEST_OWNER)
