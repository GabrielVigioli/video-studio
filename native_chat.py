"""The in-app chat straight with Codex or Gemini CLI, on the user's own login: no Claude, no OpenRouter, no API key.

A Native is one running program: one conversation, kept in memory from one turn to the next. native_protocols.py knows
each program's messages; this file owns the process, the turns, the permission cards and the events for the UI.
sessions.Claude holds a Native as its proc (poll and terminate work as on a Popen) and makes a new one after it ends.

Nothing the program writes goes to disk or to the app's own output, and its stderr is discarded. A permission is only
ever granted by the user's click.

Locks: sessions.CONVS may be held when self.lock is taken, never the other way round. What needs CONVS (adopting the new
episode) or takes time (ending the program) goes in self.after and runs once the lock is free.
"""
import config, system, ai_accounts, providers
import glob, json, os, queue, subprocess, sys, threading, time, uuid

PROGRAMS = {"codex": ("codex", "Codex"), "gemini_cli": ("gemini", "Gemini")}  # provider -> (ai_accounts agent, native_protocols class)
HANDSHAKE_S = 60  # Gemini CLI alone can take over 10 s to open
STOP_S = 15       # after Parar, how long the program has to end the turn before it is closed
ROUTING = {"GEMINI_BASE_URL", "GOOGLE_GEMINI_BASE_URL", "GOOGLE_GENAI_USE_VERTEXAI", "OPENAI_BASE_URL"}  # other tools' gateways


def child_env(provider):
    """clean_env without the variables that would send the user's login through another gateway."""
    env = {k: v for k, v in ai_accounts.clean_env().items() if k.upper() not in ROUTING}
    if provider == "gemini_cli": env["NO_BROWSER"] = "true"  # an expired login must fail here, not open a hidden OAuth
    return env


def instructions(prompt, ch):
    """The channel's own prompt plus what differs for an agent that is not Claude Code: where the skills are on disk."""
    local = os.path.join(ch["cwd"], ".claude", "skills")
    brand = ch.get("kind") == "brand"
    names = [ch.get("skill"), "brand-video" if brand else None, "shorts-quality" if not brand and ch.get("layout") != "generic" else None]
    files = [next((f for f in (os.path.join(r, n, "SKILL.md") for r in (local, config.SKILLS)) if os.path.isfile(f)), None) for n in names if n]
    files = list(dict.fromkeys([f for f in files if f] + sorted(glob.glob(os.path.join(glob.escape(local), "*", "SKILL.md")))[:20]))
    return (prompt + " Você não é o Claude Code: aqui não existem a ferramenta Skill, run_in_background nem AskUserQuestion. "
            + (f"Onde este texto fala em skill, leia com as suas ferramentas o SKILL.md dela, antes do trabalho que ela cobre: {'; '.join(files)}. " if files else "")
            + "Esta conversa começa sem histórico: se a pasta do episódio tiver HANDOFF.md, leia antes de continuar o trabalho dele. "
              "Faça só o que o usuário pedir: não comece outro trabalho e não apague, publique nem instale nada por conta própria. "
              "Uma permissão negada vale como não: não tente o mesmo por outro caminho.")


class IO:
    """What a native_protocols adapter talks to."""
    def __init__(self, n): self._n = n
    def send(self, msg): self._n._send(msg)
    def ready(self, model_label=None): self._n._call(self._n._ready, model_label)
    def delta(self, text): self._n._call(self._n._delta, text)
    def text(self, text): self._n._call(self._n._text, text)
    def tool(self, name, summary=""): self._n._call(self._n._tool, name, summary)
    def permission(self, tool, inp, reply): self._n._call(self._n._permission, tool, inp, reply)
    def finish(self, error=None): self._n._call(self._n._finish, error)
    def fail(self, message): self._n._call(self._n._die, message)


