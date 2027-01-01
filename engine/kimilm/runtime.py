"""llama.cpp runtime: which builds are installed (CPU / Vulkan / CUDA / Metal), installing them from the pinned
llama.cpp release, and running `llama-server` processes for the models in use.

Several models can be loaded at once (one llama-server each) when memory allows, so agents in a team can use
different models in parallel. A chat or task "leases" a model for as long as it needs it; when memory is short,
idle models are unloaded first, and if every loaded model is busy the new request waits. Requests to the same model
share its server (its "simultaneous replies" setting decides how many run at the same time; the rest queue).
Models never leave this computer: servers listen on 127.0.0.1 only and need a random API key.

Memory comes first (2.5.0). A run of agents sizes the context it loads a model with to what its steps need
(Runtime.fit) instead of the largest context for every reply slot, releases a model the moment no remaining step
uses it (Runtime.release), and can stop a model server that no longer answers so the next call loads a fresh
one (Runtime.restart).

Side by side (2.51.0). Reported on 11 December: a scheduled long task waited ("Waiting for memory: … is busy") for
the whole run of another schedule on the same model, although 20 GB were free. A second run could only use a
loaded model whose settings were exactly its own, and a busy model cannot be restarted. Now:
- a loaded model serves any request it is large enough for (Server.serves: at least the context and the reply
  slots asked for), so a run sized to its need no longer waits for, or reloads, a model that already holds it;
- a model is loaded with a spare reply slot when memory allows (setting `spare_slots`, 1), so a second run
  starts on it at once: the weights are loaded once and one thread pool serves both, which measured on
  llama.cpp b12207 as the same total tokens a second as one reply alone (two model servers that each take every
  core gave less than half);
- each lease works on a reply slot of its own (Server.hold, SLOT; the request carries `id_slot`), so two runs do
  not push each other's conversation out of the model's memory;
- a model loads, and models unload, outside the lock that guards the table of loaded models (Runtime.lease,
  _end): a load no longer makes every other request wait, and several models unload at the same time.

One loaded model, shared (2.55.0). Asked on 18 December: agents that use the same model should share the one that
is loaded. The weights were shared; the context was cut into equal shares fixed at load, so a wider team or one
larger reply meant loading the model again, and its saved prompt states did not survive that. Now (setting
`context_pool`):
- a loaded model has one pool of context for all its replies (llama-server --kv-unified --no-cache-idle-slots),
  with a reply slot for every 4,096 tokens of it; the memory is what it was (`ctx` x `parallel`);
- a lease books the context its replies may fill and is let in when the pool holds it beside the others; it
  waits its turn otherwise, first come, first served (Server.admits, Runtime._admit). The model server fails
  every reply at once when replies together outgrow the pool, so this is never exceeded, and each reply is kept
  to what it booked by the call itself (limit_for; LLM._stream);
- a model that can serve a reply is not loaded again: not for a wider team, not for a reply larger than an equal
  share. It loads again only for a reply larger than the whole pool, or changed settings, once nobody uses it;
- a chat comes back to the reply slot that holds its conversation (Server.hold); work that a lease-holder
  starts in another task runs under its booking instead of waiting for it (Server.join); small background work
  books nothing and uses a loaded model as it is (as_loaded, need)."""
import asyncio
import contextlib
import contextvars
import json
import os
import platform
import re
import secrets
import shutil
import socket
import subprocess
import tarfile
import time
import zipfile
from contextlib import asynccontextmanager
from pathlib import Path

import httpx

from .download import download, fetch_json

VERSIONS = json.loads((Path(__file__).with_name("versions.json")).read_text(encoding="utf-8"))
EXE = "llama-server.exe" if os.name == "nt" else "llama-server"
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
DEVICE_LINE = re.compile(r"^\s*(\S+):\s+(.+?)\s+\((\d+)\s*MiB,\s*(\d+)\s*MiB free\)")
BACKEND_LABELS = {"cpu": "CPU", "vulkan": "GPU (Vulkan: AMD, Intel, NVIDIA)", "cuda": "GPU (NVIDIA CUDA)",
                  "metal": "GPU (Apple Metal)", "custom": "Custom llama-server"}


def os_key():
    """Which llama.cpp builds fit this computer (versions.json backend_assets). 2.25.0: Linux on ARM64 (a Raspberry
    Pi, an ARM laptop or server) has its own builds."""
    key = {"Windows": "windows", "Darwin": "darwin"}.get(platform.system(), "linux")
    if key == "linux" and platform.machine().lower() in ("aarch64", "arm64"):
        return "linux-arm64"
    return key


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class RuntimeError_(RuntimeError):
    pass


ACTIVE = contextvars.ContextVar("kimilm_active_server", default=None)
# the reply slot of the lease held in this context: (server, index), or None when it has no slot of its own
SLOT = contextvars.ContextVar("kimilm_reply_slot", default=None)


