import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, sessionmaker

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DATA_DIR = BASE_DIR / "data"

def get_database_url():
    configured = os.getenv("DATABASE_URL", "").strip()

    if configured:
        if configured.startswith("postgres://"):
            configured = configured.replace(
                "postgres://", "postgresql+psycopg://", 1
            )
        elif configured.startswith("postgresql://"):
            configured = configured.replace(
                "postgresql://", "postgresql+psycopg://", 1
            )
        return configured

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{(DATA_DIR / 'briefready.db').as_posix()}"

DATABASE_URL = get_database_url()

def build_engine(database_url):
    url = make_url(database_url)

    if url.get_backend_name() == "sqlite":
        return create_engine(
            url,
            connect_args={"check_same_thread": False}
        )

    if url.get_backend_name() == "postgresql":
        return create_engine(
            url,
            pool_pre_ping=True
        )

    raise ValueError("Unsupported database backend")

engine = build_engine(DATABASE_URL)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    expire_on_commit=False
)

class Base(DeclarativeBase):
    pass

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
