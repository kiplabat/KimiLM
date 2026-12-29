"""2.60.0: the energy of each piece of work. A simulated computer with known physics first (what is put in must come
out), then the analysis on made-up calls whose answer is known, then a running engine.

    cd engine && python -m pytest -q tests/test_energy.py
"""
import http.server
import json
import math
import os
import random
import threading
import time
import types

import httpx
import pytest
from test_apps import engine  # noqa: F401  (the fixture)
from test_engine import wait_job

from kimilm import energy as en
from kimilm import energy_report as er
from kimilm.db import DB
from kimilm.meter import Meter


class Computer:
    """A computer that rests at `rest` watts and draws `work` more while a model works; one reading a second."""
    def __init__(self, tmp_path, monkeypatch, rest=6.0, counter=True, **settings):
        self.t, self.rest, self.joules, self.counter = 1_790_000_000.0, rest, 1000.0, counter
        monkeypatch.setattr(en.time, "time", lambda: self.t)
        self.db = DB(tmp_path / "e.sqlite3")
        for k, v in settings.items():
            self.db.set_setting(k, v)
        self.app = types.SimpleNamespace(db=self.db, bus=types.SimpleNamespace(taps=[], publish_threadsafe=lambda *a, **k: None),
                                         telemetry=types.SimpleNamespace(_thread=True, info={"gpus": []}), log=print)
        self.e = self.app.energy = en.Energy(self.app)
        self.e.counter = en.Counter(tmp_path / "none")
        self.app.meter = Meter(self.db)
        self.since, self.more, self.n = "boot:1", {}, 0

    def second(self, watts=None, cpu=2.0, model=0.0, mine=None, models=None, dt=1.0, **more):
        watts = self.rest if watts is None else watts
        self.t += dt
        self.joules += watts * dt
        s = {"t": self.t, "cpu": cpu, "kimilm_cpu": model if mine is None else mine, "models": models or {"m": {"cpu": model}}, **more}
        kos = {"t": self.t, "energy": {"since": self.since, "package_j": self.joules}} if self.counter else {"t": self.t, "power_cpu_w": watts}
        self.e.tick(s, kos)

    def quiet(self, n=60):
        self.t += 20
        for _ in range(n):
            self.second()

    def call(self, read_s, write_s, watts, read=100, written=50, cpu=80.0, model=80.0, mid="m", ctx=None, **more):
        self.n += 1
        cid = self.n
        self.e.call_started(cid, types.SimpleNamespace(model_id=mid), ctx)
        for _ in range(read_s):
            self.second(watts, cpu, model, models={mid: {"cpu": model}}, **more)
        self.e.call_first(cid)
        for _ in range(write_s):
            self.second(watts, cpu, model, models={mid: {"cpu": model}}, **more)
        row = self.app.meter.record(mid, read=read, written=written, ctx=ctx or {}, ts=self.t)
        self.e.call_row(cid, row)
        self.e.call_ended(cid)
        self.second()
        return self.db.get("model_calls", row)


def test_a_calls_energy_is_what_the_computer_used_for_it(tmp_path, monkeypatch):
    c = Computer(tmp_path, monkeypatch)
    c.quiet()
    assert c.e.rest["watts"] == 6.0 and c.e.rest["scope"] == "package"
    r = c.call(10, 20, 26.0, temp_cpu=80.0, throttled=True, fan_rpm=3000)
    assert (r["g_read_j"], r["g_write_j"]) == pytest.approx((260, 520)) and r["e_source"] == "counter"
    assert (r["e_read_j"], r["e_write_j"]) == pytest.approx((200, 400))              # 20 W above rest, all of it the model's
    assert (r["e_read_s"], r["e_write_s"], r["e_samples"], r["e_alone"]) == (10, 20, 30, 1)
    assert r["temp_mean"] == 80 and r["throttled_s"] == 30 and r["fan_rpm"] == 3000
    # another program does half of the processor's work: half of what was added is the model's
    r = c.call(10, 10, 26.0, cpu=80.0, model=40.0)
    assert r["e_read_j"] == pytest.approx(100) and r["g_read_j"] == pytest.approx(260)


