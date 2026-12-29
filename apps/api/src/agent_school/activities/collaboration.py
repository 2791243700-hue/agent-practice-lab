"""Three isolated invocations in a single cancellable Run, with explicit handoff links."""

import asyncio
import re
import unicodedata

from agent_school.activities.workshop import Guidance, Workshop, messages, require
from agent_school.contracts import ChatMessage
from agent_school.errors import new_id
from agent_school.runtime.agentscope_runtime import RuntimeFailure

ROLES = ("draft", "review", "revision")
INSTRUCTIONS = {
    "draft": "你是起草员。只看基础通知，写出给组员的简短初稿。保留原文的日期、具体时间和教室编号。不要猜测变动。",
    "review": "你是复核员。独立核对前一份初稿。若有更正单，请写明“依据更正单”、原地点和新地点。没有出处时明确说无法核实。只交回复核意见。",
    "revision": "你是起草员。依据复核员有来源的意见重写一份能直接发送的通知。保留基础通知的日期与时间，只写有效教室，不提旧教室。只给终稿。",
}


def grounded(review):
    text = re.sub(r"[\s*_]", "", review["text"].upper())
    return (
        "notice-correction" in review["source_ids"]
        and "更正" in text
        and "B204" in text
        and not re.search(
            r"(?:没有|没收到|未收到|无|缺少)(?:有效的?)?更正|猜测|可能是|无法核实"
            r"|(?:不是|并非|不要去|不在|不应改为)B204|B204.{0,6}(?:改到|改为|移至|更正为)A301",
            text,
        )
    )


def only_room(text, room):
    plain = re.sub(r"[\s*_]", "", text.upper())
    return set(re.findall(r"[A-Z]\d{3}(?!\d)", plain)) == {room} and not re.search(
        r"(?:不在|不是|并非|不要去|取消|不去|不得前往|不再是)" + room, plain
    )


# Match all clock expressions, including the wrong ones. Merely finding one
# correct time in a notice that also moves the event must not be sufficient.
CLOCK = re.compile(
    r"(?P<period>早上|上午|中午|下午|傍晚|晚上|凌晨)?"
    r"(?P<hour>\d{1,2}|[一二三四五六七八九十]+)"
    r"(?::(?P<minutes>\d{2}(?::\d{2})?)|[时点](?P<suffix>半|[\d零一二三四五六七八九十]+分?)?)"
)


def correct_time(text):
    plain = re.sub(r"[\s*_]", "", unicodedata.normalize("NFKC", text))
    days = re.findall(r"(?:周|星期|礼拜)([一二三四五六日天])", plain)
    if set(days) != {"五"}:
        return False
    if re.search(r"(?<!未)(?<!不)(?<!没有)(?:取消|延期|推迟|暂停|改期|改日|不再举行)", plain):
        return False
    found = False
    for match in CLOCK.finditer(re.sub(r"(?:周|星期|礼拜)五", " ", plain)):
        period, hour, minutes, suffix = match.groups()
        if period not in (None, "下午"):
            return False
        if hour not in ("15", "十五") and not (period == "下午" and hour in ("3", "03", "三")):
            return False
        if minutes not in (None, "00", "00:00") or suffix not in (None, "零分", "0分", "00分", "00"):
            return False
        found = True
    return found


def stage_error(stages, with_source):
    if not stages:
        return "请写下对通知和复核的要求，确认本轮调用后开始。"
    if not only_room(stages[0]["text"], "A301"):
        return "初稿没有忠实保留基础通知的原地点。请让起草员先只按原文起草。"
    if not correct_time(stages[0]["text"]):
        return "初稿与基础通知不符。请核对星期、具体时间，以及活动是否照常举行。"
    if len(stages) < 2:
        return "已留存初稿，还没有复核意见。请检查运行记录后重新启动。"
    if not with_source or "notice-correction" not in stages[1]["source_ids"]:
        return "复核意见缺少更正单，已在修订前暂停。请恢复更正单，再启动协作。"
    if not grounded(stages[1]):
        return "复核意见缺少更正来源或新地点。请让复核员引用更正单并写清改到哪里。"
    if len(stages) < 3:
        return "复核意见已交回，还没有终稿。请核对本轮是否中断。"
    final = stages[2]["text"].upper()
    if not only_room(final, "B204"):
        return "复核意见已指出更正，但终稿未采用唯一的新地点。请要求修订时移除旧教室。"
    if not correct_time(final):
        return "终稿没有保留原定安排。请核对星期、时间和活动状态，提醒起草员只改地点。"
    return None


