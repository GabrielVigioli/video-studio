"""Self-check for native_protocols.py: both protocols simulated message by message. Never runs codex or gemini, reads no user file.
Run: python tests/test_native_protocols.py"""
import _path  # noqa: F401  first: it finds the app
import os, sys
from types import SimpleNamespace

# a stand-in config: the real one reads the user's prefs
real, lang = sys.modules.get("config"), ["en"]
sys.modules["config"] = SimpleNamespace(L=lambda pt, en, es: {"pt": pt, "en": en, "es": es}[lang[0]])
from native_protocols import Codex, Gemini  # noqa: E402
if real: sys.modules["config"] = real
else: del sys.modules["config"]

CWD = os.path.abspath("channel")
FILE, OTHER = os.path.join(CWD, "a.txt"), os.path.join(CWD, "b.txt")
SECRET = "sk-raw-secret"


class IO:
    """Records every call; `asks` keeps the permission replies."""
    def __init__(self): self.sent, self.log, self.asks, self.on_ready, self.on_finish = [], [], [], None, None
    def send(self, m): self.sent.append(m)
    def ready(self, m):
        self.log.append(("ready", m))
        if self.on_ready: self.on_ready()
    def delta(self, t): self.log.append(("delta", t))
    def text(self, t): self.log.append(("text", t))
    def tool(self, n, s): self.log.append(("tool", n, s))
    def permission(self, tool, inp, reply): self.asks.append((tool, inp, reply))
    def finish(self, error=None):
        self.log.append(("finish", error))
        if self.on_finish: self.on_finish()
    def fail(self, m): self.log.append(("fail", m))
    def got(self, kind): return [x[1] for x in self.log if x[0] == kind]


def ok(a, result): a.receive({"id": a.io.sent[-1]["id"], "result": result})
def err(a, code=-1): a.receive({"id": a.io.sent[-1]["id"], "error": {"code": code, "message": SECRET}})


def clean(io): assert SECRET not in repr(io.log), "a raw error reached the user"


# ---- Codex

def codex():
    a = Codex(IO(), CWD, "be brief"); a.start()
    ok(a, {"userAgent": "x"}); ok(a, {"account": {"type": "chatgpt"}}); ok(a, {"thread": {"id": "T"}, "model": "gpt-x"})
    return a, a.io


def note(a, method, turn="t1", **p): a.receive({"method": method, "params": {"threadId": "T", "turnId": turn} | p})
def began(a, turn="t1"): a.receive({"method": "turn/started", "params": {"threadId": "T", "turn": {"id": turn}}})
def ended(a, status="completed", turn="t1", info=None):
    a.receive({"method": "turn/completed", "params": {"threadId": "T", "turn": {"id": turn, "status": status,
              "error": {"message": SECRET, "codexErrorInfo": info} if status == "failed" else None}}})


def codex_turn(turn="t1"):
    a, io = codex(); a.prompt("hi"); ok(a, {"turn": {"id": turn}}); began(a, turn)
    return a, io


def test_codex_handshake():
    a = Codex(IO(), CWD, "be brief"); io = a.io
    assert Codex.args == ["app-server", "--listen", "stdio://"]
    a.start(); m = io.sent[-1]
    assert m["method"] == "initialize" and m["params"]["clientInfo"]["name"] == "video_studio" and m["params"]["capabilities"] == {"experimentalApi": False}
    ok(a, {})
    assert io.sent[-2] == {"method": "initialized", "params": {}}
    assert io.sent[-1]["method"] == "account/read" and io.sent[-1]["params"] == {"refreshToken": False}
    ok(a, {"account": {"type": "chatgpt"}}); m = io.sent[-1]
    assert m["method"] == "thread/start" and m["params"] == {"cwd": CWD, "modelProvider": "openai", "developerInstructions": "be brief", "ephemeral": True,
        "approvalPolicy": "untrusted", "approvalsReviewer": "user", "sandbox": "read-only"}
    io.on_ready = lambda: a.prompt("first")  # from inside ready()
    ok(a, {"thread": {"id": "T"}, "model": "gpt-x"}); m = io.sent[-1]
    assert io.log == [("ready", "gpt-x")] and m["method"] == "turn/start"
    assert m["params"] == {"threadId": "T", "input": [{"type": "text", "text": "first", "text_elements": []}]}


