"""Add database-backed response idempotency."""

from alembic import op
import sqlalchemy as sa

revision = "0002_response_idempotency"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "client_responses",
        sa.Column("idempotency_key", sa.Text(), nullable=True)
    )

    connection = op.get_bind()
    responses = sa.table(
        "client_responses",
        sa.column("id", sa.String()),
        sa.column("project_id", sa.String()),
        sa.column("answers", sa.JSON()),
        sa.column("idempotency_key", sa.Text()),
    )

    seen = set()

    for row in connection.execute(sa.select(responses)).mappings():
        key = (row["answers"] or {}).get("idempotency_key")

        if key is None:
            continue

        if not isinstance(key, str):
            raise ValueError("Invalid legacy idempotency key")

        identity = (row["project_id"], key)

        if identity in seen:
            raise ValueError("Duplicate legacy idempotency keys")

        seen.add(identity)

        connection.execute(
            responses.update()
            .where(responses.c.id == row["id"])
            .values(idempotency_key=key)
        )

    with op.batch_alter_table("client_responses") as batch:
        batch.create_unique_constraint(
            "uq_response_project_idempotency",
            ["project_id", "idempotency_key"]
        )


def downgrade():
    raise RuntimeError("Restore a verified backup instead.")
