from contextlib import closing
"""Upgrade an existing SQLite database after creating a backup."""

import argparse
import sqlite3
import json
from pathlib import Path
from datetime import datetime, timezone


def upgrade(database):
    database = Path(database).resolve()

    if not database.is_file():
        raise FileNotFoundError(database)

    backup = database.with_name(
        database.name + "." +
        datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S%f") +
        ".backup"
    )

    with closing(sqlite3.connect(database)) as db, db:
        with closing(sqlite3.connect(backup)) as target:
            db.backup(target)

        db.execute("BEGIN IMMEDIATE")

        columns = {
            row[1] for row in
            db.execute("PRAGMA table_info(client_responses)")
        }

        if not columns:
            raise RuntimeError("Missing client_responses table")

        if "idempotency_key" not in columns:
            db.execute(
                "ALTER TABLE client_responses "
                "ADD COLUMN idempotency_key TEXT"
            )

        for row_id, answers in db.execute(
            "SELECT id, answers FROM client_responses"
        ).fetchall():
            key = json.loads(answers).get("idempotency_key")

            if key is not None and not isinstance(key, str):
                raise ValueError("Invalid legacy idempotency key")

            db.execute(
                "UPDATE client_responses "
                "SET idempotency_key = ? WHERE id = ?",
                (key, row_id)
            )

        db.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS "
            "uq_response_project_idempotency "
            "ON client_responses(project_id, idempotency_key)"
        )

        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"

        if db.execute("PRAGMA foreign_key_check").fetchall():
            raise RuntimeError("Foreign key validation failed")

        db.commit()

    return backup


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--database", required=True)
    args = parser.parse_args()
    print("Backup:", upgrade(args.database))
    print("Legacy upgrade: PASS")
