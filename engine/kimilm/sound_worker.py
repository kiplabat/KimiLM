"""The process that makes speech and reads speech on this computer (2.12.0).

    python -m kimilm.sound_worker job.json

It loads the models a job needs (sherpa-onnx: ONNX models on the processor), does the job, writes the result and
ends, so its memory is free again. The engine starts one per request (kimilm/sound.py) and reads its output: one
JSON object per line, {"progress": …} while it works and {"done": true, …} or {"error": "…"} at the end.

Jobs
  speak       {"models": {id: {"family", "dir"}}, "segments": [{"model", "text", "sid" | "ref_audio" (+"ref_text"),
              "speed", "pause"}], "out": "x.wav"}  →  one WAV file, and where each segment starts in it
  transcribe  {"model": {"family": "whisper", "dir", "language"}, "vad": "silero_vad.onnx", "audio": "x.mp3"}
              →  {"text", "segments": [{"start", "end", "text"}], "seconds"}

2.71.0: one loaded model for several requests at once.

    python -m kimilm.sound_worker --serve

stays, reads one request a line ({"id": …, "job": {…}} or {"stop": id}) and answers with the same messages and the
request's `id`. A model is loaded once and used by every request that names it, at the same time: the library's
models hold no state between calls (measured: the transcripts are the same word for word, and three texts read by one
Kokoro took 3.9 s together and 6.4 s one after the other on two cores). It ends when its input is closed.

Families: kokoro, kitten, vits (Piper voices), supertonic, pocket (a voice from a recording); whisper, parakeet, canary,
sense, omnilingual, qwen-asr, moonshine."""
import hashlib
import json
import os
import re
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path


HERE, OUT = threading.local(), threading.Lock()      # which request this thread works for, when there are several


class Stopped(Exception):
    pass


def say(**data):
    if getattr(HERE, "id", None):
        data["id"] = HERE.id
    with OUT:
        sys.stdout.write(json.dumps(data, ensure_ascii=False) + "\n")
        sys.stdout.flush()


def stopped():
    """True when this request was stopped (the others in this process go on)."""
    return bool(getattr(HERE, "stop", None) and HERE.stop.is_set())


MODELS, LOADING = {}, {}


def once(key, make):
    """The model for `key`: loaded by the first request that needs it, shared by the rest."""
    with OUT:
        lock = LOADING.setdefault(key, threading.Lock())
    with lock:
        if key not in MODELS:
            MODELS[key] = make()
        return MODELS[key]


def espeak():
    """True when the installed library still pronounces unknown words through espeak-ng (its 1.x versions)."""
    try:
        from importlib import metadata
        return metadata.version("sherpa-onnx").startswith("1.")
    except Exception:
        return False


def threads():
    return max(1, min(8, (os.cpu_count() or 2) - 1))


def one(folder, *patterns, optional=False):
    """The first file in a model's folder that matches (publishers name files by model: tiny-encoder.int8.onnx)."""
    for pattern in patterns:
        found = sorted(Path(folder).glob(pattern))
        if found:
            return str(found[0])
    if optional:
        return ""
    raise FileNotFoundError(f"{Path(folder).name} has no file like {patterns[0]}")


def read_audio(path, rate):
    """Any audio or video file as mono float32 samples at `rate`."""
    import av
    import numpy as np
    chunks = []
    with av.open(str(path)) as box:
        stream = next((s for s in box.streams if s.type == "audio"), None)
        if stream is None:
            raise ValueError(f"{Path(path).name} has no sound in it")
        resampler = av.AudioResampler(format="flt", layout="mono", rate=rate)
        for frame in box.decode(stream):
            for out in resampler.resample(frame):
                chunks.append(out.to_ndarray().reshape(-1))
        for out in resampler.resample(None):
            chunks.append(out.to_ndarray().reshape(-1))
    return np.concatenate(chunks).astype("float32") if chunks else np.zeros(0, dtype="float32")


