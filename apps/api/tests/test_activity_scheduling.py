from workshop_cases import Lab


def arm(lab, fault="temporary"):
    run = lab.run("根据本周待办生成简短的每周摘要。")
    return lab.action("arm_schedule", run_id=run["id"], fault=fault, confirm=True)


def test_virtual_clock_requires_real_recovery_and_same_occurrence_replay(client):
    lab = Lab(client, "10-scheduling")
    lab.action("advance_clock", status=422)
    before = arm(lab)
    assert before["state"]["inbox"] == []
    failed = lab.action("advance_clock")
    assert failed["state"]["occurrences"][0]["status"] == "retry_wait"
    assert not failed["state"]["inbox"]
    delivered = lab.action("advance_clock")
    assert not delivered["ready_to_submit"]
    replay = lab.action("replay_occurrence")
    assert len(replay["state"]["inbox"]) == 1 and replay["ready_to_submit"]
    assert lab.submit()["evaluation_passed"]


def test_advance_is_revisioned_and_idempotent_across_concurrent_views(client):
    from concurrent.futures import ThreadPoolExecutor

    from conftest import post
    from workshop_cases import key

    lab = Lab(client, "10-scheduling")
    current = arm(lab)
    body = {"action": {"kind": "advance_clock"}, "expected_revision": current["revision"]}

    def advance(nonce):
        return post(client, lab.url + "/actions", body, nonce)

    keys = [key(), key()]
    with ThreadPoolExecutor(max_workers=2) as threads:
        replies = list(threads.map(advance, keys))
    assert sorted(r.status_code for r in replies) == [200, 409]
    winner = next(i for i, r in enumerate(replies) if r.is_success)
    assert advance(keys[winner]).json() == replies[winner].json()
    assert len(lab.view()["state"]["occurrences"]) == 1
    delivered = lab.action("advance_clock")
    assert len(delivered["state"]["inbox"]) == 1
    assert not lab.view()["ready_to_submit"]
    lab.action("replay_occurrence")
    again = lab.action("replay_occurrence")
    assert len(again["state"]["inbox"]) == 1
    assert again["state"]["occurrences"][0]["tries"] == 2
    waiting = lab.action("advance_clock")
    assert waiting["ready_to_submit"] and "重试时间" in waiting["next_step"]
    next_week = lab.action("advance_clock")
    assert next_week["ready_to_submit"] and "回看往期投递" in next_week["next_step"]
    assert [r["scheduled_at_utc"] for r in next_week["state"]["occurrences"]] == [
        "2026-12-07T00:00:00Z",
        "2026-12-14T00:00:00Z",
    ]
    assert len(next_week["state"]["inbox"]) == 2 and next_week["ready_to_submit"]
    assert len(lab.school.store.list("run")) == 1


def test_finite_retries_permanent_stop_and_receipt_reconciliation(client):
    for fault in ["persistent", "permanent", "receipt_lost"]:
        lab = Lab(client, "10-scheduling")
        arm(lab, fault)
        row = lab.action("advance_clock")["state"]["occurrences"][0]
        if fault == "persistent":
            lab.action("advance_clock")
            row = lab.action("advance_clock")["state"]["occurrences"][0]
            assert [item["at"][11:16] for item in row["log"]] == ["00:00", "00:01", "00:03"]
            assert row["status"] == "stopped" and row["tries"] == 3
        elif fault == "permanent":
            assert row["status"] == "stopped" and row["tries"] == 1
        else:
            assert row["status"] == "needs_review" and len(lab.view()["state"]["inbox"]) == 1
        lab.action("advance_clock", status=422)
        lab.action("resume_delivery", confirmed=False, status=422)
        recovered = lab.action("resume_delivery", confirmed=True)
        assert len(recovered["state"]["inbox"]) == 1
        assert recovered["state"]["occurrences"][0]["id"] == row["id"]
        assert recovered["state"]["occurrences"][0]["status"] == "delivered"
        assert not lab.action("replay_occurrence")["ready_to_submit"]


def test_durable_retry_and_reconcile_on_restart_then_reset(config):
    from fastapi.testclient import TestClient

    from agent_school.main import create_app
    from conftest import post
    from workshop_cases import key

    with TestClient(create_app(config), base_url="http://127.0.0.1:8000") as client:
        client.headers["X-Local-Token"] = config.local_token
        waiting = Lab(client, "10-scheduling")
        arm(waiting)
        waiting.action("advance_clock")
        lost = Lab(client, "10-scheduling")
        arm(lost, "receipt_lost")
        lost.action("advance_clock")
    with TestClient(create_app(config), base_url="http://127.0.0.1:8000") as client:
        client.headers["X-Local-Token"] = config.local_token
        waiting.client = lost.client = client
        waiting.school = lost.school = client.app.state.school
        assert waiting.view()["state"]["occurrences"][0]["status"] == "retry_wait"
        assert len(waiting.action("advance_clock")["state"]["inbox"]) == 1
        state = lost.view()["state"]
        assert state["occurrences"][0]["log"][-1]["result"] == "reconciled"
        assert len(state["inbox"]) == 1
        assert len(waiting.school.store.list("run")) == 2
        r = post(client, "/attempts/" + waiting.id + "/reset", {"expected_revision": 1}, key())
        assert r.is_success
        waiting.action("replay_occurrence", status=409)
        assert client.get("/api/v1/attempts/" + r.json()["id"] + "/activity").json()["state"]["inbox"] == []


def test_digest_pairs_each_weekday_and_correct_task():
    from agent_school.activities.scheduling import valid_digest

    for text in (
        "星期三交读书报告，星期五进行小组汇报。",
        "读书报告（周三）\n小组汇报（周五）",
        "周三交读书报告，小组汇报安排在周五。",
        "读书报告周三提交。周五参加小组汇报。",
        "周三：提交读书报告。周五：参加小组汇报。",
    ):
        assert valid_digest(text)
    for text in (
        "周三参加小组汇报，周五交读书报告。",
        "周三取消读书报告，周五参加小组汇报。",
        "周三交读书报告和小组汇报，周五休息。",
    ):
        assert not valid_digest(text)


def test_schedule_restore_after_optional_failure_never_redelivers(client):
    lab = Lab(client, "10-scheduling")
    arm(lab)
    lab.action("advance_clock")
    lab.action("advance_clock")
    required = lab.action("replay_occurrence")
    lab.action("disarm_schedule")
    lab.action("arm_schedule", run_id=required["state"]["draft"]["run_id"], fault="permanent", confirm=True)
    lab.action("advance_clock")
    assert not lab.view()["ready_to_submit"]
    recovered = lab.action("restore_schedule")
    assert recovered["state"]["inbox"] == required["state"]["inbox"]
    assert recovered["ready_to_submit"] and lab.submit()["evaluation_passed"]
    assert len(lab.school.store.list("run")) == 1