def test_codex_login():
    for account in ({"type": "apiKey"}, None):
        a = Codex(IO(), CWD, ""); a.start(); ok(a, {}); ok(a, {"account": account})
        assert len(a.io.got("fail")) == 1 and "ChatGPT" in a.io.got("fail")[0] and a.io.sent[-1]["method"] == "account/read"
    for steps in range(3):
        a = Codex(IO(), CWD, ""); a.start()
        for r in ({}, {"account": {"type": "chatgpt"}})[:steps]: ok(a, r)
        err(a); assert len(a.io.got("fail")) == 1 and not a.io.got("ready"); clean(a.io)


def test_codex_turns():
    a, io = codex_turn()
    note(a, "item/agentMessage/delta", itemId="m1", delta="Hel"); note(a, "item/agentMessage/delta", itemId="m1", delta="lo")
    note(a, "item/reasoning/textDelta", itemId="r", delta="hidden")
    note(a, "item/agentMessage/delta", turn="old", itemId="m0", delta="stale")
    a.receive({"method": "item/agentMessage/delta", "params": {"threadId": "sub", "turnId": "t1", "itemId": "s", "delta": "other thread"}})
    note(a, "item/completed", item={"type": "agentMessage", "id": "m1", "text": "Hello"})
    note(a, "item/started", item={"type": "commandExecution", "id": "c", "command": "dir\n /b"})
    note(a, "item/completed", item={"type": "agentMessage", "id": "m2", "text": "Done"})  # no deltas came
    assert not io.got("text")
    ended(a); ended(a)
    assert io.got("delta") == ["Hel", "lo", "\n\nDone"] and io.got("text") == ["Hello\n\nDone"] and io.got("finish") == [None]
    assert ("tool", "Bash", "dir /b") in io.log
    a.prompt("again"); assert io.sent[-1]["params"]["threadId"] == "T"
    try: a.prompt("too soon"); raise SystemExit("two turns at once")
    except RuntimeError: pass
    ok(a, {"turn": {"id": "t2"}}); began(a, "t2"); ended(a, turn="t1"); assert len(io.got("finish")) == 1
    note(a, "item/agentMessage/delta", turn="t2", itemId="m3", delta="B"); ended(a, turn="t2")
    assert io.got("text")[1:] == ["B"] and io.got("finish") == [None, None]


def test_codex_errors():
    for info, word in (("usageLimitExceeded", "limit"), ("contextWindowExceeded", "long"), ({"httpConnectionFailed": {}}, "Try again"), (None, "Try again")):
        a, io = codex_turn(); ended(a, "failed", info=info)
        assert word in io.got("finish")[0] and not io.got("fail"); clean(io)
    a, io = codex_turn(); ended(a, "failed", info="unauthorized"); assert "ChatGPT" in io.got("fail")[0] and not io.got("finish")
    a.receive({"id": 5, "method": "x"}); assert "error" not in io.sent[-1]  # dead: silent
    a, io = codex(); a.prompt("hi"); err(a); assert io.got("finish")[0]; clean(io)
    a.prompt("retry"); assert io.sent[-1]["method"] == "turn/start"
    for junk in (None, [], {}, {"id": 999, "result": {}}, {"method": "item/started", "params": None}, {"method": "item/started", "params": {"item": 3}}): a.receive(junk)
    for lang[0], word in (("pt", "Tente"), ("es", "Inténtalo"), ("en", "Try")):
        a, io = codex_turn(); ended(a, "failed"); assert word in io.got("finish")[0]


def test_codex_interrupt():
    a, io = codex(); a.interrupt(); assert io.sent[-1]["method"] == "thread/start"  # nothing to cancel
    a.prompt("hi"); a.interrupt(); ok(a, {"turn": {"id": "t1"}})
    assert io.sent[-1]["method"] == "turn/start"  # waits for the turn to start
    began(a); m = io.sent[-1]
    assert m["method"] == "turn/interrupt" and m["params"] == {"threadId": "T", "turnId": "t1"}
    n = len(io.sent); a.interrupt(); assert len(io.sent) == n
    err(a); a.interrupt(); assert len(io.sent) == n + 1  # refused: can be asked again
    note(a, "item/agentMessage/delta", itemId="m", delta="half"); ended(a, "interrupted")
    assert io.got("text") == ["half"] and io.got("finish") == [None]


