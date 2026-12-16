#!/usr/bin/env python3
"""Stand-in for JevBot's chat bridge (POST /chat {"chat","text"} -> {"reply","ms"}), used by the CI smoke test.

    python3 ci/mock_jevbot.py --port 8099 --token ci-token --log mock.jsonl

Answers "PONG from mock JevBot: <text>". If --token is given, requests without
"Authorization: Bearer <token>" get 401 (like a reverse proxy in front of the real bot would).
Every request is appended to --log as one JSON line so the test can check what the app sent.
"""
import argparse
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def make_handler(token, log_path, delay):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, code, obj):
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/health":
                return self._send(200, {"ok": True})
            self._send(404, {"error": "POST /chat or GET /outbox"})

        def do_POST(self):
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode("utf-8", "replace")
            auth = self.headers.get("Authorization")
            entry = {"path": self.path, "auth": auth, "body": raw, "at": time.time()}
            if log_path:
                with open(log_path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(entry) + "\n")
            if self.path != "/chat":
                return self._send(404, {"error": "POST /chat or GET /outbox"})
            if token and auth != f"Bearer {token}":
                return self._send(401, {"error": "bad token"})
            try:
                data = json.loads(raw)
            except ValueError as e:
                return self._send(500, {"error": f"bad json: {e}"})
            text = str(data.get("text", ""))
            if delay:
                time.sleep(delay)
            self._send(200, {"reply": f"PONG from mock JevBot: {text}", "ms": int(delay * 1000)})

        def log_message(self, fmt, *args):
            print("[mock-jevbot]", fmt % args, flush=True)

    return Handler


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8099)
    ap.add_argument("--token", default="")
    ap.add_argument("--log", default="")
    ap.add_argument("--delay", type=float, default=0.5)
    a = ap.parse_args()
    srv = ThreadingHTTPServer((a.host, a.port), make_handler(a.token, a.log, a.delay))
    print(f"[mock-jevbot] listening on http://{a.host}:{a.port}/chat", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