def resample(samples, rate, to):
    import numpy as np
    if rate == to or len(samples) == 0:
        return samples
    n = int(round(len(samples) * to / rate))
    return np.interp(np.linspace(0, len(samples) - 1, n), np.arange(len(samples)), samples).astype("float32")


def write_wav(path, samples, rate):
    import numpy as np
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    data = (np.clip(samples, -1.0, 1.0) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes(data.tobytes())


# ---------------------------------------------------------------------------------------------------------------
# Words the dictionary does not know. Kokoro pronounces from a dictionary (about 180,000 English words); without
# the espeak-ng component (left out of the library's 2.x versions) a word that is not in it is skipped in silence,
# and many ordinary forms are missing ("households", "described", "makes"), as are names ("KimiLM", "amapiano").
# For every such word of a request a pronunciation is worked out and given to the model as a second dictionary:
#   1. from a word that is known: plural and verb endings (-s, -ed, -ing, -ly, -er, -ness, -ment…), possessives;
#   2. as two known words written together ("down" + "loads");
#   3. short all-capital or vowel-less words as letters ("CPU", "MCP");
#   4. otherwise letter by letter with plain vowels (a e i o u as in Spanish or Swahili), which reads names and
#      foreign words recognisably instead of dropping them.
VOICELESS, SIBILANT = set("p t k f θ".split()), set("s z ʃ ʒ ʧ ʤ".split())
LETTERS = {"sh": "ʃ", "ch": "ʧ", "th": "θ", "ph": "f", "ng": "ŋ", "ny": "n j", "kh": "k", "gh": "g", "ts": "t s", "zh": "ʒ",
           "oo": "u", "ee": "i", "ai": "I", "ay": "A", "ei": "A", "ou": "u", "au": "W", "oi": "Y", "oy": "Y", "ck": "k", "qu": "k w",
           "a": "ɑ", "e": "ɛ", "i": "i", "o": "O", "u": "u", "y": "j", "b": "b", "c": "k", "d": "d", "f": "f", "g": "ɡ", "h": "h",
           "j": "ʤ", "k": "k", "l": "l", "m": "m", "n": "n", "p": "p", "q": "k", "r": "ɹ", "s": "s", "t": "t", "v": "v", "w": "w",
           "x": "k s", "z": "z"}


def s_ending(ph):
    last = ph.split()[-1]
    return ph + (" ᵻ z" if last in SIBILANT else " s" if last in VOICELESS else " z")


def ed_ending(ph):
    last = ph.split()[-1]
    return ph + (" ᵻ d" if last in ("t", "d") else " t" if last in VOICELESS | {"s", "ʃ", "ʧ"} else " d")


def pronounce(word, lex, tokens, spelled=False):
    """Phonemes for a word the dictionary lacks, or None. `lex` is the dictionary, `tokens` the model's symbols."""
    w = word.lower().strip("'")
    if w in lex:
        return lex[w]
    bits = re.findall(r"[A-Z][a-z]+|[A-Z]+(?![a-z])|[a-z]+", word)        # KimiLM → Kimi + LM, OpenAI → Open + AI
    if not spelled and len(bits) > 1 and "".join(bits) == word:
        said = [pronounce(b, lex, tokens) for b in bits]
        if all(said):
            return " ".join(said)
    for end, cut in (("'s", 2), ("s'", 1), ("’s", 2)):
        if w.endswith(end) and w[:-cut] in lex:
            return s_ending(lex[w[:-cut]]) if not w[:-cut].endswith("s") or end != "s'" else lex[w[:-cut]]
    tries = []
    if w.endswith("ies"):
        tries.append((w[:-3] + "y", s_ending))
    if w.endswith("es"):
        tries += [(w[:-2], s_ending), (w[:-1], s_ending)]
    if w.endswith("s") and not w.endswith("ss"):
        tries.append((w[:-1], s_ending))
    if w.endswith("ied"):
        tries.append((w[:-3] + "y", ed_ending))
    if w.endswith("ed"):
        tries += [(w[:-1], ed_ending), (w[:-2], ed_ending)] + ([(w[:-3], ed_ending)] if len(w) > 4 and w[-3] == w[-4] else [])
    if w.endswith("ing"):
        tries += [(w[:-3], lambda p: p + " ɪ ŋ"), (w[:-3] + "e", lambda p: p + " ɪ ŋ")] + (
            [(w[:-4], lambda p: p + " ɪ ŋ")] if len(w) > 5 and w[-4] == w[-5] else [])
    for end, sound in (("ly", "l i"), ("er", "ə ɹ"), ("ers", "ə ɹ z"), ("est", "ə s t"), ("ness", "n ə s"), ("ment", "m ə n t"),
                       ("ments", "m ə n t s"), ("less", "l ə s"), ("ful", "f ə l"), ("able", "ə b ə l"), ("ation", "A ʃ ə n")):
        if w.endswith(end):
            tries += [(w[:-len(end)], lambda p, s=sound: p + " " + s), (w[:-len(end)] + "e", lambda p, s=sound: p + " " + s)]
    for base, rule in tries:
        if len(base) > 1 and base in lex:
            return rule(lex[base])
    if not spelled:                                    # two known words written together, the longest first part first
        for i in range(len(w) - 3, 2, -1):
            if w[:i] in lex:
                rest = pronounce(w[i:], lex, tokens, spelled=True) if len(w) - i >= 3 else None
                if rest:
                    return lex[w[:i]] + " " + rest
    if spelled:
        return None
    if (word.isupper() and len(w) <= 5) or not re.search(r"[aeiouy]", w):
        if all(c in lex for c in w):
            return " ".join(lex[c] for c in w)         # said as letters
    out, i, stressed = [], 0, False
    while i < len(w):                                  # letter by letter, plain vowels
        two = w[i:i + 2]
        sound = LETTERS.get(two) if len(two) == 2 and two in LETTERS and len(two) == 2 else None
        if sound and two not in ("ny", "ng") or (sound and i + 2 <= len(w)):
            i += 2
        else:
            sound = LETTERS.get(w[i])
            i += 1
        if not sound:
            continue
        if not stressed and sound.split()[0] in ("ɑ", "ɛ", "i", "O", "u", "I", "A", "W", "Y"):
            out.append("ˈ")
            stressed = True
        out.append(sound)
    ph = " ".join(out)
    return ph if ph and all(t in tokens for t in ph.split()) else None


def extra_lexicon(folder, texts):
    """A second dictionary with the words of `texts` that the model's own one lacks. Returns its path, or None."""
    files = sorted(Path(folder).glob("lexicon-us-en*.txt")) or sorted(Path(folder).glob("lexicon*en*.txt"))
    if not files:
        return None
    wanted = {w for t in texts for w in re.findall(r"[A-Za-z][A-Za-z'’]*", t)}
    lex = {}
    with open(files[0], encoding="utf-8") as f:
        for line in f:
            word, _, ph = line.rstrip("\n").partition(" ")
            lex.setdefault(word.lower(), ph)
    tokens = {line.rsplit(" ", 1)[0] for line in open(Path(folder) / "tokens.txt", encoding="utf-8") if line.strip()}
    lines = []
    for word in sorted(wanted):
        if word.lower() in lex or word.lower().replace("’", "'") in lex:
            continue
        ph = pronounce(word.replace("’", "'"), lex, tokens)
        if ph:
            lines.append(f"{word.lower()} {ph}")
    if not lines:
        return None
    out = Path(tempfile.gettempdir()) / f"kimilm-words-{os.getpid()}.txt"
    out.write_text("\n".join(sorted(set(lines))) + "\n", encoding="utf-8")
    return str(out)


def load_tts(model):
    import sherpa_onnx as so
    family, d = model["family"], model["dir"]
    data_dir = str(Path(d) / "espeak-ng-data") if (Path(d) / "espeak-ng-data").is_dir() else ""
    parts = {}
    if family == "kokoro":
        lexicons = ",".join([str(p) for p in sorted(Path(d).glob("lexicon*.txt"))] + ([model["extra"]] if model.get("extra") else []))
        parts["kokoro"] = so.OfflineTtsKokoroModelConfig(
            model=one(d, "model.onnx", "model*.onnx"), voices=one(d, "voices.bin"), tokens=one(d, "tokens.txt"),
            lexicon=lexicons, data_dir=data_dir, dict_dir=str(Path(d) / "dict") if (Path(d) / "dict").is_dir() else "")
    elif family == "kitten":
        parts["kitten"] = so.OfflineTtsKittenModelConfig(
            model=one(d, "model*.onnx"), voices=one(d, "voices.bin"), tokens=one(d, "tokens.txt"), data_dir=data_dir)
    elif family == "vits":
        parts["vits"] = so.OfflineTtsVitsModelConfig(
            model=one(d, "*.onnx"), lexicon=one(d, "lexicon.txt", optional=True), tokens=one(d, "tokens.txt"),
            data_dir=data_dir)
    elif family == "supertonic":                              # 2.71.0: 31 languages, without a pronunciation library
        parts["supertonic"] = so.OfflineTtsSupertonicModelConfig(
            duration_predictor=one(d, "duration_predictor*.onnx"), text_encoder=one(d, "text_encoder*.onnx"),
            vector_estimator=one(d, "vector_estimator*.onnx"), vocoder=one(d, "vocoder*.onnx"), tts_json=one(d, "tts.json"),
            unicode_indexer=one(d, "unicode_indexer.bin"), voice_style=one(d, "voice.bin"))
    elif family == "pocket":
        parts["pocket"] = so.OfflineTtsPocketModelConfig(
            lm_flow=one(d, "lm_flow*.onnx"), lm_main=one(d, "lm_main*.onnx"), encoder=one(d, "encoder*.onnx"),
            decoder=one(d, "decoder*.onnx"), text_conditioner=one(d, "text_conditioner*.onnx"),
            vocab_json=one(d, "vocab.json"), token_scores_json=one(d, "token_scores.json"))
    else:
        raise ValueError(f"Unknown kind of speech model: {family}")
    config = so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(num_threads=threads(), **parts), max_num_sentences=1)
    if not config.validate():
        raise ValueError(f"The files of {Path(d).name} are not complete")
    return so.OfflineTts(config)


