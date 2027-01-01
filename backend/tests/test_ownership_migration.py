import sqlite3
from contextlib import closing
from importlib import import_module
from pathlib import Path

import pytest


migrate = import_module("migrations.0001_project_ownership").migrate
BACKEND = Path(__file__).resolve().parents[1]


def legacy_tables():
    # The checked-in pre-ownership model is represented here without importing
    # application configuration or opening the original workspace database.
    return """
        CREATE TABLE projects (
            id VARCHAR(36) PRIMARY KEY, title VARCHAR(200), original_request TEXT,
            status VARCHAR(30), analysis JSON, readiness_score FLOAT, blueprint JSON,
            brief TEXT, created_at DATETIME, updated_at DATETIME
        );
        CREATE TABLE client_responses (
            id VARCHAR(36) PRIMARY KEY, project_id VARCHAR(36) REFERENCES projects(id),
            round_number INTEGER, answers JSON, created_at DATETIME
        );
    """


def test_migration_preserves_legacy_data_on_disposable_backup(tmp_path):
    original = tmp_path / "legacy.sqlite"
    backup = tmp_path / "rehearsal.sqlite"
    project = (
        "project-id", "Archive", "  Exact request\r\nñ ", "analyzed",
        '{"requirements":[{"id":"R1"}]}', 83.0,
        '{"confirmation":{"revision":"confirmed"}, "blueprint":{"revision":"approved"}}',
        'BRIEFREADY_STRUCTURED_BRIEF\n{"overview_notes":"saved note", "edit_revision":"edited"}',
        "2027-01-01 00:00:00", "2027-01-02 00:00:00",
    )
    response = ("response-id", project[0], 2, '{"answers":["approved"],"form_revision":"form"}', project[-1])
    with closing(sqlite3.connect(original)) as source:
        source.executescript(legacy_tables())
        source.execute("INSERT INTO projects VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", project)
        source.execute("INSERT INTO client_responses VALUES (?, ?, ?, ?, ?)", response)
        source.commit()
        with closing(sqlite3.connect(backup)) as target:
            source.backup(target)

    original_bytes = original.read_bytes()
    migrate(backup)
    migrate(backup)
    assert original.read_bytes() == original_bytes
    with closing(sqlite3.connect(backup)) as db:
        assert db.execute("SELECT * FROM projects").fetchone() == (*project, None)
        assert db.execute("SELECT * FROM client_responses").fetchone() == response
        assert db.execute("PRAGMA index_info(ix_projects_owner_id)").fetchone()[2] == "owner_id"
        db.execute("UPDATE projects SET owner_id = ? WHERE id = ?", ("a" * 64, project[0]))
        db.commit()

    migrate(backup)
    with closing(sqlite3.connect(backup)) as db:
        assert db.execute("SELECT owner_id FROM projects").fetchone() == ("a" * 64,)


def test_migration_rejects_missing_database_without_creating_it(tmp_path):
    missing = tmp_path / "missing.sqlite"
    with pytest.raises(FileNotFoundError):
        migrate(missing)
    assert not missing.exists()


def test_migration_rolls_back_if_index_has_wrong_definition(tmp_path):
    database = tmp_path / "bad-index.sqlite"
    with closing(sqlite3.connect(database)) as db:
        db.executescript(legacy_tables())
        db.execute("CREATE INDEX ix_projects_owner_id ON projects (title)")
        db.commit()

    with pytest.raises(ValueError, match="ownership index"):
        migrate(database)
    with closing(sqlite3.connect(database)) as db:
        assert "owner_id" not in {row[1] for row in db.execute("PRAGMA table_info(projects)")}
