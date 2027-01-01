import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

import httpx

from test_brief_pdf import _streams


ORIGINAL = "  Archive coastal field notes — café records.\r\nBudget: ₹50,000\n  "
FIXTURE_SERVER = Path(__file__).with_name("history_fixture_server.py")


@contextmanager
def running_backend(directory, label):
    ready = directory / f"{label}-ready.json"
    with (directory / f"{label}.log").open("w+", encoding="utf-8") as log:
        process = subprocess.Popen(
            [
                sys.executable, "-B", str(FIXTURE_SERVER),
                "--database", str(directory / "history.sqlite"), "--ready", str(ready),
                "--audit", str(directory / "ai.log"),
            ],
            stdout=log, stderr=subprocess.STDOUT,
        )
        try:
            deadline = time.monotonic() + 18
            with httpx.Client(trust_env=False, timeout=4) as client:
                while time.monotonic() < deadline and process.poll() is None:
                    if ready.exists():
                        try:
                            port = json.loads(ready.read_text(encoding="utf-8"))["port"]
                            client.base_url = f"http://127.0.0.1:{port}"
                            if client.get("/api/health").status_code == 200:
                                break
                        except (httpx.ConnectError, json.JSONDecodeError):
                            pass
                    time.sleep(0.05)
                else:
                    log.seek(0)
                    raise AssertionError(f"History test backend never became ready:\n{log.read()}")
                yield client, process.pid
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=10)


def get(client, path):
    response = client.get(path)
    assert response.status_code == 200, response.text
    return response.json()


def post(client, path, payload=None, *, status=200):
    response = client.post(path, json=payload)
    assert response.status_code == status, response.text
    return response.json()


def create(client, title, original=ORIGINAL):
    return post(client, "/api/projects", {"title": title, "original_request": original}, status=201)


def submit(client, path, value, *, correction_of=None):
    form = get(client, path + "/clarifications")
    question, = form["questions"]
    result = post(client, path + "/responses", {
        "idempotency_key": f"history-submission-{value}",
        "form_revision": form["revision"],
        "answers": [{"question_id": question["id"], "value": value, "correction_of": correction_of}],
    }, status=202)
    return question, result


def revisions(brief):
    return {
        "expected_source_revision": brief["current_source_revision"],
        "expected_edit_revision": brief["edit_revision"],
    }


def generate(client, path):
    before = get(client, path + "/brief")
    return post(client, path + "/brief", {
        **revisions(before), "acknowledge_regeneration": before["edit_revision"] is not None,
    })


def save(client, path, brief, notes):
    return client.patch(path + "/brief", json={**revisions(brief), "narrative": {"overview_notes": notes}})


def confirm(client, path):
    before = get(client, path + "/confirmation")
    return post(client, path + "/confirmation", {"revision": before["revision"], "confirmed": True})


def assert_exports_notes(client, path, brief, expected_notes):
    response = client.get(path + "/brief/pdf", params=revisions(brief))
    assert response.status_code == 200
    assert response.headers["Content-Type"] == "application/pdf"
    assert response.content.startswith(b"%PDF-")
    assert expected_notes.encode("ascii") in _streams(response.content)