def sentences(text, most=300):
    """The text in pieces a voice reads in one breath: sentences, long ones cut at a comma."""
    out = []
    for part in re.findall(r"[^.!?;:\n]+[.!?;:]*\s*|\n+", str(text)):
        part = part.strip()
        while len(part) > most:
            cut = max(part.rfind(", ", 0, most), part.rfind(" ", 0, most) if part.rfind(", ", 0, most) < 60 else 0)
            cut = cut if cut > 0 else most
            out.append(part[: cut + 1].strip())
            part = part[cut + 1:].strip()
        if part:
            out.append(part)
    return out


def speak(job):
    import numpy as np
    import sherpa_onnx as so
    loaded, refs, pieces, marks, extras, sounds = {}, {}, [], [], [], {}
    rate, at = int(job.get("rate") or 0), 0.0
    segments = [s for s in job["segments"] if str(s.get("text") or "").strip()]
    # 2.65.2: a line of a dash, dots or an emoji has nothing to pronounce. It is a short silence; before, that one line
    # (small models write them often) threw the whole podcast or narration away
    silent = [not re.search(r"\w", s["text"]) for s in segments]
    if not segments or all(silent):
        raise ValueError("There is nothing to say")
    words = sum(len(s["text"].split()) for s in segments) or 1
    spoken = 0
    empty = []
    for i, seg in enumerate(segments):
        key = seg["model"]
        if silent[i]:
            rate = rate or 24000
            marks.append({"start": round(at, 2), "end": round(at + 0.4, 2), "text": seg["text"], "speaker": seg.get("speaker") or ""})
            pieces.append(np.zeros(int(rate * 0.4), dtype="float32"))
            at += 0.4
            continue
        if key not in loaded:
            say(progress=i / len(segments), text="Loading the voice…")
            model = dict(job["models"][key])
            if getattr(HERE, "id", None):                         # shared: nothing of this one request goes into the model
                loaded[key] = once(("tts", model["dir"]), lambda model=model: load_tts(model))
                if model["family"] == "kokoro" and not espeak():
                    from .voice_worker import Sounds
                    sounds[key] = once(("sounds", model["dir"]), lambda model=model: Sounds(model["dir"]))
            else:
                if model["family"] == "kokoro" and not espeak():      # words its dictionary lacks would be silent
                    model["extra"] = extra_lexicon(model["dir"], [s["text"] for s in segments if s["model"] == key])
                    extras.append(model["extra"])
                loaded[key] = load_tts(model)
        if stopped():
            raise Stopped()
        say(progress=spoken / words, text=f"Speaking part {i + 1} of {len(segments)}")
        tts = loaded[key]
        family = job["models"][key]["family"]
        here = len(seg["text"].split())

        def heard(samples, progress, i=i, spoken=spoken, here=here):
            # the voice works through the text sentence by sentence: a sign of life (2.14.0), not a new step
            say(beat=True, progress=(spoken + here * float(progress)) / words,
                text=f"Speaking part {i + 1} of {len(segments)}: {round(100 * float(progress))}%")
            return 0 if stopped() else 1
        speed = float(seg.get("speed") or 1.0)
        kept = said_before(job, seg)
        if kept and kept.is_file():                      # 2.73.0: said before the work was cut off
            old, rate_ = read_wav(kept)
            audio = None
        elif family == "pocket":
            ref = seg.get("ref_audio")
            if not ref:
                raise ValueError("This voice model speaks with a voice from a recording: choose such a voice")
            if ref not in refs:
                refs[ref] = read_audio(ref, 24000)[: 24000 * 30]
            config = so.GenerationConfig()
            config.reference_audio = refs[ref].tolist()
            config.reference_sample_rate = 24000
            config.reference_text = str(seg.get("ref_text") or "")
            config.speed = speed
            audio = tts.generate(seg["text"], config)
        elif family == "supertonic" or (key in sounds and seg.get("english", True)):
            config = so.GenerationConfig()
            config.sid, config.speed = int(seg.get("sid") or 0), speed
            if family == "supertonic":
                config.extra["lang"] = str(seg.get("lang") or "en")
                config.num_steps = int(seg.get("steps") or 8)
            else:                                 # the words the dictionary lacks, worked out for this request alone
                said = [sounds[key].sounds(x) for x in sentences(seg["text"])]
                said = [x for x in said if re.search(r"\w", x)]
                if said:
                    config.phoneme_codepoints = [[ord(c) for c in x] for x in said]
            audio = tts.generate(seg["text"], config, callback=heard)
        else:
            try:
                audio = tts.generate(seg["text"], sid=int(seg.get("sid") or 0), speed=speed, callback=heard)
            except TypeError:                     # a library version whose voices do not report as they go
                audio = tts.generate(seg["text"], sid=int(seg.get("sid") or 0), speed=speed)
        if stopped():
            raise Stopped()
        spoken += here
        samples, own_rate = (old, rate_) if audio is None else (np.asarray(audio.samples, dtype="float32"), int(audio.sample_rate))
        if kept and audio is not None and len(samples):
            beside = kept.with_suffix(".new")
            write_wav(beside, samples, own_rate)
            beside.replace(kept)
        if len(samples) == 0:
            empty.append(seg["text"])                     # words of a script this voice cannot read: the rest is still said
            rate = rate or own_rate
            marks.append({"start": round(at, 2), "end": round(at, 2), "text": seg["text"], "speaker": seg.get("speaker") or ""})
            continue
        rate = rate or own_rate
        samples = resample(samples, own_rate, rate)
        pause = float(seg.get("pause", 0.35 if i < len(segments) - 1 else 0.0))
        marks.append({"start": round(at, 2), "end": round(at + len(samples) / rate, 2), "text": seg["text"],
                      "speaker": seg.get("speaker") or ""})
        pieces += [samples, np.zeros(int(rate * pause), dtype="float32")]
        at += len(samples) / rate + pause
    for path in extras:
        if path:
            Path(path).unlink(missing_ok=True)
    if not pieces or not any(p.any() for p in pieces):
        raise ValueError(f"The voice gave no sound for: {(empty or ['this text'])[0][:80]}")
    if empty:
        say(text=f"{len(empty)} line{'s' if len(empty) > 1 else ''} could not be pronounced by this voice and {'were' if len(empty) > 1 else 'was'} left out")
    out = np.concatenate(pieces)
    write_wav(job["out"], out, rate)
    say(done=True, out=job["out"], seconds=round(len(out) / rate, 2), rate=rate, segments=marks)


