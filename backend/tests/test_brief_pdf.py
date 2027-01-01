import base64
import re
import zlib

import pytest

from app.models.project import ClientResponse, Project
from app.routes import briefs
from app.services.brief_pdf import render_brief_pdf
from test_briefs import (
    INVALID_REVISION, analysis, assert_conflict, confirm, generate, get_brief, harness, requirement,
    revisions, save, seed,
)


def _download(client, url, current=None, **overrides):
    current = get_brief(client, url) if current is None else current
    return client.get(url + "/brief/pdf", params={**revisions(current), **overrides})


def _streams(pdf):
    decoded = []
    for match in re.finditer(rb"/Length\s+(\d+)[^>]*>>\s*stream\r?\n", pdf):
        length = int(match[1])
        data = pdf[match.end():match.end() + length]
        # Some ReportLab dictionaries place the filters before the length.
        filters = pdf[pdf.rfind(b"<<", 0, match.start()):match.end()]
        if b"/ASCII85Decode" in filters:
            data = base64.a85decode(data, adobe=True)
        if b"/FlateDecode" in filters:
            data = zlib.decompress(data)
        decoded.append(data)
    return b"\n".join(decoded)


def _pdf(response):
    assert response.status_code == 200, response.text[:300]
    assert response.headers["Content-Type"] == "application/pdf"
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.content.startswith(b"%PDF-")
    assert response.content.rstrip().endswith(b"%%EOF")
    return _streams(response.content)


def test_draft_export_headers_and_optional_sections(harness):
    client, factory = harness
    url = seed(factory, original="Archive pilot")
    draft = generate(client, url).json()
    response = _download(client, url, draft)
    content = _pdf(response)
    assert response.headers["Content-Disposition"] == 'attachment; filename="briefready-archive-pilot.pdf"'
    assert b"BriefReady" in content
    assert b"DRAFT" in content
    assert b"Original client request" in content
    assert b"Archive pilot" in content
    assert b"Readiness and confirmation" in content
    assert b"Page 1" in content
    assert b"PDF generated" in content
    assert b"(Budget)" not in content
    assert b"(Execution Blueprint summary)" not in content
    assert b"Confirmed scope)" not in content


def test_finalized_pdf_keeps_user_authored_notes_separate(harness):
    client, factory = harness
    url = seed(factory, original="Archive pilot")
    confirm(client, url)
    finalized = generate(client, url).json()
    edited = save(client, url, finalized, {"objective_notes": "Review with the delivery lead."}).json()
    content = _pdf(_download(client, url, edited))
    assert b"FINALIZED" in content
    assert b"Confirmed scope" in content
    assert b"User-authored notes" in content
    assert b"These notes sit outside client-confirmed scope." in content
    assert b"Review with the delivery lead." in content
    assert get_brief(client, url) == edited


def test_unknown_project_and_missing_brief(harness):
    client, factory = harness
    query = {"expected_source_revision": INVALID_REVISION, "expected_edit_revision": INVALID_REVISION}
    unknown = client.get("/api/projects/unknown/brief/pdf", params=query)
    assert unknown.status_code == 404
    assert unknown.headers["Cache-Control"] == "no-store"
    for inspected in (None, True):
        url = seed(factory, original="Archive pilot", stored_analysis=inspected)
        assert_conflict(client.get(url + "/brief/pdf", params=query), "brief_not_generated")


@pytest.mark.parametrize("invalid", [
    {}, {"expected_source_revision": "invalid", "expected_edit_revision": INVALID_REVISION},
    {"expected_source_revision": INVALID_REVISION, "expected_edit_revision": "invalid"},
])
def test_revisions_are_required_and_validated(harness, invalid):
    client, factory = harness
    url = seed(factory, original="Archive pilot")
    assert client.get(url + "/brief/pdf", params=invalid).status_code == 422


def test_refuses_both_old_source_tokens_and_stale_saved_snapshots(harness):
    client, factory = harness
    url = seed(factory, original="Archive pilot")
    draft = generate(client, url).json()
    assert_conflict(_download(client, url, draft, expected_source_revision=INVALID_REVISION),
                    "source_revision_conflict")
    confirm(client, url)
    assert_conflict(_download(client, url, draft), "source_revision_conflict")
    assert_conflict(_download(client, url), "source_revision_conflict")