def request(a, rid, what, **p): a.receive({"id": rid, "method": f"item/{what}/requestApproval", "params": {"threadId": "T", "turnId": "t1", "itemId": "i"} | p})
def decision(io, rid): return [m["result"]["decision"] for m in io.sent if m.get("id") == rid and "result" in m]


def test_codex_commands():
    a, io = codex_turn()
    request(a, "r1", "commandExecution", command="git push", cwd=CWD, reason="trust me")
    tool, inp, reply = io.asks[-1]
    assert (tool, inp) == ("Bash", {"command": "git push"}) and not decision(io, "r1")
    reply(True); reply(False); assert decision(io, "r1") == ["accept"]
    request(a, 0, "commandExecution", command="rm x", cwd=CWD); io.asks[-1][2](False)
    assert io.sent[-1] == {"id": 0, "result": {"decision": "decline"}}
    request(a, "r2", "commandExecution", command="ls", cwd=os.path.abspath("elsewhere"))
    assert io.asks[-1][1]["command"] == f'cd "{os.path.abspath("elsewhere")}" && ls'
    n = len(io.asks)  # from here on nothing is asked
    request(a, "n1", "commandExecution", command="curl x", networkApprovalContext={"host": "x"})
    request(a, "n2", "commandExecution", command="x", additionalPermissions={"fileSystem": {}})
    request(a, "n3", "commandExecution")
    request(a, "n4", "commandExecution", command="x", threadId="sub")
    assert all(decision(io, r) == ["decline"] for r in ("n1", "n2", "n3", "n4"))
    for method in ("item/permissions/requestApproval", "item/tool/requestUserInput", "execCommandApproval"):
        a.receive({"id": "u", "method": method, "params": {}}); assert io.sent[-1]["error"]["code"] == -32601
    a.interrupt(); assert decision(io, "r2") == ["decline"]
    io.asks[-1][2](True); assert decision(io, "r2") == ["decline"]  # too late
    request(a, "n5", "commandExecution", command="x"); assert decision(io, "n5") == ["decline"] and len(io.asks) == n


def test_codex_files():
    a, io = codex_turn()
    change = lambda path, kind, diff, **k: {"path": path, "kind": {"type": kind} | k, "diff": diff}
    edit = lambda *changes: note(a, "item/started", item={"type": "fileChange", "id": "i", "changes": list(changes)})
    edit(change(FILE, "add", "one\n"), change(OTHER, "delete", "old"))
    request(a, "f1", "fileChange"); assert io.asks[-1][:2] == ("Write", {"file_path": FILE, "content": "one\n"})
    first = io.asks[-1][2]; first(True); first(True)
    assert len(io.asks) == 2 and io.asks[-1][:2] == ("Bash", {"command": f'rm "{OTHER}"'}) and not decision(io, "f1")
    io.asks[-1][2](True); assert decision(io, "f1") == ["accept"]
    request(a, "f2", "fileChange"); io.asks[-1][2](False); assert len(io.asks) == 3 and decision(io, "f2") == ["decline"]
    edit(change(FILE, "update", "@@ -1 +1 @@", move_path=OTHER)); request(a, "f3", "fileChange")
    assert io.asks[-1][1] == {"file_path": OTHER, "content": "@@ -1 +1 @@"}
    io.asks[-1][2](True); assert io.asks[-1][1] == {"command": f'rm "{FILE}"'}
    ended(a); io.asks[-1][2](True); assert not decision(io, "f3")  # the turn is over
    a, io = codex_turn()
    request(a, "f4", "fileChange"); edit(change(FILE, "add", "x")); request(a, "f5", "fileChange", grantRoot=CWD)
    edit(change(FILE, "add", "x"), change(OTHER, "new kind", "x")); request(a, "f6", "fileChange")
    assert not io.asks and all(decision(io, r) == ["decline"] for r in ("f4", "f5", "f6"))