class Native:
    def __init__(self, owner, provider, brief, summarize, done):
        """owner: the conversation (emit, running, ch). done(self): called with no lock held after each good turn."""
        self.owner, self.provider, self.brief, self.summarize, self.done = owner, provider, brief, summarize, done
        self.label = providers.PROVIDERS[provider]["label"]
        self.lock, self.depth, self.after = threading.RLock(), 0, []
        self.child = self.adapter = None
        self.out = queue.Queue()  # lines to write; None ends the writer
        self.dead = self.is_ready = False
        self.open = False      # a turn the UI sees as running
        self.sent = False      # its message reached the program
        self.stopping = False  # the user asked to stop it
        self.turn, self.t0 = 0, 0.0
        self.queue = []        # messages waiting for their turn
        self.perms = {}        # rid -> reply(bool)
        self.timers = []

    # ---------- called by the conversation ----------
    def poll(self):
        with self.lock: return 1 if self.dead else None  # the lock: an end under way says its last word before a new program starts

    def start(self, text): self._call(self._launch, text)

    def say(self, text):
        """False when the program ended first and the message needs a new one."""
        return self._call(self._say, text)

    def answer(self, rid, allow): self._call(self._answer, rid, allow is True)

    def interrupt(self): self._call(self._interrupt)

    def terminate(self):
        """End the program and its children, with no message in the chat. Returns when they are gone (a few seconds at most)."""
        with self.lock:
            if self.dead: return
            self._close()
            self.owner.emit(ev="status", state="stopped")
        self._kill()

    # ---------- one thing at a time ----------
    def _call(self, fn, *a):
        """Run fn under the lock, then, with the lock free, what it left in self.after. False: the program had ended, fn did not run."""
        with self.lock:
            if self.dead: return False
            self.depth += 1
            try: fn(*a)
            except Exception as e:  # the program sent something unexpected; its text never reaches the chat or a log
                print("native_chat:", self.provider, type(e).__name__, file=sys.stderr)
                self._die(config.L(f"A conversa com {self.label} falhou. Mande a mensagem de novo.", f"The conversation with {self.label} failed. Send the message again.",
                                   f"La conversación con {self.label} falló. Envía el mensaje de nuevo."))
            finally: self.depth -= 1
            if self.depth: return True
            after, self.after = self.after, []
        for f in after: f()
        return True

    def _timer(self, seconds, fn, *a):
        t = threading.Timer(seconds, self._call, (fn, *a)); t.daemon = True
        self.timers.append(t); t.start()

    def _untime(self):
        for t in self.timers: t.cancel()
        self.timers = []

    # ---------- the process ----------
    def _launch(self, text):
        self.owner.emit(ev="status", state="starting", provider=self.provider, experimental=True, native=True)
        self._say(text)
        if not ai_accounts.supported():
            return self._die(config.L(f"Por enquanto, {self.label} no chat só funciona no Windows.", f"For now, {self.label} in the chat works on Windows only.",
                                      f"Por ahora, {self.label} en el chat solo funciona en Windows."))
        agent, cls = PROGRAMS[self.provider]
        argv = ai_accounts.command(agent)
        if not argv:
            return self._die(config.L(f"O programa {agent} não está instalado neste PC.", f"The {agent} program is not installed on this PC.",
                                      f"El programa {agent} no está instalado en este PC."))
        cwd = self.owner.ch["cwd"]
        try:
            import native_protocols
            make = getattr(native_protocols, cls)
            self.child = subprocess.Popen([*argv, *make.args], cwd=cwd, env=child_env(self.provider), shell=False, stdin=subprocess.PIPE,
                                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=system.NOWIN)
        except (OSError, ImportError) as e:
            print("native_chat:", agent, type(e).__name__, file=sys.stderr)
            return self._die(config.L(f"Não consegui abrir o {agent}.", f"Could not open {agent}.", f"No pude abrir {agent}."))
        self.adapter = make(IO(self), cwd, self.brief)
        self._timer(HANDSHAKE_S, self._late)
        for f in (self._read, self._write): threading.Thread(target=f, daemon=True).start()
        self.adapter.start()

    def _send(self, msg):
        """Queued, so a program that stopped reading never holds a click."""
        if not self.dead: self.out.put(json.dumps(msg).encode("utf-8") + b"\n")

    def _write(self):
        pipe = self.child.stdin
        try:
            for line in iter(self.out.get, None): pipe.write(line); pipe.flush()
        except (OSError, ValueError): self._call(self._ended)
        try: pipe.close()
        except (OSError, ValueError): pass

    def _read(self):
        pipe = self.child.stdout
        try:
            for line in pipe:
                if self.dead: break
                try: m = json.loads(line.decode("utf-8", "replace"))
                except (ValueError, RecursionError): continue
                if isinstance(m, dict): self._call(self.adapter.receive, m)
        except (OSError, ValueError): pass
        self._call(self._ended)
        try: pipe.close()
        except (OSError, ValueError): pass

    def _kill(self):
        p = self.child
        if p and p.poll() is None:  # an ended program's pid may already be someone else's
            ai_accounts._kill_tree(p)
            try: p.wait(3)
            except subprocess.TimeoutExpired:
                try: p.kill()
                except OSError: pass
        self.out.put(None)  # last: the writer closes stdin, which also ends a child that outlived its parent

    def _late(self):
        if not self.is_ready:
            self._die(config.L(f"{self.label} não respondeu. Confira o login em Ajustes, Contas de IA, e mande a mensagem de novo.",
                               f"{self.label} did not answer. Check the login in Settings, AI accounts, and send the message again.",
                               f"{self.label} no respondió. Revisa el inicio de sesión en Ajustes, Cuentas de IA, y envía el mensaje de nuevo."))

    def _ended(self):
        self._die(config.L(f"{self.label} fechou. A próxima mensagem começa uma conversa nova com ele.", f"{self.label} closed. The next message starts a new conversation with it.",
                           f"{self.label} se cerró. El próximo mensaje empieza una conversación nueva con él."))

    def _close(self):
        """From here on nothing of this program reaches the UI."""
        self.dead = True
        self._untime(); self._settle(); self.queue.clear()
        self.open = self.owner.running = False

    def _die(self, message):
        if self.dead: return
        was_open = self.open
        self.owner.emit(ev="text", agent=None, text=str(message)[:500])
        self._drop()
        self._close()
        if was_open: self._result(True)
        self.owner.emit(ev="status", state="stopped")
        self.after.append(self._kill)

    # ---------- turns ----------
    def _say(self, text):
        self.queue.append(text)
        self._pump()

    def _pump(self):
        """Give the next message its turn. Before the program is ready the turn opens and the message waits."""
        if self.sent or not self.queue: return
        if not self.open:
            self.open, self.stopping, self.t0 = True, False, time.time()
            self.turn += 1
            self.owner.running = True
            self.owner.emit(ev="status", state="running")
        if self.is_ready:
            self.sent = True
            self.adapter.prompt(self.queue.pop(0))

    def _ready(self, model):
        if self.is_ready: return
        self.is_ready = True
        self._untime()
        self.owner.emit(ev="init", provider=self.provider, model=str(model or self.label)[:100], auth="native", native=True, experimental=True)
        self._pump()

    def _result(self, is_error):
        self.owner.emit(ev="result", cost=None, native=True, duration_ms=int((time.time() - self.t0) * 1000), is_error=is_error)

    def _finish(self, error=None):
        if not self.open: return
        if self.stopping: error = None  # the user's own stop is not a failure
        self.open = self.sent = False
        self._settle()  # the timers stay: the handshake still has its limit after a Parar, and _stuck checks its turn
        if error: self.owner.emit(ev="text", agent=None, text=str(error)[:500])
        self._result(bool(error))
        self.owner.running = bool(self.queue)  # still busy with messages waiting: no provider switch or delete in between
        self.owner.emit(ev="status", state="idle")
        self.after.append(lambda: self._next(not error))

    def _next(self, ok):
        if ok:
            try: self.done(self)
            except Exception as e: print("native_chat: adopt:", type(e).__name__, file=sys.stderr)  # the waiting messages still go
        self._call(self._pump)

    def _drop(self):
        """Forget the messages that wait behind the current one, and say so in the chat."""
        n = len(self.queue) - (1 if self.open and not self.sent else 0)
        self.queue.clear()
        if n > 0: self.owner.emit(ev="text", agent=None, text=config.L(f"Mensagens que esperavam na fila e não foram enviadas: {n}.", f"Messages that were waiting and were not sent: {n}.",
                                                                     f"Mensajes que esperaban en la cola y no se enviaron: {n}."))

    def _interrupt(self):
        if not self.open: return
        self._drop()
        first, self.stopping = not self.stopping, True
        if not self.sent: return self._finish()  # still opening: the message never left the app
        if first: self._timer(STOP_S, self._stuck, self.turn)
        self.adapter.interrupt()  # also on a second click: the program may have refused the first
        for rid in list(self.perms): self._answer(rid, False)  # the adapter closed its open requests; this closes the cards

    def _stuck(self, turn):
        if self.open and self.stopping and turn == self.turn:
            self._die(config.L(f"{self.label} não parou, então fechei o programa. A próxima mensagem começa uma conversa nova.",
                               f"{self.label} did not stop, so I closed the program. The next message starts a new conversation.",
                               f"{self.label} no se detuvo, así que cerré el programa. El próximo mensaje empieza una conversación nueva."))

    # ---------- what the program says ----------
    def _delta(self, text):
        if self.sent and text: self.owner.emit(False, ev="delta", text=str(text))

    def _text(self, text):
        if self.sent and str(text or "").strip(): self.owner.emit(ev="text", agent=None, text=str(text))

    def _tool(self, name, summary):
        if self.sent: self.owner.emit(ev="tool", agent=None, id="n" + uuid.uuid4().hex, name=str(name), summary=str(summary or "")[:300])

    # ---------- permissions ----------
    def _permission(self, tool, inp, reply):
        if not self.sent or self.stopping:  # nobody is there to ask: no, once the adapter is done with this message
            self.after.append(lambda: self._call(reply, False)); return
        rid, inp = "n" + uuid.uuid4().hex, inp if isinstance(inp, dict) else {"value": str(inp)}
        self.perms[rid] = reply
        self.owner.emit(ev="perm", rid=rid, tool=str(tool), summary=self.summarize(tool, inp), input=inp, agent=None)

    def _answer(self, rid, allow):
        reply = self.perms.pop(rid, None)
        if reply is None: return  # answered before, or of a turn that ended
        self.owner.emit(ev="perm_done", rid=rid, allow=allow, answers=None)
        reply(allow)

    def _settle(self):
        """The turn is over: its open cards close as denied, or the chat would wait for an answer for ever."""
        for rid in self.perms: self.owner.emit(ev="perm_done", rid=rid, allow=False, answers=None)
        self.perms.clear()
