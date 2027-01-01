import pytest
from sqlalchemy import create_engine, text

from app.deployment_config import cors_origins
from app.startup import prepare_database
from app.services.brief_pdf import (
    _pdf_fonts, _literal_markup, UnsupportedPdfText,
)


def test_development_origins(monkeypatch):
    monkeypatch.setenv("BRIEFREADY_ENV", "development")
    monkeypatch.delenv("BRIEFREADY_CORS_ORIGINS", raising=False)
    assert "http://localhost:3000" in cors_origins()


def test_production_origins(monkeypatch):
    monkeypatch.setenv("BRIEFREADY_ENV", "production")
    monkeypatch.setenv(
        "BRIEFREADY_CORS_ORIGINS",
        "https://briefready.example,https://app.example"
    )
    assert cors_origins() == [
        "https://briefready.example",
        "https://app.example",
    ]


@pytest.mark.parametrize("origin", [
    "", "*", "http://example.com",
    "https://example.com/private",
    "https://user:password@example.com",
])
def test_invalid_production_origins(monkeypatch, origin):
    monkeypatch.setenv("BRIEFREADY_ENV", "production")
    monkeypatch.setenv("BRIEFREADY_CORS_ORIGINS", origin)
    with pytest.raises(RuntimeError):
        cors_origins()


def test_new_sqlite_schema(monkeypatch):
    monkeypatch.setenv("BRIEFREADY_ENV", "development")
    engine = create_engine("sqlite://")
    try:
        prepare_database(engine)
        prepare_database(engine)
    finally:
        engine.dispose()


def test_incomplete_legacy_schema(monkeypatch):
    monkeypatch.setenv("BRIEFREADY_ENV", "development")
    engine = create_engine("sqlite://")
    try:
        with engine.begin() as connection:
            connection.execute(text(
                "CREATE TABLE projects (id VARCHAR(36) PRIMARY KEY)"
            ))
        with pytest.raises(RuntimeError):
            prepare_database(engine)
    finally:
        engine.dispose()


def test_production_requires_postgresql(monkeypatch):
    monkeypatch.setenv("BRIEFREADY_ENV", "production")
    engine = create_engine("sqlite://")
    try:
        with pytest.raises(RuntimeError):
            prepare_database(engine)
    finally:
        engine.dispose()


def test_font_coverage():
    glyphs = _pdf_fonts()
    assert {0x20B9, 0x2014, 0x201C, 0x201D, 0x00E9} <= glyphs


def test_incomplete_font_configuration(monkeypatch):
    _pdf_fonts.cache_clear()
    try:
        monkeypatch.setenv("BRIEFREADY_PDF_FONT_REGULAR", "missing.ttf")
        monkeypatch.delenv("BRIEFREADY_PDF_FONT_BOLD", raising=False)
        with pytest.raises(RuntimeError):
            _pdf_fonts()
    finally:
        _pdf_fonts.cache_clear()


def test_missing_configured_fonts(monkeypatch):
    _pdf_fonts.cache_clear()
    try:
        monkeypatch.setenv("BRIEFREADY_PDF_FONT_REGULAR", "missing.ttf")
        monkeypatch.setenv("BRIEFREADY_PDF_FONT_BOLD", "missing-bold.ttf")
        with pytest.raises(RuntimeError):
            _pdf_fonts()
    finally:
        _pdf_fonts.cache_clear()


def test_complex_script_rejected_without_corruption():
    with pytest.raises(UnsupportedPdfText):
        _literal_markup("\u0ba4\u0bae\u0bbf\u0bb4\u0bcd", _pdf_fonts())


def test_markup_preserved_as_literal():
    assert _literal_markup("<b>Text</b>", _pdf_fonts()) == (
        "&lt;b&gt;Text&lt;/b&gt;"
    )
