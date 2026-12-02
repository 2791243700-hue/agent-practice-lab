import io
import json
import zipfile

import pytest

from agent_school.runtime.demo_runtime import DemoRuntime
from conftest import create_attempt, post
from test_model_assessment import install, provider, response_for
from test_runs import run_body, start, wait_run
from test_tips import checked_profile


class CapturingDemo(DemoRuntime):
    def __init__(self):
        super().__init__()
        self.requests = []

    async def stream(self, request, invoke_tool):
        self.requests.append(request)
        async for event in super().stream(request, invoke_tool):
            yield event


def test_memory_requires_activity_revision_before_starting_run(client):
    attempt = create_attempt(client, "06-memory")
    result = post(client, "/runs", run_body(attempt), "memory-no-activity-revision")
    assert result.status_code == 422
    assert result.json()["error"]["code"] == "VALIDATION_ERROR"
    assert client.app.state.school.slot is None


def test_demo_only_requests_memory_and_formats_when_student_asks(client):
    attempt = create_attempt(client, "06-memory")
    run = start(client, attempt, "请整理这三项待办。")
    finished = wait_run(
        client, run["id"], lambda value: value["status"] in ("completed", "awaiting_approval")
    )
    assert finished["status"] == "completed"
    activity = client.get(f"/api/v1/attempts/{attempt['id']}/activity").json()
    assert activity["state"]["preference"] is None
    assert activity["state"]["initial"]["layout"] == "list"


