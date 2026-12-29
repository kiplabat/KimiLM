"""2.61.0: talking with Kimi. What needs judgement (is this "Hey Kimi"? is it an interruption? how is an answer cut into
phrases?), then conversations with a running engine, with stand-ins for the ear, the mouth and the model.

    cd engine && python -m pytest -q tests/test_voice.py
With KIMILM_VOICE_MODELS=<folder with the unpacked models> the real ear and mouth are tried too.
"""
import json
import os
import struct
import sys
import time
from pathlib import Path

import pytest
from test_apps import free_port
from websockets.exceptions import ConnectionClosed, InvalidStatus
from websockets.sync.client import connect

from kimilm.live import Speech
from kimilm.tools import control
from kimilm.voice_worker import AGREE, HALT, OPEN, is_echo, wake_match, without_call

HERE = Path(__file__).resolve().parent


# ------------------------------------------------------------------------------------------------------------ judgement
@pytest.mark.parametrize("heard,rest", [
    ("Hey Kimi, what is the time?", "what is the time?"), ("Hey, Keemie, stop.", "stop."), ("Hey Kimmy.", ""), ("Akimi what is", "what is"),
    ("OK Kimi.", ""), ("hey kymie", ""), ("Hey, Kimi's", ""), ("Hey kami, open the door", "open the door")])
def test_the_wake_phrase_in_the_ways_it_is_written(heard, rest):
    assert wake_match(heard) == rest


@pytest.mark.parametrize("heard", ["Hey Jimmy, are you coming?", "They keep me waiting.", "Hey, can we meet at three?", "The kimono is hanging.", "Hey Siri, play a song.",
                                   "He gave me the key.", "Hey, give me that.", "Hey, come here.", "Hey, call me.", "", "Okay, tell me."])
def test_what_is_not_the_wake_phrase(heard):
    assert wake_match(heard) is None


def test_no_word_of_the_request_is_lost_with_the_wake_phrase():
    assert without_call("Tell me a long story.") == "Tell me a long story." and without_call("Hey, tell me a story") == "tell me a story"
    assert without_call("Hey Keenan, what is this?") == "what is this?" and without_call("Hey") == ""


def test_a_taught_way_of_saying_it_and_only_at_the_start():
    assert wake_match("Hey can me, open that", ["hey can me"]) == "open that" and wake_match("I say hey can me", ["hey can me"]) is None


def test_kimis_own_voice_is_not_an_interruption():
    said = "The weather in Nairobi is warm today, with a light wind from the east."
    assert is_echo("the weather in Nairobi is", said) and is_echo("is warm today with a light", said)
    assert is_echo("It's 20 past 9 in", "It's twenty past nine in the evening.") and is_echo("Mount kiwi monjaro is", "Mount Kilimanjaro is high.")
    assert not is_echo("no I meant the weather in Mombasa tomorrow please", said) and not is_echo("stop", said) and not is_echo("", said)


def test_stop_agreement_and_a_sentence_that_goes_on():
    assert all(HALT.match(t) for t in ("Stop.", "Wait, no", "No, stop!", "Kimi, hold on", "just a second"))
    assert not HALT.match("The bus stop is near") and all(AGREE.match(t) for t in ("Mhm.", "Uh-huh", "Yeah, okay.")) and not AGREE.match("Yeah but why")
    assert OPEN.search("remind me to") and OPEN.search("the red one and") and not OPEN.search("open the settings.") and not OPEN.search("Yes, please.")


def test_an_answer_is_cut_into_phrases_while_it_is_written():
    s, out = Speech(), []
    text = "Well, here it is: 3.5 million people, e.g. in Kisumu. **Bold** words and [a link](http://x.y/z).\n\n```python\nprint(1)\n```\n| a | b |\n- One thing\n- Two things 😀"
    for i in range(0, len(text), 3):
        out += s.add(text[i:i + 3])
    out += s.finish()
    assert out == ["Well, here it is:", "3.5 million people, e.g. in Kisumu.", "Bold words and a link.", "The code is on the screen.", "One thing", "Two things"]
    assert Speech().add('{"name": "web_search", "arguments": {}}. ') == []          # a tool call is not read out
    long = Speech()
    got = long.add("This sentence is said again and again. " * 60)
    assert got[-1] == "The rest is on the screen." and len(got) < 30 and long.finish() == []


