"""The in-app chat's two native assistants as message adapters: Codex (app-server v2) and Gemini CLI (ACP), each on the user's own login.

No process, thread or file here: the caller starts the program with `args`, feeds each parsed JSON line to receive() and writes
what io.send() gets. Calls into one adapter must not overlap (the permission replies included).

io: send(dict), ready(model), delta(text), text(text), tool(name, summary), permission(tool, inp, reply), finish(error=None), fail(message).
Each turn ends in one finish(), or in fail(), after which the adapter is dead. text() comes at most once a turn, right before the end.
What a program says in an error never reaches io: it may carry paths or tokens.

permission() only ever gets Bash {"command"} and Write {"file_path", "content"}, because the caller decides by those fields. So a request
over several files is asked file by file (one no refuses it all), a delete is asked as the command `rm "path"`, and what does not fit
(network access, wider permissions, other tools) is refused without asking.
"""
import difflib, os
from config import L

CLIENT = {"name": "video_studio", "title": "Video Studio", "version": "1.0"}


def _d(x): return x if isinstance(x, dict) else {}
def _dicts(x): return [i for i in x if isinstance(i, dict)] if isinstance(x, list) else []
def _s(x): return x if isinstance(x, str) else ""
def _brief(s): return " ".join(_s(s).split())[:200]


def _write(path, content): return "Write", {"file_path": path, "content": content}
def _delete(path): return "Bash", {"command": f'rm "{path}"'}


def _login(name, account):
    return L(f"Conecte a sua conta do {account} no {name} e tente de novo.", f"Connect your {account} account in {name} and try again.",
             f"Conecta tu cuenta de {account} en {name} e inténtalo de nuevo.")


def _no_start(name):
    return L(f"O {name} não conseguiu iniciar a conversa. Atualize o {name} e tente de novo.", f"{name} could not start the chat. Update {name} and try again.",
             f"{name} no pudo iniciar la conversación. Actualiza {name} e inténtalo de nuevo.")


def _no_answer(name):
    return L(f"O {name} não conseguiu terminar a resposta. Tente de novo.", f"{name} could not finish the answer. Try again.",
             f"{name} no pudo terminar la respuesta. Inténtalo de nuevo.")


def _limit(name):
    return L(f"Você chegou ao limite de uso do {name}. Espere o limite renovar e tente de novo.", f"You reached your {name} usage limit. Wait for it to reset and try again.",
             f"Llegaste al límite de uso de {name}. Espera a que se renueve e inténtalo de nuevo.")


def _too_long():
    return L("A conversa ficou longa demais. Comece uma nova conversa.", "This chat got too long. Start a new one.",
             "La conversación es demasiado larga. Empieza una nueva.")


