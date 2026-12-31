"""The ear and the mouth of a conversation (2.61.0): two processes that stay while someone talks with Kimi.

    python -m kimilm.voice_worker ear | mouth      (started by kimilm/live.py)

They are apart so that Kimi hears while it speaks, and so that listening for "Hey Kimi" costs little: the ear alone
stays, the mouth comes when a conversation begins and goes when it has been quiet for a while. Nothing heard is
written to disk or leaves these processes, except the text.

Messages, both ways: one letter, four bytes of length (big-endian), the content. J is JSON; A is sound, to the ear
mono 16-bit samples at 16 kHz, from the mouth four bytes (the number of the sentence) and mono 16-bit samples.

The ear
  Silero VAD says when somebody speaks; nothing else runs in silence.
  Asleep: the first seconds of every stretch of speech are compared with the wake phrase in two ways, and one is
  enough: a keyword spotter over the sounds (zipformer, 3 MB), and the fast recogniser's text, which writes a name
  it does not know in many ways ("Hey Kimmy", "Hey, Keemie", "Akimi"): WAKE takes those that sound like it and leaves
  "Hey Jimmy", "they keep me", "can we meet". Spellings taught by the user's own voice are added (`spellings`).
  Awake: what is said is transcribed as it goes, and the end of a turn is judged by the pause and by the words: a
  sentence that ends in "and" or "the" is given more time than one that is finished.
  While Kimi speaks: speech is first `maybe` (the window lowers Kimi's voice), then, by its words, an `interrupt`, a
  sound of agreement or Kimi's own voice coming back through the microphone (`carry_on`).
The mouth
  Says phrases as they come, a phrase at a time, and stops in the middle when told. With Kokoro the text is turned
  into sounds here, from the model's dictionary and, for words it lacks, sound_worker.pronounce: none is silent."""
import json
import queue
import re
import struct
import sys
import threading
import time
from pathlib import Path

from . import lips
from .sound_worker import espeak, load_tts, one, pronounce, read_audio, resample, threads

RATE, WINDOW = 16000, 512
# "Hey Kimi" as a recogniser that does not know the name writes it: a call, then k, a vowel, m, and an i or e
CALL = r"(?:hey|hay|hei|hi|hello|ok|okay|a|ay|oh|eh)"
NAME = r"[kc][wl]?(?:i|y|ee|ea|e|ey|ei|ie|u|ay|oi|ai|a|o)m+(?:y's|i's|ie's|ies|eye|eey|ie|ey|ee|i|y)"
WAKE = re.compile(rf"^\W*(?:{CALL}\W*{NAME}|(?:h?a|hai|hei|hey|hague\W*)\W*{NAME})\b[\s,.!?-]*", re.I)
SPOT = ("HH EY1 K IY1 M IY0", "HH EY1 K IH1 M IY0", "HH EY1 K IY1 M IY1", "HH EY1 K IY0 M IY0", "EY1 K IY1 M IY0",
        "HH EY1 K AY1 M IY0", "OW1 K EY1 K IY1 M IY0", "OW1 K EY1 K IH1 M IY0")
# a turn that ends in one of these is not over: the speaker is looking for the next word
OPEN = re.compile(r"\b(?:and|or|but|so|because|if|when|then|that|which|the|a|an|my|your|to|of|for|with|in|on|at|from|is|are|"
                  r"um+|uh+|erm*|hmm+|like|every|i|and then|let me)\W*$", re.I)
AGREE = re.compile(r"^\W*(?:(?:m+h+m*|mm+|hm+|uh[\s-]?huh|yeah|yep|yes|ok|okay|right|sure|good|great|nice|cool|i see|got it|wow|oh|ah|"
                   r"alright|exactly|true|thanks|thank you)\W*){1,3}$", re.I)
HALT = re.compile(r"^\W*(?:(?:no|hey|ok|okay|kimi|please)\W+)*(?:stop|wait|hold on|hang on|pause|quiet|be quiet|shut up|enough|"
                  r"never ?mind|cancel|one moment|just a (?:second|moment|minute)|no no)\b", re.I)

