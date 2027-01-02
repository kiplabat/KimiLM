"""Kimi's faces (2.66.0): which one goes with which voice, and films of a face saying a recording.

The faces are made people from Microsoft's Rocketbox library (MIT licence), never photographs of real ones, and there is
no way to bring in somebody's face: a likeness that can be made to say anything does harm.

A voice has a face of its own from the start, a woman's or a man's as the voice is; `voice_faces` keeps other choices.

A film is drawn by the window (face.js needs the graphics part of a browser) and put together here: `begin` works out
what the mouth does all through the recording, the window sends its pictures in order, and `end` closes the film. Each
picture is drawn for its own moment, so the lips fit the sound also on a computer too slow to show it live."""
import asyncio
import io
import json
import queue
import re
import struct
import threading
import time
from pathlib import Path

from ..db import new_id, now

FOLDER = Path(__file__).parent
FACES = json.loads((FOLDER / "faces.json").read_text(encoding="utf-8"))
IDS = {f["id"]: f for f in FACES}
FPS, LONGEST = 25, 20 * 60
SIZES = {"square": (720, 720), "wide": (1280, 720), "tall": (720, 1280)}


def file(name):
    """A file of a face, by a name from outside: only the ones that are listed."""
    stem, _, kind = str(name).partition(".")
    if name == "face.js" or (stem in IDS and kind in ("face", "webp")):
        return FOLDER / name
    raise KeyError(name)


