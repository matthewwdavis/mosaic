"""The connection for an outside agent: a Model Context Protocol server over stdio, offering an app's
tools. A small implementation of its own, with no package to install (so the connection works
whenever the app does; see the app's status notes for why the official `mcp` package isn't used
here; the tests drive this server with that package's client).

The protocol as its specification said on 2026-12-02 (modelcontextprotocol.io/specification,
revision 2026-07-28, and the handshake-era 2025-11-25 it replaces), both eras served ("dual-era"):

- stdio: one JSON-RPC 2.0 message per line on stdin and stdout, no newlines inside a message;
  nothing else on stdout (logging goes to stderr); exit when stdin closes.
- Modern (2026-07-28): no handshake; every request carries in params._meta
  "io.modelcontextprotocol/protocolVersion" and "io.modelcontextprotocol/clientCapabilities"
  (a request missing them: -32602); an unsupported version: -32022 UnsupportedProtocolVersion with
  {"supported", "requested"}; server/discover answers {"supportedVersions", "capabilities",
  "instructions"}; server/discover and tools/list carry "ttlMs" and "cacheScope" (here 0 and
  "private": the tools follow the person's settings); every result has "resultType": "complete" and _meta
  "io.modelcontextprotocol/serverInfo".
- Legacy (2025-11-25 and earlier): initialize {"protocolVersion", "capabilities", "clientInfo"} ->
  {"protocolVersion" (the client's if supported, else the newest here), "capabilities",
  "serverInfo", "instructions"}, then notifications/initialized; requests after it need no _meta.
- tools/list -> {"tools": [{"name", "title", "description", "inputSchema", "annotations"}]};
  tools/call {"name", "arguments"} -> {"content": [{"type": "text", "text"}], "structuredContent",
  "isError"}. An unknown tool is a protocol error (-32602); a refusal or a bad argument is a tool
  result with isError true, in words the agent can act on.

    server = Server("archive", "0.2.0", instructions, tools=lambda client: [...Tool...])
    server.serve()                         (stdin/stdout until stdin closes)
    server.handle({...})                   one message -> its reply (or None), for tests

A Tool's handler(arguments, client) returns a dict (sent as structuredContent and as JSON text) or
a str; raising ToolError (or permissions.Refused) makes an isError result with its words.
"""
from __future__ import annotations

import json
import sys
import threading
import traceback
from dataclasses import dataclass, field

from .permissions import Refused

MODERN = ("2026-07-28",)
LEGACY = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
META_VERSION = "io.modelcontextprotocol/protocolVersion"
META_CLIENT = "io.modelcontextprotocol/clientInfo"
META_CAPS = "io.modelcontextprotocol/clientCapabilities"
META_SERVER = "io.modelcontextprotocol/serverInfo"

PARSE_ERROR, INVALID_REQUEST, NO_METHOD, INVALID_PARAMS, INTERNAL = -32700, -32600, -32601, -32602, -32603
UNSUPPORTED_VERSION = -32022
# (the tools offered follow the person's settings, which can change at any time: never fresh, never shared)
CACHE = {"ttlMs": 0, "cacheScope": "private"}


class ToolError(Exception):
    """A tool couldn't do it: words for the agent (sent as a result with isError)."""


@dataclass
class Tool:
    name: str
    description: str
    input_schema: dict
    handler: object
    title: str = ""
    read_only: bool = True
    annotations: dict = field(default_factory=dict)

    def listing(self) -> dict:
        out = {"name": self.name, "description": self.description, "inputSchema": self.input_schema,
               "annotations": {"readOnlyHint": self.read_only, "destructiveHint": False, "openWorldHint": False, **self.annotations}}
        if self.title:
            out["title"] = self.title
            out["annotations"]["title"] = self.title
        return out


class _Fail(Exception):
    def __init__(self, code: int, message: str, data=None):
        super().__init__(message)
        self.code, self.message, self.data = code, message, data