def said_before(job, seg):
    """The file a finished line is kept in until the whole recording is done: named by everything that shapes its sound."""
    if not job.get("keep"):
        return None
    what = [job["models"][seg["model"]].get("dir"), *[seg.get(k) for k in ("text", "sid", "speed", "lang", "steps", "ref_audio", "ref_text", "english")]]
    return Path(job["keep"]) / (hashlib.sha1(json.dumps(what, ensure_ascii=False).encode()).hexdigest()[:24] + ".wav")


def read_wav(path):
    import numpy as np
    with wave.open(str(path), "rb") as f:
        return np.frombuffer(f.readframes(f.getnframes()), dtype="<i2").astype("float32") / 32768, f.getframerate()


def load_stt(model, task="transcribe"):
    """A recogniser by its family. The files are found by their endings: publishers name them by model."""
    import sherpa_onnx as so
    d, n, make = model["dir"], threads(), so.OfflineRecognizer
    family, language = model["family"], str(model.get("language") or "")
    tokens = "" if family == "qwen-asr" else one(d, "*tokens.txt")
    if family == "whisper":
        return make.from_whisper(encoder=one(d, "*encoder.int8.onnx", "*encoder.onnx"), decoder=one(d, "*decoder.int8.onnx", "*decoder.onnx"),
                                 tokens=tokens, language=language, task=task, num_threads=n)
    if family == "parakeet":
        return make.from_transducer(encoder=one(d, "encoder*.onnx"), decoder=one(d, "decoder*.onnx"), joiner=one(d, "joiner*.onnx"),
                                    tokens=tokens, num_threads=n, model_type="nemo_transducer")
    if family == "canary":
        lang = language if language in ("en", "es", "de", "fr") else "en"
        return make.from_nemo_canary(encoder=one(d, "encoder*.onnx"), decoder=one(d, "decoder*.onnx"), tokens=tokens, src_lang=lang, tgt_lang=lang, num_threads=n)
    if family == "sense":
        return make.from_sense_voice(model=one(d, "model*.onnx"), tokens=tokens, language=language, use_itn=True, num_threads=n)
    if family == "omnilingual":
        return make.from_omnilingual_asr_ctc(model=one(d, "model*.onnx"), tokens=tokens, num_threads=n)
    if family == "qwen-asr":
        return make.from_qwen3_asr(conv_frontend=one(d, "conv_frontend*.onnx"), encoder=one(d, "encoder*.onnx"), decoder=one(d, "decoder*.onnx"),
                                   tokenizer=str(Path(d) / "tokenizer"), num_threads=n, max_new_tokens=256)
    if family == "moonshine":
        return make.from_moonshine_v2(encoder=one(d, "encoder_model*"), decoder=one(d, "decoder_model*"), tokens=tokens, num_threads=n)
    raise ValueError(f"Unknown kind of transcription model: {family}")


