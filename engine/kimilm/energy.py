"""What work costs in energy, heat and environment (2.60.0), beside its tokens.

A token is not an amount of work: a token of a small model and one of a large model differ by orders of magnitude,
and so do a token read and a token written. Joules can be compared. This module gives every model call, and every
piece of KimiLM's work (a reply, a picture, a podcast, a trigger's run), the energy it took.

**What is measured** (`source`), best first; a scope never mixes with another in a comparison:
  components  the processor's own meter (RAPL: package, and memory where it has one) and graphics cards that report
              their power. On KimiOS 0.21.0 joules counted by the chip (`counter`); with an older KimiOS its watts
              times time (`power`). Not in it: screen, drives, fans, losses in the power supply.
  whole       the whole computer: a smart plug (`energy_meter_url`), the battery while it discharges, or the
              processor's platform meter. Kept beside the components, never added to them.
  estimate    only when the user gave the processor's rated watts (`energy_cpu_watts`) and nothing can be measured.
Nothing is made up: with none of these there is no number. Online models have none; their providers do not say.

**How it is given to a call.** Each reading (one a second) is an interval with an energy E. A call has the part of
it that it overlaps. Three amounts are kept:
  gross   E of the time the call took: what the components used, whoever used it. In the readings where it began
          and ended, the time outside it counts as resting
  net     (E − resting power × time) × the share of the processor's (or card's) work done by the call's model
          server: what the work added. The resting power is the median of readings while the computer does nothing
  whole   the same as gross, from the whole computer's meter
Reading and writing are kept apart (they end and begin at the first word). Calls at the same time share an interval
and are marked (`alone` = 0). The ends of a call fall inside an interval, so a short call is uncertain: `samples`.

**Heat.** Every joule ends as heat in the room. Kept per call: the processor's temperature at the start, on average
and at most, seconds slowed down for heat, fan speed, and the room's temperature when it is known (`energy_ambient`:
a sensor, a number, or the weather outside, which is said to be that). From long calls: the thermal resistance
R = (processor − room) / power, in °C per watt. The processor must stay under its limit, so a room one degree
warmer takes 1/R watts from what it can do without slowing down. That is the environment's part in the cost.

**Environment.** cooling: in an open room nothing is added; with air conditioning energy / COP; in a data centre
energy × (PUE − 1). Carbon: grams per kWh of the country's grid (`grid_carbon.json`) or the user's own figure.
These are factors on a measured energy, applied when a report is made, and each report says which were used."""
import asyncio
import json
import math
import random
import statistics
import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path

from .db import new_id

GRID = Path(__file__).with_name("grid_carbon.json")
RAPL = Path("/sys/class/powercap")
REST_SECONDS = 15            # nothing of KimiLM's for so long before a reading counts as resting
REST_CPU = 6.0               # % of the processor in use by anything, at most
REST_LEAST = 30              # readings before a resting power is believed
GOOD_SAMPLES = 3             # readings a call must span to be used in comparisons
LONG_CALL = 90               # seconds: long enough for the processor's temperature to settle
KWH = 3.6e6
DEFAULT_ENV = {"country": "", "g_per_kwh": None, "cooling": "open", "cop": 3.0, "pue": 1.5, "price": None, "currency": ""}
COOLING = {"open": "An open room: no cooling is added", "aircon": "An air-conditioned room", "datacentre": "A data centre"}

COLUMNS = ("e_read_j", "e_write_j", "g_read_j", "g_write_j", "e_whole_j", "e_whole_scope", "e_read_s", "e_write_s", "e_rest_w",
           "e_share", "e_source", "e_scope", "e_samples", "e_alone", "temp_start", "temp_mean", "temp_max", "throttled_s",
           "fan_rpm", "ambient_c", "ambient_source")


def grid():
    try:
        return json.loads(GRID.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"countries": {}, "about": "", "source": ""}


def _r(x, n=3):
    return None if x is None else round(float(x), n)


