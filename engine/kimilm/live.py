"""Talking with Kimi (2.61.0): "Hey Kimi", a conversation that can be interrupted, and answers before a model is ready.

    microphone (window) → /api/voice/live → the ear (voice_worker.py) → text → a chat → text → the mouth → the window

What is said becomes a message in a chat, so everything that can be typed can be said: the same agents, tools and
approvals. The chat is the one open in the window; without one, the conversation's own, with the harness "voice".

Answering at once, although a local model may need half a minute to load and more to read:
  - the wake phrase itself starts loading the model and the mouth, while the user is still speaking;
  - phrases said often (PHRASES) are recorded in the chosen voice beforehand (<data>/voice-cache), so Kimi can say "Yes?" or
    "One moment, I am loading the model…" with neither the model nor the voice in memory;
  - what needs no model is done without one (`command`): opening a page, the time, what is running, stop, repeat, slower;
  - an answer is spoken phrase by phrase while it is still being written.
Interrupting. Kimi listens while it speaks. The window lowers its voice at the first sound of speech; "stop", or anything
that is not agreement ("mhm") or Kimi's own voice coming back, ends it. If the answer was still being written, that reply is
stopped, and the next message says how much of it was heard. If an agent is in the middle of work with tools, the work
goes on and what was said is handed to it (steer), except "stop" and "cancel", which end it.
Approvals are asked aloud and answered with yes or no. Moving a real device, and whatever always asks, must be
confirmed on the screen: a voice in the room is not proof of who speaks.
Memory: the ear (about 260 MB) stays only while the window listens; the mouth leaves after MOUTH_IDLE seconds of sleep."""
import asyncio
import hashlib
import json
import os
import re
import struct
import sys
import time
from datetime import datetime
from pathlib import Path

from .providers import is_cloud
from .sound import CATALOG, spell_english
from .voice_worker import HALT, wake_match, words

EAR, WAKE = "moonshine-base-en", "wake-zipformer"
MOUTH_IDLE = 180
CHAT_KEEPS = 30 * 60                 # a conversation goes on in the same chat for so long
SPOKEN_MOST = 900                    # characters of one answer that are said; the rest is on the screen
DEFAULTS = {"voice_wake": False, "voice_follow_seconds": 12, "voice_interrupt": True, "voice_speed": 1.0, "voice_waiting": True,
            "voice_announce": True, "voice_model": "", "voice_language": "en", "voice_spellings": []}
PHRASES = {
    "yes": ["Yes?", "I'm listening.", "Hi, go ahead."],
    "yes_loading": ["Yes? Go ahead, I'm getting the model ready while you talk."],
    "loading": ["One moment. I'm loading the model, so that you get a better answer.",
                "Give me a moment to load the model. It will be worth it."],
    "loading_more": ["Still loading. Bigger models take a little longer.", "Almost there. The model is still loading."],
    "loaded": ["Okay, the model is ready."],
    "thinking": ["Let me think.", "Let me see.", "Hmm, let me look at that."],
    "working": ["I'm on it.", "Okay, working on it."],
    "working_more": ["Still working on it.", "I'm still on it. Thanks for waiting."],
    "long": ["This will take a while. I'll tell you when it's done."],
    "stopped": ["Okay, I stopped."],
    "sleep": ["Okay. Say, hey Kimi, when you need me."],
    "again": ["Sorry, I didn't catch that."],
    "no_model": ["I need a language model first. Open Models and download one."],
    "screen": ["The rest is on the screen."],
    "confirm": ["Please confirm this one on the screen."],
    "allowed": ["Okay, going ahead."], "refused": ["Okay, I won't."], "ask_again": ["Was that a yes, or a no?"],
    "problem": ["Something went wrong. The details are on the screen."],
}
MANNER = ("The user is talking with you: this message was spoken and written down by a program, so a name or a word may be written "
          "wrongly, and your answer is read aloud. Answer in one to three short sentences of plain speech, the answer first. No "
          "lists, headings, tables, code, links, symbols or emoji. Put longer material in a file, or say that it is on the screen. "
          "When the user asks for work, use your tools and do it. If you may have misheard something and a wrong guess would matter, "
          "ask one short question.")
YES = re.compile(r"^\W*(?:yes|yeah|yep|yup|sure|of course|go ahead|do it|please do|ok|okay|confirm(?:ed)?|approved?|allow(?: it)?|correct|right)\b", re.I)
NO = re.compile(r"\b(?:no|nope|not|don't|do not|stop|cancel|never ?mind|wait|refuse|decline)\b", re.I)


