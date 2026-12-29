"""Music that Kimi can name, take apart and put together again (2.65.0), on this computer and quickly.

Which song is it?   In this order, the fast and certain first:
  1. a player on this computer says what it plays (MPRIS on Linux, the media session on Windows): no listening at all;
  2. fingerprints of the user's own music: pairs of peaks in the spectrum, looked up in an index of the music folders. Ten
     seconds from a microphone in a room are enough; a look-up takes milliseconds and nothing leaves the computer;
  3. SongRec, when the user has installed it and said yes once (`music_online`): it sends a fingerprint, not a recording,
     to Shazam's service, which knows nearly everything. KimiLM only runs that program; without it a song that is not in
     the user's folders stays unknown, and Kimi says so.
The singing and the tune     Spleeter (MIT) through sherpa-onnx: a song of four minutes in some fifteen seconds on two
  processor cores. The two parts are kept (<data>/stems), so that the next remix of the song starts at once.
Tempo, key, beats            read from the spectrum in code, no model.
Remix                        any mix of: tempo, pitch, singing and tune louder or softer, a drum pattern laid on the song's own beats,
  and effects (PyAV's filters). `STYLES` are names for common ones. "Slowed" or "faster" need no separation and take a second or two.

The slow parts run in a process of their own (sound_worker.py, action "music")."""
import asyncio
import hashlib
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path

RATE, SIZE, HOP = 8000, 1024, 256
LEAD = 1.6                           # how much better than the next song a match must be (measured: a song that is not there has 15 at most)
SOUND = {".mp3", ".flac", ".m4a", ".ogg", ".opus", ".wav", ".aac", ".wma", ".aiff", ".alac"}


# ------------------------------------------------------------------------------------------------- fingerprints
def spectrum(x, size=SIZE, hop=HOP):
    import numpy as np
    if len(x) < size:
        x = np.pad(x, (0, size - len(x)))
    frames = np.lib.stride_tricks.sliding_window_view(x, size)[::hop]
    return np.abs(np.fft.rfft(frames * np.hanning(size).astype("float32"), axis=1)).astype("float32")


def prints(x):
    """(hashes, frames): each hash is two peaks of the spectrum and the time between them; it survives a room, a small loudspeaker
    and people talking over it, because only where the peaks are counts, not how loud they are."""
    import numpy as np
    from scipy.ndimage import maximum_filter
    s = np.log1p(spectrum(x) * 40)
    s = s - np.median(s, axis=0, keepdims=True) * 0.3
    top = (s == maximum_filter(s, size=(9,15))) & (s > max(0.35, float(np.percentile(s, 80))))
    t, f = np.nonzero(top)
    keep = f > 6
    t, f = t[keep], f[keep]
    hashes, at = [], []
    for step in range(1, 13):                               # each peak with the next eight
        if len(t) <= step:
            break
        dt = t[step:] - t[:-step]
        ok = (dt >= 1) & (dt < 64) & (np.abs(f[step:] - f[:-step]) < 200)
        hashes.append((f[:-step][ok].astype("uint32") << 16) | (f[step:][ok].astype("uint32") << 6) | dt[ok].astype("uint32"))
        at.append(t[:-step][ok])
    if not hashes:
        return np.zeros(0, "uint32"), np.zeros(0, "int32")
    return np.concatenate(hashes), np.concatenate(at).astype("int32")


