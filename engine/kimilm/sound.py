"""Sound (2.12.0): speech from text, voices (also your own), transcription, music, and mixing them.

On this computer   Speech and transcription run in a separate process per request (kimilm/sound_worker.py, with the
                   sherpa-onnx library: ONNX models on the processor, no graphics card needed). The models are
                   downloaded in the app from the library's own releases: Kokoro (54 voices), Pocket TTS (speaks
                   with a voice taken from a short recording), Whisper (transcription, 99 languages).
                   The library's 2.x versions no longer contain the pronunciation component espeak-ng (it is
                   GPL-licensed), so with them local speech covers what Kokoro's own dictionaries cover: English
                   and Chinese. Models that need it (Piper voices, Kitten, Kokoro's other languages) are offered
                   only when a 1.x version of the library is installed (`espeak()`).
Music here         ACE-Step 1.5 through acestep.cpp (2.13.0): two programs, `ace-lm` (plans the piece: structure, words,
                   audio codes) and `ace-synth` (renders the sound), run one after the other for a request and then
                   gone. Its authors publish no ready-made programs, so they are built from the pinned source by a
                   workflow in KimiLM's own repository and downloaded from that repository's releases; a folder
                   with programs you already have works too. The models come from Hugging Face.
Online             OpenAI (speech, transcription) and Google (speech with one or two speakers, transcription,
                   music with Lyria), with the keys saved for those providers, counted against the monthly budget
                   with estimated prices. Anthropic's Claude neither speaks nor listens through its interface.
At once            Several jobs run at the same time when memory allows, and those that need the same speech or
                   transcription model share the one that is loaded (2.71.0, sound_pool.py).
Which model        Every job can name its model (the window's lists, a chat's "Audio models", a tool's `model`); without
                   one, the default of that role is used.
Voices             A voice is a speaker of an installed model, a provider's voice, or a voice made from a
                   recording. A recording of your own voice needs your confirmation; someone else's voice needs a
                   recording of that person agreeing. Agents can use voices; only the user makes them.
Scripts            Several lines with a voice each become one recording (a podcast, a dialogue, a voiceover with
                   chapters): lines of local voices are spoken by one process, lines of online voices by the
                   provider (Google speaks two of its voices in one request), and the pieces are joined here.
Records            Every recording is a file and a row in table `media` (kind audio), like pictures."""
import asyncio
import base64
import json
import os
import random
import re
import shutil
import sys
import tarfile
import time
import wave
from importlib import metadata
from pathlib import Path

import httpx

from .db import new_id, now
from .download import download, fetch_json
from .forecast import pretty_seconds
from .images import HF, fetch, pick_file
from .providers import cloud_id, month_key
from . import tunes
from .sound_pool import CHIP, PROCESSOR, Pool, folder_bytes
from .work import OPEN, Control, Works, watch

RELEASES = "https://github.com/k2-fsa/sherpa-onnx/releases/download"
AUDIO_EXT = (".wav", ".mp3", ".m4a", ".ogg", ".flac", ".opus", ".webm", ".aac")
KOKORO = ("af_alloy af_aoede af_bella af_heart af_jessica af_kore af_nicole af_nova af_river af_sarah af_sky am_adam "
          "am_echo am_eric am_fenrir am_liam am_michael am_onyx am_puck am_santa bf_alice bf_emma bf_isabella bf_lily "
          "bm_daniel bm_fable bm_george bm_lewis ef_dora em_alex ff_siwis hf_alpha hf_beta hm_omega hm_psi if_sara "
          "im_nicola jf_alpha jf_gongitsune jf_nezumi jf_tebukuro jm_kumo pf_dora pm_alex pm_santa zf_xiaobei zf_xiaoni "
          "zf_xiaoxiao zf_xiaoyi zm_yunjian zm_yunxi zm_yunxia zm_yunyang em_santa").split()
KOKORO_LANG = {"a": "English (US)", "b": "English (UK)", "e": "Spanish", "f": "French", "h": "Hindi", "i": "Italian",
               "j": "Japanese", "p": "Portuguese", "z": "Chinese"}
KITTEN = ["expr-voice-2-m", "expr-voice-2-f", "expr-voice-3-m", "expr-voice-3-f", "expr-voice-4-m", "expr-voice-4-f",
          "expr-voice-5-m", "expr-voice-5-f"]


def kokoro_voice(name, sid):
    return {"speaker": name, "sid": sid, "name": name[3:].capitalize(), "language": KOKORO_LANG[name[0]],
            "gender": "woman" if name[1] == "f" else "man", "needs_espeak": name[0] not in "abz"}


# Models for this computer. `mb` is the download; licences are what the publishers state.
CATALOG = [
    {"key": "kokoro-v1", "role": "tts", "family": "kokoro", "name": "Kokoro", "mb": 334, "recommended": True,
     "url": f"{RELEASES}/tts-models/kokoro-multi-lang-v1_0.tar.bz2", "licence": "Apache-2.0",
     "page": "https://huggingface.co/hexgrad/Kokoro-82M",
     "about": "Natural voices that run on a laptop's processor faster than they speak: 28 English voices (American "
              "and British, women and men), Chinese, and more languages with the wider pronunciation library.",
     "voices": [kokoro_voice(n, i) for i, n in enumerate(KOKORO)]},
    {"key": "pocket-tts", "role": "clone", "family": "pocket", "name": "Pocket TTS (a voice from a recording)", "mb": 94,
     "url": f"{RELEASES}/tts-models/sherpa-onnx-pocket-tts-int8-2026-01-26.tar.bz2", "licence": "CC-BY-4.0",
     "page": "https://github.com/kyutai-labs/pocket-tts",
     "about": "Speaks English with a voice taken from a recording: it hears about one second of it. This is what your own voice uses.",
     "voices": []},
    {"key": "kitten-nano", "role": "tts", "family": "kitten", "name": "Kitten (smallest)", "mb": 25, "needs_espeak": True,
     "url": f"{RELEASES}/tts-models/kitten-nano-en-v0_2-fp16.tar.bz2", "licence": "Apache-2.0",
     "page": "https://github.com/KittenML/KittenTTS", "about": "Eight English voices in 25 MB, for very small computers.",
     "voices": [{"speaker": n, "sid": i, "name": f"Kitten {n[11]} ({'woman' if n.endswith('f') else 'man'})",
                 "language": "English", "gender": "woman" if n.endswith("f") else "man"} for i, n in enumerate(KITTEN)]},
    *[{"key": f"piper-{code.lower().replace('_', '-')}", "role": "tts", "family": "vits", "name": f"Piper: {lang}",
       "mb": 64, "needs_espeak": True, "url": f"{RELEASES}/tts-models/vits-piper-{code}-{who}-medium.tar.bz2",
       "licence": "stated in the voice's MODEL_CARD file, in its folder", "page": "https://github.com/rhasspy/piper",
       "about": f"One {lang} voice.",
       "voices": [{"speaker": who, "sid": 0, "name": f"{who.capitalize()} ({lang})", "language": lang, "gender": ""}]}
      for code, who, lang in (("sw_CD", "lanfrica", "Swahili"), ("fr_FR", "siwis", "French"), ("en_GB", "alba", "English (UK)"))],
    *[{"key": f"whisper-{size}", "role": "stt", "family": "whisper", "name": f"Whisper {size}", "mb": mb,
       "recommended": size == "base", "url": f"{RELEASES}/asr-models/sherpa-onnx-whisper-{size}.tar.bz2",
       "licence": "MIT", "page": "https://github.com/openai/whisper", "about": about, "voices": []}
      for size, mb, about in (("tiny", 111, "Fastest; fine for clear speech and dictation."),
                              ("base", 198, "Small and quick on a laptop, 99 languages."),
                              ("small", 610, "More accurate, slower."),
                              ("turbo", 538, "Close to the largest Whisper in accuracy, and faster; still needs patience on a processor."))],
]
# 2.71.0: a wider choice. Every file was looked up in the library's releases; those marked (tried) were run here on real speech.
# `ram` is the memory in use while it works, in MB. `languages`: what a voice or a recogniser knows.
LANGUAGES = {"en": "English", "ko": "Korean", "ja": "Japanese", "ar": "Arabic", "bg": "Bulgarian", "cs": "Czech", "da": "Danish", "de": "German",
             "el": "Greek", "es": "Spanish", "et": "Estonian", "fi": "Finnish", "fr": "French", "hi": "Hindi", "hr": "Croatian", "hu": "Hungarian",
             "id": "Indonesian", "it": "Italian", "lt": "Lithuanian", "lv": "Latvian", "nl": "Dutch", "pl": "Polish", "pt": "Portuguese",
             "ro": "Romanian", "ru": "Russian", "sk": "Slovak", "sl": "Slovenian", "sv": "Swedish", "tr": "Turkish", "uk": "Ukrainian", "vi": "Vietnamese"}


def supertonic(key, name, file, mb, langs, about):
    """Ten voices (five women, five men by their pitch), each of which speaks every language of the model (tried)."""
    many = f"{len(langs)} languages"
    return {"key": key, "role": "tts", "family": "supertonic", "name": name, "mb": mb, "ram": 250, "languages": langs,
            "url": f"{RELEASES}/tts-models/{file}.tar.bz2", "licence": "OpenRAIL-M (rules on use apply)", "page": "https://github.com/supertone-inc/supertonic",
            "about": about, "voices": [{"speaker": f"{'F' if i < 5 else 'M'}{i % 5 + 1}", "sid": i, "name": f"{name.split(' (')[0]} {'F' if i < 5 else 'M'}{i % 5 + 1}",
                                        "language": many, "gender": "woman" if i < 5 else "man"} for i in range(10)]}


def hears(key, family, name, file, mb, ram, licence, page, about, **more):
    return {"key": key, "role": "stt", "family": family, "name": name, "mb": mb, "ram": ram, "licence": licence, "page": page, "about": about, "voices": [],
            "url": f"{RELEASES}/asr-models/sherpa-onnx-{file}.tar.bz2", **more}


CATALOG += [
    supertonic("supertonic-3", "Supertonic 3 (31 languages)", "sherpa-onnx-supertonic-3-tts-int8-2026-05-11", 123, list(LANGUAGES),
               "Fast: at least three times faster than it speaks on two processor cores. Reads 31 languages, among them Spanish, French, "
               "Portuguese, Arabic, Hindi, German, Japanese and Russian."),
    supertonic("supertonic-2", "Supertonic 2 (fastest)", "sherpa-onnx-supertonic-tts-int8-2026-03-06", 81, ["en", "ko", "es", "pt", "fr"],
               "The fastest voice here: about ten times faster than it speaks on two processor cores. English, Korean, Spanish, Portuguese and French."),
    hears("parakeet-v3", "parakeet", "Parakeet v3 (25 European languages)", "nemo-parakeet-tdt-0.6b-v3-int8", 466, 1200, "CC-BY-4.0",
          "https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3", "The best balance here: accurate, with punctuation, and an hour of speech in a few "
          "minutes on two processor cores. It finds the language itself (European languages only).", recommended=True),
    hears("parakeet-v2", "parakeet", "Parakeet v2 (English)", "nemo-parakeet-tdt-0.6b-v2-int8", 460, 1200, "CC-BY-4.0",
          "https://huggingface.co/nvidia/parakeet-tdt-0.6b-v2", "English only, with punctuation. As fast as v3."),
    hears("whisper-distil-large-v3.5", "whisper", "Whisper distil-large v3.5 (English)", "whisper-distil-large-v3.5", 505, 1700, "MIT",
          "https://huggingface.co/distil-whisper/distil-large-v3.5", "The large Whisper made smaller for English: accurate with accents and noise."),
    hears("whisper-medium", "whisper", "Whisper medium", "whisper-medium", 1842, 2600, "MIT", "https://github.com/openai/whisper",
          "99 languages, clearly more accurate than small on the rarer ones. Slow without patience.", min_ram_gb=8),
    hears("whisper-large-v3", "whisper", "Whisper large v3", "whisper-large-v3", 1019, 3200, "MIT", "https://github.com/openai/whisper",
          "The most accurate Whisper for the widest range of languages, and the slowest.", min_ram_gb=12),
    hears("qwen3-asr", "qwen-asr", "Qwen3-ASR 0.6B", "qwen3-asr-0.6B-int8-2026-03-25", 838, 2300, "Apache-2.0", "https://github.com/QwenLM/Qwen3-ASR",
          "A language model that listens: good with mixed languages, songs and background noise; 30 languages, among them Arabic, Chinese, Hindi and Japanese.", min_ram_gb=8),
    hears("canary-180m", "canary", "Canary 180M flash (small)", "nemo-canary-180m-flash-en-es-de-fr-int8", 147, 400, "CC-BY-4.0",
          "https://huggingface.co/nvidia/canary-180m-flash", "Small, with punctuation: English, Spanish, German and French. Say which language it is: it does not find it."),
    hears("sense-voice", "sense", "SenseVoice small", "sense-voice-zh-en-ja-ko-yue-int8-2024-07-17", 155, 400, "FunASR Model License (attribution)",
          "https://github.com/FunAudioLLM/SenseVoice", "Very fast for Chinese, Cantonese, Japanese, Korean and English."),
    hears("omnilingual-300m", "omnilingual", "Omnilingual 300M (1,600 languages)", "omnilingual-asr-1600-languages-300M-ctc-int8-2025-11-12", 279, 600, "Apache-2.0",
          "https://github.com/facebookresearch/omnilingual-asr", "For languages the others do not know: over 1,600, among them Swahili, Yoruba, Hausa and "
          "Quechua. Writes small letters without punctuation."),
    hears("omnilingual-1b", "omnilingual", "Omnilingual 1B (1,600 languages)", "omnilingual-asr-1600-languages-1B-ctc-int8-2025-11-12", 750, 1600, "Apache-2.0",
          "https://github.com/facebookresearch/omnilingual-asr", "The larger one of the two: more accurate, slower.", min_ram_gb=8),
]
# 2.61.0: talking with Kimi (live.py): a recogniser fast enough to follow a person, and the ear for "Hey Kimi"
CATALOG += [
    {"key": "moonshine-base-en", "role": "ear", "family": "moonshine", "name": "Kimi's ear (Moonshine base, English)", "mb": 106,
     "url": f"{RELEASES}/asr-models/sherpa-onnx-moonshine-base-en-quantized-2026-02-27.tar.bz2", "licence": "MIT",
     "page": "https://github.com/moonshine-ai/moonshine", "voices": [],
     "about": "Follows what you say while you talk with Kimi: a sentence in a fraction of a second on a laptop's processor."},
    {"key": "wake-zipformer", "role": "wake", "family": "kws", "name": "“Hey Kimi” (wake phrase)", "mb": 31,
     "url": f"{RELEASES}/kws-models/sherpa-onnx-kws-zipformer-zh-en-3M-2025-12-20.tar.bz2", "licence": "Apache-2.0",
     "page": "https://k2-fsa.github.io/sherpa/onnx/kws/index.html", "voices": [],
     "about": "Listens for the wake phrase on this computer. Nothing it hears is kept or sent."},
    {"key": "voice-prints", "role": "who", "family": "print", "name": "Voices of people", "mb": 28,
     "url": f"{RELEASES}/speaker-recongition-models/3dspeaker_speech_campplus_sv_en_voxceleb_16k.onnx", "licence": "Apache-2.0",
     "page": "https://github.com/modelscope/3D-Speaker", "voices": [],
     "about": "Tells who is talking, once Kimi was asked to remember a voice. Voices are kept on this computer only."},
    {"key": "spleeter", "role": "parts", "family": "spleeter", "name": "Singing and tune", "mb": 47,
     "url": f"{RELEASES}/source-separation-models/sherpa-onnx-spleeter-2stems-int8.tar.bz2", "licence": "MIT",
     "page": "https://github.com/deezer/spleeter", "voices": [],
     "about": "Takes a song apart into its singing and its tune, for karaoke and remixes: a song of four minutes in some fifteen seconds on two processor cores."},
    {"key": "room-zipformer", "role": "room", "family": "tagging", "name": "Room sounds", "mb": 106,
     "url": f"{RELEASES}/audio-tagging-models/sherpa-onnx-zipformer-small-audio-tagging-2024-04-15.tar.bz2", "licence": "Apache-2.0",
     "page": "https://github.com/k2-fsa/icefall/pull/1421", "voices": [],
     "about": "Tells speech from the sounds of a room (music, a television, a fan, a cough, a dog), so that Kimi answers people and not noise."},
]
# Music on this computer: every model is four files from one repository (chosen from its listing when downloaded).
ACE_REPO = "Serveurperso/ACE-Step-1.5-GGUF"


