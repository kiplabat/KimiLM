"""Stand-in for acestep.cpp's two programs in the tests: `fake_ace.py lm …` is ace-lm, `fake_ace.py synth …` is
ace-synth. They take exactly the options of the real programs (read from their source at the pinned commit), find
their models by file name in --models the way the real registry does, write the numbered files the real ones
write (request.json → request0.json → request00.mp3) and report on stderr in the same form.

2.73.0: a caption with "long piece" is planned in full (five codes a second) and drawn as long as its codes are; the file
`stumble` in the models' folder makes the drawing of a second part fail; every drawing is one line of `drawn.log` there.

2.74.0: `fake_ace.py codec …` is neural-codec; --dump writes the drawing the way the real program does (debug.h). "weak
decoder" in the caption: the graphics chip draws and dies when it decodes. `pace.json` in the models' folder gives the
seconds of a step on the chip and on the processor, and how many times longer they are while another piece is drawn.

A caption containing "explode" fails in the planner; one containing "silent" fails in the renderer."""
import json
import math
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

OPTIONS = {"lm": {"--models": 1, "--request": 1, "--max-seq": 1, "--no-fsm": 0, "--no-fa": 0, "--no-batch-cfg": 0, "--clamp-fp16": 0},
           "synth": {"--models": 1, "--request": 1, "--adapters": 1, "--src-audio": 1, "--ref-audio": 1, "--vae-chunk": 1,
                     "--vae-overlap": 1, "--dump": 1, "--no-fa": 0, "--no-batch-cfg": 0, "--clamp-fp16": 0}}


def fatal(tag, text):
    sys.stderr.write(f"[{tag}] FATAL: {text}\n")
    sys.exit(1)


def alive(pid):
    try:
        os.kill(int(pid), 0)
        return True
    except OSError:
        return False


