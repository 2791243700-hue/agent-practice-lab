"""One supervised instance for the local account. Only the bundled template can run."""

import json
import os
import queue
import secrets
import subprocess
import sys
from http.client import HTTPConnection, HTTPException
from pathlib import Path
from threading import Thread

from agent_school.errors import AppError, new_id

WORKER = Path(__file__).resolve().parents[1] / "practice_services" / "course_assistant" / "worker.py"


class LocalInstance:
    def __init__(self, school):
        self.school = school
        self.process = None
        self.attempt_id = None
        self.token = None

    def close(self):
        if self.process:
            child = self.process
            try:
                child.stdin.close()
            except OSError:
                pass
            try:
                child.wait(timeout=1)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(timeout=2)
            child.stdout.close()
        self.process = self.token = self.attempt_id = None

    def request(self, attempt_id, path, body=None):
        if self.attempt_id != attempt_id or not self.process or self.process.poll() is not None:
            raise AppError(message="本地实例没有运行。请在选做区重新启动。")
        conn = HTTPConnection("127.0.0.1", self.port, timeout=2)
        try:
            conn.request("POST", path, json.dumps(body or {}), {"Authorization": self.token})
            response = conn.getresponse()
            if response.status != 200:
                raise ValueError()
            return json.loads(response.read(8192))
        except (OSError, HTTPException, ValueError):
            raise AppError(
                "TOOL_ERROR", "实例未能完成核对。请检查实例状态与实际文件，再重启试用。", 409
            ) from None
        finally:
            conn.close()

    def start(self, attempt_id, version, design, previous=None):
        if self.attempt_id and self.attempt_id != attempt_id:
            raise AppError("ATTEMPT_BUSY", "已有另一场实训在运行本地实例，请先将它停止。", 409)
        self.close()
        instance = previous or {
            "release_id": new_id("release"),
            "version": version,
            "artifact": None,
            "restarts": 0,
        }
        if previous:
            instance["restarts"] += 1
        instance.update(status="running", verified=False)
        self.attempt_id = attempt_id
        self.token = secrets.token_urlsafe(32)
        folder = self.school.workspace.safe(f"workspaces/{attempt_id}/artifacts")
        init = {
            "version": version,
            "release_id": instance["release_id"],
            "token": self.token,
            "artifacts": str(folder.resolve()),
            "design": design,
        }
        try:
            env = {
                k: v
                for k, v in os.environ.items()
                if k.upper() in ("SYSTEMROOT", "WINDIR", "TMP", "TEMP", "LANG")
            }
            self.process = subprocess.Popen(
                [sys.executable, "-I", "-u", str(WORKER)],
                shell=False,
                env=env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.process.stdin.write((json.dumps(init, ensure_ascii=False) + "\n").encode())
            self.process.stdin.flush()
            ready = queue.Queue()
            reader = self.process.stdout
            Thread(target=lambda: ready.put(reader.readline(12)), daemon=True).start()
            self.port = int(ready.get(timeout=4))
            if not 1 <= self.port <= 65535:
                raise ValueError()
            self.probe(attempt_id, instance)
            self.school.store.on_rollback(self.close)
        except (AppError, OSError, ValueError, queue.Empty):
            self.close()
            instance.update(status="unavailable", verified=False)
        return instance

    def probe(self, attempt_id, instance):
        instance["verified"] = False
        health = self.request(attempt_id, "/health")
        if health != {"release_id": instance["release_id"], "version": instance["version"]}:
            raise AppError(message="实例版本不匹配，请重新发布已保存的版本。")
        instance["status"] = "running"
        info = self.school.store.get("release-artifact", instance["release_id"], missing_ok=True)
        if info:
            self.school.workspace.read(attempt_id, info["id"])
            actual = self.request(attempt_id, "/readback", {"file_id": info["id"]})
            if actual.get("sha256") != info["sha256"]:
                raise AppError(message="实例读回的文件和写入记录不一致。请检查实际文件。")
            instance["artifact"] = info["display_path"]
        instance["verified"] = True