class Server:
    """One running llama-server."""
    def __init__(self, model, plan, api_key):
        self.model_id = model["id"]
        self.model = model
        self.plan = plan
        self.api_key = api_key
        self.port = None
        self.proc = None
        self.holders = {}           # asyncio task -> leases it holds (2.26.0: who is using the model)
        self.last_used = time.monotonic()
        self.loaded_at = None
        self.need_bytes = 0
        self.read_tps = 0.0         # tokens per second measured on this server (reading the prompt / writing)
        self.write_tps = 0.0
        self.slot_dir = None        # where this server saves prompt snapshots (snapshots.py)
        self.warm = set()           # snapshots this process already holds (restored, or read and saved)
        self.served = False         # it has answered a request: its slot holds a prompt worth keeping
        self.no_snapshots = False
        self.snapshot = None        # the last snapshot used: {"tokens": n, "restored": bool}
        self.slots = {}             # asyncio task -> the reply slot its lease works on (2.51.0)
        self.served_slots = set()   # reply slots that have answered a request (their prompt is worth keeping)
        # 2.55.0: one pool of context for every reply on this model (see Runtime.lease)
        self.booked = {}            # asyncio task -> tokens of the pool its lease may use
        self.owners = {}            # reply slot -> who used it last (a chat comes back to its own conversation)
        self.slot_used = {}         # reply slot -> when it was last taken or given back
        self.guests = {}            # asyncio task -> the task whose booking and slot it works under (Server.join)

    @property
    def pooled(self):
        """Its replies share one pool of context (2.55.0) instead of having a fixed share each."""
        return bool(self.plan.get("pooled"))

    @property
    def pool(self):
        """Tokens of context this model was loaded with, for all its replies together."""
        return pool_tokens(self.plan)

    @property
    def n_slots(self):
        return pool_slots(self.plan)

    @property
    def in_use(self):
        """Tokens of the pool that the replies using the model right now may fill."""
        self.users                                   # forget leases whose tasks are gone
        return sum(self.booked.values())

    def admits(self, need):
        """Room for one more reply that may fill `need` tokens: the pool holds it beside the ones in use, and a
        reply slot is free. The model server fails every reply at once when replies together outgrow the pool
        (measured on b12207: "Context size has been exceeded" for all three of three), so this is never exceeded."""
        task = asyncio.current_task()
        if task in self.booked or task in self.guests:   # a lease inside a lease of the same task shares its room
            return True
        return self.in_use + int(need) <= self.pool and len(set(self.slots.values())) < self.n_slots

    @property
    def users(self):
        """Leases held right now. A lease whose task has ended without giving the model back (a leak) no longer
        counts, so a model is never "in use" by work that is gone."""
        for task in [t for t in self.holders if t is not None and t.done()]:
            self._forget(task)
        return sum(self.holders.values())

    def _forget(self, task):
        """A task's lease is over. Work that ran under its booking and is still going (Server.join) keeps the
        booking and the slot: they pass to the first of it."""
        self.holders.pop(task, None)
        if task in self.slots:
            self.slot_used[self.slots[task]] = time.monotonic()
        self.slots.pop(task, None)
        self.guests.pop(task, None)
        room = self.booked.pop(task, None)
        under = [g for g, root in self.guests.items() if root is task]
        if under:
            heir = under[0]
            del self.guests[heir]
            if room is not None:
                self.booked[heir] = room
            for g in under[1:]:
                self.guests[g] = heir

    def join(self, root):
        """2.55.0: a lease taken by work that a lease-holder started in another task and waits for (tool calls
        run side by side, an app that asks the model). It waits for nothing: it works in the room its starter
        booked and on its starter's reply slot, where the model server takes requests one after the other
        (measured on b12207), so everything under one booking together stays inside it."""
        task = asyncio.current_task()
        root = self.guests.get(root, root)
        self.holders[task] = self.holders.get(task, 0) + 1
        if task is not root and task not in self.booked:
            self.guests[task] = root
            if root in self.slots:
                self.slots.setdefault(task, self.slots[root])
        return task

    def hold(self, need=None, owner=None, light=False):
        """Count a lease for the current task and give it a reply slot of its own when one is free (2.51.0): its
        conversation stays in that slot, so another run's replies do not push it out. With every slot taken the
        lease has none and llama-server chooses, as before.
        2.55.0, a pooled model: the lease books `need` tokens of the pool, and `owner` (a chat) gets the slot it
        used last when that slot is free, otherwise one nobody has used, otherwise one that background work used
        (it comes back to nothing), otherwise the one used longest ago, so that conversations stay in the model
        for whoever comes back to them. light: small background work
        (learning from a chat) books nothing and waits for nothing (Runtime.lease)."""
        task = asyncio.current_task()
        self.users                                   # forget leases whose tasks are gone
        self.holders[task] = self.holders.get(task, 0) + 1
        if self.pooled and task not in self.guests and not light:
            room = max(0, self.pool - sum(v for t, v in self.booked.items() if t is not task))
            self.booked[task] = min(room, max(int(need or self.plan["ctx"]), self.booked.get(task, 0)))
        if task not in self.slots:
            taken = set(self.slots.values())
            free = [i for i in range(self.n_slots) if i not in taken]
            pick = free[0] if free else None
            if self.pooled and free:
                mine = [i for i in free if owner is not None and self.owners.get(i) == owner]
                fresh = [i for i in free if i not in self.slot_used]
                nobodys = [i for i in free if self.owners.get(i) is None]
                pick = mine[0] if mine else fresh[0] if fresh else \
                    min(nobodys or free, key=lambda i: self.slot_used[i])
            if pick is not None:
                self.slots[task] = pick
                self.owners[pick] = owner
                self.slot_used[pick] = time.monotonic()
        return task

    def let_go(self, task):
        n = self.holders.get(task, 0) - 1
        if n > 0:
            self.holders[task] = n
        else:
            self._forget(task)

    def free_slots(self):
        self.users
        return self.n_slots - len(set(self.slots.values()))

    def holder_tasks(self):
        return [t for t in self.holders if t is not None and not t.done()]

    @property
    def base_url(self):
        return f"http://127.0.0.1:{self.port}"

    @property
    def headers(self):
        return {"Authorization": f"Bearer {self.api_key}"}

    @property
    def alive(self):
        return bool(self.proc and self.proc.poll() is None)

    @property
    def current(self):
        return {"model_id": self.model_id, **{k: v for k, v in self.plan.items() if k != "exe"}, "port": self.port,
                "loaded_at": self.loaded_at, "users": self.users, "vision": bool(self.plan.get("mmproj")),
                "pool": self.pool, "slots": self.n_slots, "in_use": self.in_use}

    def matches(self, plan):
        return all(self.plan.get(k) == plan.get(k) for k in PLAN_KEYS)

    def serves(self, plan):
        """Loaded the way this request needs, or larger: the same settings, with at least the context and the
        reply slots it asks for (2.51.0). A larger context or a spare slot is no reason to reload a model.
        2.55.0, a pooled model: it serves every request whose one reply fits its pool. How many replies the
        request hoped to run at the same time is no reason to load the model again: they take turns on the room
        there is (Runtime.lease)."""
        same = all(self.plan.get(k) == plan.get(k) for k in PLAN_KEYS if k not in ("ctx", "parallel"))
        if self.pooled:
            return same and int(plan.get("ctx") or 0) <= self.pool
        return same and int(self.plan.get("ctx") or 0) >= int(plan.get("ctx") or 0) \
            and int(self.plan.get("parallel") or 1) >= int(plan.get("parallel") or 1)


# 2.55.0: one pool of context per loaded model. Measured on llama.cpp b12207 (--kv-unified --no-cache-idle-slots):
# a reply may use more than an equal share; a conversation stays in its slot between replies; when room is short
# the server clears the idle conversation used longest ago; reply slots cost no memory (the pool does: it is
# cleared when the model loads); a saved prompt state restores into any slot, slot count and pool size.
LIGHT_TOKENS = 4096         # background work that fills no more than this books nothing (Runtime.lease)
POOL_SLOT_TOKENS = 4096     # a pool has a reply slot for every so many tokens …
POOL_SLOTS_MAX = 8          # … at most this many, and never fewer than the replies it was sized for


def pool_tokens(plan):
    return int(plan.get("ctx") or 0) * int(plan.get("parallel") or 1)


