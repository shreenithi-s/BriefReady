# BriefReady

AI-powered Project Requirement Analysis and Planning System.

## Technology Stack

- Frontend: Next.js, React, TypeScript, Tailwind CSS
- Backend: FastAPI and Python
- AI: Gemini API
- Database: SQLite and SQLAlchemy
- Knowledge Base: JSON templates
- PDF Generation: ReportLab

## Current Progress

Phase 1: Environment setup - Complete
Phase 2: FastAPI and database - Complete
Phase 3: Gemini integration - Pending

Read docs/PROGRESS.md before making changes.

## Prerequisites

- Git
- Node.js 24
- Python 3.14

## Local Setup - Windows PowerShell

Run from the project root:

    npm.cmd --prefix frontend ci
    python -m venv backend/.venv
    .\backend\.venv\Scripts\python.exe -m pip install -r backend/requirements-lock.txt

## Start Backend

    Set-Location backend
    .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000

Backend: http://127.0.0.1:8000
API documentation: http://127.0.0.1:8000/docs

## Start Frontend

Open a separate PowerShell window at the project root:

    npm.cmd --prefix frontend run dev

Frontend: http://localhost:3000

## Run Backend Tests

From the backend directory:

    .\.venv\Scripts\python.exe -m pytest tests -v

## Mandatory Product Rules

- Readiness Score measures requirement completeness only.
- Never use arbitrary readiness thresholds.
- Resolve all applicable missing, unclear and conflicting requirements.
- Never invent client requirements.
- Generate targeted clarification questions and reanalyse responses.
- Unlock the final Execution Blueprint only after all required information is resolved.
- Obtain user approval for UI/UX design before frontend implementation.

## Collaboration Rules

- Pull the latest changes before starting work.
- Work on separate feature branches.
- Never commit API keys or private database files.
- Test changes before submitting a pull request.
- Update docs/PROGRESS.md after completing a feature.
