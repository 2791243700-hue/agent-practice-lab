from workshop_cases import Lab

CONFIG = {
    "name": "我的分工清单",
    "purpose": "把每次会议的决定整理成行动清单",
    "fields": [
        {"label": "事项", "output": "行动", "required": True},
        {"label": "负责人", "output": "分工", "required": True},
    ],
    "format": "table",
    "source": "notes",
    "check": "sources",
    "recovery": "retry_after_check",
    "approval": "each_write",
    "missing": "ask",
}
A = ["整理报告", "小青"]
B = ["检查投影", ""]


def test_harness_demands_reopen_pause_own_input_and_new_approval(client):
    lab = Lab(client, "11-engineering")
    lab.action("save_harness", config=CONFIG)
    lab.action("prepare_input", case="A", values=B, status=422)
    lab.action("prepare_input", case="A", values=A)
    lab.decide("deny")
    assert not lab.school.workspace.hashes(lab.id)
    lab.decide()
    lab.action("check_output", case="A")
    lab.action("prepare_input", case="B", values=B, status=422)
    lab.action("reopen_harness", version=1)
    lab.action("prepare_input", case="B", values=A, status=422)
    lab.action("prepare_input", case="B", values=B)
    lab.send(status=422)
    assert len(lab.school.workspace.hashes(lab.id)) == 1
    lab.action("supplement_input", values=["检查投影", "小红"])
    lab.decide()
    assert not lab.view()["ready_to_submit"]
    assert lab.action("check_output", case="B")["ready_to_submit"]
    assert len(lab.school.workspace.hashes(lab.id)) == 2
    submission = lab.submit()
    assert submission["evaluation_passed"] and not submission["passed"]
    assert not lab.action("save_harness", config={**CONFIG, "format": "list"})["ready_to_submit"]
    assert lab.action("reopen_harness", version=1)["ready_to_submit"]


def complete_design(lab):
    lab.action("save_harness", config=CONFIG)
    lab.action("prepare_input", case="A", values=A)
    lab.decide()
    lab.action("check_output", case="A")
    lab.action("reopen_harness", version=1)
    lab.action("prepare_input", case="B", values=B)
    lab.action("supplement_input", values=["检查投影", "小红"])
    lab.decide()
    return lab.action("check_output", case="B")


def test_approval_is_single_use_and_cancellation_cannot_write(client):
    from conftest import post
    from test_runs import wait_run
    from workshop_cases import key

    lab = Lab(client, "11-engineering")
    lab.action("save_harness", config=CONFIG)
    lab.action("prepare_input", case="A", values=A)
    task = lab.send()
    pending = wait_run(client, task["id"], lambda r: r["status"] == "awaiting_approval")["pending_approval"]
    assert pending["arguments"]["version"] == 1
    assert "整理报告" in pending["arguments"]["preview"]
    assert post(client, "/runs/" + task["id"] + "/cancel", {}, key()).is_success
    assert wait_run(client, task["id"])["status"] == "cancelled"
    assert (
        post(client, "/approvals/" + pending["id"] + "/decision", {"decision": "approve"}, key()).status_code
        == 409
    )
    assert not lab.school.workspace.hashes(lab.id)
    assert not lab.view()["ready_to_submit"]


def test_wrong_fields_and_file_failure_are_visible_and_recoverable(client, monkeypatch):
    from agent_school.contracts import RuntimeEvent, ToolCall
    from agent_school.errors import AppError

    class WrongValue:
        usage_by_run = {}

        async def stream(self, request, invoke):
            for call_id in ("bad", "again"):
                result = await invoke(
                    ToolCall(
                        id=call_id,
                        name="save_harness_output",
                        arguments={"rows": [{"label": "分工", "value": "来自上一份输入"}]},
                    )
                )
                assert result.status == "error"
            yield RuntimeEvent(
                kind="message.completed",
                payload={"message_id": "msg", "role": "assistant", "content": "已保存"},
            )

    lab = Lab(client, "11-engineering")
    lab.action("save_harness", config={**CONFIG, "recovery": "stop_for_review"})
    lab.action("prepare_input", case="A", values=A)
    with monkeypatch.context() as patch:
        patch.setattr(lab.school.runs, "demo", WrongValue())
        lab.run()
    assert not lab.view()["can_run"] and not lab.school.store.list("approval")
    lab.action("acknowledge_failure")

    def fail(*args):
        raise AppError("TOOL_ERROR", "工作区无法写入。", 409)

    with monkeypatch.context() as patch:
        patch.setattr(lab.school.workspace, "save_harness", fail)
        lab.decide()
    assert not lab.view()["state"]["cases"][0]["receipt"]
    assert not lab.school.workspace.hashes(lab.id)
    lab.action("check_output", case="A", status=422)
    lab.action("acknowledge_failure")
    lab.decide()
    lab.action("check_output", case="A")
    assert len(lab.school.workspace.hashes(lab.id)) == 1