class _Rpc:
    """What both protocols share: numbered calls, one turn at a time, the turn's text and the open permission requests."""
    head = {}

    def __init__(self, io, cwd, instructions):
        self.io, self.cwd, self.instructions = io, cwd, instructions
        self.n, self.calls = 0, {}                 # our requests: id -> (done, failed)
        self.open = {}                             # their permission requests: id -> answer(True | False | None for cancelled)
        self.is_ready = self.dead = self.active = self.cancelled = False
        self.turns, self.parts = 0, {}             # the turn's messages: key -> text

    def prompt(self, text):
        if not self.is_ready or self.dead or self.active: raise RuntimeError("not ready for a prompt")
        self.active, self.cancelled, self.parts = True, False, {}
        self.turns += 1
        self._turn(text)

    def interrupt(self):
        if not self.active or self.cancelled: return
        self.cancelled = True
        self._cancel()
        for rid in list(self.open): self._close(rid, None)

    def receive(self, msg):
        if self.dead or not isinstance(msg, dict): return
        method, rid, params = msg.get("method"), msg.get("id"), _d(msg.get("params"))
        if isinstance(method, str):
            if "id" not in msg: self._notice(method, params)
            elif isinstance(rid, (int, str)) and not self._request(rid, method, params):
                self._send({"id": rid, "error": {"code": -32601, "message": "Not supported"}})
        elif type(rid) is int and rid in self.calls:
            done, failed = self.calls.pop(rid)
            if msg.get("error") is not None: failed(_d(msg["error"]))
            else: done(_d(msg.get("result")))

    def _send(self, msg): self.io.send(self.head | msg)

    def _call(self, method, params, done, failed):
        self.n += 1
        self.calls[self.n] = (done, failed)
        self._send({"id": self.n, "method": method, "params": params})

    def _now(self, turn): return self.active and self.turns == turn

    def _ready(self, model):
        self.is_ready = True
        self.io.ready(model)

    def _delta(self, key, text):
        if not _s(text): return
        sep = "\n\n" if self.parts and key not in self.parts else ""
        self.parts[key] = self.parts.get(key, "") + text
        self.io.delta(sep + text)

    def _stop(self):
        """Close the turn, then hand over its text: io may prompt again from inside finish()."""
        text = "\n\n".join(self.parts.values()) if self.active else ""
        self.active, self.parts = False, {}
        self.open.clear()
        if text.strip(): self.io.text(text)

    def _end(self, error=None):
        self._stop()
        self.io.finish(error)

    def _fail(self, message):
        self.dead = True
        self.calls.clear()
        self._stop()
        self.io.fail(message)

    def _ask(self, rid, asks, answer):
        """Every (tool, inp) must get its own yes. A late or repeated reply does nothing."""
        if not asks: return answer(False)
        self.open[rid] = answer

        def step(i):
            used = []

            def reply(ok):
                if used or self.open.get(rid) is not answer: return
                used.append(True)
                if ok is True and i + 1 < len(asks): step(i + 1)
                else: self._close(rid, ok is True)
            self.io.permission(*asks[i], reply)
        step(0)

    def _close(self, rid, ok):
        answer = self.open.pop(rid, None)
        if answer: answer(ok)