def test_download_rejects_an_older_edit_revision(harness):
    client, factory = harness
    url = seed(factory, original="Archive pilot")
    draft = generate(client, url).json()
    saved = save(client, url, draft, {"overview_notes": "New note"}).json()
    assert_conflict(_download(client, url, draft), "edit_revision_conflict")
    assert b"New note" in _pdf(_download(client, url, saved))


@pytest.mark.parametrize("legacy,status,code", [
    ("Earlier document", 409, "brief_not_generated"),
    ("BRIEFREADY_STRUCTURED_BRIEF\nprivate invalid storage", 500, "invalid_brief_storage"),
])
def test_legacy_and_corrupt_storage_never_export(harness, legacy, status, code):
    client, factory = harness
    url = seed(factory, original="Archive pilot", legacy=legacy)
    result = client.get(url + "/brief/pdf", params={
        "expected_source_revision": INVALID_REVISION, "expected_edit_revision": INVALID_REVISION,
    })
    assert result.status_code == status
    assert result.json()["detail"]["code"] == code
    assert result.headers["Cache-Control"] == "no-store"
    assert "private invalid storage" not in result.text
    with factory() as db:
        assert db.get(Project, url.rsplit("/", 1)[-1]).brief == legacy


def test_pagination_handles_long_unbroken_text_and_clarification_history(harness):
    client, factory = harness
    original = "Archive pilot\n\n" + ("VeryLongUnbrokenSegment" * 450) + "\nEnd of original request"
    url = seed(factory, original=original)
    project_id = url.rsplit("/", 1)[-1]
    with factory.begin() as db:
        for round_number in range(1, 16):
            db.add(ClientResponse(
                project_id=project_id,
                round_number=round_number,
                answers={
                    "processing_state": "failed",
                    "answers": [{"question_id": "Q-export", "question_snapshot": {"text": "Export formats?"},
                                 "value": "Archived text " * 25, "requirement_ids": ["R1"]}],
                },
            ))
    draft = generate(client, url).json()
    response = _download(client, url, draft)
    content = _pdf(response)
    assert len(re.findall(rb"/Type\s*/Page\b", response.content)) >= 4
    assert b"Page 4" in content
    assert b"End of original request" in content
    assert b"Clarification history at generation" in content
    assert b"Round 15" in content
    assert b"Analysis potentially outdated" in content


def test_embeds_rupee_and_unicode_punctuation(harness):
    client, factory = harness
    url = seed(factory, original="Archive pilot\nCafé — “Archive”\nBudget: ₹50,000")
    draft = generate(client, url).json()
    content = _pdf(_download(client, url, draft))
    for code in ("20B9", "2014", "201C", "201D", "00E9"):
        assert re.search(rb"<[A-Fa-f0-9]+>\s*<" + code.encode() + rb">", content, re.IGNORECASE), code


@pytest.mark.parametrize("analysis_case", ["confirmed", "omitted", "unclear_and_missing"])
def test_budget_and_timeline_sections_follow_saved_analysis(harness, analysis_case):
    client, factory = harness
    budget = "Budget: ₹50,000"
    deadline = "Deadline: 2027-06-01"
    original = f"Archive pilot\n{budget}\n{deadline}"
    requirements = [requirement("R1", "Archive pilot", "Deliverables", "Archive pilot")]

    if analysis_case == "confirmed":
        requirements.extend([
            requirement("R2", "Budget", "Budget", budget),
            requirement("R3", "Deadline", "Timeline", deadline),
        ])
    elif analysis_case == "unclear_and_missing":
        budget = "Budget may be ₹50,000."
        original = f"Archive pilot\n{budget}"
        requirements.extend([
            requirement("R2", "Budget", "Budget", budget, status="unclear"),
            requirement("R3", "Deadline", "Timeline", status="missing"),
        ])

    url = seed(factory, original=original, stored_analysis=analysis(requirements))
    draft = generate(client, url).json()
    snapshot = draft["brief"]["snapshot"]
    content = _pdf(_download(client, url, draft))
    assert snapshot["original_request"] == original
    has_confirmed_constraints = analysis_case == "confirmed"
    # Unresolved requirement rows can also contain these words at body size.
    for heading in (b"Budget", b"Timeline"):
        section_heading = rb"13 Tf[^\r\n]*\(" + heading + rb"\) Tj"
        assert bool(re.search(section_heading, content)) is has_confirmed_constraints
    if has_confirmed_constraints:
        assert snapshot["budget"][0]["text"] == budget
        assert snapshot["timeline"][0]["text"] == deadline
        assert all(snapshot[section][0]["provenance"] == "client_evidence" for section in ("budget", "timeline"))
    else:
        assert snapshot["budget"] == snapshot["timeline"] == []
        if analysis_case == "unclear_and_missing":
            assert [item["id"] for item in snapshot["requirements"]["unclear"]] == ["R2"]
            assert [item["id"] for item in snapshot["requirements"]["missing"]] == ["R3"]


