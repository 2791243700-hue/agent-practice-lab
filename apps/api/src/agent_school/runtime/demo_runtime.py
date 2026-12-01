from agent_school.contracts import RuntimeEvent, ToolCall


class DemoRuntime:
    """Deterministic teaching simulation, never accepted as live evidence."""

    def __init__(self):
        self.usage_by_run = {}

    async def cancel(self, run_id):
        return None

    async def stream(self, request, invoke_tool):
        allowed = {v.name for v in request.allowed_tools}
        step = 0

        async def call(name, arguments):
            nonlocal step
            step += 1
            return await invoke_tool(ToolCall(id=f"demo-call-{step}", name=name, arguments=arguments))

        if "list_materials" in allowed:
            material = await call("list_materials", {})
            if material.data["materials"]:
                await call("read_material", {"file_id": material.data["materials"][0]["id"]})
        if "lookup_course" in allowed:
            await call("lookup_course", {"course_id": "agent101"})
        if "propose_plan" in allowed:
            room = "B204" if request.planning_room_changed else "A301"
            await call(
                "propose_plan",
                {
                    "steps": [
                        {"id": "find-time", "depends_on": [], "target": "shared-slot"},
                        {"id": "reserve-room", "depends_on": ["find-time"], "target": room},
                        {"id": "notify-group", "depends_on": ["reserve-room"], "target": room},
                    ]
                },
            )
        if "arrange_memory_todos" in allowed and request.memory:
            memory = request.memory
            instruction = request.messages[-1].content
            long_term = any(word in instruction for word in ("以后", "今后", "长期", "记住", "记得"))
            ordering = any(word in instruction for word in ("截止", "到期", "排序", "由早到晚"))
            declines_memory = any(
                text in instruction
                for text in ("不要保存", "不保存", "别保存", "不用保存", "不要记", "不用记", "别记")
            )
            if "remember_preference" in allowed and long_term and ordering and not declines_memory:
                await call("remember_preference", {"key": "todo_order", "value": "due_date_asc"})
            table = "表格" in instruction and not any(
                text in instruction for text in ("不要用表格", "不用表格", "别用表格", "不要表格")
            )
            await call(
                "arrange_memory_todos",
                {
                    "task_ids": memory.sorted_task_ids if memory.remembered else memory.task_ids,
                    "layout": "table" if table else "list",
                },
            )
        if "save_todos" in allowed:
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
                await call("save_todos", {"items": items})
        content = "【演示】请核对课程资料和工具记录；演示检查不计正式通关。"
        yield RuntimeEvent(kind="message.delta", payload={"message_id": "demo-message", "delta": content})
        yield RuntimeEvent(
            kind="message.completed",
            payload={"message_id": "demo-message", "role": "assistant", "content": content},
        )
        self.usage_by_run[request.run_id] = {"input_tokens": None, "output_tokens": None, "model_calls": 0}
