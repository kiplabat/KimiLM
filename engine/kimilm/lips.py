"""Which shape the mouth has at every moment of a recording (2.66.0), for Kimi's face.

A voice gives sound, and its sounds as text (phonemes), but not when each one is said. `align` finds that: every sound
has a usual length and a usual spread of energy over low and high tones (an "s" hisses, a "p" is silent, an "a" is
loud and low), and the best way through the recording that keeps their order is searched (Viterbi, over 12.5 ms
steps). The usual values were measured on 108 sentences in eight of Kokoro's voices whose true timing is known from
inside the model; On voices it was not measured on, half the sounds
begin within 13 ms of the true moment and nine in ten within 50 ms.

What comes out is a list of [second, shape, how strongly]: the fifteen mouth shapes that faces are made with
(sil PP FF TH DD kk CH SS nn RR aa E ih oh ou). The face blends from one to the next (faces/face.js)."""
import json
import re
from pathlib import Path

SHAPES = ("sil", "PP", "FF", "TH", "DD", "kk", "CH", "SS", "nn", "RR", "aa", "E", "ih", "oh", "ou")
RATE, HOP, SIZE = 24000, 300, 720
STEP = HOP / RATE
WEIGHT, SOUND = 2.0, 0.2
# a sound → the shapes it goes through, each with its strength; a diphthong moves from one to another
MOUTH = {**{c: ("PP", 1.0) for c in "pbmɱ"}, **{c: ("FF", 0.95) for c in "fvʋɸβ"}, **{c: ("TH", 0.85) for c in "θð"},
         **{c: ("DD", 0.7) for c in "tdɾʈɖT"}, **{c: ("nn", 0.7) for c in "nlɲɳɴʎɭ"}, **{c: ("kk", 0.65) for c in "kɡgŋxχɣqʔhɟcç"},
         **{c: ("CH", 0.9) for c in "ʃʒʧʤɕʑʂ"}, **{c: ("SS", 0.8) for c in "szʦʣ"}, **{c: ("RR", 0.75) for c in "ɹrɻʁɽ"},
         **{c: ("aa", 0.95) for c in "aɑæɐ"}, **{c: ("aa", 0.6) for c in "ʌ"}, **{c: ("E", 0.8) for c in "ɛeɜɚø"}, **{c: ("E", 0.45) for c in "əᵊᵻɤ"},
         **{c: ("ih", 0.8) for c in "iɪjɨʝy"}, **{c: ("oh", 0.9) for c in "ɔɒoœ"}, **{c: ("ou", 0.95) for c in "uʊwɯɰɥ"},
         "A": (("E", 0.85), ("ih", 0.7)), "I": (("aa", 0.95), ("ih", 0.7)), "O": (("oh", 0.9), ("ou", 0.9)), "Q": (("E", 0.6), ("ou", 0.9)),
         "W": (("aa", 0.95), ("ou", 0.9)), "Y": (("oh", 0.9), ("ih", 0.7))}
PAUSE = ".,!?;:—…"
# letters, for a voice whose sounds are not known: near enough for a mouth
SPELL = [("tion", "ʃən"), ("sch", "ʃ"), ("tch", "ʧ"), ("igh", "I"), ("ch", "ʧ"), ("sh", "ʃ"), ("ph", "f"), ("th", "θ"), ("ng", "ŋ"), ("ck", "k"), ("qu", "kw"), ("wh", "w"),
         ("ee", "i"), ("ea", "i"), ("oo", "u"), ("ou", "W"), ("ow", "O"), ("oa", "O"), ("oi", "Y"), ("oy", "Y"), ("ai", "A"), ("ay", "A"), ("au", "ɔ"), ("aw", "ɔ"),
         ("a", "a"), ("e", "ɛ"), ("i", "ɪ"), ("o", "o"), ("u", "u"), ("y", "i"), ("c", "k"), ("x", "ks"), ("j", "ʤ"), ("r", "ɹ")]
_table = None


