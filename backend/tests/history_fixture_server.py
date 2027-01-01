"""Loopback-only backend for integration and browser tests with a disposable database."""

import argparse
import ipaddress
import json
import socket
import sys
from pathlib import Path
from types import ModuleType


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--ready", type=Path)
    parser.add_argument("--audit", type=Path)
    args = parser.parse_args()

    database_path = args.database.resolve()
    backend = Path(__file__).resolve().parents[1]
    # The runner is test-only, and must never accept the application's real database.
    if database_path.is_relative_to(backend / "data"):
        parser.error("Choose a disposable SQLite path outside backend/data")
    sys.path.insert(0, str(backend))

    def loopback_only(operation):
        def guarded(connection, address):
            if isinstance(address, tuple):
                host = address[0]
                if host != "localhost" and not ipaddress.ip_address(host).is_loopback:
                    raise AssertionError("External connections are blocked in history verification")
            return operation(connection, address)
        return guarded

    socket.socket.connect = loopback_only(socket.socket.connect)
    socket.socket.connect_ex = loopback_only(socket.socket.connect_ex)
    mock_config = ModuleType("app.config")
    mock_config.GEMINI_API_KEY = ""
    mock_config.GEMINI_MODEL = ""
    sys.modules["app.config"] = mock_config

    import uvicorn
    from fastapi.middleware.cors import CORSMiddleware
    from sqlalchemy import create_engine

    from app import database
    from app.analysis_schemas import ProjectAnalysis
    from app.blueprint_schemas import BlueprintPlan
    from app.routes import blueprints, clarifications, projects

    def record_call(action):
        if args.audit:
            with args.audit.open("a", encoding="utf-8") as file:
                file.write(action + "\n")

    def mock_requirements(original, format_value=None):
        first_line = next(line.strip() for line in original.splitlines() if line.strip())
        return ProjectAnalysis.model_validate({
            "project_type": "Research archive",
            "domain": "Coastal field notes",
            "summary": "Create a searchable archive for field notes and exports.",
            "requirements": [
                {
                    "id": "R1", "name": "Searchable archive", "category": "Deliverables",
                    "description": "Organize the supplied field notes.",
                    "status": "confirmed", "applicability": "required", "source": "client_request",
                    "importance": "high", "evidence": [first_line], "clarification_question": None,
                },
                {
                    "id": "R2", "name": "Export format", "category": "Interoperability",
                    "description": f"Export records as {format_value}." if format_value else "Determine the export format.",
                    "status": "confirmed" if format_value else "missing", "applicability": "required",
                    "source": "client_request", "importance": "high",
                    "evidence": [format_value] if format_value else [],
                    "clarification_question": None if format_value else "Which export format should the archive use?",
                },
            ],
            "domain_uncertainties": [], "deliverables": ["Searchable archive"],
        })

    def analyze(original):
        record_call("analyze")
        return mock_requirements(original)

    def reanalyze(original, previous, history):
        record_call("reanalyze")
        latest = history[-1]
        value = latest["answers"][0]["value"]
        if value == "CSV" and latest["processing_state"] == "processing":
            raise RuntimeError("Simulated transient analysis failure")
        return mock_requirements(original, value if value == "CSV" else None)

    def blueprint(project_type, domain, scope):
        record_call("blueprint")
        ids = [item.id for item in scope]
        return BlueprintPlan.model_validate({
            "objective": "Deliver the searchable archive",
            "implementation_strategy": "Verify export with a sample collection before handover.",
            "tasks": [
                {"id": "T1", "title": "Build and verify the archive",
                 "action": "Implement the archive and check the approved export.",
                 "requirement_ids": ids, "depends_on": [], "acceptance_checks": ["A sample export opens."]}
            ],
            "milestones": [{"title": "Archive handover", "objective": "Review the output.", "task_ids": ["T1"]}],
            "deliverables": [
                {"title": "Field archive", "description": "Searchable collection with export.",
                 "requirement_ids": ids, "acceptance_criteria": ["A sample export opens."]}
            ],
            "risks": [], "recommendations": [],
        })

    projects.analyze_request = analyze
    clarifications.reanalyze = reanalyze
    blueprints.generate_blueprint = blueprint

    engine = create_engine(f"sqlite:///{database_path.as_posix()}")
    database.engine = engine
    database.SessionLocal.configure(bind=engine)
    from app import main as backend_app

    # The verification build binds to a separate loopback port.
    backend_app.app.add_middleware(
        CORSMiddleware, allow_origins=["http://127.0.0.1:3410"], allow_methods=["*"],
        allow_headers=["*"], expose_headers=["Content-Disposition"],
    )
    try:
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", args.port))
            port = listener.getsockname()[1]
            if args.ready:
                args.ready.write_text(json.dumps({"port": port}), encoding="utf-8")
            uvicorn.Server(uvicorn.Config(backend_app.app, host="127.0.0.1", port=port)).run(sockets=[listener])
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
