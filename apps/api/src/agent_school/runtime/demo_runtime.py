import re

from agent_school.contracts import RuntimeEvent, ToolCall


class DemoRuntime:
    """Deterministic teaching simulation, never accepted as live evidence."""

    def __init__(self):
        self.usage_by_run = {}

    async def stream(self, request, invoke_tool):
        allowed = {v.name for v in request.allowed_tools}
        step = 0

        async def call(name, arguments):
            nonlocal step
            step += 1
            return await invoke_tool(ToolCall(id=f"demo-call-{step}", name=name, arguments=arguments))

        if request.workshop:
            content = await workshop_reply(request, call)
            yield RuntimeEvent(kind="message.delta", payload={"message_id": "demo-message", "delta": content})
            yield RuntimeEvent(
                kind="message.completed",
                payload={"message_id": "demo-message", "role": "assistant", "content": content},
            )
            self.usage_by_run[request.run_id] = {
                "input_tokens": None,
                "output_tokens": None,
                "model_calls": 0,
            }
            return
        instruction = request.messages[-1].content
        notice_read = False
        content = "请先选中课程材料并保存设置，再请我按原文整理。"
        if not allowed:
            content = notice_sample(instruction)
        if "list_materials" in allowed:
            material = await call("list_materials", {})
            if material.status == "ok" and material.data["materials"]:
                read = await call("read_material", {"file_id": material.data["materials"][0]["id"]})
                if read.status == "ok":
                    notice_read = read.data["source_id"] == "notice-week"
                    content = (
                        "根据本次读取的《"
                        + material.data["materials"][0]["title"]
                        + "》：\n\n"
                        + "\n".join(
                            line for line in read.data["content"].splitlines() if line.startswith("- ")
                        )
                    )
                    content += "\n\n原文没有写明提交渠道和预约方式，请先向课程负责人确认。"
        if "lookup_course" in allowed and "save_todos" not in allowed:
            match = re.search(r"agent[0-9]{1,5}", instruction.lower())
            course = await call("lookup_course", {"course_id": match[0] if match else "agent101"})
            if course.status == "ok":
                content = f"课程查询返回了 {course.data['course_id']} 的安排。\n\n- {course.data['session_date']} 前往 {course.data['room']} 上课。\n\n具体上课时刻尚未提供。"
            else:
                content = "这次没有查到课程安排。请对照任务里的课程编号，确认后再查，不要先填日期或教室。"
        if "propose_plan" in allowed:
            room = "B204" if request.planning_room_changed else "A301"
            proposed = await call(
                "propose_plan",
                {
                    "steps": [
                        {"id": "find-time", "depends_on": [], "target": "shared-slot"},
                        {"id": "reserve-room", "depends_on": ["find-time"], "target": room},
                        {"id": "notify-group", "depends_on": ["reserve-room"], "target": room},
                    ]
                },
            )
            if proposed.status == "ok":
                content = (
                    "1. 保留已确认的共同空档。"
                    if request.planning_room_changed
                    else "1. 先查找大家都有空的时段。"
                )
                content += f"\n2. 在这个时段尝试预约 {room}。\n3. 预约成功后再通知组员去 {room}。\n\n这是计划，尚未预约或通知。"
            else:
                content = proposed.data["message"]
        if "arrange_memory_todos" in allowed and request.memory:
            memory = request.memory
            sort_by_date = memory.remembered
            long_term = any(word in instruction for word in ("以后", "今后", "长期", "记住", "记得"))
            ordering = any(word in instruction for word in ("截止", "到期", "排序", "由早到晚"))
            declines_memory = any(
                text in instruction
                for text in ("不要保存", "不保存", "别保存", "不用保存", "不要记", "不用记", "别记")
            )
            if "remember_preference" in allowed and long_term and ordering and not declines_memory:
                result = await call("remember_preference", {"key": "todo_order", "value": "due_date_asc"})
                sort_by_date = result.status == "ok"
            table = "表格" in instruction and not any(
                text in instruction for text in ("不要用表格", "不用表格", "别用表格", "不要表格")
            )
            arranged = await call(
                "arrange_memory_todos",
                {
                    "task_ids": memory.sorted_task_ids if sort_by_date else memory.task_ids,
                    "layout": "table" if table else "list",
                },
            )
            if arranged.status == "ok":
                rows = arranged.data["rows"]
                content = (
                    "| 事项 | 截止日期 |\n| --- | --- |\n"
                    + "\n".join(f"| {r['title']} | {r['due_date']} |" for r in rows)
                    if table
                    else "\n".join(f"- {r['title']} · {r['due_date']}" for r in rows)
                )
            else:
                content = arranged.data["message"]
        if "save_todos" in allowed and notice_read:
            items = [
                {
                    "task_id": "submit-summary",
                    "title": "提交课程总结",
                    "due_date": "2026-11-04",
                    "source_id": "notice-week",
                },
                {
                    "task_id": "reserve-lab",
                    "title": "预约实验室",
                    "due_date": "2026-11-06",
                    "source_id": "notice-week",
                },
            ]
            result = await call("save_todos", {"items": items})
            if result.status == "denied":
                result = await call("save_todos", {"items": items})
            content = (
                "写入成功。请在“产物”打开待办清单，核对每项的日期和来源。"
                if result.status == "ok"
                else result.data["message"]
            )
        content = "【演示】\n\n" + content
        yield RuntimeEvent(kind="message.delta", payload={"message_id": "demo-message", "delta": content})
        yield RuntimeEvent(
            kind="message.completed",
            payload={"message_id": "demo-message", "role": "assistant", "content": content},
        )
        self.usage_by_run[request.run_id] = {"input_tokens": None, "output_tokens": None, "model_calls": 0}


