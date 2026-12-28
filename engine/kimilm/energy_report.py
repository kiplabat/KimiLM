"""Reports on energy (2.60.0): what the statistics of energy.py say, and the controlled test that fills them.

The question behind it: are tokens a fair measure of what a model's work costs? `compare` answers with the calls
measured on this computer, and is built so that it can also say yes. It gives, over the same calls,
  - how much of the difference in energy between calls the number of tokens explains (adjusted R²), alone, with
    reading and writing told apart, and with each model given its own price per token;
  - how much the time explains, and how much the power differs from call to call. Energy is power × time: a heavier
    model may cost more because it draws more watts, or because it works longer at the same watts. These two numbers
    tell which, and they are the first thing to look at before saying that heavy models "use more power".
Only calls of one scope are compared, measured (not estimated), alone on the computer, and at least three readings
long. How many calls that leaves is always said.

`run_test` makes the data on purpose: every chosen model reads and writes fixed numbers of tokens, in random order,
several times, with nothing in the cache and the processor back near its starting temperature before each call."""
import asyncio
import random
import statistics
import time
from datetime import datetime, timedelta

import numpy as np

from . import VERSION
from .energy import COLUMNS, GOOD_SAMPLES, KWH, LONG_CALL

LEAST = 8                       # calls before a correlation is given
SHOWN = 400                     # points of the chart


def _r(x, n=3):
    return None if x is None or x != x or x in (float("inf"), float("-inf")) else round(float(x), n)


def fit(X, y, whole=True):
    """Least squares with a constant: coefficients, their standard errors, adjusted R²; None when it cannot be done.
    `whole`: every coefficient must be known. Without it only R² is asked for, and columns that say the same twice
    (a model whose calls all wrote as much) count once."""
    X, y = np.asarray(X, float), np.asarray(y, float)
    A = np.column_stack([np.ones(len(y)), X])
    n, k = A.shape
    rank = int(np.linalg.matrix_rank(A))
    if (whole and rank < k) or n <= rank + 1 or rank < 2:
        return None
    b, *_ = np.linalg.lstsq(A, y, rcond=None)
    left = y - A @ b
    total = float(((y - y.mean()) ** 2).sum())
    if total <= 0:
        return None
    ss = float(left @ left)
    se = np.sqrt(np.diag(np.linalg.inv(A.T @ A)) * ss / (n - k)) if rank == k else None
    return {"b": b, "se": se, "r2": 1 - (ss / (n - rank)) / (total / (n - 1)), "n": n}


def ranks(v):
    v = np.asarray(v, float)
    order = np.argsort(v, kind="mergesort")
    out = np.empty(len(v))
    s = v[order]
    i = 0
    while i < len(s):
        j = i
        while j + 1 < len(s) and s[j + 1] == s[i]:
            j += 1
        out[order[i:j + 1]] = (i + j) / 2 + 1
        i = j + 1
    return out


