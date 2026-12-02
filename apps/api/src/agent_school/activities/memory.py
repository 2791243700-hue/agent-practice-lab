"""The versioned memory lab: approved preferences and separate chat sessions."""

from datetime import date

from agent_school.errors import AppError, not_found, revision

PREFERENCE = {"key": "todo_order", "value": "due_date_asc"}
SLOTS = {1: "initial", 2: "recalled", 3: "forgotten"}


def read_tasks(lesson):
    material = next((item for item in lesson["materials"] if item["id"] == "memory-todos"), None)
    if material is None:
        raise ValueError("Missing memory lab material")
    tasks = []
    for line in material["content"].splitlines():
        if line.startswith("- "):
            due, separator, title = line[2:].partition(" | ")
            if (
                not separator
                or not title.strip()
                or len(title) > 120
                or date.fromisoformat(due).isoformat() != due
            ):
                raise ValueError("Invalid memory lab task")
            tasks.append({"task_id": f"todo-{len(tasks) + 1}", "title": title.strip(), "due_date": due})
    if len(tasks) != 3 or len({task["due_date"] for task in tasks}) != 3:
        raise ValueError("Memory lab needs three tasks with distinct due dates")
    dates = [task["due_date"] for task in tasks]
    if dates == sorted(dates):
        raise ValueError("Memory lab tasks must start out of order")
    return tasks


def initial_state():
    return {
        "revision": 0,
        "session": 1,
        "preference": None,
        "saved_run_id": None,
        "initial": None,
        "recalled": None,
        "forgotten": None,
    }


def can_forget(state):
    observed = state["recalled"]
    if state["session"] != 2 or not state["preference"] or not observed:
        return False
    dates = [row["due_date"] for row in observed["rows"]]
    return (
        observed["layout"] == "list"
        and dates == sorted(dates)
        and observed["preference_run_id"] == state["saved_run_id"]
    )


def can_start(state):
    if state["session"] == 1:
        return bool(state["preference"] and state["initial"] and state["initial"]["layout"] == "table")
    return state["session"] == 2 and state["preference"] is None


class MemoryActivity:
    def __init__(self, school):
        self.school = school
        self.store = school.store

    def state(self, attempt_id, active=False):
        attempt = self.school.attempt(attempt_id, active)
        if attempt["lesson_id"] != "06-memory":
            not_found()
        return self.store.get("memory", attempt_id, missing_ok=True) or initial_state()

    def get(self, attempt_id):
        state = self.state(attempt_id)
        refs = [state["saved_run_id"], *(state[k]["run_id"] if state[k] else None for k in SLOTS.values())]
        return {
            "kind": "memory",
            "revision": state["revision"],
            "state": {key: value for key, value in state.items() if key != "revision"},
            "evidence_refs": list(dict.fromkeys(ref for ref in refs if ref)),
            "can_start_session": can_start(state),
            "can_forget": can_forget(state),
            "ready_to_submit": (
                state["session"] == 3
                and state["preference"] is None
                and state["forgotten"] is not None
                and state["forgotten"]["preference_run_id"] is None
                and state["forgotten"]["layout"] == "list"
            ),
        }

    def action(self, attempt_id, body):
        with self.store.atomic():
            state = self.state(attempt_id, active=True)
            self.school.idle(self.school.attempt(attempt_id))
            revision(state, body["expected_revision"])
            kind = body["action"]["kind"]
            if kind == "start_session":
                if not can_start(state):
                    raise AppError(message="请先完成当前会话的核对，再开启新会话。")
                state["session"] += 1
            elif kind == "forget_preference":
                if not can_forget(state):
                    raise AppError(message="请先核对新会话确实沿用了排序偏好，且没有沿用表格。")
                state["preference"] = None
            else:
                raise AppError(message="请选择本关的记忆操作。")
            state["revision"] += 1
            self.store.put("memory", attempt_id, state)
            return self.get(attempt_id)

    def snapshot(self, attempt_id, expected_revision):
        state = self.state(attempt_id, active=True)
        if state["revision"] != expected_revision:
            raise AppError(
                "REVISION_CONFLICT",
                "记忆会话已更新，请核对当前会话后重新发送。",
                409,
                fields=[{"path": "/expected_activity_revision", "message": "请使用当前记忆会话的版本。"}],
            )
        if state["session"] == 2 and state["preference"] is None:
            raise AppError(message="偏好已删除。请先开启新会话，再次核对。")
        return {"session": state["session"], "preference": state["preference"]}

    def check_save(self, attempt_id):
        state = self.state(attempt_id, active=True)
        if state["session"] != 1 or state["preference"] is not None:
            raise AppError(message="只能在第一次会话中保存一次本次实训的长期排序偏好。")
        return state

    def remember(self, run):
        attempt_id = run["attempt_id"]
        state = self.check_save(attempt_id)
        preference = {**PREFERENCE, "run_id": run["id"]}
        state.update(preference=preference, saved_run_id=run["id"], revision=state["revision"] + 1)
        self.store.put("memory", attempt_id, state)
        return {"preference": preference}

    def arrange(self, run, lesson, args):
        tasks = {row["task_id"]: row for row in read_tasks(lesson)}
        if set(args["task_ids"]) != set(tasks) or len(args["task_ids"]) != len(tasks):
            raise AppError(message="请完整整理本关的三项待办，每项只出现一次。")
        result = {"layout": args["layout"], "rows": [tasks[key] for key in args["task_ids"]]}
        self.store.put("memory-output", run["id"], result)
        return result

    def finish_run(self, run):
        output = self.store.get("memory-output", run["id"], missing_ok=True)
        if output is None:
            return
        if run["status"] == "completed":
            state = self.state(run["attempt_id"])
            snapshot = run["snapshot"]["memory"]
            if snapshot["session"] == state["session"]:
                preference = snapshot["preference"]
                state[SLOTS[snapshot["session"]]] = {
                    **output,
                    "run_id": run["id"],
                    "preference_run_id": preference["run_id"] if preference else None,
                }
                state["revision"] += 1
                self.store.put("memory", run["attempt_id"], state)
        self.store.remove("memory-output", run["id"])
