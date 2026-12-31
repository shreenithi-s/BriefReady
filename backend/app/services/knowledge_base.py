import json
from pathlib import Path

KNOWLEDGE_BASE_DIR = (
    Path(__file__).resolve().parents[2] / "knowledge_base"
)

def load_knowledge_base():
    templates = {}

    for file in sorted(KNOWLEDGE_BASE_DIR.glob("*.json")):
        with file.open(encoding="utf-8-sig") as source:
            template = json.load(source)

        templates[template["project_type"]] = template

    if "general" not in templates:
        raise ValueError("General knowledge base is missing")

    return templates