def test_literal_markup_cannot_activate_pdf_resources(harness):
    client, factory = harness
    raw = 'Archive pilot\n<img src="file:///unused.png"/>\n<a href="https://invalid.example/">literal</a>'
    url = seed(factory, original=raw)
    response = _download(client, url, generate(client, url).json())
    content = _pdf(response)
    # An escaped bracket can occupy a separate PDF text operator.
    printed = b"".join(re.findall(rb"\(([^()\\]*)\) Tj", content))
    assert b'<img src="file:///unused.png"/>' in printed
    assert b'<a href="https://invalid.example/">literal</a>' in printed
    assert b"/Subtype /Image" not in response.content
    assert b"/URI" not in response.content


def test_unsupported_characters_return_a_safe_error_instead_of_garbled_text(harness):
    client, factory = harness
    url = seed(factory, original="Archive pilot\nArabic shaping: العربية")
    response = _download(client, url, generate(client, url).json())
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "pdf_unsupported_text"
    assert "U+06" in response.json()["detail"]["message"]
    assert "العربية" not in response.text
    assert response.headers["Cache-Control"] == "no-store"


def test_filename_is_bounded_ascii_and_cannot_inject_headers(harness):
    client, factory = harness
    url = seed(factory, original="Archive pilot")
    with factory.begin() as db:
        db.get(Project, url.rsplit("/", 1)[-1]).title = '../"Café"\r\nX-Injected: yes ' + "X" * 100
    response = _download(client, url, generate(client, url).json())
    _pdf(response)
    disposition = response.headers["Content-Disposition"]
    assert re.fullmatch(r'attachment; filename="briefready-[a-z0-9-]{1,72}\.pdf"', disposition)
    assert disposition.startswith('attachment; filename="briefready-cafe-x-injected-yes-')
    assert response.headers.get("X-Injected") is None


def test_render_failure_has_generic_error_and_leaves_brief_unchanged(harness, monkeypatch):
    client, factory = harness
    url = seed(factory, original="Archive pilot")
    document = generate(client, url).json()

    def fail_render(_):
        raise RuntimeError("Internal PDF renderer path")

    monkeypatch.setattr(briefs, "render_brief_pdf", fail_render)
    response = _download(client, url, document)
    assert response.status_code == 500
    assert response.json()["detail"]["code"] == "pdf_generation_failed"
    assert "Internal PDF renderer path" not in response.text
    assert response.headers["Cache-Control"] == "no-store"
    assert get_brief(client, url) == document


def test_pdf_snapshot_is_read_only_and_releases_database_before_rendering(harness, monkeypatch):
    client, factory = harness
    url = seed(factory, original="Archive pilot")
    confirm(client, url)
    document = generate(client, url).json()

    def project_values():
        with factory() as db:
            project = db.get(Project, document["project_id"])
            return project.brief, project.updated_at, project.blueprint, project.readiness_score

    before = project_values()

    def render_without_db_lock(snapshot):
        with factory.kw["bind"].connect() as connection:
            # An exclusive transaction cannot start with a read snapshot still open.
            connection.exec_driver_sql("BEGIN EXCLUSIVE")
            connection.rollback()
        assert snapshot.edit_revision == document["edit_revision"]
        return render_brief_pdf(snapshot)

    monkeypatch.setattr(briefs, "render_brief_pdf", render_without_db_lock)
    _pdf(_download(client, url, document))
    assert project_values() == before
    assert get_brief(client, url) == document
