from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from sqlalchemy import text
from starlette.responses import JSONResponse

from app.database import Base, engine
from app.models import project
from app.protection import ProjectBodyLimit, ai_protection, safe_access_log
from app.routes.briefs import router as briefs_router
from app.routes.projects import router as projects_router
from app.routes.clarifications import router as clarifications_router
from app.routes.confirmation import router as confirmation_router

@asynccontextmanager
async def lifespan(app: FastAPI):
    ai_protection()
    logging.getLogger("uvicorn.access").addFilter(safe_access_log)
    Base.metadata.create_all(bind=engine)
    yield

app = FastAPI(
    title="BriefReady API",
    description="AI-powered Project Requirement Analysis and Planning System",
    version="0.1.0",
    lifespan=lifespan
)

@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, error: RequestValidationError):
    if request.url.path == "/api/projects" or request.url.path.startswith("/api/projects/"):
        # Avoid returning invalid client text, unknown JSON keys or exception context.
        return JSONResponse(
            {"detail": {"code": "invalid_input", "message": "Check the request fields and input limits."}},
            status_code=422,
            headers={"Cache-Control": "no-store"},
        )
    return await request_validation_exception_handler(request, error)

@app.middleware("http")
async def prevent_project_response_caching(request: Request, call_next):
    response = await call_next(request)
    path = request.url.path
    if path == "/api/projects" or path.startswith("/api/projects/"):
        response.headers["Cache-Control"] = "no-store"
    return response

app.add_middleware(ProjectBodyLimit)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition", "Retry-After"],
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