def transcribe(job):
    import sherpa_onnx as so
    model = job["model"]
    say(progress=0.0, text="Reading the recording…")
    samples = read_audio(job["audio"], 16000)
    total = len(samples) / 16000
    if total < 0.2:
        raise ValueError("The recording is empty")
    say(progress=0.0, text="Loading the transcription model…")
    task = str(job.get("task") or "transcribe")
    # a model that is told the language when it is loaded is another model for another language
    told = str(model.get("language") or "") if model["family"] in ("whisper", "canary", "sense") else ""
    recognizer = once(("stt", model["dir"], told, task), lambda: load_stt(model, task))
    # Whisper reads at most 30 seconds at a time: the recording is cut where nobody speaks
    vad_config = so.VadModelConfig(silero_vad=so.SileroVadModelConfig(
        model=job["vad"], min_silence_duration=0.4, min_speech_duration=0.25, max_speech_duration=25), sample_rate=16000)
    vad = so.VoiceActivityDetector(vad_config, buffer_size_in_seconds=120)
    window, segments, skip = vad_config.silero_vad.window_size, [], 0
    kept = Path(job["keep"]) if job.get("keep") else None           # 2.73.0: what was heard so far, and up to where
    if kept and kept.is_file():
        try:
            held = json.loads(kept.read_text(encoding="utf-8"))
            segments, skip = held["segments"], int(held["at"]) // window * window
            say(progress=skip / max(1, len(samples)), text=f"Going on from second {skip // 16000} of {int(total)}")
        except (ValueError, KeyError, OSError):
            segments, skip = [], 0

    def drain():
        while not vad.empty():
            if stopped():
                raise Stopped()
            seg = vad.front
            # a little sound before and after what was detected, so the first and last words are whole
            at = skip + seg.start
            a, b = max(0, at - 4000), min(len(samples), at + len(seg.samples) + 3200)
            start = a / 16000
            stream = recognizer.create_stream()
            stream.accept_waveform(16000, samples[a:b])
            recognizer.decode_stream(stream)
            text = stream.result.text.strip()
            if text:
                segments.append({"start": round(start, 2), "end": round(b / 16000, 2), "text": text})
            if kept:
                beside = kept.with_suffix(".new")
                beside.parent.mkdir(parents=True, exist_ok=True)
                beside.write_text(json.dumps({"segments": segments, "at": at + len(seg.samples)}, ensure_ascii=False), encoding="utf-8")
                beside.replace(kept)
            vad.pop()
            say(progress=min(0.99, start / total), text=f"Transcribing: {int(start)} of {int(total)} seconds")
    for i in range(skip, len(samples), window):
        vad.accept_waveform(samples[i:i + window])
        drain()
    vad.flush()
    drain()
    say(done=True, text=" ".join(s["text"] for s in segments), segments=segments, seconds=round(total, 2))


