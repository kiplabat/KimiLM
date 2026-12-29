"""2.66.0: Kimi's face: when each mouth shape comes, the face files, films, and the conversation on a paired phone.

    cd engine && python -m pytest -q tests/test_face.py
"""
import io
import json
import re
import struct
from pathlib import Path

import numpy as np
import pytest
from test_apps import free_port
from test_voice import Talk, engine  # noqa: F401 — the running engine with stand-ins for ear and mouth
from websockets.exceptions import ConnectionClosed, InvalidStatus
from websockets.sync.client import connect

from kimilm import faces, lips

RATE = lips.RATE


def tone(seconds):                                        # a vowel, roughly: a low note with its overtones
    t = np.arange(int(seconds * RATE)) / RATE
    return sum(np.sin(2 * np.pi * 140 * k * t) / k ** (0.4 if 4 < k < 9 else 1) for k in range(1, 18)) * 0.12


def hiss(seconds):
    x = np.random.default_rng(3).normal(0, 1, int(seconds * RATE))
    return np.diff(x, prepend=0) * 0.05


def test_every_sound_is_found_where_it_is():
    quiet = np.zeros(int(0.3 * RATE))
    x = np.concatenate([quiet, tone(0.2), hiss(0.15), tone(0.25), np.zeros(int(0.09 * RATE)), tone(0.2), quiet]).astype("float32")
    got = lips.align(x, "ɑsˈɑpɑ.")
    assert [c for c, *_ in got] == [".", "ɑ", "s", "ɑ", "p", "ɑ", "."] and all(a <= b for _, a, b in got) and abs(got[-1][2] - len(x) / RATE) < 0.05
    for (c, a, _), true in zip(got[1:], (0.3, 0.5, 0.65, 0.9, 0.99, 1.19)):
        assert abs(a - true) < 0.07, (c, a, true)
    rows = lips.shapes(x, "ɑsˈɑpɑ.")
    names = [lips.SHAPES[s] for _, s, _ in rows]
    assert names == ["sil", "aa", "SS", "aa", "PP", "aa", "sil"] and all(0 < w <= 1.2 for *_, w in rows)


