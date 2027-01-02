"""Music on this computer, in parts that are kept (2.73.0).

Until 2.72 a piece was one run of each music program with a limit of 90 minutes. A piece of four minutes on a laptop's
processor did not fit, and everything was thrown away at the limit. Measured here with the real programs (the pinned
acestep.cpp, two processor cores; the numbers are seconds of work for one second of music):

    drawing the sound, one step      0.49 for 30 s, 0.42 for 60 s, 0.47 for 120 s, 0.64 for 234 s: long pieces cost more
    turning it into samples          4.5 with the program's own tiles (256 frames, 64 of them overlap on each side, so
                                     everything is done twice), 2.5 with an overlap of 16

The decoder looks 9 frames to each side, so an overlap of 16 gives the same samples, bit for bit (tried with the real
program: no difference at 16 and at 10, a difference at 6).

What happens now
  One plan            ace-lm plans the whole piece once (its melody, drums and form, five codes a second).
  Several parts       ace-synth draws it a part at a time from that one plan. Parts overlap, and are joined in the overlap
                      on a bar line. Each part is a file as soon as it exists: it can be heard, and it is never made twice.
  Kept                The plan and the parts lie in the job's folder until the piece is finished. A stop, a failure, a crash
                      or a restart loses at most the part in hand.
  No clock            A program is ended when it does nothing for a quarter of an hour, not when it works for long.
  Drawn, then decoded  2.74.0: what ace-synth has drawn is kept before it is turned into samples (`--dump`; neural-codec,
                      which comes with the engine, does the rest, with the same samples bit for bit). On a laptop's own
                      chip the drawing works and the decoding is what its driver resets: ggml's Vulkan code cuts its work
                      by the size of matrix products, and the decoder has hardly any, so it is handed over in lumps too
                      long for the driver. So the chip draws, the processor decodes, and no drawing is lost.
  Two at once         On the chip and on the processor (sound_pool.py, Places). Both share one computer's heat and memory,
                      so whether drawing on both pays is measured while it happens (`together`).

A song with words is drawn in one go unless parts are asked for: the words of a part are not known."""
import hashlib
import json
import re
from pathlib import Path

CODES = 5                 # codes a second in a plan
FIRST, PART = 30, 60      # seconds: the first part is short, to be heard soon; longer parts have fewer seams
CHIP_PART = 30            # on a graphics chip that gave up on a long piece: short pieces of work do not trip its driver
MARGIN = 2.0              # what a part has beyond its seam on each side; the first and last moments of a render fade
BLEND = 1.0               # seconds over which one part turns into the next
TILES = ["--vae-chunk", "256", "--vae-overlap", "16"]
QUIET_MINUTES = 15


def tempo(prompt):
    """The beats a minute a description names ("112 BPM", "90 beats a minute"), or None."""
    m = re.search(r"\b(\d{2,3})\s*(?:-\s*\d{2,3}\s*)?(?:bpm|beats?\s*(?:per|a|/)\s*min)", prompt or "", re.I) \
        or re.search(r"\b(?:bpm|tempo)\D{0,12}(\d{2,3})\b", prompt or "", re.I)
    n = int(m.group(1)) if m else 0
    return n if 40 <= n <= 220 else None


def seams(seconds, bpm=None, signature=4, first=FIRST, part=PART):
    """Where a piece is cut: [0, …, seconds], each cut on the bar line nearest to the wanted place. A rest shorter than
    half a part belongs to the part before it."""
    bar = 60.0 / bpm * (signature or 4) if bpm else 0.0
    cuts, at, want = [0.0], 0.0, first
    while seconds - at > want * 1.5:
        at += want
        place = round(at / bar) * bar if bar else at
        cuts.append(round(place, 3) if place > cuts[-1] + 5 else round(at, 3))
        at, want = cuts[-1], part
    return cuts + [round(float(seconds), 3)]


def window(cuts, i, total_codes):
    """The codes of part i (first, one past the last): the part and its margins, on the grid of the codes."""
    a = 0 if i == 0 else max(0, int((cuts[i] - MARGIN) * CODES))
    b = total_codes if i == len(cuts) - 2 else min(total_codes, int((cuts[i + 1] + MARGIN) * CODES + 0.999))
    return a, b


