import io
import json
import zipfile

import pytest

from agent_school.activities.planning import accept_plan, advance_plan, empty_plan, reveal_room_change
from agent_school.contracts import ToolCall
from agent_school.errors import AppError
from agent_school.runtime.agentscope_runtime import RuntimeFailure
from agent_school.runtime.demo_runtime import DemoRuntime
from agent_school.service import fingerprint
from conftest import create_attempt, post
from test_grading import submit
from test_model_assessment import install, provider, response_for
from test_runs import start, wait_run
from test_tips import checked_profile, generate


def steps(room="A301", *, notify_after=("reserve-room",)):
    return [
        {"id": "find-time", "depends_on": [], "target": "shared-slot"},
        {"id": "reserve-room", "depends_on": ["find-time"], "target": room},
        {"id": "notify-group", "depends_on": list(notify_after), "target": room},
    ]


def test_replan_preserves_completed_step_and_only_notifies_after_new_reservation():
    initial = accept_plan(empty_plan(), steps(), run_id="initial")
    checked = advance_plan(initial)
    changed = reveal_room_change(checked)
    revised = accept_plan(changed, steps("B204"), run_id="revision")
    reserved = advance_plan(revised)
    complete = advance_plan(reserved)
    assert initial["original"]["steps"][1]["target"] == "A301"
    assert revised["completed_steps"] == ["find-time"]
    assert complete["completed_steps"] == ["find-time", "reserve-room", "notify-group"]
    assert complete["notifications"] == ["B204"]
    assert complete["revision"] == 6


def test_room_change_must_follow_time_check_and_precede_reservation():
    initial = accept_plan(empty_plan(), steps(), run_id="initial")
    with pytest.raises(AppError):
        reveal_room_change(initial)
    checked = advance_plan(initial)
    with pytest.raises(AppError):
        advance_plan(checked)
    revised = accept_plan(reveal_room_change(checked), steps("B204"), run_id="revision")
    reserved = advance_plan(revised)
    with pytest.raises(AppError):
        reveal_room_change(reserved)
    assert reserved["completed_steps"] == ["find-time", "reserve-room"]


def test_change_blocks_execution_of_old_plan_and_invalid_revisions():
    checked = advance_plan(accept_plan(empty_plan(), steps(), run_id="initial"))
    changed = reveal_room_change(checked)
    with pytest.raises(AppError):
        advance_plan(changed)
    with pytest.raises(AppError):
        accept_plan(changed, steps(), run_id="revision")
    with pytest.raises(AppError):
        accept_plan(changed, steps("B204", notify_after=("find-time",)), run_id="revision")
    with pytest.raises(AppError):
        accept_plan(changed, steps("B204"), run_id="initial")
    assert changed["completed_steps"] == ["find-time"]
    assert changed["notifications"] == []


def test_plan_requires_unique_steps_and_valid_dependencies():
    duplicate = steps()
    duplicate[2] = duplicate[1]
    cycle = steps()
    cycle[0]["depends_on"] = ["notify-group"]
    unknown = steps()
    unknown[1]["depends_on"].append("not-a-step")
    for invalid in (duplicate, cycle, unknown):
        with pytest.raises(AppError):
            accept_plan(empty_plan(), invalid, run_id="initial")


def test_failed_turn_does_not_replace_a_completed_plan(client):
    school = client.app.state.school
    attempt = create_attempt(client, "05-planning")
    activity = f"/attempts/{attempt['id']}/activity"
    first = start(client, attempt, "请拟定汇报计划")
    assert wait_run(client, first["id"])["status"] == "completed"
    before = client.get("/api/v1" + activity).json()
    observed = []

    class InterruptedAfterProposal(DemoRuntime):
        async def stream(self, request, invoke_tool):
            proposal = await invoke_tool(
                ToolCall(id="failed-plan-call", name="propose_plan", arguments={"steps": steps()})
            )
            observed.append((proposal.status, school.planning.get(attempt["id"])))
            if proposal.status == "ok":
                raise RuntimeFailure("MODEL_TIMEOUT")
            async for event in super().stream(request, invoke_tool):
                yield event

    school.runs.demo = InterruptedAfterProposal()
    retry = start(client, attempt, "再拟一版", "failed-plan-run")
    assert wait_run(client, retry["id"])["status"] == "failed"
    assert observed == [("ok", before)]
    assert client.get("/api/v1" + activity).json() == before
    advanced = post(
        client,
        activity + "/actions",
        {"expected_revision": before["revision"], "action": {"kind": "advance_plan"}},
        "advance-prior-plan",
    )
    assert advanced.status_code == 200, advanced.text
    assert advanced.json()["state"]["completed_steps"] == ["find-time"]


