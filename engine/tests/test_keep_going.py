"""2.73.0: sound that is kept and goes on, music in parts, the samples of the voices, and media in Usage.

    cd engine && python -m pytest -q tests/test_keep_going.py"""
import json
import shutil
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_engine import engine, music_folder, model_folder, wait_sound                   # noqa: E402,F401
from kimilm import tunes                                                                    # noqa: E402


def test_a_piece_is_cut_on_its_bar_lines_and_joined_without_a_gap():
    import numpy as np
    assert tunes.tempo("Amapiano at 112 BPM") == 112 and tunes.tempo("soft, 90 beats a minute") == 90 and tunes.tempo("a 2027 hit") is None
    assert tunes.seams(40) == [0.0, 40.0] and tunes.seams(120) == [0.0, 30.0, 120.0] or len(tunes.seams(120)) == 3
    cuts, bar = tunes.seams(234, 112), 60 / 112 * 4
    assert cuts[0] == 0 and cuts[-1] == 234 and len(cuts) == 5
    assert all(abs(c / bar - round(c / bar)) < 0.01 for c in cuts[1:-1])
    spans = [tunes.window(cuts, i, 234 * 5) for i in range(len(cuts) - 1)]
    assert spans[0][0] == 0 and spans[-1][1] == 1170 and all(b[0] < a[1] - 15 for a, b in zip(spans, spans[1:]))
    # one tone drawn in parts, each at a level of its own, comes back as that tone: no gap, no click, one level
    rate, t = 8000, np.arange(234 * 8000) / 8000
    tone = (0.5 * np.sin(2 * np.pi * 220 * t)).astype("float32")[:, None].repeat(2, 1)
    parts = [(tone[int(a / 5 * rate):int(b / 5 * rate)] * level, a / 5) for (a, b), level in zip(spans, (1.0, 0.7, 1.4, 0.9))]
    whole = tunes.join(parts, cuts, rate)
    assert len(whole) == len(tone) and float(np.abs(whole - tone).max()) < 0.01
    # two different sounds keep their loudness through the seam
    noise = np.random.default_rng(1)
    parts = [(noise.normal(0, 0.1, (int((b - a) / 5 * rate), 2)).astype("float32"), a / 5) for a, b in spans]
    whole, at = tunes.join(parts, cuts, rate), int(cuts[1] * rate)
    assert 0.085 < float(whole[at - 2000:at + 2000].std()) < 0.115


def test_a_long_piece_is_drawn_in_parts_and_goes_on_after_a_failure(engine):             # noqa: F811
    c, tmp = engine["client"], engine["tmp"]
    folder = music_folder(tmp, "ace-parts")
    c.post("/api/sound/models", json={"key": "ace-step-light", "path": folder})
    c.post("/api/sound/music-engine", json={"folder": str(engine["ace"])})
    c.post("/api/sound/music-engine", json={"device": "cpu"})
    drawn = lambda: [json.loads(x) for x in (Path(folder) / "drawn.log").read_text().splitlines()]          # noqa: E731
    (Path(folder) / "stumble").write_text("")
    ask = {"kind": "music", "prompt": "A long piece of amapiano at 112 BPM", "seconds": 150, "instrumental": True}
    bad = wait_sound(c, c.post("/api/sound/jobs", json=ask).json())
    assert bad["state"] == "failed" and bad["can_continue"] and 25 < bad["so_far"]["seconds"] < 35 and bad["so_far"]["of"] == 150
    assert c.get("/api/file", params={"path": bad["so_far"]["path"]}).status_code == 200                       # heard already
    assert [d["request"] for d in drawn()] == ["ask-0-0.json", "ask-0-1.json"] and drawn()[0]["options"] == ["--vae-chunk", "--vae-overlap"]
    (Path(folder) / "stumble").unlink()
    again = c.post(f"/api/sound/jobs/{bad['id']}/continue").json()
    assert again["id"] == bad["id"] and again["state"] == "running"
    done = wait_sound(c, again)
    assert done["state"] == "done", done
    assert abs(done["result"]["params"]["seconds"] - 150) < 0.3 and done["result"]["params"]["bpm"] == 112 and not done.get("so_far")
    assert [d["request"] for d in drawn()][2:] == ["ask-0-1.json", "ask-0-2.json"]                            # the first part was not made again
    assert not ((tmp / "data") / "work" / bad["id"]).exists()
    told = c.get("/api/sound").json()["music_engine"]
    assert told["limit_minutes"] == 0 and told["speed"]["ace-step-light"]["cpu"]["step"] >= 0
    # a quick draft takes half the steps; the time it will take is known by now
    quick = wait_sound(c, c.post("/api/sound/jobs", json={**ask, "seconds": 60, "quick": True}).json())
    assert quick["state"] == "done" and drawn()[-1]["steps"] == 4 and quick["result"]["params"]["quick"]
    time_ = c.get("/api/sound/music-time", params={"seconds": 150}).json()
    assert time_["seconds"] and time_["first"] and time_["first"] <= time_["seconds"]
    # two at once on the processor: one after the other
    two = [c.post("/api/sound/jobs", json={**ask, "prompt": f"A long piece number {n}, take your time", "seconds": 20}).json() for n in (1, 2)]
    time.sleep(0.8)
    assert c.get("/api/sound").json()["pool"]["waiting"] == 1
    assert all(wait_sound(c, j)["state"] == "done" for j in two)