def join(parts, cuts, rate):
    """Parts ([(samples (n, 2), second at which they begin)]) as one piece. At each seam the later part is set to the
    loudness of the earlier one (every render is brought to its own full level), then one fades into the other."""
    import numpy as np
    out = np.asarray(parts[0][0], dtype="float32").copy()
    for i, (samples, begins) in enumerate(parts[1:], 1):
        seam, half = cuts[i], BLEND / 2
        a, b = int((seam - half) * rate), int((seam + half) * rate)
        off = int(round(begins * rate))
        b = min(b, len(out), off + len(samples))
        new = np.asarray(samples, dtype="float32")
        old_bit, new_bit = out[max(0, a - rate // 2):b], new[max(0, a - rate // 2 - off):b - off]
        if b - a < rate * BLEND * 0.5:                    # (a part shorter than it should be: put behind, no blend)
            out = np.concatenate([out[:max(a, 0)], new[max(0, a - off):]])
            continue
        loud = [float(np.sqrt(np.mean(np.square(x)))) if len(x) else 0.0 for x in (old_bit, new_bit)]
        gain = min(2.0, max(0.5, loud[0] / loud[1])) if min(loud) > 1e-3 else 1.0
        ramp = np.linspace(0.0, 1.0, b - a, dtype="float32")[:, None]
        mine, theirs = out[a:b], new[a - off:b - off] * gain
        # the same plan drawn twice is nearly the same sound: then a straight blend keeps the level; two different
        # sounds need the curve that keeps the power
        like = float(np.sum(mine * theirs) / (np.sqrt(np.sum(mine ** 2) * np.sum(theirs ** 2)) + 1e-9))
        bend = 1.0 - 0.5 * min(1.0, max(0.0, 1.0 - like))
        out = np.concatenate([out[:a], mine * (1 - ramp) ** bend + theirs * ramp ** bend, new[b - off:] * gain])
    peak = float(np.abs(out).max()) if len(out) else 0.0
    return out * (0.97 / peak) if peak > 0.97 else out


def signature_of(text):
    m = re.match(r"\s*(\d+)", str(text or ""))
    return int(m.group(1)) if m and 2 <= int(m.group(1)) <= 12 else 4


def codes_of(plan):
    return [c for c in str(plan.get("audio_codes") or "").split(",") if c.strip()]


# --------------------------------------------------------------------- two pieces at once
PAYS = 1.1                # two drawings at once must do this many times the work of the chip alone
AGAIN = 7 * 86400         # seconds after which a computer where it did not pay is tried again


class Beside(Exception):
    """Drawing this piece beside the other one costs more than it brings."""


class Drawn(Exception):
    """The drawing is on the disk; the program that drew it is not needed any more."""


def middle(values):
    values = sorted(values)
    return values[len(values) // 2] if values else None


def together(chip, mine, usual=None, other=None):
    """How many times the work of the chip alone both do now. `chip` and `mine` are steps [(began, ended, seconds of
    work for a second of music, what other music was made meanwhile: Pool.company)], `usual` what a step on the chip takes
    when none was seen alone, `other` what one of this piece would take there when its model is another. None while too little is known: two steps of the one and three of the other."""
    # (the latest, because heat changes the pace; and when the chip was never seen alone, its pace beside a plan)
    alone = middle([s[2] for s in chip if not s[3]][-12:]) or usual or middle([s[2] for s in chip if s[3] == 2][-12:])
    joined = mine[0][0] if mine else 0
    both = [s[2] for s in chip if s[3] == 1 and s[0] >= joined]
    if not alone or len(both) < 2 or len(mine) < 3:
        return None
    return round(alone / middle(both[-6:]) + (other or alone) / middle([s[2] for s in mine[-6:]]), 2)


def latent(dump, dest):
    """The drawing ace-synth wrote with --dump (how many dimensions, their sizes, then 64 floats a frame) as the file
    neural-codec reads (only the floats). False when it is not whole."""
    try:
        data = Path(dump).read_bytes()
    except OSError:
        return False
    head = [int.from_bytes(data[i:i + 4], "little") for i in (0, 4, 8)]
    if head[0] != 2 or head[2] != 64 or head[1] < 1 or len(data) != 12 + head[1] * 256:
        return False
    beside = Path(dest).with_name(Path(dest).name + ".new")
    beside.write_bytes(data[12:])
    beside.replace(dest)
    return True


# --------------------------------------------------------------------- how fast this computer is
def speed_key(model_id):
    return f"music_speed:{model_id}"


def learn(db, model_id, where, phase, worked, seconds, steps=1):
    """Remember what this computer needed: seconds of work for a second of music (for a step, when drawing)."""
    if worked <= 0 or seconds <= 0:
        return
    kept = db.setting(speed_key(model_id), {}) or {}
    row = dict(kept.get(where) or {})
    now = worked / seconds / max(1, steps)
    row[phase] = round(now if phase not in row else 0.5 * row[phase] + 0.5 * now, 4)
    db.set_setting(speed_key(model_id), {**kept, where: row})


def forecast(db, model_id, seconds, steps, versions=1, where=None, first=None):
    """Seconds a piece takes here, from what earlier ones took; None before the first. With `first`, the seconds until
    the first part can be heard."""
    kept = db.setting(speed_key(model_id), {}) or {}
    row = kept.get(where) if where else min((r for r in kept.values() if r.get("step") and r.get("decode")),
                                            key=lambda r: r["step"] * steps + r["decode"], default=None)
    if not row or not row.get("step") or not row.get("decode"):
        return None
    part = first or seconds * versions
    return round(seconds * versions * row.get("plan", 0.5) + part * (row["step"] * steps + row["decode"]) + 15)


def folder_name(what, asked):
    """A folder for work that was asked for by a chat or an agent: the same request finds what it had made before."""
    return f"{what}_" + hashlib.sha1(json.dumps(asked, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:20]


def read(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write(path, data):
    """Written beside, then put in place: a crash leaves the old file or the new one, never half of one."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    beside = path.with_name(path.name + ".new")
    beside.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    beside.replace(path)
