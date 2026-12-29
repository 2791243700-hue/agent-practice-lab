from workshop_cases import Lab


def test_grant_check_and_service_read_are_separate(client):
    lab = Lab(client, "07-connectors")
    lab.send(status=422)
    lab.action("connect_calendar", scope="deny", adapter="api")
    lab.action("check_calendar", status=422)
    lab.action("connect_calendar", scope="read", adapter="api")
    lab.send(status=422)
    checked = lab.action("check_calendar")
    assert checked["state"]["checked"] and not checked["ready_to_submit"]
    assert not lab.submit()["evaluation_passed"]
    run = lab.run("查询课程汇报的时间和地点。")
    view = lab.view()
    assert view["ready_to_submit"] and view["evidence_refs"] == [run["id"]]
    receipt = view["state"]["receipt"]
    assert receipt["grant_id"] == view["state"]["grant_id"]
    assert receipt["event"]["id"] == "course-report"
    assert lab.submit()["evaluation_passed"]
    assert not lab.action("disconnect_calendar")["ready_to_submit"]
    lab.action("connect_calendar", scope="read", adapter="api")
    assert not lab.action("check_calendar")["ready_to_submit"]


def test_mcp_discovers_the_same_live_calendar_and_revocation_invalidates_old_result(client):
    from http.client import HTTPConnection

    lab = Lab(client, "07-connectors")
    lab.action("connect_calendar", scope="read", adapter="api")
    lab.action("check_calendar")
    port = lab.school.connectors.calendar.server.server_port
    connection = HTTPConnection("127.0.0.1", port, timeout=2)
    connection.request("GET", "/events/course-report")
    assert connection.getresponse().status == 403
    connection.close()
    lab.action("try_mcp", status=422)
    lab.run()
    lab.action("try_mcp")
    lab.run()
    view = lab.view()
    receipt = view["state"]["mcp_receipt"]
    assert receipt["steps"] == ["initialize", "notifications/initialized", "tools/list", "tools/call"]
    assert receipt["event"] == view["state"]["receipt"]["event"]
    assert view["ready_to_submit"] and lab.submit()["evaluation_passed"]
    lab.action("simulate_outage")
    lab.send(status=422)
    assert not lab.submit()["evaluation_passed"]


def test_forged_receipt_and_connection_loss_do_not_pass(client, monkeypatch):
    from agent_school.errors import AppError

    lab = Lab(client, "07-connectors")
    lab.action("connect_calendar", scope="read", adapter="api")
    lab.action("check_calendar")
    calendar = lab.school.connectors.calendar

    def fail(*args):
        raise AppError(message="服务暂时中断。")

    with monkeypatch.context() as patch:
        patch.setattr(calendar, "query", fail)
        lab.run()
        assert lab.view()["state"]["outage"]
    lab.action("connect_calendar", scope="read", adapter="api")
    lab.action("check_calendar")
    lab.run()
    view = lab.view()
    lab.school.store.remove("calendar-receipt", view["state"]["receipt"]["receipt_id"])
    assert not lab.submit()["evaluation_passed"]
    lab.action("advance_clock", status=422)
    lab.action("connect_calendar", scope="write", adapter="api", url="http://invalid.invalid", status=422)