SHORT = re.compile(r"^\W*(?:no|nope|why|what|who|where|when|how|which|kimi|kimmy|sorry|repeat|again|louder|slower|faster|next|skip|bye|goodbye|good ?bye|goodnight|good ?night)\W*$", re.I)


def words(text):
    return re.findall(r"[a-z0-9']+", (text or "").lower())


def wake_match(text, spellings=()):
    """What is left after the wake phrase at the start of `text`, or None when it does not start with it."""
    m = WAKE.match(text or "")
    if m:
        return text[m.end():]
    for spelling in spellings:
        parts = [re.escape(w) for w in words(spelling)]
        m = re.match(r"^\W*" + r"\W+".join(parts) + r"\b[\s,.!?-]*", text or "", re.I) if parts else None
        if m:
            return text[m.end():]
    return None


def without_call(text):
    """Speech that began with the wake phrase, written another way this time: only what still looks like the call and
    the name goes. Nothing the user said may be lost with it ("tell me a long story" must not become "a long story")."""
    parts = text.split()
    if parts and re.fullmatch(CALL, re.sub(r"\W", "", parts[0]), re.I):
        parts = parts[1:]
        if parts and re.fullmatch(r"[kcgtq]\w{1,6}", re.sub(r"\W", "", parts[0]), re.I) and not re.fullmatch(
                r"(?:tell|give|get|can|could|call|check|create|take|turn|change|cancel|close|go|good|try|the|then|that|this|to|continue|count|compare)", re.sub(r"\W", "", parts[0]), re.I):
            parts = parts[1:]
    return " ".join(parts)


def letters(text):
    """The text as letters only, numbers as words: a recogniser writes "20 past 9" for "twenty past nine"."""
    from .sound import spell_english
    return re.sub(r"[^a-z]", "", spell_english(text or "").lower().replace(" and ", " "))


def likeness(heard, said):
    """How much of what was heard is somewhere in what Kimi is saying, 0 to 1: the fewest letters to change to find
    it there (a name or half a word is written wrongly, but not very differently)."""
    h, s = letters(heard), letters(said)[-400:]
    if not h or not s:
        return 0.0
    row = [0] * (len(s) + 1)                              # it may begin anywhere …
    for i, a in enumerate(h, 1):
        before, row = row, [i]
        for k, b in enumerate(s, 1):
            row.append(min(before[k] + 1, row[-1] + 1, before[k - 1] + (a != b)))
    return 1 - min(row) / len(h)                          # … and end anywhere


def is_echo(heard, said, least=0.62):
    return likeness(heard, said) >= least


class Pipe:
    """Messages over this process's input and output."""
    def __init__(self):
        self.out, self.lock, self.inbox = sys.stdout.buffer, threading.Lock(), queue.Queue()

    def send(self, letter, data):
        with self.lock:
            try:
                self.out.write(letter + struct.pack(">I", len(data)) + data)
                self.out.flush()
            except (BrokenPipeError, OSError, ValueError):
                self.inbox.put(None)

    def say(self, event, **data):
        self.send(b"J", json.dumps({"event": event, **data}, ensure_ascii=False).encode())

    def read(self, first=None):
        """Fills the inbox until the engine goes away. `first(message)` sees every message at once."""
        source = sys.stdin.buffer
        while True:
            head = source.read(5)
            if len(head) < 5:
                break
            size = struct.unpack(">I", head[1:])[0]
            data = source.read(size)
            if len(data) < size:
                break
            item = (head[:1], json.loads(data) if head[:1] == b"J" else data)
            if first:
                first(item)
            self.inbox.put(item)
        self.inbox.put(None)