def test_frozen_files_and_old_versions_remain_distinct(client):
    import io
    import json
    import zipfile

    from conftest import post
    from workshop_cases import key

    lab = Lab(client, "11-engineering")
    finished = complete_design(lab)
    first, second = finished["state"]["cases"]
    assert "小青" not in second["receipt"]["preview"] and "本人补充" in second["receipt"]["preview"]
    assert first["receipt"]["run_id"] != second["receipt"]["run_id"]
    assert first["receipt"]["file"]["id"] != second["receipt"]["file"]["id"]
    submitted = lab.submit()
    assert submitted["evaluation_passed"]
    lab.action("save_harness", config={**CONFIG, "format": "list"})
    assert not lab.submit()["evaluation_passed"]
    frozen = client.get("/api/v1/submissions/" + submitted["id"]).json()
    assert any(e.get("activity") == finished for e in frozen["evidence"])
    export = post(client, "/attempts/" + lab.id + "/exports", {"expected_revision": 1}, key()).json()
    package = client.get("/api/v1/exports/" + export["id"] + "/download")
    with zipfile.ZipFile(io.BytesIO(package.content)) as z:
        record = json.loads(z.read("learning.json"))
        designs = json.loads(z.read("harness/versions.json"))
    assert record["activity"]["state"]["version"] == 2
    assert designs[0]["design"] == CONFIG and designs[1]["tests"]["cases"] == []
    assert "小青" not in json.dumps(designs[0]["design"], ensure_ascii=False)
    lab.action("reopen_harness", version=1)
    file_id = first["receipt"]["file"]["id"]
    path = lab.school.workspace.physical(lab.id, file_id)
    path.write_bytes(b"changed after approval")
    assert not lab.submit()["evaluation_passed"]
    download = client.get("/api/v1/submissions/" + submitted["id"] + "/files/" + file_id + "/download")
    assert download.content == first["receipt"]["preview"].encode()


def test_two_designs_cannot_share_private_values_or_reuse_approvals(client):
    from agent_school.runtime.demo_runtime import DemoRuntime

    class Capture(DemoRuntime):
        snapshots = []

        async def stream(self, request, invoke):
            self.snapshots.append(request.model_dump_json())
            async for e in super().stream(request, invoke):
                yield e

    lab = Lab(client, "11-engineering")
    runtime = lab.school.runs.demo = Capture()
    lab.action("save_harness", config={**CONFIG, "fields": [CONFIG["fields"][0]] * 2}, status=422)
    lab.action("save_harness", config={**CONFIG, "command": "run"}, status=422)
    lab.action("save_harness", config=CONFIG)
    lab.action("prepare_input", case="A", values=A)
    lab.decide()
    lab.action("check_output", case="A")
    lab.action("reopen_harness", version=1)
    lab.action("prepare_input", case="B", values=[A[0], ""], status=422)
    lab.action("prepare_input", case="B", values=B)
    lab.action("supplement_input", values=["换了原文", "小红"], status=422)
    lab.action("supplement_input", values=["检查投影", "小红"])
    lab.decide()
    assert len(runtime.snapshots) == 2 and "小青" not in runtime.snapshots[1]
    other = Lab(client, "11-engineering")
    assert not other.view()["state"]["versions"]
    other.action("reopen_harness", version=1, status=422)


EXTRAS = {"locate": True, "review": True, "weekly": True, "reminder": "核对负责人后再分享"}


