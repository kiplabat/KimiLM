"""Several pieces of audio work at the same time (2.71.0).

Before, one lock let one job through: a song of ten minutes kept a voice note of ten seconds waiting. Now:

  Room      A job says how much memory it needs and starts when that is free. The rest of the memory of jobs that are
            still loading is counted as taken. The first job always starts (a guess about memory must not stop work
            that may well fit), no more than `sound_parallel` run at once (0: chosen from the processor's cores), and
            music goes one piece at a time: on a graphics chip its memory cannot be counted here, and on the processor
            several pieces take each other's cores until none of them gets done (2.73.0).
            A small job may pass a large one that waits for memory, for two minutes; then the large one is next.
  Sharing   Speech and transcription run in processes that stay for a moment (sound_worker.py --serve), one per model.
            Everything that asks for the same model at the same time, whether a window, an agent in a chat, a podcast or a video,
            uses the one that is loaded and needs no memory of its own. When nobody has asked for `sound_keep_seconds`,
            the process ends and its memory is free; it ends at once when other work needs the room.
            If such a process dies, each job it was doing is done once more in a process of its own.
  Music     ACE-Step's programs hold one piece at a time (its server works through a queue too), so two different
            pieces are two processes. What it can do together is several versions of one piece: one loading, all
            versions in one pass (`music(versions=…)`)."""
import asyncio
import contextlib
import json
import os
import sys
import time
from pathlib import Path

from .db import new_id
from .hardware import keep_fast

AGING = 120           # seconds a job waits before nothing may pass it any more
SLACK = 700 * 2**20   # memory that stays free for everything else


def folder_bytes(path, pattern="*"):
    try:
        return sum(p.stat().st_size for p in Path(path).rglob(pattern) if p.is_file())
    except OSError:
        return 0


def need_of(job):
    """The memory a speech or transcription job takes with its model loaded: measured at 1.3 to 2.7 times the model's
    files, plus the recording it reads."""
    models = list((job.get("models") or {}).values()) + ([job["model"]] if job.get("model") else [])
    files = sum(folder_bytes(m["dir"], "*.onnx") + folder_bytes(m["dir"], "*.weights") for m in models if m.get("dir"))
    return int(files * 2) + 350 * 2**20


class Worker:
    """One process with one model (or the two of a script with voices of two), used by several jobs."""
    def __init__(self, pool, key):
        self.pool, self.key, self.proc, self.waiting, self.idle_since = pool, key, None, {}, time.monotonic()
        self.starting, self.errors, self.reader, self.need = asyncio.Lock(), [], None, 0

    @property
    def alive(self):
        return bool(self.proc) and self.proc.returncode is None

    async def start(self):
        async with self.starting:
            if self.alive:
                return
            cmd, env = self.pool.command("--serve")
            # one line of an answer can be long: every segment of an hour's transcript
            self.proc = await asyncio.create_subprocess_exec(*cmd, env=env, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                                                             stderr=asyncio.subprocess.PIPE, limit=2**26, creationflags=0x08000000 if os.name == "nt" else 0)
            keep_fast(self.proc.pid)
            self.reader = asyncio.ensure_future(self.read(self.proc))
            asyncio.ensure_future(self.listen(self.proc))

    async def listen(self, proc):
        async for raw in proc.stderr:
            line = raw.decode("utf-8", "replace").strip()
            self.errors.append(line)
            del self.errors[:-30]

    async def read(self, proc):
        try:
            async for raw in proc.stdout:
                try:
                    told = json.loads(raw)
                except ValueError:
                    continue
                box = self.waiting.get(told.get("id"))
                if box:
                    box.put_nowait(told)
        except (ValueError, OSError):
            pass
        await proc.wait()
        for box in self.waiting.values():
            box.put_nowait({"gone": True})

    async def write(self, data):
        self.proc.stdin.write((json.dumps(data, ensure_ascii=False) + "\n").encode())
        await self.proc.stdin.drain()

    async def run(self, job, status, track):
        """One job to its end; its last message, or None when the process died under it."""
        rid, box = new_id("r_"), asyncio.Queue()
        self.waiting[rid] = box
        try:
            await self.start()
            try:
                await self.write({"id": rid, "job": job})
            except (OSError, ConnectionError):
                return None
            while True:
                told = await box.get()
                if told.get("gone"):
                    return None
                if told.get("done") or told.get("error"):
                    return {k: v for k, v in told.items() if k != "id"}
                if told.get("text"):
                    (getattr(status, "beat", status) if told.get("beat") else status)(told["text"])
        except asyncio.CancelledError:
            if self.alive:
                with contextlib.suppress(Exception):
                    await self.write({"stop": rid})
            raise
        finally:
            self.waiting.pop(rid, None)
            self.idle_since = time.monotonic()

    def end(self):
        if self.alive:
            with contextlib.suppress(Exception):
                self.proc.kill()


