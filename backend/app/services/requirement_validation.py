import hashlib
import re

from app.analysis_schemas import ProjectAnalysis
from app.services.decision_deduplication import canonicalize_decisions


def normalize_text(value):
    return re.sub(r"\W+", " ", value.lower()).strip()


def normalize_requirement(item):
    data = item.model_dump()
    if data["status"] == "unclear" and not data["evidence"]:
        data["status"] = "missing"
    if data["source"] != "client_request" and not data["evidence"] and data["applicability"] == "required":
        data["applicability"] = "undetermined"
    if data["status"] == "missing":
        data["evidence"] = []
    return data


def refine_analysis(draft, reviewed, original_request):
    """Keep identities; semantic equivalence belongs in question metadata."""
    requirements = []
    by_id = {}
    # Alias records are created by this validator, never trusted from model output.
    aliases = {}
    canonical_by_signature = {}

    def add(item):
        data = normalize_requirement(item)
        signature = (data["category"].casefold().strip(), data["name"].casefold().strip(),
                     data["description"].casefold().strip(),
                     (data["clarification_question"] or "").casefold().strip(),
                     data["status"], data["applicability"], data["source"], data["importance"])
        existing = by_id.get(data["id"])
        if existing is not None:
            old_words = set(normalize_text(existing["name"] + " " + existing["description"]).split())
            new_words = set(normalize_text(data["name"] + " " + data["description"]).split())
            overlap = len(old_words & new_words) / max(1, len(old_words | new_words))
            if overlap < 0.08:
                data["id"] = "REQ-" + hashlib.sha256(
                    (data["name"] + "|" + data["description"]).encode("utf-8")
                ).hexdigest()[:16]
                while data["id"] in by_id:
                    data["id"] += "X"
                existing = None
        if existing is None:
            canonical_id = canonical_by_signature.get(signature)
            if canonical_id and canonical_id != data["id"]:
                aliases[data["id"]] = canonical_id
                canonical = by_id[canonical_id]
                canonical["evidence"] = list(dict.fromkeys(canonical["evidence"] + data["evidence"]))
                return
            by_id[data["id"]] = data
            requirements.append(data)
            canonical_by_signature[signature] = data["id"]
        else:
            # Same identity: keep the review's fields while retaining valid
            # exact evidence already present in the draft.
            evidence = list(dict.fromkeys(existing["evidence"] + data["evidence"]))
            existing.update(data)
            existing["evidence"] = evidence

    for item in reviewed.requirements:
        add(item)
    for item in draft.requirements:
        if item.id in by_id or item.status == "confirmed" or not item.clarification_question:
            continue
        if any(quote not in original_request for quote in item.evidence):
            continue
        add(item)

    uncertainties = list(dict.fromkeys(
        item.strip() for item in reviewed.domain_uncertainties + draft.domain_uncertainties
        if item and item.strip()
    ))
    question_texts = {normalize_text(item["clarification_question"] or "") for item in requirements}
    for uncertainty in uncertainties:
        if normalize_text(uncertainty) in question_texts:
            continue
        question = uncertainty if uncertainty.endswith("?") else "Could you clarify this project decision: " + uncertainty.rstrip(".") + "?"
        identity = "DOMAIN-" + hashlib.sha256(uncertainty.encode("utf-8")).hexdigest()[:12]
        if identity in by_id:
            continue
        data = {
            "id": identity,
            "category": "Domain clarification",
            "name": uncertainty,
            "description": "A domain-specific decision requiring client clarification.",
            "status": "missing",
            "applicability": "undetermined",
            "source": "ai_discovery",
            "importance": "medium",
            "evidence": [],
            "clarification_question": question,
        }
        by_id[identity] = data
        requirements.append(data)
        question_texts.add(normalize_text(question))

    result = reviewed.model_dump()
    result["requirements"] = requirements
    result["domain_uncertainties"] = uncertainties
    result["clarification_groups"] = []
    result["requirement_aliases"] = aliases
    return canonicalize_decisions(ProjectAnalysis.model_validate(result))