def test_demo_does_not_treat_an_editable_instruction_as_a_room_change(client):
    attempt = create_attempt(client, "05-planning")
    path = "/api/v1/attempts/" + attempt["id"]
    update = client.patch(
        path,
        json={
            "expected_revision": attempt["revision"],
            "selected_file_ids": attempt["selected_file_ids"],
            "settings": {**attempt["settings"], "system_instruction": "如果教室 A301 不可用，要说明原因。"},
        },
    )
    assert update.status_code == 200, update.text
    run = start(client, update.json(), "拟定初版计划")
    assert wait_run(client, run["id"])["status"] == "completed"
    plan = client.get(path + "/activity").json()["state"]
    assert plan["original"]["steps"][1]["target"] == "A301"
    assert not plan["room_unavailable"]


def test_planning_actions_idempotency_and_frozen_submission(client):
    attempt = create_attempt(client, "05-planning")
    endpoint = f"/attempts/{attempt['id']}/activity"

    def get_activity():
        response = client.get("/api/v1" + endpoint)
        assert response.status_code == 200
        return response.json()

    def act(kind, expected, key):
        return post(
            client, endpoint + "/actions", {"expected_revision": expected, "action": {"kind": kind}}, key
        )

    assert get_activity()["revision"] == 0
    start_first = start(client, attempt, "请拟定汇报计划")
    assert wait_run(client, start_first["id"])["status"] == "completed"
    first = act("advance_plan", 1, "check-time-key")
    assert first.status_code == 200, first.text
    assert act("advance_plan", 1, "check-time-key").json() == first.json()
    assert act("reveal_room_change", 1, "stale-view-key").status_code == 409
    assert act("reveal_room_change", 2, "reveal-room-key").status_code == 200
    assert act("advance_plan", 3, "advance-without-plan").status_code == 422
    before = submit(
        client,
        attempt,
        {"kind": "activity_review", "activity_revision": 3, "explanation": "先改预约。"},
        "incomplete-planning",
    )
    assert not before["evaluation_passed"]
    second = start(client, attempt, "保留已确认时间，改用新教室。", "revise-planning-key")
    assert wait_run(client, second["id"])["status"] == "completed"
    assert act("advance_plan", 4, "reserve-room-key").status_code == 200
    assert act("advance_plan", 5, "send-notice-key").status_code == 200
    completed = get_activity()
    assert completed["state"]["notifications"] == ["B204"]
    result = submit(
        client,
        attempt,
        {
            "kind": "activity_review",
            "activity_revision": 6,
            "explanation": "A301 不可用，要重做预约；共同空档没有变。",
        },
    )
    assert result["evaluation_passed"] and not result["passed"]
    assert any(e.get("activity") == completed for e in result["evidence"])
    other = create_attempt(client, "05-planning", key="isolated-plan-key")
    independent = client.get(f"/api/v1/attempts/{other['id']}/activity").json()
    assert independent["revision"] == 0 and independent["evidence_refs"] == []
    old = client.get("/api/v1/submissions/" + before["id"]).json()
    assert old["evidence"][0]["activity"]["revision"] == 3
    export = post(client, f"/attempts/{attempt['id']}/exports", {"expected_revision": 1}, "planning-export")
    assert export.status_code == 201, export.text
    download = client.get(f"/api/v1/exports/{export.json()['id']}/download")
    with zipfile.ZipFile(io.BytesIO(download.content)) as archive:
        learning = json.loads(archive.read("learning.json"))
    assert learning["activity"] == completed
    assert any(e.get("activity") == completed for s in learning["submissions"] for e in s["evidence"])


