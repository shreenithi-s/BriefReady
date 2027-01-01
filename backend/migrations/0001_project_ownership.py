"""Add project ownership to an existing SQLite database without assigning owners."""

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path


def migrate(path: Path) -> None:
    database = path.resolve(strict=True)
    with closing(sqlite3.connect(f"{database.as_uri()}?mode=rw", uri=True)) as connection:
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            columns = {
                row[1]: row for row in connection.execute("PRAGMA table_info(projects)")
            }
            if not columns:
                raise ValueError("Expected an existing BriefReady projects table")

            owner_column = columns.get("owner_id")
            if owner_column is None:
                connection.execute("ALTER TABLE projects ADD COLUMN owner_id VARCHAR(64)")
            elif owner_column[2].upper() != "VARCHAR(64)" or owner_column[3:6] != (0, None, 0):
                raise ValueError("Existing owner_id does not match the ownership migration")

            connection.execute("CREATE INDEX IF NOT EXISTS ix_projects_owner_id ON projects (owner_id)")
            indexes = connection.execute("PRAGMA index_list(projects)").fetchall()
            index_columns = connection.execute("PRAGMA index_info(ix_projects_owner_id)").fetchall()
            if (
                not any(row[1] == "ix_projects_owner_id" and not row[2] and not row[4] for row in indexes)
                or [row[2] for row in index_columns] != ["owner_id"]
            ):
                raise ValueError("Existing ownership index does not match the migration")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, type=Path, help="Path to an existing SQLite database")
    args = parser.parse_args()
    migrate(args.database)
    print("Project ownership migration completed.")
