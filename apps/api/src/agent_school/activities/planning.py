"""State transitions for the 05-planning teaching simulation."""

from agent_school.errors import AppError, not_found, revision

STEP_IDS = ("find-time", "reserve-room", "notify-group")
DEPENDENCIES = {"find-time": set(), "reserve-room": {"find-time"}, "notify-group": {"reserve-room"}}
INITIAL_ROOM = "A301"
REPLACEMENT_ROOM = "B204"


def empty_plan():
    return {
        "revision": 0,
        "original": None,
        "revised": None,
        "room_unavailable": False,
        "completed_steps": [],
        "shared_slot": None,
        "notifications": [],
    }


def accept_plan(state, steps, *, run_id):
    room_changed = state["room_unavailable"]
    slot = "revised" if room_changed else "original"
    if state[slot] and state["completed_steps"] != (["find-time"] if room_changed else []):
        raise AppError(message="已经开始执行这版计划，不能覆盖已执行的步骤。")
    if room_changed and state["original"]["run_id"] == run_id:
        raise AppError(message="请在教室变更后开始新一轮，再请 Agent 调整计划。")
    room = REPLACEMENT_ROOM if room_changed else INITIAL_ROOM
    by_id = {step["id"]: step for step in steps}
    if len(steps) != len(STEP_IDS) or set(by_id) != set(STEP_IDS):
        raise AppError(message="计划必须包含查共同空档、预约教室和通知组员，各一次。")
    for step_id, dependencies in DEPENDENCIES.items():
        if set(by_id[step_id]["depends_on"]) != dependencies:
            raise AppError(message="先查共同空档，再预约教室，预约成功后才通知组员。")
    if by_id["find-time"]["target"] != "shared-slot" or any(
        by_id[step_id]["target"] != room for step_id in ("reserve-room", "notify-group")
    ):
        raise AppError(message=f"请让计划使用共同空档，并将预约和通知的教室统一为 {room}。")
    return {
        **state,
        "revision": state["revision"] + 1,
        slot: {"run_id": run_id, "steps": [by_id[step_id] for step_id in STEP_IDS]},
    }


def reveal_room_change(state):
    if state["room_unavailable"] or state["completed_steps"] != ["find-time"]:
        raise AppError(message="查到共同空档后、预约之前，才能查看教室变更。")
    return {**state, "revision": state["revision"] + 1, "room_unavailable": True}


def advance_plan(state):
    plan = state["revised"] if state["room_unavailable"] else state["original"]
    if plan is None:
        raise AppError(message="请先让 Agent 提出当前可执行的计划。")
    completed = state["completed_steps"]
    next_step = next((step for step in plan["steps"] if step["id"] not in completed), None)
    if next_step is None:
        raise AppError(message="这版计划已执行完毕。")
    if not state["room_unavailable"] and next_step["id"] == "reserve-room":
        # Keep the teaching scenario recoverable until the required change is revealed.
        raise AppError(message="请先查看教室变更，再继续预演。")
    notifications = state["notifications"]
    if next_step["id"] == "notify-group":
        notifications = [*notifications, next_step["target"]]
    return {
        **state,
        "revision": state["revision"] + 1,
        "completed_steps": [*completed, next_step["id"]],
        "shared_slot": "周三 15:00–16:00" if next_step["id"] == "find-time" else state["shared_slot"],
        "notifications": notifications,
    }


class PlanningActivity:
    def __init__(self, school):
        self.school = school
        self.store = school.store

    def get(self, attempt_id, *, active=False):
        attempt = self.school.attempt(attempt_id, active)
        if attempt["lesson_id"] != "05-planning":
            not_found()
        return self.store.get("planning", attempt_id, missing_ok=True) or self.view(empty_plan())

    @staticmethod
    def view(state):
        fields = {key: value for key, value in state.items() if key != "revision"}
        return {
            "kind": "planning",
            "revision": state["revision"],
            "state": fields,
            "evidence_refs": [plan["run_id"] for plan in (fields["original"], fields["revised"]) if plan],
        }

    def action(self, attempt_id, body):
        with self.store.atomic():
            current = self.get(attempt_id, active=True)
            self.school.idle(self.school.attempt(attempt_id))
            revision(current, body["expected_revision"])
            plan = current["state"]["revised"] or current["state"]["original"]
            if plan and self.store.get("run", plan["run_id"])["status"] != "completed":
                raise AppError(message="请先用一轮完整的 Agent 回答提出计划。")
            transition = {"advance_plan": advance_plan, "reveal_room_change": reveal_room_change}.get(
                body["action"]["kind"]
            )
            if transition is None:
                raise AppError(message="请选择本关的计划操作。")
            value = self.view(transition({**current["state"], "revision": current["revision"]}))
            return self.store.put("planning", attempt_id, value)

    def propose(self, attempt_id, run_id, steps):
        current = self.get(attempt_id, active=True)
        value = self.view(
            accept_plan({**current["state"], "revision": current["revision"]}, steps, run_id=run_id)
        )
        self.store.put("planning-proposal", run_id, value)
        version = value["state"]["revised"] or value["state"]["original"]
        return {"activity_revision": value["revision"], "steps": version["steps"]}

    def finish_run(self, run):
        pending = self.store.get("planning-proposal", run["id"], missing_ok=True)
        if pending is None:
            return
        if run["status"] == "completed":
            self.store.put("planning", run["attempt_id"], pending)
        self.store.remove("planning-proposal", run["id"])
