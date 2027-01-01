from alembic import context
from app.database import Base, engine
from app.models import project

target_metadata = Base.metadata

def run_migrations_online():
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()

if context.is_offline_mode():
    raise RuntimeError("Use online migrations for BriefReady.")
else:
    run_migrations_online()