class Codex(_Rpc):
    args = ["app-server", "--listen", "stdio://"]
    APPROVALS = ("item/commandExecution/requestApproval", "item/fileChange/requestApproval")

    def start(self):
        self._call("initialize", {"clientInfo": CLIENT, "capabilities": {"experimentalApi": False}}, self._initialized, self._refused)

    def _refused(self, _error): self._fail(_no_start("Codex"))

    def _initialized(self, _result):
        self._send({"method": "initialized", "params": {}})
        self._call("account/read", {"refreshToken": False}, self._account, self._refused)

    def _account(self, r):
        if _d(r.get("account")).get("type") != "chatgpt": return self._fail(_login("Codex", "ChatGPT"))  # an API key would be billed apart
        # modelProvider: the user's config.toml may default to a custom provider, which is not this ChatGPT account
        self._call("thread/start", {"cwd": self.cwd, "modelProvider": "openai", "developerInstructions": self.instructions, "ephemeral": True, "approvalPolicy": "untrusted",
                                    "approvalsReviewer": "user", "sandbox": "read-only"}, self._thread, self._refused)

    def _thread(self, r):
        self.thread = _s(_d(r.get("thread")).get("id"))
        if not self.thread: return self._refused(None)
        self._ready(_s(r.get("model")) or "Codex")

    def _turn(self, text):
        n, self.turn, self.started, self.changes = self.turns, None, False, {}

        def done(r):
            if self._now(n): self.turn = self.turn or _d(r.get("turn")).get("id")

        def failed(_error):
            if self._now(n): self._end(None if self.cancelled else _no_answer("Codex"))
        self._call("turn/start", {"threadId": self.thread, "input": [{"type": "text", "text": text, "text_elements": []}]}, done, failed)

    def _cancel(self):
        """Codex refuses to interrupt a turn it has not started yet: then turn/started calls this again."""
        if not self.started: return
        n = self.turns

        def failed(_error):
            if self._now(n): self.cancelled = False  # still running: the user can ask again
        self._call("turn/interrupt", {"threadId": self.thread, "turnId": self.turn}, lambda _r: None, failed)

    def _mine(self, p, turn):
        """False for another thread (a sub-agent's) and for a turn that is over."""
        return self.active and p.get("threadId") == self.thread and self.turn in (None, turn)

    def _notice(self, method, p):
        turn, item = _d(p.get("turn")), _d(p.get("item"))
        if not self.is_ready or not self._mine(p, turn.get("id") or p.get("turnId")):
            return
        kind, key = item.get("type"), _s(item.get("id") or p.get("itemId"))
        if method == "turn/started":
            self.turn, self.started = turn.get("id"), True
            if self.cancelled: self._cancel()
        elif method == "turn/completed": self._completed(turn)
        elif method == "item/agentMessage/delta": self._delta(key, p.get("delta"))
        elif method == "item/completed" and kind == "agentMessage" and _s(item.get("text")):
            if key not in self.parts: self._delta(key, item["text"])
            self.parts[key] = item["text"]
        elif method == "item/started" and kind == "commandExecution": self.io.tool("Bash", _brief(item.get("command")))
        elif method == "item/started" and kind == "fileChange":
            self.changes[key] = item.get("changes")
            self.io.tool("Write", _brief(", ".join(_s(c.get("path")) for c in _dicts(item.get("changes")))))
        elif method == "item/fileChange/patchUpdated": self.changes[key] = p.get("changes")

    def _completed(self, turn):
        if turn.get("status") in ("completed", "interrupted"): return self._end()
        why = _d(turn.get("error")).get("codexErrorInfo")
        if why == "unauthorized": self._fail(_login("Codex", "ChatGPT"))
        elif self.cancelled: self._end()
        elif why == "usageLimitExceeded": self._end(_limit("Codex"))
        elif why == "contextWindowExceeded": self._end(_too_long())
        else: self._end(_no_answer("Codex"))

    def _request(self, rid, method, p):
        if method not in self.APPROVALS: return False
        asks = []
        if self.is_ready and self._mine(p, p.get("turnId")) and not self.cancelled:
            asks = self._command(p) if method == self.APPROVALS[0] else [] if p.get("grantRoot") else self._files(self.changes.get(_s(p.get("itemId"))))
        self._ask(rid, asks, lambda ok: self._send({"id": rid, "result": {"decision": "accept" if ok else "decline"}}))
        return True

    def _command(self, p):
        cmd, cwd = _s(p.get("command")), _s(p.get("cwd"))
        if not cmd.strip() or p.get("networkApprovalContext") or p.get("additionalPermissions"): return []
        same = lambda a, b: os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))
        return [("Bash", {"command": cmd if not cwd or same(cwd, self.cwd) else f'cd "{cwd}" && {cmd}'})]

    def _files(self, changes):
        """A change that cannot be shown in full refuses them all."""
        asks = []
        for c in changes if isinstance(changes, list) else []:
            kind, path, diff = _d(_d(c).get("kind")), _s(_d(c).get("path")), _d(c).get("diff")
            moved = _s(kind.get("move_path") or kind.get("movePath"))
            if not path or not isinstance(diff, str) or kind.get("type") not in ("add", "update", "delete"): return []
            if kind["type"] != "delete": asks.append(_write(moved or path, diff))
            if kind["type"] == "delete" or moved: asks.append(_delete(path))
        return asks


