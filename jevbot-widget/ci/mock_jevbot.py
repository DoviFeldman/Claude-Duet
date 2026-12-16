#!/usr/bin/env python3
"""Stand-in for JevBot's chat bridge (POST /chat {"chat","text"} -> {"reply","ms"}), used by the CI smoke test.

    python3 ci/mock_jevbot.py --port 8099 --token ci-token --cf-id id.access --cf-secret s3cret --log mock.jsonl

Answers "PONG from mock JevBot: <text>". In front of it, like the tunnel in front of the real bot:
  --cf-id/--cf-secret: without matching CF-Access-Client-Id / CF-Access-Client-Secret headers the request
                       gets a 302 to a Cloudflare Access login page, as Cloudflare Access does;
  --token:             without "Authorization: Bearer <token>" it gets 401 (like a token-checking proxy).
Every request is appended to --log as one JSON line so the test can check what the app sent.
"""
import argparse
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def make_handler(token, cf_id, cf_secret, log_path, delay):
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
            entry = {"path": self.path, "auth": auth, "body": raw, "at": time.time(),
                     "cf_id": self.headers.get("CF-Access-Client-Id"),
                     "cf_secret": self.headers.get("CF-Access-Client-Secret")}
            if log_path:
                with open(log_path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(entry) + "\n")
            if cf_id and (entry["cf_id"] != cf_id or entry["cf_secret"] != cf_secret):
                self.send_response(302)
                self.send_header("Location", "https://team.cloudflareaccess.com/cdn-cgi/access/login/jevbot")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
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
    ap.add_argument("--cf-id", default="")
    ap.add_argument("--cf-secret", default="")
    ap.add_argument("--log", default="")
    ap.add_argument("--delay", type=float, default=2.0)  # long enough to see "Thinking…" on the widget
    a = ap.parse_args()
    srv = ThreadingHTTPServer((a.host, a.port), make_handler(a.token, a.cf_id, a.cf_secret, a.log, a.delay))
    print(f"[mock-jevbot] listening on http://{a.host}:{a.port}/chat", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