def test_a_text_without_known_sounds_too_much_text_and_no_sound():
    assert lips.spelled("Habari, Schule!") and set(lips.spelled("Thank you, Mũthoni 7 — 😀")) <= set(lips.MOUTH) | set(lips.PAUSE)
    assert lips.align(np.zeros(2400, "float32"), "ɑsɑpɑsɑpɑsɑpɑ")[-1][2] == pytest.approx(0.1, abs=0.03) and lips.shapes(np.zeros(0), "ɑ") == []
    x = np.concatenate([np.zeros(RATE // 2), tone(0.5), np.zeros(RATE // 2)]).astype("float32")
    rows = lips.guess(x)
    wide = [t for t, s, _ in rows if s >= 10]
    assert 0.4 <= wide[0] <= 0.6 and rows[0][1] == 0 and rows[-1][1] == 0 and rows[-1][0] == pytest.approx(1.0, abs=0.1)


def test_the_faces_are_whole_and_can_say_everything():
    from PIL import Image
    js = (faces.FOLDER / "face.js").read_text(encoding="utf-8")
    shapes = re.findall(r'"(\w+)"', re.search(r"SHAPES = \[(.*?)\]", js)[1])
    used = set(re.findall(r'(?:both|add)\("(\w+)"', js))
    assert len(shapes) == len(lips.SHAPES) and len(faces.FACES) >= 24 and {f["gender"] for f in faces.FACES} == {"woman", "man"}
    for f in faces.FACES:
        data = (faces.FOLDER / f"{f['id']}.face").read_bytes()
        size = struct.unpack("<I", data[:4])[0]
        head, body = json.loads(data[4:4 + size]), data[4 + size:]
        assert set(shapes[1:]) <= set(head["morphs"])
        assert all(n in head["morphs"] or n + "Left" in head["morphs"] for n in used), f
        at, n = head["at"], head["points"]
        assert at["pos"][1] == n * 6 and at["uv"][1] == n * 8 and all(a + k <= len(body) for a, k in at.values())
        tri = np.frombuffer(body, "<u2", at["tri"][1] // 2, at["tri"][0])
        assert tri.max() < n and sum(p[2] for p in head["parts"]) == len(tri) and {p[0] for p in head["parts"]} >= {"head", "body"}
        assert max(a + k for a, k in head["morphs"].values()) * 8 == at["morph"][1]
        for k in ("head", "detail", "body"):
            Image.open(io.BytesIO(body[at[k][0]:sum(at[k])])).verify()
        assert (faces.FOLDER / f"{f['id']}.webp").exists()
    for name in ("faces.json", "../server.py", "w01.json", "x.face", "__init__.py", ""):
        with pytest.raises(KeyError):
            faces.file(name)


def recording(engine, kind="a"):                          # noqa: F811
    """A recording of two people in the library, as `speak` leaves it."""
    from kimilm.db import DB, new_id, now
    from kimilm.sound_worker import write_wav
    folder = engine["data"] / "sound"
    folder.mkdir(exist_ok=True)
    path = folder / f"talk-{kind}.wav"
    write_wav(path, np.concatenate([tone(0.6), np.zeros(RATE // 4), tone(0.6)]).astype("float32"), RATE)
    row = {"id": new_id("med_"), "kind": "audio", "path": str(path), "chat_id": None, "prompt": "Papa. Oh!", "model": "Heart", "model_name": "Heart, Michael", "source": "local", "created": now(),
           "params": {"mode": "script", "seconds": 1.45, "voices": {"Ada": "Heart", "Ben": "Michael"},
                      "segments": [{"start": 0, "end": 0.6, "text": "Papa.", "speaker": "Ada"}, {"start": 0.85, "end": 1.45, "text": "Oh!", "speaker": "Ben"}]}}
    DB(next(engine["data"].glob("*.sqlite*"))).insert("media", row)
    return row


def test_each_voice_has_its_face_and_another_can_be_chosen(engine):            # noqa: F811
    c = engine["client"]
    s = c.get("/api/faces").json()
    assert s["voice"]["name"] == "Heart" and s["face"] == "w01" and not s["on"] and c.get("/api/voice").json()["face"] == "w01"
    assert c.put("/api/faces", json={"voice": s["voice"]["id"], "face": "w08"}).json()["face"] == "w08"
    assert c.put("/api/faces", json={"voice": s["voice"]["id"], "face": "nobody"}).status_code == 400
    assert c.put("/api/faces", json={"voice": s["voice"]["id"], "face": None}).json()["face"] == "w01"
    r = c.get("/api/faces/w01.face")
    assert r.status_code == 200 and len(r.content) > 300_000 and c.get("/api/faces/secrets.json").status_code == 404


def test_a_film_of_a_talk_of_two(engine):                                      # noqa: F811
    import av
    from PIL import Image
    c, row = engine["client"], recording(engine)
    f = c.post("/api/films", json={"media": row["id"], "shape": "wide"}).json()
    ada, ben = f["speakers"]
    assert (f["width"], f["height"], f["fps"]) == (1280, 720, 25) and f["frames"] >= 36 and ada["face"][0] == "w" and ben["face"][0] == "m"
    assert any(r[1] == 1 for r in ada["rows"]) and all(r[0] <= 0.6 for r in ada["rows"]) and all(r[0] >= 0.85 for r in ben["rows"]) and ben["talks"] == [[0.85, 1.45]]
    assert c.post("/api/films", json={"media": row["id"]}).status_code == 400                       # one at a time
    b = io.BytesIO()
    Image.new("RGB", (1280, 720), (200, 120, 80)).save(b, "JPEG")
    one = struct.pack(">I", len(b.getvalue())) + b.getvalue()
    assert c.post(f"/api/films/{f['id']}/frames", content=b"\0\0\0\5hello").status_code == 400
    for i in range(0, f["frames"], 10):
        assert c.post(f"/api/films/{f['id']}/frames", content=one * min(10, f["frames"] - i)).status_code == 200
    made = c.post(f"/api/films/{f['id']}/end").json()
    with av.open(made["path"]) as box:
        assert made["kind"] == "video" and {s.type for s in box.streams} == {"audio", "video"} and abs(box.duration / 1e6 - f["frames"] / 25) < 0.1
    # stopped half way: nothing stays
    f = c.post("/api/films", json={"media": row["id"]}).json()
    c.post(f"/api/films/{f['id']}/frames", content=b"")
    assert c.delete(f"/api/films/{f['id']}").status_code == 200 and c.post(f"/api/films/{f['id']}/end").status_code == 404
    assert c.post("/api/films", json={"media": "nothing"}).status_code == 404


@pytest.fixture(scope="module")
def paired(engine):                                       # noqa: F811
    import httpx
    c = engine["client"]
    s = c.put("/api/phone", json={"enabled": True, "port": free_port()}).json()
    p = httpx.Client(base_url=f"https://127.0.0.1:{s['port']}", verify=False, trust_env=False, timeout=20)
    assert p.post("/pair", json={"code": c.post("/api/phone/code").json()["code"], "name": "Test"}).status_code == 200
    return p


def call(p, cookie=True, **headers):
    import ssl
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
    host = p.base_url.netloc.decode()
    head = {"Origin": f"https://{host}", **({"Cookie": f"kimi_phone={p.cookies['kimi_phone']}"} if cookie else {}), **headers}
    origin = head.pop("Origin")
    return connect(f"wss://{host}/talk", ssl=ctx, origin=origin, additional_headers=head, proxy=None)


def test_a_conversation_on_the_phone(engine, paired):                          # noqa: F811
    for bad in (dict(cookie=False), {"Origin": "https://evil.example"}, {"Cookie": "kimi_phone=wrong", "cookie": False}):
        with pytest.raises((InvalidStatus, ConnectionClosed)):
            call(paired, **bad).recv(timeout=5)
    t = Talk.__new__(Talk)
    t.ws, t.log, t.phase, t.last, t.hold = call(paired), [], "", 0, False
    t.quiet()
    t.speak("tell me a long story")
    t.said("small fox")
    t.read(lambda m: m["type"] == "lips")
    # a window that only waits for "Hey Kimi" does not end the call; one where somebody presses the button takes it over
    w = Talk(engine, awake=0)
    assert w.read(lambda m: m["type"] == "closed")["text"] == "Kimi is talking on the phone now"
    t.speak("stop")
    t.read(lambda m: m["type"] == "silence" or m.get("phase") == "listening")
    w = Talk(engine, awake=1)
    t.read(lambda m: m["type"] == "closed")
    w.quiet()
    w.ws.close()


def test_the_phones_audio_page_and_what_it_cannot_reach(engine, paired):       # noqa: F811
    p, row = paired, recording(engine, "b")
    d = p.get("/audio").json()
    assert d["talk"] and d["face"] == "w01" and d["can"]["tts"] and any(r["id"] == row["id"] for r in d["recordings"]) and "path" not in json.dumps(d)
    r = p.get(f"/sound/{row['id']}", headers={"Range": "bytes=0-99"})
    assert r.status_code == 206 and len(r.content) == 100
    for path in ("/sound/nothing", "/sound/..%2f..%2fsecrets.json", "/faces/secrets.json", "/other.js", "/api/file?path=/etc/passwd"):
        assert p.get(path).status_code == 404, path
    for name in ("face.js", "talk.js", "mic.js"):
        assert "javascript" in p.get("/" + name).headers["content-type"]
    policy = p.get("/").headers["content-security-policy"]
    assert "default-src 'none'" in policy and "media-src 'self'" in policy
    for bad in ({"kind": "speak"}, {"kind": "music", "prompt": " "}, {"kind": "podcast", "sources": ["/etc/passwd"]}, {"kind": "mix", "tracks": [{"path": "/etc/passwd"}]},
                {"kind": "transcribe", "audio": "/etc/passwd"}, {}):
        assert p.post("/audio", json=bad).status_code == 400, bad
    job = p.post("/audio", json={"kind": "music", "prompt": "a calm tune", "seconds": 9999}).json()
    assert job["id"] and "music" in str(p.get("/audio").json()["jobs"])
    assert p.post("/hear", content=b"x" * 500, headers={"Content-Type": "text/plain"}).status_code == 400
    assert p.post("/hear", content=b"x" * 500, headers={"Content-Type": "audio/webm"}).json()["id"]
    assert p.post("/hear", content=b"x" * 500, headers={"Content-Type": "audio/webm", "Origin": "https://evil.example"}).status_code == 403
    files = list((Path(engine["data"]) / "sound" / "uploads").glob("phone-*.webm"))
    assert len(files) == 1
    stranger = type(p)(base_url=p.base_url, verify=False, trust_env=False)
    for path in ("/audio", f"/sound/{row['id']}", "/faces/w01.face", "/talk.js"):
        assert stranger.get(path).status_code == 401