def test_optional_source_review_memory_and_reminder_are_scoped_to_one_design(client):
    from datetime import datetime, timedelta, timezone

    lab = Lab(client, "11-engineering")
    lab.action("save_harness", config={**CONFIG, "extras": EXTRAS})
    lab.action("prepare_input", case="A", values=A, status=422)
    lab.action("prepare_input", case="A", values=A, source_text="整理报告。", status=422)
    original = "周会决定\n整理报告\n负责人是小青。"
    prepared = lab.action("prepare_input", case="A", values=A, source_text=original)
    assert prepared["state"]["cases"][0]["source_lines"] == [2, 3]
    assert not prepared["can_run"]
    lab.send(status=422)
    assert lab.action("review_input")["can_run"]
    changed = lab.action("revise_input", values=A, source_text=original + "\n其他事")
    assert not changed["can_run"]
    lab.action("review_input")
    lab.decide()
    view = lab.action("check_output", case="A")
    assert view["state"]["next_review_at"] is None
    lab.action("reopen_harness", version=1)
    lab.action("prepare_input", case="B", values=B, source_text="会前\n检查投影")
    lab.action("review_input", status=422)
    lab.action("supplement_input", values=["检查投影", "小红"])
    lab.send(status=422)
    lab.action("review_input")
    lab.decide()
    view = lab.action("check_output", case="B")
    assert view["ready_to_submit"] and lab.submit()["evaluation_passed"]
    a, b = view["state"]["cases"]
    assert "原文第 3 行" in a["receipt"]["preview"]
    assert "本人补充" in b["receipt"]["preview"]
    for case in (a, b):
        assert EXTRAS["reminder"] in case["receipt"]["preview"]
    assert b["paused_at"] <= b["resumed_at"] and b["source_lines"] == [2, None]
    due = datetime.fromisoformat(view["state"]["next_review_at"]).astimezone(timezone(timedelta(hours=8)))
    assert due.weekday() == 0 and due.hour == 8 and due.minute == 0
    records = client.get("/api/v1/attempts").json()["items"]
    assert (
        next(row for row in records if row["id"] == lab.id)["next_review_at"]
        == view["state"]["next_review_at"]
    )
    lab.action("save_harness", config=CONFIG)
    assert lab.view()["state"]["next_review_at"] is None
    lab.action("prepare_input", case="A", values=A, source_text=original, status=422)
    assert (
        lab.action("reopen_harness", version=1)["state"]["next_review_at"] == view["state"]["next_review_at"]
    )


def test_harness_optional_personal_file_cannot_break_or_enter_required_submission(client):
    lab = Lab(client, "11-engineering")
    complete_design(lab)
    lab.action("prepare_input", case="personal", values=["整理画册", "自己"])
    lab.decide()
    personal = lab.action("check_output", case="personal")["state"]["cases"][2]
    file_id = personal["receipt"]["file"]["id"]
    lab.school.workspace.physical(lab.id, file_id).unlink()
    submitted = lab.submit()
    assert submitted["evaluation_passed"]
    snapshot = lab.school.store.get("snapshot", submitted["id"])
    assert file_id not in [item["info"]["id"] for item in snapshot["files"]]
    assert file_id not in str(submitted["evidence"])


def test_restarting_after_the_pause_or_success_cannot_duplicate_files(config):
    from fastapi.testclient import TestClient

    from agent_school.main import create_app

    def connect():
        return TestClient(
            create_app(config),
            base_url="http://127.0.0.1:8000",
            headers={"X-Local-Token": config.local_token},
        )

    with connect() as client:
        lab = Lab(client, "11-engineering")
        lab.action("save_harness", config=CONFIG)
        lab.action("prepare_input", case="A", values=A)
        lab.decide()
        lab.action("check_output", case="A")
        lab.action("reopen_harness", version=1)
        paused = lab.action("prepare_input", case="B", values=B)
    with connect() as client:
        lab.client = client
        lab.school = client.app.state.school
        assert lab.view() == paused
        lab.send(status=422)
        lab.action("supplement_input", values=["检查投影", "小红"])
        lab.decide()
        assert len(lab.school.workspace.hashes(lab.id)) == 2
    with connect() as client:
        lab.client = client
        lab.school = client.app.state.school
        lab.send(status=422)
        lab.action("check_output", case="B")
        assert lab.submit()["evaluation_passed"]
        assert len(lab.school.workspace.hashes(lab.id)) == 2
        lab.school.store.remove("harness-pause", lab.view()["state"]["cases"][1]["id"])
        assert not lab.submit()["evaluation_passed"]


def test_exclusive_create_conflict_does_not_remove_an_earlier_file(client, monkeypatch):
    import pytest

    from agent_school import workspaces
    from agent_school.errors import AppError

    lab = Lab(client, "11-engineering")
    workspace = lab.school.workspace
    monkeypatch.setattr(workspaces, "new_id", lambda _: "file-duplicate")
    first = workspace.save_harness(lab.id, "first.md", "首次写入")
    with pytest.raises(AppError):
        workspace.save_harness(lab.id, "next.md", "后续写入")
    assert workspace.read(lab.id, first["id"])[1] == "首次写入".encode()
