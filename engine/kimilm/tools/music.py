"""Songs and voices as tools (2.65.0; music.py does the work): which song is this, who is talking, the singing apart
from the tune, tempo and key, a remix. Like the computer's tools they take words and answer with a sentence."""
import asyncio
import re
import time
from pathlib import Path

from ..music import BEATS, STYLES
from . import Tool, ToolError
from .computer import best, clean

SELF = re.compile(r"^(?:|it|this|that|this song|that song|the song|this one|the tune|this tune|the track|this track|what(?:'s| is) playing|the music|my song)$")


def by(s):
    return f"{s['title']}" + (f" by {s['artist']}" if s.get("artist") else "")


async def heard(ctx):
    """The last seconds the microphone heard, as samples, or None."""
    path = await ctx.app.live.record_room()
    if not path:
        return None, None
    from ..sound_worker import read_audio
    return await asyncio.to_thread(read_audio, path, 8000), path


async def what_song(ctx):
    m = ctx.app.music
    now = await m.playing()
    if now:
        m.last = now[0]
        return f"This is {by(now[0])}."
    samples, path = await heard(ctx)
    if samples is None:
        raise ToolError("Nothing on this computer says it is playing a song, and the microphone is off.")
    try:
        hit = await asyncio.to_thread(m.match, samples)
        if not hit and m.status()["songrec"] and ctx.app.db.setting("music_online", False):
            hit = await m.ask_songrec(path)
    finally:
        Path(path).unlink(missing_ok=True)
    if hit:
        m.last = hit
        return f"This is {by(hit)}."
    s = m.status()
    if not s["songs"] and s["folders"] and not s["indexing"]:
        m.index()
        return "I don't know your songs yet. I'm learning the ones in your music folder now; ask me again in a few minutes."
    return "I don't recognise it. It is not in your own music" + ("." if s["online"] and s["songrec"] else ", which is all I know without the internet. With SongRec I could ask Shazam: see Audio, Talk.")


async def pick(ctx, song=""):
    """The file of a song: a path, a name, or "it": what plays, what was named last, what this chat made last."""
    m = ctx.app.music
    if not SELF.match(clean(song)):
        try:
            p = ctx.resolve(song)
            if p.is_file():
                return str(p)
        except Exception:                                  # noqa: BLE001 — then it is a name
            pass
        path = await asyncio.to_thread(m.named, song)
        if not path:
            raise ToolError(f"I found no song called {song} in your music.")
        return path
    for s in [*(await m.playing()), m.last or {}]:
        if s.get("path") and Path(s["path"]).is_file():
            return s["path"]
    row = ctx.app.db.one("SELECT path FROM media WHERE kind='audio' AND chat_id=? ORDER BY created DESC LIMIT 1", (ctx.chat["id"],))
    if row and Path(row["path"]).is_file():
        return row["path"]
    if m.last:
        raise ToolError(f"I know the song, {by(m.last)}, but I need its file, and it is not in your music folder.")
    raise ToolError("Which song? Say its name, or attach the file.")


def need(ctx):
    model = ctx.app.music.model()
    if not model:
        raise ToolError("I need the Singing and tune model for that, 47 megabytes. You can get it under Audio, Talk.")
    return model


def show(ctx, path, what, seconds):
    record = ctx.app.sound._record(Path(path), what, "remix", {"mode": "mix", "seconds": seconds}, ctx.chat["id"], "local")
    ctx.notes.setdefault("media", []).append({"id": record["id"], "kind": "audio", "path": record["path"], "name": record["name"], "prompt": what, "model": "remix", "source": "local", "params": record["params"]})