def test_a_call_that_begins_and_ends_inside_a_reading_keeps_all_its_energy(tmp_path, monkeypatch):
    """Readings come once a second and calls do not wait for them. Spread evenly, half of this would be lost."""
    c = Computer(tmp_path, monkeypatch)
    c.quiet()
    start = c.t + 0.5
    c.t = start
    c.e.call_started(1, types.SimpleNamespace(model_id="m"), None)
    c.e.call_first(1)
    c.t = start - 0.5
    c.second((6 * 0.5 + 26 * 0.5), 45, 45)                    # half a second at rest, half at work
    now = c.t
    c.t = now + 0.5
    row = c.app.meter.record("m", read=1, written=9, ctx={}, ts=c.t)
    c.e.call_row(1, row), c.e.call_ended(1)
    c.t = now
    c.second((6 * 0.5 + 26 * 0.5), 45, 45)
    r = c.db.get("model_calls", row)
    assert r["e_write_s"] == pytest.approx(1) and r["g_write_j"] == pytest.approx(26) and r["e_write_j"] == pytest.approx(20)


def test_watts_do_as_well_as_joules_and_a_restart_does_not_make_energy(tmp_path, monkeypatch):
    c = Computer(tmp_path, monkeypatch, counter=False)
    c.quiet()
    r = c.call(5, 5, 16.0)
    assert r["e_source"] == "power" and r["e_read_j"] == pytest.approx(50)
    c = Computer(tmp_path / "..", monkeypatch)
    c.quiet()
    cid = 99
    c.e.call_started(cid, types.SimpleNamespace(model_id="m"), None)
    for _ in range(5):
        c.second(26, 80, 80)
    c.since, c.joules = "boot:2", 0.0                         # the service began again: its counter starts at nothing
    for _ in range(5):
        c.second(26, 80, 80)
    c.second(26, 80, 80, dt=3600)                             # the computer slept: that hour is nobody's
    row = c.app.meter.record("m", read=1, written=1, ctx={}, ts=c.t)
    c.e.call_row(cid, row), c.e.call_ended(cid), c.second()
    r = c.db.get("model_calls", row)
    assert r["g_read_j"] == pytest.approx(26 * 9) and r["e_samples"] == 9


def test_calls_at_the_same_time_share_and_nothing_is_counted_twice(tmp_path, monkeypatch):
    c = Computer(tmp_path, monkeypatch)
    c.quiet()
    before = c.joules
    for i in (1, 2):
        c.e.call_started(i, types.SimpleNamespace(model_id="m"), None)
    for _ in range(10):
        c.second(26, 90, 90)
    rows = []
    for i in (1, 2):
        rows.append(c.app.meter.record("m", read=1, written=1, ctx={}, ts=c.t))
        c.e.call_row(i, rows[-1]), c.e.call_ended(i)
    used = c.joules - before
    c.second()
    got = [c.db.get("model_calls", r) for r in rows]
    assert sum(r["g_read_j"] + r["g_write_j"] for r in got) == pytest.approx(used) and all(r["e_alone"] == 0 for r in got)
    assert sum(r["e_read_j"] for r in got) == pytest.approx(used - 60)


def test_a_job_has_its_calls_and_the_rest_of_its_work(tmp_path, monkeypatch):
    c = Computer(tmp_path, monkeypatch)
    c.quiet()
    c.e.heard({"kind": "job", "id": "j", "status": "running", "title": "A reply", "job_kind": "chat"})
    for _ in range(10):                                       # a tool: 10 W more, no model
        c.second(16, 50, 0, mine=50)
    c.call(0, 10, 26.0, ctx={"job_id": "j"})                  # ends with a second at rest
    c.e.heard({"kind": "job", "id": "j", "status": "waiting"})
    for _ in range(50):                                       # it waits for the person: not its energy
        c.second(26, 80, 0, mine=0)
    c.e.heard({"kind": "job", "id": "j", "status": "running"})
    c.e.heard({"kind": "job", "id": "j", "status": "done"})
    c.second(), c.second()
    w = c.db.get("work_energy", "j", key="job_id")
    assert w["model_j"] == pytest.approx(200, abs=1) and w["net_j"] == pytest.approx(300, abs=2) and w["kind"] == "chat", w