class Gemini(_Rpc):
    args = ["--acp"]
    head = {"jsonrpc": "2.0"}
    TOOLS = {"execute": "Bash", "edit": "Write", "read": "Read", "search": "Grep", "fetch": "WebFetch"}
    AUTH = (-32000, 401)

    def start(self):
        self._call("initialize", {"protocolVersion": 1, "clientInfo": CLIENT, "clientCapabilities": {}}, self._initialized, self._refused)

    def _refused(self, error):
        self._fail(_login("Gemini CLI", "Google") if error.get("code") in self.AUTH else _no_start("Gemini CLI"))

    def _initialized(self, r):
        if r.get("protocolVersion") != 1: return self._refused({})
        # never "authenticate": it would open the browser. Signed out, session/new answers with an AUTH error
        self._call("session/new", {"cwd": self.cwd, "mcpServers": []}, self._session, self._refused)

    def _session(self, r):
        self.session, self.greeted = _s(r.get("sessionId")), False
        if not self.session: return self._refused({})
        models = _d(r.get("models"))
        now = _s(models.get("currentModelId"))
        label = next((_s(m.get("name")) for m in _dicts(models.get("availableModels")) if m.get("modelId") == now), "") or now or "Gemini"
        if _d(r.get("modes")).get("currentModeId") in (None, "default"): return self._ready(label)
        # the user's own settings may start it in a mode that edits without asking
        self._call("session/set_mode", {"sessionId": self.session, "modeId": "default"}, lambda _r: self._ready(label), self._refused)

    def _turn(self, text):
        n, self.part, self.tools = self.turns, 0, {}

        def done(r):
            if not self._now(n): return
            self.greeted, why = True, r.get("stopReason")
            if self.cancelled or why in ("end_turn", "cancelled"): self._end()
            else: self._end(_too_long() if why == "max_tokens" else _no_answer("Gemini"))

        def failed(error):
            if not self._now(n): return
            if error.get("code") in self.AUTH: self._fail(_login("Gemini CLI", "Google"))
            elif self.cancelled: self._end()
            else: self._end(_limit("Gemini") if error.get("code") == 429 else _no_answer("Gemini"))
        if self.instructions and not self.greeted: text = f"{self.instructions}\n\n{text}"
        self._call("session/prompt", {"sessionId": self.session, "prompt": [{"type": "text", "text": text}]}, done, failed)

    def _cancel(self): self._send({"method": "session/cancel", "params": {"sessionId": self.session}})

    def _mine(self, p): return self.active and p.get("sessionId") == self.session

    def _notice(self, method, p):
        if method != "session/update" or not self._mine(p): return
        u = _d(p.get("update"))
        kind, content = u.get("sessionUpdate"), _d(u.get("content"))
        if kind == "agent_message_chunk" and content.get("type") == "text": self._delta(self.part, content.get("text"))
        elif kind in ("tool_call", "tool_call_update"): self._tool(u)

    def _tool(self, u):
        """The call with all that was said of it so far; a new one is shown and starts a new paragraph of the answer."""
        key = _s(u.get("toolCallId"))
        call = self.tools.get(key, {}) | {k: v for k, v in u.items() if v is not None}
        if key not in self.tools:
            self.part += 1
            self.io.tool(self.TOOLS.get(_s(call.get("kind")), "Tool"), _brief(call.get("title")))
        self.tools[key] = call
        return call

    def _request(self, rid, method, p):
        if method != "session/request_permission": return False
        once = {o.get("kind"): o["optionId"] for o in _dicts(p.get("options")) if _s(o.get("optionId"))}
        live = self._mine(p) and not self.cancelled

        def answer(ok):
            pick = None if ok is None else once.get("allow_once" if ok else "reject_once")
            self._send({"id": rid, "result": {"outcome": {"outcome": "selected", "optionId": pick} if pick else {"outcome": "cancelled"}}})
        if not live: answer(None)
        else:
            call = self._tool(_d(p.get("toolCall")))
            self._ask(rid, self._details(call) if "allow_once" in once else [], answer)
        return True

    def _details(self, call):
        if call.get("kind") == "execute":
            cmd = _s(_d(call.get("rawInput")).get("command")) or _s(call.get("title"))
            return [("Bash", {"command": cmd})] if cmd.strip() else []
        asks = []
        for c in _dicts(call.get("content")):
            if c.get("type") != "diff": continue
            path, old, new = _s(c.get("path")), _s(c.get("oldText")), c.get("newText")
            if not path or not isinstance(new, str): return []
            if not os.path.isabs(path):  # some versions send only the file's name here and the full path in locations
                full = [_s(l.get("path")) for l in _dicts(call.get("locations"))]
                path = next((f for f in full if os.path.isabs(f) and os.path.basename(f) == os.path.basename(path)), path)
            diff = "\n".join(difflib.unified_diff(old.splitlines(), new.splitlines(), "before", "after", lineterm="")) if old else ""
            asks.append(_write(path, diff or new))
        return asks