# ---- Gemini

def gemini(**session):
    a = Gemini(IO(), CWD, "be brief"); a.start(); ok(a, {"protocolVersion": 1}); ok(a, {"sessionId": "S"} | session)
    return a, a.io


def update(a, update_type, sid="S", **u): a.receive({"jsonrpc": "2.0", "method": "session/update", "params": {"sessionId": sid, "update": {"sessionUpdate": update_type} | u}})
def chunk(a, text, kind="agent_message_chunk", **k): update(a, kind, content={"type": "text", "text": text}, **k)


def test_gemini_handshake():
    a = Gemini(IO(), CWD, "be brief"); io = a.io; assert Gemini.args == ["--acp"]
    a.start(); m = io.sent[-1]
    assert m["jsonrpc"] == "2.0" and m["method"] == "initialize" and m["params"]["protocolVersion"] == 1 and m["params"]["clientCapabilities"] == {}
    ok(a, {"protocolVersion": 1, "authMethods": [{"id": "oauth-personal"}]})
    assert io.sent[-1]["method"] == "session/new" and io.sent[-1]["params"] == {"cwd": CWD, "mcpServers": []}
    ok(a, {"sessionId": "S", "models": {"currentModelId": "g", "availableModels": [{"modelId": "g", "name": "Gemini X"}]}, "modes": {"currentModeId": "default"}})
    assert io.log == [("ready", "Gemini X")]
    a, io = gemini(modes={"currentModeId": "autoEdit"})  # back to asking before anything else
    assert not io.log and io.sent[-1]["method"] == "session/set_mode" and io.sent[-1]["params"] == {"sessionId": "S", "modeId": "default"}
    ok(a, {}); assert io.log == [("ready", "Gemini")]


def test_gemini_login():
    a = Gemini(IO(), CWD, ""); a.start(); ok(a, {"protocolVersion": 1}); err(a, -32000)
    assert "Google" in a.io.got("fail")[0] and not any(m["method"] == "authenticate" for m in a.io.sent); clean(a.io)
    a = Gemini(IO(), CWD, ""); a.start(); ok(a, {"protocolVersion": 2}); assert "Update" in a.io.got("fail")[0]
    a = Gemini(IO(), CWD, ""); a.start(); err(a); assert "Update" in a.io.got("fail")[0]; clean(a.io)
    a, io = gemini(); a.prompt("hi"); err(a, -32000); assert "Google" in io.got("fail")[0] and not io.got("finish")


def test_gemini_turns():
    a, io = gemini(); chunk(a, "before any turn")
    a.prompt("hi"); m = io.sent[-1]
    assert m["method"] == "session/prompt" and m["params"] == {"sessionId": "S", "prompt": [{"type": "text", "text": "be brief\n\nhi"}]}
    chunk(a, "Hel"); chunk(a, "lo"); chunk(a, "hidden", "agent_thought_chunk"); chunk(a, "other", sid="X")
    update(a, "tool_call", toolCallId="c", kind="read", title="a.txt"); update(a, "tool_call_update", toolCallId="c", status="completed")
    chunk(a, "Done"); assert not io.got("text")
    io.on_finish = lambda: a.prompt("next") if len(io.got("finish")) == 1 else None  # from inside finish()
    ok(a, {"stopReason": "end_turn"})
    assert io.got("delta") == ["Hel", "lo", "\n\nDone"] and io.got("text") == ["Hello\n\nDone"] and io.got("finish") == [None]
    assert io.got("tool") == ["Read"] and io.sent[-1]["params"] == {"sessionId": "S", "prompt": [{"type": "text", "text": "next"}]}
    chunk(a, "B"); ok(a, {"stopReason": "end_turn"}); assert io.got("text")[1:] == ["B"] and len(io.got("finish")) == 2