def test_before_the_resting_power_is_known_net_is_unknown_and_filled_in_later(tmp_path, monkeypatch):
    c = Computer(tmp_path, monkeypatch)
    for _ in range(3):
        c.second()
    r = c.call(5, 5, 26.0)
    assert r["g_read_j"] == pytest.approx(130) and r["e_read_j"] is None              # not zero, not a guess
    c.quiet()
    r = c.db.get("model_calls", r["id"])
    assert r["e_read_j"] == pytest.approx(100) and r["e_rest_w"] == 6.0
    monkeypatch.setattr(en.time, "time", time.monotonic)


def test_with_nothing_to_measure_there_is_no_number(tmp_path, monkeypatch):
    c = Computer(tmp_path, monkeypatch)
    c.e.tick({"t": c.t, "cpu": 50}, None), c.e.tick({"t": c.t + 1, "cpu": 50}, None)
    assert c.e.now["watts"] is None and "smart plug" in c.e.sources()
    c.db.set_setting("energy_cpu_watts", 40)
    c.e.tick({"t": c.t + 2, "cpu": 50}, None), c.e.tick({"t": c.t + 3, "cpu": 50}, None)
    assert c.e.now == {**c.e.now, "watts": 20, "source": "estimate", "scope": "estimate"}
    # a smart plug sees the whole computer; it is kept beside the components and never added to them
    c.t += 5
    c.second()
    c.e.meter_w = (c.t, 55.0)
    c.second()
    assert c.e.now["watts"] == 6 and c.e.now["whole_watts"] == 55 and c.e.now["whole_scope"] == "plug"


@pytest.mark.skipif(os.name == "nt", reason="Linux's power meters; their folder names cannot be made on Windows")
def test_raplcounters_wrap(tmp_path):
    z = tmp_path / "intel-rapl:0"
    z.mkdir()
    for k, v in (("name", "package-0"), ("energy_uj", "9000000"), ("max_energy_range_uj", "10000000")):
        (z / k).write_text(v)
    r = en.Counter(tmp_path)
    assert r.read() == {"package": 0.0}
    (z / "energy_uj").write_text("1000000")
    assert r.read()["package"] == pytest.approx(2.0)


# ----------------------------------------------------------------------------------------- the analysis: known answers
def made_up(tmp_path, monkeypatch, models, n=30, noise=0.03):
    """models: {id: (seconds a token read, seconds a token written, watts above rest)}"""
    c = Computer(tmp_path, monkeypatch, rest=5.0)
    monkeypatch.undo()
    rng, now = random.Random(1), time.time()
    c.app.meter = Meter(c.db)
    for mid, (rs, ws, watts) in models.items():
        c.db.insert("models", {"id": mid, "name": mid.upper(), "size": 2**30})
        for i in range(n):
            r, w = rng.choice([50, 200, 800]), rng.choice([20, 80, 300])
            jr, jw = (r * rs * watts * rng.gauss(1, noise), w * ws * watts * rng.gauss(1, noise))
            row = c.app.meter.record(mid, read=r, written=w, ctx={"purpose": "energy"}, ts=now - 1000 + i)
            c.db.update("model_calls", row, {"e_read_j": jr, "e_write_j": jw, "g_read_j": jr + 5 * r * rs, "g_write_j": jw + 5 * w * ws,
                                             "e_read_s": r * rs, "e_write_s": w * ws, "e_scope": "package", "e_source": "counter",
                                             "e_samples": 9, "e_alone": 1, "temp_mean": 25 + 1.5 * (watts + 5), "temp_max": 95,
                                             "ambient_c": 25, "ambient_source": "sensor", "throttled_s": 0})
    c.app.energy = types.SimpleNamespace(env=lambda: {**en.DEFAULT_ENV, "grams": 100.0, "overhead": 0.5, "price": 0.2}, room={"c": 25.0},
                                         status=dict)
    c.app.models = types.SimpleNamespace(installed=list)
    return er.Report(c.app)


