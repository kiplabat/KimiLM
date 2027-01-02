"""Two pieces of music at once, and a drawing that outlives its decoder (2.74.0)."""
import asyncio
import json
import os
import time
import types
from pathlib import Path

import pytest

from kimilm import sound_pool, tunes
from kimilm.sound_pool import AGING, CHIP, PROCESSOR, Pool
from test_engine import engine, music_folder, wait_job, wait_sound  # noqa: F401

GB = 2**30


def pool(free=40 * GB, **settings):
    return Pool(types.SimpleNamespace(db=types.SimpleNamespace(setting=lambda k, d=None: settings.get(k, d)),
                                      runtime=types.SimpleNamespace(_free_bytes=lambda: free)))


def test_how_many_places_a_processor_has(monkeypatch):
    for cpu, n in (("6x12", 1), ("2x2", 2), ("8x8", 2), ("14x20", 1), ("1x1", 1), ("16x32", 1)):
        monkeypatch.setenv("KIMILM_TEST_CPU", cpu)
        assert sound_pool.places_of_processor() == n, cpu


def test_the_older_piece_chooses_first_and_nobody_else_waits_for_it():
    async def go():
        p, log = pool(sound_parallel=6), []
        p.size = {CHIP: 1, PROCESSOR: 1}
        first, second, third = (p.places(GB, lambda t, n=n: log.append((n, t))) for n in "abc")
        await first.take(CHIP)
        assert not second.could(CHIP) and second.could(PROCESSOR)
        await second.take(PROCESSOR)
        late = asyncio.ensure_future(third.take(CHIP))
        await asyncio.sleep(0.05)
        early = asyncio.ensure_future(second.take(CHIP))            # asks later, began earlier
        await asyncio.sleep(0.05)
        assert third.could(PROCESSOR) and any(n == "c" and t.startswith("Waiting for the graphics chip") for n, t in log)
        for q in p.queue:                                            # they wait for a turn, not for memory: speech starts
            q["since"] -= AGING + 1
        async with p.room(GB, log.append):
            pass
        await first.leave()
        await early
        assert second.held == CHIP and not late.done()
        await second.leave()
        await late
        await third.leave()
        assert not p.running and not p.queue
    asyncio.run(go())


def test_whether_two_at_once_pay():
    alone = [(t, t + 1, 0.5, False) for t in range(5)]
    both = [(t, t + 1, 0.6, True) for t in range(10, 14)]
    mine = [(t, t + 1, 0.8, True) for t in range(9, 13)]
    assert tunes.together(alone + both, mine) == pytest.approx(0.5 / 0.6 + 0.5 / 0.8, abs=0.01)
    assert tunes.together(both, mine) is None and tunes.together(both, mine, usual=0.5) > 1.4
    assert tunes.together([(t, t + 1, 0.5, 2) for t in range(5)] + both, mine) > 1.4
    assert tunes.together(alone + both[:1], mine) is None and tunes.together(alone + both, mine[:2]) is None


def test_the_drawing_is_read_only_when_it_is_whole(tmp_path):
    import numpy as np
    data, a = np.arange(5 * 64, dtype="<f4"), tmp_path / "a.bin"
    a.write_bytes(np.array([2, 5, 64], "<i4").tobytes() + data.tobytes())
    assert tunes.latent(a, tmp_path / "a.vae") and (tmp_path / "a.vae").read_bytes() == data.tobytes()
    a.write_bytes(a.read_bytes()[:-4])
    assert not tunes.latent(a, tmp_path / "b.vae") and not (tmp_path / "b.vae").exists() and not tunes.latent(tmp_path / "none", tmp_path / "c")


@pytest.fixture(scope="module")
def chip():
    os.environ["KIMILM_TEST_CHIP"] = "1"
    made = engine.__wrapped__() if hasattr(engine, "__wrapped__") else engine._get_wrapped_function()()
    yield from made
    os.environ.pop("KIMILM_TEST_CHIP")


def ready(chip, name):
    c, folder = chip["client"], Path(music_folder(chip["tmp"], name))
    c.post("/api/sound/models", json={"key": "ace-step-light", "path": str(folder)})
    c.post("/api/sound/music-engine", json={"folder": str(chip["ace"])})
    c.post("/api/sound/music-engine", json={"device": "auto"})
    rows = lambda f: [json.loads(x) for x in (folder / f).read_text().splitlines()] if (folder / f).exists() else []       # noqa: E731
    return c, folder, rows


def trail(c, job):
    return " | ".join(str(e.get("text")) for e in c.get(f"/api/jobs/{job['job_id']}").json()["trail"])


ASK = {"kind": "music", "seconds": 150, "instrumental": True}


@pytest.mark.skipif(os.name == "nt", reason="a script cannot stand in for ace-lm.exe on Windows")
def test_a_chip_that_dies_decoding_loses_no_drawing(chip):
    c, folder, rows = ready(chip, "ace-weak")
    job = wait_sound(c, c.post("/api/sound/jobs", json={**ASK, "prompt": "A long piece at 112 BPM, weak decoder"}).json())
    assert job["state"] == "done" and abs(job["result"]["params"]["seconds"] - 150) < 0.3 and job["result"]["path"].endswith(".mp3"), job
    assert len(rows("drawn.log")) == 1 and not rows("drawn.log")[0]["cpu"] and [d["cpu"] for d in rows("decoded.log")] == [True]
    assert "What it had drawn is kept" in trail(c, job) and c.get("/api/sound").json()["music_engine"]["gpu_lost"] == "decode"
    # from now on the chip draws, and is not asked to decode: the program is left once the drawing is there
    job = wait_sound(c, c.post("/api/sound/jobs", json={**ASK, "prompt": "Another long piece at 112 BPM, weak decoder"}).json())
    assert job["state"] == "done" and "gave up" not in trail(c, job)
    assert [d["cpu"] for d in rows("drawn.log")] == [False, False] and len(rows("decoded.log")) == 2


@pytest.mark.skipif(os.name == "nt", reason="a script cannot stand in for ace-lm.exe on Windows")
@pytest.mark.parametrize("crowded", [1.0, 4.0])
def test_two_pieces_at_once_only_when_it_pays(chip, crowded):
    c, folder, rows = ready(chip, f"ace-pace-{crowded}")
    (folder / "pace.json").write_text(json.dumps({"chip": 0.9, "cpu": 1.0, "crowded": crowded}))
    ask = {**ASK, "seconds": 100}
    one = c.post("/api/sound/jobs", json={**ask, "prompt": "A long piece at 100 BPM"}).json()
    time.sleep(2.6)                                           # (the chip alone is seen first)
    two = c.post("/api/sound/jobs", json={**ask, "prompt": "A second long piece at 100 BPM"}).json()
    done = [wait_sound(c, j, timeout=90) for j in (one, two)]
    assert all(d["state"] == "done" for d in done), done
    told, beside = trail(c, done[1]), c.get("/api/sound").json()["music_engine"]["beside"]
    if crowded == 1:
        assert "both together do" in told and beside["gain"] > 1.2 and any(d["cpu"] for d in rows("drawn.log"))
    else:
        assert "Two pieces at once did only" in told and "Waiting for the graphics chip" in told and beside["gain"] < 1.1
        assert sum(d["cpu"] for d in rows("drawn.log")) == 1           # begun there, and given up
    assert not list(folder.glob("busy-*")) or crowded > 1
    assert not list((chip["tmp"] / "data" / "work").glob("*/*.steps"))