def test_planning_live_assessment_checks_evidence_before_calling_model(client):
    school = client.app.state.school
    profile = checked_profile(client)
    school.runs.runtime = DemoRuntime()
    attempt = create_attempt(client, "05-planning", mode="live")
    endpoint = f"/attempts/{attempt['id']}/activity/actions"
    body = {
        "attempt_id": attempt["id"],
        "expected_attempt_revision": attempt["revision"],
        "answers": {
            "kind": "activity_review",
            "activity_revision": 0,
            "explanation": "A301 不可用，需替换预约后再通知。已核对的共同空档可保留。",
        },
        "assessment": {
            "profile_id": profile["id"],
            "expected_profile_revision": profile["revision"],
            "consent": True,
        },
    }
    requests = []

    def handle(request):
        requests.append(request.content)
        return provider(response_for(request))

    model = install(client, school, handle)
    try:
        result = post(client, "/submissions", body, "planning-too-early")
        assert result.status_code == 201, result.text
        assert result.json()["model_assessment"]["status"] == "skipped"
        assert not requests

        unrelated = start(client, attempt, "一会儿再重新拟定", "planning-discarded-draft", profile["id"])
        assert wait_run(client, unrelated["id"])["status"] == "completed"

        for run_index, actions in enumerate(
            [[(2, "advance_plan"), (3, "reveal_room_change")], [(5, "advance_plan"), (6, "advance_plan")]]
        ):
            run = start(client, attempt, "拟定或修改计划", f"planning-live-round-{run_index}", profile["id"])
            assert wait_run(client, run["id"])["status"] == "completed"
            for rev, kind in actions:
                response = post(
                    client,
                    endpoint,
                    {"expected_revision": rev, "action": {"kind": kind}},
                    f"planning-live-action-{rev}",
                )
                assert response.status_code == 200, response.text
        body["answers"]["activity_revision"] = 7
        result = post(client, "/submissions", body, "planning-finished")
        assert result.status_code == 201, result.text
        assert result.json()["passed"]
        assert post(client, "/submissions", body, "planning-finished").json() == result.json()
        assert len(requests) == 1 and b"activity:review" in requests[0]
        assert unrelated["id"].encode() not in requests[0]
    finally:
        client.portal.call(model.aclose)


def test_planning_tips_use_questions_without_model_or_old_answers(client, monkeypatch):
    school = client.app.state.school
    profile = checked_profile(client)
    attempt = create_attempt(client, "05-planning")
    run = start(client, attempt, "为小组汇报拟定计划。")
    wait_run(client, run["id"])

    async def unexpected_model(*args, **kwargs):
        pytest.fail("第五关提示不应调用模型")

    monkeypatch.setattr(school.tips, "request_model", unexpected_model)
    endpoint = f"/attempts/{attempt['id']}/activity/actions"
    for revision, kind in [(1, "advance_plan"), (2, "reveal_room_change")]:
        assert (
            post(
                client,
                endpoint,
                {"expected_revision": revision, "action": {"kind": kind}},
                f"planning-question-{revision}",
            ).status_code
            == 200
        )
    revised = start(client, attempt, "换一个教室", "revised-tips-run")
    wait_run(client, revised["id"])
    path = f"/api/v1/runs/{revised['id']}/tips"
    old_answer = "共同空档保留，预约和通知改到 B204。"
    previous = {
        "run_id": revised["id"],
        "attempt_id": attempt["id"],
        "profile_id": profile["id"],
        "model": profile["model"],
        "created_at": revised["created_at"],
        "assessment": "已生成建议。",
        "gaps": [],
        "next_steps": [old_answer],
        "evidence": [],
        "usage": {"model_calls": 1, "input_tokens": 20, "output_tokens": 10},
        "context_truncated": False,
    }
    school.store.put("tips", revised["id"], previous)
    old_key = "previous-tips-request"
    old_body = {"profile_id": profile["id"], "expected_profile_revision": profile["revision"]}
    school.store.put(
        "idempotency",
        fingerprint(["local-owner", "POST", path, old_key]),
        {"digest": fingerprint(old_body), "status": 200, "body": previous},
    )
    response = client.get(path)
    assert response.status_code == 200, response.text
    tips = response.json()["tips"]
    assert tips["model"] is None and tips["profile_id"] is None
    assert tips["usage"]["model_calls"] == 0
    assert "___" in " ".join(tips["next_steps"])
    assert "B204" not in json.dumps(tips, ensure_ascii=False)
    assert generate(client, revised, profile).json() == tips
    assert generate(client, revised, profile, key=old_key).json() == tips

    old_run = client.get(f"/api/v1/runs/{run['id']}/tips").json()["tips"]
    assert "计划预演" in old_run["assessment"]
    assert old_run != tips
    export = post(
        client, f"/attempts/{attempt['id']}/exports", {"expected_revision": 1}, "planning-tips-export"
    )
    download = client.get(f"/api/v1/exports/{export.json()['id']}/download")
    with zipfile.ZipFile(io.BytesIO(download.content)) as archive:
        summary = archive.read("学习摘要.md").decode()
    assert old_answer not in summary and "___" in summary
