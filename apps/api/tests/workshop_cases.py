"""HTTP helpers for the revisioned workshops. No real account or provider is used."""

from uuid import uuid4

from conftest import create_attempt, post
from test_runs import run_body, wait_run


def key():
    return uuid4().hex


class Lab:
    def __init__(self, client, lesson, mode="demo", profile=None):
        self.client, self.profile = client, profile
        self.school = client.app.state.school
        self.attempt = create_attempt(client, lesson, mode, key())
        self.id = self.attempt["id"]
        self.url = f"/attempts/{self.id}/activity"

    def view(self):
        response = self.client.get("/api/v1" + self.url)
        assert response.status_code == 200, response.text
        return response.json()

    def action(self, kind, status=200, expected=None, nonce=None, **values):
        response = post(
            self.client,
            self.url + "/actions",
            {
                "expected_revision": self.view()["revision"] if expected is None else expected,
                "action": {"kind": kind, **values},
            },
            nonce or key(),
        )
        assert response.status_code == status, response.text
        return response.json()

    def send(self, text="请根据本关材料完成任务。", status=202, **extra):
        response = post(
            self.client,
            "/runs",
            {
                **run_body(self.attempt, text, self.profile),
                "expected_activity_revision": self.view()["revision"],
                **extra,
            },
            key(),
        )
        assert response.status_code == status, response.text
        return response.json()

    def run(self, *args, **kwargs):
        run = wait_run(self.client, self.send(*args, **kwargs)["id"])
        assert run["status"] == "completed", run
        return run

    def select(self, *files):
        r = self.client.patch(
            "/api/v1/attempts/" + self.id,
            json={
                "expected_revision": self.attempt["revision"],
                "settings": self.attempt["settings"],
                "selected_file_ids": list(files),
            },
            headers={"Idempotency-Key": key()},
        )
        assert r.status_code == 200, r.text
        self.attempt = r.json()

    def decide(self, decision="approve", **kwargs):
        task = self.send(**kwargs)
        pending = wait_run(
            self.client, task["id"], lambda v: v["status"] in ("awaiting_approval", "completed", "failed")
        )
        assert pending["status"] == "awaiting_approval", pending
        approval = pending["pending_approval"]
        r = post(self.client, f"/approvals/{approval['id']}/decision", {"decision": decision}, key())
        assert r.status_code == 200, r.text
        return wait_run(self.client, task["id"])

    def submit(self, **extra):
        response = post(
            self.client,
            "/submissions",
            {
                "attempt_id": self.id,
                "expected_attempt_revision": self.attempt["revision"],
                "answers": {
                    "kind": "activity_review",
                    "activity_revision": self.view()["revision"],
                    "explanation": "我核对了这次操作留下的实际记录。",
                },
                **extra,
            },
            key(),
        )
        assert response.status_code == 201, response.text
        return response.json()