def pool_slots(plan):
    shares = int(plan.get("parallel") or 1)
    if not plan.get("pooled"):
        return shares
    # hybrid models keep checkpoints for every slot that is used (memory): few more slots than replies
    top = min(POOL_SLOTS_MAX, shares + 2) if plan.get("hybrid") else POOL_SLOTS_MAX
    return max(shares, min(top, pool_tokens(plan) // POOL_SLOT_TOKENS))


# a loaded model restarts when any of these change
PLAN_KEYS = ("compute", "backend", "ctx", "parallel", "mmproj", "gpu_layers", "kv_on", "moe_cpu", "mmproj_on",
             "device", "threads", "threads_batch", "kv_type", "flash_attn", "priority", "ubatch", "spec", "draft",
             "hybrid", "pooled")
KV_TYPES = {"f16": 2.0, "q8_0": 1.0625, "q4_0": 0.5625}          # bytes per value in the context cache
PRIORITY = {"normal": 0, "medium": 1, "high": 2}
# context sizes a run may ask for: few steps, so a model is not reloaded for every small change in need
CTX_STEPS = (4096, 8192, 12288, 16384, 24576, 32768, 49152, 65536, 98304, 131072, 196608, 262144)
SPEC_TYPES = ("none", "ngram", "mtp", "draft")
HYBRID_CHECKPOINTS = 8          # saved states per reply slot for hybrid models …
HYBRID_CHECKPOINT_STEP = 256    # … at most this many tokens apart, so a follow-up re-reads little
HYBRID_STATE_MB = 64            # rough size of one saved state
# what llama-server reports about where it put the model (read from its log after loading)
OFFLOAD_LINE = re.compile(r"offloaded (\d+)/(\d+) layers to GPU")
BUFFER_LINE = re.compile(r"(\S+)\s+(model|KV|compute) buffer size\s*=\s*([\d.]+) MiB")


def is_integrated(name):
    from .hardware import INTEGRATED
    return bool(INTEGRATED.search(name or ""))


class Runtime:
    def __init__(self, paths, db, bus):
        self.paths, self.db, self.bus = paths, db, bus
        from .snapshots import Snapshots
        self.snapshots = Snapshots(paths, db, VERSIONS["llama_cpp_tag"])
        self.api_key = secrets.token_urlsafe(24)
        self.servers = {}            # model_id -> Server
        self.cond = asyncio.Condition()
        self.queues = {}             # model id -> leases waiting for room in its pool, in order (2.55.0)
        self.loading = {}            # model_id -> the plan it is being loaded with (2.51.0: loads run outside the lock)
        self.reserved = 0            # bytes promised to models that are loading
        self.last_used = time.monotonic()
        self.status = {"state": "idle"}
        self.last_server = None
        self.installing = {}
        self.log_path = paths.data / "logs" / "llama-server.log"
        self._devices_cache = {}
        self._recommended = None
        self.cloud = None            # online models (cloud.Cloud), wired by the app

    # ------------------------------------------------------------------ backends
    @property
    def tag(self):
        return VERSIONS["llama_cpp_tag"]

    def backend_dir(self, backend):
        return self.paths.data / "runtimes" / "llama" / self.tag / backend

    def backends(self):
        """Installed llama-server builds, best first."""
        found = {}
        custom = os.environ.get("KIMILM_LLAMA_SERVER") or self.db.setting("llama_server_path")
        if custom and Path(custom).exists():
            found["custom"] = Path(custom)
        for backend in ("cuda", "vulkan", "metal", "cpu"):
            for folder in (self.backend_dir(backend), self.paths.bundled_runtime(backend)):
                if folder and (folder / EXE).exists():
                    found.setdefault(backend, folder / EXE)
                elif folder and folder.exists():
                    hits = list(folder.rglob(EXE))
                    if hits:
                        found.setdefault(backend, hits[0])
        return found

    def available_backends(self):
        return list(VERSIONS["backend_assets"].get(os_key(), {}).keys() - {"cuda_runtime"})

    def list_devices(self, backend):
        exe = self.backends().get(backend)
        if not exe:
            return []
        if backend in self._devices_cache:
            return self._devices_cache[backend]
        try:
            out = subprocess.run([str(exe), "--list-devices"], capture_output=True, text=True, timeout=30,
                                 cwd=str(exe.parent), creationflags=NO_WINDOW)
            text = out.stdout + "\n" + out.stderr
        except Exception as exc:
            return [{"error": f"{type(exc).__name__}"}]
        devices = []
        for line in text.splitlines():
            m = DEVICE_LINE.match(line)
            if m:
                devices.append({"id": m.group(1), "name": m.group(2), "total_mb": int(m.group(3)),
                                "free_mb": int(m.group(4))})
        self._devices_cache[backend] = devices
        return devices

    async def install_backend(self, backend):
        """Download the matching llama.cpp release build (and the CUDA runtime DLLs for CUDA)."""
        if backend in self.installing:
            return
        patterns = VERSIONS["backend_assets"].get(os_key(), {})
        if backend not in patterns:
            raise RuntimeError_(f"No {backend} build is published for this operating system")
        self.installing[backend] = {"state": "starting"}
        try:
            api = f"https://api.github.com/repos/{VERSIONS['llama_cpp_repo']}/releases"

            def choose(assets):
                def pick(pats, exclude=None):
                    for a in assets:
                        name = a["name"]
                        if all(p in name for p in pats) and (name.endswith(".zip") or name.endswith(".tar.gz")) \
                                and not (exclude and name.startswith(exclude)):
                            return a
                    return None
                found = [pick(patterns[backend], exclude="cudart")]
                if backend == "cuda" and "cuda_runtime" in patterns:
                    found.append(pick(patterns["cuda_runtime"]))
                return found if all(found) else None
            try:
                wanted = choose((await fetch_json(f"{api}/tags/{self.tag}")).get("assets", []))
            except Exception:
                wanted = None
            if not wanted:
                # Some llama.cpp releases are published without binaries; use the newest one that has them.
                for rel in await fetch_json(f"{api}?per_page=30"):
                    wanted = choose(rel.get("assets", []))
                    if wanted:
                        self.bus.publish("runtime", action="install_note", backend=backend,
                                         note=f"llama.cpp {self.tag} has no {backend} build; using {rel.get('tag_name')}")
                        break
            if not wanted:
                raise RuntimeError_(f"No recent llama.cpp release has a {backend} download for this computer")
            target = self.backend_dir(backend)
            tmp = target.with_name(target.name + ".tmp")
            shutil.rmtree(tmp, ignore_errors=True)
            tmp.mkdir(parents=True)
            for asset in wanted:
                archive = self.paths.data / "runtimes" / asset["name"]

                def progress(done, total, rate, name=asset["name"]):
                    self.installing[backend] = {"state": "downloading", "file": name, "done": done, "total": total}
                    self.bus.publish("runtime", action="install_progress", backend=backend, file=name,
                                     done=done, total=total, rate=rate)
                await download(asset["browser_download_url"], archive, expected_size=asset.get("size"),
                               progress=progress)
                self.installing[backend] = {"state": "extracting"}
                await asyncio.to_thread(self._extract, archive, tmp)
                archive.unlink(missing_ok=True)
            exe = next(iter(tmp.rglob(EXE)), None)
            if not exe:
                raise RuntimeError_("The download did not contain llama-server")
            # place all files of the folder that holds llama-server directly in the backend folder
            shutil.rmtree(target, ignore_errors=True)
            if exe.parent != tmp:
                for item in list(tmp.rglob("*")):  # e.g. CUDA runtime DLLs extracted beside the build folder
                    if item.is_file() and item.parent != exe.parent and not (exe.parent / item.name).exists():
                        shutil.move(str(item), str(exe.parent / item.name))
                shutil.move(str(exe.parent), str(target))
                shutil.rmtree(tmp, ignore_errors=True)
            else:
                shutil.move(str(tmp), str(target))
            if os.name != "nt":
                (target / EXE).chmod(0o755)
            self._devices_cache.pop(backend, None)
            self.bus.publish("runtime", action="installed", backend=backend)
        except Exception as exc:
            self.bus.publish("runtime", action="install_failed", backend=backend, error=str(exc)[:300])
            raise
        finally:
            self.installing.pop(backend, None)

    @staticmethod
    def _extract(archive, dest):
        if str(archive).endswith(".zip"):
            with zipfile.ZipFile(archive) as z:
                z.extractall(dest)
        else:
            with tarfile.open(archive) as t:
                t.extractall(dest, filter="data")

    def remove_backend(self, backend):
        if any(s.plan["backend"] == backend for s in self.servers.values()):
            raise RuntimeError_("That build is running the current model; unload the model first")
        shutil.rmtree(self.backend_dir(backend), ignore_errors=True)
        self._devices_cache.pop(backend, None)

    def info(self):
        installed = self.backends()
        return {
            "tag": self.tag, "installed": {k: str(v) for k, v in installed.items()},
            "available": self.available_backends(), "labels": BACKEND_LABELS,
            "devices": {b: [{**d, "integrated": is_integrated(d.get("name"))} for d in self.list_devices(b)]
                        for b in installed if b not in ("cpu",)},
            "usable": self.gpu_backends(),
            "installing": self.installing, "status": self.status, "current": self.current, "loaded": self.loaded(),
            "snapshots": self.snapshots.info(), "cache_ram_mb": self.cache_ram_mb(),
        }

    # ------------------------------------------------------------------ choose how to run a model
    def gpu_backends(self):
        """Installed GPU runtimes that can actually see a graphics card, best first. A CUDA build on a computer
        without an NVIDIA card finds no device (and would quietly run everything on the CPU), so it is skipped;
        Intel and AMD graphics are reached through Vulkan."""
        installed = self.backends()
        out = []
        for b in ("custom", "cuda", "metal", "vulkan"):
            if b not in installed:
                continue
            if b in ("custom", "metal"):
                out.append(b)
                continue
            devices = [d for d in self.list_devices(b) if not d.get("error")]
            if devices:
                out.append(b)
        dedicated = [b for b in out if any(not is_integrated(d["name"]) for d in self.list_devices(b))]
        return dedicated + [b for b in out if b not in dedicated]     # a real graphics card before integrated

    def plan(self, model, compute=None, overrides=None):
        """Decide backend and flags for a model. compute: auto | cpu | gpu. overrides: settings for this load only
        (the speed tuner tries placements without saving them)."""
        settings = {**(model.get("settings") or {}), **(overrides or {})}
        compute = compute or settings.get("compute") or self.db.setting("default_compute", "auto")
        installed = self.backends()
        usable = self.gpu_backends()
        note = None
        if compute == "gpu" and not usable:
            if not any(b in installed for b in ("custom", "cuda", "metal", "vulkan")):
                raise RuntimeError_("GPU was chosen but no GPU runtime is installed. Install one in Models → "
                                    "Hardware & GPU, or switch this model to CPU.")
            note = ("GPU was chosen, but the installed GPU runtime found no graphics card it can use (CUDA needs "
                    "an NVIDIA card; Intel and AMD graphics need the Vulkan runtime), so it runs on the CPU.")
            compute = "cpu"
        if compute == "auto":
            if self._recommended is None:
                from .hardware import gpus, recommend_backend
                self._recommended = recommend_backend(gpus())
            compute = "gpu" if usable and self._recommended in usable else "cpu"
        if compute == "gpu":
            wanted = settings.get("gpu_backend")
            backend = wanted if wanted in usable else usable[0]
        else:
            backend = "cpu" if "cpu" in installed else (next(iter(installed), None))
        if not backend:
            raise RuntimeError_("No llama.cpp runtime is installed. Reinstall the app, or install one in Models → Hardware.")
        threads = settings.get("threads") or self.db.setting("threads") or None
        if not threads:
            import psutil
            from .hardware import performance_cores
            # one thread per physical core; on processors with fast and slow cores, per fast core
            threads = performance_cores() or psutil.cpu_count(logical=False) or 4
        ctx = int(settings.get("ctx") or self.db.setting("default_ctx", 8192))
        mmproj = settings.get("mmproj") if settings.get("vision", True) else None
        if mmproj and not Path(mmproj).exists():
            mmproj = None
        from . import gguf
        meta = self._meta(model)
        kv_type = settings.get("kv_type") if settings.get("kv_type") in KV_TYPES else "f16"
        spec = settings.get("spec") if settings.get("spec") in SPEC_TYPES else "none"
        draft = None
        if spec == "draft":
            row = self.db.get("models", settings.get("draft_model") or "") if settings.get("draft_model") else None
            draft = row["path"] if row and row.get("path") and Path(row["path"]).exists() else None
            spec = "draft" if draft else "none"
        if spec == "mtp" and not gguf.has_mtp(meta):
            spec = "none"
        plan = {"backend": backend, "exe": str(installed[backend]), "compute": compute, "ctx": ctx,
                "threads": int(threads), "parallel": max(1, min(8, int(settings.get("parallel") or 1))),
                "mmproj": mmproj, "note": note, "gpu_layers": None, "kv_on": None, "moe_cpu": None,
                "mmproj_on": None, "device": None,
                # speed: reading threads, context-cache type, flash attention, priority, batch, speculative decoding
                "threads_batch": int(settings.get("threads_batch") or 0) or None, "kv_type": kv_type,
                "flash_attn": settings.get("flash_attn") if settings.get("flash_attn") in ("on", "off") else "auto",
                "priority": settings.get("priority") if settings.get("priority") in PRIORITY else "normal",
                "ubatch": int(settings.get("ubatch") or 0) or None, "spec": spec, "draft": draft,
                "hybrid": gguf.is_hybrid(meta),
                # 2.55.0: every reply on the model draws from one pool of context (setting `context_pool`)
                "pooled": bool(self.db.setting("context_pool", True))}
        # 2.52.0: a model larger than the memory that is free runs from the drive (its file is mapped, the kernel
        # reads what is used): say so where the loaded model is shown, so that a slow reply has its reason
        if not note and compute == "cpu":
            try:
                import psutil
                size = int(model.get("size") or 0)
                if size > psutil.virtual_memory().total * 0.7:
                    plan["note"] = ("Larger than memory can hold: parts of the model are read from the drive as "
                                    "they are needed. Expect slower replies.")
            except Exception:
                pass
        note = plan["note"]
        # prompt caches: a stated amount of memory for prompts already read, and snapshots on disk
        if not note:
            from .hardware import power
            state = power()
            if state.get("saver"):
                plan["note"] = "Battery saver is on: Windows holds the processor back. Plug in for full speed."
            elif not state.get("on_ac"):
                plan["note"] = "Running on battery: most laptops slow the processor. Plug in for full speed."
        plan["cache_ram"] = self.cache_ram_mb()
        snaps = getattr(self, "snapshots", None)
        plan["slot_dir"] = str(snaps.folder(model["id"])) if snaps is not None and snaps.enabled() else None
        if compute == "gpu":
            # where each part runs: layers on the GPU (the rest on the CPU), the context cache, MoE experts,
            # the vision part, and which card
            layers = settings.get("gpu_layers", "auto")
            plan["gpu_layers"] = layers if layers in ("auto", "all") else max(0, int(layers or 0))
            plan["kv_on"] = "cpu" if settings.get("kv_on") == "cpu" else "gpu"
            moe = settings.get("moe_cpu") or "none"
            plan["moe_cpu"] = moe if moe in ("none", "all") else max(0, int(moe))
            plan["mmproj_on"] = "cpu" if settings.get("mmproj_on") == "cpu" else "gpu"
            ids = [d["id"] for d in self.list_devices(backend) if d.get("id")]
            plan["device"] = settings.get("gpu_device") if settings.get("gpu_device") in ids else None
        return plan

    # ------------------------------------------------------------------ process
    def _command(self, model, plan, port):
        # -c is shared by all parallel slots, so each simultaneous reply still gets the full context.
        # --no-kv-unified (2.51.0): every slot keeps a context of its own. With one shared pool and the in-memory
        # prompt cache on, b12207 read both conversations again in full at every reply (measured: 1,851 and 2,051
        # tokens each time, against 19 with separate contexts).
        # 2.55.0, a pooled model: the same -c is one pool for all reply slots (--kv-unified). Idle slots are not
        # saved to the prompt cache and cleared at every new request (--no-cache-idle-slots): that is what made
        # both conversations be read again in 2.51.0's measurement. The server clears an idle slot only when the
        # pool is full, the one used longest ago first.
        shared = ["--kv-unified", "--no-cache-idle-slots"] if plan.get("pooled") else ["--no-kv-unified"]
        cmd = [plan["exe"], "-m", model["path"], "--host", "127.0.0.1", "--port", str(port),
               "--api-key", self.api_key, "-c", str(plan["ctx"] * plan["parallel"]), "-t", str(plan["threads"]),
               "-np", str(pool_slots(plan)), *shared, "--jinja", "--reasoning-format", "deepseek",
               "--no-webui",
               "--alias", model["id"], "--cache-reuse", "256",
               # the in-memory prompt cache has a stated size (llama.cpp's default allows 8 GB)
               "--cache-ram", str(int(plan.get("cache_ram") or 0))]
        if plan.get("slot_dir"):
            cmd += ["--slot-save-path", plan["slot_dir"]]       # prompt snapshots on disk (snapshots.py)
        if plan["compute"] == "cpu":
            cmd += ["--device", "none", "-ngl", "0"]
        else:
            # -ngl: layers on the GPU, the rest on the CPU ("auto" fits as many as the card's memory allows)
            cmd += ["-ngl", str(plan["gpu_layers"] if plan["gpu_layers"] is not None else "auto")]
            if plan.get("device"):
                cmd += ["-dev", plan["device"]]
            if plan.get("kv_on") == "cpu":
                cmd += ["--no-kv-offload"]              # the context cache stays in the computer's memory
            if plan.get("moe_cpu") == "all":
                cmd += ["--cpu-moe"]                    # MoE experts on the CPU, the rest on the GPU
            elif isinstance(plan.get("moe_cpu"), int) and plan["moe_cpu"] > 0:
                cmd += ["--n-cpu-moe", str(plan["moe_cpu"])]
        if plan.get("mmproj"):
            cmd += ["--mmproj", plan["mmproj"]]
            if plan["compute"] == "cpu" or plan.get("mmproj_on") == "cpu":
                cmd += ["--no-mmproj-offload"]
        cmd += self._speed_args(plan)
        extra = (model.get("settings") or {}).get("extra_args")
        if extra:
            cmd += [a for a in extra.split() if a]
        return cmd

    def _meta(self, model):
        """The model's header facts; headers read before 2.4.1 are read again (hybrid models were overcounted)."""
        from . import gguf
        meta = model.get("meta") or {}
        if (meta.get("meta_v") or 1) < gguf.META_VERSION and model.get("path") and Path(model["path"]).exists():
            try:
                meta = gguf.read_metadata(model["path"])
                self.db.update("models", model["id"], {"meta": meta})
                model["meta"] = meta
            except Exception:
                pass
        return meta

    @staticmethod
    def _speed_args(plan):
        """Flags that make a model faster on this computer (see Models.suggest and the speed tuner)."""
        args = []
        if plan.get("threads_batch"):
            args += ["-tb", str(plan["threads_batch"])]       # reading the prompt is compute-bound: more threads help
        fa = plan.get("flash_attn") or "auto"
        kv = plan.get("kv_type") or "f16"
        if kv != "f16":
            args += ["-ctk", kv, "-ctv", kv]                  # a compact context cache: less memory to stream
            fa = "on"                                         # a quantised V cache needs flash attention
        if fa != "auto":
            args += ["-fa", fa]
        if PRIORITY.get(plan.get("priority") or "normal"):
            args += ["--prio", str(PRIORITY[plan["priority"]])]
        if plan.get("ubatch"):
            args += ["-ub", str(plan["ubatch"]), "-b", str(max(2048, plan["ubatch"]))]
        spec = plan.get("spec") or "none"
        if spec == "ngram":
            args += ["--spec-type", "ngram-mod"]              # drafts from text already in the conversation
        elif spec == "mtp":
            args += ["--spec-type", "draft-mtp"]              # the model's own multi-token-prediction layers
        elif spec == "draft" and plan.get("draft"):
            args += ["--spec-type", "draft-simple", "-md", plan["draft"]]
            if plan["compute"] == "cpu":
                args += ["-devd", "none", "-ngld", "0"]
        if plan.get("hybrid"):
            # recurrent layers cannot rewind to any point: keep a few close checkpoints so the next turn
            # re-reads only what changed instead of most of the prompt
            args += ["--ctx-checkpoints", str(HYBRID_CHECKPOINTS), "--checkpoint-min-step", str(HYBRID_CHECKPOINT_STEP)]
        return args

    def _need_bytes(self, model, plan):
        from . import gguf
        self._meta(model)
        size = int(model.get("size") or 0)
        if plan.get("mmproj"):
            try:
                size += Path(plan["mmproj"]).stat().st_size
            except OSError:
                pass
        per_value = KV_TYPES.get(plan.get("kv_type") or "f16", 2.0)
        kv = gguf.kv_cache_bytes(model.get("meta"), plan["ctx"] * plan["parallel"], per_value) \
            if model.get("meta") else None
        if kv is None:
            kv = max(0.35, size / 2**30 * 0.12) * (plan["ctx"] * plan["parallel"] / 8192) * 2**30 * per_value / 2
        if plan.get("hybrid"):
            kv += HYBRID_CHECKPOINTS * HYBRID_STATE_MB * 2**20 * pool_slots(plan)
        if plan.get("draft"):
            try:
                size += Path(plan["draft"]).stat().st_size
            except OSError:
                pass
        # the in-memory prompt cache fills only as prompts are read: count half of its limit
        return int(size + kv + 0.4 * 2**30 + int(plan.get("cache_ram") or 0) * 2**20 * 0.5)

    def _free_bytes(self):
        import psutil
        return int(psutil.virtual_memory().available)

    async def _start(self, model, plan):
        if not Path(model["path"]).exists():
            from .hardware import mount_drive                  # on a drive that is not mounted yet (2.23.0)
            ok, why = await asyncio.to_thread(mount_drive, model["path"])
            if not ok:
                raise RuntimeError_(f"The model file is missing: {model['path']}" + (f" ({why})" if why else ""))
        server = Server(model, plan, self.api_key)
        server.port = free_port()
        server.need_bytes = self._need_bytes(model, plan)
        cmd = self._command(model, plan, server.port)
        started = None
        refused = self.not_a_model(model)
        if refused:                               # no process is started for a file that is not a model
            self.status = {"state": "failed", "model_id": model["id"], "error": refused}
            self._publish()
            raise RuntimeError_(refused)
        self.status = {"state": "loading", "model_id": model["id"], "backend": plan["backend"], "since": time.time()}
        self._publish()
        log = self.log_path.open("ab")
        log.write(f"\n==== {time.ctime()} {' '.join(c if c != self.api_key else '***' for c in cmd)}\n".encode())
        log.flush()
        log_start = log.tell()
        try:
            server.proc = await asyncio.to_thread(
                subprocess.Popen, cmd, stdout=log, stderr=subprocess.STDOUT, cwd=str(Path(plan["exe"]).parent),
                creationflags=NO_WINDOW)
        except OSError as exc:
            self.status = {"state": "failed", "model_id": model["id"], "error": f"Could not start llama-server: {exc}"}
            self._publish()
            raise RuntimeError_(self.status["error"]) from exc
        finally:
            log.close()
        from .hardware import keep_fast
        server.full_speed = keep_fast(server.proc.pid)     # Windows: no power throttling for the model server
        deadline = time.monotonic() + 600
        started = server.proc
        try:
            async with httpx.AsyncClient(timeout=5, trust_env=False) as http:
                while time.monotonic() < deadline:
                    if server.proc.poll() is not None:
                        tail = self.log_tail(20)
                        self.status = {"state": "failed", "model_id": model["id"], "error": self.friendly_error(tail)}
                        self._publish()
                        raise RuntimeError_(self.status["error"])
                    try:
                        r = await http.get(f"{server.base_url}/health")
                        if r.status_code == 200:
                            break
                    except httpx.HTTPError:
                        pass
                    await asyncio.sleep(0.5)
                else:
                    await self._stop_server(server)
                    raise RuntimeError_("The model took more than 10 minutes to load")
        except asyncio.CancelledError:
            # 2.51.0: the task that asked for this model was stopped while it loaded. The process is not in the
            # table of loaded models yet, so nothing else would ever stop it.
            if started.poll() is None:
                started.terminate()
            self.status = {"state": "idle"} if not self.servers else {"state": "ready", **self._summary()}
            self._publish()
            raise
        server.loaded_at = time.time()
        server.slot_dir = Path(plan["slot_dir"]) if plan.get("slot_dir") else None
        bench = model.get("bench") or {}          # speeds from the model's benchmark until this server is measured
        server.read_tps = float(bench.get("prompt_per_second") or 0)
        server.write_tps = float(bench.get("predicted_per_second") or 0)
        server.placement = self._read_placement(log_start)
        self.servers[model["id"]] = server
        self.status = {"state": "ready", "model_id": model["id"], "backend": plan["backend"],
                       "compute": plan["compute"], "ctx": plan["ctx"], "vision": bool(plan.get("mmproj"))}
        self._publish()
        self.db.update("models", model["id"], {"last_used": time.strftime("%Y-%m-%dT%H:%M:%S")})
        return server

    def _read_placement(self, start):
        """Where llama-server actually put the model: layers on the GPU, and memory per device (from its log)."""
        try:
            with self.log_path.open("rb") as f:
                f.seek(start)
                text = f.read(400_000).decode("utf-8", errors="replace")
        except OSError:
            return {}
        out = {"devices": {}}
        m = OFFLOAD_LINE.search(text)
        if m:
            out["gpu_layers"], out["layers"] = int(m.group(1)), int(m.group(2))
        for dev, kind, mib in BUFFER_LINE.findall(text):
            dev = "CPU" if dev.upper().startswith("CPU") or "HOST" in dev.upper() else dev
            d = out["devices"].setdefault(dev, {"model_mb": 0, "kv_mb": 0, "compute_mb": 0})
            d[{"model": "model_mb", "KV": "kv_mb", "compute": "compute_mb"}[kind]] += round(float(mib))
        return out

    def _publish(self):
        self.bus.publish("model_status", **self.status, loaded=self.loaded())

    def loaded(self):
        return [{"model_id": s.model_id, "backend": s.plan["backend"], "compute": s.plan["compute"],
                 "ctx": s.plan["ctx"], "parallel": s.plan["parallel"], "users": s.users,
                 # 2.55.0: the context all its replies share, how much of it is spoken for, and its reply slots
                 "pooled": s.pooled, "pool": s.pool, "in_use": s.in_use, "slots": s.n_slots,
                 "loaded_at": s.loaded_at,
                 "vision": bool(s.plan.get("mmproj")), "memory_mb": s.need_bytes // 2**20,
                 "placement": getattr(s, "placement", {}), "note": s.plan.get("note"),
                 "read_tps": round(s.read_tps, 1), "write_tps": round(s.write_tps, 2),
                 "snapshot": s.snapshot, "cache_ram_mb": s.plan.get("cache_ram"),
                 "full_speed": getattr(s, "full_speed", False),
                 "kv_on": s.plan.get("kv_on"), "moe_cpu": s.plan.get("moe_cpu"),
                 "speed": {k: s.plan.get(k) for k in ("threads", "threads_batch", "kv_type", "spec", "priority")}}
                for s in self.servers.values()]

    @staticmethod
    def not_a_model(model):
        """Why this file cannot be loaded as a model (2.54.0), or None: a draft model or a vision part that was
        added as a model before the app told them apart."""
        from .models import helper_arch, helper_kind
        why = helper_arch(model.get("meta"))
        if not why and helper_kind(Path(str(model.get("path") or "")).name) == "draft":
            why = "a draft model: a small helper that makes one particular model answer faster"
        if not why:
            return None
        return (f"{Path(str(model.get('path') or model.get('id'))).name} is {why}. It cannot answer on its own. "
                "Remove it in Models and download the model itself (in its repository, the files of many gigabytes).")

    def friendly_error(self, tail):
        low = tail.lower()
        if "out of memory" in low or "failed to allocate" in low or "unable to allocate" in low:
            return ("Not enough memory to load this model with these settings. Try CPU, a smaller context, "
                    "fewer simultaneous replies, or a smaller model.")
        if "unknown model architecture" in low or "unknown architecture" in low:
            return "This llama.cpp build does not support this model's architecture yet."
        if "clip_init" in low or ("mmproj" in low and "fail" in low):
            return ("The vision part (mmproj file) of this model could not be loaded. Turn vision off for this model "
                    "in its settings, or download the matching mmproj file.")
        if "vulkan" in low and "error" in low:
            return "The Vulkan GPU build failed to start on this graphics card. Switch this model to CPU."
        return "The model server stopped while loading. Details are in logs/llama-server.log. " + tail[-300:]

    def log_tail(self, lines=40):
        try:
            data = self.log_path.read_bytes()[-20000:].decode("utf-8", errors="replace")
            return "\n".join(data.splitlines()[-lines:])
        except OSError:
            return ""

    async def _stop_server(self, server):
        await self._end(self._drop(server))

    def _drop(self, server):
        """Take a model out of the table of loaded models, at once and without waiting: nothing can lease it
        any more. Returns its process for _end, which waits for it to be gone (outside the lock)."""
        proc, server.proc = server.proc, None
        if self.servers.get(server.model_id) is server:
            del self.servers[server.model_id]
        if self.last_server is server:
            self.last_server = None
        self.status = {"state": "idle"} if not self.servers else {"state": "ready", **self._summary()}
        self.bus.publish("model_status", **self.status, unloaded=server.model_id, loaded=self.loaded())
        return proc

    @staticmethod
    async def _end(proc):
        """Stop a model server's process and wait until its memory is given back."""
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                await asyncio.to_thread(proc.wait, 15)
            except subprocess.TimeoutExpired:
                proc.kill()

    async def _end_all(self, procs):
        """Several models unload at the same time (2.51.0): the wait is the slowest one, not the sum."""
        procs = [p for p in procs if p is not None]
        if procs:
            await asyncio.gather(*(self._end(p) for p in procs), return_exceptions=True)

    def _wake(self):
        """Tell everything waiting for a model that the table changed (callable without holding the lock)."""
        async def notify():
            async with self.cond:
                self.cond.notify_all()
        with contextlib.suppress(RuntimeError):          # no running loop: nothing is waiting
            asyncio.get_running_loop().create_task(notify())

    def _summary(self):
        s = self.last_server or next(iter(self.servers.values()))
        return {"model_id": s.model_id, "backend": s.plan["backend"], "compute": s.plan["compute"], "ctx": s.plan["ctx"]}

    async def _stop(self):
        await self._end_all([self._drop(server) for server in list(self.servers.values())])

    # ------------------------------------------------------------------ leasing
    def _max_loaded(self):
        return max(1, int(self.db.setting("max_loaded_models", 3) or 1))

    async def _make_room(self, need):
        """Unload idle models (least recently used first) until the new one fits. True when it fits now."""
        fits, victims = self._room(need)
        await self._end_all([self._drop(v) for v in victims])
        if not fits and getattr(self, "spare", None) and self.spare():       # 2.71.0: speech models kept for a moment, unused
            await asyncio.sleep(0.2)
            fits = self._room(need)[0]
        return fits and (not self.servers or need <= self._free_now() * 0.9)

    def _free_now(self):
        """Memory free for a new model: what the computer has available, less what loading models were promised."""
        return max(0, self._free_bytes() - int(self.reserved))

    def _room(self, need, giving=0):
        """Which idle models (least recently used first) to unload so that a model needing `need` bytes fits:
        (it fits, the models to unload). Decides only; the caller unloads, outside the lock. `giving`: bytes that
        models already being unloaded for this load will give back."""
        idle = sorted([s for s in self.servers.values() if s.users == 0], key=lambda s: s.last_used)
        count = len(self.servers) + len(self.loading)
        free = self._free_now() + int(giving)
        victims = []
        while True:
            fits_count = count < self._max_loaded()
            fits_memory = count == 0 or need <= free * 0.9
            if fits_count and fits_memory:
                return True, victims
            if not idle:
                return False, victims
            gone = idle.pop(0)
            victims.append(gone)
            count -= 1
            free += int(gone.need_bytes or 0)

    def _roomy(self, model, plan, giving=0):
        """The plan a model is loaded with when memory is plentiful (2.51.0, setting `spare_slots`): one more
        reply slot than the request needs, so that a second run can start on the model at once instead of
        waiting for the first. A slot costs its context memory and nothing else (the weights are loaded once).
        Idle models are not unloaded for it, and a gigabyte stays free."""
        spare = max(0, min(4, int(self.db.setting("spare_slots", 1) or 0)))
        slots = min(8, int(plan.get("parallel") or 1) + spare)
        if not spare or slots <= int(plan.get("parallel") or 1):
            return plan
        roomy = {**plan, "parallel": slots}
        free = self._free_now() + int(giving)
        if self._need_bytes(model, roomy) + 2**30 <= free * 0.9:
            return roomy
        return plan

    @asynccontextmanager
    async def lease(self, model_id, compute=None, on_wait=None, overrides=None, as_loaded=False, owner=None,
                    need=None):
        """Use a model for the duration of a block; yields its Server. Loads it if needed (alongside the models
        already loaded when memory allows), otherwise waits for a busy model to finish. Online models
        ("cloud:…") are leased from cloud.Cloud: nothing to load.
        as_loaded: small background work (learning from a chat) uses the model the way it is loaded right now
        instead of reloading it with its full settings; if it is not loaded, it gets a small context.
        2.55.0: a model is loaded once and everything that uses it shares it: the weights, and one pool of
        context. A lease books the context its replies may fill (its `ctx`); it is let in when the pool holds
        that beside the leases already in, and waits its turn otherwise (first come, first served). The model is
        loaded again only when one reply needs more than the whole pool, or its settings changed, and then only
        once nobody is using it. owner: who is asking (a chat); it gets back the reply slot it used last.
        as_loaded uses a loaded model exactly as it is, whatever the settings say by now: it never loads a model
        that is loaded. need: the tokens small background work will fill (as_loaded only). Up to LIGHT_TOKENS it
        is let in at once and books nothing, so that learning from a chat neither waits behind the agents nor
        keeps one of them waiting; replies seldom fill what they booked, and that slack is what it uses."""
        if self.cloud is not None and str(model_id or "").startswith("cloud:"):
            async with self.cloud.lease(model_id, on_wait=on_wait) as server:
                yield server
            return
        model = self.db.get("models", model_id)
        if not model:
            raise RuntimeError_(f"Model {model_id!r} is not installed. Download it in Models.")
        plan, said, vision_off = None, None, False
        ticket = object()                                      # this lease's place in the model's queue
        small = int(need or 0)                                 # (`need` below is the bytes a load takes)

        def waiting(text):
            nonlocal said
            if on_wait and text != said:
                on_wait(text)
            said = text

        # 2.51.0: what to do is decided under the lock; unloading and loading happen outside it, so that a model
        # that takes a minute to load does not make every other request wait, and several models unload at once.
        try:
            while True:
                ending, load, need, giving = [], None, 0, 0
                async with self.cond:
                    # decided again after every wait (2.55.0): what is loaded and the settings may have changed
                    current = self.servers.get(model_id)
                    light = 0
                    if as_loaded and overrides is None and current and current.alive:
                        plan = dict(current.plan)              # as it is loaded: never a reason to load it again
                        if current.pooled and 0 < small <= LIGHT_TOKENS:
                            light = max(1024, -(-small // 1024) * 1024)
                    elif as_loaded and overrides is None:
                        plan = self.plan(model, compute, self.fit(model_id, 8192, 1))
                    else:
                        plan = self.plan(model, compute, overrides)
                    if vision_off:
                        plan = {**plan, "mmproj": None}
                    if model_id in self.loading:                   # another request is loading this model: use that one
                        waiting(f"Waiting for {model_id} to finish loading…")
                        await self.cond.wait()
                        continue
                    server = self.servers.get(model_id)
                    if server and not server.alive:
                        ending.append(self._drop(server))
                        server = None
                    if server and server.pooled and getattr(server, "background", False) and not as_loaded \
                            and server.users == 0 and server.serves(plan) \
                            and pool_tokens(self._roomy(model, plan, int(server.need_bytes or 0))) > server.pool:
                        # loaded by background work for itself (a small pool) and idle: a run loads it with the
                        # room a run is given; nothing a chat would come back to is lost
                        giving = int(server.need_bytes or 0)
                        ending.append(self._drop(server))
                        server = None
                    if server and server.serves(plan):
                        under = self._held(server) if server.pooled else None
                        if under and under[3] is not asyncio.current_task():
                            holder = server.join(under[3])     # started by a lease-holder that waits for it
                            self.last_server = server
                            break
                        if light:                              # small background work: at once, nothing booked
                            holder = server.hold(light=True)
                            self.last_server = server
                            break
                        if not server.pooled or self._admit(server, int(plan["ctx"]), ticket):
                            holder = server.hold(int(plan["ctx"]), owner)
                            self.last_server = server
                            if not as_loaded:
                                server.background = False      # a run's conversation is in it now
                            break
                        runs = server.users
                        waiting(f"Waiting for room on {model_id}: {runs} run{'s are' if runs != 1 else ' is'} using "
                                f"{server.in_use:,} of its {server.pool:,} tokens of context; this needs "
                                f"{int(plan['ctx']):,}…")
                        await self.cond.wait()
                        continue
                    giving = giving if server is None else 0
                    if server and server.users == 0:
                        giving = int(server.need_bytes or 0)
                        ending.append(self._drop(server))          # same model, different settings: restart it
                        server = None
                    if not server:
                        want = plan if as_loaded else self._roomy(model, plan, giving)
                        need = self._need_bytes(model, want)
                        fits, victims = self._room(need, giving)
                        if not fits and want is not plan:          # no room for the spare slot after all
                            want, need = plan, self._need_bytes(model, plan)
                            fits, victims = self._room(need, giving)
                        ending += [self._drop(v) for v in victims]
                        if fits:
                            load = want
                            self.loading[model_id] = want
                            self.reserved += need
                    if load is None and not ending:
                        if server and server.pooled and server.matches({**server.plan, **{
                                k: plan.get(k) for k in PLAN_KEYS if k not in ("ctx", "parallel")}}):
                            # loaded and in use, and one reply of this request needs more than its whole pool
                            waiting(f"Waiting for {model_id}: it is in use with {server.pool:,} tokens of context; "
                                    f"this needs {plan['ctx']:,}, so it loads again once it is free…")
                        elif server:                               # loaded, in use, and too small for this request
                            waiting(f"Waiting for {model_id}: it is in use with {server.plan['ctx']:,} tokens of context "
                                    f"and {server.plan['parallel']} reply slot(s); this needs {plan['ctx']:,} and "
                                    f"{plan['parallel']}…")
                        else:
                            busy = ", ".join(s.model_id for s in self.servers.values() if s.users) or "another task"
                            waiting(f"Waiting for memory: {busy} is busy…")
                        await self.cond.wait()
                        continue
                # outside the lock: models unload (at the same time), then this one loads
                try:
                    await self._end_all(ending)
                    if load is not None:
                        if (self.servers or len(self.loading) > 1) and need > (self._free_now() + need) * 0.9:
                            continue                               # unloading gave back less than counted: decide again
                        try:
                            server = await self._start(model, load)
                            server.fitted = bool(overrides and "ctx" in overrides)   # sized for a run, not by its setting
                            server.background = bool(as_loaded)                      # loaded by background work (2.55.0)
                        except RuntimeError_:
                            if not load.get("mmproj"):
                                raise
                            # the vision part does not load with this build or model: run without it, say so
                            settings = {**(model.get("settings") or {}), "vision": False,
                                        "vision_error": self.status.get("error") or "the vision part could not be loaded"}
                            self.db.update("models", model_id, {"settings": settings})
                            self.bus.publish("models_changed")
                            if on_wait:
                                on_wait("The model's vision part could not be loaded; continuing without vision")
                            vision_off = True
                finally:
                    if load is not None:
                        self.loading.pop(model_id, None)
                        self.reserved = max(0, self.reserved - need)
                    self._wake()
        finally:
            queue = self.queues.get(model_id) or []
            if ticket in queue:                                # stopped or failed while it waited: the next one is up
                queue.remove(ticket)
                self._wake()
        room = server.booked.get(server.guests.get(holder, holder)) or (light or None)
        slot = SLOT.set((server, server.slots[holder], room, holder) if holder in server.slots else None)
        token = ACTIVE.set(server)
        try:
            server.last_used = self.last_used = time.monotonic()
            yield server
        finally:
            server.let_go(holder)             # first: nothing below may stop the model being released
            server.last_used = self.last_used = time.monotonic()
            try:
                ACTIVE.reset(token)
                SLOT.reset(slot)
            except ValueError:                # released from another task's context
                ACTIVE.set(None)
                SLOT.set(None)
            async with self.cond:
                self.cond.notify_all()

    def _admit(self, server, need, ticket):
        """Whether a lease may use a pooled model now: there is room for it, and nobody has waited longer."""
        queue = self.queues.setdefault(server.model_id, [])
        if asyncio.current_task() in server.booked or asyncio.current_task() in server.guests:
            return True
        if (not queue or queue[0] is ticket) and server.admits(need):
            if ticket in queue:
                queue.remove(ticket)
            return True
        if ticket not in queue:
            queue.append(ticket)
        return False

    @staticmethod
    def _held(server):
        """(server, slot, room, task) of the lease this context works under on `server`, or None. Contexts are
        copied into the tasks a lease-holder starts, so on a pooled model the lease counts only while the task
        that took it still holds it."""
        held = SLOT.get()
        if not held or held[0] is not server:
            return None
        if getattr(server, "pooled", False) and not (len(held) > 3 and held[3] in server.holders):
            return None
        return held

    @staticmethod
    def slot_for(server):
        """The reply slot the lease held in this context works on, or None (a model with one slot, an online
        model, or a lease that found every slot taken)."""
        held = Runtime._held(server)
        if held and pool_slots(getattr(server, "plan", {})) > 1:
            return held[1]
        return None

    @staticmethod
    def limit_for(server):
        """Tokens of a pooled model's context that the lease held in this context may fill (what it booked), or
        None. The model server would let one reply fill the whole pool, so the limit is kept here (LLM._stream)."""
        held = Runtime._held(server)
        if held and getattr(server, "pooled", False):
            return held[2]
        return None

    @contextlib.contextmanager
    def walk_in(self, server):
        """A model call made under no lease (2.55.0, a pooled model): it books a share of the pool for as long
        as it lasts when there is room and nobody waits, so that the leases that follow count it. It never
        waits: whoever started it may hold a lease and be waiting for it."""
        if not getattr(server, "pooled", False) or self._held(server) or asyncio.current_task() in server.holders \
                or self.queues.get(server.model_id) or not server.admits(min(int(server.plan["ctx"]), server.pool)):
            yield
            return
        holder = server.hold(min(int(server.plan["ctx"]), server.pool))
        token = SLOT.set((server, server.slots[holder], server.booked.get(holder), holder))
        try:
            yield
        finally:
            server.let_go(holder)
            with contextlib.suppress(ValueError):
                SLOT.reset(token)
            self._wake()

    def active(self):
        """The server leased by the current task, else the most recently used one."""
        server = ACTIVE.get()
        if server and server.alive:
            return server
        if self.last_server and self.last_server.alive:
            return self.last_server
        return next((s for s in self.servers.values() if s.alive), None)

    @property
    def users(self):
        return sum(s.users for s in self.servers.values())

    @property
    def current(self):
        s = self.active()
        return s.current if s else None

    @property
    def base_url(self):
        s = self.active()
        if not s:
            raise RuntimeError_("No model is loaded")
        return s.base_url

    @property
    def headers(self):
        return {"Authorization": f"Bearer {self.api_key}"}

    def is_loaded(self, model_id):
        return model_id in self.servers

    def cache_ram_mb(self):
        """Memory for llama-server's cache of prompts it has read (several prompts stay ready, e.g. the planner's
        and the agents'). 'prompt_cache_mb' in Settings, or about 5% of the computer's memory (256 MB to 2 GB)."""
        value = self.db.setting("prompt_cache_mb", None)
        if value not in (None, "", "auto"):
            return max(0, int(value))
        import psutil
        return int(max(256, min(2048, psutil.virtual_memory().total / 2**20 * 0.05)))

    # ------------------------------------------------------------------ memory-first loading (2.5.0)
    def ceiling(self, model_id):
        """The largest context a run may use for this model: the context the user set for it."""
        model = self.db.get("models", model_id) or {}
        return int((model.get("settings") or {}).get("ctx") or self.db.setting("default_ctx", 8192))

    def trained_ctx(self, model_id):
        """The longest context the model was trained for (from its file), or 0 when unknown."""
        model = self.db.get("models", model_id) or {}
        try:
            meta = self._meta(model) or {}
        except Exception:
            meta = model.get("meta") or {}
        for key, value in (meta or {}).items():
            if str(key).endswith(".context_length"):
                try:
                    return int(value)
                except (TypeError, ValueError):
                    return 0
        return 0

    def size_for(self, model_id, need_tokens):
        """2.26.0: the context a chat is loaded with when it needs more than the model's own setting. The smallest
        step that holds the need, up to what the model was trained for, and only as large as memory allows now
        (what is free plus what idle models would give back). None: the model's own setting is enough, or nothing
        larger fits."""
        base = self.ceiling(model_id)
        if need_tokens <= base:
            return None
        trained = self.trained_ctx(model_id) or 32768
        steps = [c for c in CTX_STEPS if base < c <= trained]
        want = next((c for c in steps if c >= need_tokens), steps[-1] if steps else None)
        while want:
            over = {"ctx": want, "parallel": 1}
            m = self.memory(model_id, over)
            if m["need"] <= m["free"] + m["reclaimable"]:
                return over
            smaller = [c for c in steps if c < want]
            want = smaller[-1] if smaller else None
        return None

    def fit(self, model_id, need_tokens, parallel=1, top=None):
        """Settings for loading a model for a run that needs `need_tokens` of context per reply: the smallest
        step that holds it (never more than the user's own setting, or `top` when the run had to grow past it),
        and only as many reply slots as the run uses. A model that is already loaded a little larger is kept as
        it is, so it is not loaded twice."""
        top = max(self.ceiling(model_id), int(top or 0))
        want = next((c for c in CTX_STEPS if c >= need_tokens), CTX_STEPS[-1])
        want = max(min(want, top), min(4096, top))
        parallel = max(1, int(parallel or 1))
        s = self.servers.get(model_id)
        # (a pooled model serves any reply that fits its pool, so a run books what it needs and no more: 2.55.0)
        if s and s.alive and not s.pooled and int(s.plan.get("parallel") or 1) >= parallel \
                and want <= int(s.plan.get("ctx") or 0) <= want * 2:
            want = int(s.plan["ctx"])
        return {"ctx": want, "parallel": parallel}

    def slots_for(self, model_id, need_tokens, want, top=None):
        """2.31.0: how many reply slots (steps at the same time) this model can be loaded with for a run whose
        replies need `need_tokens` each: at most `want`, and only as many as memory holds now (what is free plus
        what idle models would give back), leaving a margin. Each slot has its own context (KV cache); the model's
        weights are loaded once, which is what makes this the cheap way to run agents side by side."""
        want = max(1, int(want or 1))
        margin = 1.0 * 2**30
        for n in range(want, 1, -1):
            over = self.fit(model_id, need_tokens, n, top=top)
            m = self.memory(model_id, over)
            if m["need"] + margin <= m["free"] + m["reclaimable"]:
                return n
        return 1

    def pool_holds(self, model_id, need_tokens, top=None):
        """2.55.0: how many replies of `need_tokens` each the model holds at the same time as it is loaded now,
        or None when it is not loaded with one pool of context (or one such reply does not fit it). A run shares
        the loaded model as it is: it is not loaded again for a wider team."""
        s = self.servers.get(model_id)
        if not (s and s.alive and s.pooled):
            return None
        share = self.fit(model_id, need_tokens, 1, top=top)["ctx"]
        return max(1, min(s.pool // share, s.n_slots)) if share <= s.pool else None

    def keep(self, model_id, need_tokens):
        """A model that a run loaded with a smaller context stays as it is for the chats that follow, as long as
        it is large enough for them: no reload back to the full setting until something needs it."""
        s = self.servers.get(model_id)
        if s and s.alive and getattr(s, "fitted", False) and int(s.plan.get("ctx") or 0) >= need_tokens:
            return {"ctx": s.plan["ctx"], "parallel": s.plan["parallel"]}
        if s and s.alive and getattr(s, "fitted", False) and s.pooled and s.pool >= need_tokens:
            # 2.55.0: larger than one share of the pool the run left, and still inside the pool
            step = next((c for c in CTX_STEPS if c >= need_tokens), s.pool)
            return {"ctx": min(step, s.pool), "parallel": s.plan["parallel"]}
        return None

    def need_for(self, model_id, overrides=None):
        """Bytes of memory this model needs when loaded with these settings (0 for online or unknown models)."""
        model = self.db.get("models", model_id) if model_id else None
        if not model:
            return 0
        try:
            return self._need_bytes(model, self.plan(model, None, overrides))
        except Exception:
            return 0

    def memory(self, model_id=None, overrides=None):
        """Free memory now, what idle models would give back, and what loading `model_id` would take."""
        idle = sum(s.need_bytes for s in self.servers.values() if s.users == 0 and s.model_id != model_id)
        loaded = self.servers.get(model_id) if model_id else None
        need = 0
        # 2.51.0: loaded large enough counts as loaded (Server.serves): nothing more is needed for it
        same = bool(loaded and loaded.alive and all(int(loaded.plan.get(k) or 0) >= int(v or 0)
                                                    for k, v in (overrides or {}).items() if k in ("ctx", "parallel")))
        if loaded and loaded.alive and loaded.pooled:          # 2.55.0: one reply that fits the pool is served
            same = int((overrides or {}).get("ctx") or 0) <= loaded.pool
        if model_id and not same:
            need = self.need_for(model_id, overrides)
            if loaded and loaded.users == 0:
                idle += loaded.need_bytes            # it restarts with the new settings: its memory comes back
        return {"free": self._free_bytes(), "reclaimable": idle, "need": need}

    async def release(self, only=None, keep=()):
        """Unload idle models now (those in `only`, or all), except the ones in `keep`. Returns what was unloaded."""
        gone, ending = [], []
        async with self.cond:
            for s in list(self.servers.values()):
                if s.users == 0 and s.model_id not in keep and (only is None or s.model_id in only):
                    ending.append(self._drop(s))
                    gone.append(s.model_id)
        await self._end_all(ending)                # their memory is back when this returns
        if gone:
            self._wake()
        return gone

    async def restart(self, server):
        """Stop a model server that no longer answers; the next lease loads a fresh one. A server other replies
        still use is left alone unless its process has died."""
        async with self.cond:
            if not (self.servers.get(server.model_id) is server and (server.users <= 0 or not server.alive)):
                return False
            proc = self._drop(server)
        await self._end(proc)
        self._wake()
        return True

    def holders_of(self, model_id=None):
        """The tasks using a model (or any model) right now."""
        targets = [self.servers[model_id]] if model_id and model_id in self.servers else \
            list(self.servers.values()) if not model_id else []
        return [t for s in targets for t in s.holder_tasks()]

    async def unload(self, model_id=None):
        async with self.cond:
            targets = [self.servers[model_id]] if model_id and model_id in self.servers else \
                list(self.servers.values()) if not model_id else []
            if any(s.users for s in targets):
                raise RuntimeError_("The model is in use by a chat or task right now")
            ending = [self._drop(s) for s in targets]
        await self._end_all(ending)
        self._wake()

    async def idle_watch(self):
        """Unload models after the configured idle time to give memory back."""
        while True:
            await asyncio.sleep(30)
            minutes = float(self.db.setting("unload_after_minutes", 20) or 0)
            if not minutes:
                continue
            async with self.cond:
                ending = [self._drop(s) for s in list(self.servers.values())
                          if s.users == 0 and time.monotonic() - s.last_used > minutes * 60]
            await self._end_all(ending)
            if ending:
                self._wake()

    async def shutdown(self):
        await self._stop()
