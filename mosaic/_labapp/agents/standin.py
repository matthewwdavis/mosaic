"""A stand-in for the assistant's provider, for tests and self-tests: a local HTTP server answering
POST /v1/messages as Anthropic's Messages API does, from a function the test gives, and recording
every request (headers and body) so a test can see exactly what was sent. No real key, no network.

    with StandIn(lambda req: message('{"folders": []}')) as s:
        ai = assistant.make("anthropic", "test-key", base_url=s.url)
        ...
        s.requests[-1]["body"]["messages"][0]["content"]       what was sent

Answers: message(text) a normal answer; refusal(); cut(text) stopped at max_tokens;
error(status, kind, words) an API error (429 rate_limit_error, 401 authentication_error, 500…).
"""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

_N = {"n": 0}


def _msg(content: list, stop: str, model: str = "claude-opus-5-5", usage: dict | None = None, extra: dict | None = None) -> tuple:
    _N["n"] += 1
    body = {"id": f"msg_standin_{_N['n']}", "type": "message", "role": "assistant", "model": model, "content": content,
            "stop_reason": stop, "stop_sequence": None, "usage": usage or {"input_tokens": 100, "output_tokens": 50}, **(extra or {})}
    return 200, body, {}


def message(text: str, model: str = "claude-opus-5-5", usage: dict | None = None) -> tuple:
    return _msg([{"type": "text", "text": text}], "end_turn", model, usage)


def refusal(model: str = "claude-opus-5-5") -> tuple:
    return _msg([], "refusal", model, extra={"stop_details": {"type": "refusal", "category": None, "explanation": None}})


def cut(text: str, model: str = "claude-opus-5-5") -> tuple:
    return _msg([{"type": "text", "text": text}], "max_tokens", model)


def error(status: int, kind: str, words: str = "", after: float | None = None) -> tuple:
    headers = {}
    if after is not None:
        headers = {"retry-after": str(int(after)), "retry-after-ms": str(int(after * 1000))}
    return status, {"type": "error", "error": {"type": kind, "message": words or kind}}, headers


class StandIn:
    def __init__(self, answer):
        self.answer = answer                  # answer(request: {"path", "headers", "body"}) -> (status, body, headers)
        self.requests: list[dict] = []
        self._srv = None

    def start(self) -> "StandIn":
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):   # noqa: N802
                n = int(self.headers.get("content-length") or 0)
                raw = self.rfile.read(n) if n else b""
                try:
                    body = json.loads(raw or b"{}")
                except ValueError:
                    body = {"_raw": raw.decode("utf-8", "replace")}
                req = {"path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()}, "body": body}
                owner.requests.append(req)
                try:
                    status, out, headers = owner.answer(req)
                except Exception as exc:   # noqa: BLE001 (the stand-in's own trouble: a server error)
                    status, out, headers = 500, {"type": "error", "error": {"type": "api_error", "message": str(exc)}}, {}
                data = json.dumps(out).encode("utf-8")
                self.send_response(status)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(data)))
                self.send_header("request-id", "req_standin")
                for k, v in (headers or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(data)

        self._srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._srv.daemon_threads = True
        threading.Thread(target=self._srv.serve_forever, daemon=True).start()
        return self

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self._srv.server_address[1]}"

    def stop(self) -> None:
        if self._srv is not None:
            self._srv.shutdown()
            self._srv.server_close()
            self._srv = None

    def __enter__(self):
        return self.start()

    def __exit__(self, *a):
        self.stop()