@pytest.mark.parametrize("mode", ["demo", "live"])
def test_memory_lifecycle_uses_only_current_conversation_and_approved_preference(client, mode):
    school = client.app.state.school
    runtime = CapturingDemo()
    profile = checked_profile(client) if mode == "live" else None
    if profile:
        school.runs.runtime = runtime
    else:
        school.runs.demo = runtime
    attempt = create_attempt(client, "06-memory", mode=mode)
    url = f"/attempts/{attempt['id']}/activity"

    def send(prompt, key):
        return start(client, attempt, prompt, key, profile["id"] if profile else None)

    def view():
        response = client.get("/api/v1" + url)
        assert response.status_code == 200, response.text
        return response.json()

    def action(kind, key, expected=None):
        return post(
            client,
            url + "/actions",
            {
                "expected_revision": view()["revision"] if expected is None else expected,
                "action": {"kind": kind},
            },
            key,
        )

    def decide(run, decision):
        waiting = wait_run(client, run["id"], lambda value: value["status"] == "awaiting_approval")
        approval = waiting["pending_approval"]
        assert approval["tool_name"] == "remember_preference"
        response = post(client, f"/approvals/{approval['id']}/decision", {"decision": decision})
        assert response.status_code == 200, response.text
        return wait_run(client, run["id"])

    assert view()["state"]["session"] == 1
    first = send("以后按截止日期排序，只在本次使用表格。", "memory-denied-run")
    assert decide(first, "deny")["status"] == "completed"
    assert view()["state"]["preference"] is None
    assert action("start_session", "cannot-start-yet").status_code == 422

    approved = send("请记住排序偏好，本次用表格。", "memory-approved-run")
    assert decide(approved, "approve")["status"] == "completed"
    remembered = view()
    assert remembered["state"]["preference"] == {
        "key": "todo_order",
        "value": "due_date_asc",
        "run_id": approved["id"],
    }
    assert remembered["state"]["initial"]["layout"] == "table"
    other = create_attempt(client, "06-memory", key="memory-separate-attempt")
    independent = client.get(f"/api/v1/attempts/{other['id']}/activity").json()
    assert independent["state"]["preference"] is None

    opened = action("start_session", "open-fresh-session", remembered["revision"])
    assert opened.status_code == 200, opened.text
    assert opened.json() == action("start_session", "open-fresh-session", remembered["revision"]).json()
    stale = post(
        client,
        "/runs",
        {
            **run_body(attempt, "只在这次用表格。", profile["id"] if profile else None),
            "expected_activity_revision": remembered["revision"],
        },
        "run-from-old-session",
    )
    assert stale.status_code == 409, stale.text
    assert stale.json()["error"]["code"] == "REVISION_CONFLICT"
    assert school.slot is None
    assert len(runtime.requests) == 2
    assert action("forget_preference", "outdated-session-view", remembered["revision"]).status_code == 409
    assert action("forget_preference", "need-first-observation").status_code == 422

    second = send("请整理这三项待办。", "memory-test-recall")
    assert wait_run(client, second["id"])["status"] == "completed"
    state = view()["state"]
    assert [message.content for message in runtime.requests[-1].messages] == ["请整理这三项待办。"]
    assert state["recalled"]["layout"] == "list"
    days = [row["due_date"] for row in state["recalled"]["rows"]]
    assert days == sorted(days)
    assert state["recalled"]["preference_run_id"] == approved["id"]
    assert "本轮读取到已批准的长期偏好" in runtime.requests[-1].settings["system_instruction"]

    deleted = action("forget_preference", "remove-the-preference")
    assert deleted.status_code == 200, deleted.text
    assert deleted.json()["state"]["preference"] is None
    assert action("start_session", "open-after-deleting").status_code == 200

    third = send("请再整理这三项待办。", "memory-test-no-recall")
    assert wait_run(client, third["id"])["status"] == "completed"
    current = view()
    assert current["state"]["session"] == 3
    assert [message.content for message in runtime.requests[-1].messages] == ["请再整理这三项待办。"]
    assert current["state"]["forgotten"]["preference_run_id"] is None
    assert "本轮读取到已批准的长期偏好" not in runtime.requests[-1].settings["system_instruction"]
    assert "remember_preference" not in [tool.name for tool in runtime.requests[-1].allowed_tools]

    body = {
        "attempt_id": attempt["id"],
        "expected_attempt_revision": attempt["revision"],
        "answers": {
            "kind": "activity_review",
            "activity_revision": current["revision"],
            "explanation": "新会话沿用的是我批准保存的排序偏好。表格是临时要求，删除以后也没有再读到长期偏好。",
        },
    }
    if profile:
        assert post(client, "/submissions", body, "missing-memory-consent").status_code == 422
        body["assessment"] = {
            "profile_id": profile["id"],
            "expected_profile_revision": profile["revision"],
            "consent": True,
        }
    submissions = []

    def handle(request):
        submissions.append(request.content)
        return provider(response_for(request))

    model = install(client, school, handle)
    try:
        response = post(client, "/submissions", body, "memory-final-grade")
    finally:
        client.portal.call(model.aclose)
    assert response.status_code == 201, response.text
    result = response.json()
    assert result["evaluation_passed"] and result["passed"] is (mode == "live")
    assert len(submissions) == (1 if profile else 0)
    if submissions:
        assert b"activity:review" in submissions[0] and first["id"].encode() not in submissions[0]
    assert any(item.get("activity") == current for item in result["evidence"])

    fourth = send("换一种方式再整理待办。", "memory-after-submission")
    assert wait_run(client, fourth["id"])["status"] == "completed"
    assert view()["revision"] > current["revision"]
    historical = client.get(f"/api/v1/submissions/{result['id']}").json()
    assert any(item.get("activity") == current for item in historical["evidence"])
    exported = post(
        client,
        f"/attempts/{attempt['id']}/exports",
        {"expected_revision": attempt["revision"]},
        "memory-export",
    )
    download = client.get(f"/api/v1/exports/{exported.json()['id']}/download")
    with zipfile.ZipFile(io.BytesIO(download.content)) as archive:
        record = json.loads(archive.read("learning.json"))
    runs = {run["id"]: run for run in record["runs"]}
    assert runs[second["id"]]["snapshot"]["memory"]["preference"]["run_id"] == approved["id"]
    assert runs[third["id"]]["snapshot"]["memory"]["preference"] is None
    assert record["activity"]["state"]["preference"] is None