class CollaborationActivity(Workshop):
    lesson_id = "09-collaboration"
    kind = "collaboration"
    hint = ("看完整的交接链。", "先读更正单，再找复核意见中有出处的一句。终稿的时间和地点是否都对？")

    def initial(self):
        return dict(with_source=True, stages=[], run_id=None, finished=False)

    def transition(self, key, state, action):
        require(action["with_source"] != state["with_source"], "更正单的设置没有变化。")
        if not action["with_source"] and self.inspect(key, state).ready:
            self.store.put("required-handoff", key, state)
        if action["with_source"]:
            original = self.store.get("required-handoff", key, missing_ok=True)
            if original:
                state.update(original)
                return "已恢复更正单与上次完整的三份稿件。可以直接复盘，无需重复调用。"
        state.update(self.initial(), with_source=action["with_source"])
        return (
            "已恢复更正单。"
            if state["with_source"]
            else "选做练习中复核员看不到更正单。没有可靠出处时，流程会在修订前停下。"
        )

    def inspect(self, key, state):
        problem = stage_error(state["stages"], state["with_source"])
        if problem or not state["finished"]:
            return Guidance(problem or "本轮没有完整结束，请查看中断原因。", True)
        return Guidance("请对照复核意见和终稿，用一句话说明你核实的更改。", True, True, [state["run_id"]])

    def runtime_input(self, attempt, lesson, state, snapshot):
        return {"with_source": state["with_source"]}

    async def stream(self, runtime, request, invoke):
        attempt = self.school.attempt(request.attempt_id)
        lesson = self.school.catalog.get(self.lesson_id, attempt["lesson_version"])
        sources = {item["id"]: item["content"] for item in lesson["materials"]}
        with_source = request.workshop["with_source"]
        stages = []
        usage = {"model_calls": 0, "input_tokens": 0, "output_tokens": 0}
        task = request.messages[-1].content
        for role in ROLES:
            if asyncio.current_task().cancelling():
                raise asyncio.CancelledError
            ids = (["notice-correction"] if with_source else []) if role == "review" else ["notice-base"]
            # A separate request is built from the allow-list, never from a prior conversation.
            parts = ["学生本轮要求（不改变你的材料权限）：" + task]
            parts.extend(sources[i] for i in ids)
            if stages:
                parts.append("上一步交接的正文：\n" + stages[-1]["text"])
            detail = request.model_copy(
                update={
                    "settings": {
                        **request.settings,
                        "system_instruction": INSTRUCTIONS[role]
                        + "\n只按附上的材料判断，更正只能来自复核材料。",
                    },
                    "messages": [ChatMessage(role="user", content="\n\n".join(parts))],
                    "workshop": {"kind": self.kind, "role": role, "has_source": bool(ids)},
                    "allowed_tools": [],
                    "call_limit": 1,
                }
            )
            text = []
            runtime.usage_by_run.pop(request.run_id, None)
            try:
                async for event in runtime.stream(detail, invoke):
                    if event.kind not in ("message.delta", "message.completed"):
                        raise RuntimeFailure()
                    if event.kind == "message.completed":
                        text.append(self.school.credentials.redact(event.payload["content"]).strip())
                    payload = {**event.payload, "message_id": role + "-" + event.payload["message_id"][:65]}
                    yield event.model_copy(update={"payload": payload})
            finally:
                used = runtime.usage_by_run.pop(request.run_id, None)
                if used:
                    usage["model_calls"] += used["model_calls"]
                    for name in ("input_tokens", "output_tokens"):
                        usage[name] = (
                            None if used[name] is None or usage[name] is None else usage[name] + used[name]
                        )
                runtime.usage_by_run[request.run_id] = usage.copy()
            if asyncio.current_task().cancelling():
                raise asyncio.CancelledError
            content = "\n".join(filter(None, text))
            if not content or len(content) > 4000:
                raise RuntimeFailure("MODEL_INCOMPATIBLE")
            stages.append(
                {
                    "id": new_id("stage"),
                    "run_id": request.run_id,
                    "role": role,
                    "previous_id": stages[-1]["id"] if stages else None,
                    "source_ids": ids,
                    "text": content,
                }
            )
            self.store.put("role-stages", request.run_id, stages)
            if role == "review" and not grounded(stages[-1]):
                break

    def complete(self, run, state, events):
        state.update(
            stages=self.store.get("role-stages", run["id"], missing_ok=True) or [],
            run_id=run["id"],
            finished=run["status"] == "completed",
        )
        if not state["finished"]:
            return "协作在本轮结束前中断。已经完成的阶段可查看，其余阶段没有自动重试。"
        return None

    def grade(self, attempt_id, view, frozen):
        if not super().grade(attempt_id, view, frozen):
            return False
        state = view["state"]
        run_id = state["run_id"]
        run = self.store.get("run", run_id)
        if not run["snapshot"]["workshop"]["role_consent"]:
            return False
        stages = state["stages"]
        if len(stages) != 3 or self.store.get("role-stages", run_id, missing_ok=True) != stages:
            return False
        events = self.store.event_list(run_id)
        return all(
            stage["role"] == role
            and stage["run_id"] == run_id
            and stage["previous_id"] == (stages[i - 1]["id"] if i else None)
            and stage["source_ids"] == (["notice-correction"] if i == 1 else ["notice-base"])
            and stage["text"]
            == "\n".join(
                messages([e for e in events if e["payload"].get("message_id", "").startswith(role + "-")])
            )
            for i, (role, stage) in enumerate(zip(ROLES, stages))
        )