def test_history_workflow_survives_a_real_backend_restart(tmp_path):
    with running_backend(tmp_path, "first") as (client, first_pid):
        project = create(client, "Coastal Archive")
        unfinished = create(client, "Unfinished Survey", "Capture the remaining survey requirements.")
        path = f"/api/projects/{project['id']}"
        unfinished_path = f"/api/projects/{unfinished['id']}"
        assert project["original_request"] == ORIGINAL
        assert project["analysis"] is None
        assert {item["id"] for item in get(client, "/api/projects")} == {project["id"], unfinished["id"]}

        analyzed = post(client, path + "/analyze")
        assert analyzed["analysis"]["requirements"][1]["status"] == "missing"
        assert get(client, path + "/radar")["counts"]["missing"] == 1
        blocked = get(client, path + "/confirmation")
        assert blocked["eligible_for_final_confirmation"] is False
        assert client.post(path + "/confirmation", json={
            "revision": blocked["revision"], "confirmed": True,
        }).status_code == 409

        draft = generate(client, path)
        assert draft["status"] == "draft"
        saved = save(client, path, draft, "Retain these notes through regeneration.")
        assert saved.status_code == 200

        original_question, tentative = submit(client, path, "Pending selection")
        assert tentative["processing_state"] == "analyzed"
        assert get(client, path + "/brief")["status"] == "stale"
        correction_question, correction = submit(client, path, "CSV", correction_of=tentative["response_id"])
        assert correction_question["id"] == original_question["id"]
        assert correction["processing_state"] == "failed"
        pending = get(client, path + "/readiness")
        assert pending["analysis_current"] is False
        assert pending["pending_response_ids"] == [correction["response_id"]]
        assert pending["eligible_for_final_confirmation"] is False

        regenerated = generate(client, path)
        assert regenerated["status"] == "draft"
        assert regenerated["brief"]["snapshot"]["readiness"]["analysis_current"] is False
        assert regenerated["brief"]["narrative"]["overview_notes"] == "Retain these notes through regeneration."

        assert post(client, path + "/reanalyze", status=202)["processing_state"] == "analyzed"
        assert get(client, path + "/readiness")["score"] == 100
        assert get(client, path + "/confirmation")["blueprint_unlocked"] is False
        confirmation = confirm(client, path)
        assert confirmation["confirmation_state"] == "confirmed"
        finalized = generate(client, path)
        assert finalized["status"] == "finalized"
        assert finalized["brief"]["snapshot"]["blueprint_summary"] is None
        blueprint = post(client, path + "/blueprint", {"revision": confirmation["revision"]})
        assert blueprint["state"] == "generated"
        assert get(client, path + "/brief")["status"] == "stale"

        stale_pdf = client.get(path + "/brief/pdf", params=revisions(finalized))
        assert stale_pdf.status_code == 409
        assert stale_pdf.json()["detail"]["code"] == "source_revision_conflict"
        latest = generate(client, path)
        assert latest["brief"]["snapshot"]["blueprint_summary"]["revision"] == confirmation["revision"]
        assert latest["brief"]["narrative"]["overview_notes"] == "Retain these notes through regeneration."

        with ThreadPoolExecutor(max_workers=2) as workers:
            edits = list(workers.map(lambda note: save(client, path, latest, note), [
                "First editor saved the handover note.", "Second editor saved the handover note.",
            ]))
        assert sorted(response.status_code for response in edits) == [200, 409]
        winner = next(response.json() for response in edits if response.status_code == 200)
        conflict = next(response.json() for response in edits if response.status_code == 409)
        assert conflict["detail"]["code"] == "edit_revision_conflict"
        expected_notes = winner["brief"]["narrative"]["overview_notes"]
        assert_exports_notes(client, path, winner, expected_notes)

        history = get(client, path + "/responses")["responses"]
        assert [entry["round_number"] for entry in history] == [1, 2]
        assert [entry["answers"]["processing_state"] for entry in history] == ["analyzed", "analyzed"]
        old_answer, updated_answer = [entry["answers"]["answers"][0] for entry in history]
        assert old_answer["question_snapshot"]["text"] == original_question["text"]
        assert old_answer["value"] == "Pending selection"
        assert updated_answer["value"] == "CSV"
        assert updated_answer["correction_of"] == history[0]["id"]

        endpoint_paths = [
            "/api/projects", path, path + "/radar", path + "/clarifications", path + "/responses",
            path + "/readiness", path + "/confirmation", path + "/blueprint", path + "/brief",
            unfinished_path, unfinished_path + "/brief",
        ]
        stored = {endpoint: get(client, endpoint) for endpoint in endpoint_paths}
        audit = (tmp_path / "ai.log").read_text(encoding="utf-8")

    assert (tmp_path / "history.sqlite").stat().st_size > 0
    with running_backend(tmp_path, "restarted") as (client, restarted_pid):
        assert restarted_pid != first_pid
        assert {endpoint: get(client, endpoint) for endpoint in endpoint_paths} == stored
        assert_exports_notes(client, path, winner, expected_notes)
        assert (tmp_path / "ai.log").read_text(encoding="utf-8") == audit

        assert get(client, unfinished_path)["analysis"] is None
        assert get(client, unfinished_path + "/brief")["brief"] is None
        post(client, unfinished_path + "/analyze")
        assert get(client, unfinished_path + "/radar")["counts"]["missing"] == 1
        assert generate(client, unfinished_path)["status"] == "draft"
        assert get(client, path + "/brief") == winner


def test_failed_round_and_stale_brief_survive_restart(tmp_path):
    with running_backend(tmp_path, "before-failure-restart") as (client, first_pid):
        project = create(client, "Draft Archive")
        path = f"/api/projects/{project['id']}"
        post(client, path + "/analyze")
        draft = generate(client, path)
        edited = save(client, path, draft, "Keep the team's draft notes.").json()
        _, failed = submit(client, path, "CSV")
        assert failed["processing_state"] == "failed"
        stale = get(client, path + "/brief")
        assert stale["status"] == "stale"
        assert stale["edit_revision"] == edited["edit_revision"]
        failed_history = get(client, path + "/responses")

    with running_backend(tmp_path, "after-failure-restart") as (client, restarted_pid):
        assert restarted_pid != first_pid
        assert get(client, path + "/responses") == failed_history
        assert get(client, path + "/brief") == stale
        assert get(client, path + "/readiness")["analysis_current"] is False
        updated = generate(client, path)
        assert updated["status"] == "draft"
        assert updated["brief"]["narrative"]["overview_notes"] == "Keep the team's draft notes."
        assert post(client, path + "/reanalyze", status=202)["processing_state"] == "analyzed"
        assert get(client, path + "/brief")["status"] == "stale"
        assert get(client, path + "/confirmation")["eligible_for_final_confirmation"] is True