def ace(key, name, mb, ram, about, lm, dit, recommended=False, lm_files=("Q8_0", "Q6_K", "Q5_K_M"), renderer="turbo"):
    part = lambda slot, match, prefer: {"slot": slot, "sources": [{"repo": ACE_REPO, "match": match}], "prefer": prefer}  # noqa: E731
    return {"key": key, "role": "music", "family": "ace", "name": name, "mb": mb, "min_ram_gb": ram, "about": about,
            "recommended": recommended, "licence": "MIT", "page": f"https://huggingface.co/{ACE_REPO}", "voices": [],
            "hf": [part("lm", rf"^acestep-5Hz-lm-{lm}-.*\.gguf$", list(lm_files)),
                   part("dit", rf"^acestep-v15-{renderer}-(Q|BF)[^-]*\.gguf$", dit),
                   part("encoder", r"^Qwen3-Embedding-0\.6B-.*\.gguf$", ["Q8_0"]),
                   part("vae", r"^vae-.*\.gguf$", ["BF16"])]}


CATALOG += [
    ace("ace-step-light", "ACE-Step 1.5 (light)", 3300, 8, "Music from a description, with or without singing, on this "
        "computer. The lightest set: expect several minutes for 30 seconds of music on a processor alone.",
        "0\\.6B", ["Q4_K_M", "Q5_K_M", "Q6_K", "Q8_0"], recommended=True),
    ace("ace-step", "ACE-Step 1.5 (better)", 5700, 16, "The same model with a larger planner and finer weights: "
        "better structure and words, slower, and it wants 16 GB of memory or a graphics card.",
        "1\\.7B", ["Q8_0", "Q6_K"]),
    # 2.71.0: larger planners and renderers, for computers that have the memory. The parts they share are not downloaded twice.
    ace("ace-step-writer", "ACE-Step 1.5 (large planner)", 7000, 16, "The largest planner (4B) with the fast renderer: the best "
        "song structure and words of the fast sets.", "4B", ["Q8_0", "Q6_K"], lm_files=("Q5_K_M", "Q6_K")),
    ace("ace-step-fine", "ACE-Step 1.5 (fine render, 50 steps)", 5700, 16, "The renderer that takes its time: 50 steps instead of 8, "
        "so about six times longer, for a cleaner sound. For finished pieces.", "1\\.7B", ["Q8_0", "Q6_K"], renderer="sft"),
    ace("ace-step-xl", "ACE-Step 1.5 XL (fast)", 6200, 16, "The renderer of twice the size, still in 8 steps: fuller sound. A graphics "
        "card helps a lot.", "1\\.7B", ["Q4_K_M", "Q5_K_M"], renderer="xl-turbo"),
    ace("ace-step-xl-fine", "ACE-Step 1.5 XL (fine render, 50 steps)", 7900, 24, "The large planner and the large renderer in 50 steps: the "
        "best this family can do. Wants a graphics card, or a night.", "4B", ["Q5_K_M", "Q4_K_M"], lm_files=("Q5_K_M", "Q6_K"), renderer="xl-sft"),
]
ACE_LM, ACE_SYNTH, ACE_CODEC = ("ace-lm.exe", "ace-synth.exe", "neural-codec.exe") if os.name == "nt" else ("ace-lm", "ace-synth", "neural-codec")
ACE_ASSET = {"nt": "acestep-windows-x64.zip"}.get(os.name, "acestep-linux-x64.tar.gz")   # no ARM64 build is published yet
VAD_URL = f"{RELEASES}/asr-models/silero_vad.onnx"
ONLINE = {
    "openai": {"name": "OpenAI",
               "tts": {"match": r"tts", "suggest": ["gpt-4o-mini-tts", "tts-1-hd", "tts-1"], "per_minute": 0.015},
               "stt": {"match": r"transcribe|whisper", "suggest": ["gpt-4o-transcribe", "gpt-4o-mini-transcribe", "whisper-1"],
                       "per_minute": 0.006},
               "voices": "alloy ash ballad coral echo fable nova onyx sage shimmer verse".split()},
    "google": {"name": "Google",
               "tts": {"match": r"tts", "suggest": ["gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"], "per_minute": 0.015},
               "stt": {"match": r"flash(?!.*(tts|image|live))", "suggest": ["gemini-3.5-flash", "gemini-2.5-flash"],
                       "per_minute": 0.006},
               "music": {"match": r"lyria", "suggest": ["lyria-3.5", "lyria-3-clip-preview"], "per_item": 0.10},
               "voices": ("Zephyr Puck Charon Kore Fenrir Leda Orus Aoede Callirrhoe Autonoe Enceladus Iapetus Umbriel "
                          "Algieba Despina Erinome Algenib Rasalgethi Laomedeia Achernar Alnilam Schedar Gacrux "
                          "Pulcherrima Achird Zubenelgenubi Vindemiatrix Sadachbia Sadaltager Sulafat").split()},
}
ROLES = {"tts": "speech", "stt": "transcription", "music": "music", "clone": "a voice from a recording"}

SMALL = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
         "seventeen eighteen nineteen").split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()


class SoundError(RuntimeError):
    pass


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")[:48] or "sound"