def serve():
    """Requests as lines, each in a thread of its own, until the input is closed."""
    running = {}

    def work(rid, job, stop):
        HERE.id, HERE.stop = rid, stop
        try:
            {"speak": speak, "transcribe": transcribe}[job["kind"]](job)
        except Stopped:
            say(error="Stopped", stopped=True)
        except Exception as exc:                          # noqa: BLE001 — one request's fault is not the others'
            say(error=f"{type(exc).__name__}: {exc}"[:600])
        finally:
            running.pop(rid, None)
    for line in sys.stdin:
        try:
            told = json.loads(line)
        except ValueError:
            continue
        if told.get("stop") in running:
            running[told["stop"]].set()
        elif told.get("job"):
            running[told["id"]] = stop = threading.Event()
            threading.Thread(target=work, args=(told["id"], told["job"], stop), daemon=True).start()
    return 0


def main(argv):
    if argv[:1] == ["--serve"]:
        return serve()
    job = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    began = time.monotonic()
    if job.get("action") == "music":                       # 2.65.0: songs: learn, look, take apart, remix
        from . import music

        def told(event="", done=0, total=1, text="", **_):
            say(text=f"{text} ({done + 1} of {total})" if total > 1 else text, beat=total > 1)
        try:
            say(done=True, **music.work(job, told))
        except Exception as exc:                          # noqa: BLE001
            say(error=f"{type(exc).__name__}: {exc}"[:600])
            return 1
        return 0
    try:
        {"speak": speak, "transcribe": transcribe}[job["kind"]](job)
    except Exception as exc:
        say(error=f"{type(exc).__name__}: {exc}"[:600], took=round(time.monotonic() - began, 1))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
