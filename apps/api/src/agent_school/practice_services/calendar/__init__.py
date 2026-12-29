"""Small calendar API and MCP JSON-RPC adapter over the same loopback-only service."""

import hmac
import json
import secrets
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

from agent_school.errors import AppError, new_id

ACTIVITY = {
    "id": "course-report",
    "title": "课程汇报",
    "starts_at": "2026-12-11T15:00:00+08:00",
    "room": "研讨室 302",
}
PROTOCOL = "2025-03-26"
TOOL = {
    "name": "query_calendar",
    "description": "读取课程汇报日程",
    "inputSchema": {
        "type": "object",
        "properties": {"event_id": {"type": "string", "enum": ["course-report"]}},
        "required": ["event_id"],
        "additionalProperties": False,
    },
}


class CalendarHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(2)

    def respond(self, status, data=None):
        body = json.dumps(data, ensure_ascii=False).encode() if data is not None else b""
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def authorized(self):
        return (
            not self.headers.get("Origin")
            and hmac.compare_digest(self.headers.get("Authorization", ""), "Bearer " + self.server.token)
            and self.headers.get("X-Grant", "").startswith("grant-")
        )

    def receipt(self):
        return {
            "receipt_id": new_id("receipt"),
            "event": ACTIVITY,
            "grant_id": self.headers["X-Grant"],
            "run_id": self.headers["X-Run"],
        }

    def do_GET(self):
        if not self.authorized():
            return self.respond(403)
        if self.path == "/health":
            return self.respond(200, {"scope": "read"})
        if self.path == "/events/course-report" and self.headers.get("X-Run"):
            return self.respond(200, self.receipt())
        return self.respond(404)

    def do_POST(self):
        if not self.authorized() or self.path != "/mcp":
            return self.respond(403)
        try:
            size = int(self.headers["Content-Length"])
            if not 0 < size <= 4096:
                raise ValueError()
            request = json.loads(self.rfile.read(size))
            if request["jsonrpc"] != "2.0":
                raise ValueError()
            method = request["method"]
            params = request.get("params", {})
            if method == "initialize":
                result = {
                    "protocolVersion": PROTOCOL,
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "practice-calendar", "version": "1.0.0"},
                }
            elif method == "notifications/initialized":
                return self.respond(202)
            elif method == "tools/list":
                result = {"tools": [TOOL]}
            elif (
                method == "tools/call"
                and params == {"name": TOOL["name"], "arguments": {"event_id": ACTIVITY["id"]}}
                and self.headers.get("X-Run")
            ):
                result = {
                    "content": [{"type": "text", "text": json.dumps(self.receipt(), ensure_ascii=False)}],
                    "isError": False,
                }
            else:
                return self.respond(
                    200,
                    {
                        "jsonrpc": "2.0",
                        "id": request.get("id"),
                        "error": {"code": -32601, "message": "Unknown operation"},
                    },
                )
            self.respond(200, {"jsonrpc": "2.0", "id": request["id"], "result": result})
        except (ValueError, TypeError, KeyError):
            self.respond(400)


class CalendarService:
    def __init__(self):
        self.server = None

    def start(self):
        if self.server is not None:
            return
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), CalendarHandler)
        self.server.token = secrets.token_urlsafe(32)
        self.thread = Thread(target=self.server.serve_forever, args=(0.05,), daemon=True)
        self.thread.start()

    def close(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.thread.join(timeout=2)
            self.server = None

    def send(self, grant_id, path, run_id="", payload=None):
        try:
            self.start()
            connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=2)
            try:
                headers = {
                    "Authorization": "Bearer " + self.server.token,
                    "X-Grant": grant_id,
                    "X-Run": run_id,
                    "Content-Type": "application/json",
                    "Accept": "application/json, text/event-stream",
                }
                connection.request(
                    "POST" if payload else "GET",
                    path,
                    body=json.dumps(payload) if payload else None,
                    headers=headers,
                )
                response = connection.getresponse()
                if response.status == 202:
                    return None
                if response.status != 200:
                    raise ValueError()
                return json.loads(response.read(16384))
            finally:
                connection.close()
        except (HTTPException, OSError, ValueError):
            raise AppError(
                "TOOL_ERROR", "练习日历暂时无法访问。请重新连接并检查，再发起查询。", 409
            ) from None

    def check(self, grant_id):
        return self.send(grant_id, "/health") == {"scope": "read"}

    def query(self, grant, run_id, adapter):
        if adapter == "api":
            data = self.send(grant, "/events/course-report", run_id)
            steps = ["GET /events/course-report"]
        else:
            steps = []

            def rpc(method, params, notification=False):
                steps.append(method)
                msg = {"jsonrpc": "2.0", "method": method, "params": params}
                if not notification:
                    msg["id"] = len(steps)
                response = self.send(grant, "/mcp", run_id, msg)
                if notification:
                    return
                if response.get("id") != msg["id"] or response.get("jsonrpc") != "2.0":
                    raise ValueError()
                return response["result"]

            try:
                init = rpc(
                    "initialize",
                    {
                        "protocolVersion": PROTOCOL,
                        "capabilities": {},
                        "clientInfo": {"name": "practice-lab", "version": "1"},
                    },
                )
                if init["protocolVersion"] != PROTOCOL or "tools" not in init["capabilities"]:
                    raise ValueError()
                rpc("notifications/initialized", {}, True)
                listed = rpc("tools/list", {})
                if listed["tools"] != [TOOL]:
                    raise ValueError()
                result = rpc(
                    "tools/call",
                    {"name": listed["tools"][0]["name"], "arguments": {"event_id": "course-report"}},
                )
                if result.get("isError"):
                    raise ValueError()
                data = json.loads(result["content"][0]["text"])
            except (KeyError, IndexError, TypeError, ValueError, AttributeError):
                raise AppError(message="MCP 工具没有返回有效日程，请切回 API 检查连接。") from None
        if not (
            isinstance(data, dict)
            and data.get("event") == ACTIVITY
            and data.get("grant_id") == grant
            and data.get("run_id") == run_id
        ):
            raise AppError(message="返回的活动或授权不匹配。请重新连接。")
        return {**data, "adapter": adapter, "steps": steps}