async def split_song(ctx, song="", play=""):
    model, path = need(ctx), await pick(ctx, song)
    m = ctx.app.music
    out = await m.run({"do": "split", "path": path, "stems": m.stems(path), "model": model, "out": str(ctx.primary / "sound"), "name": re.sub(r"[^\w -]+", "", Path(path).stem)[:50]}, ctx.progress)
    for f, what in zip(out["files"], ("the singing", "the tune")):
        show(ctx, f, f"{Path(path).stem}: {what}", out["seconds"])
    want = 0 if re.search(r"sing|voc|voice", str(play)) else 1 if re.search(r"tune|music|instr|melod", str(play)) else None
    if want is not None:
        ctx.app.bus.publish("play_audio", path=out["files"][want])
    await asyncio.to_thread(m.tidy)
    return f"Done: the singing and the tune of {Path(path).stem} are two files now." + ("" if want is None else f" Here is {'the singing' if want == 0 else 'the tune'}.")


async def about_song(ctx, song=""):
    path = await pick(ctx, song)
    m = ctx.app.music
    out = await m.run({"do": "look", "path": path, "stems": m.stems(path), "model": m.model()}, ctx.progress)
    sung = out.get("singing")
    return f"{Path(path).stem}: about {out['tempo']} beats a minute, probably in {out['key']}" + ("" if sung is None else ", without singing" if sung < 0.08 else f", with singing in {100 * sung:.0f} percent of it") + "."


async def remix_song(ctx, song="", style="", tempo=None, pitch=None, singing=None, tune=None, beat=""):
    m = ctx.app.music
    again = m.remixed if SELF.match(clean(song)) and m.remixed and time.time() - m.remixed["at"] < 1800 else None
    path = again["path"] if again else await pick(ctx, song)
    want = dict(again["want"]) if again else {}
    name = ""
    if style:
        found = best(style, list(STYLES)) or [s for s in STYLES if clean(s) in clean(style)]
        if not found and not (tempo or pitch or beat or singing is not None or tune is not None):
            return f"I can do {', '.join(STYLES)}. Which one?"
        name = found[0] if found else ""
        want = {k: v for k, v in want.items() if k in ("singing", "tune")} | dict(STYLES.get(name, {}))
    num = lambda v: None if v in (None, "") else float(v)  # noqa: E731
    if num(tempo):
        want["tempo"] = min(3.0, max(0.33, num(tempo) * (want.get("tempo") or 1.0 if again and not style else 1.0)))
        want.pop("bpm", None)
    if num(pitch) is not None:
        want["pitch"] = min(12, max(-12, num(pitch) + (want.get("pitch") or 0 if again and not style else 0)))
    for key, v in (("singing", num(singing)), ("tune", num(tune))):
        if v is not None:
            want[key] = min(2.0, max(0.0, v))
    if beat:
        want["beat"] = (best(beat, list(BEATS)) or ["house"])[0]
    if not want:
        return f"How? I can do {', '.join(STYLES)}, or change the tempo, the pitch, the singing and the beat. Which one?"
    parted = want.get("beat") or want.get("singing", 1.0) != want.get("tune", 1.0)
    model = m.model()
    if want.get("singing", 1.0) != want.get("tune", 1.0):
        model = need(ctx)
    title = re.sub(r"[^\w -]+", "", Path(path).stem)[:40]
    out = await m.run({"do": "remix", "path": path, "stems": m.stems(path), "model": model if parted else None, "out": str(ctx.primary / "sound"),
                       "name": f"{title}-{clean(name).replace(' ', '-') or 'remix'}-{time.strftime('%H%M%S')}", **want}, ctx.progress)
    m.remixed = {"path": path, "want": want, "at": time.time()}
    show(ctx, out["path"], f"{title}: {name or 'remix'}", out["seconds"])
    ctx.app.bus.publish("play_audio", path=out["path"])
    await asyncio.to_thread(m.tidy)
    return f"Here is {title}, {name or 'remixed'}" + (f", at {out['bpm']} beats a minute" if out.get("bpm") else "") + "."


async def learn_songs(ctx):
    ctx.app.music.index()
    return "I'm learning the songs in your music folder. After that I can name them when I hear them."


