"""Virtual time only. No background timer, wall-clock changes or provider calls."""

import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import insert, select, update
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from agent_school.activities.workshop import Guidance, Workshop, messages, require
from agent_school.errors import new_id
from agent_school.models import occurrences, practice_inbox

# Fixed UTC+8 teaching dates in Shanghai. Works offline on Windows without tzdata.
FIRST = datetime(2026, 12, 7, 0, 0, tzinfo=timezone.utc)
MINUTE = timedelta(minutes=1)


def stamp(dt):
    return dt.isoformat().replace("+00:00", "Z")


def record(row, when, result, message):
    if row["log"] and row["log"][-1]["result"] == result == "replayed":
        row["log"].pop()
    row["log"].append({"at": when, "result": result, "message": message})


def valid_digest(text):
    # The two pairs may be phrased either way around, e.g. “周三交报告” or “报告（周三）”.
    if len(text) > 2000:
        return False
    plain = re.sub(r"[^\S\n]+|[*_]", "", text).replace("星期", "周").replace("礼拜", "周")
    if re.search(r"取消|延期|推迟|无需|不用|不交|不必|不参加|改到|改为", plain):
        return False
    matches = list(re.finditer(r"周[一二三四五六日天]|读书报告|小组汇报", plain))
    tokens = [m.group() for m in matches]
    if len(tokens) != 4 or set(tokens[:2]) != {"周三", "读书报告"} or set(tokens[2:]) != {"周五", "小组汇报"}:
        return False
    if tokens.index("周三") % 2 == tokens.index("周五") % 2:
        return True
    # Mixed word order needs a boundary separating the two clauses.
    gap = plain[matches[1].end() : matches[2].start()]
    return bool(re.search(r"[\n，。；,;！？]", gap))


def recovered(state):
    schedule = state["schedule"]
    if (
        not schedule
        or schedule["fault"] != "temporary"
        or not schedule["empty_at_start"]
        or not state["occurrences"]
    ):
        return False
    first = state["occurrences"][0]
    mails = [m for m in state["inbox"] if m["occurrence_id"] == first["id"]]
    return bool(
        first["status"] == "delivered"
        and first["tries"] == 2
        and first["replays"] > 0
        and first["scheduled_at_utc"] == stamp(FIRST)
        and [(e["result"], e["at"]) for e in first["log"][:2]]
        == [("temporary", stamp(FIRST)), ("delivered", stamp(FIRST + MINUTE))]
        and any(e["result"] == "replayed" for e in first["log"][2:])
        and len(mails) == 1
        and mails[0]["content"] == schedule["content"]
    )