# ------------------------------------------------------------------------------------------------------------- the ear
class Ear:
    def __init__(self, pipe, conf):
        import numpy as np
        import sherpa_onnx as so
        self.np, self.so, self.pipe, self.conf = np, so, pipe, conf
        c = so.VadModelConfig(silero_vad=so.SileroVadModelConfig(model=conf["vad"], threshold=float(conf.get("threshold") or 0.5),
                              min_silence_duration=0.1, min_speech_duration=0.1, max_speech_duration=60), sample_rate=RATE)
        self.vad = so.VoiceActivityDetector(c, buffer_size_in_seconds=70)
        self.recognizer = self.load(conf["model"])
        self.spotter = self.load_spotter(conf.get("wake")) if conf.get("wake") else None
        self.mode, self.said, self.spellings = "off", "", list(conf.get("spellings") or [])
        self.rest = np.zeros(0, dtype="float32")
        self.before = []                                # the last windows, so that a first word is whole
        self.tagger = self.load_tagger(conf["room"]) if conf.get("room") else None
        self.printer = self.load_printer(conf["who"]) if conf.get("who") else None
        self.lately, self.heard_room = [], 0            # the last fifteen seconds, in memory only: what "what was that noise?" is about
        self.reset()
        self.recognise(np.zeros(RATE // 2, dtype="float32"))        # the first run is slow: let it be this one

    def load(self, m):
        n = max(1, min(4, threads()))
        d = m["dir"]
        if m["family"] == "moonshine":
            return self.so.OfflineRecognizer.from_moonshine_v2(encoder=one(d, "encoder_model*"), decoder=one(d, "decoder_model*"),
                                                               tokens=one(d, "tokens.txt"), num_threads=n)
        return self.so.OfflineRecognizer.from_whisper(
            encoder=one(d, "*encoder.int8.onnx", "*encoder.onnx"), decoder=one(d, "*decoder.int8.onnx", "*decoder.onnx"),
            tokens=one(d, "*tokens.txt"), language=str(m.get("language") or ""), num_threads=n)

    def load_tagger(self, folder):
        so = self.so
        model = so.AudioTaggingModelConfig(zipformer=so.OfflineZipformerAudioTaggingModelConfig(model=one(folder, "model.int8.onnx")), num_threads=1)
        return so.AudioTagging(so.AudioTaggingConfig(model=model, labels=one(folder, "class_labels*.csv"), top_k=6))

    def load_printer(self, folder):
        return self.so.SpeakerEmbeddingExtractor(self.so.SpeakerEmbeddingExtractorConfig(model=one(folder, "*.onnx"), num_threads=1))

    def print_of(self, windows):
        """The voice in these windows as numbers (2.65.0): the same person's are alike, whatever is said. A few
        milliseconds; None for less than a second of sound."""
        if not self.printer or len(windows) * WINDOW < RATE:
            return None
        s = self.printer.create_stream()
        s.accept_waveform(RATE, self.np.concatenate(windows[-int(10 * RATE / WINDOW):]))
        s.input_finished()
        v = self.np.array(self.printer.compute(s))
        return [round(float(x), 4) for x in v / (self.np.linalg.norm(v) + 1e-9)]

    # ------------------------------------------------------------------ the room (2.63.0)
    def loudness(self, windows, part):
        """How loud (dB, 0 is the loudest there is) the windows are at that percentile."""
        if not windows:
            return -90.0
        rms = [float(self.np.sqrt(self.np.mean(x * x)) + 1e-6) for x in windows]
        return round(20 * float(self.np.log10(self.np.percentile(rms, part))), 1)

    def sounds(self, windows):
        """What kinds of sound these are: [[label, probability]], best first. Empty without the room model."""
        if not self.tagger or not windows:
            return []
        s = self.tagger.create_stream()
        s.accept_waveform(RATE, self.np.concatenate(windows[-int(8 * RATE / WINDOW):]))
        return [[e.name, round(float(e.prob), 2)] for e in self.tagger.compute(s)]

    def room(self, key, save=None):
        """The last seconds without the question itself: the loudest second and a half of it, and all of it."""
        heard = self.lately[: max(0, len(self.lately) - self.heard_room)] or self.lately
        if save:                                          # for a look-up of the song that plays: all of it, the question too
            from .sound_worker import write_wav
            write_wav(save, self.np.concatenate(self.lately) if self.lately else self.np.zeros(RATE, dtype="float32"), RATE)
        size, best = int(1.5 * RATE / WINDOW), None
        for i in range(0, max(1, len(heard) - size), 8):
            part = heard[i:i + size]
            loud = self.loudness(part, 80)
            if best is None or loud > best[0]:
                best = (loud, part)
        self.pipe.say("room", id=key, sounds=self.sounds(best[1] if best else []), all=self.sounds(heard), level=self.loudness(heard, 50), known=bool(self.tagger), saved=bool(save), print=self.print_of(heard))

    def load_spotter(self, folder):
        import tempfile
        file = Path(tempfile.gettempdir()) / f"kimilm-wake-{int(time.time() * 1000)}.txt"
        file.write_text("".join(f"{s} @wake\n" for s in SPOT), encoding="utf-8")
        try:
            return self.so.KeywordSpotter(tokens=one(folder, "tokens.txt"), encoder=one(folder, "encoder*chunk-16*.int8.onnx"),
                                          decoder=one(folder, "decoder*chunk-16*.onnx"), joiner=one(folder, "joiner*chunk-16*.int8.onnx"),
                                          keywords_file=str(file), num_threads=1, keywords_score=2.5, keywords_threshold=0.05)
        finally:
            file.unlink(missing_ok=True)

    def recognise(self, samples):
        stream = self.recognizer.create_stream()
        stream.accept_waveform(RATE, samples)
        self.recognizer.decode_stream(stream)
        text = re.sub(r"\bi\b(?=['’\s]|$)", "I", stream.result.text.strip())
        # a recogniser given breath or a door writes something short that nobody said
        return "" if not words(text) or re.fullmatch(r"[\W\d_]*|\W*[\[(].*[\])]\W*", text) else text

    def reset(self):
        self.now, self.quiet, self.looked, self.text, self.final_at = [], 0, 0, "", None
        self.woken, self.cut, self.verdict, self.unsure = None, 0, None, 0
        self.stream = self.spotter.create_stream() if self.spotter else None

    def set(self, data):
        if "mode" in data and data["mode"] != self.mode:
            self.mode = data["mode"]                    # off | asleep | awake
            if self.mode == "off":
                self.reset()
        if "said" in data:                              # what Kimi is saying now; "" when it is silent
            self.said = data["said"]
        if "spellings" in data:
            self.spellings = list(data["spellings"])

    def hear(self, data):
        if self.mode == "off":
            return
        np = self.np
        self.rest = np.concatenate([self.rest, np.frombuffer(data, dtype="<i2").astype("float32") / 32768])
        while len(self.rest) >= WINDOW:
            w, self.rest = self.rest[:WINDOW], self.rest[WINDOW:]
            self.window(w)

    def seconds(self):
        return len(self.now) * WINDOW / RATE

    def sound(self, start=0):
        return self.np.concatenate([self.np.zeros(RATE // 8, dtype="float32"), *self.now[start:], self.np.zeros(RATE // 8, dtype="float32")])

    def window(self, w):
        self.lately.append(w)
        del self.lately[:-int(15 * RATE / WINDOW)]
        self.vad.accept_waveform(w)
        speaks = self.vad.is_speech_detected()
        while not self.vad.empty():
            self.vad.pop()
        if not self.now:
            self.before = (self.before + [w])[-14:]                      # 0.45 s
            if speaks:
                self.now, self.before = self.before, []
                self.began = len(self.now)
                self.spoke = 1
                for x in self.now:
                    self.spot(x)
                self.pipe.say("speech", over=bool(self.said))
            return
        self.now.append(w)
        self.spot(w)
        self.quiet = 0 if speaks else self.quiet + 1
        self.spoke += speaks
        silence = self.quiet * WINDOW / RATE
        if self.mode == "asleep" and self.woken is None:
            self.asleep(silence)
        else:
            self.awake(silence)

    # ------------------------------------------------------------------ asleep: is it "Hey Kimi"?
    def spot(self, w):
        if self.stream is None or self.mode != "asleep" or self.woken is not None:
            return
        self.stream.accept_waveform(RATE, w)
        while self.spotter.is_ready(self.stream):
            self.spotter.decode_stream(self.stream)
            if self.spotter.get_result(self.stream):
                self.spotter.reset_stream(self.stream)
                return self.wake("sound", len(self.now))

    def asleep(self, silence):
        sec = self.seconds() - 0.45
        looks = (0.6, 0.9, 1.3, 1.8, 2.4)
        if self.looked < len(looks) and (sec >= looks[self.looked] or silence >= 0.3):
            self.looked = len(looks) if silence >= 0.3 else self.looked + 1
            if wake_match(self.recognise(self.sound()[: RATE * 3]), self.spellings) is not None:
                return self.wake("text", 0)
        if silence >= 0.5 or sec > 12:
            if sec > 12 and silence < 0.5:              # somebody talks on and on (or a radio plays): hear the end of it only
                self.before = self.now[-14:]
            self.reset()

    def wake(self, how, at):
        self.woken, self.cut, self.mode = how, at, "awake"
        self.looked = 0
        self.pipe.say("wake", how=how)

    # ------------------------------------------------------------------ awake: what is said, and is it finished?
    def transcript(self):
        """What is said, without the wake phrase. The spotter says "now" a little after the phrase, when the next
        words have begun: so the whole is read, and only the call is taken off its text. Speech long before the
        phrase (a talk in the room that turned to Kimi) is left out by the time of the call instead."""
        late = self.cut * WINDOW / RATE > 2.6
        text = self.recognise(self.sound(max(0, self.cut - 36) if late else 0))
        if not self.woken:
            return text
        rest = wake_match(text, self.spellings)
        if rest is not None:
            return rest
        kept = without_call(text)
        if kept == text and self.woken == "sound":      # written so differently that the call cannot be told: by time
            return self.recognise(self.sound(max(0, self.cut - 12)))
        return kept

    def awake(self, silence):
        sec = self.seconds()
        if silence >= 0.32 and self.final_at != len(self.now) - self.quiet:
            self.final_at = len(self.now) - self.quiet      # once for every pause
            self.text = self.transcript()
            self.judge(final=True)
            if self.text:
                self.pipe.say("partial", text=self.text)
        elif silence == 0 and (len(self.now) - self.looked) * WINDOW / RATE >= (0.35 if self.said and self.verdict is None else 0.7):
            self.looked = len(self.now)
            self.text = self.transcript()
            self.judge()
            if self.text and self.verdict != "own":
                self.pipe.say("partial", text=self.text)
        need = 1.5 if OPEN.search(self.text) else 0.6
        if silence >= need or sec >= 28:
            text, woken, own, voiced = self.text, self.woken, self.verdict, self.spoke * WINDOW / RATE
            if silence < need:
                text = self.transcript()                # half a minute without a pause: this much of it
            speech, rest = self.now[: max(1, len(self.now) - self.quiet)], [w for w in self.lately[: max(0, len(self.lately) - len(self.now))]]
            self.heard_room = len(self.now)
            room = {"level": self.loudness(speech, 80), "floor": self.loudness(rest or speech, 30), "sounds": self.sounds(speech) if text and own not in ("own", "agree") else [],
                    "print": self.print_of(speech) if text and own not in ("own", "agree") else None}
            self.reset()
            if own in ("own", "agree"):
                self.pipe.say("carry_on", why=own)
            elif text and not (voiced < 0.25 and not woken):
                self.pipe.say("utterance", text=text, seconds=round(sec, 2), woken=bool(woken), more=silence < need, **room)
            elif woken:
                self.pipe.say("utterance", text="", seconds=round(sec, 2), woken=True, more=False, **room)
            else:
                self.pipe.say("carry_on", why="nothing", **room)

    def judge(self, final=False):
        """Speech over Kimi's own: is it an interruption?"""
        from .spoken import is_stop
        if not self.said or self.verdict == "interrupt":
            return
        t = self.text
        sure = words(t) if final else words(t)[:-1]     # the last word may be half a word: "the wea" is no interruption
        like = likeness(" ".join(sure), self.said) if sure else 0.0
        if (HALT.match(t) or is_stop(t)) and not is_echo(t, self.said, 0.8):
            self.verdict = "interrupt"
        elif like >= (0.55 if final else 0.62):
            self.verdict = "own"
        elif AGREE.match(t):
            self.verdict = "agree" if final else self.verdict
        elif not final and (len(sure) < 2 or self.unsure < (2 if like > 0.42 else 1)):
            self.unsure += len(sure) >= 2               # it may be either: listen a little more (Kimi is quieter meanwhile)
        elif len(sure) >= 2 or (final and SHORT.match(t)):
            self.verdict = "interrupt"
        elif final:
            self.verdict = "agree"                      # one word that says nothing: "mhm" is written in many ways
        if self.verdict == "interrupt":
            self.pipe.say("interrupt", text=t)
        elif self.verdict == "own":
            self.pipe.say("carry_on", why="own")

    # ------------------------------------------------------------------ teaching it the user's voice
    def learn(self, samples):
        return {"text": self.recognise(samples), "spotted": self.spotted(samples)}

    def spotted(self, samples):
        if not self.spotter:
            return False
        s = self.spotter.create_stream()
        s.accept_waveform(RATE, self.np.concatenate([samples, self.np.zeros(RATE, dtype="float32")]))
        while self.spotter.is_ready(s):
            self.spotter.decode_stream(s)
            if self.spotter.get_result(s):
                return True
        return False


def ear(pipe, conf):
    began = time.monotonic()
    e = Ear(pipe, conf)
    pipe.say("ready", seconds=round(time.monotonic() - began, 2))
    while True:
        item = pipe.inbox.get()
        if item is None:
            return
        letter, data = item
        try:
            if letter == b"A":
                e.hear(data)
            elif data.get("do") == "set":
                e.set(data)
            elif data.get("do") == "room":
                e.room(data.get("id"), data.get("save"))
            elif data.get("do") == "learn":
                pipe.say("learned", id=data.get("id"), **e.learn(read_audio(data["audio"], RATE)))
        except Exception as exc:                        # noqa: BLE001 — one bad moment must not make Kimi deaf
            pipe.say("trouble", error=f"{type(exc).__name__}: {exc}"[:300])
            e.reset()


# ----------------------------------------------------------------------------------------------------------- the mouth
class Sounds:
    """English text as Kokoro's sounds, from its dictionary (2.66.0: also for the lips of a film, without a voice)."""
    def __init__(self, folder):
        self.lex, self.tokens = {}, set()
        self.dictionary(folder)

    def dictionary(self, folder):
        files = sorted(Path(folder).glob("lexicon-us-en*.txt")) or sorted(Path(folder).glob("lexicon*en*.txt"))
        for file in files[:1]:
            for line in open(file, encoding="utf-8"):
                word, _, ph = line.rstrip("\n").partition(" ")
                self.lex.setdefault(word.lower(), ph)
            self.tokens = {x.rsplit(" ", 1)[0] for x in open(Path(folder) / "tokens.txt", encoding="utf-8") if x.strip()}

    def sounds(self, text):
        """The text as Kokoro's sounds; every word has some."""
        out, parts = [], re.findall(r"[A-Za-z][A-Za-z'’]*|[.,!?;:…]|\s+|[—–-]", text)
        for i, p in enumerate(parts):
            if p.isspace():
                out.append(" ")
            elif not p[0].isalpha():
                out.append("," if p in "—–-" else "." if p == "…" else p)
            else:
                w = p.replace("’", "'")
                ph = self.lex.get(w.lower()) or pronounce(w, self.lex, self.tokens) or ""
                if w.lower() == "the":                  # "thuh book", "thee apple"
                    after = next((x for x in parts[i + 1:] if x[0].isalpha()), "x")
                    ph = "ði" if after[0].lower() in "aeiou" else "ðə"
                out.append(ph.replace(" ", ""))
        return re.sub(r"\s+", " ", "".join(out)).strip()


class Mouth(Sounds):
    def __init__(self, pipe, conf):
        import numpy as np
        import sherpa_onnx as so
        self.np, self.so, self.pipe, self.conf = np, so, pipe, conf
        self.family = conf["family"]
        self.tts = load_tts({"family": self.family, "dir": conf["dir"]})
        self.sid, self.speed, self.stop_before = int(conf.get("sid") or 0), float(conf.get("speed") or 1.0), 0
        self.ref = read_audio(conf["ref_audio"], 24000)[: 24000 * 10].tolist() if conf.get("ref_audio") else None
        self.lex, self.tokens = {}, set()
        if self.family == "kokoro" and conf.get("english", True) and not espeak():
            self.dictionary(conf["dir"])

    def say(self, item):
        n, text = int(item["n"]), str(item["text"])
        rate_out, length = 24000, 0
        began = time.monotonic()

        def give(samples, _progress=0.0):
            nonlocal length
            if n < self.stop_before:
                return 0
            pcm = resample(self.np.asarray(samples, dtype="float32"), self.tts.sample_rate, rate_out)
            # 2.66.0: what the mouth of Kimi's face does during this sound, sent before it. A voice that gives a
            # sentence in one piece is timed by its sounds, one that streams by the sound alone
            rows = lips.shapes(pcm, ph or lips.spelled(text)) if self.family == "kokoro" and not length else lips.guess(pcm)
            if item.get("keep"):
                shaped.extend([[round(t + length / rate_out, 3), *r] for t, *r in rows])
            elif rows:
                self.pipe.say("lips", n=n, rows=rows, seconds=round(len(pcm) / rate_out, 3))
            length += len(pcm)
            data = (self.np.clip(pcm, -1, 1) * 32767).astype("<i2").tobytes()
            if item.get("keep"):
                kept.append(data)
            else:
                self.pipe.send(b"A", struct.pack(">I", n) + data)
            return 1
        kept, ph, shaped = [], "", []
        c = self.so.GenerationConfig()
        c.speed = float(item.get("speed") or self.speed)
        if self.family == "pocket":
            c.reference_audio, c.reference_sample_rate, c.num_steps = self.ref, 24000, 1
        else:
            c.sid = self.sid
            if self.family == "supertonic":              # 2.71.0: this voice has to be told the language
                from .sound import language_of
                c.extra["lang"] = language_of(text, self.conf.get("languages") or ["en"])
            if self.lex:
                ph = self.sounds(text)
                if ph:
                    c.phoneme_codepoints = [[ord(x) for x in ph]]
        if n >= self.stop_before:
            audio = self.tts.generate(text, c, callback=give)
            if length == 0 and n >= self.stop_before:   # a voice that does not report as it goes
                give(audio.samples)
        if item.get("keep") and kept:
            tmp = Path(item["keep"] + ".part")
            tmp.write_bytes(b"".join(kept))
            Path(item["keep"]).with_suffix(".lips").write_text(json.dumps(shaped))
            tmp.replace(item["keep"])
        self.pipe.say("said", n=n, seconds=round(length / rate_out, 3), took=round(time.monotonic() - began, 3), kept=bool(item.get("keep")))


def mouth(pipe, conf):
    began = time.monotonic()
    m = Mouth(pipe, conf)
    holder.append(m)
    pipe.say("ready", seconds=round(time.monotonic() - began, 2))
    while True:
        item = pipe.inbox.get()
        if item is None:
            return
        data = item[1]
        try:
            if data.get("do") == "say":
                m.say(data)
            elif data.get("do") == "set":
                m.speed = float(data.get("speed") or m.speed)
        except Exception as exc:                        # noqa: BLE001
            pipe.say("trouble", n=data.get("n"), error=f"{type(exc).__name__}: {exc}"[:300])


holder = []


def main(argv):
    pipe = Pipe()
    sys.stdout = sys.stderr                             # the libraries print: not into the messages

    def first(item):                                    # "stop" does not wait behind the sentence being made
        if item[0] == b"J" and item[1].get("do") == "stop" and holder:
            holder[0].stop_before = int(item[1]["before"])
    threading.Thread(target=pipe.read, args=(first,), daemon=True).start()
    start = pipe.inbox.get()
    if start is None:
        return 0
    try:
        {"ear": ear, "mouth": mouth}[argv[0]](pipe, start[1])
    except Exception as exc:                            # noqa: BLE001
        pipe.say("failed", error=f"{type(exc).__name__}: {exc}"[:400])
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