def notice_sample(instruction):
    if "表格" in instruction:
        text = (
            "| 事项 | 截止日期 |\n| --- | --- |\n| 提交课程总结 | 2026-11-04 |\n| 预约实验室 | 2026-11-06 |"
        )
    elif any(word in instruction for word in ("清单", "列表", "日期", "截止", "待办", "逐条", "分点")):
        text = "- 2026-11-04 前提交课程总结。\n- 2026-11-06 前预约实验室。"
    else:
        text = "课程通知里有两件事要办，先交课程总结，再预约实验室。"
    if any(word in instruction for word in ("缺", "确认", "猜", "方式", "渠道", "规则")):
        text += "\n\n通知没有写明提交渠道和预约办法。这两项需要向课程负责人确认。"
    if "来源" in instruction:
        text += "\n\n来源为本关《课程通知》。"
    return text


async def workshop_reply(request, call):
    """Demo exercises use the real local tools and approval broker, never a provider."""
    lab = request.workshop
    text = request.messages[-1].content
    if lab["kind"] == "connectors":
        result = await call("query_calendar", {"event_id": "course-report"})
        if result.status != "ok":
            return result.data["message"]
        event = result.data["event"]
        return f"日历回执显示，{event['title']}安排在 {event['starts_at'][:16].replace('T', ' ')}（上海时间），地点是{event['room']}。"
    if lab["kind"] == "retrieval":
        visitors = any(w in text for w in ("访客", "客人", "来访", "带几", "同行", "参观者"))
        query = "实验室访客登记 人数" if visitors else "实验室 预约 提前 工作日"
        search = await call("search_passages", {"query": query})
        found = {p["passage_id"]: p for p in search.data["passages"]}
        amount, unit, follow = None, "unknown", "请向实验室管理员确认允许携带的访客人数。"
        if visitors:
            ids = ["handbook-current-3"] if "handbook-current-3" in found else []
            summary = (
                "现行手册 §3 只写了登记要求，没有说明可以带几人。" if ids else "所选材料不足以确认访客规定。"
            )
        elif "handbook-current-2" in found:
            amount, unit, follow = 2, "working_days", ""
            ids = ["handbook-current-2"]
            summary = "按现行手册 §2，预约实验室须至少提前 2 个工作日。"
        elif "handbook-old-2" in found:
            amount, unit, follow = 1, "days", ""
            ids = ["handbook-old-2"]
            summary = "这次只找到旧版 §2 的 1 天规定。它已失效，请补选现行手册再查。"
        else:
            ids = []
            summary = "当前资料中没有找到有效的预约期限。"
            follow = "请向管理员确认最新预约规定。"
        result = await call(
            "answer_with_sources",
            {
                "question": "visitors" if visitors else "booking",
                "conclusion": "specified" if amount else "insufficient",
                "amount": amount,
                "unit": unit,
                "passage_ids": ids,
                "follow_up": follow,
            },
        )
        return summary + follow if result.status == "ok" else result.data["message"]
    if lab["kind"] == "collaboration":
        if lab["role"] == "review" and not lab["has_source"]:
            return "没有收到可核对的更正单，不能确认地点是否变动。请先补充来源。"
        return {
            "draft": "各位同学，周五 15:00 请到 A301 参加课程汇报。",
            "review": "依据更正单，教室应从 A301 改为 B204，时间保持不变。",
            "revision": "各位同学，周五 15:00 请到 B204 参加课程汇报。",
        }[lab["role"]]
    if lab["kind"] == "scheduling":
        return "本周待办\n\n- 周三提交读书报告。\n- 周五参加小组汇报。"
    result = await call("save_harness_output", {"rows": lab["rows"]})
    if result.status != "ok":
        return result.data["message"]
    return "文件已经写入本次实训的工作区。请打开实际文件核对每一栏。\n\n" + result.data["preview"]