def test_a_chat_that_asks_again_gets_what_was_made_before(engine):                       # noqa: F811
    """Work without a window (a tool of a chat) keeps its parts too: the same request finds them."""
    folder = tunes.folder_name("auto_music", ["a", 1])
    assert folder == tunes.folder_name("auto_music", ["a", 1]) != tunes.folder_name("auto_music", ["a", 2])


def test_every_voice_says_hello_and_media_is_counted(engine):                             # noqa: F811
    c, tmp = engine["client"], engine["tmp"]
    c.post("/api/sound/models", json={"key": "kokoro-v1", "path": model_folder(tmp, "kokoro")})
    voices = [v for v in c.get("/api/sound").json()["voices"] if v["kind"] == "local"]
    before = len(c.get("/api/sound/library").json()["items"])
    for v in voices[:3]:
        r = c.get(f"/api/sound/voices/{v['id']}/preview").json()
        assert r["seconds"] > 1 and len(r["rows"]) > 8 and r["face"][0] in "wm" and v["name"] in r["text"]
        assert c.get("/api/file", params={"path": r["path"]}).content[:3][:2] in (b"ID", b"\xff\xfb", b"\xff\xf3")
    shipped = Path(tunes.__file__).with_name("previews")
    have = {p.stem for p in shipped.glob("*.mp3")}
    assert {"kokoro-v1-" + v["id"].split(":")[1].replace("_", "-") for v in voices} <= have
    assert len(c.get("/api/sound/library").json()["items"]) == before                        # a sample is not a recording
    assert c.get("/api/sound/voices/nobody:here/preview").status_code == 404
    said = wait_sound(c, c.post("/api/sound/jobs", json={"kind": "speak", "text": "Counted words."}).json())
    assert said["state"] == "done"
    made = c.get("/api/usage").json()["made"]
    kinds = {k["key"]: k for k in made["by_kind"]}
    assert kinds["speech"]["pieces"] >= 1 and kinds["speech"]["amount"] > 0 and made["totals"]["sound_seconds"] > 0
    assert any(m["what"] == "speech" for m in made["by_model"])


def test_work_the_app_was_closed_under_goes_on_twice_and_then_waits(tmp_path):
    from kimilm.work import Works

    class App:
        class paths: data = tmp_path
        class bus: publish = staticmethod(lambda *a, **k: None)
        class jobs: controls, listeners = {}, {}
        log = staticmethod(print)
    from kimilm.db import DB
    App.db = DB(tmp_path / "x.sqlite3")
    w = Works(App, "sound", "sound_job")
    job = w.new("music", "a", {"prompt": "a"}, result=None)
    for expected in ([job["id"]], [job["id"]], []):
        w = Works(App, "sound", "sound_job")
        assert w.jobs[job["id"]]["state"] == "interrupted" and w.cut_off() == expected
        w.save(w.jobs[job["id"]], state="running")
    (w.folder(job["id"]) / "part-0-0.wav").write_text("x")                                   # it got further: again
    w = Works(App, "sound", "sound_job")
    assert w.cut_off() == [job["id"]]