# ------------------------------------------------------------------------------------------------- text → phrases to say
class Speech:
    """Cuts an answer into phrases while it is written: the first one early (at a comma), so that it is heard soon."""
    def __init__(self):
        self.raw, self.at, self.count, self.code, self.length, self.over = "", 0, 0, False, 0, False

    def add(self, text):
        self.raw += text
        return self.take()

    def replace(self, text):
        self.raw = text
        self.at = min(self.at, len(text))
        return self.take()

    def finish(self):
        out = self.take()
        rest = self.clean(self.raw[self.at:])
        self.at = len(self.raw)
        return out + self.keep(rest)

    def take(self):
        out = []
        while not self.over:
            left = self.raw[self.at:]
            if re.match(r"\s*(?:\{|\[\{|<tool|<function|<\|)", left):         # a tool call written as text: not for ears
                break
            fence = left.find("```")
            if self.code:
                if fence < 0:
                    break
                self.at += fence + 3
                self.code = False
                continue
            cut = None
            for m in re.finditer(r"[.!?…][\"')\]*_]*(?=\s)|:(?=\s)|\n+|[,;](?=\s)", left):
                if fence >= 0 and m.start() > fence:
                    break
                piece, mark = left[: m.end()], m.group()[0]
                if mark in ",;" and (self.count or len(piece) < 18):
                    continue
                if re.search(r"\b(?:e\.g|i\.e|Mr|Mrs|Dr|vs|etc|No|approx|\d)\.$", piece.rstrip()) and mark == ".":
                    continue
                if len(piece.strip()) < 14 and mark != "\n" and self.count:
                    continue
                cut = m.end()
                break
            if cut is None:
                if fence >= 0:
                    out += self.keep(self.clean(left[:fence]))
                    self.at += fence + 3
                    self.code = True
                    out += self.keep("The code is on the screen.")
                    continue
                break
            self.at += cut
            out += self.keep(self.clean(left[:cut]))
        return out

    def keep(self, text):
        if not re.search(r"[A-Za-z0-9]", text) or self.over:
            return []
        self.count += 1
        self.length += len(text)
        if self.length > SPOKEN_MOST and self.count > 1:
            self.over = True
            return [text, PHRASES["screen"][0]]
        return [text]

    @staticmethod
    def clean(t):
        if re.match(r"^\s*\|.*\|\s*$", t):                              # a table's row
            return ""
        t = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", t)
        t = re.sub(r"https?://\S+", "the link", t)
        t = re.sub(r"^\s*(?:#{1,6}|[-*•]|\d+[.)])\s+", "", t)
        t = re.sub(r"[*_`~#>|]+", "", t)
        t = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F]", "", t)
        return re.sub(r"\s+", " ", t).strip()


# ------------------------------------------------------------------------------------------------- the two processes
class Worker:
    def __init__(self, app, which, conf, heard):
        self.app, self.which, self.conf, self.heard = app, which, conf, heard
        self.proc, self.ready, self.failed = None, asyncio.Event(), ""
        self.task = asyncio.ensure_future(self.run())

    async def run(self):
        stand_in = os.environ.get("KIMILM_VOICE_WORKER")
        cmd = [sys.executable, stand_in, self.which] if stand_in else [sys.executable, "-m", "kimilm.voice_worker", self.which]
        env = {**os.environ, "PYTHONPATH": os.pathsep.join(x for x in (str(Path(__file__).resolve().parents[1]), os.environ.get("PYTHONPATH", "")) if x)}
        env.pop("KIMILM_TOKEN", None)
        self.proc = proc = await asyncio.create_subprocess_exec(
            *cmd, env=env, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            creationflags=0x08000000 if os.name == "nt" else 0)
        self.app.procs.add(proc, "voice", f"voice: {self.which}")
        errors = []

        async def notes():
            async for raw in proc.stderr:
                errors.append(raw.decode("utf-8", "replace").strip())
                del errors[:-12]
        reader = asyncio.ensure_future(notes())
        self._write(b"J", json.dumps(self.conf).encode())
        try:
            while True:
                head = await proc.stdout.readexactly(5)
                data = await proc.stdout.readexactly(struct.unpack(">I", head[1:])[0])
                if head[:1] == b"A":
                    self.heard(self, None, data)
                    continue
                msg = json.loads(data)
                if msg["event"] == "ready":
                    self.ready.set()
                elif msg["event"] == "failed":
                    self.failed = msg["error"]
                elif msg["event"] == "trouble":
                    self.app.log(f"voice {self.which}: {msg['error']}")
                self.heard(self, msg, None)
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            if proc.returncode is None:
                try:
                    proc.kill()
                except ProcessLookupError:
                    pass
            await proc.wait()
            reader.cancel()
            self.app.procs.drop(proc.pid)
            if not self.ready.is_set() and not self.failed:
                self.failed = "; ".join(errors[-3:]) or f"it ended ({proc.returncode})"
            self.ready.set()
            self.heard(self, {"event": "gone", "error": self.failed}, None)

    def _write(self, letter, data):
        try:
            self.proc.stdin.write(letter + struct.pack(">I", len(data)) + data)
        except (ConnectionError, RuntimeError, AttributeError):
            pass

    def tell(self, **data):
        if self.proc and self.proc.returncode is None:
            self._write(b"J", json.dumps(data, ensure_ascii=False).encode())

    def sound(self, data):
        if self.proc and self.proc.returncode is None and self.ready.is_set() and self.proc.stdin.transport.get_write_buffer_size() < 960_000:
            self._write(b"A", data)                      # (half a minute behind: what is new is let go)

    async def stop(self):
        if self.proc and self.proc.returncode is None:
            try:
                self.proc.kill()
            except ProcessLookupError:
                pass
        self.task.cancel()
        await asyncio.gather(self.task, return_exceptions=True)