class Server:
    def __init__(self, name: str, version: str, instructions: str, tools, log=None):
        self.info = {"name": name, "version": version}
        self.instructions = instructions
        self.tools_for = tools                 # tools(client: dict) -> list[Tool]
        self.legacy: str | None = None         # the handshake-era version agreed (None: none yet)
        self.legacy_client: dict = {}
        self._out_lock = threading.Lock()
        self.log = log or (lambda text: print(text, file=sys.stderr, flush=True))

    # One message ----------------------------------------------------------------------------------

    def handle(self, msg) -> dict | None:
        if isinstance(msg, list):
            return self._error(None, INVALID_REQUEST, "Batches of messages aren't supported: send one message a line")   # i18n-ignore (to the agent program)
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method", ""), str):
            if isinstance(msg, dict) and ("result" in msg or "error" in msg):
                return None   # (a reply to nothing we asked: ignored)
            return self._error(msg.get("id") if isinstance(msg, dict) else None, INVALID_REQUEST, "Not a JSON-RPC 2.0 request")   # i18n-ignore (to the agent program)
        method = msg.get("method")
        is_note = "id" not in msg
        rid = msg.get("id")
        if not is_note and (rid is None or isinstance(rid, bool) or not isinstance(rid, (str, int))):
            return self._error(None, INVALID_REQUEST, "A request's id must be a string or a number")
        params = msg.get("params") if isinstance(msg.get("params"), dict) else {}
        if is_note:
            return None   # (notifications/initialized, notifications/cancelled: nothing to answer)
        try:
            modern, client = self._era(method, params)
            result = self._dispatch(method, params, client, modern)
        except _Fail as f:
            return self._error(rid, f.code, f.message, f.data)
        except Exception as exc:   # noqa: BLE001 (said to the agent; the server goes on)
            self.log(traceback.format_exc())
            return self._error(rid, INTERNAL, f"Internal error: {type(exc).__name__}")
        if modern:
            result = {"resultType": "complete", **result, "_meta": {**(result.get("_meta") or {}), META_SERVER: self.info}}
        return {"jsonrpc": "2.0", "id": rid, "result": result}

    def _era(self, method: str, params: dict) -> tuple[bool, dict]:
        """(modern?, the client's name and version) for a request, or a protocol error."""
        meta = params.get("_meta") if isinstance(params.get("_meta"), dict) else {}
        if method == "initialize":
            return False, {}
        if META_VERSION in meta:
            version = meta.get(META_VERSION)
            if version not in MODERN:
                if version in LEGACY:
                    raise _Fail(UNSUPPORTED_VERSION, "Unsupported protocol version: versions before 2026-07-28 start with initialize",   # i18n-ignore (to the agent program)
                                {"supported": [*MODERN, *LEGACY], "requested": version})
                raise _Fail(UNSUPPORTED_VERSION, "Unsupported protocol version", {"supported": [*MODERN, *LEGACY], "requested": version})   # i18n-ignore (to the agent program)
            if not isinstance(meta.get(META_CAPS), dict):
                raise _Fail(INVALID_PARAMS, f"The request's _meta lacks {META_CAPS}")
            client = meta.get(META_CLIENT) if isinstance(meta.get(META_CLIENT), dict) else {}
            return True, client
        if self.legacy:
            return False, self.legacy_client
        if method == "ping":
            return False, {}
        raise _Fail(INVALID_PARAMS, f"The request has no {META_VERSION} in its _meta (protocol {MODERN[0]}); "
                                    f"clients of {LEGACY[0]} and earlier send initialize first")

    def _dispatch(self, method: str, params: dict, client: dict, modern: bool) -> dict:
        if method == "initialize":
            asked = params.get("protocolVersion")
            if asked in MODERN:
                asked = None
            self.legacy = asked if asked in LEGACY else LEGACY[0]
            self.legacy_client = params.get("clientInfo") if isinstance(params.get("clientInfo"), dict) else {}
            return {"protocolVersion": self.legacy, "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": self.info, "instructions": self.instructions}
        if method == "server/discover":
            return {"supportedVersions": [*MODERN, *LEGACY], "capabilities": {"tools": {"listChanged": False}},
                    "instructions": self.instructions, **(CACHE if modern else {})}
        if method == "ping":
            return {}
        if method == "tools/list":
            return {"tools": [t.listing() for t in self._tools(client)], **(CACHE if modern else {})}
        if method == "tools/call":
            return self._call(params, client)
        raise _Fail(NO_METHOD, f"Method not found: {method}")

    def _tools(self, client: dict) -> list[Tool]:
        return list(self.tools_for(client or {}))

    def _call(self, params: dict, client: dict) -> dict:
        name = params.get("name")
        args = params.get("arguments") if params.get("arguments") is not None else {}
        if not isinstance(name, str):
            raise _Fail(INVALID_PARAMS, "tools/call needs the tool's name")
        if not isinstance(args, dict):
            raise _Fail(INVALID_PARAMS, "A tool's arguments must be an object")
        tool = next((t for t in self._tools(client) if t.name == name), None)
        if tool is None:
            raise _Fail(INVALID_PARAMS, f"Unknown tool: {name}")
        try:
            out = tool.handler(args, client or {})
        except (ToolError, Refused) as exc:
            return {"content": [{"type": "text", "text": str(exc)}], "isError": True}
        if isinstance(out, str):
            return {"content": [{"type": "text", "text": out}], "isError": False}
        if isinstance(out, dict) and out.get("isError"):
            return {"content": [{"type": "text", "text": str(out.get("text") or "It couldn't be done")}], "isError": True}   # i18n-ignore (to the agent program)
        return {"content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False)}], "structuredContent": out, "isError": False}

    @staticmethod
    def _error(rid, code: int, message: str, data=None) -> dict:
        err = {"code": code, "message": message}
        if data is not None:
            err["data"] = data
        return {"jsonrpc": "2.0", "id": rid, "error": err}

    # stdio ----------------------------------------------------------------------------------------

    def _send(self, out, reply: dict) -> None:
        line = json.dumps(reply, ensure_ascii=False, separators=(",", ":")) + "\n"
        with self._out_lock:
            out.write(line.encode("utf-8"))
            out.flush()

    def serve(self, stdin=None, stdout=None) -> int:
        """Answer messages from stdin until it closes. A request that may take a while (a tool call)
        is answered on a thread of its own, so pings and other requests aren't held up."""
        inp = stdin or sys.stdin.buffer
        out = stdout or sys.stdout.buffer
        threads = []
        for raw in iter(inp.readline, b""):
            line = raw.decode("utf-8", errors="replace").strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except ValueError:
                self._send(out, self._error(None, PARSE_ERROR, "That wasn't JSON"))   # i18n-ignore (to the agent program)
                continue
            if isinstance(msg, dict) and msg.get("method") == "tools/call" and "id" in msg:
                t = threading.Thread(target=lambda m=msg: self._reply(out, m), daemon=True)
                t.start()
                threads.append(t)
            else:
                self._reply(out, msg)
        for t in threads:
            t.join(timeout=30)
        return 0

    def _reply(self, out, msg) -> None:
        reply = self.handle(msg)
        if reply is not None:
            try:
                self._send(out, reply)
            except (OSError, ValueError):
                pass