class Mean:
    """An average weighted by time, with the largest value."""
    def __init__(self):
        self.sum = self.time = 0.0
        self.top = None

    def add(self, v, dt):
        if v is None or dt <= 0:
            return
        self.sum += v * dt
        self.time += dt
        self.top = v if self.top is None else max(self.top, v)

    @property
    def mean(self):
        return self.sum / self.time if self.time else None


class Work:
    """What one call or one job has taken so far."""
    def __init__(self, start):
        self.start, self.first, self.end = start, None, None
        self.g = {"read": 0.0, "write": 0.0}
        self.n = {"read": 0.0, "write": 0.0}
        self.s = {"read": 0.0, "write": 0.0}
        self.whole, self.whole_s, self.whole_scope = 0.0, 0.0, None
        self.samples, self.alone, self.net_known = 0, True, True
        self.sources, self.scopes = set(), set()
        self.share, self.temp, self.fan, self.hot = Mean(), Mean(), Mean(), 0.0
        self.temp_start = None
        self.kept = 0                                   # readings since it ended

    def overlap(self, a, b):
        """Seconds of the interval a..b this work was reading, and writing."""
        end = min(b, self.end if self.end is not None else b)
        begin = max(a, self.start)
        if end <= begin:
            return 0.0, 0.0
        first = self.first if self.first is not None else math.inf
        return max(0.0, min(end, first) - begin), max(0.0, end - max(begin, first))


class Counter:
    """RAPL's own counters, where this user may read them (KimiOS's service does otherwise)."""
    def __init__(self, base=RAPL):
        self.zones = []
        try:
            for z in sorted(base.glob("intel-rapl:*")):
                name = (z / "name").read_text().strip()
                key = "psys" if name == "psys" else "dram" if name == "dram" else "package" if name.startswith("package") else None
                if key:
                    int((z / "energy_uj").read_text())   # (only root, on most systems)
                    self.zones.append((key, z, int((z / "max_energy_range_uj").read_text())))
        except (OSError, ValueError):
            self.zones = []
        self.last, self.total = {}, {}

    def read(self):
        for key, z, wrap in self.zones:
            try:
                now = int((z / "energy_uj").read_text())
            except (OSError, ValueError):
                continue
            before = self.last.get(z)
            self.last[z] = now
            if before is not None:
                self.total[key] = self.total.get(key, 0.0) + ((now - before) % wrap) / 1e6
            else:
                self.total.setdefault(key, 0.0)
        return dict(self.total) if self.zones else None


