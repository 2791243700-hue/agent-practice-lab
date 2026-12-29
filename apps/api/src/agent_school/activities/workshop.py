"""Shared optimistic locking, per-run snapshots and evidence for the practical workshops."""

from dataclasses import dataclass, field

from agent_school.errors import AppError, not_found
from agent_school.service import now


@dataclass(frozen=True)
class Guidance:
    next_step: str
    can_run: bool = False
    ready: bool = False
    refs: list[str] = field(default_factory=list)


def require(condition, message):
    if not condition:
        raise AppError(message=message)


def messages(events):
    return [
        e["payload"]["content"].strip()
        for e in events
        if e["kind"] == "message.completed" and e["payload"]["content"].strip()
    ]


def results(events, name):
    return [
        e["payload"]["result"]["data"]
        for e in events
        if e["kind"] == "tool.completed"
        and e["payload"]["result"]["name"] == name
        and e["payload"]["result"]["status"] == "ok"
    ]


class Workshop:
    """Only server transitions write activity state. A GET never replays a side effect."""

    def __init__(self, school):
        self.school = school
        self.store = school.store

    def read(self, attempt_id, active=False):
        attempt = self.school.attempt(attempt_id, active)
        if attempt["lesson_id"] != self.lesson_id:
            not_found()
        current = self.store.get("workshop", attempt_id, missing_ok=True) or {
            "revision": 0,
            "state": self.initial(),
            "notice": None,
            "lesson_version": attempt["lesson_version"],
        }
        if current["lesson_version"] != attempt["lesson_version"]:
            not_found()
        return current

    def save(self, attempt_id, current, notice=None):
        current.update(revision=current["revision"] + 1, notice=notice)
        self.store.put("workshop", attempt_id, current)
        attempt = self.school.attempt(attempt_id)
        if attempt["progress"] == "not_started":
            attempt["progress"] = "in_progress"
        attempt["updated_at"] = now()
        self.store.put("attempt", attempt_id, attempt)

    def get(self, attempt_id):
        with self.store.atomic():
            current = self.read(attempt_id)
            state = current["state"]
            guide = self.inspect(attempt_id, state)
            return {
                "kind": self.kind,
                "revision": current["revision"],
                "state": state,
                "evidence_refs": list(dict.fromkeys(guide.refs)),
                "ready_to_submit": guide.ready,
                "can_run": guide.can_run,
                "next_step": guide.next_step,
                "notice": current["notice"],
            }

    @staticmethod
    def check_revision(current, expected):
        require(expected is not None, "请先加载本关的练习记录，再发送任务。")
        if expected != current["revision"]:
            raise AppError(
                "REVISION_CONFLICT",
                "练习记录已更新。请重新读取并核对后再操作。",
                409,
                fields=[{"path": "/expected_activity_revision", "message": "请使用最新的练习记录。"}],
            )

    def action(self, attempt_id, body):
        with self.store.atomic():
            current = self.read(attempt_id, True)
            self.school.idle(self.school.attempt(attempt_id))
            self.check_revision(current, body["expected_revision"])
            self.school.contracts.validate(self.kind.capitalize() + "ActionRequest", body)
            notice = self.transition(attempt_id, current["state"], body["action"])
            self.save(attempt_id, current, notice)
            return self.get(attempt_id)

    def prepare(self, attempt, body, lesson):
        view = self.get(attempt["id"])
        self.check_revision(view, body.get("expected_activity_revision"))
        require(view["can_run"], view["next_step"])
        require(bool(body["input_text"].strip()), "请写下希望 Agent 完成的任务。")
        if self.kind == "collaboration":
            require(body.get("role_consent"), "请先确认本轮最多三次角色调用，再开始协作。")
        snapshot = {
            "kind": self.kind,
            "revision": view["revision"],
            "version": None,
            "case_id": None,
            "role_consent": bool(body.get("role_consent")),
        }
        data = self.runtime_input(attempt, lesson, view["state"], snapshot)
        return snapshot, {"kind": self.kind, **data}

    def runtime_input(self, attempt, lesson, state, snapshot):
        return {}

    def finish_run(self, run):
        if "workshop" not in run["snapshot"]:
            return
        current = self.read(run["attempt_id"])
        events = self.store.event_list(run["id"])
        notice = self.complete(run, current["state"], events)
        self.save(run["attempt_id"], current, notice)

    def grade(self, attempt_id, view, frozen):
        # Each ref must be a successful run here. Never accept a client's interpretation.
        return bool(view["ready_to_submit"] and view["evidence_refs"]) and all(
            self.completed_here(attempt_id, run_id) for run_id in view["evidence_refs"]
        )

    def completed_here(self, attempt_id, run_id):
        run = self.store.get("run", run_id, missing_ok=True)
        return bool(
            run
            and run["attempt_id"] == attempt_id
            and run["status"] == "completed"
            and run["snapshot"].get("workshop", {}).get("kind") == self.kind
        )