def test_heavier_by_time_at_the_same_power(tmp_path, monkeypatch):
    """The case the literature reports for processors: equal watts, the heavy model works longer."""
    rep = made_up(tmp_path, monkeypatch, {"small": (0.01, 0.1, 20), "large": (0.1, 1.0, 20)})
    got = rep.summary(30)
    small, large = got["compare"]["models"]
    assert small["j_written"] == pytest.approx(2, rel=.05) and large["j_written"] == pytest.approx(20, rel=.05)
    assert small["j_written_ci"][0] < 2.03 and small["j_written_ci"][1] > 1.97 and small["written_to_read"] == pytest.approx(10, rel=.1)
    assert large["fit"]["written"] == pytest.approx(20, rel=.1) and large["fit"]["read"] == pytest.approx(2, rel=.2)
    x = got["compare"]["explained"]
    assert x["tokens"] < 0.5 < x["read_and_written"] + 0.4 and x["with_the_model"] > 0.98          # tokens alone say little
    assert x["time"] > 0.98 and x["power_spread"] < 0.05 and x["power_ratio"] == pytest.approx(1, abs=.05)   # time says all of it
    assert x["dearest_to_cheapest"] == pytest.approx(10, rel=.1)
    # heat: 1.5 °C a watt, so a degree more in the room takes two thirds of a watt
    assert got["heat"]["resistance"] == pytest.approx(1.5, abs=.05) and got["heat"]["watts_per_degree"] == pytest.approx(0.667, abs=.03)


def test_heavier_by_power_is_told_apart(tmp_path, monkeypatch):
    x = made_up(tmp_path, monkeypatch, {"a": (0.02, 0.1, 10), "b": (0.02, 0.1, 80)}).summary(30)["compare"]["explained"]
    assert x["power_ratio"] > 4 and x["power_spread"] > 0.5 and x["time"] < 0.7


def test_it_can_also_say_that_tokens_are_enough(tmp_path, monkeypatch):
    """Two models that cost the same, reading as dear as writing: then tokens explain the energy, and it must say so."""
    x = made_up(tmp_path, monkeypatch, {"a": (0.1, 0.1, 20), "b": (0.1, 0.1, 20)}).summary(30)["compare"]["explained"]
    assert x["tokens"] > 0.98 and x["pearson"] > 0.99 and x["dearest_to_cheapest"] == pytest.approx(1, abs=.1)


def test_only_fair_calls_are_compared(tmp_path, monkeypatch):
    rep = made_up(tmp_path, monkeypatch, {"m": (0.02, 0.1, 20)}, n=10)
    ids = [r["id"] for r in rep.db.all("SELECT id FROM model_calls ORDER BY id")]
    for i, v in zip(ids, ({"e_alone": 0}, {"e_samples": 1}, {"e_source": "estimate"}, {"status": "failed"}, {"online": 1}, {"e_scope": "card"})):
        rep.db.update("model_calls", i, v)
    got = rep.compare(rep.rows(), "net", {})
    assert got["calls"] == 4 and sum(got["left_out"].values()) == 6 and "explained" not in got        # too few: nothing is claimed
    assert er.fit([[1], [1], [1], [1]], [1, 2, 3, 4]) is None
    same = [[1, 2], [2, 4], [3, 6], [4, 8], [5, 10]]                        # the second column says the first again
    assert er.fit(same, [1, 2, 3, 4, 5.1]) is None and er.fit(same, [1, 2, 3, 4, 5.1], whole=False)["r2"] > 0.99


def test_the_environment_is_a_factor_on_a_measured_energy(tmp_path, monkeypatch):
    rep = made_up(tmp_path, monkeypatch, {"m": (0.02, 0.1, 20)}, n=10)
    f = rep.factors(3.6e6, {"overhead": 0.5, "grams": 100.0, "price": 0.2})
    assert f["wh"] == 1000 and f["cooling_wh"] == 500 and f["grams"] == 150 and f["price"] == pytest.approx(0.3)
    assert rep.factors(None, {}) is None
    g = en.grid()["countries"]
    assert len(g) > 190 and g["KEN"][2] < 150 < g["IND"][2]