def table():
    global _table
    if _table is None:
        import numpy as np
        raw = json.loads(Path(__file__).with_name("lips.json").read_text(encoding="utf-8"))
        _table = {k: (v[0], v[1], np.array(v[2]), np.array(v[3])) for k, v in raw.items()}
    return _table


def spelled(text):
    """The sounds of a text by its letters."""
    out = []
    for word in re.findall(r"[^\W\d_]+|[.,!?;:…—]", (text or "").lower()):
        i = 0
        if word in PAUSE:
            out.append(word)
            continue
        while i < len(word):
            for a, b in SPELL:
                if word.startswith(a, i):
                    out.append(b)
                    i += len(a)
                    break
            else:
                if word[i] in MOUTH and not (i and word[i] == word[i - 1]):
                    out.append(word[i])
                i += 1
    return "".join(out)


def units(sounds):
    """The sounds that take time, in order: marks for stress and spaces belong to the sound after them."""
    out = ["."]
    for c in sounds:
        if c in PAUSE:
            if out[-1] != ".":
                out.append(".")
        elif c in MOUTH:
            out.append(c)
        elif c == "ː" and len(out) > 1:
            out.append(out[-1])
    return out if out[-1] == "." else [*out, "."]


def picture(samples):
    """The energy in seven bands every 12.5 ms, against the loudest of the recording (dB / 10)."""
    import numpy as np
    x = np.asarray(samples, dtype="float32")
    x = np.concatenate([np.zeros(SIZE // 2, "float32"), x, np.zeros(SIZE, "float32")])
    n = max(1, (len(x) - SIZE) // HOP)
    frames = np.lib.stride_tricks.sliding_window_view(x, SIZE)[::HOP][:n] * np.hanning(SIZE)
    power = np.abs(np.fft.rfft(frames, 1024, axis=1)) ** 2
    edges = [int(f / RATE * 1024) for f in (60, 350, 750, 1400, 2400, 4000, 6500, 11000)]
    bands = np.stack([power[:, a:b].sum(1) for a, b in zip(edges, edges[1:])], 1)
    top = np.percentile(bands.sum(1), 95) + 1e-9
    look = np.maximum(np.log10(bands / top + 1e-6), -6)
    loud = look.max(1) > -1.5
    if loud.sum() > 8:                                    # a deep voice and a bright one alike: against this voice's own average
        look = np.maximum(look - look[loud].mean(0) * 0.7, -5)
    edge = np.pad(look, ((3, 3), (0, 0)), mode="edge")    # and how it is changing: sounds begin where the picture changes
    return np.concatenate([look, edge[6:] - edge[:-6]], 1)


def align(samples, sounds):
    """[(sound, start, end)] in seconds. `samples` is mono at 24 kHz."""
    import numpy as np
    names, look, usual = units(sounds), picture(samples), table()
    T, N = len(look), len(names)
    plain = usual["ə"]
    rows = [usual.get(c, plain) for c in names]
    if T < N * 2:                                         # more sounds than time: share it out
        cuts = np.linspace(0, T, N + 1) * STEP
        return [(c, float(a), float(b)) for c, a, b in zip(names, cuts, cuts[1:])]
    # how unlikely each step of the recording is for each sound, added up along the time
    cost = np.stack([(((look - m) / s) ** 2 / 2 + np.log(s)).sum(1) for _, _, m, s in rows])
    total = np.concatenate([np.zeros((N, 1)), np.cumsum(cost, 1)], 1)
    speech = sum(r[0] for c, r in zip(names, rows) if c != ".")
    loud = int((look[:, :7].max(1) > -1.5).sum())
    pace = min(2.2, max(0.45, loud / max(1.0, speech)))    # this voice, at this speed
    INF = 1e12
    best, back = np.full(T + 1, INF), []
    best[0] = 0
    for i, (length, spread, *_rest) in enumerate(rows):
        pause = names[i] == "."
        most = T if pause else min(T, max(12, int(length * pace * 4) + 4))
        least = 0 if pause else 2
        new, frm = np.full(T + 1, INF), np.zeros(T + 1, dtype=int)
        lens = np.arange(least, min(most, T) + 1)
        if pause:
            toll = np.where(lens == 0, 1.2, 0.02 * lens)
        else:
            toll = (np.log((lens + 0.5) / (length * pace)) / spread) ** 2 / 2
        for k, d in enumerate(lens):
            c = best[: T + 1 - d] + toll[k] * WEIGHT + (total[i, d:] - total[i, : T + 1 - d]) * SOUND
            better = c < new[d:]
            new[d:][better], frm[d:][better] = c[better], np.arange(0, T + 1 - d)[better]
        best = new
        back.append(frm)
    out, t = [], T
    for i in range(N - 1, -1, -1):
        s = int(back[i][t])
        out.append((names[i], s * STEP, t * STEP))
        t = s
    return out[::-1]


def shapes(samples, sounds):
    """[[second, shape, strength]]: from this second on the mouth goes to this shape. Loud speech opens it wider."""
    import numpy as np
    x = np.asarray(samples, dtype="float32")
    if not len(x):
        return []
    level = lambda a, b: float(np.sqrt(np.mean(x[int(a * RATE):max(int(a * RATE) + 1, int(b * RATE))] ** 2)) if b > a else 0)   # noqa: E731
    usual = float(np.sqrt(np.mean(x ** 2))) + 1e-6
    out = []
    for c, a, b in align(x, sounds):
        if b <= a:
            continue
        steps = (("sil", 1.0),) if c == "." else MOUTH[c] if isinstance(MOUTH[c][0], tuple) else (MOUTH[c],)
        for k, (shape, strength) in enumerate(steps):
            at = a + (b - a) * (0.55 if k else 0)
            if shape in ("aa", "E", "ih", "oh", "ou"):
                strength *= min(1.15, max(0.6, 0.55 + 0.4 * level(a, b) / usual))
            row = [round(at, 3), SHAPES.index(shape), round(strength, 2)]
            if out and out[-1][1] == row[1]:
                out[-1][2] = max(out[-1][2], row[2])
            else:
                out.append(row)
    return out


def guess(samples):
    """The same from the sound alone, for a voice whose words are not known here: how wide the mouth is follows the
    loudness, and its shape the tone. Less exact: it opens and closes in time, and an "f" may look like an "s"."""
    import numpy as np
    x = np.asarray(samples, dtype="float32")
    if len(x) < RATE // 20:
        return []
    n = max(1, (len(x) - SIZE) // HOP)
    frames = np.lib.stride_tricks.sliding_window_view(np.pad(x, (0, SIZE)), SIZE)[::HOP][:n] * np.hanning(SIZE)
    power = np.abs(np.fft.rfft(frames, 1024, axis=1)) ** 2
    band = lambda a, b: power[:, int(a / RATE * 1024):int(b / RATE * 1024)].sum(1)       # noqa: E731
    all_, low, mid, high, hiss = band(60, 11000) + 1e-9, band(60, 500), band(500, 1100), band(1100, 3000), band(4000, 11000)
    level = np.sqrt(all_ / (np.percentile(all_, 92) + 1e-9))
    out = []
    for i in range(0, n, 4):                              # twenty shapes a second
        s = slice(i, i + 4)
        loud, total = float(level[s].mean()), float(all_[s].sum())
        if loud < 0.06:
            shape, w = "sil", 1.0
        elif hiss[s].sum() / total > 0.45:
            shape, w = "SS", 0.7
        else:
            m, h, lo = mid[s].sum() / total, high[s].sum() / total, low[s].sum() / total
            shape = "aa" if m > 0.3 else "ih" if h > 0.12 else "E" if h > 0.05 else "ou" if lo > 0.85 else "oh"
            w = min(1.0, 0.25 + 0.7 * loud)
        row = [round(i * STEP, 3), SHAPES.index(shape), round(w, 2)]
        if out and out[-1][1] == row[1]:
            out[-1][2] = max(out[-1][2], row[2])
        else:
            out.append(row)
    return out
