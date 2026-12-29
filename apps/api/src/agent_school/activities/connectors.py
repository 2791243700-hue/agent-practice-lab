from agent_school.activities.workshop import Guidance, Workshop, require, results
from agent_school.errors import AppError, new_id
from agent_school.practice_services.calendar import CalendarService


class ConnectorsActivity(Workshop):
    lesson_id = "07-connectors"
    kind = "connectors"
    hint = ("检查连接和读取日程是两个动作。", "对照日历回执与本轮回答。哪一步首次出现活动、时间和地点？")

    def __init__(self, school):
        super().__init__(school)
        self.calendar = CalendarService()

    def close(self):
        self.calendar.close()

    def initial(self):
        return dict(grant_id=None, checked=False, adapter="api", receipt=None, mcp_receipt=None, outage=False)

    def transition(self, key, state, action):
        kind = action["kind"]
        if kind in ("connect_calendar", "disconnect_calendar", "simulate_outage"):
            state.update(self.initial())
            if kind == "disconnect_calendar":
                return "只读权限已收回。需要再次查询时请重新授权。"
            if kind == "simulate_outage":
                state["outage"] = True
                return "模拟连接中断。请重新授权、检查连接，再查询一次。"
            if action["scope"] == "deny":
                return "你拒绝了访问。Agent 读不到练习日历，随时可以重新选择。"
            state["grant_id"] = new_id("grant")
            return "已授权只读。现在检查服务能否访问。"
        require(state["grant_id"], "请先允许只读访问练习日历。")
        if kind == "check_calendar":
            try:
                state["checked"] = self.calendar.check(state["grant_id"])
            except AppError:
                state["checked"] = False
            if not state["checked"]:
                state.update(self.initial(), outage=True)
                return "连接检查失败。请重新授权后再检查。"
            return "连接检查通过。本次检查没有读取日程。"
        require(state["checked"] and state["receipt"], "请先完成 API 查询。")
        state["adapter"] = "mcp" if kind == "try_mcp" else "api"
        return "已切换查询方式。再次发送任务，可对比两种方式的回执。"

    def inspect(self, key, state):
        if not state["grant_id"]:
            return Guidance(
                "请重新允许只读访问，再检查连接。"
                if state["outage"]
                else "先选择是否允许 Agent 只读练习日历。"
            )
        if not state["checked"]:
            return Guidance("点击“检查连接”，确认日历服务可访问。")
        receipt = state["receipt"]
        if not receipt or receipt["grant_id"] != state["grant_id"]:
            return Guidance("请在对话框让 Agent 查询课程汇报的时间和地点。", True)
        message = "核对日历回执后，写下你的判断。"
        if state["adapter"] == "mcp" and not state["mcp_receipt"]:
            message = "可以再发一次查询，观察 MCP 怎样找到工具。必做的 API 查询已完成。"
        return Guidance(message, True, True, [receipt["run_id"]])

    def query(self, run, arguments):
        state = self.read(run["attempt_id"], True)["state"]
        require(
            state["grant_id"] and state["checked"] and arguments["event_id"] == "course-report",
            "权限已失效，请重新授权。",
        )
        receipt = self.calendar.query(state["grant_id"], run["id"], state["adapter"])
        self.school.contracts.validate("CalendarReceipt", receipt)
        self.store.put(
            "calendar-receipt", receipt["receipt_id"], {"attempt_id": run["attempt_id"], "receipt": receipt}
        )
        return receipt

    def complete(self, run, state, events):
        if run["status"] != "completed":
            return "本轮中断，未采用新的日程。请核对连接后重新发送。"
        reads = results(events, "query_calendar")
        if not reads:
            if any(
                e["kind"] == "tool.completed" and e["payload"]["result"]["status"] == "error" for e in events
            ):
                if state["adapter"] == "mcp":
                    return "MCP 查询失败。可切回 API，已有的必做回执仍然有效。"
                state.update(self.initial(), outage=True)
                return "日历读取失败。请重新授权并检查连接。"
            return "这一轮没有日历查询记录。请明确要求 Agent 查练习日历中的课程汇报。"
        state["mcp_receipt" if state["adapter"] == "mcp" else "receipt"] = reads[-1]
        return "已收到日历服务的查询回执。"

    def grade(self, attempt_id, view, frozen):
        if not super().grade(attempt_id, view, frozen):
            return False
        receipt = view["state"]["receipt"]
        saved = self.store.get("calendar-receipt", receipt["receipt_id"], missing_ok=True)
        return (
            receipt["adapter"] == "api"
            and receipt["event"]["id"] == "course-report"
            and saved == {"attempt_id": attempt_id, "receipt": receipt}
            and receipt in results(self.store.event_list(receipt["run_id"]), "query_calendar")
        )