def test_gemini_errors():
    a, io = gemini()
    for code, word in ((429, "limit"), (-32603, "Try again")): a.prompt("x"); err(a, code); assert word in io.got("finish")[-1]
    assert io.sent[-1]["params"]["prompt"][0]["text"].startswith("be brief")  # not heard yet: said again
    for why, word in (("max_tokens", "long"), ("refusal", "Try again"), (None, "Try again")):
        a.prompt("x"); ok(a, {"stopReason": why}); assert word in io.got("finish")[-1]
    assert not io.got("fail"); clean(io)


OPTIONS = [{"optionId": "always", "kind": "allow_always"}, {"optionId": "yes", "kind": "allow_once"}, {"optionId": "no", "kind": "reject_once"}]


def permit(a, rid, call, options=OPTIONS, sid="S"):
    a.receive({"jsonrpc": "2.0", "id": rid, "method": "session/request_permission",
               "params": {"sessionId": sid, "options": options, "toolCall": {"toolCallId": str(rid)} | call}})


def outcome(io, rid): return [m["result"]["outcome"].get("optionId", "cancelled") for m in io.sent if m.get("id") == rid and "result" in m]


def test_gemini_permissions():
    a, io = gemini(); a.prompt("x")
    run = {"kind": "execute", "title": "npm test"}
    permit(a, "p1", run); assert io.asks[-1][:2] == ("Bash", {"command": "npm test"}) and not outcome(io, "p1")
    io.asks[-1][2](True); io.asks[-1][2](False); assert outcome(io, "p1") == ["yes"]
    permit(a, "p2", run | {"rawInput": {"command": "npm test --all"}}); assert io.asks[-1][1] == {"command": "npm test --all"}
    io.asks[-1][2](False); assert outcome(io, "p2") == ["no"]
    permit(a, "p3", run, OPTIONS[:2]); io.asks[-1][2](False); assert outcome(io, "p3") == ["cancelled"]
    diff = lambda path, old, new: {"type": "diff", "path": path, "oldText": old, "newText": new}
    permit(a, "p4", {"kind": "edit", "title": "w", "content": [diff("a.txt", None, "new\n"), diff(OTHER, "a\nb", "a\nc")], "locations": [{"path": FILE}]})
    assert io.asks[-1][:2] == ("Write", {"file_path": FILE, "content": "new\n"}); io.asks[-1][2](True)
    inp = io.asks[-1][1]; assert inp["file_path"] == OTHER and "-b\n+c" in inp["content"] and not outcome(io, "p4")
    io.asks[-1][2](True); assert outcome(io, "p4") == ["yes"]
    n = len(io.asks)
    permit(a, "q1", run, OPTIONS[:1]); assert outcome(io, "q1") == ["cancelled"]  # "always" is never picked
    permit(a, "q2", {"kind": "fetch", "title": "https://x"}); assert outcome(io, "q2") == ["no"]
    permit(a, "q3", run, sid="X"); assert outcome(io, "q3") == ["cancelled"] and len(io.asks) == n
    a.receive({"jsonrpc": "2.0", "id": 9, "method": "fs/read_text_file", "params": {}}); assert io.sent[-1]["error"]["code"] == -32601


def test_gemini_interrupt():
    a, io = gemini(); a.interrupt(); assert io.sent[-1]["method"] == "session/new"
    a.prompt("x"); turn = io.sent[-1]["id"]; chunk(a, "half"); permit(a, "p", {"kind": "execute", "title": "ls"})
    a.interrupt(); a.interrupt()
    assert io.sent[-2] == {"jsonrpc": "2.0", "method": "session/cancel", "params": {"sessionId": "S"}} and outcome(io, "p") == ["cancelled"]
    io.asks[-1][2](True); assert outcome(io, "p") == ["cancelled"]
    permit(a, "late", {"kind": "execute", "title": "ls"}); assert outcome(io, "late") == ["cancelled"] and len(io.asks) == 1
    assert not io.got("finish")
    a.receive({"id": turn, "result": {"stopReason": "cancelled"}}); assert io.got("text") == ["half"] and io.got("finish") == [None]
    a.prompt("y"); a.interrupt(); a.receive({"id": turn + 1, "error": {"code": -1}}); assert io.got("finish") == [None, None]


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"): test()
    print("ok")