def corr(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    if len(x) < 3 or x.std() == 0 or y.std() == 0:
        return None
    return float(np.corrcoef(x, y)[0, 1])


def ratio_ci(joules, tokens, times=400, seed=7):
    """Joules per token over all calls, with the 95 % interval from drawing the calls again (bootstrap)."""
    j, t = np.asarray(joules, float), np.asarray(tokens, float)
    if not len(t) or t.sum() <= 0:
        return None, None, None
    mid = j.sum() / t.sum()
    if len(t) < 5:
        return mid, None, None
    pick = np.random.default_rng(seed).integers(0, len(t), (times, len(t)))
    sums = t[pick].sum(axis=1)
    got = np.sort(j[pick].sum(axis=1)[sums > 0] / sums[sums > 0])
    return mid, got[int(0.025 * len(got))], got[int(0.975 * len(got)) - 1]


def joules(r, basis):
    a, b = ("e_read_j", "e_write_j") if basis == "net" else ("g_read_j", "g_write_j")
    return (r[a], r[b]) if r[a] is not None and r[b] is not None else (None, None)


def tokens(r):
    return (r["read_tokens"] or 0), (r["written_tokens"] or 0)


class Report:
    def __init__(self, app):
        self.app, self.db = app, app.db

    # ---------------------------------------------------------------- the calls that may be compared
    def rows(self, days=30, test=None):
        since = time.time() - max(1, min(int(days or 30), 3650)) * 86400
        sql, args = "SELECT * FROM model_calls WHERE ts>=? AND status!='history'", [since]
        if test:
            sql, args = "SELECT * FROM model_calls WHERE job_id=?", [test]
        return self.db.all(sql + " ORDER BY ts", args)

    @staticmethod
    def good(rows, basis):
        """(the calls to compare, their scope, why others are left out)."""
        out, why = [], {"online": 0, "not measured": 0, "estimated": 0, "at the same time as others": 0, "too short": 0,
                        "did not finish": 0, "measured another way": 0, "before the resting power was known": 0}
        for r in rows:
            if r["online"]:
                why["online"] += 1
            elif r["status"] != "ok":
                why["did not finish"] += 1
            elif r["e_scope"] in (None, "mixed"):
                why["not measured"] += 1
            elif r["e_source"] == "estimate":
                why["estimated"] += 1
            elif not r["e_alone"]:
                why["at the same time as others"] += 1
            elif (r["e_samples"] or 0) < GOOD_SAMPLES:
                why["too short"] += 1
            elif joules(r, basis)[0] is None:
                why["before the resting power was known"] += 1
            else:
                out.append(r)
        scopes = [r["e_scope"] for r in out]
        scope = max(set(scopes), key=scopes.count) if scopes else None
        kept = [r for r in out if r["e_scope"] == scope]
        why["measured another way"] = len(out) - len(kept)
        return kept, scope, {k: v for k, v in why.items() if v}

    def compare(self, rows, basis, names):
        good, scope, left_out = self.good(rows, basis)
        out = {"calls": len(good), "scope": scope, "left_out": left_out, "models": [], "points": [], "needed": LEAST}
        by = {}
        for r in good:
            by.setdefault(r["model_id"], []).append(r)
        for mid, rs in by.items():
            E = [joules(r, basis) for r in rs]
            T = [tokens(r) for r in rs]
            sec = [(r["e_read_s"] or 0) + (r["e_write_s"] or 0) for r in rs]
            gross = [(r["g_read_j"] or 0) + (r["g_write_j"] or 0) for r in rs]
            read = ratio_ci([e[0] for e, t in zip(E, T) if t[0] > 0], [t[0] for t in T if t[0] > 0])
            wrote = ratio_ci([e[1] for e, t in zip(E, T) if t[1] > 0], [t[1] for t in T if t[1] > 0])
            f = fit(T, [a + b for a, b in E]) if len(rs) >= LEAST else None
            size = (self.db.get("models", mid) or {}).get("size")
            out["models"].append({
                "model_id": mid, "name": names.get(mid) or mid, "size_gb": _r(size / 2**30, 2) if size else None, "calls": len(rs),
                "read": sum(t[0] for t in T), "written": sum(t[1] for t in T), "joules": _r(sum(a + b for a, b in E), 1),
                "seconds": _r(sum(sec), 1), "watts": _r(sum(gross) / sum(sec), 2) if sum(sec) else None,
                "watts_added": _r(sum(a + b for a, b in E) / sum(sec), 2) if basis == "net" and sum(sec) else None,
                "j_read": _r(read[0], 4), "j_read_ci": [_r(read[1], 4), _r(read[2], 4)] if read[1] is not None else None,
                "j_written": _r(wrote[0], 4), "j_written_ci": [_r(wrote[1], 4), _r(wrote[2], 4)] if wrote[1] is not None else None,
                "written_to_read": _r(wrote[0] / read[0], 1) if read[0] and wrote[0] and read[0] > 0 else None,
                "write_tps": _r(sum(t[1] for t in T) / max(1e-9, sum(r["e_write_s"] or 0 for r in rs)), 2),
                "read_tps": _r(sum(t[0] for t in T) / max(1e-9, sum(r["e_read_s"] or 0 for r in rs)), 2),
                "fit": {"constant": _r(f["b"][0]), "read": _r(f["b"][1], 4), "read_se": _r(f["se"][1], 4), "written": _r(f["b"][2], 4),
                        "written_se": _r(f["se"][2], 4), "r2": _r(f["r2"])} if f else None,
                "correlation": _r(corr([sum(t) for t in T], [a + b for a, b in E])) if len(rs) >= LEAST else None,
                "temp_max": max((r["temp_max"] for r in rs if r["temp_max"] is not None), default=None),
                "hot_percent": _r(100 * sum(r["throttled_s"] or 0 for r in rs) / max(1e-9, sum(sec)), 1)})
        out["models"].sort(key=lambda m: m["j_written"] if m["j_written"] is not None else 1e9)
        if len(good) >= LEAST:
            y = [sum(joules(r, basis)) for r in good]
            T = [tokens(r) for r in good]
            total = [sum(t) for t in T]
            sec = [(r["e_read_s"] or 0) + (r["e_write_s"] or 0) for r in good]
            watts = [((r["g_read_j"] or 0) + (r["g_write_j"] or 0)) / s for r, s in zip(good, sec) if s > 0]
            per = [e / t for e, t in zip(y, total) if t > 0]
            mids = [m for m in by if len(by[m]) >= 4]
            each = [i for i, r in enumerate(good) if r["model_id"] in mids]
            own = None
            if len(mids) > 1:                          # a price for reading and for writing, and a constant, of each model
                X = []
                for i in each:
                    line = []
                    for m in mids:
                        mine = good[i]["model_id"] == m
                        line += [T[i][0] if mine else 0, T[i][1] if mine else 0]
                        if m != mids[0]:
                            line.append(1.0 if mine else 0.0)
                    X.append(line)
                own = fit(X, [y[i] for i in each], whole=False)
            cv = lambda v: _r(statistics.pstdev(v) / statistics.fmean(v), 3) if len(v) > 1 and statistics.fmean(v) > 0 else None  # noqa: E731
            r2 = lambda f: _r(max(0.0, f["r2"])) if f else None                       # noqa: E731
            prices = [m["j_written"] for m in out["models"] if m["j_written"] and m["j_written"] > 0]
            power = [m["watts"] for m in out["models"] if m["watts"]]
            out["explained"] = {
                "tokens": r2(fit([[x] for x in total], y)), "read_and_written": r2(fit(T, y)), "with_the_model": r2(own),
                "time": r2(fit([[s] for s in sec], y)), "pearson": _r(corr(total, y)), "spearman": _r(corr(ranks(total), ranks(y))),
                "power_spread": cv(watts), "per_token_spread": cv(per), "models": len(by),
                "dearest_to_cheapest": _r(max(prices) / min(prices), 1) if len(prices) > 1 else None,
                "power_ratio": _r(max(power) / min(power), 2) if len(power) > 1 else None}
        step = max(1, len(good) // SHOWN)
        out["points"] = [{"m": r["model_id"], "r": tokens(r)[0], "w": tokens(r)[1], "j": _r(sum(joules(r, basis)), 1),
                          "s": _r((r["e_read_s"] or 0) + (r["e_write_s"] or 0), 1)} for r in good[::step]]
        return out

    # ---------------------------------------------------------------- heat
    def heat(self, rows):
        """°C per watt between the processor and the room, from long calls whose room was measured or given."""
        got = []
        for r in rows:
            sec = (r["e_read_s"] or 0) + (r["e_write_s"] or 0)
            if sec < LONG_CALL or r["ambient_c"] is None or r["ambient_source"] == "outdoors" or r["temp_mean"] is None \
                    or r["g_read_j"] is None or r["e_source"] == "estimate" or "package" not in str(r["e_scope"]):
                continue
            w = (r["g_read_j"] + r["g_write_j"]) / sec
            if w > 1 and r["temp_mean"] > r["ambient_c"]:
                got.append((r["temp_mean"] - r["ambient_c"]) / w)
        measured = [r for r in rows if r["temp_mean"] is not None]
        sec = sum((r["total_ms"] or 0) / 1000 for r in measured)
        out = {"calls": len(got), "temp_max": max((r["temp_max"] for r in measured), default=None),
               "temp_mean": _r(sum(r["temp_mean"] * (r["total_ms"] or 0) / 1000 for r in measured) / sec, 1) if sec else None,
               "hot_seconds": _r(sum(r["throttled_s"] or 0 for r in measured), 0), "hot_percent":
               _r(100 * sum(r["throttled_s"] or 0 for r in measured) / sec, 1) if sec else None}
        if len(got) >= 3:
            R = statistics.median(got)
            limit, room = self.limit(), (self.app.energy.room or {}).get("c")
            out.update(resistance=_r(R, 2), watts_per_degree=_r(1 / R, 2), limit=limit,
                       sustained_watts=_r((limit - room) / R, 1) if limit and room is not None else None, room=room)
        return out

    @staticmethod
    def limit():
        """The temperature this processor must stay under, by its own sensor."""
        try:
            import psutil
            for chip, rows in (getattr(psutil, "sensors_temperatures", dict)() or {}).items():
                if chip in ("coretemp", "k10temp", "zenpower", "cpu_thermal"):
                    v = [e.high or e.critical for e in rows if e.high or e.critical]
                    if v:
                        return max(x for x in v if x < 130) if any(x < 130 for x in v) else None
        except Exception:                              # noqa: BLE001
            pass
        return None

    # ---------------------------------------------------------------- everything together
    def factors(self, j, env):
        """What a measured energy means in cooling, carbon and money, with the factors in `env`."""
        if j is None:
            return None
        cooling = j * env["overhead"]
        kwh = (j + cooling) / KWH
        return {"joules": _r(j, 1), "wh": _r(j / 3600, 4), "cooling_wh": _r(cooling / 3600, 4),
                "grams": _r(kwh * env["grams"], 4) if env["grams"] is not None else None,
                "price": _r(kwh * float(env["price"]), 6) if env["price"] not in (None, "") else None}

    def summary(self, days=30, basis="net", test=None):
        basis = basis if basis in ("net", "gross") else "net"
        names = self.app.meter.names()
        rows = self.rows(days, test)
        env = self.app.energy.env()
        since = time.time() - max(1, min(int(days or 30), 3650)) * 86400
        work = self.db.all("SELECT * FROM work_energy WHERE ts>=? ORDER BY ts", (since,)) if not test else \
            self.db.all("SELECT * FROM work_energy WHERE job_id=?", (test,))
        known = {w["job_id"] for w in work if w["net_j"] is not None or w["gross_j"] is not None}
        loose = [r for r in rows if not r["online"] and r["job_id"] not in known]      # calls outside any task (learning, the API)
        add = lambda vals: sum(v for v in vals if v is not None) if any(v is not None for v in vals) else None    # noqa: E731
        call = lambda r, b: sum(joules(r, b)) if joules(r, b)[0] is not None else None   # noqa: E731
        net = add([w["net_j"] for w in work] + [call(r, "net") for r in loose])
        gross = add([w["gross_j"] for w in work] + [call(r, "gross") for r in loose])
        whole = add([w["whole_j"] for w in work] + [r["e_whole_j"] for r in loose])
        local = [r for r in rows if not r["online"]]
        tok = lambda rs: sum(sum(tokens(r)) for r in rs)                              # noqa: E731
        with_e = [r for r in local if r["g_read_j"] is not None]
        kinds = {}
        for w in work:
            k = kinds.setdefault(w["kind"] or "other", {"kind": w["kind"] or "other", "count": 0, "measured": 0, "seconds": 0.0, "net": None,
                                                        "gross": None, "model": None, "temp_max": None})
            k["count"] += 1
            k["seconds"] += w["seconds"] or 0
            k["measured"] += w["gross_j"] is not None
            for a, b in (("net", "net_j"), ("gross", "gross_j"), ("model", "model_j")):
                if w[b] is not None:
                    k[a] = (k[a] or 0) + w[b]
            if w["temp_max"] is not None:
                k["temp_max"] = max(k["temp_max"] or 0, w["temp_max"])
        key = "net" if basis == "net" else "gross"
        for k in kinds.values():
            k.update(seconds=_r(k["seconds"], 0), net=_r(k["net"], 1), gross=_r(k["gross"], 1), model=_r(k["model"], 1),
                     each=_r(k[key] / k["measured"], 1) if k[key] is not None and k["measured"] else None)
        today, start = datetime.now().date(), (datetime.now() - timedelta(days=max(1, int(days or 30)) - 1)).date()
        daily = {(start + timedelta(days=i)).isoformat(): {"models": {}, "other": 0.0} for i in range((today - start).days + 1)}
        for r in local:
            e = call(r, basis)
            if e is not None and r["day"] in daily:
                m = daily[r["day"]]["models"]
                m[r["model_id"]] = m.get(r["model_id"], 0) + e
        for w in work:                                                             # tools, loading, pictures, sound
            if w["net_j"] is not None and w["day"] in daily and basis == "net":
                daily[w["day"]]["other"] += max(0.0, w["net_j"] - (w["model_j"] or 0))
        heavy = sorted((w for w in work if w[key + "_j"] is not None), key=lambda w: -w[key + "_j"])[:10]
        return {"days": days, "basis": basis, "test": test, "env": env, "status": self.app.energy.status(),
                "totals": {"net": self.factors(net, env), "gross": self.factors(gross, env), "whole": self.factors(whole, env)},
                "coverage": {"tokens": tok(local), "measured": tok(with_e), "online": tok([r for r in rows if r["online"]]),
                             "percent": _r(100 * tok(with_e) / tok(local), 0) if tok(local) else None},
                "kinds": sorted(kinds.values(), key=lambda k: -(k[key] or 0)), "daily": [
                    {"day": d, "models": {k: _r(v, 1) for k, v in x["models"].items()}, "other": _r(x["other"], 1)} for d, x in daily.items()],
                "heaviest": [{"title": w["title"], "kind": w["kind"], "chat_id": w["chat_id"], "joules": w[key + "_j"], "seconds": w["seconds"],
                              "temp_max": w["temp_max"]} for w in heavy],
                "compare": self.compare(rows, basis, names), "heat": self.heat(local), "names": names, "tests": self.tests()}

    # ---------------------------------------------------------------- exports
    CALLS = ("when", "model_name", "model_id", "purpose", "job_id", "status", "read_tokens", "cached_tokens", "written_tokens", "read_ms",
             "write_ms", "total_ms") + COLUMNS

    def record(self, days=30, test=None):
        """Everything needed to check a result, or to do it again: the machine, the method, the settings, the calls."""
        info = dict(self.app.telemetry.info)
        names = self.app.meter.names()
        models = {m["id"]: {"name": m["name"], "size_bytes": m.get("size"), "quant": m.get("quant"), "sha256": m.get("sha256"),
                            "settings": m.get("settings")} for m in self.app.models.installed()}
        rows = []
        for r in self.rows(days, test):
            r["model_name"] = names.get(r["model_id"]) or r["model_id"]
            r["when"] = datetime.fromtimestamp(r["ts"]).astimezone().isoformat(timespec="seconds")
            rows.append({k: r.get(k) for k in self.CALLS})
        used = {r["model_id"] for r in rows}
        from . import energy
        return {"kimilm": VERSION, "made": datetime.now().astimezone().isoformat(timespec="seconds"), "computer": info,
                "llama_cpp": getattr(self.app.runtime, "tag", None), "method": energy.__doc__, "analysis": __doc__,
                "resting_power": self.app.energy.rest, "environment": self.app.energy.env(), "room": self.app.energy.room,
                "models": {k: v for k, v in models.items() if k in used},
                "units": {"*_j": "joules", "*_s": "seconds", "*_ms": "milliseconds", "e_rest_w": "watts", "temp_*, ambient_c": "°C"},
                "net": {k: v for k, v in self.compare(self.rows(days, test), "net", names).items() if k != "points"},
                "gross": {k: v for k, v in self.compare(self.rows(days, test), "gross", names).items() if k != "points"}, "calls": rows}

    def tests(self):
        return [{"id": j["id"], "created": j["created"], "status": j["status"], "title": j["title"], "result": j.get("result") or {},
                 "design": j.get("payload") or {}} for j in self.db.all("SELECT * FROM jobs WHERE kind='energy' ORDER BY created DESC LIMIT 20")]

    # ---------------------------------------------------------------- the controlled test
    def plan(self, data):
        ids = [m for m in dict.fromkeys(data.get("models") or []) if self.db.get("models", m)]
        if not ids:
            raise ValueError("Choose at least one model on this computer")
        sizes = lambda k, usual, top: sorted({max(1, min(int(x), top)) for x in (data.get(k) or usual)})[:5]     # noqa: E731
        reads, writes = sizes("reads", [256, 1024], 16384), sizes("writes", [128, 512], 4096)
        repeats = max(1, min(int(data.get("repeats") or 3), 20))
        for m in ids:
            top = self.app.runtime.ceiling(m)
            if max(reads) + max(writes) + 64 > top:
                raise ValueError(f"{(self.db.get('models', m) or {}).get('name')} is set to a context of {top:,} tokens: "
                                 f"too small to read {max(reads):,} and write {max(writes):,}")
        return {"models": ids, "reads": reads, "writes": writes, "repeats": repeats, "seed": int(data.get("seed") or random.randint(1, 10**6)),
                "calls": len(ids) * len(reads) * len(writes) * repeats}

    def quick(self, plan):
        """Models so fast that some of these calls end before three readings: those calls could not be compared, and
        leaving out only a model's shortest calls would not be fair to it."""
        out = []
        speeds = {m["model_id"]: m for m in self.app.meter.summary(365)["by_model"]}
        for m in plan["models"]:
            s = speeds.get(m) or {}
            if s.get("read_tps") and s.get("write_tps"):
                least = GOOD_SAMPLES + 1 - plan["reads"][0] / s["read_tps"]
                if plan["writes"][0] / s["write_tps"] < least:
                    out.append({"model_id": m, "name": (self.db.get("models", m) or {}).get("name") or m,
                                "write_at_least": int(-(-max(1, least * s["write_tps"]) // 10) * 10)})
        return out

    def forecast(self, plan):
        """Seconds the test takes, from the speeds measured here; None for models never timed."""
        total = 0.0
        speeds = {m["model_id"]: m for m in self.app.meter.summary(365)["by_model"]}
        for m in plan["models"]:
            s = speeds.get(m) or {}
            if not s.get("read_tps") or not s.get("write_tps"):
                return None
            total += plan["repeats"] * sum(r / s["read_tps"] + w / s["write_tps"] + 20 for r in plan["reads"] for w in plan["writes"])
        return round(total)

    def start_test(self, data):
        if not self.app.energy.running:
            raise ValueError("Energy is not being measured: switch it on, with the readings of this computer, in Settings")
        if not self.app.energy.now.get("scope") and not self.app.energy.now.get("whole_scope"):
            raise ValueError(self.app.energy.sources())
        if any((self.db.get("jobs", j) or {}).get("kind") == "energy" for j in self.app.jobs.tasks):
            raise ValueError("A test is running already")
        plan = self.plan(data)
        return self.app.jobs.create("energy", f"Energy test: {len(plan['models'])} model{'s' if len(plan['models']) != 1 else ''}, {plan['calls']} calls",
                                    lambda row: self.run_test(row, plan), payload=plan, notify=True)

    async def run_test(self, row, plan):
        from .cloud import USAGE
        app, rng = self.app, random.Random(plan["seed"])
        say = lambda text, part=None: (app.jobs.progress(row["id"], text, part), app.jobs.trail(row["id"], text))      # noqa: E731
        USAGE.set({"job_id": row["id"], "purpose": "energy"})
        words = ("river stone market copper garden winter signal paper engine harbour yellow method cloud ladder silver number "
                 "forest candle bridge summer window planet button cotton").split()
        done, began = 0, time.time()
        if app.energy.rest.get("scope") != app.energy.now.get("scope"):
            app.energy.quiet_since = 0
        for turn in range(plan["repeats"]):
            order = list(plan["models"])
            rng.shuffle(order)
            for mid in order:
                name = (self.db.get("models", mid) or {}).get("name") or mid
                cells = [(r, w) for r in plan["reads"] for w in plan["writes"]]
                rng.shuffle(cells)
                need = max(plan["reads"]) + max(plan["writes"]) + 128
                say(f"Round {turn + 1} of {plan['repeats']}: loading {name}", done / plan["calls"])
                async with app.runtime.lease(mid, overrides=app.runtime.fit(mid, need, 1)) as server:
                    start_temp = (app.telemetry.latest or {}).get("temp_cpu")
                    for r, w in cells:
                        cool = time.monotonic() + 180                     # each call begins about as warm as the first
                        while start_temp is not None and time.monotonic() < cool and \
                                ((app.telemetry.latest or {}).get("temp_cpu") or 0) > start_temp + 8:
                            await asyncio.sleep(2)
                        await asyncio.sleep(2.2)                          # whole readings between two calls
                        text = " ".join(rng.choice(words) for _ in range(max(1, r - 12)))     # about a token a word
                        body = app.llm._body([{"role": "user", "content": text}], max_tokens=w, temperature=0.8, stream=True)
                        body.update(ignore_eos=True, cache_prompt=False, seed=rng.randint(1, 10**6))
                        async for _ in app.llm._events(server, body, purpose="energy"):
                            pass
                        done += 1
                        say(f"{name}: read about {r}, wrote {w} ({done} of {plan['calls']})", done / plan["calls"])
        await asyncio.sleep(3)                                            # the last call's energy is written with the next reading
        got = self.compare(self.rows(test=row["id"]), "net", app.meter.names())
        if not got["calls"]:
            got = self.compare(self.rows(test=row["id"]), "gross", app.meter.names())
        return {"calls": done, "compared": got["calls"], "seconds": round(time.time() - began), "explained": got.get("explained"),
                "models": [{k: m[k] for k in ("name", "calls", "j_read", "j_written", "watts", "write_tps")} for m in got["models"]]}
