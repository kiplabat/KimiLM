"""Audio work side by side, on shared models, with the model you choose (2.71.0)."""
import asyncio
import json
import os
import time
import types
from pathlib import Path

import pytest

from kimilm.sound import CATALOG, LANGUAGES, language_of
from kimilm.sound_pool import AGING, Pool
from test_engine import engine, model_folder, music_folder, wait_sound  # noqa: F401

GB = 2**30


def pool(free=8 * GB, **settings):
    p = Pool(types.SimpleNamespace(db=types.SimpleNamespace(setting=lambda k, d=None: settings.get(k, d)),
                                   runtime=types.SimpleNamespace(_free_bytes=lambda: free)))
    return p


def test_jobs_start_when_there_is_room_for_them():
    async def go():
        p, log = pool(sound_parallel=3), []

        async def job(name, need, seconds=0.1, **kw):
            async with p.room(need, lambda t: log.append(f"{name}: {t}"), **kw):
                log.append(f"+{name}")
                await asyncio.sleep(seconds)
            log.append(f"-{name}")
        await asyncio.gather(job("a", 3 * GB), job("b", 3 * GB), job("big", 6 * GB), job("small", GB // 2))
        assert log.index("+b") < log.index("-a") and log.index("+small") < log.index("-a")       # a, b and small together
        assert log.index("+big") > max(log.index("-a"), log.index("-b")) and any("memory this one needs" in x for x in log)
        log.clear()                                           # one graphics chip: one piece at a time, whatever is free
        await asyncio.gather(job("x", GB, alone="chip"), job("y", GB, alone="chip"), job("z", GB))
        assert log.index("+y") > log.index("-x") and log.index("+z") < log.index("-x")
        log.clear()                                           # the first job always starts, also when memory seems short
        await job("huge", 50 * GB)
        assert log == ["+huge", "-huge"]
        await asyncio.gather(job("k1", 5 * GB, key="m"), job("k2", 5 * GB, key="m"))             # the same model: no second load
        assert log.index("+k2") < log.index("-k1")
        assert not p.running and not p.queue
    asyncio.run(go())


def test_a_large_job_is_not_passed_for_ever():
    p = pool()
    big = {"need": 7 * GB, "key": None, "alone": None, "since": time.monotonic() - AGING - 1, "pids": []}
    small = {"need": GB, "key": None, "alone": None, "since": time.monotonic(), "pids": []}
    p.running[1] = {"need": 4 * GB, "key": None, "alone": None, "since": 0, "pids": []}
    p.queue = [big, small]
    assert not p.may_start(big) and not p.may_start(small)
    big["since"] = time.monotonic()
    assert p.may_start(small)


def test_the_language_of_a_text():
    know = list(LANGUAGES)
    for text, code in (("The train is late today, and nobody knows why.", "en"), ("El tren llega tarde y nadie sabe por qué, con el frío que hace.", "es"),
                       ("Der Zug ist heute zu spät und nicht der erste.", "de"), ("今日は電車が遅れています。", "ja"), ("기차가 오늘 늦습니다.", "ko"), ("Поезд сегодня опаздывает.", "ru"),
                       ("Потяг сьогодні запізнюється, і ніхто не знає чому.", "uk"), ("القطار متأخر اليوم", "ar"), ("Kimi", "en")):
        assert language_of(text, know) == code, text
    assert language_of("El tren llega tarde", know, "pt") == "pt" and language_of("Der Zug ist zu spät und nicht da", ["en", "fr"]) == "en"


def test_the_catalogue_is_sound():
    keys = [c["key"] for c in CATALOG]
    assert len(keys) == len(set(keys)) and sum(c["role"] == "stt" for c in CATALOG) >= 14 and sum(c["role"] == "music" for c in CATALOG) == 6
    for c in CATALOG:
        assert c["about"] and c["licence"] and c["mb"] > 0 and (c.get("hf") or c["url"].startswith("https://")), c["key"]
    from kimilm.images import pick_file
    names = [f"acestep-v15-{r}-{q}.gguf" for r in ("turbo", "sft", "xl-turbo", "xl-sft", "turbo-shift1") for q in ("Q4_K_M", "Q5_K_M", "Q8_0")] + ["acestep-5Hz-lm-4B-Q5_K_M.gguf", "acestep-5Hz-lm-1.7B-Q8_0.gguf", "acestep-5Hz-lm-0.6B-Q8_0.gguf"]
    chosen = {c["key"]: [pick_file({p["sources"][0]["repo"]: [{"path": n, "size": 1} for n in names]}, p)[1]["path"] for p in c["hf"][:2]] for c in CATALOG if c.get("hf")}
    assert chosen["ace-step-xl-fine"] == ["acestep-5Hz-lm-4B-Q5_K_M.gguf", "acestep-v15-xl-sft-Q5_K_M.gguf"]
    assert chosen["ace-step-fine"][1] == "acestep-v15-sft-Q8_0.gguf" and chosen["ace-step-light"][1] == "acestep-v15-turbo-Q4_K_M.gguf"


# ------------------------------------------------------------------------------------------- with the engine
@pytest.fixture(scope="module")
def ready(engine):  # noqa: F811
    c, tmp = engine["client"], engine["tmp"]
    for key, name in (("kokoro-v1", "kokoro"), ("supertonic-3", "supertonic"), ("whisper-base", "whisper"), ("parakeet-v3", "parakeet")):
        assert c.post("/api/sound/models", json={"key": key, "path": model_folder(tmp, name)}).status_code == 200, key
    (tmp / "data" / "models" / "sound").mkdir(parents=True, exist_ok=True)
    (tmp / "data" / "models" / "sound" / "silero_vad.onnx").write_bytes(b"\0" * 64)
    c.put("/api/sound/settings", json={"parallel": 4})
    return engine


def asked(tmp):
    return [json.loads(x) for x in (tmp / "sound-jobs.log").read_text().splitlines()]


def start(c, **job):
    r = c.post("/api/sound/jobs", json=job)
    assert r.status_code == 200, r.text
    return r.json()


def test_several_requests_share_one_loaded_model(ready):
    c, tmp = ready["client"], ready["tmp"]
    slow = start(c, kind="speak", text="take your time with this one")
    quick = [start(c, kind="speak", text=f"short number {n}") for n in "ab"]
    for q in quick:
        assert wait_sound(c, q)["state"] == "done"
    state = c.get("/api/sound").json()
    assert next(j for j in state["jobs"] if j["id"] == slow["id"])["state"] == "running"       # they did not wait for it
    assert state["pool"]["loaded"] and state["pool"]["most"] == 4
    assert wait_sound(c, slow)["state"] == "done"
    assert len({j["pid"] for j in asked(tmp)[-3:]}) == 1                                       # one process, one model
    again = start(c, kind="speak", text="take your time, or be stopped")                       # stopping one leaves the other
    other = start(c, kind="speak", text="this one goes on")
    c.delete(f"/api/sound/jobs/{again['id']}")
    assert wait_sound(c, other)["state"] == "done" and wait_sound(c, again)["state"] == "stopped"


def test_a_shared_process_that_dies_does_not_take_the_work_with_it(ready):
    c, tmp = ready["client"], ready["tmp"]
    beside = start(c, kind="speak", text="take your time beside a crash")
    crash = start(c, kind="speak", text="pull the plug")                                       # ends the process under both
    assert wait_sound(c, beside)["state"] == "done" and wait_sound(c, crash)["state"] == "done"
    assert len({j["pid"] for j in asked(tmp)[-2:]}) == 2                                       # each in a process of its own


def test_every_request_can_name_its_model(ready):
    c, tmp = ready["client"], ready["tmp"]
    done = wait_sound(c, start(c, kind="speak", text="Hola, el tren llega tarde y no sé por qué.", model="supertonic-3"))
    job = asked(tmp)[-1]
    assert done["state"] == "done" and list(job["models"].values())[0]["family"] == "supertonic" and job["segments"][0]["lang"] == "es"
    rec = done["result"]["path"]
    for model, family in (("parakeet-v3", "parakeet"), ("whisper base", "whisper"), (None, "whisper")):
        assert wait_sound(c, start(c, kind="transcribe", audio=rec, model=model))["state"] == "done"
        assert asked(tmp)[-1]["model"]["family"] == family
    wrong = wait_sound(c, start(c, kind="transcribe", audio=rec, model="Beethoven"))
    assert wrong["state"] == "failed" and "Parakeet v3" in wrong["error"]
    missing = wait_sound(c, start(c, kind="transcribe", audio=rec, model="whisper-tiny"))
    assert missing["state"] == "failed"


@pytest.mark.skipif(os.name == "nt", reason="a script cannot stand in for ace-lm.exe on Windows")
def test_music_side_by_side_and_versions_of_one_piece(ready):
    c, tmp = ready["client"], ready["tmp"]
    assert c.post("/api/sound/models", json={"key": "ace-step-light", "path": music_folder(tmp)}).status_code == 200
    c.post("/api/sound/music-engine", json={"folder": str(ready["ace"])})
    c.post("/api/sound/music-engine", json={"device": "cpu"})
    began = time.monotonic()
    two = [start(c, kind="music", prompt=f"take your time, tune {n}", seconds=10) for n in "ab"]
    speech = start(c, kind="speak", text="and somebody speaks meanwhile")
    assert wait_sound(c, speech)["state"] == "done" and time.monotonic() - began < 1.5
    paths = {wait_sound(c, t)["result"]["path"] for t in two}
    assert len(paths) == 2
    many = wait_sound(c, start(c, kind="music", prompt="a march", seconds=10, versions=3))["result"]
    assert len(many["versions"]) == 3 and len({v["path"] for v in many["versions"]}) == 3 and all(Path(v["path"]).is_file() for v in many["versions"])
    assert [v["params"]["bpm"] for v in many["versions"]] == [96, 97, 98]


def test_a_chat_keeps_its_choice_of_audio_models(ready):
    from kimilm.app_state import clean_limits
    from kimilm.tools.sound import _chosen
    assert clean_limits({"sound": {"tts": "supertonic-3", "clone": "x", "stt": ""}, "max_steps": 3}) == {"max_steps": 3, "sound": {"tts": "supertonic-3"}}
    chats = {"lead": {"id": "lead", "settings": {"sound": {"stt": "parakeet-v3"}}}, "agent": {"id": "agent", "parent_chat_id": "lead", "settings": {}}}
    ctx = types.SimpleNamespace(chat=chats["agent"], app=types.SimpleNamespace(db=types.SimpleNamespace(get=lambda t, i: chats.get(i)),
                                sound=types.SimpleNamespace(get=lambda i: {"id": i, "ready": i == "parakeet-v3"})))
    assert _chosen(ctx, "stt") == "parakeet-v3" and _chosen(ctx, "stt", "whisper") == "whisper" and _chosen(ctx, "tts") is None
    c = ready["client"]
    chat = c.post("/api/chats", json={"harness": "agent"}).json()["id"]
    c.put(f"/api/chats/{chat}", json={"settings": {"sound": {"stt": "parakeet-v3"}}})
    assert c.get(f"/api/chats/{chat}").json()["settings"]["sound"] == {"stt": "parakeet-v3"}