def test_pages_and_settings_by_words(tmp_path):
    assert [control.find_page(x) for x in ("the settings", "scheduled tasks", "long running tasks", "audio", "my models page", "the moon")] == \
        ["settings", "schedules", "tasks", "sound", "models", None]
    from kimilm.db import DB
    import types
    app = types.SimpleNamespace(db=DB(tmp_path / "x.sqlite3"), bus=types.SimpleNamespace(publish=lambda *a, **k: None))
    assert control.set_value(app, "voice_follow_seconds", "30") == (30, "30") and app.db.setting("voice_follow_seconds") == 30
    assert control.set_value(app, "game_mode", "off") == (False, "off")
    for name, value in (("voice_speed", "9"), ("game_mode", "maybe"), ("unattended_auto_approve", "on"), ("local_checks", "off"), ("allow_python", "on"),
                        ("cloud_budget_monthly", "1000"), ("install_programs", "on"), ("cloud_privacy", "auto")):
        with pytest.raises(ValueError):                  # what protects the user cannot be loosened by talking
            control.set_value(app, name, value)


# ------------------------------------------------------------------------------------------------- a running engine
@pytest.fixture(scope="module")
def engine(tmp_path_factory):
    import subprocess
    import httpx
    from test_engine import tiny_gguf
    data = tmp_path_factory.mktemp("voice")
    llama = data / ("llama.cmd" if os.name == "nt" else "llama")
    llama.write_text(f'@"{sys.executable}" "{HERE / "fake_llama_server.py"}" %*\n' if os.name == "nt" else
                     f'#!/bin/sh\nexec "{sys.executable}" "{HERE / "fake_llama_server.py"}" "$@"\n')
    llama.chmod(0o755)
    env = {k: v for k, v in os.environ.items() if "proxy" not in k.lower()}
    env = {**env, "KIMILM_TOKEN": "t", "KIMILM_LLAMA_SERVER": str(llama), "KIMILM_SECRETS": "file",
           "KIMILM_VOICE_WORKER": str(HERE / "fake_voice_worker.py"), "KIMILM_SOUND_LIBRARY": "2.0.1", "KIMILM_DEV_API_PORT": str(free_port()),
           "KIMILM_NO_APP_PREVIEW_ON_START": "1", "KIMILM_PHONE_ADDRESS": "127.0.0.1"}
    stand = data / "bin"                                      # 2.63.0: programs of the computer that spoken requests use
    stand.mkdir()
    for name, body in (("pactl", 'case "$*" in *list*) echo \'[{"name": "speakers", "description": "Speakers", "volume": {"l": {"value_percent": "40%"}}, "mute": false}]\';; '
                                 '*get-default*) echo speakers;; esac'), ("gtk-launch", ""), ("busctl", "")):
        (stand / name).write_text(f'#!/bin/sh\necho "{name} $*" >> "{stand}/asked.txt"\n{body}\n')
        (stand / name).chmod(0o755)
    env["PATH"] = str(stand) + os.pathsep + env.get("PATH", "")
    proc = subprocess.Popen([sys.executable, "-m", "kimilm", "serve", "--port", "0", "--data-dir", str(data)], cwd=HERE.parent, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    for line in proc.stdout:
        if line.startswith("KIMILM_READY"):
            port = int(line.split()[1])
            break
    client = httpx.Client(base_url=f"http://127.0.0.1:{port}", headers={"Authorization": "Bearer t"}, timeout=30, trust_env=False)
    model = data / "slowload-Q4_K_M.gguf"
    tiny_gguf(model)
    assert client.post("/api/models/import", json={"path": str(model)}).status_code == 200
    from kimilm.db import DB
    db = DB(next(data.glob("*.sqlite*")) if list(data.glob("*.sqlite*")) else next(data.glob("*.db")))
    for key, role, family in (("moonshine-base-en", "ear", "moonshine"), ("wake-zipformer", "wake", "kws"), ("kokoro-v1", "tts", "kokoro")):
        db.insert("sound_models", {"id": key, "kind": "local", "role": role, "family": family, "name": key, "path": str(data), "added": key})
    yield {"client": client, "port": port, "data": data, "bin": stand}
    try:
        client.post("/api/shutdown")
    except httpx.HTTPError:
        pass
    proc.wait(20)


class Talk:
    """A window that plays at once what it is sent."""
    def __init__(self, engine, awake=1):
        self.ws = connect(f"ws://127.0.0.1:{engine['port']}/api/voice/live?token=t&awake={awake}", proxy=None)
        self.log, self.phase, self.last, self.hold = [], "", 0, False

    def read(self, until, seconds=20):
        end = time.time() + seconds
        while time.time() < end:
            try:
                m = self.ws.recv(timeout=0.2)
            except TimeoutError:
                m = None
            if isinstance(m, bytes):
                self.last = struct.unpack(">I", m[:4])[0]
                self.ws.send(json.dumps({"type": "playing", "n": self.last}))
                m = {"type": "sound", "n": self.last}
            elif m:
                m = json.loads(m)
                self.phase = m["phase"] if m["type"] == "phase" else self.phase
                if m["type"] == "said" and not self.hold:
                    self.ws.send(json.dumps({"type": "silent", "n": m["n"]}))
            if m:
                self.log.append(m)
                if until(m):
                    return m
        raise AssertionError(f"not seen; the last: {self.log[-12:]}")

    def said(self, *words, seconds=20):
        for m in self.log:
            if m["type"] == "say" and not m.get("used") and all(w.lower() in m["text"].lower() for w in words):
                m["used"] = True
                return m["text"]
        m = self.read(lambda m: m["type"] == "say" and all(w.lower() in m["text"].lower() for w in words), seconds)
        m["used"] = True
        return m["text"]

    def ear(self, event, **data):
        self.ws.send(json.dumps({"event": event, **data}).encode())

    def speak(self, text, **data):
        self.ear("speech", over=False)
        self.ear("utterance", text=text, seconds=1, more=False, **{"woken": False, **data})

    def quiet(self):
        self.read(lambda m: m["type"] == "phase" and m["phase"] == "listening") if self.phase != "listening" else None


def test_only_the_window_with_the_token_can_listen(engine):
    for path, headers in (("?token=wrong", {}), ("", {}), ("?token=t", {"Origin": "https://evil.example"})):
        with pytest.raises((InvalidStatus, ConnectionClosed)):
            connect(f"ws://127.0.0.1:{engine['port']}/api/voice/live{path}", additional_headers=headers, proxy=None).recv(timeout=5)


def test_hey_kimi_answers_before_the_model_is_there_then_does_what_is_said(engine):
    c = engine["client"]
    s = c.get("/api/voice").json()
    assert s["ready"] and s["wake_ready"] and not s["missing"] and s["settings"]["voice_wake"] is False
    t = Talk(engine, awake=0)
    t.read(lambda m: m.get("phase") == "asleep")
    for _ in range(100):                                 # the phrases are recorded while nobody talks
        if c.get("/api/voice").json()["phrases_ready"]:
            break
        time.sleep(0.1)
    t.ear("speech", over=False)
    t.ear("wake", how="text")
    t.ear("utterance", text="", seconds=1, woken=True, more=False)
    began = time.time()
    assert "getting the model ready" in t.said("Yes?") and time.time() - began < 1.5
    t.speak("tell me a long story")
    t.said("loading the model")
    t.said("small fox")                                  # and the answer itself, while it is being written
    chat = t.read(lambda m: True) and next(m for m in t.log if m["type"] == "sent")["chat_id"]
    assert not any(x["role"] == "assistant" for x in c.get(f"/api/chats/{chat}").json()["messages"])
    # agreement does not stop it; a word against it does, and the next message says what was heard
    t.ear("speech", over=True)
    t.ear("carry_on", why="agree")
    t.read(lambda m: m["type"] == "unduck")
    t.ear("speech", over=True)
    t.ear("interrupt", text="wait")
    t.read(lambda m: m["type"] == "silence")
    t.speak("what did I miss")
    assert t.said("Interrupted") == "Interrupted."
    msgs = c.get(f"/api/chats/{chat}").json()["messages"]
    assert msgs[1]["meta"]["stopped"] and "ten" not in msgs[1]["content"] and msgs[2]["content"] == "what did I miss"
    assert c.get(f"/api/chats/{chat}").json()["harness"] == "voice"
    # no model for this
    t.quiet()
    t.speak("Open the settings, please")
    assert t.said("Here is Settings")
    assert not any(m["type"] == "sent" for m in t.log[-3:])
    t.quiet()
    t.speak("goodbye")
    t.said("when you need me")
    t.read(lambda m: m.get("phase") == "asleep")
    t.ws.close()


def test_the_lips_come_with_the_sound_in_the_same_order(engine):
    t = Talk(engine)
    t.quiet()
    t.speak("tell me a long story")
    t.said("small fox")
    n = next(m["n"] for m in t.log if m["type"] == "say" and "small fox" in m["text"])
    t.read(lambda m: m["type"] == "said" and m["n"] == n)
    mine = [m["type"] for m in t.log if m.get("n") == n and m["type"] in ("lips", "sound", "said")]
    assert mine == ["lips", "sound", "said"] and next(m for m in t.log if m["type"] == "lips" and m["n"] == n)["rows"][1][1] == 10
    t.ws.send(json.dumps({"type": "stop"}))
    t.ws.close()


def test_work_is_started_after_a_spoken_yes_and_not_after_a_no(engine):
    c = engine["client"]
    t = Talk(engine)
    t.quiet()
    t.speak("Every morning tell me the news")
    t.said("Shall I go ahead?")
    t.quiet()
    t.speak("hmm what")
    t.said("yes, or a no")
    t.speak("no, don't")
    t.said("I won't")
    t.read(lambda m: m.get("phase") == "listening")
    assert not c.get("/api/schedules").json()["schedules"]
    t.speak("Every morning tell me the news")
    t.said("Shall I go ahead?")
    t.speak("Yes, please.")
    t.said("going ahead")
    for _ in range(50):
        rows = c.get("/api/schedules").json()["schedules"]
        if rows:
            break
        time.sleep(0.1)
    assert [r["name"] for r in rows] == ["Morning news"]
    t.quiet()
    t.speak("Start a long-running task, please: collect the prices")
    t.said("long-running task")
    t.said("Shall I go ahead?")
    t.speak("Yes")
    for _ in range(80):
        if c.get("/api/missions").json()["missions"]:
            break
        time.sleep(0.1)
    assert "collect the prices" in json.dumps(c.get("/api/missions").json()["missions"])
    t.quiet()
    t.speak("keep listening longer")
    t.read(lambda m: m["type"] == "sent")
    for _ in range(50):
        if c.get("/api/voice").json()["settings"]["voice_follow_seconds"] == 20:
            break
        time.sleep(0.1)
    assert c.get("/api/voice").json()["settings"]["voice_follow_seconds"] == 20
    t.ws.close()


def replies(c, chat, n, seconds=12):
    for _ in range(seconds * 10):
        msgs = c.get(f"/api/chats/{chat}").json()["messages"]
        if len(msgs) >= n and msgs[n - 1]["role"] == "assistant":
            return msgs
        time.sleep(0.1)
    raise AssertionError(msgs)


def test_what_is_said_goes_into_the_open_chat_and_a_spoken_turn_has_one_tool_for_all(engine):
    c = engine["client"]
    chat = c.post("/api/chats", json={"harness": "agent"}).json()["id"]
    t = Talk(engine)
    t.ws.send(json.dumps({"type": "page", "page": "chat", "id": chat}))
    t.quiet()
    t.speak("name your tools and look at the files of the project")
    t.read(lambda m: m["type"] == "sent" and m["chat_id"] == chat)
    t.said("TOOLS")
    names = replies(c, chat, 2)[1]["content"]
    assert "read_file" in names and "Tools not loaded" not in names
    # a name written wrongly is answered with the close ones, not with a failure; and others are found on asking
    t.quiet()
    t.speak("Kimi, wrong tool please")
    t.said("There is no tool")
    t.quiet()
    t.speak("Kimi, find another way for me")
    t.said("Tools:")
    t.ws.close()
    n = len(replies(c, chat, 6))                          # the last answer is saved a moment after it is heard
    c.post(f"/api/chats/{chat}/messages", json={"text": "name your tools again"})
    typed = replies(c, chat, n + 2)[-1]["content"]
    assert "run_python" in typed.split("||")[0] and "sound_volume" not in typed.split("||")[0]          # typed: as before


def test_teaching_the_wake_phrase(engine, tmp_path):
    c = engine["client"]
    said = lambda text: (tmp_path / "a.txt").write_text(text) and c.post("/api/voice/learn", json={"audio": str(tmp_path / "a.txt")}).json()   # noqa: E731
    mine = engine["data"] / "sound" / "uploads" / "take.webm"
    mine.parent.mkdir(parents=True, exist_ok=True)
    mine.write_text("Hey Kimi.")
    assert c.post("/api/voice/learn", json={"audio": str(mine)}).json()["known"] and not mine.exists()      # not kept
    assert said("Hey Kimi.")["known"] and not said("Hey Kimi.")["added"]
    r = said("Hey, can me")
    assert r["added"] and r["spellings"] == ["hey can me"] and said("Hey can me!")["known"]
    assert said("I would like to order a pizza with cheese")["too_long"] and c.get("/api/voice").json()["settings"]["voice_spellings"] == ["hey can me"]


@pytest.mark.skipif(not os.environ.get("KIMILM_VOICE_MODELS"), reason="KIMILM_VOICE_MODELS is not set")
def test_the_real_ear_and_mouth():
    import numpy as np
    import sherpa_onnx as so
    from kimilm import sound_worker as sw
    from kimilm import voice_worker as vw
    base = Path(os.environ["KIMILM_VOICE_MODELS"])

    class Log(list):
        def say(self, event, **data):
            self.append((event, data))
    log = Log()
    mouth = vw.Mouth(Log(), {"family": "kokoro", "dir": str(base / "kokoro-multi-lang-v1_0"), "sid": 3})
    ear = vw.Ear(log, {"vad": str(base / "silero_vad.onnx"), "wake": str(base / "sherpa-onnx-kws-zipformer-zh-en-3M-2025-12-20"),
                       "model": {"family": "moonshine", "dir": str(base / "sherpa-onnx-moonshine-base-en-quantized-2026-02-27")}})

    def hear(text, sid=3):
        c = so.GenerationConfig()
        c.sid, c.phoneme_codepoints = sid, [[ord(x) for x in mouth.sounds(text)]]
        a = mouth.tts.generate(text, c)
        x = np.concatenate([np.zeros(9000), sw.resample(np.asarray(a.samples, "float32"), 24000, 16000), np.zeros(32000)])
        x = x + np.random.default_rng(0).normal(0, 0.001, len(x))
        log.clear()
        for i in range(0, len(x), 1024):
            ear.hear((np.clip(x[i:i + 1024], -1, 1) * 32767).astype("<i2").tobytes())
        return [e for e, _ in log], next((d["text"] for e, d in log if e == "utterance"), None)
    ear.set({"mode": "asleep"})
    assert "wake" not in hear("Hey Jimmy, are you coming?")[0]
    events, text = hear("Hey Kimi, open the settings.")
    assert "wake" in events and text.lower().startswith("open the settings")
    said = "KimiLM described the households in Nairobi, and the weather is warm."
    ear.set({"mode": "awake", "said": said})
    assert "interrupt" not in hear(said)[0] and "interrupt" in hear("Stop.")[0]