def number_words(n):
    """A whole number below a million million in English words."""
    if n < 20:
        return SMALL[n]
    if n < 100:
        return TENS[n // 10 - 2] + ("-" + SMALL[n % 10] if n % 10 else "")
    if n < 1000:
        return SMALL[n // 100] + " hundred" + (" and " + number_words(n % 100) if n % 100 else "")
    for size, word in ((10**9, "billion"), (10**6, "million"), (1000, "thousand")):
        if n >= size:
            rest = n % size
            return number_words(n // size) + " " + word + ((" " if rest >= 100 else " and ") + number_words(rest) if rest else "")
    return str(n)


def spell_english(text):
    """Numbers, money and signs as words. Speech models that pronounce from a dictionary skip what is not a word,
    so "45%" or "2026" would be silent."""
    def year(m):
        n = int(m.group(0))
        a, b = divmod(n, 100)
        if b == 0:
            return number_words(a) + " hundred"
        return number_words(a) + " " + ("oh " + SMALL[b] if b < 10 else number_words(b))

    def number(m):
        whole, frac = m.group(1).replace(",", ""), m.group(2)
        if len(whole) > 12 or (whole.startswith("0") and len(whole) > 1):      # phone numbers, codes
            return " ".join(SMALL[int(c)] for c in whole)
        words = number_words(int(whole))
        return words + (" point " + " ".join(SMALL[int(c)] for c in frac) if frac else "")
    money = {"$": "dollars", "€": "euros", "£": "pounds"}
    units = {"k": "thousand", "m": "million", "b": "billion"}
    text = re.sub(r"([$€£])\s?(\d[\d,]*(?:\.\d+)?)(?:\s?(thousand|million|billion|trillion|[kKmMbB]\b))?",
                  lambda m: " ".join(x for x in (m.group(2), units.get((m.group(3) or "").lower(), m.group(3) or ""),
                                                 money[m.group(1)]) if x), text)
    text = re.sub(r"(\d)\s?%", r"\1 percent", text).replace("&", " and ").replace("+", " plus ").replace("=", " equals ")
    text = re.sub(r"(?<![\d.,])(1[1-9]\d\d|20\d\d)(?!\d|,\d|\.\d)", year, text)
    text = re.sub(r"(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?", number, text)
    return re.sub(r"\s{2,}", " ", text)


# the most common small words of the languages a voice may know: enough to tell which one a text is in
COMMON = {"en": "the and of to is in that it was for", "es": "el los las que y en una por con del", "fr": "le les des et est une dans pour que qui", "de": "der die und das ist nicht ein eine mit den",
          "pt": "os as que não uma para com em do da", "it": "il gli che di una per con sono del della", "nl": "de het een en van is niet dat op met", "pl": "i w nie na że się jest do z to",
          "ro": "și de la în nu este un cu pe care", "sv": "och att det som en är inte på av för", "da": "og at det er en ikke på af til der", "fi": "ja on ei se että oli hän mutta kun niin",
          "cs": "a je se že na v to není s jako", "sk": "a je sa že na v to nie s ako", "hu": "a az és hogy nem is egy van ez meg", "tr": "ve bir bu da için ile çok ne olarak daha", "id": "yang dan di ini itu dengan untuk tidak dari ke",
          "vi": "và là của không có một cho được những trong", "hr": "i je u se da na nije su za što", "sl": "in je da na se ni so za pa ki", "et": "ja on ei see et oli ta kui aga ning", "lt": "ir yra kad į su tai ne iš kaip bet", "lv": "un ir ka uz ar tas nav no kā bet"}
SCRIPTS = (("ko", "\uac00-\ud7af"), ("ja", "\u3040-\u30ff"), ("ar", "\u0600-\u06ff"), ("el", "\u0370-\u03ff"), ("hi", "\u0900-\u097f"))


def language_of(text, known, wanted=""):
    """The language of a text among those a voice knows (two letters). `wanted` wins when the voice knows it."""
    wanted = str(wanted or "").lower()[:2]
    if wanted in known:
        return wanted
    text = str(text or "").lower()
    for code, letters in SCRIPTS:
        if code in known and len(re.findall(f"[{letters}]", text)) >= 2:
            return code
    if re.search(r"[\u0400-\u04ff]{2}", text):
        code = "uk" if re.search("[іїєґ]", text) else "bg" if "ъ" in text and not re.search("[ыэё]", text) else "ru"
        return code if code in known else "ru" if "ru" in known else "en"
    words = re.findall(r"[^\W\d_]+", text)
    score = {code: sum(w in common for w in words) for code, common in ((c, set(v.split())) for c, v in COMMON.items()) if code in known}
    best = max(score, key=score.get, default="en")
    return best if score.get(best, 0) > score.get("en", 0) else "en"


def read_pcm(path, rate=44100, channels=2):
    """An audio (or video) file as float32 samples of shape (n, channels)."""
    import av
    import numpy as np
    chunks = []
    with av.open(str(path)) as box:
        stream = next((s for s in box.streams if s.type == "audio"), None)
        if stream is None:
            raise SoundError(f"{Path(path).name} has no sound in it")
        resampler = av.AudioResampler(format="flt", layout="stereo" if channels == 2 else "mono", rate=rate)
        for frame in list(box.decode(stream)) + [None]:
            for out in resampler.resample(frame):
                chunks.append(out.to_ndarray().reshape(-1, channels))
    return np.concatenate(chunks).astype("float32") if chunks else np.zeros((0, channels), dtype="float32")


def write_audio(path, samples, rate):
    """Write float32 samples (n, channels) by the file's ending: .wav as it is, .mp3 and .m4a encoded. Returns the
    file written: a .wav beside it when this computer's media library cannot encode the format."""
    import av
    import numpy as np
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    samples = np.clip(samples, -1.0, 1.0)
    channels = samples.shape[1]
    pcm = (samples * 32767).astype("<i2")
    if path.suffix.lower() == ".wav":
        with wave.open(str(path), "wb") as f:
            f.setnchannels(channels)
            f.setsampwidth(2)
            f.setframerate(rate)
            f.writeframes(pcm.tobytes())
        return path
    codec = {".mp3": "mp3", ".m4a": "aac"}.get(path.suffix.lower())
    if not codec:
        raise SoundError(f"Sound can be saved as .wav, .mp3 or .m4a, not {path.suffix}")
    layout = "stereo" if channels == 2 else "mono"
    try:
        av.Codec(codec, "w")
    except Exception:
        return write_audio(path.with_suffix(".wav"), samples, rate)
    with av.open(str(path), "w") as box:
        stream = box.add_stream(codec, rate=rate, layout=layout)
        stream.bit_rate = 128000 if channels == 2 else 96000
        fifo = av.AudioFifo()
        frame = av.AudioFrame.from_ndarray(np.ascontiguousarray(pcm.reshape(1, -1)), format="s16", layout=layout)
        frame.sample_rate = rate
        for part in av.AudioResampler(format=stream.codec_context.format.name, layout=layout, rate=rate).resample(frame):
            fifo.write(part)
        size = stream.codec_context.frame_size or 1024
        while fifo.samples:
            part = fifo.read(min(size, fifo.samples))
            part.sample_rate = rate
            for packet in stream.encode(part):
                box.mux(packet)
        for packet in stream.encode(None):
            box.mux(packet)
    return path


def seconds_of(path):
    try:
        import av
        with av.open(str(path)) as box:
            return round(float(box.duration or 0) / 1_000_000, 2)
    except Exception:
        return 0.0


def srt(segments):
    def stamp(t):
        ms = int(round(t * 1000))
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"
    return "\n".join(f"{i}\n{stamp(s['start'])} --> {stamp(s['end'])}\n{s['text']}\n" for i, s in enumerate(segments, 1))


class Sound:
    def __init__(self, app):
        self.app, self.db = app, app.db
        self.pool = Pool(app)                 # several local jobs at a time, as many as memory allows
        self.downloads = {}
        self.work = Works(app, "sound", "sound_job")       # 2.73.0: its jobs outlive the app and can be continued
        for old in (app.paths.data / "work").glob("auto_*"):       # what chats began and never asked for again
            if time.time() - old.stat().st_mtime > 7 * 86400:
                shutil.rmtree(old, ignore_errors=True)

    @property
    def jobs(self):
        return self.work.jobs

    def _keep(self, folder, what, asked):
        """(the folder in which work keeps what is finished, whether it is this work's own). Work of the window has its
        job's folder; work of a chat or an agent gets one named by what was asked, so that asking again goes on."""
        path = Path(folder) if folder else self.app.paths.data / "work" / tunes.folder_name(f"auto_{what}", asked)
        path.mkdir(parents=True, exist_ok=True)
        return path, not folder

    # ------------------------------------------------------------------ what this computer can do
    @staticmethod
    def library():
        if os.environ.get("KIMILM_SOUND_LIBRARY"):          # tests name the version they stand in for
            return os.environ["KIMILM_SOUND_LIBRARY"]
        try:
            return metadata.version("sherpa-onnx")
        except metadata.PackageNotFoundError:
            return None

    def espeak(self):
        """True when the installed speech library still pronounces through espeak-ng (its 1.x versions)."""
        return (self.library() or "").startswith("1.")

    def hidden_tools(self):
        """Sound tools that have no model to work with right now (they are not offered to an agent)."""
        from .tools.sound import NEEDS
        can = self.can()
        return {name for name, role in NEEDS.items() if not (any(can[r] for r in ("tts", "stt", "music")) if role == "any" else can[role])}

    def folder(self):
        return self.app.paths.models_dir({"models_dir": self.db.setting("models_dir")}) / "sound"

    def usable(self, entry):
        return not entry.get("needs_espeak") or self.espeak()

    # ------------------------------------------------------------------ models
    def models(self):
        rows = self.db.all("SELECT * FROM sound_models ORDER BY added")
        for r in rows:
            r["default"] = self.db.setting(f"sound_{r['role']}", "") == r["id"]
            if r["kind"] == "local":
                entry = next((c for c in CATALOG if c["key"] == r["id"]), {})
                if r["family"] == "ace":
                    r["ready"] = Path(r["path"]).is_dir() and bool(self.music_engine())
                    r["why"] = "" if r["ready"] else ("its files are missing" if not Path(r["path"]).is_dir() else
                                                      "the music engine is not installed")
                    continue
                r["ready"] = bool(self.library()) and Path(r["path"]).is_dir() and self.usable(entry)
                r["why"] = "" if r["ready"] else ("the speech library is not installed" if not self.library() else
                                                  "its files are missing" if not Path(r["path"]).is_dir() else
                                                  "it needs the wider pronunciation library")
            else:
                r["ready"] = self.app.providers.ready(r["provider"])
                r["why"] = "" if r["ready"] else "its provider has no key"
        return rows

    def get(self, model_id):
        return next((m for m in self.models() if m["id"] == model_id), None)

    def default(self, role):
        """The model used for a role when none is named: the chosen one, else a ready local one, else online."""
        rows = [m for m in self.models() if m["role"] == role and m["ready"]]
        return next((m for m in rows if m["default"]), None) or next((m for m in rows if m["kind"] == "local"), None) \
            or (rows[0] if rows else None)

    def can(self):
        return {role: self.default(role) is not None for role in ROLES}

    def available(self):
        can = self.can()
        return can["tts"] or can["stt"] or can["music"]

    def _insert(self, row):
        if self.db.get("sound_models", row["id"]):
            self.db.delete("sound_models", row["id"])
        self.db.insert("sound_models", {"provider": "", "remote_id": "", "path": "", "family": "", "size": 0,
                                        "licence": "", "settings": {}, **row, "added": now()})
        self.app.bus.publish("sound_changed")
        return self.get(row["id"])

    def add_online(self, provider, role, remote_id):
        spec = (ONLINE.get(provider) or {}).get(role)
        if not spec:
            what = ROLES.get(role, role)
            raise ValueError("Claude does not speak, listen or make music through its interface." if provider == "anthropic"
                             else f"{(ONLINE.get(provider) or {}).get('name', provider)} is not set up here for {what}.")
        remote_id = str(remote_id or "").strip().removeprefix("models/")
        if not remote_id:
            raise ValueError("Choose the provider's model")
        settings = {k: spec[k] for k in ("per_minute", "per_item") if k in spec}
        return self._insert({"id": slug(f"{provider}-{remote_id}"), "kind": "online", "role": role, "provider": provider,
                             "remote_id": remote_id, "name": f"{ONLINE[provider]['name']} · {remote_id}", "settings": settings})

    def add_folder(self, key, path):
        """A model of the catalogue whose unpacked folder is already on this computer (used where it is)."""
        entry = next((c for c in CATALOG if c["key"] == key), None)
        if not entry:
            raise ValueError("Choose which model the folder holds")
        folder = Path(str(path or ""))
        kind = "*.gguf" if entry["family"] == "ace" else "*.onnx"
        if not folder.is_dir() or not any(folder.glob(kind)):
            raise ValueError(f"{folder} is not a folder with a model's {kind[1:]} files in it")
        size = sum(p.stat().st_size for p in folder.rglob("*") if p.is_file())
        settings = self._ace_settings(folder) if entry["family"] == "ace" else {}
        return self._insert({"id": entry["key"], "kind": "local", "role": entry["role"], "family": entry["family"],
                             "name": entry["name"], "path": str(folder), "size": size, "licence": entry["licence"],
                             "settings": settings})

    @staticmethod
    def _ace_settings(folder):
        """Which file is the planner and which the renderer (the programs are told by name)."""
        names = sorted(p.name for p in Path(folder).glob("*.gguf"))
        lm = next((n for n in names if "-lm-" in n), "")
        dit = next((n for n in names if n.startswith("acestep-v15")), "")
        if not lm or not dit or not any(n.startswith("vae") for n in names) or not any("Embedding" in n for n in names):
            raise ValueError("A music model needs four files: the planner (…-lm-…), the renderer (acestep-v15-…), "
                             "the text encoder (Qwen3-Embedding-…) and the VAE (vae-…)")
        # the turbo renderers are made for 8 steps; the others (sft, base) need 50
        fast = "turbo" in dit
        return {"lm": lm, "dit": dit, "steps": 8 if fast else 50, "shift": 3.0 if fast else 1.0}

    def update(self, model_id, data):
        row = self.db.get("sound_models", model_id)
        if not row:
            raise KeyError(model_id)
        if data.get("default"):
            self.db.set_setting(f"sound_{row['role']}", model_id)
        if isinstance(data.get("settings"), dict):
            self.db.update("sound_models", model_id, {"settings": {**(row.get("settings") or {}), **data["settings"]}})
        self.app.bus.publish("sound_changed")
        return self.get(model_id)

    def remove(self, model_id):
        row = self.db.get("sound_models", model_id)
        if not row:
            raise KeyError(model_id)
        if row["kind"] == "local" and row.get("path") and self.folder() in Path(row["path"]).parents:
            shutil.rmtree(row["path"], ignore_errors=True)          # only what KimiLM downloaded itself
        self.db.delete("sound_models", model_id)
        self.app.bus.publish("sound_changed")

    def catalog(self):
        have = {m["id"] for m in self.models() if m["kind"] == "local"}
        try:
            import psutil
            ram_gb = psutil.virtual_memory().total / 2**30
        except Exception:
            ram_gb = 0
        return [{k: c[k] for k in ("key", "role", "name", "mb", "licence", "page", "about")} | {"ram": c.get("ram"), "languages": len(c.get("languages") or [])}
                | {"installed": c["key"] in have, "usable": self.usable(c), "recommended": bool(c.get("recommended")),
                   "fits": not c.get("min_ram_gb") or not ram_gb or ram_gb >= c["min_ram_gb"] * 0.93,
                   "voices": len(c["voices"]), "download": self.downloads.get(c["key"])} for c in CATALOG]

    def start_download(self, key):
        entry = next((c for c in CATALOG if c["key"] == key), None)
        if not entry:
            raise KeyError(key)
        if not self.usable(entry):
            raise ValueError(f"{entry['name']} needs the wider pronunciation library (see the note in Audio → Models)")
        state = self.downloads.get(key)
        if state and state["state"] in ("starting", "downloading", "unpacking"):
            return state
        state = self.downloads[key] = {"key": key, "name": entry["name"], "state": "starting", "done": 0,
                                       "total": entry["mb"] * 2**20, "error": None, "cancel": False}
        self.app.jobs.follow("download", "Download: " + entry["name"] + " (" + {"tts": "voice", "clone": "voice", "stt": "transcription", "music": "music", "ear": "talking", "wake": "talking", "room": "talking", "who": "talking", "parts": "music"}.get(entry.get("role"), "sound") + " model)",
                             self._download(entry, state), lambda: state, stop=lambda: state.update(cancel=True),
                             payload={"what": "sound model", "key": key})
        return state

    def cancel_download(self, key):
        if key in self.downloads:
            self.downloads[key]["cancel"] = True

    async def _download(self, entry, state):
        publish = lambda: self.app.bus.publish("sound_download", **{k: v for k, v in state.items() if k != "cancel"})  # noqa: E731
        folder = self.folder()
        try:
            if entry.get("hf"):
                return await self._download_parts(entry, state, publish)
            archive = folder / Path(entry["url"]).name

            def progress(done, total, rate):
                state.update(state="downloading", done=done, total=total or state["total"])
                publish()
            await fetch(entry["url"], archive, state=state, progress=progress)
            state.update(state="unpacking")
            publish()
            target = folder / entry["key"]
            if archive.suffix == ".onnx":                       # 2.65.0: a model that is one file
                target.mkdir(parents=True, exist_ok=True)
                os.replace(archive, target / "model.onnx")
            else:
                await asyncio.to_thread(self._unpack, archive, target)
                archive.unlink(missing_ok=True)
            if entry["role"] in ("stt", "ear") and not (folder / "silero_vad.onnx").exists():
                await download(VAD_URL, folder / "silero_vad.onnx")      # finds where speech is in a recording
            size = sum(p.stat().st_size for p in target.rglob("*") if p.is_file())
            self._insert({"id": entry["key"], "kind": "local", "role": entry["role"], "family": entry["family"],
                          "name": entry["name"], "path": str(target), "size": size, "licence": entry["licence"]})
            state.update(state="done", done=state["total"])
        except Exception as exc:
            state.update(state="cancelled" if state["cancel"] else "failed", error=str(exc)[:300])
            self.app.log(f"sound model {entry['key']}: {type(exc).__name__}: {exc}")
        finally:
            publish()
            self.app.bus.publish("sound_changed")

    async def _download_parts(self, entry, state, publish):
        """A model made of several files of a Hugging Face repository (music): the files are chosen from the
        repository's listing, because publishers add and rename quantisations."""
        from urllib.parse import quote
        token = self.app.secrets.get("hf_token")
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        listing = {}
        for repo in {s["repo"] for p in entry["hf"] for s in p["sources"]}:
            tree = await fetch_json(f"{HF}/api/models/{repo}/tree/main?recursive=true", headers)
            listing[repo] = [{"path": f["path"], "size": (f.get("lfs") or {}).get("size") or f.get("size") or 0}
                             for f in tree if f.get("type") == "file"]
        chosen = []
        for part in entry["hf"]:
            repo, f = pick_file(listing, part)
            if not f:
                raise SoundError(f"The {part['slot']} file was not found in {part['sources'][0]['repo']}. The publisher "
                                 "may have renamed it.")
            chosen.append((repo, f))
        state["total"] = sum(f["size"] for _, f in chosen)
        target, before = self.folder() / entry["key"], 0
        for repo, f in chosen:
            dest = target / Path(f["path"]).name

            def progress(done, total, rate, before=before):
                state.update(state="downloading", done=before + done)
                publish()
            twin = next((p for p in self.folder().glob(f"*/{dest.name}") if p != dest and f["size"] and p.stat().st_size == f["size"]), None)
            if twin and not dest.exists():         # 2.71.0: another set has this very file: one copy on the disk, two names
                dest.parent.mkdir(parents=True, exist_ok=True)
                try:
                    os.link(twin, dest)
                except OSError:
                    await asyncio.to_thread(shutil.copyfile, twin, dest)
            if not (dest.exists() and f["size"] and dest.stat().st_size == f["size"]):
                await fetch(f"{HF}/{repo}/resolve/main/{quote(f['path'])}?download=true", dest, state=state, headers=headers,
                            expected_size=f["size"] or None, progress=progress)
            before += f["size"]
        self._insert({"id": entry["key"], "kind": "local", "role": entry["role"], "family": entry["family"],
                      "name": entry["name"], "path": str(target), "size": state["total"], "licence": entry["licence"],
                      "settings": self._ace_settings(target)})
        state.update(state="done", done=state["total"])

    @staticmethod
    def _unpack(archive, target):
        """Unpack a model archive (one folder inside) so that the model's files are directly in `target`."""
        tmp = target.with_name(target.name + ".tmp")
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True)
        with tarfile.open(archive, "r:*") as tar:
            tar.extractall(tmp, filter="data")
        inner = [p for p in tmp.iterdir()]
        source = inner[0] if len(inner) == 1 and inner[0].is_dir() else tmp
        shutil.rmtree(target, ignore_errors=True)
        shutil.move(str(source), str(target))
        shutil.rmtree(tmp, ignore_errors=True)

    async def online_candidates(self, provider, role):
        spec = (ONLINE.get(provider) or {}).get(role)
        if not spec:
            raise ValueError("Claude does not speak, listen or make music through its interface." if provider == "anthropic"
                             else f"{provider} is not set up here for {ROLES.get(role, role)}.")
        try:
            conf = self.app.providers.conf(provider)
            async with httpx.AsyncClient(timeout=30) as http:
                r = await http.get(conf["base"].rstrip("/") + "/models", headers=self.app.providers.headers(provider))
            r.raise_for_status()
            data = r.json()
            ids = [str(m.get("id") or m.get("name") or "").removeprefix("models/") for m in data.get("data") or data.get("models") or []]
            found = sorted({i for i in ids if re.search(spec["match"], i, re.I)}, reverse=True)
            if found:
                return {"models": found, "from": "provider"}
        except Exception as exc:
            self.app.log(f"sound models of {provider}: {type(exc).__name__}: {exc}")
        return {"models": spec["suggest"], "from": "suggestions"}

    # ------------------------------------------------------------------ voices
    def voices(self):
        """Every voice that can speak now: speakers of installed models, providers' voices, voices from recordings."""
        out = []
        models = [m for m in self.models() if m["role"] in ("tts", "clone")]
        for m in models:
            if m["role"] != "tts":
                continue
            if m["kind"] == "local":
                entry = next((c for c in CATALOG if c["key"] == m["id"]), {"voices": []})
                for v in entry["voices"]:
                    if v.get("needs_espeak") and not self.espeak():
                        continue
                    out.append({"id": f"{m['id']}:{v['speaker']}", "name": v["name"], "kind": "local", "model": m["id"],
                                "model_name": m["name"], "language": v["language"], "gender": v["gender"], "ready": m["ready"]})
            else:
                for name in ONLINE[m["provider"]]["voices"]:
                    out.append({"id": f"{m['id']}:{name}", "name": name.capitalize(), "kind": "online", "model": m["id"],
                                "model_name": m["name"], "language": "many", "gender": "", "ready": m["ready"]})
        clone = self.default("clone")
        for v in self.db.all("SELECT * FROM voices ORDER BY created"):
            out.append({"id": f"voice:{v['id']}", "name": v["name"], "kind": "recording", "model": (clone or {}).get("id"),
                        "model_name": (clone or {}).get("name") or "needs Pocket TTS", "language": "English", "gender": "",
                        "ready": bool(clone) and Path(v["ref_audio"]).exists(), "whose": (v.get("consent") or {}).get("whose")})
        default = self.db.setting("sound_voice", "")
        for v in out:
            v["default"] = v["id"] == default
        return out

    def named(self, wanted, role):
        """2.71.0: a model by its id or its name, as a person or an agent says it ("parakeet", "Whisper large"). None when
        nothing was asked for; a SoundError with the choices when there is no such model."""
        want = " ".join(str(wanted or "").lower().split())
        if not want or want in ("default", "auto"):
            return None
        rows = [m for m in self.models() if m["role"] == role]
        plain = lambda t: re.sub(r"[^a-z0-9.]+", " ", str(t).lower()).strip()          # noqa: E731
        hit = next((m for m in rows if want in (m["id"].lower(), m["name"].lower())), None) or \
            next((m for m in rows if m["ready"] and set(plain(want).split()) <= set(plain(m["name"] + " " + m["id"]).split())), None)
        if hit and hit["ready"]:
            return hit
        ready = ", ".join(m["name"] for m in rows if m["ready"]) or "none yet"
        raise SoundError((f"{hit['name']} is not ready: {hit['why']}." if hit else f"There is no {ROLES.get(role, role)} model called {wanted!r} here.")
                         + f" Ready for {ROLES.get(role, role)}: {ready}. More can be downloaded in Audio → Voices & models.")

    def voice(self, wanted=None, model=None):
        """A voice by id or by name (as an agent would say it); without one, the default voice. `model`: only voices of
        this speech model (the default voice when it is one of them, else the model's first)."""
        voices = [v for v in self.voices() if v["ready"] and (not model or v["model"] == model)]
        if not voices:
            raise SoundError("No voice is set up yet. Open Audio → Models and download Kokoro for this computer, or "
                             "switch on an online voice (OpenAI or Google).")
        if wanted:
            w = str(wanted).strip().lower()
            hit = next((v for v in voices if v["id"].lower() == w), None) or \
                next((v for v in voices if w in (v["name"].lower(), v["id"].split(":", 1)[1].lower())), None)
            if not hit:
                names = ", ".join(v["name"] for v in voices[:40])
                raise SoundError(f"There is no voice called {wanted!r}. Voices: {names}")
            return hit
        return next((v for v in voices if v["default"]), None) or next(
            (v for v in voices if v["id"].endswith(":af_heart")), None) or voices[0]

    async def create_voice(self, name, audio, transcript="", consent=None):
        """A voice from a recording. Your own voice needs your confirmation; another person's voice needs a
        recording in which that person agrees."""
        consent = dict(consent or {})
        name = " ".join(str(name or "").split())[:60]
        if not name:
            raise ValueError("Give the voice a name")
        if consent.get("whose") == "mine":
            if not consent.get("confirmed"):
                raise ValueError("Confirm that the recording is your own voice")
        elif consent.get("whose") == "other":
            if not str(consent.get("person") or "").strip():
                raise ValueError("Say whose voice it is")
            if not consent.get("consent_audio") or not Path(consent["consent_audio"]).is_file():
                raise ValueError("Another person's voice needs a recording in which they agree to its use: add it")
        else:
            raise ValueError("Say whether this is your own voice or another person's (with their recorded consent)")
        if not audio or not Path(audio).is_file():
            raise ValueError("The recording was not found")
        samples = await asyncio.to_thread(read_pcm, audio, 24000, 1)
        if len(samples) < 24000 * 5:
            raise ValueError("The recording is shorter than 5 seconds: 10 to 30 seconds of clear speech work best")
        vid = new_id("vc_")
        folder = self.app.paths.data / "voices"
        ref = folder / f"{vid}.wav"
        await asyncio.to_thread(write_audio, ref, samples[: 24000 * 30], 24000)
        kept = {"whose": consent["whose"], "at": now(), "person": str(consent.get("person") or "")[:80],
                "statement": "I confirm this is my own voice." if consent["whose"] == "mine" else
                             "The person agreed in a recording that is kept with this voice."}
        if consent["whose"] == "other":
            proof = folder / f"{vid}-consent{Path(consent['consent_audio']).suffix.lower() or '.wav'}"
            shutil.copyfile(consent["consent_audio"], proof)
            kept["consent_audio"] = str(proof)
        self.db.insert("voices", {"id": vid, "name": name, "ref_audio": str(ref), "ref_text": str(transcript or "")[:1000],
                                  "consent": kept, "created": now()})
        self.app.bus.publish("sound_changed")
        return next(v for v in self.voices() if v["id"] == f"voice:{vid}")

    def delete_voice(self, voice_id):
        vid = voice_id.removeprefix("voice:")
        row = self.db.get("voices", vid)
        if not row:
            raise KeyError(voice_id)
        for path in (row["ref_audio"], (row.get("consent") or {}).get("consent_audio")):
            if path:
                Path(path).unlink(missing_ok=True)
        self.db.delete("voices", vid)
        self.app.bus.publish("sound_changed")

    # ------------------------------------------------------------------ the worker process
    async def _worker(self, job, status, track=None):
        """Run one job and return its last message: on the shared, loaded model when it is speech or transcription
        (2.71.0, sound_pool.py), else, or when that process died, in a process of its own."""
        if job.get("kind") in ("speak", "transcribe"):
            last = await self.pool.ask(job, status, track)
            if last is not None:
                if last.get("error"):
                    self.app.log(f"sound worker: {last['error']} | " + " | ".join(last.get("errors") or []))
                    raise SoundError(self._explain(last["error"], last.get("errors") or [], 1))
                return last
            if track:
                track.note("The shared sound process ended before this was done. Doing it again in a process of its own.")
            from .sound_pool import need_of
            async with self.pool.room(need_of(job), status, what=job["kind"]):
                return await self._worker_once(job, status, track)
        return await self._worker_once(job, status, track)

    async def _worker_once(self, job, status, track=None):
        """Run one job in its own process and return its last message."""
        folder = self.app.paths.data / "tmp"
        folder.mkdir(exist_ok=True)
        spec = folder / f"{new_id('snd_')}.json"
        spec.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
        stand_in = os.environ.get("KIMILM_SOUND_WORKER")
        cmd = [sys.executable, stand_in, str(spec)] if stand_in else [sys.executable, "-m", "kimilm.sound_worker", str(spec)]
        env = {**os.environ, "PYTHONPATH": os.pathsep.join(
            x for x in (str(Path(__file__).resolve().parents[1]), os.environ.get("PYTHONPATH", "")) if x)}
        env.pop("KIMILM_TOKEN", None)
        proc = await asyncio.create_subprocess_exec(*cmd, env=env, stdout=asyncio.subprocess.PIPE,
                                                    stderr=asyncio.subprocess.PIPE,
                                                    creationflags=0x08000000 if os.name == "nt" else 0)
        last, errors = {}, []

        async def notes():
            async for raw in proc.stderr:
                errors.append(raw.decode("utf-8", "replace").strip())
                del errors[:-30]
                if track and errors[-1] and "deprecated" not in errors[-1]:
                    track.output(errors[-1])
        reader = asyncio.ensure_future(notes())
        try:
            async for raw in proc.stdout:
                try:
                    last = json.loads(raw)
                except ValueError:
                    continue
                if last.get("text") and "done" not in last:
                    if last.get("beat"):          # the voice is at work: a sign of life, not a new step
                        getattr(status, "beat", status)(last["text"])
                    else:
                        status(last["text"])
            await proc.wait()
            await reader
        except asyncio.CancelledError:
            proc.kill()
            raise
        finally:
            spec.unlink(missing_ok=True)
        if last.get("error") or not last.get("done"):
            self.app.log("sound worker: " + (last.get("error") or f"exit {proc.returncode}") + " | " + " | ".join(errors[-6:]))
            raise SoundError(self._explain(last.get("error") or "", errors, proc.returncode))
        return last

    @staticmethod
    def _explain(error, errors, code):
        text = (error + " " + " ".join(errors)).lower()
        if "no module named 'sherpa_onnx'" in text or "no module named sherpa_onnx" in text:
            return ("The speech library is not installed. In the engine folder run: "
                    ".venv\\Scripts\\python.exe -m pip install -r requirements.txt")
        if "memoryerror" in text or "bad_alloc" in text or "failed to allocate" in text:
            return "This computer ran out of memory for the sound model. Close other apps or use a smaller model."
        if "to token ids" in text or "gave no sound" in text:
            return ("The voice could not pronounce this text. Voices on this computer read English (and Chinese); "
                    "for other languages use an online voice.")
        return (error.split(": ", 1)[-1] if error else f"The sound process stopped (code {code}).")[:400]

    # ------------------------------------------------------------------ speaking
    def _record(self, path, prompt, model_name, params, chat_id, source):
        row = {"id": new_id("med_"), "kind": "audio", "path": str(path), "chat_id": chat_id, "prompt": prompt[:4000],
               "model": model_name, "model_name": model_name, "source": source, "params": params, "created": now()}
        self.db.insert("media", row)
        self.app.bus.publish("sound_changed")
        return {**row, "name": Path(path).name}

    def _usage(self, row, cost, chat_id, job_id, purpose):
        self.db.insert("usage", {"id": new_id("use_"), "created": now(), "month": month_key(),
                                 "model_id": cloud_id(row["provider"], row["remote_id"]), "provider": row["provider"],
                                 "chat_id": chat_id, "job_id": job_id, "purpose": purpose, "input_tokens": 0,
                                 "output_tokens": 0, "cost": round(cost, 5), "estimated": 1})

    def _online_ok(self, row):
        if self.app.providers.over_budget():
            raise SoundError("This month's online budget is used up. Use a model on this computer, or raise the "
                             "budget in Models → Online.")
        return self.app.providers.conf(row["provider"])

    @staticmethod
    def _answer(response, row):
        if response.status_code >= 400:
            try:
                err = response.json().get("error")
                message = err.get("message") if isinstance(err, dict) else str(err)
            except Exception:
                message = response.text[:300]
            raise SoundError(f"{row['name']} refused the request ({response.status_code}): {str(message)[:300]}")
        return response

    @staticmethod
    def _interaction_audio(data):
        """The audio (and any text) of a Google interactions answer."""
        audio, text = None, []
        for step in data.get("steps") or []:
            if step.get("type") != "model_output":
                continue
            for part in step.get("content") or []:
                if part.get("type") == "audio" and part.get("data"):
                    audio = base64.b64decode(part["data"])
                elif part.get("type") == "text" and part.get("text"):
                    text.append(part["text"])
        return audio, "\n".join(text)

    async def _say_online(self, row, lines, dest):
        """Lines of one online model as one file. Google speaks two of its voices in a single request."""
        conf = self._online_ok(row)
        async with httpx.AsyncClient(timeout=httpx.Timeout(300, connect=20)) as http:
            if row["provider"] == "openai":
                body = {"model": row["remote_id"], "input": lines[0]["text"], "voice": lines[0]["speaker_id"].lower(),
                        "response_format": "wav"}
                if lines[0].get("style"):
                    body["instructions"] = lines[0]["style"]
                r = self._answer(await http.post(conf["base"].rstrip("/") + "/audio/speech", json=body,
                                                 headers=self.app.providers.headers("openai")), row)
                dest.write_bytes(r.content)
            else:
                root = re.sub(r"/openai/?$", "", conf["base"].rstrip("/"))
                content = [{"type": "text", "text": ln["text"], "annotations": [
                    {"type": "speech_metadata", **({"speaker": ln["speaker"]} if len(lines) > 1 else {}),
                     **({"style": ln["style"]} if ln.get("style") else {})}]} for ln in lines]
                if len(lines) > 1:
                    pairs = {ln["speaker"]: ln["speaker_id"] for ln in lines}
                    speech = {"mode": "conversational", "speakers": [{"speaker": s, "voice": v} for s, v in pairs.items()]}
                else:
                    speech = [{"voice": lines[0]["speaker_id"]}]
                body = {"model": row["remote_id"], "input": [{"type": "user_input", "content": content}],
                        "response_format": {"type": "audio"}, "generation_config": {"speech_config": speech}}
                r = self._answer(await http.post(f"{root}/interactions", json=body,
                                                 headers={"x-goog-api-key": self.app.providers.key("google") or ""}), row)
                audio, _ = self._interaction_audio(r.json())
                if not audio:
                    raise SoundError(f"{row['name']} answered without sound (it may have declined the text).")
                dest.write_bytes(audio)
        return dest

    def parse_script(self, text, default_voice=None):
        """Lines "Name: what they say" as a script; text without such lines is one speaker's text."""
        lines, current = [], None
        for raw in str(text or "").splitlines():
            line = raw.strip()
            m = re.match(r"^\**([A-Za-z][\w .'-]{0,30}?)\**\s*:\s+(.*)$", line)
            if m and not re.match(r"^(https?|note|warning|e\.g)$", m.group(1), re.I):
                current = {"speaker": m.group(1).strip(), "text": m.group(2).strip()}
                lines.append(current)
            elif line and current:
                current["text"] += " " + line
            elif line:
                current = {"speaker": "", "text": line}
                lines.append(current)
        speakers = {ln["speaker"] for ln in lines}
        if len(speakers - {""}) < 2 and not all(ln["speaker"] for ln in lines):
            return [{"speaker": "", "text": " ".join(str(text).split()), "voice": default_voice}]
        return lines

    async def speak(self, lines, *, chat_id=None, job_id=None, **how):
        with self.app.meter.making("speech", chat_id, job_id) as made:
            return made.of(await self._speak(lines, chat_id=chat_id, job_id=job_id, **how))

    async def _speak(self, lines, *, out_dir, voice=None, voices=None, speed=1.0, fmt="mp3", name=None, chat_id=None,
                     job_id=None, on_status=None, model=None, language="", keep=None):
        """Say `lines` ([{"text", "speaker", "voice", "style"}] or one text) and save one recording.
        `voices` maps speaker names to voices; a line's own "voice" wins; `voice` is used for the rest. `model`: the
        speech model whose voices are used where no voice is named. `language`: for a voice that knows several; without
        it, it is read off the text. `keep`: the folder where finished lines are kept until all are said (2.73.0)."""
        chosen_model = (self.named(model, "tts") or {}).get("id") if model else None
        status, track = self.app.jobs.reporter(on_status, job_id)
        if isinstance(lines, str):
            lines = self.parse_script(lines)
        lines = [dict(ln) for ln in lines if str(ln.get("text") or "").strip()]
        if not lines:
            raise SoundError("There is nothing to say")
        chosen, cast = {}, {}
        ready = [v for v in self.voices() if v["ready"]]
        for ln in lines:
            who = ln.get("speaker") or ""
            want = ln.get("voice") or (voices or {}).get(who) or (voice if not who or len({x.get("speaker") for x in lines}) == 1 else None)
            if want:
                v = self.voice(want)
            elif who in chosen:
                v = chosen[who]
            else:                       # a speaker without a voice: the default first, then one not used yet
                first = self.voice(voice) if voice else self.voice(model=chosen_model)
                heard = {c["gender"] for c in chosen.values()}       # the next speaker should sound different
                others = [x for x in ready if x["model"] == first["model"] and x["id"] != first["id"]
                          and x["language"] == first["language"]]
                pool = [first] + sorted(others, key=lambda x: (x["gender"] in heard, x["name"] not in ("Michael", "George", "Emma", "Bella")))
                v = next((x for x in pool if x["id"] not in {c["id"] for c in chosen.values()}), first)
            chosen.setdefault(who, v)
            cast[who or "Voice"] = v["name"]
            ln["_voice"] = v
        models = {m["id"]: m for m in self.models()}
        track.stages(["Prepare the voices", "Speak", "Join and save"])
        track.plan(speech={"voices": cast, "lines": len(lines), "words": sum(len(ln["text"].split()) for ln in lines),
                           "models": sorted({models[ln["_voice"]["model"]]["name"] for ln in lines}),
                           "where": "on this computer" if all(models[ln["_voice"]["model"]]["kind"] == "local" for ln in lines)
                           else "online (in part)"})
        track.at("Speak")
        # consecutive lines of the same kind are made together
        runs = []
        for ln in lines:
            v = ln["_voice"]
            m = models[v["model"]]
            key = ("local",) if m["kind"] == "local" else ("online", m["id"])
            duo = m["kind"] == "online" and m["provider"] == "google"
            if runs and runs[-1]["key"] == key and (m["kind"] == "local" or (
                    duo and len({x["_voice"]["id"] for x in runs[-1]["lines"]} | {v["id"]}) <= 2
                    and all(x.get("speaker") for x in runs[-1]["lines"] + [ln]))):
                runs[-1]["lines"].append(ln)
            else:
                runs.append({"key": key, "model": m, "lines": [ln]})
        tmp, own = self._keep(keep, "say", [[ln["text"], ln.get("speaker"), ln["_voice"]["id"], ln.get("speed") or speed, ln.get("pause"),
                                             ln.get("language") or language] for ln in lines])
        started, files, marks, cost = time.monotonic(), [], [], 0.0
        try:
            for i, run in enumerate(runs):
                part = tmp / f"{i:03d}.wav"
                there = tunes.read(part.with_suffix(".json"))
                if there is not None and part.is_file():                       # said before the work was cut off
                    marks.append(there)
                    files.append(part)
                    continue
                if run["key"][0] == "local":
                    job = {"kind": "speak", "out": str(part), "models": {}, "segments": [], "keep": str(tmp / "lines")}
                    for ln in run["lines"]:
                        v = ln["_voice"]
                        m = models[v["model"]]
                        job["models"][m["id"]] = {"family": m["family"], "dir": m["path"]}
                        entry = next((c for c in CATALOG if c["key"] == m["id"]), {})
                        lang = (language_of(ln["text"], entry["languages"], ln.get("language") or language) if entry.get("languages")
                                else "en" if v["language"].startswith("English") else "")
                        seg = {"model": m["id"], "text": spell_english(ln["text"]) if lang == "en" else ln["text"], "lang": lang, "english": lang == "en",
                               "speaker": ln.get("speaker") or "", "speed": float(ln.get("speed") or speed or 1.0)}
                        if ln.get("pause") is not None:        # the silence after this line (a script's own rhythm)
                            seg["pause"] = float(ln["pause"])
                        if v["kind"] == "recording":
                            row = self.db.get("voices", v["id"].removeprefix("voice:"))
                            seg.update(ref_audio=row["ref_audio"], ref_text=row.get("ref_text") or "")
                        else:
                            seg["sid"] = next(x["sid"] for x in entry["voices"] if x["speaker"] == v["id"].split(":", 1)[1])
                        job["segments"].append(seg)
                    done = await self._worker(job, status, track)
                    marks.append(done.get("segments") or [])
                else:
                    m = run["model"]
                    status(f"Asking {m['name']}…")
                    for ln in run["lines"]:
                        ln["speaker_id"] = ln["_voice"]["id"].split(":", 1)[1]
                    await self._say_online(m, run["lines"], part)
                    length = seconds_of(part)
                    price = float((m.get("settings") or {}).get("per_minute") or 0.015) * length / 60
                    cost += price
                    self._usage(m, price, chat_id, job_id, "speech")
                    marks.append([{"start": 0.0, "end": length, "text": " ".join(x["text"] for x in run["lines"]),
                                   "speaker": run["lines"][0].get("speaker") or ""}])
                files.append(part)
                tunes.write(part.with_suffix(".json"), marks[-1])
            track.at("Join and save")
            status("Putting the recording together…")
            out_dir = Path(out_dir)
            stem = slug(name or lines[0]["text"])[:40] + "-" + time.strftime("%Y%m%d-%H%M%S")
            dest = out_dir / f"{stem}.{fmt if fmt in ('wav', 'mp3', 'm4a') else 'mp3'}"
            dest, seconds, segments = await asyncio.to_thread(self._join, files, marks, dest)
        except asyncio.CancelledError:
            raise
        except Exception:
            if own and not any(tmp.rglob("*.wav")):        # nothing to go on from
                shutil.rmtree(tmp, ignore_errors=True)
            raise
        if own:
            shutil.rmtree(tmp, ignore_errors=True)
        params = {"mode": "script" if len({ln.get("speaker") for ln in lines}) > 1 else "speech", "seconds": seconds,
                  "voices": cast, "segments": segments, "took": round(time.monotonic() - started, 1)}
        if cost:
            params["cost"] = round(cost, 4)
        names = ", ".join(dict.fromkeys(ln["_voice"]["name"] for ln in lines))
        source = "online" if all(r["key"][0] == "online" for r in runs) else "local" if all(r["key"][0] == "local" for r in runs) else "mixed"
        return self._record(dest, " ".join(ln["text"] for ln in lines), names, params, chat_id, source)

    @staticmethod
    def _join(files, marks, dest, pause=0.4):
        """Join the parts (with a short pause between them) and return the length and where each line starts."""
        import numpy as np
        rate, pieces, segments, at = 24000, [], [], 0.0
        for path, part_marks in zip(files, marks):
            samples = read_pcm(path, rate, 1)
            segments += [{**m, "start": round(m["start"] + at, 2), "end": round(m["end"] + at, 2)} for m in part_marks]
            pieces += [samples, np.zeros((int(rate * pause), 1), dtype="float32")]
            at += len(samples) / rate + pause
        out = np.concatenate(pieces[:-1])
        return write_audio(dest, out, rate), round(len(out) / rate, 2), segments

    # ------------------------------------------------------------------ listening
    async def transcribe(self, audio, *, chat_id=None, job_id=None, **how):
        with self.app.meter.making("transcription", chat_id, job_id) as made:
            return made.of(await self._transcribe(audio, chat_id=chat_id, job_id=job_id, **how))

    async def _transcribe(self, audio, *, model=None, language="", out_dir=None, chat_id=None, job_id=None, on_status=None, keep=None):
        """The words of a recording (or of a video's sound), with times. Returns {"text", "segments", "seconds"…}."""
        status, track = self.app.jobs.reporter(on_status, job_id)
        audio = Path(audio)
        if not audio.is_file():
            raise SoundError(f"There is no file at {audio}")
        row = (self.named(model, "stt") if model else None) or self.default("stt")
        if not row or row["role"] != "stt" or not row["ready"]:
            raise SoundError("No transcription model is set up. Open Audio → Models and download Whisper for this "
                             "computer, or switch on an online one.")
        started = time.monotonic()
        track.stages(["Read the recording", "Write down what is said", "Save the text"])
        track.plan(transcription={"recording": audio.name, "model": row["name"], "language": language or "found by the model",
                                  "where": "on this computer" if row["kind"] == "local" else "online"})
        if row["kind"] == "local":
            vad = self.folder() / "silero_vad.onnx"
            if not vad.exists():
                status("Fetching the small model that finds speech…")
                await download(VAD_URL, vad)
            held, own = self._keep(keep, "hear", [str(audio), audio.stat().st_size, audio.stat().st_mtime, row["id"], language])
            job = {"kind": "transcribe", "audio": str(audio), "vad": str(vad), "keep": str(held / "heard.json"),
                   "model": {"family": row["family"], "dir": row["path"], "language": language or ""}}
            track.at("Write down what is said")
            try:
                done = await self._worker(job, status, track)
            except SoundError:
                if own and not any(held.iterdir()):
                    held.rmdir()
                raise
            result = {"text": done["text"], "segments": done["segments"], "seconds": done["seconds"]}
            if own:
                shutil.rmtree(held, ignore_errors=True)
        else:
            conf = self._online_ok(row)
            track.at("Write down what is said")
            status(f"Sending the recording to {row['name']}…")
            small = self.app.paths.data / "tmp" / f"{new_id('up_')}.mp3"       # small enough to send
            small = await asyncio.to_thread(lambda: write_audio(small, read_pcm(audio, 16000, 1), 16000))
            length, kind = seconds_of(small), "audio/mpeg" if small.suffix == ".mp3" else "audio/wav"
            try:
                async with httpx.AsyncClient(timeout=httpx.Timeout(600, connect=20)) as http:
                    if row["provider"] == "openai":
                        data = {"model": row["remote_id"], "response_format": "json"}
                        if language:
                            data["language"] = language
                        r = self._answer(await http.post(conf["base"].rstrip("/") + "/audio/transcriptions", data=data,
                                                         files={"file": (small.name, small.read_bytes(), kind)},
                                                         headers=self.app.providers.headers("openai")), row)
                        text = (r.json().get("text") or "").strip()
                    else:
                        root = re.sub(r"/openai/?$", "", conf["base"].rstrip("/"))
                        ask = "Transcribe this recording word for word. Give only the transcript" + (
                            f" (the language is {language})." if language else ".")
                        body = {"contents": [{"role": "user", "parts": [
                            {"text": ask}, {"inlineData": {"mimeType": kind, "data": base64.b64encode(small.read_bytes()).decode()}}]}]}
                        r = self._answer(await http.post(f"{root}/models/{row['remote_id']}:generateContent", json=body,
                                                         headers={"x-goog-api-key": self.app.providers.key("google") or ""}), row)
                        parts = ((r.json().get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
                        text = " ".join(p.get("text", "") for p in parts).strip()
            finally:
                small.unlink(missing_ok=True)
            self._usage(row, float((row.get("settings") or {}).get("per_minute") or 0.006) * length / 60, chat_id, job_id,
                        "transcription")
            result = {"text": text, "segments": [], "seconds": length}
        result.update(model=row["name"], model_id=row["id"], source=row["kind"], took=round(time.monotonic() - started, 1))
        track.at("Save the text")
        track.plan(transcript={"words": len(result["text"].split()), "seconds": result["seconds"], "text": result["text"][:1500]})
        if out_dir:
            folder = Path(out_dir)
            folder.mkdir(parents=True, exist_ok=True)
            stem = f"{slug(audio.stem)[:40]}-{time.strftime('%Y%m%d-%H%M%S')}"
            (folder / f"{stem}.txt").write_text(result["text"] + "\n", encoding="utf-8")
            result["file"] = str(folder / f"{stem}.txt")
            if result["segments"]:
                (folder / f"{stem}.srt").write_text(srt(result["segments"]), encoding="utf-8")
                result["subtitles"] = str(folder / f"{stem}.srt")
        self.db.update("sound_models", row["id"], {"last_used": now()})
        return result

    # ------------------------------------------------------------------ the music engine (acestep.cpp)
    def music_engine(self):
        """The folder with ace-lm and ace-synth: KIMILM_ACE_DIR, a folder the user chose, or the installed one."""
        for source, folder in (("your own (KIMILM_ACE_DIR)", os.environ.get("KIMILM_ACE_DIR")),
                               ("a folder you chose", self.db.setting("music_engine_dir", "")),
                               ("installed", str(self.app.paths.data / "runtimes" / "acestep"))):
            if folder and (Path(folder) / ACE_LM).exists() and (Path(folder) / ACE_SYNTH).exists():
                return {"dir": str(folder), "source": source}
        return None

    def set_music_engine(self, folder):
        folder = str(folder or "").strip()
        if folder and not ((Path(folder) / ACE_LM).exists() and (Path(folder) / ACE_SYNTH).exists()):
            raise ValueError(f"{folder} does not contain {ACE_LM} and {ACE_SYNTH}")
        self.db.set_setting("music_engine_dir", folder)
        self.app.bus.publish("sound_changed")

    def engine_source(self):
        v = json.loads(Path(__file__).with_name("versions.json").read_text(encoding="utf-8"))
        repo = os.environ.get("KIMILM_MUSIC_ENGINE_REPO") or v["music_engine_repo"]
        return {"repo": repo, "tag": v["music_engine_tag"], "commit": v["acestep_commit"], "built_from": v["acestep_repo"],
                "url": f"https://github.com/{repo}/releases/download/{v['music_engine_tag']}/{ACE_ASSET}",
                "asset": ACE_ASSET,
                "release_api": f"https://api.github.com/repos/{repo}/releases/tags/{v['music_engine_tag']}",
                "workflow": f"https://github.com/{repo}/actions/workflows/music-engine.yml"}

    async def _missing_build_reason(self, src):
        """Why the download was not there: no release at all, or a release without a build for this system."""
        not_built = ("The music engine has not been built yet. It is built once by the workflow "
                     f"“Build music engine” in {src['repo']} on GitHub (Actions → Build music engine → "
                     "Run workflow, about 15 minutes); then press Install again. Or choose a folder "
                     "that already holds the programs.")
        api = src.get("release_api")
        if not api:
            return not_built
        try:
            release = await fetch_json(api, headers={"Accept": "application/vnd.github+json"}, timeout=15)
        except Exception:      # no such release (404), offline or rate-limited: the general sentence fits
            return not_built
        names = [a.get("name", "") for a in (release.get("assets") or []) if isinstance(a, dict)]
        system = "Windows" if os.name == "nt" else "Linux" if sys.platform.startswith("linux") else sys.platform
        has = ", ".join(n for n in names if n) or "nothing yet"
        return (f"The music engine release {src['tag']} in {src['repo']} has no build for {system} "
                f"({src.get('asset', ACE_ASSET)}); it holds: {has}. Run the workflow “Build music engine” again "
                "(Actions → Build music engine → Run workflow, about 15 minutes): it builds for Windows and Linux. "
                "Then press Install again. Or choose a folder that already holds the programs.")

    async def install_music_engine(self):
        """Download the programs that KimiLM's own repository built from the pinned acestep.cpp source."""
        if getattr(self, "engine_installing", None):
            return
        src = self.engine_source()
        state = self.engine_installing = self.engine_last = {"state": "downloading", "done": 0, "total": 0, "cancel": False,
                                                             "file": ACE_ASSET}
        publish = lambda **kw: self.app.bus.publish("music_engine", **kw)        # noqa: E731
        target = self.app.paths.data / "runtimes" / "acestep"
        archive = target.with_name(ACE_ASSET)
        try:
            def progress(done, total, rate):
                state.update(done=done, total=total)
                publish(action="progress", done=done, total=total)
            try:
                await fetch(src["url"], archive, state=state, progress=progress)
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code == 404:
                    raise SoundError(await self._missing_build_reason(src)) from exc
                raise
            self.db.set_setting("music_gpu_lost", {})     # another build may do what this one could not
            tmp = target.with_name("acestep.tmp")
            shutil.rmtree(tmp, ignore_errors=True)
            tmp.mkdir(parents=True)
            state.update(state="extracting")
            if archive.suffix == ".zip":
                from .runtime import Runtime
                await asyncio.to_thread(Runtime._extract, archive, tmp)
            else:
                with tarfile.open(archive, "r:*") as tar:
                    tar.extractall(tmp, filter="data")
            archive.unlink(missing_ok=True)
            exe = next(iter(tmp.rglob(ACE_SYNTH)), None)
            if not exe or not (exe.parent / ACE_LM).exists():
                raise SoundError("The download did not contain the music programs (ace-lm, ace-synth)")
            shutil.rmtree(target, ignore_errors=True)
            shutil.move(str(exe.parent), str(target))
            shutil.rmtree(tmp, ignore_errors=True)
            if os.name != "nt":
                for name in (ACE_LM, ACE_SYNTH, ACE_CODEC):
                    if (target / name).exists():
                        (target / name).chmod(0o755)
            self.db.set_setting("music_engine_tag", src["tag"])
            state.update(state="done")
            publish(action="installed")
        except Exception as exc:
            self.app.log(f"music engine: {type(exc).__name__}: {exc}")
            state.update(state="cancelled" if state["cancel"] else "failed", error=str(exc)[:500])
            publish(action="failed", error=str(exc)[:500])
        finally:
            self.engine_installing = None
            self.app.bus.publish("sound_changed")

    def remove_music_engine(self):
        shutil.rmtree(self.app.paths.data / "runtimes" / "acestep", ignore_errors=True)
        self.app.bus.publish("sound_changed")

    def local_music(self):
        """True when music without a named model is made on this computer."""
        row = self.default("music")
        return bool(row and row["kind"] == "local")

    # 2.65.2: what the graphics chip's driver says when it was reset in the middle of the work, or never could do it
    GPU_GAVE_UP = re.compile(r"device ?lost|vk::|vulkan|ggml_vk|cuda error|out of device memory|outofdevicememory|pipeline creation", re.I)

    def _chip(self):
        fake = os.environ.get("KIMILM_TEST_CHIP")             # tests only: "1" or "0"
        if fake:
            return fake == "1"
        known = getattr(self, "_chip_seen", None)
        if not known or time.monotonic() - known[0] > 120:     # (asking a driver can take half a second)
            try:
                from .hardware import gpus
                known = self._chip_seen = (time.monotonic(), bool(gpus()))
            except Exception:
                return False
        return known[1]

    def _lost(self, phase):
        """Did the graphics chip give up on this: "ace-lm" (the plan), "draw" or "decode"? True, "short" (also with short
        parts) or None. Before 2.74.0 drawing and decoding were one, and it was the decoding that failed: a chip that was
        given up then draws again, in short parts, and the processor decodes."""
        lost = self.db.setting("music_gpu_lost", {}) or {}
        return lost[phase] if phase in lost else True if lost.get(Path(ACE_SYNTH).stem) and phase in ("draw", "decode") else None

    def _where(self, phase, model_id, short=False):
        """Where a part of the work runs: "cpu", or "chip" (the programs' own choice: the graphics chip when there is one).
        2.73.0: a chip that gave up on a long piece is tried once more with short parts, and draws nothing when it is the
        slower of the two."""
        chosen, lost = self.db.setting("music_device", "auto"), self._lost(phase)
        if phase == "decode" and lost:
            return "cpu"                                  # also when the chip was chosen: the other way is no music at all
        if chosen != "auto":
            return "cpu" if chosen == "cpu" else "chip"
        if lost and not (short and lost is True and self._chip()):
            return "cpu"
        kept = self.db.setting(tunes.speed_key(model_id), {}) or {}
        cost = {k: kept[k]["step"] * 8 + kept[k]["decode"] for k in ("cpu", "gpu") if (kept.get(k) or {}).get("step") and kept[k].get("decode")}
        return "cpu" if phase == "draw" and len(cost) == 2 and cost["cpu"] < cost["gpu"] else "chip"

    def _place(self, where):
        return CHIP if where == "chip" and self._chip() else PROCESSOR

    def _beside(self, model_id=None):
        """May a piece be made on the processor while another one has the graphics chip? Not when that was measured here and
        did not pay, nor to draw where the processor is known to be more than three times slower."""
        if self.db.setting("music_device", "auto") != "auto":
            return False
        seen = self.db.setting("music_beside", None) or {}
        if seen.get("gain", 9) < tunes.PAYS and time.time() - seen.get("at", 0) < tunes.AGAIN:
            return False
        kept = self.db.setting(tunes.speed_key(model_id), {}) or {} if model_id else {}
        cpu, gpu = (kept.get("cpu") or {}).get("step"), (kept.get("gpu") or {}).get("step")
        return not (cpu and gpu and cpu > 3 * gpu)

    def _gave_up(self, phase, short, track, tail):
        """The graphics chip's driver reset it in the middle of the work: written down, and said."""
        lost = self.db.setting("music_gpu_lost", {}) or {}
        self.app.log(f"music engine: {phase} lost the graphics chip: " + " | ".join(tail[-4:]))
        self.db.set_setting("music_gpu_lost", {**lost, phase: "short" if short else True})
        if track:
            track.note("The graphics chip gave up (its driver reset it). " + (
                "What it had drawn is kept; the processor turns it into sound, and does so from now on." if phase == "decode" else
                "Doing this step again on the processor, which takes longer. From now on it starts there; you can change that in "
                "Audio → Voices & models."))

    async def _program(self, cmd, cwd, status, label, track=None, cpu=False, entry=None, ctl=None, heard=None):
        """One run of a music program to its end; returns (its exit code, its last lines, seconds it worked). It is ended
        when the job is stopped, when it worked longer than the limit the user set (none by default), or when it has done
        nothing for a quarter of an hour: no line, and no use of the processor."""
        import psutil
        ctl = ctl or Control()
        await ctl.wait()
        env = {**os.environ}
        if cpu:
            env["GGML_BACKEND"] = "CPU"                   # acestep.cpp, backend.h: this device and no other
        env.pop("KIMILM_TOKEN", None)
        if os.name != "nt":
            env["LD_LIBRARY_PATH"] = f"{cwd}{os.pathsep}{env.get('LD_LIBRARY_PATH', '')}"
        label += " on the processor" if cpu else ""
        status(f"{label}…")
        if track:
            track.note(("Started on the processor: " if cpu else "Started: ") + " ".join(Path(c).name if i == 0 else c for i, c in enumerate(cmd)))
        proc = await asyncio.create_subprocess_exec(*cmd, cwd=str(cwd), env=env, stdout=asyncio.subprocess.PIPE,
                                                    stderr=asyncio.subprocess.STDOUT,
                                                    creationflags=0x08000000 if os.name == "nt" else 0)
        tail, began, idle = [], time.monotonic(), ctl.paused_for()
        if entry is not None:
            entry["pids"] = [proc.pid]            # what it already uses is not counted twice (sound_pool.py)

        def worked():
            return time.monotonic() - began - (ctl.paused_for() - idle)

        def used():
            try:
                return sum(sum(p.cpu_times()[:2]) for p in [psutil.Process(proc.pid), *psutil.Process(proc.pid).children(recursive=True)])
            except psutil.Error:
                return 0.0

        async def pump():
            buffer, quiet, before = b"", worked(), 0.0
            while True:
                reading = asyncio.ensure_future(proc.stdout.read(512))
                try:
                    while not reading.done():
                        await asyncio.wait({reading}, timeout=30)
                        spent = used()
                        if reading.done() or spent - before > 1 or ctl.paused:
                            quiet, before = worked(), spent
                        elif worked() - quiet > tunes.QUIET_MINUTES * 60:
                            raise SoundError(f"The music engine did nothing for {tunes.QUIET_MINUTES} minutes and was ended. What was "
                                             "finished is kept: press Continue.")
                    chunk = reading.result()
                finally:
                    reading.cancel()
                if not chunk:
                    break
                buffer += chunk
                *lines, buffer = re.split(rb"[\r\n]", buffer)
                for raw in lines:
                    line = raw.decode("utf-8", "replace").strip()
                    if line:
                        tail.append(line)
                        del tail[:-40]
                        if track:
                            track.output(line)
                        said = heard(line, worked()) if heard else None
                        m = re.match(r"\[([\w-]+)\]\s*(Step \d+)?", line)
                        if said or m:
                            getattr(status, "beat", status)(said or f"{label} ({int(worked())} s{', ' + m.group(2).lower() if m.group(2) else ''})")
        limit = float(self.db.setting("music_limit_minutes", 0) or 0)
        try:
            code = await watch(proc, pump(), limit * 60 if limit else float("inf"), ctl)
        except asyncio.TimeoutError:
            raise SoundError(f"The music took longer than the limit of {limit:g} minutes you set and was stopped. What was finished is "
                             "kept: press Continue, or take the limit away in Audio → Voices & models.")
        return code, tail, worked()

    def music_need(self, row, versions=1):
        """The memory the larger of the two programs takes. They run one after the other: the planner, then the renderer
        with its text encoder and decoder."""
        files = {p.name: p.stat().st_size for p in Path(row["path"]).glob("*.gguf")}
        planner = files.get((row.get("settings") or {}).get("lm") or "", 0)
        rest = sum(v for k, v in files.items() if "-lm-" not in k)
        return int(max(planner, rest) * 1.15) + 2**30 + (max(1, versions) - 1) * 400 * 2**20

    async def _music_local(self, row, prompt, seconds, instrumental, lyrics, language, seed, status, track=None, versions=1, places=None,
                           keep=None, quick=False, parts=None, ctl=None, on_part=None):
        """A piece on this computer (tunes.py says how and why). `keep`: the folder of its plan and its finished parts;
        what lies there is not made again. Returns [(file, words, facts)]."""
        engine = self.music_engine()
        if not engine:
            raise SoundError("The music engine is not installed (Audio → Voices & models → Music on this computer).")
        exe, folder, keep = Path(engine["dir"]), Path(row["path"]), Path(keep)
        s, lm, synth = row.get("settings") or {}, Path(ACE_LM).stem, Path(ACE_SYNTH).stem
        state = tunes.read(keep / "state.json") or {}
        if state.get("model") != row["id"]:                   # (another model was chosen since: from the start)
            for old in keep.glob("*"):
                old.unlink() if old.is_file() else shutil.rmtree(old, ignore_errors=True)
            state = {"model": row["id"]}
        request = tunes.read(keep / "request.json")
        if not request:
            request = {"caption": prompt, "lyrics": lyrics.strip() or ("[Instrumental]" if instrumental else ""),
                       "duration": float(max(10, min(600, int(seconds or 30)))), "seed": int(seed) if seed not in (None, "", -1) else random.randint(1, 2**31 - 1),
                       "inference_steps": 4 if quick else int(s.get("steps") or 8), "shift": float(s.get("shift") or 3.0),
                       "lm_model": s.get("lm") or "", "synth_model": s.get("dit") or "", "output_format": "mp3"}
            if quick:                                         # the planner says each thing once instead of weighing it twice
                request["lm_cfg_scale"] = 1.0
            if tunes.tempo(prompt):
                request["bpm"] = tunes.tempo(prompt)
            if language:
                request["vocal_language"] = language
            if versions > 1:                                  # the planner writes them in one pass
                request["lm_batch_size"] = versions
            tunes.write(keep / "request.json", request)
            tunes.write(keep / "state.json", state)
        total, steps = request["duration"], int(request["inference_steps"])
        track, ctl = track or self.app.jobs.track(None), ctl or Control()
        track.stages(["Plan the piece", "Render the sound", "Save"])
        guess = tunes.forecast(self.db, row["id"], total, steps, versions)
        track.plan(music={"model": row["name"], "where": "on this computer", "engine": engine["dir"],
                          "programs": ["ace-lm plans the piece (structure, words, audio codes)", "ace-synth renders the sound"],
                          "expected": f"about {pretty_seconds(guess)} (from how long earlier pieces took here)" if guess else "not known yet: the first piece shows it",
                          "request": request})
        said = False

        async def take(name):
            """Hold this place, with room in memory for the model."""
            nonlocal said
            if places.held == name and said:
                return await places.take(name)
            await places.take(name)
            if not said:
                status("Making room in memory for the music model…")
            said = True
            try:
                await self.app.images._free_memory(self.music_need(row, versions))
            except Exception:
                pass
        kind = lambda where: "gpu" if where == "chip" and self._chip() else "cpu"         # noqa: E731
        # ---- the plan, once
        track.at("Plan the piece")
        planned = [p for p in (keep / f"request{i}.json" for i in range(versions)) if p.exists()]
        if state.get("planned") and planned:
            track.note("The plan of this piece exists already and is used.")
        else:
            for p in planned:
                p.unlink()
            cmd = [str(exe / ACE_LM), "--models", str(folder), "--request", str(keep / "request.json")]
            label, where = "Planning the piece" if versions == 1 else f"Planning {versions} versions", self._where(lm, row["id"])
            if self._place(where) == CHIP and not places.could(CHIP) and places.could(PROCESSOR) and self._beside():
                where = "cpu"                                 # the chip draws another piece: this one is planned meanwhile
            await take(self._place(where))
            code, tail, took = await self._program(cmd, exe, status, label, track, where == "cpu", places.entry, ctl)
            if code != 0 and where == "chip" and self.db.setting("music_device", "auto") == "auto" and self.GPU_GAVE_UP.search(" ".join(tail[-25:])):
                self._gave_up(lm, True, track, tail)
                where = "cpu"
                await take(PROCESSOR)
                code, tail, took = await self._program(cmd, exe, status, label, track, True, places.entry, ctl)
            planned = [p for p in (keep / f"request{i}.json" for i in range(versions)) if p.exists()]
            if code != 0 or not planned:
                raise SoundError(self._music_error(tail, code, "planning"))
            tunes.learn(self.db, row["id"], kind(where), "plan", took, total * versions)
            state["planned"] = True
            tunes.write(keep / "state.json", state)
        plans = [tunes.read(p) or {} for p in planned]
        track.plan(music_plan={k: plans[0][k] for k in ("bpm", "keyscale", "timesignature", "vocal_language", "lyrics") if plans[0].get(k)})
        # ---- the sound, whole or in parts
        track.at("Render the sound")
        parts = parts or self.db.setting("music_parts", "auto")
        codes = [tunes.codes_of(p) for p in plans]
        longest = max(len(c) for c in codes) / tunes.CODES
        can = all(len(c) >= tunes.CODES * 20 for c in codes) and longest > tunes.FIRST * 1.5
        words = (request.get("lyrics") or "").strip() not in ("", "[Instrumental]")

        def decide(short=False):
            where = self._where("draw", row["id"], short)
            cut = can and (parts == "always" or (parts == "auto" and not words and (short or where == "cpu" or not self._chip())))
            return where, cut

        def cuts_of(length, plan, short):
            return tunes.seams(length, float(plan.get("bpm") or 0), tunes.signature_of(plan.get("timesignature")),
                               first=tunes.FIRST, part=tunes.CHIP_PART if short else tunes.PART)
        codec = (exe / ACE_CODEC).exists()                    # (a build of your own may lack it: then the chip has to do both)
        short = bool(can and self._lost("draw") is True and self._where("draw", row["id"], True) == "chip" and self.db.setting("music_device", "auto") == "auto")
        where, cut = decide(short)
        vae = next(iter(sorted(folder.glob("vae*.gguf"))), None)

        share = steps / (steps + 5.5)                         # decoding takes about as long as five or six steps
        usual = ((self.db.setting(tunes.speed_key(row["id"]), {}) or {}).get("gpu") or {}).get("step")

        async def draw(files, size, label, place, where, short, beside=False):
            """Draw these requests and turn them into samples: (did it work, where). Not when the chip wants shorter parts.
            `beside`: on the processor while the chip draws another piece; tunes.Beside when that does not pay."""
            pool, name = self.pool, self._place(where)
            bare = files[0].with_suffix(".vae") if codec and vae and len(files) == 1 else None      # what was drawn, kept
            dump = files[0].with_suffix(".steps")
            began, idle = time.monotonic(), ctl.paused_for()

            def say(part):
                done = place[0] + (place[1] - place[0]) * part
                spent, left = time.monotonic() - began - (ctl.paused_for() - idle), None
                if part - so_far[0] > 0.02 and spent > 5:
                    left = spent / ((part - so_far[0]) * (place[1] - place[0])) * (1 - done)
                text = label + f" · {round(done * 100)}%" + (f" · about {pretty_seconds(left)} left" if left and left > 20 else "")
                if track.id:
                    self.app.jobs.progress(track.id, text, fraction=done)
                return text

            async def decode():
                """The drawing that was kept, as samples, on the processor."""
                nonlocal began, idle
                began, idle, so_far[0] = time.monotonic(), ctl.paused_for(), share
                out = files[0].with_name(files[0].stem + "0.wav")
                code, tail, took = await self._program(
                    [str(exe / ACE_CODEC), "--vae", str(vae), "--decode", "-i", str(bare), "-o", str(out), *tunes.TILES],
                    exe, status, f"{label}: turning it into sound",
                    track, True, places.entry, ctl, lambda line, t: say(share) if line.startswith("[VAE") else None)
                if code != 0 or not out.exists():
                    raise SoundError(self._music_error(tail, code, "turning the drawing into sound"))
                bare.unlink(missing_ok=True)
                tunes.learn(self.db, row["id"], "cpu", "decode", took, size)
                return took

            async def run():
                """ace-synth once. Returns (its code, its last lines, where the time went)."""
                nonlocal began, idle
                began, idle, so_far[0] = time.monotonic(), ctl.paused_for(), 0.0
                marks, mine = {}, []
                cmd = [str(exe / ACE_SYNTH), "--models", str(folder), "--request", *map(str, files), *tunes.TILES]
                if bare:
                    shutil.rmtree(dump, ignore_errors=True)
                    dump.mkdir()
                    cmd += ["--dump", str(dump)]
                leave = bool(bare) and where == "chip" and self._where("decode", row["id"]) == "cpu"

                def heard(line, t):
                    if line.startswith("[DiT]") and "draw" not in marks:
                        marks["draw"] = t
                        pool.drawn_now += 1
                        if pool.drawing_model.get(name) != row["id"]:
                            pool.drawing[name], pool.drawing_model[name] = [], row["id"]
                    if "draw" in marks and "drawn" not in marks and (line.startswith(("[DiT-Generate]", "[VAE")) or "dit_output:" in line):
                        marks["drawn"] = t
                        pool.drawn_now -= 1
                    if bare and "dit_output:" in line and tunes.latent(dump / "dit_output.bin", bare):
                        shutil.rmtree(dump, ignore_errors=True)
                        if leave:
                            raise tunes.Drawn()
                    m = re.match(r"\[DiT\]\s*step (\d+)\s*(?:/|of)\s*(\d+)", line, re.I)
                    if not m:
                        return say(share) if line.startswith("[VAE") else None
                    now_, before = time.monotonic(), marks.get("at")
                    marks["at"] = (now_, ctl.paused_for(), company := pool.company())
                    if before and before[1] == ctl.paused_for():
                        mine.append((before[0], now_, (now_ - before[0]) / size, company or before[2]))
                        seen = pool.drawing.setdefault(name, [])
                        seen.append(mine[-1])
                        del seen[:-60]
                    if bare:                                  # the other numbers of each step are not needed
                        for f in dump.glob("*step*"):
                            f.unlink(missing_ok=True)
                    if beside and pool.drawing.get(CHIP):
                        same = pool.drawing_model.get(CHIP) == row["id"]
                        gain = tunes.together(pool.drawing[CHIP], mine, usual if same else None, None if same else usual)
                        if gain is not None and (same or usual):
                            if "gain" not in marks or len(mine) % 10 == 0:
                                self.db.set_setting("music_beside", {"gain": gain, "at": time.time()})
                            if "gain" not in marks and gain < tunes.PAYS:
                                raise tunes.Beside(gain)
                            if "gain" not in marks:
                                track.note(f"Drawn on the processor while the graphics chip draws another piece: both together do {gain:g} times the work of the chip alone.")
                            marks["gain"] = gain
                    return say(int(m.group(1)) / max(1, int(m.group(2))) * share)
                try:
                    code, tail, took = await self._program(cmd, exe, status, label, track, where == "cpu", places.entry, ctl, heard)
                except tunes.Drawn:
                    code, tail, took = 0, [], None
                finally:
                    if "draw" in marks and "drawn" not in marks:
                        pool.drawn_now -= 1
                    shutil.rmtree(dump, ignore_errors=True)
                marks["took"] = took
                if "drawn" in marks and not any(s[3] for s in mine):          # (what two at once took is no measure of one)
                    tunes.learn(self.db, row["id"], kind(where), "step", marks["drawn"] - marks["draw"], size, steps)
                return code, tail, marks

            so_far = [0.0]
            if bare and bare.exists():
                track.note("This was drawn before and only has to be turned into sound.")
                await decode()
                return True, where
            code, tail, marks = await run()
            auto, chip_gone = self.db.setting("music_device", "auto") == "auto", bool(self.GPU_GAVE_UP.search(" ".join(tail[-25:])))
            if bare and bare.exists() and (code != 0 or marks["took"] is None):
                if code != 0:
                    self._gave_up("decode", False, track, tail) if where == "chip" and chip_gone else \
                        track.note("The drawing is kept; turning it into sound is tried once more by itself.")
                spent = await decode()
                if where == "chip":
                    tunes.learn(self.db, row["id"], kind(where), "decode", spent, size)
                return True, where
            if code != 0 and where == "chip" and auto and chip_gone:
                if can and not words and not short and self._chip() and parts != "never":
                    self._gave_up("draw", False, None, tail)
                    track.note("The graphics chip gave up on the whole piece (its driver reset it). Trying it with parts of half a minute.")
                    return False, where
                self._gave_up("draw", short or not self._chip(), track, tail)
                where = "cpu"
                name = self._place(where)
                await take(name)
                code, tail, marks = await run()
            if code != 0:
                raise SoundError(self._music_error(tail, code, "rendering"))
            if marks.get("took") and marks.get("drawn"):
                tunes.learn(self.db, row["id"], kind(where), "decode", marks["took"] - marks["drawn"], size)
            if bare:
                bare.unlink(missing_ok=True)
            return True, where

        def facts(plan):
            text = plan.get("lyrics") or ""
            return ("" if text.strip() == "[Instrumental]" else text), {k: plan[k] for k in ("bpm", "keyscale", "timesignature", "vocal_language") if plan.get(k)}
        out = []
        if not cut and not state.get("cuts"):
            # the chip has another piece: this one waits, or is drawn in parts beside it
            cut = can and parts != "never" and not words and self._place(where) == CHIP and not places.could(CHIP) and places.could(PROCESSOR) and self._beside(row["id"])
        if not cut and not state.get("cuts"):
            await take(self._place(where))
            whole = lambda p: next(iter(sorted(keep.glob(f"{p.stem}0.mp3")) + sorted(keep.glob(f"{p.stem}0*.wav"))), None)       # noqa: E731
            fine, where = await draw(planned, longest * len(planned), "Rendering the sound" if versions == 1 else f"Rendering {len(planned)} versions together",
                                     (0.0, 1.0), where, False)
            if fine:
                for p in planned:                             # (the processor's decoder writes WAV)
                    if (w := whole(p)) and w.suffix == ".wav":
                        await asyncio.to_thread(lambda w=w: write_audio(w.with_suffix(".mp3"), read_pcm(w, 48000, 2), 48000))
                out = [(whole(p), *facts(plan)) for p, plan in zip(planned, plans) if whole(p)]
                if not out:
                    raise SoundError("The music engine ended without a recording. Its last lines are in the app's log.")
                track.at("Save")
                return out
            short = True
        if not state.get("cuts"):
            state["cuts"] = [cuts_of(len(c) / tunes.CODES, p, short) for c, p in zip(codes, plans)]
            tunes.write(keep / "state.json", state)
        whole, before = sum(c[-1] for c in state["cuts"]), 0.0
        for v, (plan, cuts, mine) in enumerate(zip(plans, state["cuts"], codes)):
            n, pieces = len(cuts) - 1, []
            for i in range(n):
                await ctl.wait()
                a, b = tunes.window(cuts, i, len(mine))
                wav = keep / f"part-{v}-{i}.wav"
                if not wav.is_file():
                    ask = keep / f"ask-{v}-{i}.json"
                    tunes.write(ask, {**plan, "audio_codes": ",".join(mine[a:b]), "duration": (b - a) / tunes.CODES, "output_format": "wav16"})
                    for old in keep.glob(f"{ask.stem}0*"):
                        old.unlink()
                    label = f"Drawing part {i + 1} of {n}" + (f" of version {v + 1}" if versions > 1 else "")
                    # a chip that gave up in this very piece is not asked again
                    where = "cpu" if where == "cpu" else self._where("draw", row["id"], short)
                    size, span = (b - a) / tunes.CODES, ((before + cuts[i]) / whole, (before + cuts[i + 1]) / whole)
                    beside = (self._place(where) == CHIP and places.held != CHIP and not places.could(CHIP)
                              and places.could(PROCESSOR) and self._beside(row["id"]))
                    if beside:
                        await take(PROCESSOR)
                        try:
                            await draw([ask], size, label, span, "cpu", True, beside=True)
                        except tunes.Beside as exc:
                            track.note(f"Two pieces at once did only {exc.args[0]:g} times the work of one on this computer. This one waits for the graphics chip, which is faster for both.")
                            beside = False
                    if not beside:
                        await take(self._place(where))
                        _, where = await draw([ask], size, label, span, where, True)
                    made = next(iter(sorted(keep.glob(f"{ask.stem}0*.wav"))), None)
                    if not made:
                        raise SoundError("The music engine ended without a recording. Its last lines are in the app's log.")
                    made.replace(wav)
                    ask.unlink(missing_ok=True)
                pieces.append((wav, a / tunes.CODES))

                def put(pieces=tuple(pieces), cuts=tuple(cuts), name=f"piece-{v}.mp3" if i == n - 1 else "so-far.mp3"):
                    samples = tunes.join([(read_pcm(f, 48000, 2), t) for f, t in pieces], cuts, 48000)
                    if name == "so-far.mp3":
                        samples = samples[:int(cuts[len(pieces)] * 48000)]
                    return write_audio(keep / name, samples, 48000)
                if i == n - 1 or (on_part and v == 0):
                    done = await asyncio.to_thread(put)
                    if i == n - 1:
                        out.append((done, *facts(plan)))
                    elif on_part:
                        on_part(done, cuts[i + 1], cuts[-1])
            before += cuts[-1]
        track.at("Save")
        return out

    def _music_error(self, tail, code, phase):
        self.app.log(f"music engine ({phase}) exit {code}: " + " | ".join(tail[-10:]))
        text = " ".join(tail[-15:]).lower()
        if "alloc" in text or "out of memory" in text or code in (-9, 137):
            return "This computer ran out of memory for the music model. Close other apps, or ask for a shorter piece."
        last = next((line for line in reversed(tail) if "fatal" in line.lower() or "error" in line.lower()), "")
        return (f"The music engine stopped while {phase} (code {code})" + (f": {last[:300]}" if last else ".")
                + " Its last lines are in the app's log.")

    # ------------------------------------------------------------------ music
    async def music(self, prompt, *, chat_id=None, job_id=None, **how):
        with self.app.meter.making("music", chat_id, job_id) as made:
            return made.of(await self._music(prompt, chat_id=chat_id, job_id=job_id, **how))

    async def _music(self, prompt, *, out_dir, model=None, seconds=None, instrumental=False, lyrics="", chat_id=None, job_id=None,
                     on_status=None, language="", seed=None, versions=1, keep=None, quick=False, parts=None, on_part=None):
        """One piece of music, or several versions of it (`versions`, up to 4, on this computer: planned and rendered
        together with the model loaded once). The answer is the first one; the others are in its "versions"."""
        status, track = self.app.jobs.reporter(on_status, job_id)
        prompt = (prompt or "").strip()
        if not prompt:
            raise SoundError("Describe the music: the style, the instruments, the mood, the tempo")
        row = (self.named(model, "music") if model else None) or self.default("music")
        versions = max(1, min(4, int(versions or 1)))
        if not row or row["role"] != "music" or not row["ready"]:
            raise SoundError("No music model is set up. Open Audio → Voices & models: install the music engine and "
                             "download ACE-Step for this computer, or add an online music model (Google's Lyria).")
        if row["kind"] == "local":
            need = self.music_need(row, versions)
            held, own = self._keep(keep, "music", [prompt, row["id"], seconds, bool(instrumental), lyrics, language, seed, versions, bool(quick)])
            if need > self.pool.free():
                self.pool.drop_idle()
                try:
                    await self.app.images._free_memory(need)
                except Exception:
                    pass
            # 2.74.0: a piece holds the graphics chip or the processor, and another one goes on in the place that is free
            async with self.pool.places(need, status) as places:
                started, ctl = time.monotonic(), self.app.jobs.control(job_id)
                idle = ctl.paused_for()
                try:
                    made = await self._music_local(row, prompt, seconds, instrumental, lyrics, language, seed, status, track, versions, places,
                                                   keep=held, quick=quick, parts=parts, ctl=ctl, on_part=on_part)
                except SoundError:
                    if own and not (tunes.read(held / "state.json") or {}).get("planned"):
                        shutil.rmtree(held, ignore_errors=True)
                    raise
                took = round(max(0.0, time.monotonic() - started - (ctl.paused_for() - idle) - places.waited), 1)
            self.db.update("sound_models", row["id"], {"last_used": now()})
            records, stem = [], f"{slug(prompt)[:40]}-{time.strftime('%Y%m%d-%H%M%S')}"
            for i, (file, words, facts) in enumerate(made):
                dest = Path(out_dir) / f"{stem}{f'-{i + 1}' if len(made) > 1 else ''}{file.suffix}"
                dest.parent.mkdir(parents=True, exist_ok=True)
                while dest.exists():               # two pieces of the same description, finished in the same second
                    dest = dest.with_name(f"{dest.stem}-{new_id('')[-4:]}{dest.suffix}")
                shutil.move(str(file), str(dest))
                params = {"mode": "music", "seconds": seconds_of(dest), "words": words[:2000], **facts,
                          "took": took, **({"version": i + 1} if len(made) > 1 else {}), **({"quick": True} if quick else {})}
                records.append(self._record(dest, prompt, row["name"], params, chat_id, "local"))
            if own:
                shutil.rmtree(held, ignore_errors=True)
            return {**records[0], "versions": records} if len(records) > 1 else records[0]
        conf = self._online_ok(row)
        ask = prompt
        if seconds:
            ask += f"\nLength: about {int(seconds)} seconds."
        if instrumental and not lyrics:
            ask += "\nInstrumental only, no vocals."
        if lyrics:
            ask += "\nLyrics:\n" + lyrics.strip()
        status(f"Asking {row['name']} for the music…")
        started = time.monotonic()
        root = re.sub(r"/openai/?$", "", conf["base"].rstrip("/"))
        async with httpx.AsyncClient(timeout=httpx.Timeout(600, connect=20)) as http:
            r = self._answer(await http.post(f"{root}/interactions", json={"model": row["remote_id"], "input": ask},
                                             headers={"x-goog-api-key": self.app.providers.key("google") or ""}), row)
        audio, words = self._interaction_audio(r.json())
        if not audio:
            raise SoundError(f"{row['name']} answered without music (it may have declined the request)" + (f": {words[:200]}" if words else "."))
        ext = "wav" if audio[:4] == b"RIFF" else "mp3"
        dest = Path(out_dir) / f"{slug(prompt)[:40]}-{time.strftime('%Y%m%d-%H%M%S')}.{ext}"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(audio)
        cost = float((row.get("settings") or {}).get("per_item") or 0.10)
        self._usage(row, cost, chat_id, job_id, "music")
        params = {"mode": "music", "seconds": seconds_of(dest), "cost": cost, "words": words[:2000],
                  "took": round(time.monotonic() - started, 1)}
        return self._record(dest, prompt, row["name"], params, chat_id, "online")

    # ------------------------------------------------------------------ mixing
    async def mix(self, tracks, *, out_dir, name="mix", fmt="mp3", length="first", fade=2.0, chat_id=None, keep=True, job_id=None):
        """Lay recordings over each other: [{"path", "volume" (1 = as it is), "start" (seconds), "from" / "to" (the
        part of the recording to use), "fade_in", "fade_out", "mute"}]. `length` is "first" (as long as the first
        track, e.g. the voice, plus the fade) or "longest". `keep=False` makes a preview that is not put in the library."""
        tracks = [t for t in tracks or [] if not t.get("mute")]
        if not tracks:
            raise SoundError("Give the recordings to mix")
        status, track = self.app.jobs.reporter(None, job_id)
        track.plan(mix={"tracks": [{"file": Path(t["path"]).name, **{k: t[k] for k in ("start", "from", "to", "volume", "fade_in", "fade_out") if t.get(k)}}
                                   for t in tracks], "length": length})
        status(f"Mixing {len(tracks)} recording{'s' if len(tracks) != 1 else ''}…")

        def work():
            import numpy as np
            rate, loaded = 44100, []
            for t in tracks:
                samples = read_pcm(t["path"], rate, 2)
                a, b = int(float(t.get("from") or 0) * rate), int(float(t.get("to") or 0) * rate)
                samples = samples[max(0, a):b if b > a else None] * float(1.0 if t.get("volume") is None else t["volume"])
                for key, ramp in (("fade_in", (0.0, 1.0)), ("fade_out", (1.0, 0.0))):       # a track's own fades
                    n = min(len(samples), int(float(t.get(key) or 0) * rate))
                    if n:
                        curve = np.linspace(*ramp, n, dtype="float32")[:, None]
                        if key == "fade_in":
                            samples[:n] *= curve
                        else:
                            samples[-n:] *= curve
                loaded.append((int(float(t.get("start") or 0) * rate), samples))
            ends = [start + len(s) for start, s in loaded]
            total = min(max(ends), ends[0] + int(fade * rate)) if length == "first" else max(ends)
            out = np.zeros((total, 2), dtype="float32")
            for start, samples in loaded:
                piece = samples[: max(0, total - start)]
                out[start:start + len(piece)] += piece
            n = min(total, int(fade * rate))
            if n and len(loaded) > 1:
                out[-n:] *= np.linspace(1.0, 0.0, n, dtype="float32")[:, None]
            peak = float(np.abs(out).max()) if total else 0.0
            if peak > 0.98:
                out *= 0.98 / peak
            dest = Path(out_dir) / f"{slug(name)[:40]}-{time.strftime('%Y%m%d-%H%M%S')}.{fmt if fmt in ('wav', 'mp3', 'm4a') else 'mp3'}"
            return write_audio(dest, out, rate), round(total / rate, 2)
        dest, seconds = await asyncio.to_thread(work)
        params = {"mode": "mix", "seconds": seconds, "tracks": [Path(t["path"]).name for t in tracks]}
        if not keep:
            return {"id": "", "kind": "audio", "path": str(dest), "name": dest.name, "prompt": name, "model_name": "mix",
                    "source": "local", "params": params}
        return self._record(dest, name, "mix", params, chat_id, "local")

    @staticmethod
    def peaks(path, n=240):
        """The loudness of a recording in `n` steps (for drawing it), and its length."""
        import numpy as np
        samples = np.abs(read_pcm(path, 8000, 1).reshape(-1))
        if not len(samples):
            return {"seconds": 0.0, "peaks": []}
        edges = np.linspace(0, len(samples), min(n, len(samples)) + 1).astype(int)
        peaks = [round(float(samples[a:b].max()) if b > a else 0.0, 3) for a, b in zip(edges[:-1], edges[1:])]
        return {"seconds": round(len(samples) / 8000, 2), "peaks": peaks}

    # ------------------------------------------------------------------ the Sound window
    def status(self):
        can = self.can()
        engine = self.music_engine()
        return {"library": self.library(), "espeak": self.espeak(), "can": can, "models": self.models(),
                "music_engine": {"installed": bool(engine), **(engine or {}), **self.engine_source(),
                                 "installing": getattr(self, "engine_installing", None) and
                                 {k: v for k, v in self.engine_installing.items() if k != "cancel"},
                                 "limit_minutes": self.db.setting("music_limit_minutes", 0), "parts": self.db.setting("music_parts", "auto"),
                                 "speed": {m["id"]: self.db.setting(tunes.speed_key(m["id"]), {}) for m in self.models() if m["role"] == "music"},
                                 "device": self.db.setting("music_device", "auto"), "gpu_lost": next((k for k in ("draw", "decode", Path(ACE_LM).stem) if (self.db.setting("music_gpu_lost", {}) or {}).get(k)), None),
                                 "places": self.pool.size[PROCESSOR] + self._chip(), "beside": self.db.setting("music_beside", None)},
                "catalog": self.catalog(), "voices": self.voices(),
                "defaults": {role: (self.default(role) or {}).get("id") for role in ROLES},
                "default_voice": (self.voice() if can["tts"] and any(v["ready"] for v in self.voices()) else {}).get("id"),
                "online": [{"id": p, "name": s["name"], "ready": self.app.providers.ready(p),
                            "roles": [r for r in ("tts", "stt", "music") if r in s]} for p, s in ONLINE.items()],
                "jobs": self.work.list(8), "pool": self.pool.view(), "languages": LANGUAGES,
                "text_model": bool(self.app.router.pick("worker")[0]),
                "claude": "Claude does not speak, listen or make music through its interface. A chat that runs on "
                          "Claude can still use the sound tools: they work with the models chosen here.",
                "note": "" if self.espeak() else
                        "Kokoro reads English and Chinese; Supertonic 3 reads 31 languages. Piper voices (Swahili, French and "
                        "more) and Kitten need an earlier version of the speech library: the current one left out their "
                        "pronunciation component because of its licence. Online voices read many languages."}

    def audio_library(self, limit=80, chat_id=None):
        sql, args = "SELECT * FROM media WHERE kind='audio'", []
        if chat_id:
            sql += " AND chat_id=?"
            args.append(chat_id)
        rows = self.db.all(sql + " ORDER BY created DESC LIMIT ?", [*args, limit])
        return [{**r, "name": Path(r["path"]).name, "exists": Path(r["path"]).exists()} for r in rows]

    def music_time(self, model=None, seconds=30, versions=1, quick=False):
        row = (self.get(model) if model else None) or self.default("music")
        if not row or row["kind"] != "local":
            return {"seconds": None, "first": None}
        seconds, versions = max(10, min(600, float(seconds or 30))), max(1, min(4, int(versions or 1)))
        steps = 4 if quick else int((row.get("settings") or {}).get("steps") or 8)
        cut = self.db.setting("music_parts", "auto") != "never" and seconds > tunes.FIRST * 1.5
        return {"seconds": tunes.forecast(self.db, row["id"], seconds, steps, versions),
                "first": tunes.forecast(self.db, row["id"], seconds, steps, versions, first=tunes.FIRST + tunes.MARGIN) if cut else None}

    # ------------------------------------------------------------------ a few words in each voice (2.73.0)
    HELLO = {"Chinese": "你好，我是{name}。很高兴和你聊天。"}

    async def preview(self, voice_id):
        """A short recording of a voice, and what the mouth does in it: {"path", "text", "seconds", "rows", "face"}. The usual
        voices' recordings ship with KimiLM and cost nothing; another voice says it once and it is kept."""
        v = next((x for x in self.voices() if x["id"] == voice_id), None)
        if not v:
            raise KeyError(voice_id)
        folder = self.app.paths.data / "sound" / "samples"
        stem = re.sub(r"[^a-z0-9]+", "-", voice_id.lower()).strip("-")
        if v["kind"] == "recording":                      # taken again after the voice was changed
            stem += f"-{int(Path(self.db.get('voices', voice_id.removeprefix('voice:'))['ref_audio']).stat().st_mtime)}"
        path, facts = folder / f"{stem}.mp3", folder / f"{stem}.json"
        shipped = Path(__file__).with_name("previews")
        if not (path.is_file() and facts.is_file()):
            folder.mkdir(parents=True, exist_ok=True)
            if (shipped / path.name).is_file():
                shutil.copyfile(shipped / path.name, path)
                text = self.hello(v)
            else:
                if not v["ready"]:
                    raise SoundError(f"{v['name']} cannot speak yet: get {v['model_name']} first")
                text, tmp = self.hello(v), folder / f"{new_id('p_')}.wav"
                try:
                    await self._say_to(v, text, tmp)
                    path = await asyncio.to_thread(lambda: write_audio(path, read_pcm(tmp, 24000, 1), 24000))
                finally:
                    tmp.unlink(missing_ok=True)

            def mouth():
                from .lips import shapes
                samples = read_pcm(path, 24000, 1).reshape(-1)
                try:
                    rows = shapes(samples, self.app.faces.sounds(text))
                except Exception:                          # noqa: BLE001 — a face that only smiles is still a preview
                    rows = []
                return {"text": text, "seconds": round(len(samples) / 24000, 2), "path": str(path), "rows": [[round(float(t), 3), s, float(w)] for t, s, w in rows]}
            tunes.write(facts, await asyncio.to_thread(mouth))
        return {**tunes.read(facts), "voice": voice_id, "name": v["name"], "face": self.app.faces.of(v)}

    def hello(self, v):
        name = re.sub(r"\s*\(.*\)", "", v["name"])
        if re.search(r"\d", name):                         # "Supertonic 2 M5" is not a name one says
            return "Hi there. This is how I sound when we talk."
        return self.HELLO.get(v["language"], "Hi, I'm {name}. This is how I sound when we talk.").format(name=name)

    async def _say_to(self, v, text, dest):
        """One text in one voice, into a file; nothing goes into the library."""
        m = self.get(v["model"])
        if v["kind"] == "online":
            self._online_ok(m)
            await self._say_online(m, [{"text": text, "speaker": "", "speaker_id": v["id"].split(":", 1)[1], "_voice": v}], dest)
            self._usage(m, float((m.get("settings") or {}).get("per_minute") or 0.015) * seconds_of(dest) / 60, None, None, "speech")
            return
        seg = {"model": m["id"], "text": text, "lang": "en", "english": v["language"] != "Chinese", "speaker": "", "speed": 1.0}
        if v["kind"] == "recording":
            row = self.db.get("voices", v["id"].removeprefix("voice:"))
            seg.update(ref_audio=row["ref_audio"], ref_text=row.get("ref_text") or "")
        else:
            entry = next(c for c in CATALOG if c["key"] == m["id"])
            seg["sid"] = next(x["sid"] for x in entry["voices"] if x["speaker"] == v["id"].split(":", 1)[1])
        await self._worker({"kind": "speak", "out": str(dest), "models": {m["id"]: {"family": m["family"], "dir": m["path"]}}, "segments": [seg]},
                           self.app.jobs.reporter(None, None)[0], self.app.jobs.track(None))

    def start_job(self, kind, data, job=None):
        """A request from the Audio window: runs in the background, reports through event `sound_job`. 2.73.0: with `job`, one
        that was stopped, cut off or failed goes on: what it finished lies in its folder and is not made again."""
        if job is None:
            title = (("Podcast: " + ", ".join(Path(str(s)).name for s in data.get("sources") or ["a text"])) if kind == "podcast"
                     else str(data.get("text") or data.get("prompt") or Path(str(data.get("audio") or "")).name))[:120]
            # "what" repeats the kind: an event's own field `kind` is the event's name, so `kind` is lost on the way
            job = self.work.new(kind, title, {**data, "kind": kind}, kind=kind, result=None)
        else:
            kind, data = job["what"], job["request"]
            job.update(state="running", text="Continuing…", error=None)
        works, out = self.work, self.app.paths.data / "sound"
        keep = works.folder(job["id"], make=False)

        def status(text):
            works.tell(job, text)

        def part(path, seconds, of):
            works.save(job, so_far={"path": str(path), "seconds": seconds, "of": of, "at": time.time()})

        async def run(jid):
            works.bind(job, jid)
            works.save(job, job_id=jid)
            if kind != "mix":
                keep.mkdir(parents=True, exist_ok=True)
            try:
                if kind == "speak":
                    job["result"] = await self.speak(data.get("lines") or str(data.get("text") or ""), out_dir=out,
                                                     voice=data.get("voice"), voices=data.get("voices"),
                                                     model=data.get("model"), language=data.get("language") or "",
                                                     speed=data.get("speed") or 1.0, fmt=data.get("format") or "mp3",
                                                     name=data.get("name"), on_status=status, job_id=jid, keep=keep)
                elif kind == "transcribe":
                    job["result"] = await self.transcribe(data.get("audio"), model=data.get("model"),
                                                          language=data.get("language") or "", out_dir=out / "transcripts",
                                                          on_status=status, job_id=jid, keep=keep)
                elif kind == "music":
                    job["result"] = await self.music(data.get("prompt"), out_dir=out, model=data.get("model"),
                                                     seconds=data.get("seconds"), instrumental=bool(data.get("instrumental")),
                                                     versions=data.get("versions") or 1, quick=bool(data.get("quick")),
                                                     lyrics=data.get("lyrics") or "", language=data.get("language") or "", seed=data.get("seed"),
                                                     on_status=status, job_id=jid, keep=keep, on_part=part)
                elif kind == "podcast":
                    from . import podcast
                    job["result"] = await podcast.make(self.app, sources=data.get("sources") or [], text=data.get("text") or "",
                                                       minutes=data.get("minutes") or 5, style=data.get("style") or "conversation",
                                                       hosts=data.get("hosts"), voices=data.get("voices"),
                                                       focus=data.get("focus") or "", model=data.get("model"),
                                                       speech_model=data.get("speech_model"), music_model=data.get("music_model"),
                                                       music=bool(data.get("music")), out_dir=out, on_status=status, job_id=jid, keep=keep)
                elif kind == "mix":
                    preview = bool(data.get("preview"))                      # heard once, not kept in the library
                    if preview:
                        for old in (self.app.paths.data / "sound" / "previews").glob("*"):
                            old.unlink(missing_ok=True)
                    job["result"] = await self.mix(data.get("tracks") or [], name=data.get("name") or "mix",
                                                   out_dir=out / "previews" if preview else out,
                                                   fmt="wav" if preview else data.get("format") or "mp3",
                                                   length=data.get("length") or "first", keep=not preview, job_id=jid,
                                                   fade=float(2.0 if data.get("fade") is None else data["fade"]))
                else:
                    raise SoundError(f"Unknown kind of sound job: {kind}")
                job.pop("so_far", None)
                works.ended(job, "done", text="Done")
            except asyncio.CancelledError:
                works.ended(job, "stopped", text=self.app.jobs.why(jid) or "Stopped. What was finished is kept.")
                raise
            except Exception as exc:
                works.ended(job, "failed", text="", error=str(exc)[:500])
                raise
            r = job["result"] or {}
            return {"media": r.get("versions") or [r]} if r.get("path") else {"text": r.get("text", ""), "files": [r.get(k) for k in ("file", "subtitles") if r.get(k)]}
        # a task of its own, so that Activity lists it and its trail can be read (2.14.0)
        names = {"speak": "Speak", "transcribe": "Transcribe", "music": "Music", "mix": "Mix", "podcast": "Podcast"}
        title = job["title"] if kind == "podcast" else f"{names.get(kind, kind)}: {job['title']}"
        row = self.app.jobs.create("sound", title, lambda r: run(r["id"]), payload={"what": kind, "work": job["id"]})
        job["job_id"] = row["id"]
        return works.view(job)

    def continue_job(self, job_id):
        job = self.work.get(job_id)
        if job["state"] not in OPEN:
            raise ValueError("Only a request that was stopped, cut off or failed can be continued")
        return self.start_job(None, None, job)

    def stop_job(self, job_id):
        self.work.stop(job_id)

    def forget(self, media_id, delete_file=False):
        row = self.db.get("media", media_id)
        if not row:
            raise KeyError(media_id)
        if delete_file:
            Path(row["path"]).unlink(missing_ok=True)
        self.db.delete("media", media_id)
        self.app.bus.publish("sound_changed")