async def who_is_talking(ctx, me=False):
    live = ctx.app.live
    if not live.who_model():
        raise ToolError("I can't tell voices apart yet. Get Voices of people under Audio, Talk.")
    if not live.people():
        return "I don't know anyone's voice yet. Say: remember my voice, and your name."
    s = live.session
    asker = s.speaker if s else ""
    if me and str(me).lower() != "false":
        return f"You are {asker}." if asker else "I don't know your voice yet. Say: remember my voice, and your name."
    before = [v for v, at in (s.prints[:-1] if s else []) if time.monotonic() - at < 30]        # who spoke before the question
    v = before[-1] if before else (await live.hear_room()).get("print")
    name = live.who(v)[0]
    if name:
        return f"That is {name}."
    return "That is someone whose voice I don't know." if v else f"I only hear you{', ' + asker if asker else ''}."


async def remember_voice(ctx, name):
    live = ctx.app.live
    if not live.who_model():
        raise ToolError("I can't tell voices apart yet. Get Voices of people under Audio, Talk.")
    said = " ".join(w.capitalize() for w in clean(name).split() if w not in ("i", "am", "im", "my", "name", "is", "it", "s"))[:40]
    if not said or not live.session or not live.session.remember(said):
        raise ToolError("I need to hear you say a full sentence first. Say it once more: remember my voice, and your name.")
    return f"I'll know your voice now, {said}. It stays on this computer."


async def forget_voice(ctx, name):
    people = ctx.app.live.people()
    hit = best(name, list(people)) if clean(name) not in ("everyone", "all", "all voices", "every voice") else list(people)
    if not hit:
        raise ToolError(f"I don't know a voice called {name}.")
    ctx.app.db.set_setting("voice_people", {k: v for k, v in people.items() if k not in (hit if len(hit) == len(people) else hit[:1])})
    return f"I forgot {'every voice' if len(hit) > 1 and len(hit) == len(people) else hit[0] + chr(39) + 's voice'}."


S = lambda props, req=(): {"type": "object", "properties": props, "required": list(req)}  # noqa: E731
T, NUM = {"type": "string"}, {"type": "number"}
SONG = {**T, "description": "name or file; empty: the one that plays or was named last"}
TOOLS = [
    Tool("what_song", "Which song is playing, on this computer or in the room.", S({}), what_song, "control", label="Name the song", summary=lambda a: "Which song is this?"),
    Tool("split_song", "Separate the singing of a song from its tune, as two files.", S({"song": SONG, "play": {"enum": ["singing", "tune"]}}), split_song, "control", label="Singing and tune",
         summary=lambda a: f"Singing and tune of {a.get('song') or 'the song'}"),
    Tool("remix_song", "Remix a song: a style, or tempo (1.2 is faster), pitch (semitones), singing and tune (0 to 2, how loud), beat.",
         S({"song": SONG, "style": {"enum": list(STYLES)}, "tempo": NUM, "pitch": NUM, "singing": NUM, "tune": NUM, "beat": {"enum": list(BEATS)}}), remix_song, "control", label="Remix",
         summary=lambda a: f"Remix {a.get('song') or 'the song'} {a.get('style') or ''}".strip()),
    Tool("about_song", "Tempo, key and how much singing a song has.", S({"song": SONG}), about_song, "control", label="About a song", summary=lambda a: f"About {a.get('song') or 'the song'}"),
    Tool("learn_songs", "Learn the songs of the user's music folder, to name them when they are heard.", S({}), learn_songs, "control", label="Learn my songs", summary=lambda a: "Learn my songs"),
    Tool("who_is_talking", "Whose voice was heard (me: the voice of who asks).", S({"me": {"type": "boolean"}}), who_is_talking, "control", label="Whose voice", summary=lambda a: "Who is talking?"),
    Tool("remember_voice", "Remember the voice of who is speaking now, under a name.", S({"name": T}, ["name"]), remember_voice, "control", label="Remember a voice", summary=lambda a: f"Remember {a.get('name')}'s voice"),
    Tool("forget_voice", "Forget a voice (or everyone's).", S({"name": T}, ["name"]), forget_voice, "control", label="Forget a voice", summary=lambda a: f"Forget {a.get('name')}'s voice"),
]
