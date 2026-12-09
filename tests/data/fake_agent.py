"""A stand-in for the agent programs (claude, codex, gemini, a custom one), for the AI agents tab's
tests: it speaks each one's output format as documented, from canned lines, and never touches a
network or a real agent. Which one it is comes from the name it is run as. The tests copy it to a
temporary folder as `claude`, `codex`, `gemini` or `myagent`, with this Python on its first line.

What it was asked is written to $FAKE_AGENT_LOG (one JSON line per run: argv, cwd, stdin, env).
FAKE_AGENT_MODE: "" (normal), "slow" (starts a child that sleeps, then sleeps itself: for Stop),
"fail" (says it isn't signed in on stderr and exits 3).
"""
import json
import os
import subprocess
import sys
import time

me = os.path.basename(sys.argv[0])
mode = os.environ.get("FAKE_AGENT_MODE", "")
args = sys.argv[1:]


def out(obj):
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()


def log(stdin_text):
    path = os.environ.get("FAKE_AGENT_LOG")
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"me": me, "argv": args, "cwd": os.getcwd(), "stdin": stdin_text,
                                 "env": {k: v for k, v in os.environ.items() if k.startswith(("LABAPP_", "CLAUDE"))}}) + "\n")


def slow():
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(300)"])
    with open(os.environ["FAKE_AGENT_PIDS"], "w") as fh:
        fh.write(f"{os.getpid()} {child.pid}")
    time.sleep(300)


def arg(name):
    return args[args.index(name) + 1] if name in args else None