class Faces:
    def __init__(self, app):
        self.app, self.db, self.films, self.reader = app, app.db, {}, None

    # ---------------------------------------------------------------- which face
    def of(self, voice, voices=None):
        """The face of a voice (a row of sound.voices())."""
        if not voice:
            return FACES[0]["id"]
        chosen = (self.db.setting("voice_faces", {}) or {}).get(voice["id"])
        if chosen in IDS:
            return chosen
        gender = voice.get("gender") if voice.get("gender") in ("woman", "man") else "woman"
        mine = [f["id"] for f in FACES if f["gender"] == gender]
        family = [v["id"] for v in (voices or self.app.sound.voices()) if (v.get("gender") or "woman") == gender and v["model"] == voice["model"]]
        family.sort(key=lambda v: not v.endswith(":af_heart"))            # the usual voice has the first face
        # the voices people hear first (English ones are listed first) each have their own; far down the list faces come again
        return mine[(family.index(voice["id"]) if voice["id"] in family else 0) % len(mine)]

    def status(self):
        voice, voices = self.app.live.voice(), self.app.sound.voices()
        return {"on": bool(self.app.live.set("voice_face")), "faces": [{"id": f["id"], "gender": f["gender"]} for f in FACES],
                "voice": voice and {"id": voice["id"], "name": voice["name"]}, "face": self.of(voice),
                "voices": [{"id": v["id"], "name": v["name"], "language": v["language"] if v["kind"] == "local" else v["model_name"] if v["kind"] == "online" else "your recording",
                            "face": self.of(v, voices)} for v in voices if v["ready"]]}

    def choose(self, voice_id, face_id):
        if face_id and face_id not in IDS:
            raise ValueError("There is no such face")
        if not any(v["id"] == voice_id for v in self.app.sound.voices()):
            raise ValueError("There is no such voice")
        kept = {k: v for k, v in (self.db.setting("voice_faces", {}) or {}).items() if k != voice_id}
        if face_id:
            kept[voice_id] = face_id
        self.db.set_setting("voice_faces", kept)
        self.app.bus.publish("settings_changed")
        return self.status()

    # ---------------------------------------------------------------- a film
    def sounds(self, text):
        """The text as sounds, from Kokoro's dictionary when it is here, else by its letters."""
        from ..lips import spelled
        from ..sound import spell_english
        from ..voice_worker import Sounds
        if self.reader is None:
            row = next((m for m in self.app.sound.models() if m["role"] == "tts" and m.get("family") == "kokoro" and m["ready"]), None)
            reader = Sounds(row["path"]) if row else None
            self.reader = reader if reader and reader.lex else False
        text = spell_english(text)
        return self.reader.sounds(text) if self.reader and re.search(r"[a-zA-Z]", text) and text.isascii() else spelled(text)

    def read(self, row):
        """What each speaker's mouth does through a recording: {"seconds", "speakers": [{name, face, rows, says}]}."""
        from ..lips import RATE, guess, shapes
        from ..sound import read_pcm
        samples = read_pcm(row["path"], RATE, 1).reshape(-1)
        seconds, params = len(samples) / RATE, row.get("params") or {}
        if seconds > LONGEST:
            raise ValueError(f"A film is at most {LONGEST // 60} minutes long; this recording is {seconds / 60:.0f}")
        lines = [s for s in params.get("segments") or [] if s.get("end", 0) > s.get("start", 0)]
        names = list(dict.fromkeys(s.get("speaker") or "" for s in lines)) or [""]
        voices, cast = {v["name"]: v for v in self.app.sound.voices()}, params.get("voices") or {}
        out = {}
        for name in names[:2]:
            v = voices.get(cast.get(name) or cast.get("Voice") or row.get("model_name") or "")
            out[name] = {"name": name, "face": self.of(v), "rows": [], "says": [], "talks": []}
        if len(out) == 2:                                 # two people are not one person
            a, b = out.values()
            if a["face"] == b["face"]:
                b["face"] = next(f["id"] for f in FACES if f["gender"] == IDS[a["face"]]["gender"] and f["id"] != a["face"])
        for s in lines:
            who = out.get(s.get("speaker") or "")
            if who:
                part = samples[int(s["start"] * RATE):int(s["end"] * RATE)]
                rows = shapes(part, self.sounds(s["text"])) if len(part) > RATE // 20 else []
                who["rows"] += [[round(t + s["start"], 3), shape, w] for t, shape, w in rows] + [[round(s["end"], 3), 0, 1]]
                # sentence by sentence, each for its share of the time: a face is not sorry for longer than the words are
                parts, long, at = [x for x in re.split(r"(?<=[.!?…])\s+", s["text"]) if x.strip()], max(1, len(s["text"])), 0
                for x in parts:
                    who["says"].append([round(s["start"] + (s["end"] - s["start"]) * at / long, 2), x[:400]])
                    at += len(x) + 1
                who["talks"].append([s["start"], s["end"]])
        if not lines:                                     # a recording from somewhere else: from its sound alone
            out[names[0]]["rows"] = guess(samples)
            out[names[0]]["says"] = [[0, str(row.get("prompt") or "")[:400]]]
        return {"seconds": round(seconds, 3), "speakers": list(out.values())}

    async def begin(self, media_id, shape="square"):
        row = self.db.get("media", media_id)
        if not row or row["kind"] != "audio" or not Path(row["path"]).is_file():
            raise KeyError(media_id)
        for old in [k for k, f in self.films.items() if time.monotonic() - f["touched"] > 120]:
            self.drop(old)
        if self.films:
            raise ValueError("Another film is being made now")
        size = SIZES.get(shape) or SIZES["square"]
        fid = new_id("film_")
        self.films[fid] = film = {"touched": time.monotonic(), "row": row, "size": size, "queue": queue.Queue(maxsize=60), "got": 0, "stop": False, "error": None}
        try:
            plan = await asyncio.to_thread(self.read, row)
        except Exception:
            self.films.pop(fid, None)
            raise
        film["total"] = max(1, int(plan["seconds"] * FPS) + 8)
        film["dest"] = self.app.paths.data / "video" / f"{Path(row['path']).stem[:60]}-face-{time.strftime('%Y%m%d-%H%M%S')}.mp4"
        film["thread"] = threading.Thread(target=self.encode, args=(film,), daemon=True)
        film["thread"].start()
        return {"id": fid, "fps": FPS, "frames": film["total"], "width": size[0], "height": size[1], **plan}

    def encode(self, film):
        from PIL import Image

        from ..sound import read_pcm
        from ..video import RATE, Stopped, write_video

        def pictures():
            while True:
                data = film["queue"].get()
                if data is None or film["stop"]:
                    return
                yield Image.open(io.BytesIO(data)).convert("RGB")
        try:
            write_video(film["dest"], pictures(), FPS, film["size"], audio=read_pcm(film["row"]["path"], RATE, 2), total=film["total"], stop=lambda: film["stop"])
            if film["stop"]:
                film["dest"].unlink(missing_ok=True)
        except Stopped:
            film["dest"].unlink(missing_ok=True)
        except Exception as exc:                          # noqa: BLE001
            film["error"] = f"{type(exc).__name__}: {exc}"[:300]
            film["stop"] = True

    async def frames(self, fid, data):
        """Pictures in order: four bytes of length (big-endian) and a JPEG, one after another."""
        film, at = self.films[fid], 0
        film["touched"] = time.monotonic()
        while at + 4 <= len(data) and not film["stop"]:
            size = struct.unpack(">I", data[at:at + 4])[0]
            piece = data[at + 4:at + 4 + size]
            if len(piece) != size or piece[:2] != b"\xff\xd8":
                raise ValueError("That is not a row of pictures")
            while not film["stop"]:
                try:
                    film["queue"].put_nowait(piece)
                    break
                except queue.Full:
                    await asyncio.sleep(0.02)
            film["got"] += 1
            at += 4 + size
        if film["error"]:
            raise ValueError(film["error"])
        return {"got": film["got"], "of": film["total"]}

    async def end(self, fid):
        film = self.films[fid]
        film["queue"].put(None) if not film["queue"].full() else await asyncio.to_thread(film["queue"].put, None)
        await asyncio.to_thread(film["thread"].join, 600)
        self.films.pop(fid, None)
        if film["error"] or not film["got"]:
            film["dest"].unlink(missing_ok=True)
            raise ValueError(film["error"] or "No pictures came")
        src = film["row"]
        row = {"id": new_id("med_"), "kind": "video", "path": str(film["dest"]), "chat_id": src.get("chat_id"), "prompt": src.get("prompt") or "",
               "model": "kimi-face", "model_name": "Kimi's face", "source": "local", "created": now(),
               "params": {"mode": "talking", "seconds": (src.get("params") or {}).get("seconds"), "width": film["size"][0], "height": film["size"][1], "fps": FPS, "sound": src["id"]}}
        self.db.insert("media", row)
        self.app.bus.publish("video_changed")
        return {**row, "name": film["dest"].name}

    def drop(self, fid):
        film = self.films.pop(fid, None)
        if film:
            film["stop"] = True
            try:
                film["queue"].put_nowait(b"")             # wakes the encoder, which sees that it is to stop
            except queue.Full:
                pass
