"""2.65.0: naming a song that is heard, the tempo, remixing, telling voices apart.

    cd engine && python -m pytest -q tests/test_music.py
With KIMILM_VOICE_MODELS=<folder with the unpacked models> the singing is taken from the tune and real voices are compared."""
import asyncio
import json
import os
import time
import types
from pathlib import Path

import numpy as np
import pytest
from test_voice import Talk, engine  # noqa: F401

from kimilm import music
from kimilm.db import DB
from kimilm.live import Live
from kimilm.sound_worker import read_audio, resample, write_wav
from kimilm.spoken import understand


def song(seed, secs=40, sr=22050):
    """A made-up song: chords, a melody with its own timbre and tuning, a drum; unlike any other seed."""
    r = np.random.default_rng(seed)
    n, step = secs * sr, 60 / r.uniform(70, 145)
    x = np.zeros(n + 3 * sr)
    root, w, w2, fade = 48 + r.uniform(0, 12), r.dirichlet(np.ones(7) * .8), r.dirichlet(np.ones(9) * .7), r.uniform(1, 6)
    scale = [0, 2, 4, 5, 7, 9, 11]
    chords = r.integers(0, 7, 4)
    for k in range(int(secs / step * 2)):
        t0, size = int(max(0, k * step / 2 + r.normal(0, .01)) * sr), int(step * sr * r.uniform(.5, 1.5))
        t = np.arange(size) / sr
        if k % 2 == 0:
            for c in (0, 2, 4):
                f = 440 * 2 ** ((root + scale[(chords[(k // 8) % 4] + c) % 7] - 69) / 12)
                x[t0:t0 + size] += .1 * sum(w[h - 1] * np.sin(2 * np.pi * f * h * t) for h in range(1, 8)) * np.exp(-t * fade / 2)
        f = 440 * 2 ** ((root + 12 + scale[r.integers(0, 7)] - 69) / 12)
        x[t0:t0 + size] += .25 * sum(w2[h - 1] * np.sin(2 * np.pi * f * h * t) for h in range(1, 10)) * np.exp(-t * fade)
        if k % 2 == 0:
            x[t0:t0 + 4000] += .5 * np.sin(2 * np.pi * 55 * np.arange(4000) / sr) * np.exp(-np.arange(4000) / 700)
    return x[:n].astype("float32"), 60 / step


@pytest.fixture(scope="module")
def library(tmp_path_factory):
    d = tmp_path_factory.mktemp("music")
    (d / "Music").mkdir()
    for i in range(8):
        write_wav(d / "Music" / f"Song {i}.wav", song(i)[0], 22050)
    say = lambda **k: None  # noqa: E731
    assert music.work({"do": "index", "index": str(d / "ix.npz"), "folders": [str(d / "Music")]}, say) == {"songs": 8}
    z = np.load(d / "ix.npz")
    return {"dir": d, "index": {k: z[k] for k in z.files}, "songs": json.loads((d / "ix.json").read_text())["songs"]}


def test_a_song_heard_through_a_room_is_named_and_an_unknown_one_is_not(library):
    r = np.random.default_rng(1)
    for i, s in enumerate(library["songs"]):
        x = read_audio(s["path"], 8000)[12 * 8000: 22 * 8000]
        x = x / x.std() * .05 + r.normal(0, .025, len(x)).astype("float32")             # ten seconds from the middle, with noise
        began = time.time()
        got = music.find(library["index"], x.astype("float32"))
        assert got and got[0]["song"] == i and time.time() - began < 1 and abs(got[0]["seconds"] - 12) < 1
    for i in range(50, 60):
        assert not music.find(library["index"], resample(song(i, 12)[0], 22050, 8000)[:80000])
    assert not music.find(library["index"], np.zeros(80000, "float32")) and not music.find(library["index"], r.normal(0, .05, 80000).astype("float32"))


def test_only_what_changed_is_read_again(library):
    d = library["dir"]
    write_wav(d / "Music" / "New one.wav", song(20)[0], 22050)
    seen = []
    assert music.work({"do": "index", "index": str(d / "ix.npz"), "folders": [str(d / "Music")]}, lambda **k: seen.append(k["text"])) == {"songs": 9} and seen == ["New one.wav"]
    z = np.load(d / "ix.npz")
    names = [s["path"] for s in json.loads((d / "ix.json").read_text())["songs"]]
    got = music.find({k: z[k] for k in z.files}, read_audio(d / "Music" / "New one.wav", 8000)[80000:160000])
    assert Path(names[got[0]["song"]]).name == "New one.wav"
    (d / "Music" / "New one.wav").unlink()


def test_tempo_and_changing_it_without_the_pitch(tmp_path):
    for seed in (2, 3, 5):
        x, bpm = song(seed)
        got, times = music.beats(x, 22050)
        assert min(abs(got / bpm - k) for k in (.5, 1, 2)) < 0.03 and len(times) > 20, (got, bpm)
    tone = np.repeat((.4 * np.sin(2 * np.pi * 440 * np.arange(44100 * 4) / 44100)).astype("float32")[:, None], 2, 1)
    high = lambda x: int(np.argmax(np.abs(np.fft.rfft(x[44100:88200, 0]))))  # noqa: E731
    for tempo, pitch in ((1.25, 0), (1, 3), (.8, -2)):
        y = music.stretched(tone, 44100, tempo, pitch)
        assert abs(len(y) / 44100 - 4 / tempo) < 0.08 and abs(high(y) - 440 * 2 ** (pitch / 12)) < 4


def test_a_remix_has_the_tempo_of_its_style(library, tmp_path):
    path = library["songs"][3]["path"]
    out = music.work({"do": "remix", "path": path, "stems": str(tmp_path / "s"), "out": str(tmp_path), "name": "x", "bpm": 124, "beat": "house"}, lambda **k: None)
    assert Path(out["path"]).stat().st_size > 50_000 and 85 < out["bpm"] < 180
    slow = music.work({"do": "remix", "path": path, "stems": str(tmp_path / "s"), "out": str(tmp_path), "name": "y", **music.STYLES["slowed"]}, lambda **k: None)
    assert abs(slow["seconds"] - 40 / .85) < 0.5
    assert all(set(s.get("effects") or []) <= set(music.EFFECTS) and s.get("beat", "house") in music.BEATS for s in music.STYLES.values())
    assert all(len(row) in (0, 16) for b in music.BEATS.values() for row in b)


def test_whose_voice_it_is(tmp_path):
    r = np.random.default_rng(0)
    unit = lambda v: [float(x) for x in v / np.linalg.norm(v)]  # noqa: E731
    a, b = unit(r.normal(size=192)), unit(r.normal(size=192))
    live = types.SimpleNamespace(db=DB(tmp_path / "x.sqlite3"))
    live.people = lambda: Live.people(live)
    live.db.set_setting("voice_people", {"Labatt": {"v": a, "n": 3}, "Achieng": {"v": b, "n": 2}})
    near = unit(np.array(a) + r.normal(size=192) * 0.05)
    assert Live.who(live, near)[0] == "Labatt" and Live.who(live, b) == ("Achieng", 1.0) and Live.who(live, unit(r.normal(size=192)))[0] == "" and Live.who(live, None) == ("", 0.0)
    both = unit(np.array(a) + np.array(b))
    assert Live.who(live, both)[0] == ""                    # as like one as the other: no guess


@pytest.mark.parametrize("text,tool,args", [
    ("Kimi, what song is this?", "what_song", {}), ("What's playing?", "what_song", {}), ("Who is talking?", "who_is_talking", {}), ("Do you know who I am?", "who_is_talking", {"me": True}),
    ("Remember my voice, my name is Labatt", "remember_voice", {"name": "Labatt"}), ("Separate the singing from the tune", "split_song", {"song": ""}),
    ("Remove the vocals from Suzanna", "remix_song", {"song": "Suzanna", "style": "karaoke"}), ("Remix it into afrobeat", "remix_song", {"song": "it", "style": "afrobeat"}), ("Remix Suzanna", "remix_song", {"song": "Suzanna"})])
def test_the_words_for_music(text, tool, args):
    do = understand(text)
    assert do and (do.tool, do.args) == (tool, args)
    assert understand("Remember my voice").tool == "say" and understand("Who is Bishal") is None and understand("What is that?") is None


def test_the_song_a_player_plays_is_known_at_once(tmp_path, monkeypatch):
    if os.name == "nt":
        pytest.skip("the media session of Windows")
    from kimilm import devices

    async def sh(argv, timeout=0, app=None):
        if "list" in argv:
            return 0, "org.mpris.MediaPlayer2.vlc 1234 vlc labatt :1.77 -\n"
        return 0, ('{"type":"s","data":"Playing"}\n{"type":"a{sv}","data":{"xesam:title":{"type":"s","data":"Suzanna"},"xesam:artist":{"type":"as","data":["Sauti Sol"]},'
                   '"xesam:url":{"type":"s","data":"file:///home/l/Music/Suz%20anna.mp3"}}}\n')
    monkeypatch.setattr(devices, "sh", sh)
    monkeypatch.setattr("sys.platform", "linux")
    m = music.Music(types.SimpleNamespace(db=None))
    assert asyncio.run(m.playing()) == [{"title": "Suzanna", "artist": "Sauti Sol", "player": "vlc", "path": "/home/l/Music/Suz anna.mp3"}]


def test_a_remix_by_voice(engine, library):  # noqa: F811
    c = engine["client"]
    c.put("/api/settings", json={"music_folders": [str(library["dir"] / "Music")]})
    assert c.post("/api/music/learn").json()["indexing"]
    for _ in range(300):
        s = c.get("/api/voice").json()["music"]
        if s["songs"] and not s["indexing"]:
            break
        time.sleep(0.1)
    assert s["songs"] == 8
    t = Talk(engine)
    t.quiet()
    t.speak("Make a slowed version of song 3")
    assert "Song 3, slowed" in t.said("Here is", seconds=40)
    t.quiet()
    t.speak("a bit slower")
    t.said("remixed", seconds=40)
    chat = next(m for m in reversed(t.log) if m["type"] == "sent")["chat_id"]
    steps = [s for m in c.get(f"/api/chats/{chat}").json()["messages"] for s in (m["meta"].get("steps") or []) if s.get("media")]
    assert len(steps) == 2 and Path(steps[0]["media"][0]["path"]).exists()
    t.ws.close()


@pytest.mark.skipif(not os.environ.get("KIMILM_VOICE_MODELS"), reason="KIMILM_VOICE_MODELS is not set")
def test_the_singing_from_the_tune_and_real_voices(tmp_path):
    base = Path(os.environ["KIMILM_VOICE_MODELS"])
    job = {"path": str(base / "qi-feng-le-zh.wav"), "stems": str(tmp_path / "s"), "model": str(base / "sherpa-onnx-spleeter-2stems-int8"), "out": str(tmp_path), "name": "x"}
    began = time.time()
    out = music.work({**job, "do": "split"}, lambda **k: None)
    assert len(out["files"]) == 2 and time.time() - began < out["seconds"]                     # faster than it plays
    a, b = (read_audio(f, 22050) for f in out["files"])
    assert abs(float(np.corrcoef(a[:len(b)], b[:len(a)])[0, 1])) < 0.3
    whole = read_audio(job["path"], 22050)
    n = min(len(a), len(b), len(whole))
    loud = lambda x: float(np.sqrt((x[:n] ** 2).mean()))  # noqa: E731
    assert loud(a) > 0.2 * loud(whole) and loud(b) > 0.2 * loud(whole)                         # both are there, at their own loudness