if me.startswith("claude"):
    if "--version" in args:
        print("9.9.9 (Claude Code)")
        sys.exit(0)
    lines = []
    first = sys.stdin.readline()            # the initialize request
    lines.append(first)
    req = json.loads(first)
    out({"type": "control_response", "response": {"subtype": "success", "request_id": req["request_id"], "response": {}}})
    user = json.loads(sys.stdin.readline())
    lines.append(json.dumps(user))
    log(lines)
    if mode == "fail":
        sys.stderr.write("Error: Not logged in · Please run /login\n")
        sys.exit(3)
    session = arg("--resume") or "sess-claude-1"
    out({"type": "system", "subtype": "init", "session_id": session, "cwd": os.getcwd(), "tools": ["Read", "Write"]})
    if mode == "slow":
        slow()
    if "nonexistent" in (arg("--model") or ""):
        # (as Claude Code 2.1.340 said for a model it doesn't know, 9 Dec 2026: a made-up assistant
        # message, then a result marked as an error, exit code 0)
        words = (f"There's an issue with the selected model ({arg('--model')}). It may not exist or you may not have "
                 "access to it. Run --model to pick a different model.")
        out({"type": "assistant", "session_id": session, "parent_tool_use_id": None, "error": "model_not_found",
             "message": {"id": "x1", "model": "<synthetic>", "content": [{"type": "text", "text": words}]}})
        out({"type": "result", "subtype": "success", "is_error": True, "session_id": session, "result": words,
             "terminal_reason": "api_error"})
        sys.stdin.read()
        sys.exit(0)
    out({"type": "stream_event", "session_id": session, "parent_tool_use_id": None, "event": {"type": "message_start", "message": {"id": "m1"}}})
    for piece in ("I'll ", "write it."):
        out({"type": "stream_event", "session_id": session, "parent_tool_use_id": None,
             "event": {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": piece}}})
    target = os.path.join(os.getcwd(), "made.txt")
    out({"type": "assistant", "session_id": session, "parent_tool_use_id": None, "message": {"id": "m1", "content": [
        {"type": "text", "text": "I'll write it."},
        {"type": "tool_use", "id": "tu1", "name": "Write", "input": {"file_path": target, "content": "hi\n"}}]}})
    asks = "--permission-prompt-tool" in args and "bypassPermissions" not in args
    allowed = True
    if asks:
        out({"type": "control_request", "request_id": "rq1", "request": {"subtype": "can_use_tool", "tool_name": "Write",
             "input": {"file_path": target, "content": "hi\n"}, "tool_use_id": "tu1"}})
        answer = json.loads(sys.stdin.readline())
        with open(os.environ["FAKE_AGENT_LOG"], "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"me": me, "answer": answer}) + "\n")
        allowed = answer["response"]["response"]["behavior"] == "allow"
    if "dontAsk" in args:
        allowed = False
    if allowed:
        with open(target, "w") as fh:
            fh.write("hi\n")
        out({"type": "user", "session_id": session, "parent_tool_use_id": None, "message": {"content": [
            {"type": "tool_result", "tool_use_id": "tu1", "content": "File created"}]}})
    else:
        out({"type": "user", "session_id": session, "parent_tool_use_id": None, "message": {"content": [
            {"type": "tool_result", "tool_use_id": "tu1", "content": "The person said no.", "is_error": True}]}})
    out({"type": "assistant", "session_id": session, "parent_tool_use_id": "tu9", "message": {"id": "sub", "content": [
        {"type": "text", "text": "A helper's own words, not the chat's"}]}})
    out({"type": "assistant", "session_id": session, "parent_tool_use_id": None, "message": {"id": "m2", "content": [
        {"type": "text", "text": "Done." if allowed else "You said no, so I didn't."}]}})
    out({"type": "result", "subtype": "success", "is_error": False, "session_id": session, "result": "Done."})
    # (as Claude Code: it waits for stdin to close before it exits)
    sys.stdin.read()
    sys.exit(0)

if me.startswith("codex"):
    if "--version" in args:
        print("codex-cli 0.99.0")
        sys.exit(0)
    prompt = sys.stdin.read()
    log(prompt)
    if mode == "fail":
        sys.stderr.write("error: 401 Unauthorized. Please log in.\n")
        sys.exit(1)
    thread = args[args.index("resume") + 1] if "resume" in args else "thread-codex-1"
    out({"type": "thread.started", "thread_id": thread})
    out({"type": "turn.started"})
    out({"type": "item.started", "item": {"id": "i1", "type": "command_execution", "command": "ls", "status": "in_progress"}})
    out({"type": "item.completed", "item": {"id": "i1", "type": "command_execution", "command": "ls", "aggregated_output": "a\n", "exit_code": 0, "status": "completed"}})
    out({"type": "item.completed", "item": {"id": "i2", "type": "file_change", "changes": [{"path": os.path.join(os.getcwd(), "x.md"), "kind": "update"}], "status": "completed"}})
    out({"type": "item.completed", "item": {"id": "i3", "type": "agent_message", "text": "Codex here."}})
    out({"type": "turn.completed", "usage": {"input_tokens": 1, "output_tokens": 1}})
    sys.exit(0)

if me.startswith("gemini"):
    if "--version" in args:
        print("0.50.0")
        sys.exit(0)
    prompt = arg("--prompt") if "--prompt" in args else sys.stdin.read()   # (stdin when it isn't a terminal)
    log(prompt)
    session = arg("--resume") or "gem-1"
    out({"type": "init", "timestamp": "t", "session_id": session, "model": "auto"})
    out({"type": "message", "role": "user", "content": prompt})
    out({"type": "message", "role": "assistant", "content": "Gemini ", "delta": True})
    out({"type": "tool_use", "tool_name": "read_file", "tool_id": "g1", "parameters": {"file_path": os.path.join(os.getcwd(), "a.md")}})
    out({"type": "tool_result", "tool_id": "g1", "status": "success", "output": "…"})
    out({"type": "message", "role": "assistant", "content": "here.", "delta": True})
    out({"type": "result", "status": "success", "stats": {}})
    sys.exit(0)

# a custom agent: the message from {prompt} or stdin, said back in capitals, line by line
prompt = args[-1] if args and not sys.stdin.isatty() and "--arg" in args else sys.stdin.read()
log(prompt)
if mode == "slow":
    slow()
for word in prompt.split():
    sys.stdout.write(word.upper() + "\n")
    sys.stdout.flush()
sys.exit(0)