# ------------------------------------------------------------------------------------------------------- the conversation
class Live:
    def __init__(self, app):
        self.app, self.db = app, app.db
        self.ear = self.mouth = None
        self.ear_users, self.waiting_learn = 0, {}
        self.session = None
        self.lock = asyncio.Lock()
        self.recording = False
        self.used = {}                                    # phrases said last, so that they vary
        self.mouth_quiet = time.monotonic()
        app.bus.taps.append(self.on_bus)

    def set(self, key):
        return self.db.setting(key, DEFAULTS[key])

    # ---------------------------------------------------------------- what is here
    def ear_model(self):
        rows = {m["id"]: m for m in self.app.sound.models() if m["kind"] == "local" and m["ready"]}
        if self.set("voice_language") == "en" and EAR in rows:
            return {"family": "moonshine", "dir": rows[EAR]["path"], "id": EAR}
        whisper = next((m for m in rows.values() if m["family"] == "whisper" and m["default"]), None) or \
            next((m for m in rows.values() if m["family"] == "whisper"), None)
        if whisper:
            return {"family": "whisper", "dir": whisper["path"], "id": whisper["id"], "language": self.set("voice_language")}
        return {"family": "moonshine", "dir": rows[EAR]["path"], "id": EAR} if EAR in rows else None

    def wake_model(self):
        return next((m["path"] for m in self.app.sound.models() if m["id"] == WAKE and m["ready"]), None)

    def voice(self):
        """The voice Kimi speaks with: the default voice if it is on this computer, else the first local one."""
        from .sound import SoundError
        try:
            v = self.app.sound.voice()
            if v["kind"] == "online":
                v = next(x for x in self.app.sound.voices() if x["ready"] and x["kind"] != "online")
            return v
        except (SoundError, StopIteration):
            return None

    def mouth_conf(self):
        v = self.voice()
        if not v:
            return None
        row = self.app.sound.get(v["model"])
        conf = {"family": row["family"], "dir": row["path"], "speed": float(self.set("voice_speed") or 1), "id": v["id"],
                "english": v["language"].startswith("English")}
        if v["kind"] == "recording":
            conf["ref_audio"] = (self.db.get("voices", v["id"].split(":", 1)[1]) or {}).get("ref_audio")
        else:
            entry = next((c for c in CATALOG if c["key"] == row["id"]), {"voices": []})
            conf["sid"] = next((x["sid"] for x in entry["voices"] if v["id"].endswith(":" + x["speaker"])), 0)
        return conf

    def status(self):
        voice, ear = self.voice(), self.ear_model()
        need = [] if ear else [EAR]
        need += [] if self.wake_model() else [WAKE]
        need += [] if voice else ["kokoro-v1"]
        rows = {c["key"]: c for c in self.app.sound.catalog()}
        s = self.session
        return {"library": bool(self.app.sound.library()), "ready": bool(ear and voice), "wake_ready": bool(ear), "ear": (ear or {}).get("id"),
                "voice": voice and {"id": voice["id"], "name": voice["name"]},
                "missing": [{k: rows[n][k] for k in ("key", "name", "mb", "download")} for n in need if n in rows],
                "settings": {k: self.set(k) for k in DEFAULTS}, "phase": s.phase if s else "off", "chat_id": s.chat_id if s else None,
                "has_model": bool(self.model()), "phrases_ready": bool(voice) and not self.unrecorded()}

    def setup(self):
        for m in self.status()["missing"]:
            self.app.sound.start_download(m["key"])
        return self.status()

    def model(self, chat=None):
        mid = (chat or {}).get("model") or self.set("voice_model") or self.app.models.default_model()
        if mid in (None, "", "auto"):
            mid = self.app.router.pick("worker")[0]
        return mid

    # ---------------------------------------------------------------- the processes
    async def need_ear(self):
        if self.ear and not self.ear.task.done():
            return self.ear
        model = self.ear_model()
        if not model:
            raise ValueError("Set up talking first: Audio → Talk")
        conf = {"model": model, "vad": str(self.app.sound.folder() / "silero_vad.onnx"), "wake": self.wake_model(),
                "spellings": self.set("voice_spellings")}
        self.ear = Worker(self.app, "ear", conf, self.on_ear)
        return self.ear

    def need_mouth(self):
        self.mouth_quiet = time.monotonic()
        conf = self.mouth_conf()
        if not conf:
            return None
        if self.mouth and not self.mouth.task.done():
            if {k: v for k, v in self.mouth.conf.items() if k != "speed"} == {k: v for k, v in conf.items() if k != "speed"}:
                return self.mouth
            asyncio.ensure_future(self.mouth.stop())        # another voice was chosen
        self.mouth = Worker(self.app, "mouth", conf, self.on_mouth)
        return self.mouth

    async def stop(self):
        if self.session:
            await self.session.close("the engine stops")
        for w in (self.ear, self.mouth):
            if w:
                await w.stop()
        self.ear = self.mouth = None

    async def loop(self):
        """Lets the mouth go when nobody has talked for a while."""
        while True:
            await asyncio.sleep(15)
            s = self.session
            if self.mouth and (not s or s.phase == "asleep") and time.monotonic() - self.mouth_quiet > MOUTH_IDLE:
                m, self.mouth = self.mouth, None
                await m.stop()

    # ---------------------------------------------------------------- phrases recorded beforehand
    def cache(self, text):
        conf = self.mouth_conf()
        if not conf:
            return None
        key = hashlib.sha1(json.dumps([conf["id"], conf["speed"], conf.get("ref_audio"), text]).encode()).hexdigest()[:20]
        return self.app.paths.data / "voice-cache" / f"{key}.pcm"

    def unrecorded(self):
        return [t for ts in PHRASES.values() for t in ts if not self.cache(t).exists()]

    def record_phrases(self):
        """Has the mouth record what is missing, one phrase at a time and only while it has nothing to say."""
        s = self.session
        if not self.mouth or self.recording or not self.mouth.ready.is_set() or (s and (s.head <= s.n or s.phase in ("hearing", "thinking"))):
            return
        folder = self.app.paths.data / "voice-cache"
        folder.mkdir(exist_ok=True)
        text = next(iter(self.unrecorded()), None)
        if text:
            self.recording = True
            self.mouth.tell(do="say", n=10**9, text=spell_english(text), keep=str(self.cache(text)))
            return
        files = sorted(folder.glob("*.pcm"), key=lambda p: p.stat().st_mtime, reverse=True)
        for old in files[200:]:
            old.unlink(missing_ok=True)

    def phrase(self, kind):
        options = PHRASES[kind]
        i = self.used[kind] = (self.used.get(kind, -1) + 1) % len(options)
        return options[i]

    # ---------------------------------------------------------------- what the processes say
    def on_ear(self, worker, msg, _sound):
        if worker is not self.ear or not msg:
            return
        if msg["event"] == "learned":
            fut = self.waiting_learn.pop(msg.get("id"), None)
            if fut and not fut.done():
                fut.set_result(msg)
        elif self.session:
            self.session.on_ear(msg)

    def on_mouth(self, worker, msg, sound):
        if worker is not self.mouth:
            return
        self.mouth_quiet = time.monotonic()
        if msg and (msg.get("kept") or msg.get("n") == 10**9 or msg["event"] in ("ready", "gone")):
            self.recording = False
        if self.session:
            self.session.on_mouth(msg, sound)
        if msg and msg["event"] != "gone":
            self.record_phrases()

    def on_bus(self, event):
        s = self.session
        if s and s.open:
            s.on_bus(event)
        if event.get("kind") in ("settings_changed", "sound_changed") and self.ear:
            self.ear.tell(do="set", spellings=self.set("voice_spellings"))
            if self.mouth:
                self.mouth.tell(do="set", speed=self.set("voice_speed"))

    # ---------------------------------------------------------------- teaching the wake phrase
    async def learn(self, audio):
        """How the ear writes "Hey Kimi" in this voice; a new way of writing it is kept."""
        from .voice_worker import wake_match
        ear = await self.need_ear()
        await asyncio.wait_for(ear.ready.wait(), 60)
        if ear.failed:
            raise ValueError(f"The ear could not start: {ear.failed}")
        fut = asyncio.get_running_loop().create_future()
        key = f"l{time.monotonic()}"
        self.waiting_learn[key] = fut
        ear.tell(do="learn", id=key, audio=str(audio))
        got = await asyncio.wait_for(fut, 60)
        if not self.session:
            asyncio.get_running_loop().call_later(60, lambda: None if self.session or not self.ear else asyncio.ensure_future(self._drop_ear()))
        text = " ".join(words(got["text"]))
        known = wake_match(got["text"], self.set("voice_spellings")) is not None
        added = False
        if text and not known and 1 <= len(text.split()) <= 4 and len(text) >= 5:
            self.db.set_setting("voice_spellings", [*self.set("voice_spellings"), text][-12:])
            self.app.bus.publish("settings_changed")
            added = True
        return {"heard": got["text"], "known": known or bool(got["spotted"]), "added": added, "spellings": self.set("voice_spellings"),
                "too_long": bool(text) and len(text.split()) > 4}

    async def _drop_ear(self):
        if self.ear and not self.session:
            e, self.ear = self.ear, None
            await e.stop()

    # ---------------------------------------------------------------- the window's connection
    async def serve(self, socket, awake=False):
        if self.session:
            await self.session.close("another window is listening now")
        s = self.session = Session(self, socket)
        try:
            await s.run(awake)
        finally:
            await s.close()
            if self.session is s:
                self.session = None
                await self._drop_ear()