class Pool:
    def __init__(self, app):
        self.app, self.db = app, app.db
        self.running, self.queue, self.workers = {}, [], {}
        self.changed = asyncio.Event()
        self._sweep = None

    # ------------------------------------------------------------------ room
    def most(self):
        """How many jobs may run at once."""
        try:
            chosen = int(self.db.setting("sound_parallel", 0) or 0)
        except (TypeError, ValueError):
            chosen = 0
        return max(1, min(12, chosen)) if chosen else max(2, min(6, (os.cpu_count() or 2) // 2))

    def free(self):
        """Memory that is free and not already promised to a job that is still loading."""
        import psutil
        promised = 0
        for r in self.running.values():
            used = 0
            for pid in r["pids"]:
                with contextlib.suppress(Exception):
                    used += psutil.Process(pid).memory_info().rss
            promised += max(0, r["need"] - used)
        return self.app.runtime._free_bytes() - promised

    def shared(self, key):
        w = self.workers.get(key) if key else None
        return bool(w and w.alive)

    def may_start(self, job):
        others = [r for r in self.running.values() if r is not job]
        if not others:
            return True
        if len(others) >= self.most():
            return False
        if job["alone"] and any(r["alone"] == job["alone"] for r in others):
            return False                                   # two pieces on one graphics chip
        ahead = self.queue[: self.queue.index(job)] if job in self.queue else []
        if any(time.monotonic() - q["since"] > AGING for q in ahead):
            return False
        # a model that is loaded, or being loaded by another job, is not loaded again
        if self.shared(job["key"]) or (job["key"] and any(r["key"] == job["key"] for r in others)):
            return True
        return job["need"] + SLACK <= self.free()

    @contextlib.asynccontextmanager
    async def room(self, need, status, *, key=None, alone=None, what="audio"):
        """Wait until there is room for this job, then hold it. `alone`: jobs with the same word here never run
        together (music on the graphics chip). Yields the entry; the caller adds its processes to entry["pids"]."""
        job = {"need": int(need), "key": key, "alone": alone, "since": time.monotonic(), "pids": [], "what": what}
        self.queue.append(job)
        try:
            told = False
            while True:
                self.changed.clear()
                if self.may_start(job):
                    break
                if not told:
                    told = True
                    n = len(self.running)
                    status(f"Waiting: {n} other audio job{'s' if n != 1 else ''} "
                           + ("fill the places for work at the same time (Audio → Voices & models)…" if n >= self.most() else
                              "use the memory this one needs…" if not alone or not any(r["alone"] == alone for r in self.running.values()) else
                              f"use the {alone}. Two at once would take longer than one after the other…"))
                with contextlib.suppress(asyncio.TimeoutError):
                    await asyncio.wait_for(self.changed.wait(), 2)
            self.running[id(job)] = job
        finally:
            self.queue.remove(job)
        try:
            yield job
        finally:
            self.running.pop(id(job), None)
            self.changed.set()

    # ------------------------------------------------------------------ sharing
    def command(self, *args):
        stand_in = os.environ.get("KIMILM_SOUND_WORKER")
        cmd = [sys.executable, stand_in, *args] if stand_in else [sys.executable, "-m", "kimilm.sound_worker", *args]
        env = {**os.environ, "PYTHONPATH": os.pathsep.join(
            x for x in (str(Path(__file__).resolve().parents[1]), os.environ.get("PYTHONPATH", "")) if x)}
        env.pop("KIMILM_TOKEN", None)
        return cmd, env

    @staticmethod
    def key_of(job):
        models = list((job.get("models") or {}).values()) + ([job["model"]] if job.get("model") else [])
        return tuple(sorted(str(m.get("dir")) for m in models))

    async def ask(self, job, status, track):
        """A speech or transcription job on the shared model. Returns its last message, or None when the shared process
        could not do it (the caller then does it in a process of its own)."""
        key = self.key_of(job)
        need = need_of(job)
        if need + SLACK > self.free() and not self.shared(key):
            self.drop_idle()                               # models nobody uses at the moment go first
            with contextlib.suppress(Exception):
                await self.app.images._free_memory(need)
        async with self.room(need, status, key=key, what=job["kind"]) as entry:
            worker = self.workers.get(key)
            if worker is None or (worker.proc and not worker.alive):
                worker = self.workers[key] = Worker(self, key)
            worker.need = need
            await worker.start()
            entry["pids"].append(worker.proc.pid)
            if track and len(worker.waiting):
                track.note(f"Uses the model that is already loaded, together with {len(worker.waiting)} other job{'s' if len(worker.waiting) != 1 else ''}.")
            out = await worker.run(job, status, track)
            if out is None:
                self.app.log("shared sound process ended: " + " | ".join(worker.errors[-4:]))
                if self.workers.get(key) is worker:
                    self.workers.pop(key, None)
            elif out.get("error"):
                out["errors"] = worker.errors[-6:]
        if self._sweep is None or self._sweep.done():
            self._sweep = asyncio.ensure_future(self.sweep())
        return out

    def keep(self):
        try:
            return max(0.0, float(self.db.setting("sound_keep_seconds", 45)))
        except (TypeError, ValueError):
            return 45.0

    async def sweep(self):
        """End the processes nobody has used for a while."""
        while self.workers:
            now_ = time.monotonic()
            for key, w in list(self.workers.items()):
                if not w.alive or (not w.waiting and now_ - w.idle_since >= self.keep()):
                    w.end()
                    self.workers.pop(key, None)
                    self.changed.set()
            if self.workers:
                await asyncio.sleep(min(5.0, max(0.5, self.keep() / 4)))

    def drop_idle(self):
        """Give back the memory of loaded models no job is using. Returns how many went."""
        gone = [k for k, w in self.workers.items() if not w.waiting and not any(r["key"] == k for r in self.running.values())]
        for k in gone:
            self.workers.pop(k).end()
        return len(gone)

    def close(self):
        for w in self.workers.values():
            w.end()
        self.workers.clear()

    def view(self):
        """For the window: what runs, what waits, what is loaded."""
        return {"running": len(self.running), "waiting": len(self.queue), "most": self.most(), "chosen": int(self.db.setting("sound_parallel", 0) or 0),
                "keep_seconds": self.keep(), "loaded": [{"models": [Path(p).name for p in k], "jobs": len(w.waiting)} for k, w in self.workers.items() if w.alive]}