# ----------------------------------------------------------------------------------------------- a running engine
def test_the_controlled_test_and_a_plug_on_a_running_engine(engine):  # noqa: F811
    c = engine["client"]

    class Plug(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"StatusSNS": {"ENERGY": {"Power": 42.5}}}).encode())

        def log_message(self, *a):
            pass
    web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Plug)
    threading.Thread(target=web.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{web.server_port}/"
    put = lambda **k: c.put("/api/energy/settings", json=k)                              # noqa: E731
    try:
        assert put(meter_url=url, meter_pick="StatusSNS.wrong").status_code == 400
        assert put(ambient={"source": "manual", "c": 500}).status_code == 400 and put(env={"cooling": "ice"}).status_code == 400
        s = put(meter_url=url, meter_pick="StatusSNS.ENERGY.Power", cpu_watts=50, ambient={"source": "manual", "c": 24},
                env={"country": "KEN", "cooling": "aircon", "cop": 4}).json()
        assert s["env"]["grams"] == 95 and s["env"]["overhead"] == 0.25 and s["room"]["c"] == 24
        for _ in range(60):
            s = c.get("/api/energy/status").json()
            if s["now"].get("whole_watts"):
                break
            time.sleep(0.2)
        assert s["now"]["whole_watts"] == 42.5 and s["now"]["scope"] == "estimate"
        mid = c.get("/api/bootstrap").json()["models"][0]["id"]
        assert c.post("/api/energy/test", json={"models": [mid], "reads": [100000]}).status_code == 400
        plan = {"models": [mid], "reads": [16, 64], "writes": [8], "repeats": 1, "seed": 3}
        assert c.post("/api/energy/test", json={**plan, "plan": True}).json()["calls"] == 2
        job = c.post("/api/energy/test", json=plan).json()["job_id"]
        done = wait_job(c, job, timeout=90)
        assert done["status"] == "done" and done["result"]["calls"] == 2, done
        rec = c.get(f"/api/energy/record?test={job}").json()
        assert len(rec["calls"]) == 2 and rec["calls"][0]["purpose"] == "energy" and rec["environment"]["country"] == "KEN" and rec["method"]
        assert all(r["e_whole_scope"] == "plug" and r["ambient_c"] == 24 for r in rec["calls"] if r["e_whole_j"]), rec["calls"]
        for _ in range(30):                                   # the task's own energy comes with the next reading
            got = c.get("/api/energy?days=7").json()
            if any(k["kind"] == "energy" for k in got["kinds"]):
                break
            time.sleep(0.2)
        assert got["compare"]["left_out"].get("estimated", 0) + got["compare"]["left_out"].get("too short", 0) >= 1        # an estimate proves nothing
        assert any(k["kind"] == "energy" for k in got["kinds"]) and got["tests"][0]["id"] == job
        assert "e_read_j" in c.get("/api/usage/export").text.splitlines()[0]
    finally:
        put(meter_url="", cpu_watts=None, ambient={"source": "none"}, env={"country": "", "cooling": "open"})
        web.shutdown()


def test_a_reply_says_what_it_took(engine):  # noqa: F811
    c = engine["client"]
    c.put("/api/energy/settings", json={"cpu_watts": 50})
    try:
        chat = c.post("/api/chats", json={"harness": "agent"}).json()
        job = c.post(f"/api/chats/{chat['id']}/messages", json={"text": "take your time and say hello"}).json()["job_id"]
        wait_job(c, job)
        for _ in range(40):
            e = c.get(f"/api/chats/{chat['id']}").json()["messages"][-1]["meta"]["stats"].get("energy")
            if e:
                break
            time.sleep(0.2)
        assert e and e["source"] == "estimate" and e["gross_j"] >= 0 and not math.isnan(e["gross_j"])
    finally:
        c.put("/api/energy/settings", json={"cpu_watts": None})
