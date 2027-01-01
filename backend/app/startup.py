
from pathlib import Path

from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import inspect

from app.deployment_config import production_mode
from app.database import Base


def prepare_database(engine):
    dialect = engine.dialect.name

    if production_mode() and dialect != "postgresql":
        raise RuntimeError("Production requires PostgreSQL.")

    if dialect == "sqlite":
        inspector = inspect(engine)
        existing = set(inspector.get_table_names())
        required = set(Base.metadata.tables)

        if not existing.intersection(required):
            Base.metadata.create_all(bind=engine)
    else:
        backend = Path(__file__).resolve().parent.parent
        config = Config(str(backend / "alembic.ini"))
        scripts = ScriptDirectory.from_config(config)

        with engine.connect() as connection:
            current = set(
                MigrationContext.configure(connection).get_current_heads()
            )
            expected = set(scripts.get_heads())

        if current != expected:
            raise RuntimeError(
                "Database migrations are incomplete. Run Alembic upgrade head."
            )

    inspector = inspect(engine)

    for name, table in Base.metadata.tables.items():
        if not inspector.has_table(name):
            raise RuntimeError("Required database tables are missing.")

        actual = {column["name"] for column in inspector.get_columns(name)}
        required = {column.name for column in table.columns}

        if not required.issubset(actual):
            raise RuntimeError("Database schema upgrade required.")

    expected_columns = {"project_id", "idempotency_key"}

    unique_constraints = inspector.get_unique_constraints("client_responses")
    unique_indexes = [
        index for index in inspector.get_indexes("client_responses")
        if index.get("unique")
    ]

    if not any(
        set(item.get("column_names") or []) == expected_columns
        for item in unique_constraints + unique_indexes
    ):
        raise RuntimeError("Response idempotency migration required.")
