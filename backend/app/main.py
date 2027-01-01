from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.database import Base, engine
from app.models import project
from app.routes.briefs import router as briefs_router
from app.routes.projects import router as projects_router
from app.routes.clarifications import router as clarifications_router
from app.routes.confirmation import router as confirmation_router

@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield

app = FastAPI(
    title="BriefReady API",
    description="AI-powered Project Requirement Analysis and Planning System",
    version="0.1.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)

app.include_router(projects_router)
app.include_router(clarifications_router)
app.include_router(confirmation_router)
app.include_router(briefs_router)

@app.get("/")
def root():
    return {"application": "BriefReady", "version": "0.1.0"}

@app.get("/api/health")
def health():
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))

    return {
        "status": "healthy",
        "database": "connected"
    }

from app.routes.blueprints import router as blueprint_router

app.include_router(blueprint_router)
