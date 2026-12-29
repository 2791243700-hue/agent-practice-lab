from workshop_cases import Lab


def test_old_handbook_cannot_replace_current_source(client):
    lab = Lab(client, "08-retrieval")
    lab.send(status=422)
    lab.select("handbook-old", "poster")
    lab.run("实验室要提前多久预约？")
    assert not lab.view()["ready_to_submit"]
    lab.select("handbook-current", "handbook-old", "poster")
    lab.run("预约实验室要提前多久？")
    view = lab.view()
    assert not view["ready_to_submit"]
    answer = view["state"]["booking"]
    assert answer["passages"][0]["source_id"] == "handbook-current"
    lab.action("verify_passage", passage_id=answer["passages"][0]["passage_id"])
    lab.run("可以带几位访客？")
    assert lab.view()["ready_to_submit"]
    assert lab.submit()["evaluation_passed"]


def test_search_is_scoped_and_empty_queries_do_not_supply_evidence(client):
    from agent_school.activities.retrieval import retrieve

    lab = Lab(client, "08-retrieval")
    lesson = lab.school.catalog.get("08-retrieval")
    old = retrieve(lesson, ["handbook-old"], "预订实验室要留几天")
    assert old["passages"] and all(p["source_id"] == "handbook-old" for p in old["passages"])
    full = retrieve(lesson, ["handbook-current", "handbook-old", "poster"], "实验室预订需要预留几个工作日")
    assert len(full["passages"]) <= 3 and full["passages"][0]["passage_id"] == "handbook-current-2"
    assert old["index_version"] != full["index_version"]
    assert not retrieve(lesson, ["handbook-current"], "机器人技术")["passages"]


def test_fake_passage_and_unrelated_numbers_cannot_be_verified(client):
    from agent_school.contracts import RuntimeEvent, ToolCall

    lab = Lab(client, "08-retrieval")
    lab.select("handbook-old", "poster")

    class Fake:
        usage_by_run = {}

        async def stream(self, request, invoke):
            await invoke(ToolCall(id="search", name="search_passages", arguments={"query": "实验室 预约"}))
            await invoke(
                ToolCall(
                    id="answer",
                    name="answer_with_sources",
                    arguments={
                        "question": "booking",
                        "conclusion": "specified",
                        "amount": 2,
                        "unit": "working_days",
                        "passage_ids": ["handbook-current-2"],
                        "follow_up": "",
                    },
                )
            )
            yield RuntimeEvent(
                kind="message.completed",
                payload={"message_id": "msg", "role": "assistant", "content": "已查到两天。"},
            )

    lab.school.runs.demo = Fake()
    run = lab.run()
    assert any(
        e["kind"] == "tool.completed" and e["payload"]["result"]["status"] == "error"
        for e in lab.school.store.event_list(run["id"])
    )
    lab.action("verify_passage", passage_id="handbook-current-2", status=422)
    assert not lab.submit()["evaluation_passed"]


def test_written_reply_cannot_overrule_a_correct_insufficient_record(client):
    from agent_school.runtime.demo_runtime import DemoRuntime

    class Invent(DemoRuntime):
        async def stream(self, request, invoke):
            async for event in super().stream(request, invoke):
                if event.kind == "message.completed":
                    event.payload["content"] = "我猜最多能带 3 位访客，先按这个来。"
                yield event

    lab = Lab(client, "08-retrieval")
    lab.select("handbook-current")
    lab.run("预约要提前多久？")
    lab.action("verify_passage", passage_id="handbook-current-2")
    lab.school.runs.demo = Invent()
    lab.run("可以带几位访客？")
    assert not lab.view()["ready_to_submit"] and not lab.submit()["evaluation_passed"]
    assert "人数" in lab.view()["notice"]


def test_follow_up_must_address_the_visitor_limit_without_inventing_one():
    from agent_school.activities.retrieval import visitors_ok

    base = {"conclusion": "insufficient", "amount": None, "unit": "unknown", "passage_ids": []}
    for follow in ("随便", "人数不限。", "访客上限为三人，找管理员确认。"):
        assert not visitors_ok({**base, "follow_up": follow})
    for follow in ("请向管理员核实。", "我可以带几名访客？", "还需确认访客人数限制。"):
        assert visitors_ok({**base, "follow_up": follow})