class Energy:
    def __init__(self, app):
        self.app, self.db = app, app.db
        self.lock = threading.RLock()
        self.calls, self.jobs = {}, {}
        self.done = []                                   # calls and jobs that ended and wait for the reading after it
        self.counter = Counter()
        self.last = None                                 # the reading before: {"t", "joules", "since"}
        self.quiet_since = time.time()
        self.resting = deque(maxlen=900)
        self.rest = self.db.setting("energy_rest", None) or {}
        self.rest_saved = 0.0
        self.asked = None                                # a resting power that is being measured on request
        self.meter_w = None                              # (time, watts) of the smart plug
        self.meter_error = ""
        self.room = None                                 # {"c", "humidity", "source", "t"}
        self.room_error = ""
        self.now = {}                                    # the last reading in watts, for the windows
        app.bus.taps.append(self.heard)

    @property
    def on(self):
        return bool(self.db.setting("energy_enabled", True)) and bool(self.db.setting("usage_enabled", True))

    # ---------------------------------------------------------------- calls (telemetry.call_*, from llm.py)
    def call_started(self, cid, server, ctx):
        with self.lock:
            w = self.calls[cid] = Work(time.time())
            w.model, w.job, w.row = getattr(server, "model_id", ""), (ctx or {}).get("job_id"), None
            self.quiet_since = time.time()

    def call_first(self, cid):
        w = self.calls.get(cid)
        if w is not None and w.first is None:
            w.first = time.time()

    def call_row(self, cid, row):
        with self.lock:
            w = self.calls.get(cid) or next((x for k, x in self.done if k == ("call", cid)), None)
            if w is not None:
                w.row = row

    def call_ended(self, cid):
        with self.lock:
            w = self.calls.pop(cid, None)
            self.quiet_since = time.time()
            if w is not None and self.running:
                w.end = time.time()
                self.done.append((("call", cid), w))

    @property
    def running(self):
        tele = getattr(self.app, "telemetry", None)
        return self.on and bool(tele and getattr(tele, "_thread", None))

    # ---------------------------------------------------------------- jobs (the bus)
    def heard(self, event):
        if event.get("kind") != "job" or not event.get("id"):
            return
        jid, status = event["id"], event.get("status")
        with self.lock:
            if status in ("running", "waiting"):
                w = self.jobs.get(jid)
                if w is None and status == "running" and self.running:
                    w = self.jobs[jid] = Work(time.time())
                    w.first, w.title, w.kind, w.chat = math.inf, event.get("title"), event.get("job_kind"), event.get("chat_id")
                    w.model_j, w.waiting = 0.0, False
                if w is not None:
                    w.waiting = status == "waiting"          # for a person: the computer does nothing for it
                self.quiet_since = time.time()
            elif status in ("done", "failed", "cancelled"):
                w = self.jobs.pop(jid, None)
                self.quiet_since = time.time()
                if w is not None:
                    w.end, w.status = time.time(), status
                    self.done.append((("job", jid), w))

    # ---------------------------------------------------------------- one reading (the telemetry thread)
    def joules(self, s, kos):
        """Counters, or watts to be multiplied: (time of the reading, {part: joules so far}, {part: watts}, since)."""
        have, watts, since = None, {}, ""
        t = s["t"]
        if kos:
            t = float(kos.get("t") or t)
            e = kos.get("energy") or {}
            if "package_j" in e:
                have, since = {k[:-2]: float(v) for k, v in e.items() if k.endswith("_j")}, str(e.get("since"))
            else:
                for part, key in (("package", "power_cpu_w"), ("dram", "power_dram_w"), ("psys", "power_platform_w")):
                    if kos.get(key) is not None:
                        watts[part] = float(kos[key])
        if have is None and not watts:
            have = self.counter.read()
        cards = [g for g in s.get("gpus") or [] if g.get("power_w") is not None and self.separate(g)]
        if cards:
            watts["card"] = sum(float(g["power_w"]) for g in cards)
        rated = self.db.setting("energy_cpu_watts", None)
        if have is None and "package" not in watts and rated and s.get("cpu") is not None:
            watts["estimate"] = float(rated) * float(s["cpu"]) / 100
        if s.get("power_w") is not None:
            watts["battery"] = float(s["power_w"])
        if self.meter_w and time.time() - self.meter_w[0] < 15:
            watts["plug"] = self.meter_w[1]
        return t, have, watts, since

    def separate(self, g):
        """A card of its own: an integrated one is inside the processor's figure already."""
        if g.get("source") == "nvidia-smi":
            return True
        info = [x for x in (self.app.telemetry.info.get("gpus") or [])]
        return bool(info) and not any(x.get("integrated") for x in info)

    def tick(self, s, kos=None):
        """One reading of the computer. Never raises: statistics must not end the telemetry."""
        if not self.on:
            with self.lock:
                self.calls.clear(), self.jobs.clear(), self.done.clear()
            self.last = None
            return
        t, have, watts, since = self.joules(s, kos)
        with self.lock:
            before, self.last = self.last, {"t": t, "have": have, "since": since}
            if before is None or t <= before["t"]:
                self.last = before if before is not None and t <= before["t"] else self.last
                return
            dt = t - before["t"]
            whole_gap = dt > 10                              # the computer slept, or the service was away
            parts, source = {}, None
            if have is not None and before.get("have") is not None and since == before.get("since"):
                parts = {k: v - before["have"].get(k, v) for k, v in have.items()}
                source = "counter"
            for k, w in watts.items():
                if k not in parts:
                    parts[k] = w * dt
            comp = [k for k in ("package", "dram", "card") if k in parts and parts[k] >= 0]
            if "package" in comp:
                scope, source = "+".join(comp), source if source and "package" in (have or {}) else "power"
            elif "estimate" in parts:
                comp, scope, source = ["estimate"] + (["card"] if "card" in comp else []), "estimate", "estimate"
            elif comp:
                scope, source = "+".join(comp), "power"        # a graphics card alone
            else:
                scope = source = None
            E = sum(parts[k] for k in comp) if scope and not whole_gap else None
            who = next((k for k in ("plug", "battery", "psys") if k in parts), None)
            W = parts[who] if who and not whole_gap else None
            self.now = {"t": t, "watts": _r(E / dt, 2) if E is not None else None, "scope": scope, "source": source,
                        "whole_watts": _r(W / dt, 2) if W is not None else None, "whole_scope": who,
                        "parts": {k: _r(v / dt, 2) for k, v in parts.items()}}
            self.share_out(before["t"], t, dt, E, W, who, scope, source, s)
            self.watch_rest(t, E, dt, scope, s)
            ended, self.done = [x for x in self.done if x[1].end <= t], [x for x in self.done if x[1].end > t]
            later = []
            for key, w in ended:
                if key[0] == "call" and w.row is None and w.kept < 3:
                    w.kept += 1                              # its row is being written this moment
                    later.append((key, w))
                else:
                    self.settle(key, w)
            self.done += later

    def rest_w(self, scope):
        r = self.rest
        return float(r["watts"]) if r.get("scope") == scope and r.get("watts") is not None else None

    def share_out(self, a, b, dt, E, W, who, scope, source, s):
        cpu, mine = float(s.get("cpu") or 0), float(s.get("kimilm_cpu") or 0)
        gpu, gpu_mine = s.get("gpu"), s.get("kimilm_gpu")
        part = lambda x, whole: 0.0 if not x else min(1.0, float(x) / max(float(whole or 0), float(x)))     # noqa: E731
        by_card = part(gpu_mine, gpu) if gpu_mine is not None and (gpu or 0) > 3 else 0.0
        rest = self.rest_w(scope) if scope else None
        room = self.room or {}
        active = [(w, *w.overlap(a, b)) for w in [*self.calls.values(), *[w for k, w in self.done if k[0] == "call"]]]
        active = [(w, r, z) for w, r, z in active if r + z > 0]
        total = sum(r + z for _, r, z in active)
        crowd = max(1.0, total / dt)
        # An interval in which a call began or ended: the rest of it the computer was resting, so what is above the
        # resting power is all of the working part. Spreading the interval evenly made long calls 9 % too cheap and
        # calls of a second 40 % (measured against a known meter with llama.cpp).
        busy = 0.0
        at = a
        for x, y in sorted((max(a, w.start), min(b, w.end if w.end is not None else b)) for w, _, _ in active):
            busy += max(0.0, y - max(x, at))
            at = max(at, y)
        above = max(0.0, E - rest * dt) if E is not None and rest is not None else None
        given_g = given_n = 0.0
        to_job = {}
        for w, r, z in active:
            took = r + z
            if len(active) > 1:
                w.alone = False
            share = max(part((s.get("models") or {}).get(w.model, {}).get("cpu"), cpu), by_card)
            self.climate(w, s, room, took)
            if W is not None:
                w.whole += W * took / dt / crowd
                w.whole_s += took
                w.whole_scope = who if w.whole_scope in (None, who) else "mixed"
            if E is None:
                continue
            w.samples += 1
            w.sources.add(source), w.scopes.add(scope)
            w.share.add(share, took)
            for phase, sec in (("read", r), ("write", z)):
                g = E * sec / dt / crowd if above is None else (above + rest * busy) * sec / total
                w.g[phase] += g
                w.s[phase] += sec
                given_g += g
                if rest is None:
                    w.net_known = False
                else:
                    n = above * sec / total * share
                    w.n[phase] += n
                    given_n += n
                    if w.job:
                        to_job[w.job] = to_job.get(w.job, 0.0) + n
        # what KimiLM did besides the calls (tools, loading a model, pictures, sound) goes to the jobs at work
        jobs = [(k, w, sum(w.overlap(a, b))) for k, w in [*self.jobs.items(), *[(k[1], w) for k, w in self.done if k[0] == "job"]]
                if not getattr(w, "waiting", False)]
        jobs = [(k, w, o) for k, w, o in jobs if o > 0]
        if not jobs:
            return
        extra = 0.0
        if E is not None and rest is not None:
            extra = max(0.0, above * max(part(mine, cpu), by_card) - given_n)
        idle_jobs = [x for x in jobs if x[0] not in to_job] or jobs
        spread = sum(o for _, _, o in idle_jobs)
        together = max(1.0, sum(o for _, _, o in jobs) / dt)
        for k, w, o in jobs:
            self.climate(w, s, room, o)
            w.s["write"] += o
            if W is not None:
                w.whole += W * o / dt / together
                w.whole_s += o
                w.whole_scope = who if w.whole_scope in (None, who) else "mixed"
            if E is None:
                continue
            w.samples += 1
            w.sources.add(source), w.scopes.add(scope)
            w.g["write"] += E * o / dt / together
            if rest is None:
                w.net_known = False
                continue
            w.model_j += to_job.get(k, 0.0)
            w.n["write"] += to_job.get(k, 0.0) + (extra * o / spread if any(k == x[0] for x in idle_jobs) else 0.0)

    @staticmethod
    def climate(w, s, room, took):
        temp = s.get("temp_cpu")
        if w.temp_start is None and temp is not None:
            w.temp_start = temp
        w.temp.add(temp, took)
        w.fan.add(s.get("fan_rpm"), took)
        w.hot += took if s.get("throttled") else 0.0
        w.room = room

    # ---------------------------------------------------------------- resting power
    def watch_rest(self, t, E, dt, scope, s):
        if E is None or scope == "estimate":
            return
        still = not self.calls and not [w for w in self.jobs.values() if not w.waiting] and t - self.quiet_since > REST_SECONDS
        if not still or float(s.get("cpu") or 0) > REST_CPU or float(s.get("gpu") or 0) > 5:
            return
        if self.resting and self.resting[-1][1] != scope:
            self.resting.clear()
        self.resting.append((E / dt, scope))
        if len(self.resting) < REST_LEAST:
            return
        if t - self.rest_saved < 60 and self.rest.get("scope") == scope:
            return
        v = sorted(x[0] for x in self.resting)
        first = self.rest.get("scope") != scope
        self.rest = {"watts": round(statistics.median(v), 3), "low": round(v[len(v) // 10], 3), "high": round(v[-1 - len(v) // 10], 3),
                     "readings": len(v), "scope": scope, "t": t}
        self.rest_saved = t
        self.db.set_setting("energy_rest", self.rest)
        if first:
            self.fill_net(scope)

    def fill_net(self, scope):
        """Calls and work measured before the resting power was known: net from what was kept of them."""
        w = self.rest["watts"]
        since = time.time() - 14 * 86400
        self.db.run("UPDATE model_calls SET e_rest_w=?, e_read_j=(g_read_j-?*e_read_s)*e_share, e_write_j=(g_write_j-?*e_write_s)*e_share "
                    "WHERE e_scope=? AND e_rest_w IS NULL AND e_share IS NOT NULL AND ts>=?", (w, w, w, scope, since))

    # ---------------------------------------------------------------- writing it down
    @staticmethod
    def values(w):
        one = lambda x: next(iter(x)) if len(x) == 1 else ("mixed" if x else None)      # noqa: E731
        measured = bool(w.samples)
        room = getattr(w, "room", None) or {}
        took = w.s["read"] + w.s["write"]
        return {"measured": measured, "source": one(w.sources), "scope": one(w.scopes), "samples": w.samples,
                "net": w.net_known and measured, "seconds": took,
                "whole_j": _r(w.whole) if w.whole_scope and w.whole_s > 0.8 * (w.end - w.start) else None, "whole_scope": w.whole_scope,
                "temp_start": _r(w.temp_start, 1), "temp_mean": _r(w.temp.mean, 1), "temp_max": _r(w.temp.top, 1),
                "throttled_s": _r(w.hot, 1), "fan_rpm": _r(w.fan.mean, 0), "ambient_c": _r(room.get("c"), 1),
                "ambient_source": room.get("source")}

    def settle(self, key, w):
        v = self.values(w)
        climate = [v[k] for k in ("temp_start", "temp_mean", "temp_max", "throttled_s", "fan_rpm", "ambient_c", "ambient_source")]
        try:
            if key[0] == "call":
                if w.row is None or (not v["measured"] and v["whole_j"] is None and v["temp_mean"] is None):
                    return
                net = v["net"]
                rest = self.rest_w(v["scope"]) if net else None
                self.db.run("UPDATE model_calls SET " + ", ".join(f"{c}=?" for c in COLUMNS) + " WHERE id=?", (
                    _r(w.n["read"]) if net else None, _r(w.n["write"]) if net else None,
                    _r(w.g["read"]) if v["measured"] else None, _r(w.g["write"]) if v["measured"] else None, v["whole_j"], v["whole_scope"],
                    _r(w.s["read"]), _r(w.s["write"]), rest, _r(w.share.mean), v["source"], v["scope"], v["samples"], int(w.alone),
                    *climate, w.row))
                return
            jid = key[1]
            if w.end - w.start < 1 and not v["measured"]:
                return
            self.db.run("INSERT OR REPLACE INTO work_energy (job_id, kind, title, chat_id, status, ts, day, seconds, net_j, model_j, gross_j, "
                        "whole_j, whole_scope, source, scope, samples, temp_start, temp_mean, temp_max, throttled_s, fan_rpm, ambient_c, "
                        "ambient_source) VALUES (" + ",".join("?" * 23) + ")", (
                            jid, w.kind, str(w.title or "")[:200], w.chat, w.status, w.start,
                            datetime.fromtimestamp(w.start).strftime("%Y-%m-%d"), _r(w.s["write"], 1),
                            _r(w.n["write"]) if v["net"] else None, _r(w.model_j) if v["net"] else None,
                            _r(w.g["write"]) if v["measured"] else None, v["whole_j"], v["whole_scope"], v["source"], v["scope"],
                            v["samples"], *climate))
            if w.chat and v["measured"]:
                self.tell_reply(jid, w, v)
        except Exception as exc:                          # noqa: BLE001 — a closed database, a row that was cleared
            self.app.log(f"energy: {type(exc).__name__}: {exc}")

    def tell_reply(self, jid, w, v):
        """The energy of a reply, with the reply (shown under it)."""
        for m in self.db.all("SELECT id, meta_json FROM messages WHERE chat_id=? AND role='assistant' ORDER BY created DESC, rowid DESC LIMIT 3",
                             (w.chat,)):
            meta = m.get("meta") or {}
            if meta.get("job_id") == jid:
                meta.setdefault("stats", {})["energy"] = {
                    "net_j": _r(w.n["write"], 1) if v["net"] else None, "gross_j": _r(w.g["write"], 1), "source": v["source"],
                    "scope": v["scope"], "temp_max": v["temp_max"], "throttled_s": v["throttled_s"]}
                self.db.update("messages", m["id"], {"meta": meta})
                self.app.bus.publish_threadsafe("chat", chat_id=w.chat, type="energy", message_id=m["id"], energy=meta["stats"]["energy"])
                return

    # ---------------------------------------------------------------- the smart plug and the room
    async def loop(self):
        """Reads what needs a network or a device: the plug every 2 seconds, the room every minute."""
        room_at = 0.0
        while True:
            try:
                if self.on:
                    await self.read_plug()
                    if time.monotonic() >= room_at:
                        room_at = time.monotonic() + await self.read_room()
            except asyncio.CancelledError:
                raise
            except Exception as exc:                      # noqa: BLE001
                self.app.log(f"energy: {type(exc).__name__}: {exc}")
            await asyncio.sleep(2)

    async def read_plug(self, url=None, pick=None):
        """Watts from a smart plug or meter that answers with JSON (Shelly, Tasmota, Home Assistant…)."""
        asked = url is not None
        url = url if asked else str(self.db.setting("energy_meter_url", "") or "")
        pick = pick if asked else str(self.db.setting("energy_meter_pick", "") or "")
        if not url:
            self.meter_w, self.meter_error = None, ""
            return None
        import httpx
        from .triggers import as_data, number_of, picked
        try:
            async with httpx.AsyncClient(timeout=4, trust_env=False) as http:
                r = await http.get(url)
                r.raise_for_status()
            data = as_data(r.text)
            watts = number_of(picked(data, pick) if pick else data)
            if not 0 <= watts < 20000:
                raise ValueError(f"{watts:g} is not a power in watts")
        except (httpx.HTTPError, ValueError) as exc:
            if asked:
                raise ValueError(f"The meter could not be read: {str(exc)[:200] or type(exc).__name__}") from None
            self.meter_error = str(exc)[:200] or type(exc).__name__
            return None
        if not asked:
            self.meter_w, self.meter_error = (time.time(), watts), ""
        return watts

    async def read_room(self):
        """The room's temperature, from what the user chose. Returns the seconds until the next look."""
        a = self.db.setting("energy_ambient", None) or {}
        kind = a.get("source") or "none"
        try:
            if kind == "manual":
                self.room = {"c": float(a["c"]), "humidity": a.get("humidity"), "source": "given", "t": time.time()}
            elif kind == "device":
                c = await self.app.triggers.reading({"device": a["device"], "channel": a.get("channel") or "", "mode": "above"})
                c = float(c)
                if abs(c) > 200:                          # Linux sensors often answer in thousandths of a degree
                    c /= 1000
                self.room = {"c": c, "source": "sensor", "t": time.time()}
            elif kind == "place":
                import types
                from .tools.web import weather
                rows = json.loads(await weather(types.SimpleNamespace(app=self.app, progress=lambda *_a, **_k: None), a["place"], as_json=True))
                if rows[0].get("error"):
                    raise ValueError(rows[0]["error"])
                self.room = {"c": float(rows[0]["temperature"]), "humidity": rows[0].get("humidity_percent"), "source": "outdoors", "t": time.time()}
                self.room_error = ""
                return 1800
            else:
                self.room = None
            self.room_error = ""
        except Exception as exc:                          # noqa: BLE001
            self.room_error = str(exc)[:200] or type(exc).__name__
            if self.room and time.time() - self.room["t"] > 7200:
                self.room = None
            return 300
        return 60

    # ---------------------------------------------------------------- settings
    def env(self):
        e = {**DEFAULT_ENV, **(self.db.setting("energy_env", None) or {})}
        row = grid()["countries"].get(e["country"])
        g = e["g_per_kwh"]
        e["grams"] = float(g) if g not in (None, "") else (float(row[2]) if row else None)
        e["grams_from"] = "your own figure" if g not in (None, "") else (f"{row[0]}, {row[1]}" if row else None)
        e["overhead"] = 1 / float(e["cop"]) if e["cooling"] == "aircon" else float(e["pue"]) - 1 if e["cooling"] == "datacentre" else 0.0
        return e

    async def configure(self, data):
        if "enabled" in data:
            self.db.set_setting("energy_enabled", bool(data["enabled"]))
        if "meter_url" in data:
            url, pick = str(data.get("meter_url") or "").strip(), str(data.get("meter_pick") or "").strip()
            if url and not url.startswith(("http://", "https://")):
                raise ValueError("Give the meter's address, with http://")
            if url:
                await self.read_plug(url, pick)           # refused with the reason when it cannot be read
            self.db.set_setting("energy_meter_url", url)
            self.db.set_setting("energy_meter_pick", pick)
        if "cpu_watts" in data:
            w = data["cpu_watts"]
            if w not in (None, "", 0) and not 1 <= float(w) <= 1000:
                raise ValueError("The processor's rated power is between 1 and 1,000 watts")
            self.db.set_setting("energy_cpu_watts", float(w) if w not in (None, "", 0) else None)
        if "ambient" in data:
            a = data["ambient"] or {}
            if a.get("source") == "manual" and not -40 <= float(a.get("c") if a.get("c") not in (None, "") else 999) <= 60:
                raise ValueError("Give the room's temperature in °C")
            if a.get("source") == "device" and not a.get("device") or a.get("source") == "place" and not a.get("place"):
                raise ValueError("Choose the sensor, or name the place")
            self.db.set_setting("energy_ambient", a)
            await self.read_room()
        if "env" in data:
            e = {**DEFAULT_ENV, **(self.db.setting("energy_env", None) or {}), **{k: v for k, v in (data["env"] or {}).items() if k in DEFAULT_ENV}}
            if e["cooling"] not in COOLING:
                raise ValueError("Choose how the room is cooled")
            if not 0.5 <= float(e["cop"]) <= 20 or not 1 <= float(e["pue"]) <= 5:
                raise ValueError("COP is between 0.5 and 20, PUE between 1 and 5")
            if e["g_per_kwh"] not in (None, "") and not 0 <= float(e["g_per_kwh"]) <= 3000:
                raise ValueError("Grams of CO₂e per kWh are between 0 and 3,000")
            self.db.set_setting("energy_env", e)
        return self.status()

    def status(self):
        g = grid()
        s = self.db.setting
        return {"enabled": bool(s("energy_enabled", True)), "running": self.running, "now": self.now, "rest": self.rest or None,
                "resting_readings": len(self.resting), "resting_needed": REST_LEAST, "meter_url": s("energy_meter_url", ""),
                "meter_pick": s("energy_meter_pick", ""), "meter_watts": self.meter_w[1] if self.meter_w else None,
                "meter_error": self.meter_error, "cpu_watts": s("energy_cpu_watts", None), "ambient": s("energy_ambient", None) or {"source": "none"},
                "room": self.room, "room_error": self.room_error, "env": self.env(), "cooling": COOLING,
                "countries": [{"code": k, "name": v[0], "year": v[1], "grams": v[2]} for k, v in
                              sorted(g["countries"].items(), key=lambda kv: kv[1][0])], "grid_about": g.get("about"),
                "sources": self.sources()}

    def sources(self):
        """What can be measured here, in words."""
        n = self.now
        if n.get("source") == "counter":
            return "The processor's own energy meter (RAPL), in joules"
        if n.get("source") == "power" and "package" in str(n.get("scope")):
            return "The processor's own power meter (RAPL), once a second"
        if n.get("source") == "power":
            return "The graphics card's power; the processor's cannot be read here"
        if n.get("source") == "estimate":
            return "An estimate from the rated watts you gave"
        if n.get("whole_scope"):
            return "Only the whole computer"
        return "Nothing on this computer says what it uses. KimiOS reads the processor's meter; a smart plug works anywhere."
