"""Trusted, isolated stdlib worker. No models, code evaluation or network destinations."""

import hashlib
import hmac
import json
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def respond(self, code, value):
        data = json.dumps(value, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        self.connection.settimeout(2)
        config = self.server.config
        if self.headers.get("Origin") or not hmac.compare_digest(
            self.headers.get("Authorization", ""), config["token"]
        ):
            return self.respond(403, {})
        try:
            size = int(self.headers["Content-Length"])
            if not 0 < size <= 24000:
                raise ValueError()
            payload = json.loads(self.rfile.read(size))
            if self.path == "/health":
                return self.respond(200, {"version": config["version"], "release_id": config["release_id"]})
            if self.path == "/prepare":
                values = payload["values"]
                fields = config["design"]["fields"]
                if len(values) != len(fields):
                    raise ValueError()
                missing = [
                    i for i, (f, v) in enumerate(zip(fields, values)) if f["required"] and not v.strip()
                ]
                return self.respond(200, {"missing": missing, "version": config["version"]})
            if self.path == "/readback" and re.fullmatch(r"file-[0-9a-f]{32}", payload["file_id"]):
                root = Path(config["artifacts"])
                path = root / (payload["file_id"] + ".md")
                if root.resolve() != root or path.is_symlink() or path.resolve().parent != root:
                    raise ValueError()
                with path.open("rb") as f:
                    data = f.read(100000)
                return self.respond(200, {"sha256": hashlib.sha256(data).hexdigest()})
        except (OSError, KeyError, ValueError, TypeError, AttributeError):
            return self.respond(422, {})
        self.respond(404, {})


def main():
    config = json.loads(sys.stdin.buffer.readline(32768))
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        server.config = config
        print(server.server_port, flush=True)

        def watch_parent():
            sys.stdin.buffer.read()
            server.shutdown()

        Thread(target=watch_parent, daemon=True).start()
        server.serve_forever(poll_interval=0.1)


if __name__ == "__main__":
    main()