class SchedulingActivity(Workshop):
    kind = "scheduling"
    lesson_id = "10-scheduling"
    hint = (
        "投递只使用你确认过的摘要。",
        "对照同一期的尝试时间、投递结果和收件箱。什么时候可以重试，什么时候要先查记录？",
    )

    def __init__(self, school):
        super().__init__(school)
        self.recover()

    def initial(self):
        return dict(draft=None, schedule=None, clock=stamp(FIRST - MINUTE), occurrences=[], inbox=[])

    def runtime_input(self, attempt, lesson, state, snapshot):
        return {"instruction": "\n本周待办：\n" + lesson["materials"][0]["content"]}

    def complete(self, run, state, events):
        if run["status"] != "completed" or not messages(events):
            return "没有生成完整的周报，未开启投递。"
        text = "\n".join(messages(events))
        valid = valid_digest(text)
        state["draft"] = {"run_id": run["id"], "content": text[:2000], "valid": valid}
        if not valid:
            return "请让 Agent 按星期顺序写两项待办，保留“周三”和“周五”及原事项，全文不超过 2000 字。"
        return "请读一遍周报，确认要投递的内容和范围。"

    def read(self, attempt_id, active=False):
        current = super().read(attempt_id, active)
        state = current["state"]
        state["can_restore"] = self.store.get("required-schedule", attempt_id, missing_ok=True) is not None
        state.update(occurrences=[], inbox=[])
        if state["schedule"]:
            where = (
                occurrences.c.owner_id == "local-owner",
                occurrences.c.attempt_id == attempt_id,
                occurrences.c.schedule_id == state["schedule"]["id"],
            )
            with self.store.atomic() as conn:
                state["occurrences"] = list(
                    conn.execute(
                        select(occurrences.c.data).where(*where).order_by(occurrences.c.scheduled_at_utc)
                    ).scalars()
                )
                state["inbox"] = [
                    dict(row)
                    for row in conn.execute(
                        select(practice_inbox)
                        .join(occurrences)
                        .where(*where)
                        .order_by(occurrences.c.scheduled_at_utc)
                    ).mappings()
                ]
        return current

    def save(self, key, current, notice=None):
        # The normalized tables, not a second copy in the activity, own the delivery record.
        current["state"] = {
            k: v for k, v in current["state"].items() if k not in ("occurrences", "inbox", "can_restore")
        }
        super().save(key, current, notice)

    def inspect(self, key, state):
        if not state["schedule"]:
            if state["draft"] and state["draft"]["valid"]:
                return Guidance("读完周报，选择首次临时失败并确认投递。需要修改也可以再生成。", True)
            return Guidance("先请 Agent 根据本周待办，按星期写一封两项周报。", True)
        rows = state["occurrences"]
        if not rows:
            return Guidance("距首次投递还有 1 分钟。将练习时钟推进到 08:00。")
        last = rows[-1]
        if recovered(state):
            step = "同一期已重放。请对照尝试次数和收件箱，写下判断。"
            if len(rows) > 1:
                if last["status"] == "retry_wait":
                    step = "新的一期首次投递失败，请推进到重试时间。第一期的必做记录已保留，仍可复盘。"
                elif last["status"] == "delivered" and not last["replays"]:
                    step = "新的一期已送达，可以重放本期。复盘时请展开“回看往期投递”核对第一期。"
                else:
                    step = "展开“回看往期投递”，比较不同周的邮件和同一期的重放，再复盘第一期。"
            return Guidance(
                step,
                ready=True,
                refs=[state["schedule"]["run_id"]],
            )
        if last["status"] == "retry_wait":
            return Guidance("已确认本次没有写入。将时钟推进到下次重试，看看邮件数怎样变化。")
        if last["status"] == "stopped":
            return Guidance("自动重试已停止。核对故障原因后，可手动确认修复并恢复。")
        if last["status"] == "needs_review":
            return Guidance("没有收到回执，先查收件箱核实结果，避免重复发送。")
        if state["schedule"]["fault"] != "temporary":
            if state.get("can_restore"):
                return Guidance("选做演练已结束。点“返回已完成的必做”就能复盘，无需重做。")
            return Guidance("选做演练已结束。要完成必做，请结束这次投递，选择“首次临时失败”重新开始。")
        return Guidance("已恢复投递。请重放同一期的触发，再看是否多了一封。")

    def transition(self, key, state, action):
        kind = action["kind"]
        if kind == "restore_schedule":
            original = self.store.get("required-schedule", key, missing_ok=True)
            require(original, "还没有已完成的必做投递可以找回。")
            state.update(original)
            self.store.remove("required-schedule", key)
            return "已回到上次完成的必做演练。只读取原来的记录，没有再次投递或调用模型。"
        if kind == "arm_schedule":
            draft = state["draft"]
            require(
                not state["schedule"] and draft and draft["valid"] and draft["run_id"] == action["run_id"],
                "请核对最新有效周报，再确认投递。",
            )
            state.update(
                clock=stamp(FIRST - MINUTE),
                schedule={
                    "id": new_id("schedule"),
                    "run_id": draft["run_id"],
                    "content": draft["content"],
                    "scope": "practice_inbox",
                    "zone": "Asia/Shanghai",
                    "weekly": "Monday 08:00",
                    "fault": action["fault"],
                    "empty_at_start": not state["inbox"],
                },
            )
            return "仅在这次实训内投递。已冻结周报正文，推进、重试和重放都不再调用模型。"
        require(state["schedule"], "请先生成周报，并确认本地投递范围。")
        if kind == "disarm_schedule":
            if recovered(state):
                self.store.put(
                    "required-schedule", key, {k: state[k] for k in ("draft", "clock", "schedule")}
                )
            state.update(schedule=None, clock=stamp(FIRST - MINUTE))
            return "已结束这次模拟投递。可以用同一份周报开启新的演练。"
        with self.store.atomic() as conn:
            rows = state["occurrences"]
            row = rows[-1] if rows else None
            if kind == "advance_clock":
                if row and row["status"] == "retry_wait":
                    state["clock"] = row["next_retry"]
                else:
                    require(not row or row["status"] == "delivered", "请先核对并处理当前期的故障。")
                    require(
                        not row or state["schedule"]["fault"] != "temporary" or row["replays"],
                        "请先重放当前期，核实没有重复投递。",
                    )
                    require(len(rows) < 12, "已演练 12 周。可结束本次投递再重新练习。")
                    state["clock"] = stamp(FIRST + timedelta(weeks=len(rows)))
                    row = dict(
                        id=new_id("delivery"),
                        schedule_id=state["schedule"]["id"],
                        scheduled_at_utc=state["clock"],
                        status="pending",
                        next_retry=None,
                        tries=0,
                        replays=0,
                        log=[],
                    )
                    conn.execute(
                        insert(occurrences).values(
                            id=row["id"],
                            attempt_id=key,
                            owner_id="local-owner",
                            schedule_id=row["schedule_id"],
                            scheduled_at_utc=row["scheduled_at_utc"],
                            data=row,
                        )
                    )
                self.deliver(conn, state, row)
            elif kind == "replay_occurrence":
                require(row and row["status"] == "delivered", "请先完成同一期投递。")
                require(self.received(conn, state, row), "找不到原邮件，请先核对收件箱。")
                row["replays"] += 1
                record(row, state["clock"], "replayed", "查到同一期已有邮件，跳过重复写入。")
            else:
                require(
                    row and row["status"] in ("stopped", "needs_review"),
                    "只有已停止或结果不明的投递需要人工恢复。",
                )
                if row["status"] == "stopped":
                    record(row, state["clock"], "manual", "已确认故障排除，使用同一期编号恢复。")
                    self.deliver(conn, state, row, manual=True)
                elif not self.reconcile(conn, state, row):
                    return "仍然没有查到正文一致的邮件。已保持暂停，不会再次投递。可结束这次演练后再试。"
            self.persist(conn, row)
            return row["log"][-1]["message"]

    @staticmethod
    def persist(conn, row):
        conn.execute(update(occurrences).where(occurrences.c.id == row["id"]).values(data=row))

    @staticmethod
    def received(conn, state, row):
        existing = conn.execute(
            select(practice_inbox.c.content).where(practice_inbox.c.occurrence_id == row["id"])
        ).scalar()
        return existing == state["schedule"]["content"]

    def reconcile(self, conn, state, row):
        if self.received(conn, state, row):
            row.update(status="delivered", next_retry=None)
            record(
                row, state["clock"], "reconciled", "查到同一期的原邮件和正确正文，已确认送达，没有再写入。"
            )
            return True
        return False

    def deliver(self, conn, state, row, manual=False):
        if self.reconcile(conn, state, row):
            return
        when = state["clock"]
        fault = state["schedule"]["fault"]
        row.update(tries=row["tries"] + 1, next_retry=None)
        if not manual and fault == "permanent":
            row["status"] = "stopped"
            record(row, when, "permanent", "收件箱拒收，自动投递已停止。请先确认收件权限已恢复。")
            return
        if not manual and (fault == "persistent" or (fault == "temporary" and row["tries"] == 1)):
            if row["tries"] >= 3:
                row["status"] = "stopped"
                record(row, when, "temporary", "三次尝试均未写入，自动重试已停止。请确认收件箱已恢复。")
            else:
                row.update(
                    status="retry_wait",
                    next_retry=stamp(datetime.fromisoformat(when) + MINUTE * row["tries"]),
                )
                record(row, when, "temporary", f"收件箱暂不可用，确认没有写入。{row['tries']} 分钟后重试。")
            return
        conn.execute(
            sqlite_insert(practice_inbox)
            .values(occurrence_id=row["id"], delivered_at=when, content=state["schedule"]["content"])
            .on_conflict_do_nothing(index_elements=["occurrence_id"])
        )
        if fault == "receipt_lost" or not self.received(conn, state, row):
            row["status"] = "needs_review"
            record(row, when, "receipt_lost", "未收到可核对的回执，暂停重发。请先核查收件箱。")
        else:
            row["status"] = "delivered"
            record(row, when, "delivered", "练习收件箱已收到这一期周报。")

    def recover(self):
        with self.store.atomic() as conn:
            for attempt in self.store.list("attempt"):
                if attempt["lesson_id"] != self.lesson_id or attempt["status"] != "active":
                    continue
                current = self.read(attempt["id"])
                state = current["state"]
                if not state["schedule"] or not state["occurrences"]:
                    continue
                row = state["occurrences"][-1]
                if row["status"] == "needs_review" and self.reconcile(conn, state, row):
                    self.persist(conn, row)
                    self.save(attempt["id"], current, row["log"][-1]["message"])

    def grade(self, attempt_id, view, frozen):
        if not super().grade(attempt_id, view, frozen):
            return False
        schedule = view["state"]["schedule"]
        return valid_digest(schedule["content"]) and schedule["content"] == "\n".join(
            messages(self.store.event_list(schedule["run_id"]))
        )