def find(index, x, least=18):
    """[{song, score, seconds}] for a recording, best first. Score: hashes that agree on where in the song this is."""
    import numpy as np
    q, qt = prints(x)
    if not len(q) or not len(index["hash"]):
        return []
    a, b = np.searchsorted(index["hash"], q, "left"), np.searchsorted(index["hash"], q, "right")
    n = np.minimum(b - a, 400)                             # a hash that is everywhere says nothing
    rows = np.repeat(a, n) + (np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n))
    song, shift = index["song"][rows].astype("int64"), index["at"][rows].astype("int64") - np.repeat(qt, n) + 100000
    if not len(song):
        return []
    key, count = np.unique(song * 10_000_000 + shift // 2, return_counts=True)
    best = {}
    for i in np.argsort(-count)[:40]:
        s = int(key[i] // 10_000_000)
        if s not in best:
            best[s] = {"song": s, "score": int(count[i]), "seconds": round(max(0, (int(key[i] % 10_000_000) * 2 - 100000)) * HOP / RATE, 1)}
    out = sorted(best.values(), key=lambda r: -r["score"])
    top, following = out[0]["score"], out[1]["score"] if len(out) > 1 else 0
    for r in out:
        r["rel"] = r["score"] / len(q)
    return out[:3] if top >= least and top >= LEAD * max(following, 1) else []


def tags(path):
    import av
    try:
        with av.open(str(path)) as box:
            m = {k.lower(): v for k, v in {**box.metadata, **next((s.metadata for s in box.streams if s.type == "audio"), {})}.items()}
            return {"title": m.get("title") or "", "artist": m.get("artist") or m.get("album_artist") or "", "album": m.get("album") or "",
                    "seconds": round(float(box.duration or 0) / 1_000_000, 1)}
    except Exception:                                      # noqa: BLE001 — a file that cannot be read has no tags
        return {"title": "", "artist": "", "album": "", "seconds": 0}


def build(job, say):
    """Read the music folders: what is new or changed is fingerprinted, the rest is taken over."""
    import numpy as np
    from .sound_worker import read_audio
    file = Path(job["index"])
    old = json.loads(file.with_suffix(".json").read_text("utf-8")) if file.with_suffix(".json").exists() and file.exists() else {"songs": []}
    data = np.load(file) if old["songs"] else None
    have = {s["path"]: (i, s) for i, s in enumerate(old["songs"])}
    songs, parts = [], []
    files = [p for d in job["folders"] for p in sorted(Path(d).rglob("*")) if p.suffix.lower() in SOUND and p.is_file() and not any(x.startswith(".") for x in p.parts[len(Path(d).parts):])]
    files = files[: int(job.get("most") or 20000)]
    for n, p in enumerate(files):
        try:
            stamp = [p.stat().st_mtime, p.stat().st_size]
        except OSError:
            continue
        known = have.get(str(p))
        if known and known[1]["stamp"] == stamp:
            i = known[0]
            pick = data["song"] == i
            parts.append((data["hash"][pick], data["at"][pick], len(songs)))
            songs.append(known[1])
            continue
        say(event="progress", done=n, total=len(files), text=p.name)
        try:
            h, t = prints(read_audio(p, RATE))
        except Exception:                                  # noqa: BLE001 — one bad file
            continue
        parts.append((h, t, len(songs)))
        songs.append({"path": str(p), "stamp": stamp, **tags(p)})
    if parts:
        hashes = np.concatenate([h for h, _, _ in parts])
        at = np.concatenate([t for _, t, _ in parts])
        song = np.concatenate([np.full(len(h), i, "uint32") for h, _, i in parts])
        order = np.argsort(hashes, kind="stable")
        tmp = file.with_name("new-" + file.name)
        np.savez(tmp, hash=hashes[order], at=at[order], song=song[order])
        os.replace(tmp, file)
    file.with_suffix(".json").write_text(json.dumps({"songs": songs, "at": time.time()}, ensure_ascii=False), "utf-8")
    return {"songs": len(songs)}


# ------------------------------------------------------------------------------------------------- tempo, beats, key
NOTES = ("C", "C sharp", "D", "E flat", "E", "F", "F sharp", "G", "A flat", "A", "B flat", "B")


def beats(x, rate):
    """(tempo, times of the beats): onsets, the period they repeat with, and the chain of beats that fits them best."""
    import numpy as np
    s = np.log1p(spectrum(x, 1024, 512) * 20)
    on = np.maximum(0, np.diff(s, axis=0)).sum(axis=1)
    on = on - np.convolve(on, np.ones(17) / 17, "same")
    on = np.maximum(0, on) / (on.std() + 1e-6)
    fps = rate / 512
    lags = np.arange(int(fps * 60 / 200), int(fps * 60 / 55))
    if len(on) < lags[-1] * 3:
        return 0.0, np.zeros(0)
    size = 2 ** int(np.ceil(np.log2(2 * len(on))))
    f = np.fft.rfft(on, size)
    ac = np.fft.irfft(f * np.conj(f), size)[: lags[-1] * 2 + 2]
    score = [(ac[k] + 0.5 * ac[2 * k]) * np.exp(-0.5 * (np.log2(60 * fps / k / 115) / 0.9) ** 2) for k in lags]
    k = float(lags[int(np.argmax(score))])
    i = int(k)
    if 0 < i < len(ac) - 1:                                # between two frames
        a, b, c = ac[i - 1], ac[i], ac[i + 1]
        k += float(np.clip(0.5 * (a - c) / (a - 2 * b + c), -0.5, 0.5)) if a - 2 * b + c < 0 else 0
    total, back = on.copy(), np.full(len(on), -1)
    for t in range(int(k * 2), len(on)):                   # the best chain that ends here
        frm = np.arange(max(0, int(t - 2 * k)), int(t - k / 2))
        v = total[frm] - 100 * np.log((t - frm) / k) ** 2
        j = int(np.argmax(v))
        if v[j] > 0:
            total[t], back[t] = on[t] + v[j], frm[j]
    t = int(np.argmax(total[-int(k * 1.5):])) + len(total) - int(k * 1.5)
    chain = []
    while t >= 0:
        chain.append(t)
        t = back[t]
    times = np.array(chain[::-1]) / fps + 256 / rate
    tempo = 60 / float(np.median(np.diff(times))) if len(times) > 4 else 60 * fps / k
    return round(60 * fps / k if abs(tempo - 60 * fps / k) > 4 else tempo, 1), times


def key_of(x, rate):
    import numpy as np
    s = spectrum(x, 4096, 2048)
    f = np.fft.rfftfreq(4096, 1 / rate)
    use = (f > 65) & (f < 2000)
    pitch = np.round(12 * np.log2(f[use] / 440) + 69).astype(int) % 12
    chroma = np.array([np.sqrt(s[:, use][:, pitch == p]).sum() for p in range(12)])
    major = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
    minor = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
    rows = [(float(np.corrcoef(np.roll(m, p), chroma)[0, 1]), NOTES[p], n) for p in range(12) for m, n in ((major, "major"), (minor, "minor"))]
    return " ".join(max(rows)[1:])


# ------------------------------------------------------------------------------------------------- the parts, the remix
STYLES = {
    "slowed": {"tempo": 0.85, "pitch": -2, "effects": ["reverb"]}, "faster": {"tempo": 1.25, "pitch": 3}, "karaoke": {"singing": 0.0}, "acapella": {"tune": 0.0},
    "lofi": {"tempo": 0.88, "pitch": -1, "beat": "lofi", "effects": ["warm"]}, "dance": {"bpm": 124, "beat": "house", "effects": ["bass"]}, "house": {"bpm": 124, "beat": "house"},
    "hip hop": {"bpm": 90, "beat": "hiphop", "effects": ["bass"]}, "afrobeat": {"bpm": 108, "beat": "afro"}, "amapiano": {"bpm": 113, "beat": "amapiano", "effects": ["bass"]},
    "reggae": {"bpm": 76, "beat": "reggae", "effects": ["echo"]}, "drum and bass": {"bpm": 172, "beat": "dnb", "effects": ["bass"]}, "8d": {"effects": ["around"]},
    "bass boost": {"effects": ["bass"]}, "dreamy": {"tempo": 0.92, "effects": ["reverb", "warm"]}, "radio": {"effects": ["radio"]}}
EFFECTS = {"reverb": [("aecho", "0.8:0.72:55|91|137:0.32|0.24|0.16")], "echo": [("aecho", "0.8:0.75:375:0.35")], "bass": [("bass", "g=7:f=95")], "warm": [("lowpass", "f=4200"), ("bass", "g=3:f=120")],
           "radio": [("highpass", "f=350"), ("lowpass", "f=3200")], "around": [("apulsator", "hz=0.09")], "crush": [("acrusher", "bits=10:mix=0.4")]}
# sixteen steps of a bar: kick, snare, hat, and a low log drum
BEATS = {"house": ("x...x...x...x...", "....x.......x...", "..x...x...x...x.", ""), "hiphop": ("x......x..x.....", "....x.......x...", "x.x.x.x.x.x.x.x.", ""),
         "lofi": ("x.....x...x.....", "....x.......x...", "x.x.x.x.x.x.x.x.", ""), "afro": ("x...x...x...x...", "...x..x...x.x...", "x.xxx.xxx.xxx.xx", ""),
         "amapiano": ("x...x...x...x...", "............x...", "..x...x...x...x.", "...x..x....x..x."), "reggae": ("........x.......", "........x.......", "..x...x...x...x.", ""),
         "dnb": ("x.........x.....", "....x.......x...", "x.x.x.x.x.x.x.x.", "")}


def filtered(x, rate, chain):
    """Samples (n, 2) through a chain of PyAV's filters."""
    import av
    import numpy as np
    if not chain:
        return x
    g = av.filter.Graph()
    last = g.add("abuffer", f"sample_rate={rate}:sample_fmt=fltp:channel_layout=stereo:time_base=1/{rate}")
    first = last
    for name, args in [*chain, ("aformat", f"sample_fmts=fltp:sample_rates={rate}:channel_layouts=stereo")]:
        node = g.add(name, args)
        last.link_to(node)
        last = node
    sink = g.add("abuffersink")
    last.link_to(sink)
    g.configure()
    out, at = [], 0

    def pull():
        while True:
            try:
                out.append(sink.pull().to_ndarray())
            except (av.error.BlockingIOError, av.error.EOFError, BlockingIOError):
                return
    for i in range(0, len(x), rate):
        frame = av.AudioFrame.from_ndarray(np.ascontiguousarray(x[i:i + rate].T.astype("float32")), format="fltp", layout="stereo")
        frame.sample_rate, frame.pts = rate, at
        at += frame.samples
        first.push(frame)
        pull()
    first.push(None)
    pull()
    return np.concatenate(out, axis=1).T.astype("float32") if out else x[:0]


def stretched(x, rate, tempo=1.0, pitch=0.0):
    """Faster or slower, higher or lower, each on its own."""
    up = 2 ** (float(pitch) / 12)
    chain = [("asetrate", str(int(rate * up))), ("aresample", str(rate))] if abs(pitch) > 0.01 else []
    speed = float(tempo) / up
    while speed > 2 or speed < 0.5:
        step = 2.0 if speed > 2 else 0.5
        chain.append(("atempo", str(step)))
        speed /= step
    return filtered(x, rate, chain + ([("atempo", f"{speed:.5f}")] if abs(speed - 1) > 0.002 else []))


def drums(times, total, rate, name, soft=False):
    """The pattern played on the song's own beats: four steps between two beats, so it goes along when the song drifts."""
    import numpy as np
    rng = np.random.default_rng(3)
    t = np.arange(int(0.32 * rate)) / rate
    kick = np.sin(2 * np.pi * (48 * t + 9 * (1 - np.exp(-t * 28)))) * np.exp(-t * 9)
    snare = (rng.normal(0, 0.5, len(t)) * np.exp(-t * 22) + 0.5 * np.sin(2 * np.pi * 190 * t) * np.exp(-t * 26)) * 0.7
    noise = rng.normal(0, 1, len(t))
    hat = np.diff(noise, prepend=0) * np.exp(-t * 70) * 0.16
    log = np.sin(2 * np.pi * (62 * t + 5 * (1 - np.exp(-t * 18)))) * np.exp(-t * 6) * 0.8
    out = np.zeros(total + len(t), "float32")
    grid = [a + (b - a) * q / 4 for a, b in zip(times[:-1], times[1:]) for q in range(4)]
    for voice, sound in zip(BEATS[name], (kick, snare, hat, log)):
        for i, at in enumerate(grid):
            if voice and voice[i % 16] == "x":
                a = int(at * rate)
                if 0 <= a < total:
                    out[a:a + len(sound)] += sound * (0.8 if soft else 1.0) * (1.0 if i % 4 == 0 else 0.85)
    return out[:total, None].repeat(2, axis=1)


def parts_of(job, say):
    """(singing, tune) at 44.1 kHz, from what was kept, or made now."""
    import numpy as np
    import sherpa_onnx as so
    from .sound import read_pcm
    from .sound_worker import one, threads
    keep = Path(job["stems"])
    a, b = keep / "singing.npy", keep / "tune.npy"
    if not (a.exists() and b.exists()):
        say(event="progress", done=0, total=1, text="Telling the singing from the tune")
        x = read_pcm(job["path"], 44100, 2)
        d = job["model"]
        conf = so.OfflineSourceSeparationConfig(model=so.OfflineSourceSeparationModelConfig(spleeter=so.OfflineSourceSeparationSpleeterModelConfig(
            vocals=one(d, "vocals*.onnx"), accompaniment=one(d, "accompaniment*.onnx")), num_threads=max(1, threads())))
        # the library's inverse transform is not divided right at the very ends: a burst of a thousand times full loudness.
        # So the song is given with silence around it, which is cut off again (without this a remix is next to silent)
        pad = 8192
        got = so.OfflineSourceSeparation(conf).process(sample_rate=44100, samples=np.ascontiguousarray(np.pad(x, ((pad, 2 * pad), (0, 0))).T))
        keep.mkdir(parents=True, exist_ok=True)
        for file, stem in ((a, got.stems[0]), (b, got.stems[1])):
            np.save(file, np.clip(np.asarray(stem.data).T[pad:pad + len(x)], -2, 2).astype("float16"))
    return np.load(a).astype("float32"), np.load(b).astype("float32")


def level(x):
    import numpy as np
    peak = float(np.abs(x).max()) if len(x) else 0
    return x * (0.97 / peak) if peak > 0.97 else x


def work(job, say):
    """One job of the music process: index, look, split or remix."""
    import numpy as np
    from .sound import read_pcm, write_audio
    from .sound_worker import read_audio
    began = time.monotonic()
    do = job["do"]
    if do == "index":
        return build(job, say)
    if do == "look":                                       # tempo, key, how much singing
        x = read_audio(job["path"], 22050)
        middle = x[max(0, len(x) // 2 - 45 * 22050): len(x) // 2 + 45 * 22050]
        tempo, times = beats(middle, 22050)
        out = {"seconds": round(len(x) / 22050, 1), "tempo": round(tempo), "key": key_of(middle, 22050)}
        if job.get("model"):
            v, m = parts_of(job, say)
            loud = lambda s: float(np.sqrt((s.astype("float32") ** 2).mean()) + 1e-9)  # noqa: E731
            win = 44100
            out["singing"] = round(float(np.mean([loud(v[i:i + win]) > max(0.012, 0.18 * loud(m[i:i + win])) for i in range(0, len(v) - win, win)] or [0])), 2)
        return out
    if do == "split":
        v, m = parts_of(job, say)
        return {"files": [str(write_audio(Path(job["out"]) / f"{job['name']}-{n}.mp3", level(s), 44100)) for n, s in (("singing", v), ("tune", m))], "seconds": round(len(v) / 44100, 1), "took": round(time.monotonic() - began, 1)}
    singing, tune = float(job.get("singing", 1.0)), float(job.get("tune", 1.0))
    beat = job.get("beat") or ""
    if job.get("model") and (singing != tune or beat):
        v, m = parts_of(job, say)
        n = min(len(v), len(m))
        x, tune_only = v[:n] * singing + m[:n] * tune, m[:n]
    else:
        x = read_pcm(job["path"], 44100, 2) * max(singing, tune)
        tune_only = x
    tempo, times, was = float(job.get("tempo") or 1.0), None, None
    if beat or job.get("bpm"):
        say(event="progress", done=0, total=1, text="Finding the beat")
        mono = tune_only.mean(axis=1)[::2]
        was, times = beats(mono, 22050)
        if job.get("bpm") and was:
            want = float(job["bpm"])
            tempo = min((want / (was * k) for k in (0.5, 1, 2)), key=lambda r: abs(np.log(r)))       # as little as possible: half or double time counts as the same
            tempo = float(np.clip(tempo, 0.7, 1.45))
            if was * tempo < 0.7 * want and len(times) > 1:     # the song counts half as fast as the style: a beat between two
                times = np.sort(np.concatenate([times, (times[:-1] + times[1:]) / 2]))
                was *= 2
            elif was * tempo > 1.5 * want:
                times, was = times[::2], was / 2
    say(event="progress", done=0, total=1, text="Mixing")
    x = stretched(x, 44100, tempo, float(job.get("pitch") or 0))
    if beat and times is not None and len(times) > 8:
        d = drums(times / tempo, len(x), 44100, beat, soft=beat == "lofi")
        x = level(x) * 0.78 + d * 0.5
    for e in job.get("effects") or []:
        x = filtered(x, 44100, EFFECTS.get(e) or [])
    fade = min(len(x), 44100 * 2)
    if fade:
        x[-fade:] *= np.linspace(1, 0, fade, dtype="float32")[:, None]
    dest = write_audio(Path(job["out"]) / f"{job['name']}.mp3", level(x), 44100)
    return {"path": str(dest), "seconds": round(len(x) / 44100, 1), "bpm": round(was * tempo) if was else None, "took": round(time.monotonic() - began, 1)}


# ------------------------------------------------------------------------------------------------- in the engine
class Music:
    def __init__(self, app):
        self.app, self.db = app, app.db
        self.loaded = self.last = self.remixed = None      # the index in memory; the song named last; the remix made last
        self.indexing = None

    @property
    def index_file(self):
        return self.app.paths.data / "music-index.npz"

    def model(self):
        return next((m["path"] for m in self.app.sound.models() if m["id"] == "spleeter" and m["ready"]), None)

    def folders(self):
        chosen = self.db.setting("music_folders", None)
        return [p for p in (Path(x).expanduser() for x in (chosen or [str(Path.home() / "Music")])) if p.is_dir()]

    def songs(self):
        """The index in memory, read again when it changed on disk."""
        import numpy as np
        f, names = self.index_file, self.index_file.with_suffix(".json")
        if not f.exists() or not names.exists():
            return None
        stamp = names.stat().st_mtime
        if not self.loaded or self.loaded["stamp"] != stamp:
            z = np.load(f)
            self.loaded = {"stamp": stamp, "songs": json.loads(names.read_text("utf-8"))["songs"], **{k: z[k] for k in ("hash", "at", "song")}}
        return self.loaded

    def status(self):
        have = self.songs()
        return {"songs": len(have["songs"]) if have else 0, "folders": [str(p) for p in self.folders()], "indexing": self.indexing, "separate": bool(self.model()),
                "songrec": bool(shutil.which("songrec")), "online": bool(self.db.setting("music_online", False)), "styles": list(STYLES)}

    async def run(self, job, status=None, track=None):
        return await self.app.sound._worker({"action": "music", **job}, status or (lambda *_: None), track)

    def index(self):
        """Learn the songs of the music folders, in the background; again only what changed."""
        if self.indexing:
            return self.indexing
        folders = self.folders()
        if not folders:
            raise ValueError("There is no music folder. Choose one under Audio → Talk.")
        self.indexing = {"started": time.time()}

        async def go(_row=None):
            try:
                return await self.run({"do": "index", "index": str(self.index_file), "folders": [str(p) for p in folders]})
            finally:
                self.indexing = None
                self.app.bus.publish("sound_changed")
        self.app.jobs.create("sound", "Learning your songs", go)
        return self.indexing

    async def loop(self):
        """New songs are learned once a day while nothing else goes on, if the user ever asked for the index."""
        while True:
            await asyncio.sleep(3600)
            try:
                if self.index_file.exists() and not self.indexing and not self.app.explorer.busy() and time.time() - self.index_file.with_suffix(".json").stat().st_mtime > 86400:
                    self.index()
            except Exception as exc:                       # noqa: BLE001
                self.app.log(f"music: {type(exc).__name__}: {exc}")

    # ---------------------------------------------------------------- which song
    async def playing(self):
        """[{title, artist, path, player}] of what players on this computer play now."""
        from .devices import sh
        if os.name == "nt":
            script = ("Add-Type -AssemblyName System.Runtime.WindowsRuntime; $a=([System.WindowsRuntimeSystemExtensions].GetMethods()|?{$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and "
                      "$_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'})[0]; function W($t,$r){$n=$a.MakeGenericMethod($r).Invoke($null,@($t)); $n.Wait(-1)|Out-Null; $n.Result}; "
                      "[Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager,Windows.Media.Control,ContentType=WindowsRuntime]|Out-Null; "
                      "$m=W ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager]::RequestAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager]); "
                      "$s=$m.GetCurrentSession(); if($s -and $s.GetPlaybackInfo().PlaybackStatus -eq 'Playing'){$p=W ($s.TryGetMediaPropertiesAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties]); "
                      "@{title=$p.Title;artist=$p.Artist}|ConvertTo-Json -Compress}")
            code, out = await sh(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], 8, self.app)
            try:
                d = json.loads(out.strip().splitlines()[-1])
                return [{"title": d["title"], "artist": d["artist"], "path": "", "player": ""}] if code == 0 and d.get("title") else []
            except (ValueError, IndexError, KeyError):
                return []
        if sys.platform == "darwin":
            return []
        code, out = await sh(["busctl", "--user", "list", "--no-legend"], 4, self.app)
        names = re.findall(r"^(org\.mpris\.MediaPlayer2\.\S+)", out, re.M) if code == 0 else []

        async def one(name):
            c, text = await sh(["busctl", "--user", "--json=short", "get-property", name, "/org/mpris/MediaPlayer2", "org.mpris.MediaPlayer2.Player", "PlaybackStatus", "Metadata"], 4, self.app)
            try:
                rows = [json.loads(x) for x in text.strip().splitlines()]
                if c or rows[0]["data"] != "Playing":
                    return None
                m = {k: v.get("data") for k, v in rows[1]["data"].items()}
            except (ValueError, IndexError, KeyError, AttributeError):
                return None
            from urllib.parse import unquote, urlsplit
            url = str(m.get("xesam:url") or "")
            artist = m.get("xesam:artist") or []
            return {"title": str(m.get("xesam:title") or ""), "artist": ", ".join(artist) if isinstance(artist, list) else str(artist), "player": name.rsplit(".", 1)[-1],
                    "path": unquote(urlsplit(url).path) if url.startswith("file://") else ""}
        found = [r for r in await asyncio.gather(*(one(n) for n in names[:6])) if r and r["title"]]
        return found

    def match(self, samples):
        have = self.songs()
        if not have:
            return None
        got = find(have, samples)
        if not got:
            return None
        s = have["songs"][got[0]["song"]]
        return {"title": s["title"] or Path(s["path"]).stem, "artist": s["artist"], "path": s["path"], "seconds": got[0]["seconds"], "score": got[0]["score"]}

    async def ask_songrec(self, wav):
        from .devices import sh
        code, out = await sh(["songrec", "audio-file-to-recognized-song", str(wav)], 20, self.app)
        try:
            t = json.loads(out[out.index("{"):]).get("track") or {}
            return {"title": t["title"], "artist": t.get("subtitle") or "", "path": ""} if code == 0 and t.get("title") else None
        except (ValueError, KeyError):
            return None

    # ---------------------------------------------------------------- a song by what the user calls it
    def named(self, words):
        """A file of the user's by title, artist or file name."""
        from .tools.computer import best, clean, look_for
        have = self.songs()
        if have:
            names = {f"{s['title'] or Path(s['path']).stem} {s['artist']}": s["path"] for s in have["songs"]}
            hit = best(words, list(names)) or [n for n in names if clean(words) and all(w in clean(n) for w in clean(words).split())]
            if hit and Path(names[hit[0]]).is_file():
                return names[hit[0]]
        found = look_for(words, self.folders(), lambda p: False, SOUND, 3, 1)
        return str(found[0]) if found else None

    def stems(self, path):
        p = Path(path)
        return str(self.app.paths.data / "stems" / hashlib.sha1(f"{p}{p.stat().st_mtime}{p.stat().st_size}".encode()).hexdigest()[:16])

    def tidy(self, most=2e9):
        """The parts kept for later remixes: at most two gigabytes, the oldest go."""
        root = self.app.paths.data / "stems"
        rows = sorted((d for d in root.glob("*") if d.is_dir()), key=lambda d: d.stat().st_mtime, reverse=True) if root.exists() else []
        size = 0
        for d in rows:
            size += sum(f.stat().st_size for f in d.glob("*"))
            if size > most:
                shutil.rmtree(d, ignore_errors=True)
