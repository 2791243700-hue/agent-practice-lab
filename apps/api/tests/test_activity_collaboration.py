from workshop_cases import Lab


def test_only_the_three_linked_stages_can_complete_a_handoff(client):
    lab = Lab(client, "09-collaboration")
    lab.send(status=422)
    run = lab.run("起草一份课程通知，核对地点后发布修订稿。", role_consent=True)
    view = lab.view()
    assert view["ready_to_submit"] and view["evidence_refs"] == [run["id"]]
    first, review, last = view["state"]["stages"]
    assert first["previous_id"] is None and "A301" in first["text"]
    assert review["previous_id"] == first["id"] and "B204" in review["text"]
    assert last["previous_id"] == review["id"] and "B204" in last["text"]
    assert lab.submit()["evaluation_passed"]


def test_three_isolated_role_calls_keep_cost_and_provenance(client):
    from agent_school.runtime.demo_runtime import DemoRuntime

    class Trace(DemoRuntime):
        requests = []

        async def stream(self, request, invoke):
            self.requests.append(request)
            async for event in super().stream(request, invoke):
                yield event
            self.usage_by_run[request.run_id] = {"input_tokens": 4, "output_tokens": 7, "model_calls": 1}

    lab = Lab(client, "09-collaboration")
    runtime = lab.school.runs.demo = Trace()
    result = lab.run("请分工核对时间与地点。", role_consent=True)
    assert result["usage"] == {"input_tokens": 12, "output_tokens": 21, "model_calls": 3}
    assert all(r.call_limit == 1 and len(r.messages) == 1 and not r.allowed_tools for r in runtime.requests)
    first, second, last = [r.messages[0].content for r in runtime.requests]
    assert "B204" not in first and "A301" in first
    assert "B204" in second and "上一步交接" in second
    assert "依据更正单" in last and "更正单：课程汇报" not in last
    assert lab.submit()["evaluation_passed"]
    record = lab.school.store.get("workshop", lab.id)
    record["state"]["stages"][2]["previous_id"] = None
    lab.school.store.put("workshop", lab.id, record)
    assert not lab.submit()["evaluation_passed"]


def test_unapplied_valid_correction_cannot_pass(client):
    from agent_school.runtime.demo_runtime import DemoRuntime

    class Ignore(DemoRuntime):
        async def stream(self, request, invoke):
            async for event in super().stream(request, invoke):
                if request.workshop["role"] == "revision":
                    for k in ("content", "delta"):
                        if k in event.payload:
                            event.payload[k] = event.payload[k].replace("B204", "A301")
                yield event

    lab = Lab(client, "09-collaboration")
    lab.school.runs.demo = Ignore()
    lab.run(role_consent=True)
    assert "终稿" in lab.view()["next_step"] and not lab.submit()["evaluation_passed"]
    lab.action("set_review_source", with_source=False)
    lab.run(role_consent=True)
    assert len(lab.view()["state"]["stages"]) == 2
    assert not lab.submit()["evaluation_passed"]


def test_review_failure_and_cancellation_cannot_start_revision(client):
    import asyncio
    import threading

    from agent_school.runtime.agentscope_runtime import RuntimeFailure
    from agent_school.runtime.demo_runtime import DemoRuntime
    from conftest import post
    from test_runs import wait_run

    lab = Lab(client, "09-collaboration")
    for mode in ("failed", "cancelled"):
        started = threading.Event()
        calls = []

        class BreakSecond(DemoRuntime):
            async def stream(self, request, invoke):
                calls.append(request.workshop["role"])
                if len(calls) == 2:
                    started.set()
                    self.usage_by_run[request.run_id] = {
                        "input_tokens": None,
                        "output_tokens": None,
                        "model_calls": 1,
                    }
                    if mode == "failed":
                        raise RuntimeFailure("MODEL_UNAVAILABLE")
                    await asyncio.Future()
                async for event in super().stream(request, invoke):
                    yield event
                self.usage_by_run[request.run_id] = {"input_tokens": 2, "output_tokens": 2, "model_calls": 1}

        lab.school.runs.demo = BreakSecond()
        run = lab.send(role_consent=True)
        assert started.wait(timeout=5)
        if mode == "cancelled":
            assert post(client, "/runs/" + run["id"] + "/cancel", {}, run["id"]).is_success
        finished = wait_run(client, run["id"])
        assert finished["status"] == mode
        assert finished["usage"]["model_calls"] == 2
        assert calls == ["draft", "review"] and lab.school.slot is None
        assert not lab.view()["ready_to_submit"]


def test_room_and_time_must_mean_the_right_thing_not_only_appear():
    from agent_school.activities.collaboration import grounded, stage_error

    review = {"text": "依据更正单改为 B204。", "source_ids": ["notice-correction"]}
    for text in (
        "没有更正单，猜测 B204。",
        "更正单说不是 B204，而是 C306。",
        "根据更正单，地点从 B204 改到 A301。",
    ):
        assert not grounded({**review, "text": text})
    stages = [{"text": "周五 15:00 前往 A301。"}, review]
    for text in (
        "周五 15:00 不在 B204。",
        "周五 15:00 到 B204 或 C305。",
        "周五 15:00 改为 16:00，地点 B204。",
        "周五 15:00 的活动取消了，地点 B204。",
        "星期五下午3点半前往 B204。",
        "星期五上午三点，下午三点，B204。",
        "周五 15:00:30 在 B204。",
    ):
        assert stage_error([*stages, {"text": text}], True)
    for clock in ("下午三点", "下午 3:00", "１５：００", "15 时 00 分", "下午三点整", "15:00:00"):
        assert stage_error([*stages, {"text": f"星期五{clock}在 B204 举行。"}], True) is None


def test_optional_missing_source_cannot_erase_a_finished_required_handoff(client):
    lab = Lab(client, "09-collaboration")
    first = lab.run(role_consent=True)
    lab.action("set_review_source", with_source=False)
    lab.run(role_consent=True)
    assert not lab.view()["ready_to_submit"]
    restored = lab.action("set_review_source", with_source=True)
    assert restored["ready_to_submit"] and restored["state"]["run_id"] == first["id"]
    assert lab.submit()["evaluation_passed"]