def codec(args):
    assert "--decode" in args
    args = [a for a in args if a != "--decode"]
    got = dict(zip(args[::2], args[1::2]))
    assert set(got) == {"--vae", "-i", "-o", "--vae-chunk", "--vae-overlap"} and Path(got["--vae"]).is_file(), got
    import numpy as np
    from kimilm.sound import write_audio
    data = np.fromfile(got["-i"], "<f4")
    assert len(data) % 64 == 0 and len(data)
    sys.stderr.write("[VAE] Backend: CPU\n")
    t = np.arange(len(data) // 64 * 1920) / 48000
    tone = (0.3 * np.sin(2 * math.pi * 220 * t)).astype("float32")
    write_audio(got["-o"], np.stack([tone, tone], axis=1), 48000)
    with open(Path(got["--vae"]).parent / "decoded.log", "a") as f:
        f.write(json.dumps({"drawing": Path(got["-i"]).name, "cpu": os.environ.get("GGML_BACKEND") == "CPU"}) + "\n")
    return 0


def main(argv):
    if argv[0] == "codec":
        return codec(argv[1:])
    tool, args, got, i = argv[0], argv[1:], {}, 0
    tag = "Ace-LM" if tool == "lm" else "Ace-Synth"
    while i < len(args):
        if args[i] not in OPTIONS[tool]:
            sys.stderr.write(f"[CLI] ERROR: unknown option {args[i]}\n")
            return 1
        n = OPTIONS[tool][args[i]]
        if tool == "synth" and args[i] == "--request":           # one or several, rendered in one pass
            many = []
            while i + 1 < len(args) and not args[i + 1].startswith("-"):
                many.append(args[i + 1])
                i += 1
            got["--request"], got["more"] = many[0], many[1:]
            i += 1
            continue
        got[args[i]] = args[i + 1] if n else True
        i += 1 + n
    for need in ("--models", "--request"):
        if need not in got:
            sys.stderr.write(f"[CLI] ERROR: {need} required\n")
            return 1
    models = Path(got["--models"])
    if not models.is_dir():
        fatal(tag, f"cannot scan --models {models}")
    if "tired graphics" in Path(got["--request"]).read_text() and tool == "synth" and os.environ.get("GGML_BACKEND") != "CPU":
        sys.stderr.write("[DiT] step 3/8\nterminate called after throwing an instance of 'vk::DeviceLostError'\n  what():  vk::Device::waitForFences: ErrorDeviceLost\n")
        sys.stderr.flush()
        os._exit(134)
    names = sorted(p.name for p in models.glob("*.gguf"))
    path = Path(got["--request"])
    try:
        req = json.loads(path.read_text())
    except Exception:
        fatal(tag, f"failed to parse {path}")
    base = str(path)[: -len(".json")]
    if tool == "lm":
        lms = [n for n in names if "-lm-" in n]
        if not lms:
            fatal(tag, f"no LM models found under {models}")
        if req.get("lm_model") and req["lm_model"] not in lms:
            fatal(tag, f"lm_model '{req['lm_model']}' not found in registry")
        if "explode" in req.get("caption", ""):
            fatal(tag, "the planner could not continue")
        for step in (1, 2, 3):
            sys.stderr.write(f"[LM-Phase2] Step {step}, 1 active, {step * 5} total codes, 21.5 tok/s\n")
        out = {**req, "bpm": req.get("bpm") or 96, "keyscale": req.get("keyscale") or "A minor", "timesignature": "4",
               "vocal_language": req.get("vocal_language") or "en", "audio_codes": ",".join(str(k % 640) for k in range(int(5 * req["duration"]))) if "long piece" in req.get("caption", "") else "12,7,33,4",
               "lyrics": req.get("lyrics") or "[Verse]\nA song the stand-in wrote\n[Chorus]\nLa la la"}
        if "take your time" in req.get("caption", ""):
            time.sleep(1.5)
        for k in range(int(req.get("lm_batch_size") or 1)):
            Path(base + f"{k}.json").write_text(json.dumps({**out, "bpm": out["bpm"] + k}))
        return 0
    if not req.get("caption"):
        fatal(tag, f"caption is empty in {path}")
    if not any(n.startswith("acestep-v15") for n in names) or not any(n.startswith("vae") for n in names) \
            or not any("Embedding" in n for n in names):
        fatal(tag, "registry needs DiT, text-encoder and VAE models")
    if req.get("synth_model") and req["synth_model"] not in names:
        fatal(tag, f"synth_model '{req['synth_model']}' not found in registry")
    if not req.get("audio_codes"):
        fatal(tag, "no audio codes in the request (run ace-lm first)")
    if "silent" in req["caption"]:
        sys.stderr.write("[Ace-Synth] ERROR: batch run failed\n")
        return 1
    with open(models / "drawn.log", "a") as f:
        f.write(json.dumps({"request": path.name, "codes": len(req["audio_codes"].split(",")), "first": req["audio_codes"].split(",")[0], "steps": req.get("inference_steps"),
                            "cpu": os.environ.get("GGML_BACKEND") == "CPU", "options": [a for a in args if a.startswith("--vae")]}) + "\n")
    if (models / "stumble").exists() and "-1.json" in path.name:
        sys.stderr.write("[Ace-Synth] ERROR: batch run failed\n")
        return 1
    fmt = req.get("output_format", "mp3")
    if fmt not in ("mp3", "wav16", "wav24", "wav32"):
        fatal(tag, f"invalid output_format '{fmt}' (use: mp3, wav16, wav24, wav32)")
    import numpy as np
    from kimilm.sound import write_audio
    seconds = float(req.get("duration") or 120)
    many = len(req["audio_codes"].split(",")) / 5
    t = np.arange(int(48000 * (many if many > 20 else min(seconds, 20)))) / 48000
    tone = (0.3 * np.sin(2 * math.pi * 220 * t)).astype("float32")
    cpu = os.environ.get("GGML_BACKEND") == "CPU"
    pace = json.loads((models / "pace.json").read_text()) if (models / "pace.json").exists() else None
    mark = models / f"busy-{os.getpid()}"
    mark.touch()
    try:
        sys.stderr.write("[DiT] Graph: 1937 nodes\n")
        for step in range(1, int(req.get("inference_steps") or 8) + 1):
            time.sleep(pace["cpu" if cpu else "chip"] * (pace["crowded"] if sum(alive(p.name[5:]) for p in models.glob("busy-*")) > 1 else 1) if pace else 0.02)
            if "--dump" in got:
                (Path(got["--dump"]) / f"dit_step{step - 1}_vt.bin").write_bytes(b"0" * 99)
            sys.stderr.write(f"[DiT] Step {step}/{req.get('inference_steps') or 8} t=0.5\n")
            sys.stderr.flush()
    finally:
        mark.unlink()
    sys.stderr.write("[DiT-Generate] Total: 1.0 ms (1.0 ms/sample)\n")
    if "--dump" in got:
        frames = len(tone) // 1920
        (Path(got["--dump"]) / "dit_output.bin").write_bytes(np.array([2, frames, 64], "<i4").tobytes() + np.zeros(frames * 64, "<f4").tobytes())
        sys.stderr.write(f"[Debug] dit_output: [{frames}, 64] first4: 0.0 0.0 0.0 0.0\n")
        sys.stderr.flush()
    time.sleep(0.5 if "weak decoder" in req["caption"] and not cpu else 0.05)
    if "weak decoder" in req["caption"] and not cpu:
        sys.stderr.write("[VAE] Backend: Vulkan0\nterminate called after throwing an instance of 'vk::DeviceLostError'\n  what():  vk::Queue::submit: ErrorDeviceLost\n")
        sys.stderr.flush()
        os._exit(134)
    for one in [str(path), *got.get("more", [])]:
        write_audio(one[: -len(".json")] + "0" + (".mp3" if fmt == "mp3" else ".wav"), np.stack([tone, tone], axis=1), 48000)
    sys.stderr.write("[VAE] Tiled decode: 2 tiles (chunk=256, overlap=16, stride=224)\n")
    sys.stderr.write("[Ace-Synth] All done\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