class Session:
    def __init__(self, live, socket):
        self.live, self.app, self.db, self.socket = live, live.app, live.db, socket
        self.open, self.phase, self.stay = True, "", False       # stay: opened by hand, it does not fall asleep soon
        self.chat_id, self.page = None, {}
        self.chat_at = 0.0
        self.n, self.texts, self.pieces, self.ended, self.head = 0, {}, {}, set(), 1
        self.playing, self.heard_until = 0, 0
        self.turn, self.asking, self.last = None, None, []
        self.queue = asyncio.Queue(maxsize=4000)
        self.tasks = set()
        self.sleeper = self.preload = None
        self.talked_at = 0.0
        self.spare = None                                 # a chat made ready at "Hey Kimi" that nothing was said in yet
        self.order = asyncio.Lock()

    # ---------------------------------------------------------------- the socket
    def send(self, **data):
        self.put(data)

    def put(self, item):
        if self.open:
            try:
                self.queue.put_nowait(item)
            except asyncio.QueueFull:
                pass

    async def writer(self):
        while True:
            item = await self.queue.get()
            if isinstance(item, bytes):
                await self.socket.send_bytes(item)
            else:
                await self.socket.send_text(json.dumps(item, ensure_ascii=False))

    def spawn(self, work):
        t = asyncio.ensure_future(work)
        self.tasks.add(t)

        def done(x):
            self.tasks.discard(x)
            if not x.cancelled() and x.exception():
                self.app.log(f"voice: {type(x.exception()).__name__}: {x.exception()}")
        t.add_done_callback(done)
        return t

    async def run(self, awake):
        writer = asyncio.ensure_future(self.writer())
        try:
            ear = await self.live.need_ear()
            self.send(type="hello", phase="starting")
            self.spawn(self.start(ear, awake))
            while True:
                m = await self.socket.receive()
                if m["type"] == "websocket.disconnect":
                    break
                if m.get("bytes") is not None:
                    if self.live.ear:
                        self.live.ear.sound(m["bytes"])
                elif m.get("text"):
                    try:
                        self.told(json.loads(m["text"]))
                    except (ValueError, KeyError, TypeError) as exc:
                        self.send(type="trouble", text=str(exc)[:200])
        except ValueError as exc:
            self.send(type="failed", text=str(exc))
            await asyncio.sleep(0.2)
        finally:
            self.open = False
            writer.cancel()

    async def start(self, ear, awake):
        await ear.ready.wait()
        if ear.failed:
            self.send(type="failed", text=f"Listening could not start: {ear.failed[:200]}")
            return
        if awake:
            self.wake(by_hand=True)
        else:
            self.to("asleep")
            if self.live.voice() and self.live.unrecorded():      # so that the first "Yes?" is ready
                self.live.need_mouth()

    async def close(self, why=""):
        if why:
            self.send(type="closed", text=why)
            await asyncio.sleep(0.1)
        self.open = False
        self.drop_spare()
        for t in list(self.tasks):
            t.cancel()
        if self.sleeper:
            self.sleeper.cancel()
        try:
            await self.socket.close()
        except (RuntimeError, ConnectionError):
            pass

    def told(self, m):
        """What the window says."""
        kind = m.get("type")
        if kind == "page":
            self.page = {"page": m.get("page"), "id": m.get("id")}
        elif kind == "wake":
            self.wake(by_hand=True)
        elif kind == "sleep":
            self.sleep()
        elif kind == "playing":
            self.playing = int(m["n"])
            self.tell_said()
        elif kind == "silent":
            self.heard_until = int(m.get("n") or 0)
            self.spawn(self.fell_silent())
        elif kind == "stop":
            self.cut(cancel=True)
        elif kind == "say":                               # typed into the conversation, or a test
            self.spawn(self.handle(str(m["text"])))

    # ---------------------------------------------------------------- phases
    def to(self, phase):
        if phase == self.phase:
            return
        self.phase = phase
        if self.live.ear:
            self.live.ear.tell(do="set", mode="asleep" if phase == "asleep" else "awake")
        self.send(type="phase", phase=phase, chat_id=self.chat_id)
        if self.sleeper:
            self.sleeper.cancel()
            self.sleeper = None
        if phase == "listening":
            wait = max(3, float(self.live.set("voice_follow_seconds") or 12)) * (5 if self.stay or self.asking else 1)
            self.live.record_phrases()
            self.sleeper = asyncio.get_running_loop().call_later(wait, self.sleep)

    def wake(self, by_hand=False, how=""):
        self.stay = by_hand
        self.talked_at = time.monotonic()
        self.live.need_mouth()
        self.to("listening" if by_hand else "hearing")
        self.send(type="woke", by_hand=by_hand, how=how)
        self.warm()

    def sleep(self):
        if self.phase in ("speaking", "thinking") and not self.stay:
            return
        self.stay = False
        self.drop_spare()
        self.to("asleep")

    def drop_spare(self):
        cid, self.spare = self.spare, None
        if cid and not self.db.one("SELECT id FROM messages WHERE chat_id=? LIMIT 1", (cid,)):
            self.db.delete("chats", cid)
            if self.chat_id == cid:
                self.chat_id = None

    def loading(self):
        mid = self.live.model(self.chat())
        return bool(mid) and not is_cloud(mid) and not self.app.runtime.is_loaded(mid)

    def warm(self):
        """Load the model now, while the user is still talking."""
        mid = self.live.model(self.chat())
        if not mid or is_cloud(mid) or (self.preload and not self.preload.done()) or \
                (self.turn and not self.turn["done"]) or (self.app.runtime.is_loaded(mid) and self.chat() and time.monotonic() - self.chat_at < 600):
            return

        async def work():
            """Load the model and have it read the conversation's instructions and tools: what it has read, the
            answer does not wait for."""
            from .runner import Turn
            turn = None
            try:
                if not self.chat() or self.chat()["id"] == self.spare:
                    chat = self.choose_chat(quiet=True)
                    self.chat_id, self.chat_at = chat["id"], time.monotonic()
                turn = Turn(self.app, self.chat()["id"], {"id": "", "kind": "chat", "payload": {"voice": {}}})
                turn.emit = lambda *a, **k: None          # nobody asked for anything yet: the window shows nothing
                if turn.auto:
                    turn.model_id = mid
                turn.new_ctx()
                await turn.hold_model()
                tools = await turn.build_tools()
                await self.app.llm.prepare(turn.server, [{"role": "system", "content": turn.system_prompt(tools)},
                                                         {"role": "user", "content": "Hello"}], [t.schema() for t in tools])
            except Exception as exc:                      # noqa: BLE001 — the reply will meet it and say so
                self.app.log(f"voice: getting {mid} ready: {type(exc).__name__}: {exc}")
            finally:
                if turn:
                    await turn._safe_drop()
        self.preload = self.spawn(work())

    # ---------------------------------------------------------------- the ear
    def on_ear(self, m):
        e = m["event"]
        if e == "gone":
            self.send(type="failed", text="Listening stopped" + (f": {m['error'][:200]}" if m.get("error") else ""))
        elif e == "speech":
            if self.phase == "listening":
                self.to("hearing")
            elif m.get("over") and self.live.set("voice_interrupt"):
                self.send(type="duck")
        elif e == "wake":
            self.wake(how=m.get("how"))
        elif e == "partial":
            if self.phase != "asleep":
                self.talked_at = time.monotonic()
                self.send(type="heard", text=m["text"], final=False)
        elif e == "carry_on":
            self.send(type="unduck")
            if self.phase == "hearing":
                self.to("listening" if self.asking else "thinking" if self.turn and not self.turn["done"] else "listening")
        elif e == "interrupt":
            if self.live.set("voice_interrupt"):
                self.cut()
        elif e == "utterance":
            if self.phase == "speaking" and not self.live.set("voice_interrupt"):
                self.send(type="unduck")
                return
            self.talked_at = time.monotonic()
            if m["text"]:
                self.send(type="heard", text=m["text"], final=True)
            self.spawn(self.handle(m["text"], woken=m.get("woken")))

    # ---------------------------------------------------------------- the mouth
    def say(self, text, kind=None):
        """Queue something to say. Recorded phrases need no mouth; the rest waits for it."""
        text = text.strip()
        if not text or not self.open:
            return
        self.n += 1
        n = self.n
        self.texts[n] = text
        self.pieces[n] = []
        file = self.live.cache(text)
        if file and file.exists():
            data = file.read_bytes()
            self.pieces[n] = [struct.pack(">I", n) + data[i:i + 48000] for i in range(0, len(data), 48000)]
            self.ended.add(n)
        else:
            mouth = self.live.need_mouth()
            if not mouth:
                self.ended.add(n)
            else:
                async def ask():
                    await mouth.ready.wait()
                    if mouth.failed:
                        self.ended.add(n)
                        self.pass_on()
                    elif n >= self.head:
                        mouth.tell(do="say", n=n, text=spell_english(text), speed=self.live.set("voice_speed"))
                self.spawn(ask())
        if kind != "aside":
            self.last = [*self.last, text][-12:]
        self.send(type="say", n=n, text=text, aside=kind == "aside")
        self.tell_said()
        self.to("speaking")
        self.pass_on()

    def aside(self, kind):
        self.say(self.live.phrase(kind), "aside")

    def pass_on(self):
        """Sound leaves in the order it was asked for, although recorded phrases are ready at once."""
        while self.head <= self.n:
            for p in self.pieces.get(self.head, []):
                self.put(p)
            self.pieces[self.head] = []
            if self.head not in self.ended:
                return
            self.send(type="said", n=self.head)
            self.pieces.pop(self.head, None)
            self.head += 1

    def on_mouth(self, m, sound):
        if sound is not None:
            n = struct.unpack(">I", sound[:4])[0]
            if n in self.pieces and n >= self.head:
                self.pieces[n].append(sound)
                self.pass_on()
        elif m["event"] in ("said", "trouble") and m.get("n") in self.pieces:
            self.ended.add(m["n"])
            self.pass_on()
        elif m["event"] == "gone":
            for n in range(self.head, self.n + 1):
                self.ended.add(n)
            self.pass_on()

    def tell_said(self):
        """The ear is told what Kimi is saying, so that it knows its own voice when it hears it."""
        if self.live.ear:
            now = " ".join(self.texts.get(n, "") for n in range(max(1, self.playing - 1), min(self.n, self.playing + 2) + 1))
            self.live.ear.tell(do="set", said=now[-600:] or "-")

    async def fell_silent(self):
        if self.heard_until < self.n:
            return
        await asyncio.sleep(0.35)                         # the room, the loudspeaker and the microphone are behind
        if self.heard_until < self.n or not self.open:
            return
        if self.live.ear:
            self.live.ear.tell(do="set", said="")
        for n in [x for x in self.texts if x < self.n - 20]:
            self.texts.pop(n, None)
        if self.phase == "speaking":
            self.to("listening" if self.asking else "thinking" if self.turn and not self.turn["done"] else "listening")

    def cut(self, cancel=False):
        """Kimi stops talking, now."""
        t = self.turn
        spoken = " ".join(self.texts[n] for n in sorted(self.texts) if t and t["first"] <= n <= self.playing and self.texts[n] in t["said"])
        self.head = self.n + 1
        self.pieces.clear()
        if self.live.mouth:
            self.live.mouth.tell(do="stop", before=self.n + 1)
        if self.live.ear:
            self.live.ear.tell(do="set", said="")
        self.send(type="silence", n=self.n)
        if t:
            t["cut"] = True
            if t["said"]:
                t["heard"] = spoken
            if cancel or (not t["done"] and not t["tools"]):
                self.cancel_reply()
        self.to("hearing" if not cancel else "listening")

    def cancel_reply(self):
        t = self.turn
        if t and not t["done"]:
            jid = self.app.jobs.running_for_chat(t["chat_id"])
            if jid:
                self.app.jobs.cancel(jid)
                return True
        return False

    # ---------------------------------------------------------------- what was said → what happens
    def chat(self):
        cid = self.page.get("id") if self.page.get("page") == "chat" else self.chat_id
        return self.db.get("chats", cid) if cid else None

    def choose_chat(self, quiet=False):
        if not quiet:
            self.spare = None                             # it is used now
        chat = self.chat()
        fresh = time.monotonic() - self.chat_at < CHAT_KEEPS
        if chat and (self.page.get("page") == "chat" or fresh):
            return chat
        chat = self.app.create_chat(project_id=self.page.get("id") if self.page.get("page") == "project" else None, harness="voice",
                                    model=self.live.set("voice_model") or None, origin="user", thinking=False)
        if quiet:
            self.spare = chat["id"]
        else:
            self.app.bus.publish("chats_changed", project_id=chat.get("project_id"))
        return chat

    async def handle(self, text, woken=False):
        async with self.order:
            rest = wake_match(text, self.live.set("voice_spellings"))      # "Hey Kimi" said while awake
            woken = woken or rest is not None
            text = (text if rest is None else rest).strip()
            if not text:
                if woken:
                    self.aside("yes_loading" if self.loading() else "yes")
                else:
                    self.to("listening")
                return
            if self.asking and self.answer(text):
                return
            if self.command(text):
                return
            if not self.live.model(self.chat()):
                self.aside("no_model")
                return
            await self.post(text)

    def answer(self, text):
        """A yes or a no to an approval asked aloud."""
        ap_id, asked = self.asking
        ap = self.app.approvals.get(ap_id)
        if not ap or ap["future"].done():
            self.asking = None
            return False
        no, yes = NO.search(text), YES.match(text)
        if not no and not yes:
            if asked == 0 and len(words(text)) <= 4:
                self.asking = (ap_id, 1)
                self.aside("ask_again")
                return True
            return False
        self.asking = None
        ap["future"].set_result({"allow": bool(yes and not no), "always": False})
        self.aside("allowed" if yes and not no else "refused")
        return True

    def command(self, text):
        """What needs no model. Only whole sentences that can mean one thing; anything else is for the model."""
        t = " ".join(words(text))
        t = re.sub(r"^(?:please|kimi|ok|okay|hey|so|now|can you|could you|would you)\s+(?=\w)", "", t)
        t = re.sub(r"\s+(?:please|kimi|now|for me|thanks|thank you)$", "", t)
        if re.fullmatch(r"(?:good ?bye|bye(?: bye)?|go to sleep|that's all|that is all|that will be all|stop listening|good ?night)", t):
            self.aside("sleep")
            self.stay = False
            self.turn = self.turn if self.turn and not self.turn["done"] else None
            asyncio.get_running_loop().call_later(3, lambda: self.to("asleep") if self.open and self.phase in ("listening", "speaking") else None)
            return True
        if HALT.match(text) and len(t.split()) <= 4:
            stopped = self.cancel_reply() if not re.match(r"(?:wait|hold on|hang on|one moment|just a)", t) else False
            if stopped:
                self.aside("stopped")
            else:
                self.to("listening")
            return True
        m = re.fullmatch(r"(?:open|show|show me|go to|take me to|switch to)\s+(.+)", t)
        if m:
            from .tools.control import find_page, page_name
            page = find_page(m.group(1))
            if page:
                self.app.bus.publish("open_page", page=page)
                self.say(f"Here is {page_name(page)}.")
                return True
        if re.fullmatch(r"(?:what time is it|what's the time|what is the time|tell me the time)", t):
            at = datetime.now()
            self.say(f"It's {at.strftime('%I').lstrip('0')} {at.strftime('%M') if at.minute > 9 else 'oh ' + str(at.minute) if at.minute else ''} {at.strftime('%p')}.".replace("  ", " "))
            return True
        if re.fullmatch(r"(?:what day is it(?: today)?|what's the date(?: today)?|what is the date(?: today)?|what's today's date)", t):
            at = datetime.now()
            self.say(f"It's {at.strftime('%A')}, {at.strftime('%B')} {at.day}, {at.year}.")
            return True
        if re.fullmatch(r"(?:what's|what is|what are you|is anything|is there anything) (?:running|working|doing|working on|you doing|you working on|going on)(?: right(?: now)?| now)?", t):
            from .tools.control import working
            rows = working(self.app)
            self.say("Nothing is running." if not rows else f"{'One thing is' if len(rows) == 1 else str(len(rows)) + ' things are'} running: "
                     + ", ".join(str(r["title"])[:60] for r in rows[:3]) + ".")
            return True
        if re.fullmatch(r"(?:repeat that|say that again|repeat|what did you say|come again|again)", t) and self.last:
            for line in self.last[-4:]:
                self.say(line, "aside")
            return True
        m = re.fullmatch(r"(?:speak|talk)(?: a (?:bit|little))? (slower|faster)|(slow down|speed up)", t)
        if m:
            from .tools.control import set_value
            up = (m.group(1) or m.group(2)) in ("faster", "speed up")
            v = min(1.6, max(0.7, float(self.live.set("voice_speed") or 1) + (0.15 if up else -0.15)))
            set_value(self.app, "voice_speed", v)
            self.say("How is this?")
            return True
        return False

    async def post(self, text):
        before = self.turn
        if before and before["cut"] and not before["done"] and not before["tools"]:
            for _ in range(60):                           # the reply that was interrupted is ending
                if not self.app.jobs.running_for_chat(before["chat_id"]):
                    break
                await asyncio.sleep(0.05)
        chat = self.choose_chat()
        self.chat_id, self.chat_at = chat["id"], time.monotonic()
        payload = {"voice": {"heard": before["heard"][-400:]} if before and before["cut"] and before["heard"] is not None else {}}
        busy = self.app.jobs.running_for_chat(chat["id"])
        self.last = []
        if not busy:
            self.turn = {"chat_id": chat["id"], "at": time.monotonic(), "first": self.n + 1, "speech": Speech(), "said": [], "tools": 0,
                         "worked": False, "done": False, "cut": False, "heard": None, "asides": set(), "aside_at": 0.0}
        else:                                             # handed to the agent at work; its answer is still to come
            self.turn["cut"] = False
        self.to("thinking")
        self.send(type="sent", chat_id=chat["id"], text=text, steered=bool(busy))
        try:
            self.app.post_message(chat["id"], text, mode="steer", payload=payload)
        except ValueError as exc:
            self.turn["done"] = True
            self.say(str(exc))
            return
        if busy:
            self.aside("working")
        else:
            self.spawn(self.companion(self.turn))

    async def companion(self, t):
        """Says something while nothing is heard: that the model is loading, that it thinks, that work goes on."""
        if not self.live.set("voice_waiting"):
            return
        was_loading = False

        def once(kind):
            if kind not in t["asides"] and self.phase == "thinking" and not t["said"] and not t["cut"]:
                t["asides"].add(kind)
                t["aside_at"] = time.monotonic()
                self.aside(kind)
        await asyncio.sleep(0.25)
        while self.open and self.turn is t and not t["done"] and not t["cut"] and not t["said"]:
            if self.app.jobs.waiting_for(t["chat_id"]):   # for the user's yes or no: nothing to announce
                t["aside_at"] = time.monotonic()
                await asyncio.sleep(0.25)
                continue
            waited, since = time.monotonic() - t["at"], time.monotonic() - max(t["at"], t["aside_at"])
            loading = self.loading() and not t["worked"]
            if loading:
                was_loading = True
                once("loading")
                if "loading" in t["asides"] and since > 14:
                    once("loading_more")
            elif was_loading and since > 5:
                once("loaded")
            elif t["worked"]:
                if since > 1.5:
                    once("working")
                if "working" in t["asides"] and since > 20:
                    once("working_more")
            elif waited > 2.2 and since > 2.2 and not was_loading:
                once("thinking")
            if waited > 75 and since > 15 and "long" not in t["asides"]:
                once("long")
                t["announce"] = True
                await asyncio.sleep(4)
                if self.phase in ("thinking", "listening") and not self.stay:
                    self.to("asleep")
                return
            await asyncio.sleep(0.25)

    # ---------------------------------------------------------------- what happens in the chat → what is said
    def on_bus(self, e):
        kind, t = e.get("kind"), self.turn
        if kind == "notify" and e.get("level") in ("done", "action") and self.live.set("voice_announce") \
                and self.talked_at and time.monotonic() - self.talked_at < 7200 and (not t or e.get("chat_id") != t["chat_id"]) \
                and self.phase in ("asleep", "listening") and not e.get("approval_id"):
            asleep = self.phase == "asleep"
            self.say(f"{e.get('title') or ''}. {str(e.get('body') or '')[:120]}")
            if asleep:
                self.stay = False
            return
        if kind != "chat" or not t or e.get("chat_id") != t["chat_id"]:
            return
        what = e.get("type")
        if what in ("approval", "agent_approval"):
            return self.ask(e)
        if what in ("approval_done", "agent_approval_done"):
            if self.asking and self.asking[0] == e.get("approval_id"):
                self.asking = None
            return None
        if what == "tool_call":
            t["tools"] += 1
            t["worked"] = True
        elif what == "tool_result":
            t["tools"] = max(0, t["tools"] - 1)
        elif what == "error":
            t["error"] = str(e.get("text") or "")
        elif what == "assistant_end":
            t["done"], t["tools"] = True, 0
            if t["cut"]:
                return None
            for line in t["speech"].finish():
                self.speak_answer(t, line)
            if not t["said"]:
                if t.get("error"):
                    self.say(t["error"] if len(t["error"]) < 160 else self.live.phrase("problem"))
                elif not (e.get("meta") or {}).get("stopped"):
                    self.aside("problem")
            if self.phase == "thinking":
                self.to("listening")
        elif what in ("token", "text_replace") and not t["cut"]:
            for line in t["speech"].add(e.get("text") or "") if what == "token" else t["speech"].replace(e.get("text") or ""):
                self.speak_answer(t, line)
        return None

    def speak_answer(self, t, line):
        t["said"].append(line)
        self.say(line)

    def ask(self, e):
        ap = self.app.approvals.get(e.get("approval_id")) or {}
        self.live.need_mouth()
        what = Speech.clean(str(e.get("description") or e.get("label") or "a change"))[:180].rstrip(".")
        if ap.get("always_asks"):
            self.say("I need your approval.")
            self.say(f"{what}.")
            self.aside("confirm")
            return
        self.asking = (e.get("approval_id"), 0)
        self.say("I'd like to do this.")                  # in pieces: the first is heard while the next is made
        for part in [x for x in re.split(r"(?<=[.:;])\s+", what) if x.strip()]:
            self.say(part)
        self.say("Shall I go ahead?")
