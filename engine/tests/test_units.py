"""Unit checks that need no running engine (2.23.0): drives that are not mounted, plugins installed by the
operating system (KimiOS), and the evaluation giving memory back.

    cd engine && python -m pytest -q tests/test_units.py
"""
import asyncio
import json
import os
import sys
from pathlib import Path

import pytest

ENGINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ENGINE))

from kimilm import hardware, plugins  # noqa: E402

posix_only = pytest.mark.skipif(os.name != "posix", reason="removable-media folders are a Linux idea")


# ---------------------------------------------------------------------------------------------- drives
@posix_only
def test_unmounted_drive_names_the_label_of_a_missing_media_path():
    assert hardware.unmounted_drive("/run/media/labatt/Labatt/models/x.gguf") == "Labatt"
    assert hardware.unmounted_drive("/media/labatt/Data Drive/m.gguf") == "Data Drive"


@posix_only
def test_unmounted_drive_ignores_other_paths(tmp_path):
    existing = tmp_path / "m.gguf"
    existing.write_text("x")
    assert hardware.unmounted_drive(str(existing)) is None            # the file is there
    assert hardware.unmounted_drive("/home/someone/models/x.gguf") is None   # not a media folder
    assert hardware.unmounted_drive("/run/media/labatt") is None      # no drive in the path


LSBLK = {"blockdevices": [
    {"path": "/dev/sda", "label": None, "mountpoint": None, "children": [
        {"path": "/dev/sda1", "label": "SYSTEM", "mountpoint": "/boot/efi"},
        {"path": "/dev/sda5", "label": "Labatt", "mountpoint": None}]},
    {"path": "/dev/sdb", "label": None, "mountpoint": None, "children": [
        {"path": "/dev/sdb1", "label": "Mounted", "mountpoint": "/run/media/u/Mounted"}]}]}


def fake_run(calls, udisks_out="Mounted /dev/sda5 at /run/media/labatt/Labatt\n"):
    def run(cmd, timeout=8):
        calls.append(cmd)
        if cmd[0] == "lsblk":
            return json.dumps(LSBLK)
        if cmd[0] == "udisksctl":
            return udisks_out
        return ""
    return run


def test_block_device_is_found_by_label_among_children():
    assert hardware._block_device_with_label("Labatt", fake_run([])) == "/dev/sda5"
    assert hardware._block_device_with_label("Mounted", fake_run([])) is None       # already mounted
    assert hardware._block_device_with_label("Nope", fake_run([])) is None


@posix_only
def test_mount_drive_asks_udisks_for_the_right_device(monkeypatch):
    monkeypatch.setattr(hardware.shutil, "which", lambda name: f"/usr/bin/{name}")
    calls = []
    ok, why = hardware.mount_drive("/run/media/labatt/Labatt/models/x.gguf", fake_run(calls))
    assert ["udisksctl", "mount", "-b", "/dev/sda5"] in calls
    assert not ok and "could not be mounted" in why            # the file is still not there in this test

    calls.clear()
    ok, why = hardware.mount_drive("/run/media/labatt/Gone/x.gguf", fake_run(calls))
    assert not ok and "not connected" in why and not any(c[0] == "udisksctl" for c in calls)


def test_mount_drive_does_nothing_for_ordinary_paths(tmp_path):
    calls = []
    assert hardware.mount_drive(str(tmp_path / "missing.gguf"), fake_run(calls)) == (False, "")
    assert calls == []


# ---------------------------------------------------------------------------------------------- system plugins
class FakeDB:
    def __init__(self):
        self.rows = {}

    def get(self, table, key, key_name=None, **kw):
        return self.rows.get((table, key))

    def item_enabled(self, kind, item_id, default=True):
        return default


class FakePaths:
    def __init__(self, data):
        self.data = data


def write_plugin(folder, pid, name, **extra):
    folder.mkdir(parents=True)
    (folder / "plugin.json").write_text(json.dumps({"id": pid, "name": name, "version": "1.0", **extra}))


def test_plugins_installed_by_the_system_are_listed_with_their_server(tmp_path, monkeypatch):
    system = tmp_path / "system"
    write_plugin(system / "kimios", "kimios", "KimiOS",
                 mcpServers={"kimios": {"command": "/usr/libexec/kimios/kimios-mcp", "args": []}})
    write_plugin(tmp_path / "data" / "plugins" / "mine", "mine", "Mine")
    monkeypatch.setenv("KIMILM_SYSTEM_PLUGINS", str(system))
    p = plugins.Plugins(FakePaths(tmp_path / "data"), FakeDB(), secrets=None, bus=None)
    found = {x["id"]: x for x in p.all()}
    assert found["kimios"]["source"] == "system" and found["kimios"]["enabled"]
    assert found["mine"]["source"] == "user"
    conn = [c for c in p.connectors() if c["plugin"] == "kimios"]
    assert len(conn) == 1 and conn[0]["command"] == "/usr/libexec/kimios/kimios-mcp" and conn[0]["ready"]
    with pytest.raises(ValueError):
        p.uninstall("kimios")                  # part of the operating system: switch off, not remove
    assert conn[0]["system"] is True
    from kimilm import mcp
    connectors = mcp.Connectors.__new__(mcp.Connectors)
    connectors.plugins = p
    assert connectors.system_ids() == ["kimios:kimios"]      # every agent chat gets it (2.24.0)


def test_no_system_plugin_folder_is_fine(tmp_path, monkeypatch):
    monkeypatch.setenv("KIMILM_SYSTEM_PLUGINS", str(tmp_path / "does-not-exist"))
    p = plugins.Plugins(FakePaths(tmp_path / "data"), FakeDB(), secrets=None, bus=None)
    assert p.all() == []


# ---------------------------------------------------------------------------------------------- evaluation
def test_evaluation_releases_other_models_first_and_all_idle_models_at_the_end(tmp_path):
    from kimilm import evals

    class Runtime:
        def __init__(self):
            self.calls = []

        async def release(self, only=None, keep=()):
            self.calls.append(tuple(keep))
            return ["other"] if keep else ["model-a"]

    class Bus:
        def __init__(self):
            self.events = []

        def publish(self, name, **kw):
            self.events.append(name)

    class DB:
        def update(self, *a, **k):
            pass

        def all(self, *a, **k):
            return []

        def setting(self, key, default=None):
            return default

    class App:
        pass

    app = App()
    app.runtime, app.bus, app.db = Runtime(), Bus(), DB()
    app.paths = FakePaths(tmp_path)
    e = evals.Evals(app)
    e.current = {}

    async def one(run_id, model, task, root):
        return {"id": task["id"], "passed": True, "seconds": 1}
    e._one = one
    asyncio.run(e._run("eval_x", "model-a", [{"id": "t1", "title": "T1"}]))
    assert app.runtime.calls == [("model-a",), ()]
    assert app.bus.events.count("eval_released") == 2


# ---------------------------------------------------------------------------------------------- Windows memory limit
def test_engine_memory_limit_is_a_share_of_the_computers_memory():
    import psutil
    from kimilm import app_state

    class DB:
        def __init__(self, value):
            self.value = value

        def setting(self, key, default=None):
            return self.value if key == "engine_memory_percent" else default

    total = psutil.virtual_memory().total
    limit = app_state.App.memory_limit
    assert limit(type("A", (), {"db": DB(85)})()) == int(total * 0.85)
    assert limit(type("A", (), {"db": DB(0)})()) == 0                 # turned off
    assert limit(type("A", (), {"db": DB("junk")})()) == int(total * 0.85)
    assert limit(type("A", (), {"db": DB(150)})()) == 0               # nonsense: no limit rather than a wrong one


def test_contain_does_nothing_outside_windows():
    from kimilm import procs
    if os.name != "nt":
        assert procs.contain(10 ** 9) is None


# ---------------------------------------------------------------------------------------------- exploring while idle
class ExploreDB:
    def __init__(self, models, settings=None, active_jobs=0, last_job=None, evaluated=()):
        self.models, self.settings, self.active_jobs, self.last_job = models, dict(settings or {}), active_jobs, last_job
        self.evaluated, self.eval_rows = list(evaluated), {}

    def setting(self, key, default=None):
        return self.settings.get(key, default)

    def set_setting(self, key, value):
        self.settings[key] = value

    def one(self, sql, params=()):
        if "COUNT(*)" in sql:
            return {"n": self.active_jobs}
        return {"t": self.last_job}

    def all(self, sql, params=()):
        if "eval_runs" in sql:
            return [{"model": m} for m in self.evaluated]
        return list(self.models)

    def get(self, table, key, **kw):
        return self.eval_rows.get(key)


def explore_app(tmp_path, monkeypatch, **db_kw):
    import time as _time
    from kimilm import explore, hardware
    model_file = tmp_path / "m.gguf"
    model_file.write_text("x")
    models = db_kw.pop("models", [{"id": "qwen", "path": str(model_file), "bench": {}},
                                  {"id": "cloud:x", "path": "", "bench": {}}])
    db = ExploreDB(models, **db_kw)

    class Tunes:
        def __init__(self):
            self.tunes, self.started, self.stopped = {}, [], []

        def tune(self, model_id, llm):
            self.started.append(model_id)
            self.tunes[model_id] = {"state": "done", "best": "CPU only"}

        def stop_tune(self, model_id):
            self.stopped.append(model_id)
            self.tunes[model_id]["state"] = "stopped"

    class Runtime:
        servers = {}
        last_used = _time.monotonic() - 3600          # idle for an hour

    class Bus:
        def __init__(self):
            self.events = []

        def publish(self, name, **kw):
            self.events.append((name, kw))

    class App:
        pass
    app = App()
    app.db, app.models, app.runtime, app.bus, app.llm = db, Tunes(), Runtime(), Bus(), None
    app.evals = type("E", (), {"current": None})()
    app.log = lambda msg: None
    monkeypatch.setattr(hardware, "power", lambda: {"on_ac": True})
    monkeypatch.setattr(explore.Explorer, "quiet_processor", staticmethod(lambda: True))
    monkeypatch.setattr(explore.Explorer, "desktop_idle_minutes", staticmethod(lambda: None))
    return app, explore.Explorer(app)


def test_explorer_measures_an_unmeasured_local_model_when_idle(tmp_path, monkeypatch):
    app, ex = explore_app(tmp_path, monkeypatch)
    model, why = ex.check()
    assert why is None and model["id"] == "qwen"
    entry = asyncio.run(ex.explore(model))
    assert app.models.started == ["qwen"] and entry["result"] == "done" and entry["best"] == "CPU only"
    assert app.db.settings["explore_history"][-1]["model_id"] == "qwen"
    assert ex.check() == (None, "already explored in the last day")


def test_explorer_waits_for_quiet(tmp_path, monkeypatch):
    from kimilm import hardware
    app, ex = explore_app(tmp_path, monkeypatch, active_jobs=1)
    assert ex.check()[1] == "1 chat or task running"
    app, ex = explore_app(tmp_path, monkeypatch, settings={"explore_when_idle": False})
    assert ex.check()[1] == "switched off"
    app, ex = explore_app(tmp_path, monkeypatch)
    monkeypatch.setattr(hardware, "power", lambda: {"on_ac": False})
    assert ex.check()[1] == "on battery"
    app, ex = explore_app(tmp_path, monkeypatch)
    import time as _time
    app.runtime.last_used = _time.monotonic() - 60
    assert ex.check()[1].startswith("waiting for 30 idle minutes")


def test_explorer_skips_measured_and_missing_models(tmp_path, monkeypatch):
    from kimilm.db import now
    app, ex = explore_app(tmp_path, monkeypatch, models=[
        {"id": "fresh", "path": str(tmp_path / "m.gguf"), "bench": {"tune": {"at": now()}}},
        {"id": "gone", "path": "/run/media/u/Unplugged/x.gguf", "bench": {}}])
    assert ex.check()[0]["_what"] == "evaluation"          # measured, but never evaluated
    app, ex = explore_app(tmp_path, monkeypatch, evaluated=["fresh"], models=[
        {"id": "fresh", "path": str(tmp_path / "m.gguf"), "bench": {"tune": {"at": now()}}}])
    assert ex.check() == (None, "every local model is measured and evaluated")
    app, ex = explore_app(tmp_path, monkeypatch, settings={"explore_last_evaluation": now()}, models=[
        {"id": "fresh", "path": str(tmp_path / "m.gguf"), "bench": {"tune": {"at": now()}}}])
    assert ex.check() == (None, "every local model is measured and evaluated")      # one a week


def test_explorer_stops_when_the_user_starts_something(tmp_path, monkeypatch):
    app, ex = explore_app(tmp_path, monkeypatch)

    def tune(model_id, llm):
        app.models.started.append(model_id)
        app.models.tunes[model_id] = {"state": "running"}
        app.db.active_jobs = 1                       # the user starts a chat right away
    app.models.tune = tune
    from kimilm import explore
    real_sleep = asyncio.sleep
    monkeypatch.setattr(explore.asyncio, "sleep", lambda s: real_sleep(0))
    entry = asyncio.run(ex.explore(app.db.models[0]))
    assert app.models.stopped == ["qwen"] and entry["stopped"] == "a chat or task started"


# ---------------------------------------------------------------------------------------------- suggestions
def _at(day, hour):
    from datetime import datetime
    return datetime(2026, 11, day, hour, 5).astimezone().isoformat()     # local time, stored with its zone


def test_a_request_made_on_three_weekdays_becomes_a_schedule_suggestion():
    from kimilm import suggest
    rows = [{"content": "Summarise the new files in my reports folder", "created": _at(16, 8)},   # Monday
            {"content": "summarise the NEW files in my reports folder please", "created": _at(17, 8)},
            {"content": "Summarise new files in my reports folder (3 of them)", "created": _at(18, 9)},
            {"content": "Write a poem about rain", "created": _at(18, 10)},
            {"content": "hi", "created": _at(19, 8)}]
    found = suggest.repeated_requests(rows)
    assert len(found) == 1
    s = found[0]
    assert (s["days"], s["weekdays_only"], s["hour"], s["cron"]) == (3, True, 8, "0 8 * * 1-5")
    assert "reports folder" in s["prompt"]
    assert suggest.suggestion_id(s["prompt"]) == suggest.suggestion_id(rows[0]["content"] + " (3 of them)")


def test_the_same_day_twice_is_not_a_habit():
    from kimilm import suggest
    rows = [{"content": "Check the server logs for errors", "created": _at(16, 8)},
            {"content": "Check the server logs for errors", "created": _at(16, 15)},
            {"content": "Check the server logs for errors", "created": _at(17, 8)}]
    assert suggest.repeated_requests(rows) == []


def test_suggestions_are_off_until_switched_on():
    from kimilm import suggest

    class DB:
        def setting(self, key, default=None):
            return default
    app = type("A", (), {"db": DB()})()
    assert suggest.Suggestions(app).list() == {"enabled": False, "items": []}


def test_age_reads_utc_and_zoned_times():
    from datetime import datetime, timedelta, timezone
    from kimilm.explore import age
    hour_ago = datetime.now(timezone.utc) - timedelta(hours=1)
    assert abs(age(hour_ago.isoformat()).total_seconds() - 3600) < 5
    assert abs(age(hour_ago.replace(tzinfo=None).isoformat()).total_seconds() - 3600) < 5      # no zone: UTC
    assert abs(age(hour_ago.astimezone(timezone(timedelta(hours=3))).isoformat()).total_seconds() - 3600) < 5


def test_explorer_evaluates_and_stops_when_someone_uses_the_computer(tmp_path, monkeypatch):
    from kimilm import explore
    from kimilm.db import now
    app, ex = explore_app(tmp_path, monkeypatch, models=[
        {"id": "qwen", "path": str(tmp_path / "m.gguf"), "bench": {"tune": {"at": now()}}}])
    cancelled = []
    app.jobs = type("J", (), {"cancel": staticmethod(lambda job_id: cancelled.append(job_id))})()

    def start(model=None):
        app.db.eval_rows["eval_1"] = {"status": "running", "summary": {}}
        return {"id": "eval_1", "job_id": "job_1"}
    app.evals.start = start
    model, why = ex.check()
    assert why is None and model["_what"] == "evaluation"
    monkeypatch.setattr(explore.Explorer, "desktop_idle_minutes", staticmethod(lambda: 0.1))   # someone is back
    real_sleep = asyncio.sleep
    monkeypatch.setattr(explore.asyncio, "sleep", lambda s: real_sleep(0))
    entry = asyncio.run(ex.explore(model))
    assert cancelled == ["job_1"] and entry["stopped"] == "someone is using the computer"
    assert app.db.settings["explore_last_evaluation"]


def test_desktop_idle_time_from_gnome(monkeypatch):
    from kimilm import hardware
    if os.name == "nt":
        return
    monkeypatch.setattr(hardware.platform, "system", lambda: "Linux")
    monkeypatch.setattr(hardware.shutil, "which", lambda name: "/usr/bin/gdbus")
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", "unix:path=/run/user/1000/bus")
    assert hardware.user_idle_seconds(lambda cmd, timeout=3: "(uint64 90500,)\n") == 90.5
    assert hardware.user_idle_seconds(lambda cmd, timeout=3: "") is None              # not GNOME (kiosk, KDE)


# ---------------------------------------------------------------------------------------------- ARM64 Linux (2.25.0)
def test_arm64_linux_gets_its_own_llama_builds(monkeypatch):
    from kimilm import images, runtime
    monkeypatch.setattr(runtime.platform, "system", lambda: "Linux")
    monkeypatch.setattr(runtime.platform, "machine", lambda: "aarch64")
    assert runtime.os_key() == "linux-arm64"
    assert set(runtime.VERSIONS["backend_assets"]["linux-arm64"]) == {"cpu", "vulkan"}
    monkeypatch.setattr(runtime.platform, "machine", lambda: "x86_64")
    assert runtime.os_key() == "linux"
    monkeypatch.setattr(images.sys, "platform", "linux")
    monkeypatch.setattr(images.platform, "machine", lambda: "aarch64")
    assert images.os_key() == "linux-arm64" and images.SD_ASSETS.get("linux-arm64") is None   # no image engine build


# ---------------------------------------------------------------------------------------------- 2.26.0
def test_a_value_that_repeats_the_whole_call_is_unwrapped_or_refused():
    from kimilm import toolcheck
    from kimilm.tools import Tool
    tool = Tool("run_python", "Run Python", {"type": "object", "properties": {"code": {"type": "string"}},
                                              "required": ["code"]}, None, "python")
    tm = {"run_python": tool}
    whole = json.dumps({"code": "print(37 * 481 + 12)"})
    out = toolcheck.repair(tm, "run_python", {"code": whole})
    assert out["error"] is None and out["args"]["code"] == "print(37 * 481 + 12)" and out["notes"]
    cut = '{"code":"import numpy as np\\nK = 2.0\\nsettled_idx'
    out = toolcheck.repair(tm, "run_python", {"code": cut})
    assert out["error"] and "cut off" in out["error"]
    plain = toolcheck.repair(tm, "run_python", {"code": "x = {'code': 1}"})
    assert plain["error"] is None and plain["args"]["code"] == "x = {'code': 1}"


def test_a_lease_whose_task_ended_does_not_keep_a_model_in_use():
    from kimilm.runtime import Server

    async def main():
        s = Server({"id": "m"}, {"ctx": 8192}, "k")

        async def holder(leak):
            token = s.hold()
            if not leak:
                s.let_go(token)
        await asyncio.create_task(holder(False))
        assert s.users == 0
        await asyncio.create_task(holder(True))       # never gave it back: its task is gone, so it does not count
        assert s.users == 0 and not s.holder_tasks()
        token = s.hold()                               # held by this task, which is still running
        assert s.users == 1 and s.holder_tasks()
        s.let_go(token)
        assert s.users == 0
    asyncio.run(main())


def test_older_tool_results_are_shortened_to_fit_the_context():
    from kimilm.runner import Turn
    msgs = [{"role": "system", "content": "s"}] + [{"role": "tool", "content": "x" * 5000} for _ in range(4)]
    assert Turn.shorten_results(msgs)
    assert [len(m["content"]) < 1000 for m in msgs[1:]] == [True, True, False, False]   # the last two are kept
    assert not Turn.shorten_results(msgs[:1])


def test_a_run_that_ran_out_of_context_may_load_its_model_larger():
    from kimilm.orchestrator import RunFit

    class RT:
        def fit(self, model_id, need, parallel=1, top=None):
            return {"ctx": min(need, max(8192, top or 0)), "parallel": parallel}
    fit = RunFit()
    fit.want("m", 20000)
    assert fit.overrides(RT(), "m")["ctx"] == 8192         # the model's own setting is the ceiling…
    fit.grow("m", 20000)
    assert fit.overrides(RT(), "m")["ctx"] == 20000        # …until a step ran out of context


# ---------------------------------------------------------------------------------------------- usage and telemetry (2.27.0)
def _meter(tmp_path):
    from kimilm.cloud import USAGE
    from kimilm.db import DB
    from kimilm.meter import Meter
    db = DB(tmp_path / "u.db")
    return db, Meter(db, USAGE), USAGE


class _Srv:
    model_id = "qwen-9b"
    read_tps = 14.0


def test_usage_counts_calls_by_model_purpose_and_hour(tmp_path):
    import time as _t
    from kimilm.meter import purpose
    db, m, usage = _meter(tmp_path)
    db.insert("models", {"id": "qwen-9b", "name": "Qwen 9B"})
    db.insert("chats", {"id": "c1", "title": "Prices", "origin": "user"})
    usage.set({"chat_id": "c1", "purpose": "chat", "harness": "agent"})
    for _ in range(3):
        m.record_local(_Srv(), {"prompt_n": 200, "cache_n": 800, "predicted_n": 40, "prompt_ms": 14000, "predicted_ms": 10000}, 25)
    with purpose("planner"):
        m.record_local(_Srv(), {"prompt_n": 100, "predicted_n": 20, "prompt_ms": 7000, "predicted_ms": 5000}, 12)
    m.record_local(_Srv(), {}, 180, status="timeout", error="no token")
    s = m.summary(7)
    t = s["totals"]
    assert t["calls"] == 5 and t["failed"] == 1
    assert t["read"] == 700 and t["cached"] == 2400 and t["written"] == 140
    assert t["cache_percent"] == round(100 * 2400 / 3100)
    assert t["read_tps"] == round(700 / 49, 1) and t["write_tps"] == round(140 / 35, 1)
    assert s["by_model"][0]["name"] == "Qwen 9B" and s["by_model"][0]["share"] == 100
    assert {p["key"]: p["calls"] for p in s["by_purpose"]} == {"chat": 4, "planner": 1}
    now = _t.localtime()
    assert s["heat"][now.tm_wday][now.tm_hour] == t["tokens"]
    assert s["daily"][-1]["tokens"] == t["tokens"] and len(s["daily"]) == 7
    assert s["top_chats"][0]["title"] == "Prices"
    assert s["highlights"]["streak_days"] == 1
    assert s["highlights"]["cache_saved_seconds"] == round(2400 / t["read_tps"])
    assert s["latency"]["first_p50"] == 14.0


def test_usage_adds_older_replies_once_and_can_be_switched_off(tmp_path):
    from datetime import datetime, timedelta, timezone
    db, m, usage = _meter(tmp_path)
    db.insert("chats", {"id": "c2", "title": "Old", "origin": "schedule"})
    when = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
    db.insert("messages", {"id": "m1", "chat_id": "c2", "role": "assistant", "content": "x", "created": when,
                           "meta": {"model": "qwen-9b", "harness": "agent", "stats": {"model_calls": 3, "prompt_tokens": 500,
                                    "cached_tokens": 100, "output_tokens": 60, "seconds": 90}}})
    s = m.summary(7)
    assert s["totals"]["calls"] == 3 and s["totals"]["written"] == 60 and s["has_history"]
    assert s["by_purpose"][0]["key"] == "schedule"
    assert Meter_rows(db) == 1
    m._backfilled = False
    m.summary(7)                                   # once only
    assert Meter_rows(db) == 1
    db.set_setting("usage_enabled", False)
    m.record_local(_Srv(), {"prompt_n": 1}, 1)
    assert Meter_rows(db) == 1
    m.clear()
    assert m.summary(7)["totals"]["calls"] == 0


def Meter_rows(db):
    return db.one("SELECT COUNT(*) AS n FROM model_calls")["n"]


def test_online_calls_are_counted_with_their_time_and_cost(tmp_path):
    import time as _t
    from kimilm import cloud
    db, m, usage = _meter(tmp_path)

    class Prov:
        def record(self, *a):
            return 0.0123, False
    srv = type("S", (), {"model_id": "cloud:openai:gpt", "cloud": type("C", (), {"meter": m})(), "providers": Prov()})()
    a = cloud.Adapter.__new__(cloud.Adapter)
    a.s, a.providers = srv, Prov()
    cloud.CALL_START.set(_t.monotonic() - 2)
    out = a.meter(1000, 200)
    assert out["online"] and out["prompt_n"] == 1000
    row = db.one("SELECT * FROM model_calls")
    assert row["online"] == 1 and row["cost"] == 0.0123 and 1500 < row["total_ms"] < 10000


def test_the_llm_stream_is_metered_and_shown_as_reading_then_writing(tmp_path):
    from kimilm.llm import LLM, LLMTimeout
    from kimilm.telemetry import Telemetry
    db, m, usage = _meter(tmp_path)

    class RT:
        servers = {}
    rt = RT()
    rt.db, rt.meter = db, m
    rt.telemetry = Telemetry(rt, db)
    llm = LLM(rt)
    phases = []

    async def fake(server, body):
        phases.append([c["phase"] for c in rt.telemetry.calls.values()])
        yield "token", "a"
        phases.append([c["phase"] for c in rt.telemetry.calls.values()])
        yield "token", "b"
        yield "end", {"timings": {"prompt_n": 50, "predicted_n": 2, "prompt_ms": 1000, "predicted_ms": 500}}

    async def broken(server, body):
        yield "token", "a"
        raise LLMTimeout("stuck", "stall")

    async def go():
        llm._stream = fake
        async for _ in llm._events(_Srv(), {}):
            pass
        llm._stream = broken
        with pytest.raises(LLMTimeout):
            async for _ in llm._events(_Srv(), {}, purpose="snapshot"):
                pass
    asyncio.run(go())
    assert phases == [["reading"], ["writing"]]
    assert rt.telemetry.calls == {} and rt.telemetry._written == 3
    rows = db.all("SELECT status, purpose, read_tokens FROM model_calls ORDER BY id")
    assert [r["status"] for r in rows] == ["ok", "timeout"] and rows[0]["read_tokens"] == 50
    assert rows[1]["purpose"] == "snapshot"


def test_telemetry_samples_keeps_history_marks_and_kimios_readings(tmp_path, monkeypatch):
    import time as _t
    from kimilm import telemetry
    from kimilm.db import DB
    db = DB(tmp_path / "t.db")
    kos = tmp_path / "telemetry.json"
    kos.write_text(json.dumps({"gpus": [{"card": "card0", "util": 37.5}], "power_cpu_w": 9.2, "fan_rpm": 2400,
                               "throttled": False, "slice_mem_mb": 6000, "slice_max_mb": 27000}))
    monkeypatch.setattr(telemetry, "KIMIOS_FILE", str(kos))

    class RT:
        servers = {}
    t = telemetry.Telemetry(RT(), db, interval=0.2)
    t.mark("Loaded Qwen", "load")
    t.start()
    try:
        _t.sleep(1.1)
        h = t.history(60)
        assert len(h["samples"]) >= 3 and h["running"]
        s = h["latest"]
        assert 0 <= s["cpu"] <= 100 and s["mem_used_mb"] > 0 and s["kimilm_mem_mb"] > 0
        assert s["kimios"] and s["gpu"] == 37.5 and s["power_cpu_w"] == 9.2 and s["slice_max_mb"] == 27000
        assert h["marks"][0]["text"] == "Loaded Qwen"
        assert set(h["samples"][-1]) <= set(telemetry.SCALARS) | {"t"}
        top = t.processes()
        assert top["cpu"] and any(p["kimilm"] for p in top["memory"] + top["cpu"]) or top["memory"]
        t.set_enabled(False)
        assert t._thread is None
        n = len(t.fine)
        _t.sleep(0.5)
        assert len(t.fine) == n                          # stopped
        t.set_enabled(True)
        _t.sleep(0.5)
        assert len(t.fine) > n
    finally:
        t.stop()
    kos.write_text("{}")
    os.utime(kos, (0, 0))                                # an old file: the service is not running
    assert t._kimios() is None


def test_telemetry_minute_averages_keep_peaks():
    from kimilm.telemetry import Telemetry
    rows = [{"t": i, "cpu": v, "gpu": None} for i, v in enumerate([10, 90, 20])]
    agg = Telemetry._aggregate(rows)
    assert agg["cpu"] == 40 and agg["cpu_max"] == 90 and agg["gpu"] is None


# ---------------------------------------------------------------------------------------------- 2.28.0
def test_connector_tools_are_found_by_stem_and_by_their_short_name():
    from kimilm.runner import rank_tools, resolve_tool
    from kimilm.tools import Tool
    S = {"type": "object", "properties": {}}
    mk = lambda n, d: Tool("mcp__kimios_kimios__" + n, "[KimiOS] " + d, S, None, "connector")  # noqa: E731
    tools = [mk("machine", "This computer's hardware."),
             mk("setting_get", "Read a desktop setting (gsettings schema and key)."),
             mk("control_simulate", "Practise a controller. Compare settings before it touches a device."),
             mk("setting_set", "Change an allowed desktop or display setting: dark or light mode (colour scheme, "
                               "theme: org.gnome.desktop.interface color-scheme).")]
    found = [t.name.rsplit("__", 1)[-1] for t in rank_tools(tools, "display settings color scheme")]
    assert found[0] == "setting_set" and "setting_get" in found
    assert rank_tools(tools, "zzz") == [] and len(rank_tools(tools, "")) == 4
    assert resolve_tool(tools, "machine").name == "mcp__kimios_kimios__machine"
    assert resolve_tool(tools, "mcp__other__machine").name == "mcp__kimios_kimios__machine"
    assert resolve_tool(tools, "nothing") is None


# ---------------------------------------------------------------------------------------------- 2.29.0
class _Bus:
    def __init__(self):
        self.events = []

    def publish(self, kind, **data):
        self.events.append({"kind": kind, **data})


class _Settings:
    def __init__(self, **values):
        self.values = values

    def setting(self, key, default=None):
        return self.values.get(key, default)

    def set_setting(self, key, value):
        self.values[key] = value


def _fake_app(tmp_path, **settings):
    from types import SimpleNamespace
    (tmp_path / "data").mkdir(exist_ok=True)
    return SimpleNamespace(paths=SimpleNamespace(data=tmp_path / "data"), db=_Settings(**settings), bus=_Bus(),
                           log=lambda *a: None)


def _w(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def _usb(root, name, vid, pid, product, interfaces, maker="", serial=None, driver_root=None):
    """A USB device as sysfs shows it: the device under /sys/devices, symlinks in /sys/bus/usb/devices."""
    dev = root / "sys/devices/pci0000:00/usb1" / name
    for k, v in {"idVendor": vid, "idProduct": pid, "product": product, "manufacturer": maker,
                 "busnum": "1", "devnum": name.split("-")[-1], "speed": "480"}.items():
        _w(dev / k, v + "\n")
    if serial:
        _w(dev / "serial", serial)
    link_dir = root / "sys/bus/usb/devices"
    link_dir.mkdir(parents=True, exist_ok=True)
    (link_dir / name).symlink_to(dev)
    for i, (cls, sub, proto, drv) in enumerate(interfaces):
        intf = dev / f"{name}:1.{i}"
        for k, v in {"bInterfaceClass": cls, "bInterfaceSubClass": sub, "bInterfaceProtocol": proto}.items():
            _w(intf / k, v)
        _w(intf / "modalias", f"usb:v{vid.upper()}p{pid.upper()}d0100dc00dsc00dp00ic{cls}isc{sub}ip{proto}in0{i}")
        if drv:
            target = root / "sys/bus/usb/drivers" / drv
            target.mkdir(parents=True, exist_ok=True)
            (intf / "driver").symlink_to(target)
        (link_dir / intf.name).symlink_to(intf)
    return dev


def _edid(name, maker="DEL"):
    raw = bytearray(128)
    raw[:8] = b"\x00\xff\xff\xff\xff\xff\xff\x00"
    word = sum((ord(c) - 64) << s for c, s in zip(maker, (10, 5, 0)))
    raw[8], raw[9] = word >> 8, word & 0xff
    raw[21], raw[22] = 53, 30
    raw[54:72] = b"\x00\x00\x00\xfc\x00" + name.encode().ljust(13, b"\n")[:13]
    return bytes(raw)


def _fake_sys(root):
    _usb(root, "1-1", "18d1", "4ee7", "Pixel 8", [("ff", "42", "01", None), ("06", "01", "01", None)],
         maker="Google", serial="34AB12")
    _usb(root, "1-2", "046d", "c52b", "USB Receiver", [("03", "01", "01", "usbhid"), ("03", "01", "02", "usbhid")],
         maker="Logitech")
    pico = _usb(root, "1-3", "2e8a", "000a", "Pico", [("02", "02", "00", "cdc_acm"), ("0a", "00", "00", "cdc_acm")],
                maker="Raspberry Pi", serial="E66")
    _usb(root, "1-4", "1d6b", "0002", "hub", [("09", "00", "00", "hub")])
    tty = root / "sys/class/tty/ttyACM0"
    tty.mkdir(parents=True)
    (tty / "device").symlink_to(pico / "1-3:1.0")
    drm = root / "sys/class/drm"
    _w(drm / "card1-HDMI-A-1/status", "connected")
    _w(drm / "card1-HDMI-A-1/modes", "1920x1080\n1280x720\n")
    (drm / "card1-HDMI-A-1/edid").write_bytes(_edid("DELL P2419H"))
    _w(drm / "card1-eDP-1/status", "connected")
    _w(drm / "card1-DP-1/status", "disconnected")
    _w(root / "proc/bus/input/devices",
       'I: Bus=0005 Vendor=05ac Product=024f Version=0001\nN: Name="Keychron K2"\nP: Phys=aa:bb\n'
       'H: Handlers=sysrq kbd leds event7\nB: LED=1f\n\n'
       'I: Bus=0019 Vendor=0000 Product=0001\nN: Name="Power Button"\nH: Handlers=kbd event2\n\n')


def test_usb_devices_are_told_apart_by_what_they_say_about_themselves():
    from kimilm.devices import usb_kind
    I = lambda *c: [{"class": a, "subclass": b, "protocol": p} for a, b, p in c]  # noqa: E731
    assert usb_kind("18d1", "4ee7", "Pixel 8", I((0xff, 0x42, 0x01)))[0] == "phone"
    assert usb_kind("04e8", "6860", "SAMSUNG_Android", I((0x06, 1, 1)))[0] == "phone"
    assert usb_kind("046d", "c52b", "USB Receiver", I((3, 1, 1), (3, 1, 2))) == ("keyboard", "Keyboard and mouse "
                                                                                 "receiver (dongle)")
    assert usb_kind("2e8a", "0003", "RP2 Boot", I((8, 6, 80)))[1].startswith("Raspberry Pi Pico in boot mode")
    assert usb_kind("0525", "a4a2", "RNDIS", I((2, 6, 0)))[0] == "board"
    assert usb_kind("1a86", "7523", "USB Serial", I((0xff, 1, 2)))[0] == "serial"
    assert usb_kind("1234", "0001", "CO2 Sensor", I((3, 0, 0)))[0] == "sensor"
    assert usb_kind("8087", "0026", "", I((0xe0, 1, 1)))[0] == "bluetooth"


def test_linux_devices_are_read_from_sys_with_ports_displays_and_bluetooth_input(tmp_path):
    from kimilm.devices import Devices, edid_info
    _fake_sys(tmp_path)
    dv = Devices(_fake_app(tmp_path), root=tmp_path)
    found = {d["id"]: d for d in dv._linux()}
    assert found["usb:1-1"]["kind"] == "phone" and found["usb:1-1"]["name"] == "Google Pixel 8"
    assert found["usb:1-2"]["kind"] == "keyboard" and found["usb:1-2"]["drivers"] == ["usbhid"]
    pico = found["usb:1-3"]
    assert pico["kind"] == "board" and pico["ports"] == ["/dev/ttyACM0"] and pico["drivers"] == ["cdc_acm"]
    assert "usb:1-4" not in found                                         # a hub is not a device of its own
    hdmi = found["display:card1-HDMI-A-1"]
    assert hdmi["name"] == "DELL P2419H" and hdmi["connection"] == "HDMI" and not hdmi["internal"]
    assert hdmi["details"]["preferred_mode"] == "1920x1080" and hdmi["details"]["maker"] == "DEL"
    assert found["display:card1-eDP-1"]["internal"] and "display:card1-DP-1" not in found
    kb = found["input:keychron-k2"]
    assert kb["kind"] == "keyboard" and kb["connection"] == "Bluetooth"
    assert not any("power" in k for k in found)                           # a power button is not a keyboard
    assert edid_info(b"junk") == {}
    acts = {a["name"]: a for a in dv.actions(pico)}
    assert acts["serial_write"]["physical"] and not acts["serial_read"]["changes"]
    phone_acts = [a["name"] for a in dv.actions(found["usb:1-1"])]
    assert {"phone_info", "pull", "screenshot", "shell"} <= set(phone_acts)
    assert "brightness" in [a["name"] for a in dv.actions(hdmi)]


def test_devices_coming_and_going_are_announced_once(tmp_path):
    import shutil as _sh
    from kimilm.devices import Devices
    _fake_sys(tmp_path)
    app = _fake_app(tmp_path)
    dv = Devices(app, root=tmp_path)

    async def go():
        first = await dv.look(announce=True, fresh=True)          # what is there at start is not announced
        assert not [e for e in app.bus.events if e["kind"] == "notify"]
        _usb(tmp_path, "1-5", "2341", "0043", "Uno", [("02", "02", "01", "cdc_acm")], maker="Arduino")
        await dv.look(announce=True)
        said = [e for e in app.bus.events if e["kind"] == "notify"]
        assert len(said) == 1 and said[0]["title"] == "Connected: Arduino Uno" and said[0]["level"] == "device"
        (tmp_path / "sys/bus/usb/devices/1-1").unlink()
        for p in (tmp_path / "sys/bus/usb/devices").glob("1-1:*"):
            p.unlink()
        await dv.look(announce=True)
        said = [e for e in app.bus.events if e["kind"] == "notify"]
        assert said[-1]["title"] == "Disconnected: Google Pixel 8" and not said[-1]["arrived"]
        assert any(e["kind"] == "devices" for e in app.bus.events)
        return first
    assert len(asyncio.run(go())) >= 5
    _sh.rmtree(tmp_path / "sys")


@posix_only
def test_a_serial_port_is_read_and_written(tmp_path):
    import threading
    from kimilm.devices import serial_exchange
    master, slave = os.openpty()
    port = os.ttyname(slave)

    def board():                                         # answers a line like a MicroPython prompt would
        import time as _t
        _t.sleep(0.2)
        os.write(master, b"temp=21.5\r\n")
    threading.Thread(target=board).start()
    got = serial_exchange(port, 115200, None, 1.0)
    assert "temp=21.5" in got
    out = serial_exchange(port, 9600, "print(1)", 0.3)
    assert out.startswith("Sent 'print(1)'")
    assert os.read(master, 100).startswith(b"print(1)\r\n")
    os.close(master)
    os.close(slave)


def test_programs_install_into_kimilms_toolbox_on_an_image_based_system(tmp_path, monkeypatch):
    from kimilm import installer
    app = _fake_app(tmp_path)
    calls = []

    async def run(app_, argv, timeout=1800, on_status=None, owner=None, env=None):
        calls.append(argv)
        if argv[:2] == ["toolbox", "list"]:
            return 0, "CONTAINER ID  CONTAINER NAME\n"
        if "rpm" in argv:
            return 0, "/usr/bin/adb\n/usr/bin/fastboot\n/usr/share/doc/x\n"
        return 0, ""
    monkeypatch.setattr(installer, "_run", run)
    monkeypatch.setattr(installer, "computer", lambda: {"os": "linux", "immutable": True, "toolbox": True,
                                                        "flatpak": True, "brew": False, "managers": []})
    out = asyncio.run(installer.install(app, "adb", on_status=lambda t: None, by="test"))
    assert ["toolbox", "create", "-y", installer.TOOLBOX] in calls
    assert ["toolbox", "run", "-c", installer.TOOLBOX, "sudo", "dnf", "install", "-y", "android-tools"] in calls
    launcher = installer.tools_dir(app) / "bin" / "adb"
    assert launcher.exists() and f"toolbox run -c {installer.TOOLBOX} /usr/bin/adb" in launcher.read_text()
    assert out["found"] == str(launcher) and out["how"].startswith("toolbox")
    rec = installer.installed(app)[0]
    assert rec["name"] == "adb" and str(launcher) in rec["launchers"]
    env = installer.with_path(app, {"PATH": "/usr/bin"})
    assert env["PATH"].split(os.pathsep)[0] == str(installer.tools_dir(app) / "bin")
    asyncio.run(installer.remove(app, "adb"))
    assert not launcher.exists() and installer.installed(app) == []
    assert installer.kind_of("org.gimp.GIMP") == "app" and installer.kind_of("chrome-for-testing") == "browser"
    assert installer.kind_of("pip:requests") == "python" and installer.kind_of("nmap") == "command"
    with pytest.raises(installer.InstallError):
        asyncio.run(installer.install(app, "adb; rm -rf /"))


def test_a_program_that_needs_a_password_reads_as_needing_the_user(tmp_path, monkeypatch):
    from kimilm import installer, recovery
    app = _fake_app(tmp_path)

    async def run(app_, argv, timeout=1800, on_status=None, owner=None, env=None):
        return (1, "sudo: a password is required") if argv[:2] == ["sudo", "-n"] else (0, "")
    monkeypatch.setattr(installer, "_run", run)
    monkeypatch.setattr(installer, "computer", lambda: {"os": "linux", "immutable": False, "toolbox": False,
                                                        "flatpak": False, "brew": False, "managers": ["apt"]})
    monkeypatch.setattr(installer, "which", lambda app_, name: None)
    with pytest.raises(installer.InstallError) as err:
        asyncio.run(installer.install(app, "ffmpeg"))
    assert "sudo apt-get install -y ffmpeg" in str(err.value)
    assert recovery.classify(str(err.value)) == "permission"


def test_a_missing_program_is_installed_not_asked_about():
    from kimilm import recovery
    assert recovery.fast_rule({"class": "missing", "reason": 'Browser "chromium" is not installed. Run `npx '
                                                             '@playwright/mcp install-browser chromium`'}) == "install"
    assert recovery.fast_rule({"class": "approach", "need": "tool", "reason": "bash: nmap: command not found"}) == "install"
    assert recovery.fast_rule({"class": "missing", "reason": "No image model is installed"}) == "handover"
    assert recovery.fast_rule({"class": "permission", "reason": "the user declined"}) == "ask"


def test_the_browser_helper_installs_its_browser_when_it_is_missing(tmp_path):
    from kimilm.services import Services
    app = _fake_app(tmp_path, install_programs=True)
    sv = Services(app)
    answers = [(False, 'Error: Browser "chromium" is not installed; expected executable at /x. Run `npx '
                       '@playwright/mcp install-browser chromium` to install'), (True, "page")]
    did = []

    async def call(key, name, args, timeout=120):
        return answers.pop(0)

    async def install(target, on_status=None):
        did.append(target)

    async def nothing(*a):
        did.append("restart")
    sv._browser_call, sv.install_browser, sv.close_browser, sv.restart_browser = call, install, nothing, nothing
    assert asyncio.run(sv.browser_call("c1", "browser_navigate", {})) == (True, "page")
    assert did == ["chromium", "restart", "restart"]


def test_auto_approve_is_read_at_every_approval(tmp_path):
    from types import SimpleNamespace
    from kimilm.runner import Turn
    from kimilm.tools import Tool
    app = _fake_app(tmp_path)
    app.approvals = {}
    app.jobs = SimpleNamespace(set_status=lambda *a, **k: None)
    t = Turn.__new__(Turn)
    t.app, t.db, t.emit = app, app.db, (lambda *a, **k: None)
    t.chat, t.parent_chat, t.job = {"id": "c1", "title": "x", "parent_chat_id": "lead"}, {"id": "lead"}, {"id": "j"}
    t._auto_payload, t.policy, t.allowed_always = False, None, set()
    tool = Tool("write_file", "", {}, None, "files", changes=True)

    async def go():
        waiting = asyncio.create_task(t.approve(tool, {}, "write it"))
        always = asyncio.create_task(t.approve(tool, {}, "pay", ignore_auto=True))
        await asyncio.sleep(0.2)
        assert not waiting.done() and len(app.approvals) == 2
        note = [e for e in app.bus.events if e["kind"] == "notify"][0]
        assert note["level"] == "action" and note["approval_id"] in app.approvals
        app.db.set_setting("chat_auto_approve:lead", True)     # switched on in the lead's chat
        assert await asyncio.wait_for(waiting, 5) is True
        assert not always.done()                               # paying still asks
        always.cancel()
    asyncio.run(go())
    app.db.values.clear()
    assert t.auto_approve is False
    t.job = {"id": "j", "kind": "schedule"}
    assert t.auto_approve is True                              # unattended work approves on its own by default
    app.db.set_setting("unattended_auto_approve", False)
    assert t.auto_approve is False


def test_planners_are_told_that_agents_think_install_and_are_approved():
    from types import SimpleNamespace
    from kimilm.orchestrator import crew_facts
    turn = SimpleNamespace(db=_Settings(), auto_approve=True)
    text = crew_facts(turn)
    assert "thinks before it acts" in text and "install_program" in text and "approved in advance" in text
    turn = SimpleNamespace(db=_Settings(thinking_default=False, install_programs=False), auto_approve=False)
    assert crew_facts(turn) == ""


def test_a_chat_reply_that_took_a_while_tells_you_when_it_is_done(tmp_path):
    from types import SimpleNamespace
    from kimilm.db import DB
    from kimilm.jobs import Jobs
    db = DB(tmp_path / "j.db")
    app = SimpleNamespace(db=db, bus=_Bus(), log=lambda *a: None)
    jobs = Jobs(app)
    db.insert("chats", {"id": "c1", "title": "Prices"})
    db.insert("messages", {"id": "m1", "chat_id": "c1", "role": "assistant", "content": "The prices rose 4 %.",
                           "created": "2026-11-21T10:00:00+00:00"})
    db.insert("jobs", {"id": "j1", "kind": "chat", "title": "Prices", "status": "running", "chat_id": "c1",
                       "created": "2026-11-21T09:00:00+00:00", "started": "2026-11-21T09:00:00+00:00"})
    row = db.get("jobs", "j1")
    assert jobs.worth_telling(row, "done")
    jobs.tell_done(row, "done", None)
    e = app.bus.events[-1]
    assert e["title"] == "Done: Prices" and e["body"] == "The prices rose 4 %." and e["level"] == "done"
    assert not jobs.worth_telling({**row, "kind": "agent"}, "done")
    assert not jobs.worth_telling({**row, "payload": {"mission": {}}}, "done")
    db.set_setting("notify_done_seconds", 0)
    assert not jobs.worth_telling(row, "done")


# ---------------------------------------------------------------------------------------------- 2.30.0
def test_a_physical_tool_asks_a_person_for_a_real_device_and_not_for_a_simulated_one(tmp_path):
    from types import SimpleNamespace
    from kimilm.runner import Turn
    from kimilm.tools import Tool
    app = _fake_app(tmp_path)
    app.approvals = {}
    app.jobs = SimpleNamespace(set_status=lambda *a, **k: None)
    t = Turn.__new__(Turn)
    t.app, t.db, t.emit = app, app.db, (lambda *a, **k: None)
    t.chat, t.parent_chat, t.job = {"id": "c1", "title": "x"}, None, {"id": "j"}
    t._auto_payload, t.policy, t.allowed_always = True, None, {"kimios__controller"}   # auto-approve and "always"
    tool = Tool("kimios__controller", "", {}, None, "connector", changes=False, physical=True)

    async def go():
        assert await t.approve(tool, {"device": "sim-fridge", "action": "start"}, "start") is True
        real = asyncio.create_task(t.approve(tool, {"device": "fridge-kitchen", "action": "start"}, "start"))
        await asyncio.sleep(0.2)
        assert not real.done() and len(app.approvals) == 1           # neither auto nor "always" let it through
        assert next(iter(app.approvals.values()))["always_asks"]
        real.cancel()
    asyncio.run(go())


def test_kimios_bench_devices_join_the_device_list(tmp_path, monkeypatch):
    import socketserver
    import threading
    from kimilm import bench
    from kimilm.devices import Devices
    sock = tmp_path / "envelope.sock"
    rows = [{"id": "sim-fridge", "model": "simulated two-compartment refrigerator", "kind": "appliance",
             "simulated": True, "driver": 2, "mode": "custom"},
            {"id": "sim-air", "model": "simulated air sensor", "kind": "sensor", "simulated": True, "driver": None,
             "mode": "no driver"}]

    class H(socketserver.StreamRequestHandler):
        def handle(self):
            req = json.loads(self.rfile.readline())
            out = {"ok": True, "devices": rows} if req["op"] == "devices" else {"ok": False, "error": "no driver"}
            self.wfile.write((json.dumps(out) + "\n").encode())
    srv = socketserver.ThreadingUnixStreamServer(str(sock), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setenv("KIMIOS_ENVELOPE_SOCKET", str(sock))
    assert bench.available()
    got = {d["id"]: d for d in bench.listing_sync() and [bench.as_device(r) for r in bench.listing_sync()]}
    fridge = got["bench:sim-fridge"]
    assert fridge["kind"] == "appliance" and fridge["state"] == "driver v2 · custom" and fridge["simulated"]
    assert got["bench:sim-air"]["state"] == "no driver yet"
    dv = Devices(_fake_app(tmp_path), root=tmp_path)
    assert [a["name"] for a in dv.actions(fridge)] == ["info"]        # driven through KimiOS's tools only
    assert "bench_event" in dv.next_step(fridge)
    try:
        asyncio.run(bench.envelope({"op": "history", "device": "sim-air"}))
        raise AssertionError("expected a refusal")
    except bench.BenchError as exc:
        assert "no driver" in str(exc)
    srv.shutdown()
    monkeypatch.setenv("KIMIOS_ENVELOPE_SOCKET", str(tmp_path / "none.sock"))
    assert not bench.available() and bench.listing_sync() == []


# ---------------------------------------------------------------------------------------------- 2.31.0
def test_plan_width_counts_the_steps_that_can_run_together():
    from kimilm.orchestrator import plan_width
    T = lambda deps, model=None, status="waiting": {"depends_on": deps, "model": model, "status": status}  # noqa: E731
    two_topics = {"a": T([]), "b": T([]), "c": T(["a", "b"])}
    assert plan_width(two_topics) == 2
    chain = {"a": T([]), "b": T(["a"]), "c": T(["b"])}
    assert plan_width(chain) == 1
    fan = {"get": T([]), "x": T(["get"]), "y": T(["get"]), "z": T(["get"]), "report": T(["x", "y", "z"])}
    assert plan_width(fan) == 3
    fan["x"]["status"] = "done"
    assert plan_width(fan) == 2                                   # what is done no longer counts
    mixed = {"a": T([], "m1"), "b": T([], "m1"), "c": T([], "cloud:x")}
    assert plan_width(mixed, "m1") == 2 and plan_width(mixed) == 3


def test_reply_slots_are_as_many_as_memory_holds():
    from types import SimpleNamespace
    from kimilm.runtime import Runtime
    GB = 2**30
    fake = SimpleNamespace(fit=lambda m, tokens, n, top=None: {"ctx": 16384, "parallel": n},
                           memory=lambda m, over: {"free": 6 * GB, "reclaimable": 0,
                                                   "need": int(4 * GB + over["parallel"] * 0.5 * GB)})
    assert Runtime.slots_for(fake, "m", 16000, 4) == 2            # 4+2×0.5+1 margin ≤ 6; three slots would not fit
    fake.memory = lambda m, over: {"free": 20 * GB, "reclaimable": 0, "need": 5 * GB}
    assert Runtime.slots_for(fake, "m", 16000, 4) == 4
    fake.memory = lambda m, over: {"free": 1 * GB, "reclaimable": 0, "need": 5 * GB}
    assert Runtime.slots_for(fake, "m", 16000, 4) == 1


def test_auto_order_starts_independent_steps_together_on_one_local_model(tmp_path):
    from types import SimpleNamespace
    from kimilm.orchestrator import Orchestra, RunFit
    o = Orchestra.__new__(Orchestra)
    o.db = _Settings(max_parallel_agents=4)
    o.order, o.sequence, o.max_parallel = "auto", False, 4
    o.fit = RunFit(mode="auto")
    o.fit.slots["m1"] = 3                                         # two agents and the planner's checks
    o.turn = SimpleNamespace(model_id="m1")
    o.app = SimpleNamespace(models=SimpleNamespace(get_any=lambda m: {}))
    o.model_name = lambda m: m
    W = lambda deps, model="m1": {"status": "waiting", "depends_on": deps, "model": model}  # noqa: E731
    o.tasks = {"a": {**W([]), "id": "a"}, "b": {**W([]), "id": "b"}, "c": {**W([]), "id": "c"},
               "d": {**W(["a"]), "id": "d"}, "e": {**W([], "m2"), "id": "e"}, "f": {**W([], "cloud:x"), "id": "f"}}
    ids = [t["id"] for t in o.startable()]
    assert [i for i in ids if i != "f"][:2] == ["a", "b"] and "c" not in ids and "d" not in ids
    assert "f" in ids                                             # an online model runs alongside
    assert "e" not in ids and "one local model at a time" in o.tasks["e"]["wait_reason"]
    assert "free reply slot" in o.tasks["c"]["wait_reason"]
    assert o.fit.overrides(SimpleNamespace(fit=lambda m, t, n, top=None: {"ctx": 8192, "parallel": n}), "m1") == \
        {"ctx": 8192, "parallel": 3}
    o.order, o.sequence = "sequence", True
    assert [t["id"] for t in o.startable()] == ["a"]


def _eval_app(rows):
    from types import SimpleNamespace
    return SimpleNamespace(db=SimpleNamespace(all=lambda sql, args=(): rows))


def test_skill_profiles_count_the_newest_result_of_each_task():
    """2.32.0: Check this setup's tasks are tagged with skills; a model's profile is the newest result per task."""
    from kimilm import abilities
    from kimilm.evals import TASKS
    assert {s for t in TASKS for s in t["skills"]} == set(abilities.SKILL_IDS)
    assert all(sum(1 for t in TASKS if k in t["skills"]) >= 1 for k in abilities.SKILL_IDS)
    rows = [  # newest first, as the query orders them
        {"model": "big", "created": "2026-11-20", "version": "2.32.0", "results": [
            {"id": "sources", "passed": True, "seconds": 40, "read": 900},
            {"id": "browse", "passed": True, "seconds": 30, "read": 800},
            {"id": "plan", "passed": True, "seconds": 20, "read": 700}]},
        {"model": "small", "created": "2026-11-19", "version": "2.32.0", "results": [
            {"id": "sources", "passed": False, "seconds": 10, "read": 500},
            {"id": "find", "passed": True, "seconds": 5, "read": 300},
            {"id": "browse", "passed": True, "seconds": 9, "read": 400},
            {"id": "plan", "passed": False, "seconds": 8, "read": 300},
            {"id": "calc", "passed": False, "error": "LLMUnreachable: gone"}]},      # never worked: no verdict
        {"model": "big", "created": "2026-11-01", "version": "2.31.0", "results": [
            {"id": "sources", "passed": False, "seconds": 90, "read": 900}]},           # older: replaced
    ]
    profs = abilities.profiles(_eval_app(rows))
    assert profs["big"]["skills"]["research"] == {"passed": 1, "ran": 1, "seconds": 40.0, "score": 1.0}
    assert profs["small"]["skills"]["research"]["passed"] == 1 and profs["small"]["skills"]["research"]["ran"] == 2
    assert "data" not in profs["small"]["skills"]
    assert profs["big"]["tested"] == "2026-11-20"
    cands = [{"id": "small", "name": "Small 4B", "kind": "local", "strength": 2, "role": "worker"},
             {"id": "big", "name": "Big 14B", "kind": "local", "strength": 3, "role": "worker"},
             {"id": "cloud:x", "name": "Online X", "kind": "cloud", "strength": 5, "role": "strategist"}]
    mid, why = abilities.best_for("research", cands, profs, "small")
    assert mid == "big" and "1/1 research" in why and "Small 4B passed 1/2" in why
    assert abilities.best_for("browsing", cands, profs, "small") == (None, "")    # both pass: no reason to swap
    assert abilities.best_for("coding", cands, profs, "small") == (None, "")      # nobody tested: no guess
    better = abilities.planners(cands, profs, "small")
    assert [c["id"] for c, _ in better] == ["big", "cloud:x"] and "1/1 planning" in better[0][1]
    text = abilities.brief(cands, profs, "small")
    assert "small = Small 4B" in text and "research 1/2" in text and "the default model" in text
    assert "Online X (online, paid per use): not tested here; strength 5 of 5" in text


def test_planned_steps_go_to_the_model_that_measured_best_at_their_kind_of_work():
    from types import SimpleNamespace
    from kimilm.orchestrator import Orchestra, plan_schema
    o = Orchestra.__new__(Orchestra)
    o.turn = SimpleNamespace(model_id="small")
    o.logs = []
    o.logline = o.logs.append
    o.model_name = lambda m: m
    cands = [{"id": "small", "name": "Small", "kind": "local"}, {"id": "big", "name": "Big", "kind": "local"}]
    o.choices = {"cands": cands, "profs": {"small": {"skills": {"research": {"passed": 0, "ran": 2, "score": 0.0,
                                                                            "seconds": 9}}},
                                           "big": {"skills": {"research": {"passed": 2, "ran": 2, "score": 1.0,
                                                                          "seconds": 30}}}}}
    steps = [{"id": "t1", "skill": "research"}, {"id": "t2", "skill": "writing"}, {"id": "t3"}]
    o.assign_by_skill(steps)
    assert steps[0]["model"] == "big" and steps[0]["model_by"] == "results" and "2/2 research" in steps[0]["model_why"]
    assert "model" not in steps[1] and "model" not in steps[2]
    assert o.choice_ids() == ["small", "big"]
    schema = plan_schema(["agent"], ["worker"], 4, True, models=["small", "big"], skills=["research"],
                         planners=["big"])
    task = schema["properties"]["tasks"]["items"]["properties"]
    assert task["model"]["enum"] == ["small", "big"] and task["skill"]["enum"] == ["research"]
    assert schema["properties"]["planner"]["enum"] == ["big"] and schema["properties"]["model"]["enum"]
    assert "planner" not in plan_schema(["agent"], ["worker"], 4, True)["properties"]


def test_a_snapshot_is_taken_once_before_the_first_change_of_an_unattended_reply(tmp_path, monkeypatch):
    """2.32.0 (KimiOS 0.11.0): before an auto-approved change, KimiOS keeps the home folder as it was."""
    import asyncio
    import sys
    from types import SimpleNamespace
    from kimilm import undo
    from kimilm.runner import Turn
    from kimilm.tools import Tool
    log = tmp_path / "calls.txt"
    cli = tmp_path / "kimios-snapshot"
    cli.write_text(f"#!{sys.executable}\nimport json, sys\nopen({str(log)!r}, 'a').write(' '.join(sys.argv[1:]) + "
                   "'\\n')\nprint(json.dumps({'ok': True, 'id': 's1', 'kind': 'btrfs'} if sys.argv[1] == 'take' else "
                   "{'ok': False, 'error': 'no snapshot \\'x\\''}))\n")
    cli.chmod(0o755)
    monkeypatch.setenv("KIMIOS_SNAPSHOT_CLI", str(cli))
    assert undo.available()
    with pytest.raises(undo.UndoError, match="no snapshot"):
        undo.run("restore", "x", "~/a")
    turn = SimpleNamespace(db=_Settings(snapshot_before_changes=True), chat={"title": "Monthly report"}, steps=[],
                           notes=[])
    turn.note = turn.notes.append
    tool = Tool("write_file", "", {}, None, "files", changes=True, label="Write file")
    asyncio.run(Turn.snapshot_first(turn, tool))
    asyncio.run(Turn.snapshot_first(turn, tool))                     # once per reply
    assert log.read_text().count("take --reason before Write file in “Monthly report”") == 1
    assert turn.steps == [{"type": "snapshot", "id": "s1", "reason": "before Write file in “Monthly report”"}]
    assert "Activity → Undo" in turn.notes[0]
    off = SimpleNamespace(db=_Settings(snapshot_before_changes=False), chat={}, steps=[], notes=[])
    asyncio.run(Turn.snapshot_first(off, tool))
    assert log.read_text().count("take") == 1                        # switched off: nothing taken


# ---------------------------------------------------------------------------------------------- displays (2.33.0)
CAPS = """Model: HP M27fw FHD
MCCS version: 2.1
VCP Features:
   Feature: 02 (New control value)
   Feature: 10 (Brightness)
   Feature: 12 (Contrast)
   Feature: 14 (Select color preset)
      Values:
         05: 6500 K
         08: 9300 K
         0b: User 1
   Feature: 16 (Video gain: Red)
   Feature: 18 (Video gain: Green)
   Feature: 1A (Video gain: Blue)
   Feature: 60 (Input Source)
      Values:
         11: HDMI-1
         12: HDMI-2
   Feature: D6 (Power mode)
      Values: 01 04 (interpretation unavailable)
   Feature: DF (VCP Version)
"""
GETVCP = "VCP 10 C 70 100\nVCP 12 C 80 100\nVCP 14 SNC x05\nVCP 16 C 50 100\nVCP 18 C 50 100\n" \
         "VCP 1A C 48 100\nVCP 60 SNC x11\nVCP D6 SNC x01\n"
DETECT = "Display 1\n   I2C bus:  /dev/i2c-5\n   DRM connector:  card1-HDMI-A-1\n   Monitor: HPN:HP M27fw FHD\n"


def _fake_ddc(calls):
    async def sh(argv, *a, **k):
        calls.append(argv)
        if argv[1:3] == ["detect", "--terse"]:
            return 0, DETECT
        if "capabilities" in argv:
            return 0, CAPS
        if "getvcp" in argv:
            return 0, GETVCP
        return 0, ""
    return sh


def test_the_monitor_says_what_it_offers_and_takes_its_own_names(monkeypatch):
    from kimilm import display
    feats = display.parse_capabilities(CAPS)
    assert feats["60"]["values"] == {"11": "HDMI-1", "12": "HDMI-2"}
    assert set(feats["D6"]["values"]) == {"01", "04"}               # listed on one line, named from MCCS
    assert display.parse_getvcp(GETVCP)["60"] == {"kind": "NC", "value": "11"}
    calls = []
    monkeypatch.setattr(display, "sh", _fake_ddc(calls))
    st = asyncio.run(display.monitor_state(None, "card1-HDMI-A-1"))
    by = {r["name"]: r for r in st["settings"]}
    assert st["bus"] == "5" and st["model"] == "HP M27fw FHD"
    assert by["contrast"]["current"] == 80 and by["input"]["current_name"] == "HDMI-1"
    assert [o["name"] for o in by["power"]["options"]] == ["on", "off (soft)"]
    assert "speaker_volume" not in by                                # not offered by this monitor
    assert asyncio.run(display.monitor_set(None, "card1-HDMI-A-1", "input", "hdmi 2")) == "Input set to HDMI-2"
    assert calls[-1][-3:] == ["setvcp", "60", "x12"]
    asyncio.run(display.monitor_set(None, "card1-HDMI-A-1", "red", "140"))
    assert calls[-1][-3:] == ["setvcp", "16", "100"]                 # kept within the monitor's maximum
    with pytest.raises(display.DeviceError, match="HDMI-1, HDMI-2"):
        asyncio.run(display.monitor_set(None, "card1-HDMI-A-1", "input", "VGA"))
    with pytest.raises(display.DeviceError, match="does not offer"):
        asyncio.run(display.monitor_set(None, "card1-HDMI-A-1", "speaker_volume", 30))


def _mode(mid, w, h, r, cur=False, pref=False, scales=(1.0, 1.25, 1.5, 2.0)):
    return [mid, w, h, r, 1.0, list(scales), {"is-current": {"type": "b", "data": cur},
                                              "is-preferred": {"type": "b", "data": pref}}]


MUTTER_STATE = {"type": "ua((ssss)a(siiddada{sv})a{sv})a(iiduba(ssss)a{sv})a{sv}", "data": [
    7,
    [[["eDP-1", "BOE", "0x0a1c", "0"], [_mode("1920x1080@60.000", 1920, 1080, 60.0, True, True)],
      {"is-builtin": {"type": "b", "data": True}, "display-name": {"type": "s", "data": "Built-in display"}}],
     [["HDMI-1", "HPN", "HP M27fw FHD", "X"], [_mode("1920x1080@60.000", 1920, 1080, 60.0, True, True),
                                               _mode("1920x1080@74.973", 1920, 1080, 74.973),
                                               _mode("1280x720@60.000", 1280, 720, 60.0, scales=(1.0,))],
      {"display-name": {"type": "s", "data": "HP 27\""}}]],
    [[0, 0, 1.25, 0, True, [["eDP-1", "BOE", "0x0a1c", "0"]], {}],
     [1536, 0, 1.0, 0, False, [["HDMI-1", "HPN", "HP M27fw FHD", "X"]], {}]],
    {"layout-mode": {"type": "u", "data": 1}}]}


def test_gnome_screens_are_read_and_changed_as_gnome_wants_them():
    from kimilm import display
    st = display.parse_mutter(MUTTER_STATE)
    hdmi = display.find_screen(st, "card1-HDMI-A-1")                 # the kernel's name finds GNOME's
    assert hdmi["name"] == "HDMI-1" and hdmi["mode"] == "1920x1080@60" and hdmi["position"] == {"x": 1536, "y": 0}
    screens, said = display.plan(st, "card1-HDMI-A-1", refresh="75", position="left-of eDP-1")
    me = next(s for s in screens if s["name"] == "HDMI-1")
    edp = next(s for s in screens if s["name"] == "eDP-1")
    assert me["mode"]["id"] == "1920x1080@74.973"
    assert (me["x"], edp["x"]) == (0, 1920)                          # moved so nothing is left of 0
    assert "75 Hz" in said and "left of eDP-1" in said
    screens, said = display.plan(st, "card1-HDMI-A-1", mode="1280x720", scale="1.25")
    assert next(s for s in screens if s["name"] == "HDMI-1")["scale"] == 1.0   # the only scale it offers there
    screens, _ = display.plan(st, "card1-HDMI-A-1", rotation="90", primary="true")
    argv = display.mutter_argv(7, screens)
    assert argv[argv.index("ApplyMonitorsConfig") + 1:][:4] == ["uua(iiduba(ssa{sv}))a{sv}", "7", "2", "2"]
    tail = argv[argv.index("HDMI-1") - 6:argv.index("HDMI-1") + 3]
    assert tail == ["1536", "0", "1.0", "1", "true", "1", "HDMI-1", "1920x1080@60.000", "0"]
    assert argv[argv.index("eDP-1") - 2] == "false"                  # one main screen
    screens, said = display.plan(st, "card1-HDMI-A-1", enabled="false")
    assert [s["name"] for s in screens] == ["eDP-1"] and said == "HDMI-1: off"
    only = {**st, "outputs": [o for o in st["outputs"] if o["name"] == "HDMI-1"]}
    with pytest.raises(display.DeviceError, match="only screen"):
        display.plan(only, "card1-HDMI-A-1", enabled="false")
    with pytest.raises(display.DeviceError, match="it can: 1920x1080, 1280x720"):
        display.plan(st, "card1-HDMI-A-1", mode="3840x2160")


def test_wlroots_screens_are_read_with_wlr_randr():
    from kimilm import display
    st = {"outputs": display.parse_wlr_randr(json.dumps([
        {"name": "HDMI-A-1", "description": "HP M27fw", "enabled": True, "scale": 1.0, "transform": "normal",
         "position": {"x": 0, "y": 0}, "modes": [{"width": 1920, "height": 1080, "refresh": 60.0, "current": True,
                                                  "preferred": True}]}]))}
    o = display.find_screen(st, "card0-HDMI-A-1")
    assert o["mode"] == "1920x1080@60" and o["rotation"] == "0"
    screens, said = display.plan(st, "card0-HDMI-A-1", rotation="180", normalize=False)
    assert screens[0]["transform"] == 2 and said == "HDMI-A-1: rotated 180°"


def test_an_external_display_offers_its_own_settings_and_a_built_in_one_only_the_layout(tmp_path):
    from kimilm.devices import Devices
    dev = Devices.__new__(Devices)
    ext = [a["name"] for a in dev.actions({"kind": "display", "internal": False, "name": "HP"})]
    built = [a["name"] for a in dev.actions({"kind": "display", "internal": True, "name": "Built-in screen"})]
    if os.name == "posix" and sys.platform != "darwin":
        assert {"monitor_settings", "monitor_set", "screen_layout", "screen_set"} <= set(ext)
        assert "monitor_set" not in built and "screen_set" in built


# ---------------------------------------------------------------------------------------------- 2.37.0: names
def test_settings_given_by_their_old_names_still_work():
    import subprocess
    code = ("import json, os, kimilm; print(json.dumps({k: os.environ.get(k) for k in "
            "('KIMILM_SD_CLI', 'KIMILM_UI_DIR', 'KIMILM_TOKEN', 'DVA_TOKEN')}))")
    env = {**os.environ, "DVA_SD_CLI": "/opt/sd", "DVA_UI_DIR": "/old", "KIMILM_UI_DIR": "/new", "DVA_TOKEN": "t"}
    env.pop("KIMILM_SD_CLI", None)
    env.pop("KIMILM_TOKEN", None)
    out = subprocess.run([sys.executable, "-c", code], cwd=str(ENGINE), env=env, capture_output=True, text=True)
    seen = json.loads(out.stdout)
    assert seen["KIMILM_SD_CLI"] == "/opt/sd", "an old name is read as the new one"
    assert seen["KIMILM_UI_DIR"] == "/new", "the new name wins when both are given"
    assert seen["KIMILM_TOKEN"] == "t" and seen["DVA_TOKEN"] is None, "the old token is not passed on"
    from kimilm import with_old_names
    assert with_old_names({"KIMILM_PLUGIN_DATA": "/d", "KIMILM_TOKEN": "x", "PATH": "/bin"}) == {
        "KIMILM_PLUGIN_DATA": "/d", "DVA_PLUGIN_DATA": "/d", "KIMILM_TOKEN": "x", "PATH": "/bin"}


def test_queued_messages_are_released_after_a_restart(tmp_path, monkeypatch):
    import sqlite3
    monkeypatch.setenv("KIMILM_SECRETS", "file")
    from kimilm.app_state import App
    data = tmp_path / "KimiLM"
    data.mkdir()
    con = sqlite3.connect(str(data / "kimilm.sqlite3"))
    con.executescript("CREATE TABLE messages (id TEXT PRIMARY KEY, chat_id TEXT NOT NULL, role TEXT NOT NULL, "
                      "content TEXT DEFAULT '', meta_json TEXT DEFAULT '{}', created TEXT);")
    con.execute("INSERT INTO messages VALUES ('u1', 'c1', 'user', 'later please', ?, '2026-11-15T08:00:00.000+00:00')",
                (json.dumps({"attachments": [], "pending": "queue"}),))
    con.commit()
    con.close()
    app = App(str(data))
    queued = app.db.get("messages", "u1")["meta"]
    assert queued.get("not_sent") == "restart" and "pending" not in queued
    app.db.conn.close()


# ---------------------------------------------------------------------------------------------- roundtables (2.46.0)
def test_a_roundtable_reads_its_length_from_the_request():
    from kimilm import roundtable as rt
    assert rt.limits_from("Debate this for 48 hours and keep it going") == {"turns": None, "minutes": 2880.0}
    assert rt.limits_from("a roundtable of 30 turns") == {"turns": 30, "minutes": None}
    assert rt.limits_from("five voices, 4 rounds, 90 minutes", seats=5) == {"turns": 20, "minutes": 90.0}
    assert rt.limits_from("2.5 days of it")["minutes"] == 3600 and rt.limits_from("no length here") == {"turns": None, "minutes": None}
    brief = ("The task as a whole (for context only): debate for 48 hours.\n\nYour step (s3 “Discuss”): hold a "
             "roundtable of 6 turns on the cost.\n\nDone when: a summary")
    assert rt.limits_from(rt.own_part(brief, agent=True)) == {"turns": 6, "minutes": None}     # the step's, not the task's
    assert rt.own_part(brief, agent=False) == brief


def test_a_roundtable_turn_is_cleaned_and_judged():
    from kimilm import roundtable as rt
    names = ["Skeptic", "Builder", "Host"]
    assert rt.clean_turn("**Skeptic:** I doubt that.\n\nBuilder: Then test it.\nSkeptic: Fine.", "Skeptic", names) == "I doubt that."
    assert rt.clean_turn("Builder — here is a plan.", "Builder", names) == "here is a plan."
    assert rt.clean_turn("<think>hmm</think>Builder, that only holds on Mondays.", "Skeptic", names) == "Builder, that only holds on Mondays."
    assert rt.clean_turn("Host: thank you all", "Skeptic", names) == ""                 # somebody else's line only
    cut = "The first sentence is whole and says most of it. The second one was cut off in the mid"
    assert rt.clean_turn(cut, "Skeptic", names, cut=True) == "The first sentence is whole and says most of it."
    assert rt.clean_turn(cut, "Skeptic", names) == cut                                  # only a reply that ran out of length
    assert rt.clean_turn("Short. " + "and then a long tail that never ends " * 3, "Skeptic", names, cut=True).startswith("Short. and")
    said = [{"speaker": "Skeptic", "text": "The agent must exist before it creates itself. That is the bootstrap problem."},
            {"speaker": "Builder", "text": "A model can change the prompt of a smaller model and measure the result."}]
    assert rt.judge("Then let us measure it on the twelve checks first, with one change only.", said) is None
    assert "few words" in rt.judge("Yes.", said)
    assert "closes the discussion" in rt.judge("We have gone round enough and the debate ends here for all of us.", said)
    assert "already said" in rt.judge("I agree in part. The agent must exist before it creates itself. So what now?", said)
    again = "A model can change the prompt of a smaller model and then measure the result of that"
    assert "repeats what Builder" in rt.judge(again, said)
    assert rt.judge("The discussion is over.", said, min_words=3) is not None


def test_a_roundtable_moves_through_phases_and_its_agenda():
    from kimilm import roundtable as rt
    assert rt.phase_of(0, 3, 0.0, False) == "opening" and rt.phase_of(2, 3, 0.1, False) == "opening"
    assert rt.phase_of(3, 3, 0.2, False) == "exploring" and rt.phase_of(9, 3, 0.8, False) == "converging"
    assert rt.phase_of(11, 3, 0.95, True) == "closing"
    assert rt.phase_of(1, 3, 0.1, False, fresh=False) == "exploring"       # a talk that goes on does not open again
    agenda = ["a", "b", "c"]
    assert [rt.agenda_item(agenda, p) for p in (0.0, 0.2, 0.3, 0.6, 0.74)] == [0, 0, 1, 2, 2]
    assert rt.agenda_item(agenda, 0.8) is None and rt.agenda_item([], 0.1) is None


def test_a_roundtable_keeps_its_files_whole(tmp_path):
    from kimilm import roundtable as rt
    assert rt.read_state(tmp_path) is None and rt.read_turns(tmp_path) == []
    rt.write_state(tmp_path, {"seats": [{"name": "A"}, {"name": "B"}], "count": 2})
    assert rt.read_state(tmp_path)["count"] == 2 and not (tmp_path / "state.json.tmp").exists()
    (tmp_path / "transcript.jsonl").write_text(
        json.dumps({"n": 1, "speaker": "A", "text": "one"}) + "\n" + json.dumps({"n": 2, "speaker": "B", "text": "two"})
        + "\n" + '{"n": 3, "speaker": "A", "te', encoding="utf-8")            # the app was cut off in the middle of a line
    assert [t["n"] for t in rt.read_turns(tmp_path)] == [1, 2]
    (tmp_path / "state.json").write_text("{not json", encoding="utf-8")
    assert rt.read_state(tmp_path) is None
    notes = rt.clean_notes({"settled": ["x ", "x", " y"], "open": [], "avoid": "no"}, {"open": ["kept"], "avoid": ["old"]})
    assert notes["settled"] == ["x", "y"] and notes["open"] == ["kept"]      # an empty list keeps what was there


def test_tool_grants_keep_what_exists():
    from kimilm.orchestrator import clean_grant
    assert clean_grant(["web", "nope", "web", "python"]) == ["web", "python"]
    assert clean_grant(["python"], keep_files=True) == ["files", "python"]
    assert clean_grant([]) is None and clean_grant(None) is None and clean_grant("files") is None
    assert clean_grant(["agents", "setup"]) is None                         # not a planner's to hand out


def test_skill_front_matter_with_a_colon_is_read():
    from kimilm.skills import parse_skill_md
    meta, body = parse_skill_md("---\nname: data-analysis\ndescription: Use when analysing a dataset: profiling, charts.\n---\n\nDo it.")
    assert meta == {"name": "data-analysis", "description": "Use when analysing a dataset: profiling, charts."} and body == "Do it."
    meta, _ = parse_skill_md('---\nname: x\ndescription: "Quoted: fine"\n---\nBody')
    assert meta["description"] == "Quoted: fine"


def test_a_roundtable_prompt_stays_inside_the_models_context():
    from types import SimpleNamespace as NS
    from kimilm import roundtable as rt
    table = object.__new__(rt.Roundtable)
    table.turn = NS(model_id="m", server=NS(plan={"ctx": 2048}), limits={}, chat={}, project=None)
    table.app, table.h = NS(), {}
    table.system, table.squeeze, table.crowded, table.agent = "rules " * 100, 1.0, False, False
    table.state = {"topic": "Can it work?", "request": "Can it work?", "agenda": ["What does it need?", "What next?"],
                   "notes": {"settled": ["A test comes first."], "open": [], "avoid": []}, "noted": 0, "window": 0,
                   "seats": [{"name": "A"}, {"name": "B"}]}
    table.turns = [{"n": i, "speaker": "AB"[i % 2], "text": f"turn {i} " + "word " * 120} for i in range(1, 13)]
    body = table.body()
    assert table.crowded and "The talk from turn" in body and "turn 12 " in body and "turn 11 " in body
    assert "turn 1 word" not in body and len(body) / 3 + len(table.system) / 3 < 2048      # it fits, with room for a reply
    table.turn.server.plan["ctx"] = 32768
    body = table.body()
    assert not table.crowded and "turn 1 word" in body and "The talk (latest last)" in body
    table.squeeze = 0.05                                   # a prompt that did not fit once: far less is carried
    assert "turn 1 word" not in table.body() and table.crowded


def test_the_engine_and_the_app_say_the_same_version():
    """2.46.1: the app shows the engine's version; from 2.38.0 to 2.46.0 it showed 2.37.0."""
    import kimilm
    app = json.loads((Path(__file__).resolve().parents[2] / "app" / "package.json").read_text(encoding="utf-8"))
    lock = json.loads((Path(__file__).resolve().parents[2] / "app" / "package-lock.json").read_text(encoding="utf-8"))
    assert kimilm.VERSION == app["version"] == lock["version"] == lock["packages"][""]["version"]


# ---------------------------------------------------------------------------------------------- 2.47.0
def test_what_a_step_hands_back_is_its_result_not_its_last_words(tmp_path):
    """A planner read the text of an agent's last reply and nothing else. Three ways that text is not the result."""
    from kimilm import handover
    note = tmp_path / "note.md"
    note.write_text("# Prices\n\nBread costs 50 and milk costs 70.\n" * 3, encoding="utf-8")
    wrote = {"type": "tool", "name": "write_file", "ok": True, "label": "Write file",
             "arguments": {"path": str(note)}, "result": "Wrote note.md"}
    # 1. it ended on a tool call: the stored reply is what it said before the call
    pk = handover.packet("I will write the file now.", [{"type": "text", "text": "I will write the file now."}, wrote],
                         files=[str(note)])
    assert pk["source"] == "tools" and "Write file: Wrote note.md" in pk["result"] and pk["thin"]
    assert "Bread costs 50" in pk["evidence"] and pk["files"] == [str(note)]
    assert "1 file (note.md" in pk["handed"] and "no result" in pk["handed"]
    # 2. its reply only points at the file: the file's content travels with it
    steps = [wrote, {"type": "text", "text": "Saved to note.md."}]
    pk = handover.packet("Saved to note.md.", steps, files=[str(note)])
    assert pk["source"] == "reply" and pk["thin"] and "milk costs 70" in pk["evidence"]
    shown = handover.with_evidence(pk["result"], pk["evidence"], 2000)
    assert shown.startswith("Saved to note.md.") and "Files the step left" in shown and "Bread costs 50" in shown
    # 3. it wrote the result first, then called a tool, then said "Done."
    long = "The table: " + "bread 50, milk 70; " * 40
    pk = handover.packet("Done.", [{"type": "text", "text": long}, wrote, {"type": "text", "text": "Done."}])
    assert pk["source"] == "earlier" and pk["result"].startswith("The table:") and pk["result"].endswith("Done.")
    # a real answer is left as it is, and a reply with no steps recorded (older messages) too
    answer = "Bread costs 50 and milk costs 70, so milk is 40% dearer. " * 8
    pk = handover.packet(answer, [wrote, {"type": "text", "text": answer}], files=[str(note)])
    assert pk["source"] == "reply" and pk["result"] == answer.strip() and not pk["thin"]
    assert handover.packet("Plain reply.")["result"] == "Plain reply."
    assert handover.packet("", [])["source"] == "none"


def test_evidence_reads_text_files_and_leaves_the_apps_own_copies_out(tmp_path):
    from kimilm import handover
    (tmp_path / "results").mkdir()
    (tmp_path / "tool-results").mkdir()
    own = tmp_path / "results" / "t1-find.md"
    raw = tmp_path / "tool-results" / "120000-01-web.txt"
    data = tmp_path / "data.csv"
    blob = tmp_path / "picture.png"
    empty = tmp_path / "empty.txt"
    for f, content in ((own, "accepted"), (raw, "raw answer"), (data, "a,b\n1,2\n" * 400)):
        f.write_text(content, encoding="utf-8")
    blob.write_bytes(b"\x89PNG\x00\x00binary")
    empty.write_text("", encoding="utf-8")
    rows = handover.gather([str(own), str(raw), str(data), str(blob), str(empty), str(tmp_path / "gone.txt")],
                           expected=[str(blob)])
    assert [Path(r["path"]).name for r in rows] == ["picture.png", "data.csv", "empty.txt"] and rows[0]["expected"]
    text = handover.evidence_text(rows, budget=900)
    assert "not a text file" in text and "a,b" in text and "(the file goes on)" in text and "(empty)" in text
    assert len(text) < 1300
    # a file written with a relative path is found in the folders the agent works in
    steps = [{"type": "tool", "name": "write_file", "ok": True, "arguments": {"path": "data.csv"}}]
    assert handover.gather([], steps=steps, bases=[str(tmp_path)])[0]["path"] == str(data)


def test_steps_are_sized_from_what_the_planner_says_or_from_their_own_words():
    from kimilm import sizing
    assert sizing.clean({"writes": "LONG", "work": "heavy", "x": 1}) == {"writes": "long", "work": "heavy"}
    assert sizing.clean({"writes": "enormous"}) is None and sizing.clean(None) is None
    g = sizing.guess
    assert g("Is the file prices.csv in the folder?", kit=["files"]) == {"writes": "line", "work": "light"}
    assert g("Write a full report on the three suppliers, with a section for each.")["writes"] == "long"
    assert g("Write an introduction of 800 words.")["writes"] == "long" and g("Answer in 40 words.")["writes"] == "line"
    assert g("Draft a 3 page summary.")["writes"] == "long" and g("Write 12 pages on it.")["writes"] == "huge"
    assert g("Research the prices across several sources and compare them.", kit=["files", "web"])["work"] == "heavy"
    assert g("Fix the script", loop=True)["work"] == "heavy"
    assert g("Summarise the two results in a paragraph.", kit=["files"]) == {"writes": "short", "work": "light"}
    assert g("Compute the change per product.", expects=["changes.csv"], kit=["files", "python"]) == \
        {"writes": "page", "work": "normal"}
    # limits: a light one-line step is small and quick, a heavy long one has room; a tool call always has room
    light = sizing.limits_for({"writes": "line", "work": "light"}, harness_steps=12, base_minutes=30)
    assert light == {"max_reply_tokens": 1024, "max_steps": 4, "time_limit_minutes": 10}
    assert sizing.limits_for({"writes": "line", "work": "light"}, has_tools=False)["max_reply_tokens"] == 384
    heavy = sizing.limits_for({"writes": "long", "work": "heavy"}, harness_steps=12, base_minutes=30)
    assert heavy == {"max_reply_tokens": 6144, "max_steps": 30, "time_limit_minutes": 60}
    # never less time than three times what the forecast says the step takes on this computer
    assert sizing.limits_for({"writes": "line", "work": "light"}, forecast_seconds=900)["time_limit_minutes"] == 45
    assert sizing.thinks({"work": "light"}) is False and sizing.thinks({"work": "light"}, True) is None
    assert sizing.thinks({"work": "heavy"}) is None and sizing.reserve({"writes": "huge"}) == 12288
    assert sizing.reserve({"writes": "page"}) is None
    assert "in a line or two" in sizing.length_text({"writes": "line"}, 300)
    assert "put it in a file" in sizing.length_text({"writes": "long"}, 300)
    assert g("Publish the summary.", done_when="a report")["writes"] == "page"       # the test's word is not the size
    assert "under about 120 words" in sizing.length_text({"writes": "page"}, 120)
    for word in sizing.WRITES + sizing.WORK:
        assert word in sizing.planner_text()
    # a step that ran out of its tool steps or its room to write gets one size up, as far as sizes go
    assert sizing.grow({"writes": "line", "work": "light"}, ["work"]) == {"writes": "line", "work": "normal"}
    assert sizing.grow({"writes": "page", "work": "heavy"}, ["writes"]) == {"writes": "long", "work": "heavy"}
    assert sizing.grow({"writes": "huge", "work": "heavy"}, ["work", "writes"]) is None
    assert sizing.grow({"writes": "page", "work": "normal"}, []) is None


def test_the_forecast_keeps_room_for_a_step_that_writes_a_lot():
    from types import SimpleNamespace as NS
    from kimilm.forecast import Forecaster
    fc = object.__new__(Forecaster)
    fc.app, fc.db = NS(runtime=NS(servers={})), NS(get=lambda *a, **k: None)
    usual = fc.step({"id": "agent", "mode": "agent"}, "m", 500, max_reply=6144)
    big = fc.step({"id": "agent", "mode": "agent"}, "m", 500, max_reply=6144, reserve=6144)
    assert big["ctx"] - usual["ctx"] >= 5000 and big["seconds"] > usual["seconds"]
    small = fc.step({"id": "agent", "mode": "agent"}, "m", 500, max_reply=1024)
    assert small["ctx"] < usual["ctx"]              # a small step loads the model with less context


def test_a_roundtable_talks_about_its_subject_not_about_how_it_is_run():
    from kimilm import roundtable as rt
    brief = ("You do one step of a long task that a planner runs step by step. Agents before you did the earlier "
             "steps.\n\nThe task as a whole (for context only — do just your step): decide about the library\n\n"
             "What is known so far (the planner's notes): the town has 9,000 people\n\n"
             "Connected services you have tools for: Files.\n\n"
             "Your step (s2 “Debate”): hold a roundtable on whether the town should build a library\n\n"
             "Done when: a verdict\n\nBudget for this step: up to 4 tool steps and 45 minutes.\n\n"
             "Shared folder of the task: /tmp/x — save files there.\nKeep the reply under about 120 words.\n"
             "## Handoff\nDone: …")
    subject = rt.subject_of(brief, agent=True)
    assert "whether the town should build a library" in subject and "9,000 people" in subject
    for plumbing in ("Shared folder", "Budget for this step", "Connected services", "You do one step", "## Handoff",
                     "120 words"):
        assert plumbing not in subject
    assert rt.subject_of("Is tea better than coffee?") == "Is tea better than coffee?"
    machine = ("Before anything else we must settle our context window: the loaded model has a token limit, and "
               "with this much RAM and no GPU the context size decides everything here.")
    assert rt.off_subject(machine, "Should the town build a library?")
    assert "how this talk is run" in rt.judge(machine, [], about="Should the town build a library?")
    # when the topic is the machine, talking about it is the work
    assert rt.judge(machine, [], about="How large a context window fits a laptop with 32 GB of RAM?") is None
    on_topic = ("A library gives every child a quiet place to read, and the memory of the town is kept there; the "
                "cost is one branch and two staff, which the levy model we loaded onto the council can carry.")
    assert rt.judge(on_topic, [], about="Should the town build a library?") is None
    assert "none of that is the subject" in rt.RULES


def test_an_engine_on_this_computer_is_not_an_online_model():
    from kimilm import providers
    assert providers.is_loopback("http://127.0.0.1:8080/v1") and providers.is_loopback("http://localhost:1234")
    assert providers.is_loopback("http://[::1]:9000/v1")
    for far in ("https://api.example.com/v1", "http://192.168.1.20:8080/v1", "http://localhost.example.com/v1", "", None):
        assert not providers.is_loopback(far)
    p = object.__new__(providers.Providers)
    p._state = lambda: {"custom-engine": {"base": "http://127.0.0.1:8080/v1"},
                        "custom-far": {"base": "https://models.example.com/v1"}}
    p.db = type("DB", (), {"setting": staticmethod(lambda *a, **k: None)})()
    assert p.on_this_computer("custom-engine") and p.on_this_computer("cloud:custom-engine:some-model")
    assert not p.on_this_computer("custom-far") and not p.on_this_computer("cloud:openai:gpt")
    assert not p.on_this_computer("openai") and not p.on_this_computer(None)
    assert p.price_of({"provider": "custom-engine", "price": {}}) == (0.0, 0.0, False)
    assert p.price_of({"provider": "custom-far", "price": {}})[2] is True          # unknown price: estimated


def test_skills_have_a_short_list_for_agents_that_were_not_given_the_skills_group():
    from kimilm.skills import Skills
    s = object.__new__(Skills)
    s.enabled = lambda: [{"name": "checking-results", "description": "How to check a result " + "carefully " * 40}]
    assert len(s.index()) > len(s.index(width=90)) and len(s.index(width=90)) < 120 and s.index(width=90).endswith("…")


# ---------------------------------------------------------------------------------------------- 2.48.0
def code_context(tmp_path, settings=None, turn=None):
    """A tool context with one folder (its workspace), as run_python and run_command get it."""
    import types
    from kimilm.procs import Procs
    from kimilm.tools import ToolContext

    class DB:
        def setting(self, key, default=None):
            return (settings or {}).get(key, default)

    class App:
        db = DB()
        paths = types.SimpleNamespace(data=tmp_path / "appdata", resources=None)
        log = print
    (tmp_path / "appdata").mkdir(exist_ok=True)
    (tmp_path / "chat").mkdir(exist_ok=True)
    App.procs = Procs(App)
    return ToolContext(app=App(), chat={"id": "c1"}, project=None, workspace=tmp_path / "chat",
                       folders=[str(tmp_path / "chat")], readonly=[], emit=lambda *a, **k: None, approve=None,
                       turn=turn)


def can_confine():
    from kimilm import confine
    return bool(confine.available())


needs_landlock = pytest.mark.skipif(not can_confine(), reason="confining code needs Linux with Landlock")


@pytest.fixture
def outside():
    """A folder in the home folder that no chat was given, with a file in it (the tests' own; taken away after)."""
    folder = Path.home() / f".kimilm-confine-test-{os.getpid()}"
    folder.mkdir(exist_ok=True)
    secret = folder / "secret.txt"
    secret.write_text("private", encoding="utf-8")
    yield folder
    for name in ("secret.txt", "new.txt", "moved.txt"):
        if (folder / name).exists():
            (folder / name).unlink()
    folder.rmdir()


@needs_landlock
def test_code_is_confined_to_the_chats_folders(tmp_path, outside):
    """Python an agent runs, and whatever that starts, reads and changes the chat's folders and nothing else."""
    from kimilm.tools import python_exec
    ctx = code_context(tmp_path)
    code = f"""
import os, subprocess
open("inside.txt", "w").write("fine")
print("inside:", open("inside.txt").read())
for what, do in (("read", lambda: open(r"{outside / 'secret.txt'}").read()),
                 ("write", lambda: open(r"{outside / 'new.txt'}", "w").write("x")),
                 ("rename", lambda: os.rename(r"{outside / 'secret.txt'}", r"{outside / 'moved.txt'}")),
                 ("list", lambda: os.listdir(os.path.expanduser(r"{Path.home()}")))):
    try:
        do()
        print(what, "LEAKED")
    except PermissionError:
        print(what, "refused")
child = subprocess.run(["cat", r"{outside / 'secret.txt'}"], capture_output=True, text=True)
print("child:", child.returncode, "private" in child.stdout)
print("home:", os.path.expanduser("~"))
import pandas
print("pandas", bool(pandas.__version__))
"""
    out = asyncio.run(python_exec.run_python(ctx, code, description="check the fence"))
    assert out.startswith("exit code 0"), out
    assert "inside: fine" in out and "LEAKED" not in out and out.count("refused") == 4, out
    assert "child: 1 False" in out                                   # what the code starts is confined with it
    assert f"home: {tmp_path / 'chat' / '.home'}" in out and "pandas True" in out
    assert (outside / "secret.txt").read_text() == "private" and not (outside / "new.txt").exists()
    # a refusal comes with where the code may work, so a model does not try the same again
    out = asyncio.run(python_exec.run_python(ctx, f'open(r"{outside / "secret.txt"}").read()'))
    assert out.startswith("FAILED") and "PermissionError" in out and "confined to this chat's folders" in out
    # commands are confined the same way
    out = asyncio.run(python_exec.run_command(ctx, f"cat {outside / 'secret.txt'}; echo x > {outside / 'new.txt'}"))
    assert out.startswith("FAILED") and out.count("Permission denied") == 2 and "confined to this chat's folders" in out
    assert not (outside / "new.txt").exists()
    # the app's own data (its database, its stored keys) is not among the folders
    (tmp_path / "appdata" / "keys.json").write_text("{}")
    assert "Permission denied" in asyncio.run(python_exec.run_command(ctx, f"cat {tmp_path / 'appdata' / 'keys.json'}")) \
        or str(tmp_path).startswith(("/tmp", "/var/tmp"))             # (a test folder under /tmp is shared ground)
    # switched off: as before 2.48.0
    free = code_context(tmp_path, {"confine_code": False})
    assert "private" in asyncio.run(python_exec.run_command(free, f"cat {outside / 'secret.txt'}"))


@needs_landlock
def test_the_fence_cannot_be_asked_to_run_something_unconfined(tmp_path):
    import subprocess
    from kimilm import confine
    argv = confine.command(["echo", "hello"], rw=[tmp_path], ro=[sys.prefix, sys.base_prefix])
    assert argv[:2] == [sys.executable, "-I"] and argv[-3:] == ["--", "echo", "hello"]
    assert subprocess.run(argv, capture_output=True, text=True).stdout.strip() == "hello"
    assert subprocess.run([sys.executable, "-I", confine.__file__, "--"], capture_output=True).returncode == 2
    assert subprocess.run([sys.executable, "-I", confine.__file__, "--bad", "x", "--", "true"],
                          capture_output=True).returncode == 2
    missing = subprocess.run(confine.command(["no-such-program-here"], rw=[tmp_path]), capture_output=True, text=True)
    assert missing.returncode == 127 and "could not start" in missing.stderr
    assert confine.handled(1) == (1 << 13) - 1 and confine.handled(3) & confine.TRUNCATE and not confine.handled(2) & confine.TRUNCATE


def test_a_command_starts_where_the_last_one_ended_and_says_what_it_is_for(tmp_path):
    if os.name == "nt":
        pytest.skip("the working folder carries over on Linux and macOS")
    from kimilm.tools import python_exec
    ctx = code_context(tmp_path, {"confine_code": False})
    out = asyncio.run(python_exec.run_command(ctx, "mkdir -p sub/deep && cd sub/deep && pwd"))
    deep = (tmp_path / "chat" / "sub" / "deep").resolve()
    assert out.startswith("exit code 0") and f"The working folder is now {deep}" in out
    out = asyncio.run(python_exec.run_command(ctx, "pwd; echo here > mark.txt"))
    assert f"in {deep}" in out and (deep / "mark.txt").exists()            # it started where the last one ended
    # a folder named in the call wins, and becomes where the next command starts
    out = asyncio.run(python_exec.run_command(ctx, "pwd", folder=str(tmp_path / "chat")))
    assert out.startswith(f"exit code 0 in {(tmp_path / 'chat').resolve()}")
    assert "sub" not in asyncio.run(python_exec.run_command(ctx, "pwd")).split("\n")[1]
    # a command that walks out of the chat's folders is not followed: the next one starts inside again
    asyncio.run(python_exec.run_command(ctx, "cd / && pwd"))
    assert asyncio.run(python_exec.run_command(ctx, "pwd")).startswith(f"exit code 0 in {(tmp_path / 'chat').resolve()}")
    # the exit code is the command's own, also when it fails or leaves early
    assert asyncio.run(python_exec.run_command(ctx, "cd sub && false")).startswith("FAILED (exit code 1)")
    assert asyncio.run(python_exec.run_command(ctx, "exit 3")).startswith("FAILED (exit code 3)")
    # another chat has its own working folder
    other = code_context(tmp_path, {"confine_code": False})
    other.chat = {"id": "c2"}
    assert asyncio.run(python_exec.run_command(other, "pwd")).startswith(f"exit code 0 in {(tmp_path / 'chat').resolve()}")
    # what a run is for is shown to the user with the call
    run, cmd = python_exec.TOOLS
    assert run.describe_call({"code": "print(1)", "description": "Count the rows"}).startswith("Count the rows\nRun Python:")
    assert cmd.describe_call({"command": "ls", "description": "List the folder"}).startswith("List the folder\nRun in")
    assert "description" in run.parameters["properties"] and "description" in cmd.parameters["properties"]


def test_output_too_long_to_return_is_kept_whole_in_a_file(tmp_path):
    from types import SimpleNamespace as NS
    from kimilm.tools import python_exec
    kept = {}

    def keep_result(text, path=None, tool=""):
        kept["path"] = tmp_path / "chat" / f"{tool}.txt"
        kept["path"].write_text(text, encoding="utf-8")
        return kept["path"]
    ctx = code_context(tmp_path, {"confine_code": False}, turn=NS(keep_result=keep_result))
    if os.name == "nt":
        pytest.skip("the command is written for a POSIX shell")
    out = asyncio.run(python_exec.run_command(ctx, "for i in $(seq 0 3999); do echo line $i; done"))
    assert out.startswith("exit code 0") and "line 0\n" in out and "line 3999" in out and len(out) < 10500
    assert "the whole output (" in out and str(kept["path"]) in out
    assert "line 2000\n" in kept["path"].read_text(encoding="utf-8")       # the middle is not lost
    assert "trimmed" not in asyncio.run(python_exec.run_command(ctx, "echo short"))


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="/proc is a Linux thing")
def test_the_engines_token_cannot_be_read_from_proc():
    """Any program of the user could read KIMILM_TOKEN from /proc/<engine>/environ; confined code would have walked
    out of its folders with it. The engine blanks that copy when it starts and keeps its own."""
    import subprocess
    code = ("import os, sys\n"
            "from kimilm import confine\n"
            "before = open('/proc/self/environ', 'rb').read()\n"
            "ok = confine.hide_env('KIMILM_TOKEN')\n"
            "after = open('/proc/self/environ', 'rb').read()\n"
            "seen = subprocess_out = __import__('subprocess').run(['cat', f'/proc/{os.getpid()}/environ'], capture_output=True).stdout\n"
            "print(b's3cret-value' in before, ok, b's3cret-value' in after, b's3cret-value' in seen,\n"
            "      os.environ['KIMILM_TOKEN'], b'NOT_KIMILM_TOKEN=keep-me' in after, len(before) == len(after),\n"
            "      confine.hide_env('NO_SUCH_VARIABLE_HERE'))\n")
    env = {**os.environ, "KIMILM_TOKEN": "s3cret-value", "NOT_KIMILM_TOKEN": "keep-me", "PYTHONPATH": str(ENGINE)}
    out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True)
    assert out.stdout.split() == ["True", "True", "False", "False", "s3cret-value", "True", "True", "True"], out


# ---------------------------------------------------------------------------------------------- 2.49.0
def test_thinking_is_given_time_not_a_fixed_number_of_tokens():
    """2,048 tokens of thinking before every reply were a quarter of an hour on a computer that writes two tokens a
    second. A reply now thinks for as long as the model writes in `thinking_seconds`."""
    from types import SimpleNamespace as NS
    from kimilm.runner import Turn

    def budget(writes, seconds=30, cap=2048, model="local-model"):
        turn = object.__new__(Turn)
        turn.model_id = model
        turn.db = NS(setting=lambda k, d=None: {"thinking_seconds": seconds, "thinking_tokens": cap}.get(k, d))
        turn.app = NS(forecaster=NS(speeds=lambda m: (20.0, writes)))
        return turn.think_budget()
    assert budget(2.3) == 69                 # the laptop in the report: half a minute, not fifteen
    assert budget(5) == 150 and budget(20) == 600
    assert budget(80) == 2048                # a fast computer keeps what it had
    assert budget(1.0) == 0                  # too slow for thinking to be worth its time: it answers straight away
    assert budget(2.3, seconds=0) is None    # no limit by time: as before 2.49.0
    assert budget(2.3, model="cloud:openai:gpt") is None      # online models are not timed
    assert budget(40, cap=512) == 512


def test_a_request_carries_its_thinking_budget_and_may_hold_several_tool_calls():
    from kimilm.llm import LLM
    llm = object.__new__(LLM)
    tools = [{"type": "function", "function": {"name": "weather", "parameters": {}}}]
    body = llm._body([{"role": "user", "content": "hi"}], tools=tools, thinking=True, think_tokens=69,
                     parallel_tools=True, stream=True)
    assert body["reasoning_budget_tokens"] == 69 and body["parallel_tool_calls"] is True
    assert body["chat_template_kwargs"] == {"enable_thinking": True}
    plain = llm._body([{"role": "user", "content": "hi"}], tools=tools, thinking=False, think_tokens=69)
    assert "reasoning_budget_tokens" not in plain and "parallel_tool_calls" not in plain
    assert "parallel_tool_calls" not in llm._body([{"role": "user", "content": "hi"}], parallel_tools=True)


def test_only_look_ups_run_at_the_same_time():
    from types import SimpleNamespace as NS
    from kimilm.runner import LOOKUPS, Turn
    turn = object.__new__(Turn)
    turn.flagged, turn.db = False, NS(setting=lambda k, d=None: d)
    turn.tool_map = {n: object() for n in ("web_search", "web_fetch", "weather", "read_file", "write_file", "run_python")}
    call = lambda name, args=None: {"id": name, "name": name, "arguments": {} if args is None else args}   # noqa: E731
    assert turn.together([call("web_search"), call("weather"), call("read_file")])
    assert not turn.together([call("web_search")])                              # one call has nobody to wait for
    assert not turn.together([call("web_search"), call("write_file")])          # a change keeps its place in line
    assert not turn.together([call("web_search"), call("run_python")])
    assert not turn.together([call("web_search"), call("list_files")])          # a tool this agent was not given
    assert not turn.together([call("web_search"), call("weather", {"_unparsed": "{"})])
    turn.db = NS(setting=lambda k, d=None: False if k == "parallel_tool_calls" else d)
    assert not turn.together([call("web_search"), call("weather")])
    assert "weather" in LOOKUPS and "run_python" not in LOOKUPS and "write_file" not in LOOKUPS


def test_search_results_are_tidied_before_a_model_reads_them():
    """The rows of the report of 11 December: addresses as titles, the title again as the snippet, six links of one
    site."""
    from kimilm.tools import web
    crumb = "https://www.accuweather.com › en › ke › nairobi › 224758 › hourly-weather-forecast › 224758"
    rows = [
        {"title": crumb, "url": "https://www.accuweather.com/en/ke/nairobi/224758/hourly-weather-forecast/224758",
         "snippet": "AccuWeather" + crumb},
        {"title": "TomorrowTomorrow - Nairobi, Nairobi City, Kenya Hourly Weather | AccuWeather",
         "url": "https://www.accuweather.com/en/ke/nairobi/224758/hourly-weather-forecast/224758?day=2",
         "snippet": "TomorrowTomorrow - Nairobi, Nairobi City, Kenya Hourly Weather | AccuWeather"},
        {"title": "MonthlyGet the monthly weather forecast for Nairobi", "snippet": "MonthlyGet the monthly weather forecast for Nairobi",
         "url": "https://www.accuweather.com/en/ke/nairobi/224758/june-weather/224758"},
        {"title": "https://weather.com › ke › city › nairobi › today", "url": "https://weather.com/ke/city/nairobi/today",
         "snippet": "The Weather Channelhttps://weather.com › ke › city › nairobi › today"},
        {"title": "Nairobi weather", "url": "https://www.meteoblue.com/en/weather/week/nairobi_kenya_184745",
         "snippet": "Nairobi weather - 24 °C, light rain this afternoon and a clear night."},
    ]
    out = web.tidy(rows)
    assert [r["title"] for r in out] == ["AccuWeather", "Tomorrow - Nairobi, Nairobi City, Kenya Hourly Weather | AccuWeather",
                                         "The Weather Channel", "Nairobi weather"]
    assert [r["snippet"] for r in out] == ["", "", "", "24 °C, light rain this afternoon and a clear night."]
    assert sum("accuweather" in r["url"] for r in out) == 2                    # a site gets two places, not six
    before = sum(len(r["title"]) + len(r["snippet"]) for r in rows)
    assert sum(len(r["title"]) + len(r["snippet"]) for r in out) < before / 3   # a third of the reading


def test_the_weather_tool_answers_for_several_places_in_one_call():
    """The real tool against a stand-in for the weather service (the service itself is not reachable from tests)."""
    import json as js
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from types import SimpleNamespace as NS
    from urllib.parse import parse_qs, urlsplit
    from kimilm.tools import ToolError, web
    seen = []
    cities = {"nairobi": ("Nairobi", "Nairobi Area", "Kenya", "KE", -1.28, 36.82, "Africa/Nairobi"),
              "tokyo": ("Tokyo", "Tokyo", "Japan", "JP", 35.69, 139.69, "Asia/Tokyo"),
              "paris": ("Paris", "Texas", "United States", "US", 33.66, -95.56, "America/Chicago")}

    class Service(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            url = urlsplit(self.path)
            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            seen.append((url.path, q))
            if url.path == "/v1/search":
                c = cities.get(q["name"].lower())
                rows = []
                if c:
                    rows = [{"name": c[0], "admin1": c[1], "country": c[2], "country_code": c[3], "latitude": c[4],
                             "longitude": c[5], "timezone": c[6]}]
                    if c[0] == "Paris":                      # the better-known Paris is second in this stand-in
                        rows.append({"name": "Paris", "admin1": "Île-de-France", "country": "France",
                                     "country_code": "FR", "latitude": 48.85, "longitude": 2.35, "timezone": "Europe/Paris"})
                out = {"results": rows} if rows else {}
            else:
                warm = float(q["latitude"]) < 10
                out = {"timezone": "Africa/Nairobi" if warm else "Asia/Tokyo",
                       "current": {"time": "2026-12-11T06:15", "interval": 900, "temperature_2m": 17.4 if warm else 6.1,
                                   "apparent_temperature": 17.9 if warm else 3.2, "relative_humidity_2m": 88,
                                   "precipitation": 0.0 if warm else 0.4, "weather_code": 2 if warm else 61,
                                   "wind_speed_10m": 7.2, "wind_direction_10m": 45}}
                if q.get("temperature_unit") == "fahrenheit":
                    out["current"]["temperature_2m"] = 63.3
                if "daily" in q:
                    out["daily"] = {"time": ["2026-12-11", "2026-12-12"], "weather_code": [2, 63],
                                    "temperature_2m_max": [24.0, 22.5], "temperature_2m_min": [15.1, 14.8],
                                    "precipitation_probability_max": [20, 80]}
            data = js.dumps(out).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
    server = ThreadingHTTPServer(("127.0.0.1", 0), Service)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    settings = {"weather_places_url": base + "/v1/search", "weather_api_url": base + "/v1/forecast"}
    ctx = NS(app=NS(db=NS(setting=lambda k, d=None: settings.get(k, d))), progress=lambda *a, **k: None)
    try:
        out = asyncio.run(web.weather(ctx, ["Nairobi", "Tokyo", "Atlantis"]))
        lines = out.split("\n")
        assert lines[0] == ("Nairobi, Nairobi Area, Kenya: 17.4 °C (feels like 17.9 °C), partly cloudy, humidity 88 %, "
                            "wind 7.2 km/h from the NE, no precipitation. As of 2026-12-11T06:15 local time "
                            "(Africa/Nairobi)."), lines[0]
        assert lines[1].startswith("Tokyo, Japan: 6.1 °C") and "slight rain" in lines[1] and "0.4 mm" in lines[1]
        assert lines[2].startswith("Atlantis: no place of that name was found") and lines[3].startswith("Source: Open-Meteo")
        assert sum(p == "/v1/forecast" for p, _ in seen) == 2             # nothing is asked for a place not found
        # a forecast, other units, a country after the comma, one place as plain text
        out = asyncio.run(web.weather(ctx, "Nairobi", days=2, units="imperial"))
        assert "63.3 °F" in out and "mph" in out and "2026-12-12: 14.8 to 22.5 °F, moderate rain, 80 % chance" in out
        assert seen[-1][1]["forecast_days"] == "2" and seen[-1][1]["timezone"] == "auto"
        assert asyncio.run(web.weather(ctx, ["Paris, France"])).startswith("Paris, Île-de-France, France:")
        assert asyncio.run(web.weather(ctx, ["Paris"])).startswith("Paris, Texas, United States:")
        with pytest.raises(ToolError):
            asyncio.run(web.weather(ctx, []))
        # the service is down: each place says so, the call does not fail
        settings["weather_api_url"] = "http://127.0.0.1:9/v1/forecast"
        assert "could not be read" in asyncio.run(web.weather(ctx, ["Nairobi"]))
    finally:
        server.shutdown()
    tool = next(t for t in web.TOOLS if t.name == "weather")
    assert tool.group == "web" and not tool.changes and tool.describe_call({"places": ["Nairobi", "Tokyo"]}) == "Weather in Nairobi, Tokyo"
    assert web.compass(0) == "N" and web.compass(100) == "E" and web.compass(359) == "N" and web.compass(225) == "SW"


# ---------------------------------------------------------------------------------------------- 2.50.0
def fitting_turn(text, groups=None, seen=False, **over):
    from types import SimpleNamespace as NS
    from kimilm.runner import Turn
    turn = object.__new__(Turn)
    turn.db = NS(setting=lambda k, d=None: over.get("settings", {}).get(k, d))
    turn.harness = {"mode": "agent", **over.get("harness", {})}
    turn.model_id = over.get("model", "local-9b")
    turn.job = over.get("job", {"kind": "chat", "payload": {}})
    turn.chat = {"id": "c1", **over.get("chat", {})}
    turn.parent_chat = None
    turn.limits = over.get("limits", {})
    turn.app = NS(team_of_chat={})
    turn.asked_text = lambda: (text, seen)
    groups = set(groups or ["files", "web", "browser", "python", "memory", "skills", "automation", "vision", "images",
                            "sound", "video", "agents"])
    return turn, turn.fit_groups(set(groups)), groups


def test_a_chat_gets_the_core_tools_and_what_its_words_call_for():
    core = {"files", "web", "python"}
    turn, kept, groups = fitting_turn("Run three parallel agents to lookup the weather in nairobi, tokyo, and new york")
    assert kept == core | {"agents"} and "memory" in turn.left_out and "video" in turn.left_out
    assert fitting_turn("what is the capital of France?")[1] == core
    assert fitting_turn("remind me every morning to stretch")[1] == core | {"automation"}
    assert fitting_turn("what did we discuss last time about the budget?")[1] == core | {"memory"}
    assert fitting_turn("open the site in the browser and click the login button")[1] == core | {"browser"}
    assert fitting_turn("make a podcast about this report")[1] == core | {"sound"}
    assert fitting_turn("draw me a logo, then make a short video of it")[1] >= core | {"images", "video", "vision"}
    assert fitting_turn("what is in this?", seen=True)[1] == core | {"vision"}          # something to look at
    assert fitting_turn("use the memory tools")[1] == core | {"memory"}                 # a group asked for by name
    # words of an earlier message keep their tools (the text is the whole chat's)
    assert fitting_turn("remember that I like tables\nnow the weather in Paris")[1] == core | {"memory"}
    # a harness without the group never gets it, whatever the words
    assert fitting_turn("remember this", groups=["files", "web"])[1] == {"files", "web"}
    # not fitted: switched off, a harness that opts out, an online model, a step of a run, unattended work
    for over in ({"settings": {"fit_tools": False}}, {"harness": {"fit_tools": False}}, {"model": "cloud:openai:gpt"},
                 {"model": "auto"}, {"limits": {"tools": ["files"]}}, {"chat": {"parent_chat_id": "c0"}},
                 {"job": {"kind": "schedule", "payload": {}}}, {"chat": {"origin": "schedule"}},
                 {"harness": {"mode": "mission"}}):
        turn, kept, groups = fitting_turn("hello", **over)
        assert kept == groups and turn.left_out == [], over


def test_the_time_account_adds_up():
    from types import SimpleNamespace as NS
    from kimilm.runner import Turn
    turn = object.__new__(Turn)
    turn.stats = {"model_calls": 0, "prompt_tokens": 0, "output_tokens": 0, "seconds": 0, "cached_tokens": 0}
    turn.server = NS(prep_seconds=0.0, prep_tokens=0)
    turn._prep_seen, turn._prep_tokens_seen = 0.0, 0
    turn._count({"timings": {"prompt_n": 40, "prompt_ms": 5000.0, "predicted_n": 20, "predicted_ms": 9000.0}})
    assert turn.stats["time"] == {"reading": 5.0, "writing": 9.0}
    turn.server.prep_seconds, turn.server.prep_tokens = 780.0, 6356          # the instructions were read first
    turn._count({"timings": {"prompt_n": 10, "prompt_ms": 1250.0, "predicted_n": 10, "predicted_ms": 4500.0}})
    assert turn.stats["time"] == {"reading": 6.2, "writing": 13.5, "instructions": 780.0}
    assert turn.stats["instructions_tokens"] == 6356
    turn._count({"timings": {"prompt_n": 10, "prompt_ms": 1000.0}})          # nothing new to read once
    assert turn.stats["time"]["instructions"] == 780.0 and turn.stats["instructions_tokens"] == 6356
    turn.spent("tools", 0)
    turn.spent("tools", 2.34)
    assert turn.stats["time"]["tools"] == 2.3 and "model" not in turn.stats["time"]


# ---------------------------------------------------------------------------------------------- 2.51.0
def test_a_run_due_while_the_one_before_is_still_going_starts_when_that_one_ends(tmp_path):
    """Reported on 11 December: a task due every 15 minutes whose runs take half an hour ran every 45, and the
    times in between were dropped without a word."""
    from datetime import datetime, timedelta
    from types import SimpleNamespace as NS
    from kimilm.db import DB, now
    from kimilm.scheduler import Scheduler, interval_seconds
    db = DB(tmp_path / "s.db")
    started, logs = [], []
    jobs = NS(tasks={})

    def start_turn(chat_id, prompt, **kw):
        jid = f"job_{len(started)}"
        db.insert("jobs", {"id": jid, "kind": "schedule", "title": "t", "status": "running", "chat_id": chat_id,
                           "schedule_id": kw["schedule_id"], "payload": {}, "created": now(), "started": now()})
        jobs.tasks[jid] = object()
        started.append(kw["payload"]["reason"])
        return {"id": jid}
    app = NS(db=db, jobs=jobs, bus=NS(publish=lambda *a, **k: None), log=logs.append,
             connectors=NS(usable=lambda: []), start_turn=start_turn,
             create_chat=lambda **k: {"id": f"chat_{len(started)}"})
    sch = Scheduler(app)
    s = sch.create({"name": "Tracker", "cron": "*/15 * * * *", "prompt": "track"})
    sid = s["id"]
    assert interval_seconds("*/15 * * * *") == 900

    def due_now():
        db.update("schedules", sid, {"next_run": (datetime.now().astimezone() - timedelta(seconds=5)).isoformat(timespec="seconds")})
    due_now()
    sch.tick()
    assert started == ["schedule"] and not sch.list()[0]["late"]
    # due again, twice, while the first run is still going: nothing starts, one run is kept
    for n in (1, 2):
        due_now()
        sch.tick()
        row = sch.list()[0]
        assert started == ["schedule"] and row["late"] and row["merged"] == n and row["running"], row
    assert any("starts when that run ends" in line for line in logs)
    sch.tick()                                         # not due, still running: still nothing
    assert started == ["schedule"]
    # the run ends: the kept run starts at the next look, once
    jobs.tasks.clear()
    db.update("jobs", "job_0", {"status": "done", "finished": now()})
    sch.tick()
    assert started == ["schedule", "late"] and not sch.list()[0]["late"], started
    sch.tick()
    assert started == ["schedule", "late"]
    assert any("started late" in line for line in logs)
    # a task that is switched off, or deleted, forgets its waiting run
    due_now()
    sch.tick()
    assert sch.list()[0]["late"]
    sch.update(sid, {"enabled": 0})
    assert not sch.list()[0]["late"]
    jobs.tasks.clear()
    sch.tick()
    assert started == ["schedule", "late"]
    # how long its runs take is part of what the list says
    db.update("jobs", "job_1", {"status": "done", "started": "2026-12-11T12:45:00+00:00", "finished": "2026-12-11T13:15:32+00:00"})
    db.update("jobs", "job_0", {"status": "done", "started": "2026-12-11T12:00:00+00:00", "finished": "2026-12-11T12:26:15+00:00"})
    row = sch.list()[0]
    assert row["typical_seconds"] in (1575, 1832) and row["interval_seconds"] == 900


def test_each_lease_works_on_a_reply_slot_of_its_own():
    import asyncio as aio
    from kimilm.runtime import Server

    async def go():
        server = Server({"id": "m"}, {"parallel": 2, "ctx": 8192, "compute": "cpu", "threads": 6}, "key")
        got = {}

        async def run(name, release):
            holder = server.hold()
            got[name] = server.slots.get(holder)
            await release.wait()
            server.let_go(holder)
        gates = {n: aio.Event() for n in "abc"}
        tasks = [aio.create_task(run(n, gates[n])) for n in "abc"]
        await aio.sleep(0.01)
        assert got == {"a": 0, "b": 1, "c": None} and server.users == 3 and server.free_slots() == 0
        gates["a"].set()                               # the first run ends: its slot is free for the next lease
        await aio.sleep(0.01)
        assert server.free_slots() == 1 and server.users == 2

        async def later():
            holder = server.hold()
            again = server.hold()                      # the same task leasing twice keeps its slot
            assert server.slots[holder] == 0 and again is holder
            server.let_go(holder)
            assert server.slots[holder] == 0
            server.let_go(holder)
            assert holder not in server.slots
        await aio.create_task(later())
        for g in gates.values():
            g.set()
        await aio.gather(*tasks)
        assert server.users == 0 and server.free_slots() == 2
    aio.run(go())


def test_a_loaded_model_serves_what_it_is_large_enough_for():
    from kimilm.runtime import PLAN_KEYS, Server
    base = {k: None for k in PLAN_KEYS}
    base.update(compute="cpu", backend="cpu", ctx=8192, parallel=2, threads=6, kv_type="f16")
    server = Server({"id": "m"}, dict(base), "key")
    assert server.serves({**base, "ctx": 8192, "parallel": 1})          # a spare slot is no reason to reload
    assert server.serves({**base, "ctx": 4096, "parallel": 2})          # nor is a larger context
    assert not server.serves({**base, "ctx": 16384})                    # too small for this request
    assert not server.serves({**base, "parallel": 3})
    assert not server.serves({**base, "compute": "gpu"}) and not server.serves({**base, "threads": 4})
    assert not server.matches({**base, "parallel": 1}) and server.matches(dict(base))


def test_room_for_a_model_is_decided_without_unloading_and_spare_slots_need_memory():
    from types import SimpleNamespace as NS
    from kimilm.runtime import Runtime
    rt = object.__new__(Runtime)
    settings = {"max_loaded_models": 3, "spare_slots": 1}
    rt.db = NS(setting=lambda k, d=None: settings.get(k, d))
    rt.loading, rt.reserved = {}, 0
    GB = 2**30
    free = [10 * GB]
    rt._free_bytes = lambda: free[0]
    old = NS(model_id="old", users=0, last_used=1, need_bytes=6 * GB)
    newer = NS(model_id="newer", users=0, last_used=2, need_bytes=4 * GB)
    busy = NS(model_id="busy", users=1, last_used=0, need_bytes=5 * GB)
    rt.servers = {"old": old, "newer": newer, "busy": busy}
    assert rt._room(8 * GB) == (True, [old])                    # three are loaded: the one unused longest goes
    assert rt._room(20 * GB) == (False, [old, newer])           # never a model that is in use
    rt.servers = {"busy": busy}
    assert rt._room(8 * GB) == (True, [])
    rt.reserved = 4 * GB                                        # a model that is loading has its memory promised
    assert rt._room(8 * GB) == (False, [])
    assert rt._room(8 * GB, giving=5 * GB) == (True, [])        # what a model being unloaded gives back counts
    rt.reserved = 0
    rt.loading = {"x": {}, "y": {}}                             # loading models count toward the limit
    assert rt._room(1 * GB) == (False, [])
    rt.loading = {}
    # a spare reply slot only when its memory is there with a gigabyte to spare
    rt._need_bytes = lambda model, plan: (5 + plan["parallel"]) * GB
    plan = {"parallel": 1, "ctx": 8192}
    assert rt._roomy({}, plan)["parallel"] == 2                 # 7 GB + 1 GB within nine tenths of 10 GB
    free[0] = 8 * GB
    assert rt._roomy({}, plan) is plan
    assert rt._roomy({}, plan, giving=3 * GB)["parallel"] == 2
    settings["spare_slots"] = 0
    free[0] = 100 * GB
    assert rt._roomy({}, plan) is plan
    settings["spare_slots"] = 1
    assert rt._roomy({}, {"parallel": 8, "ctx": 8192})["parallel"] == 8        # never more than eight


def test_snapshots_of_models_with_several_slots_have_names_of_their_own():
    from types import SimpleNamespace as NS
    from kimilm.snapshots import Snapshots
    snaps = object.__new__(Snapshots)
    snaps.tag = "b12207"
    model = {"path": "/m/model.gguf", "size": 5}
    messages = [{"role": "system", "content": "You are an agent. " * 200}]
    plan = {"kv_type": "f16", "backend": "cpu", "compute": "cpu", "parallel": 1}
    one = snaps.key(NS(plan=plan), model, messages, None)[0]
    two = snaps.key(NS(plan={**plan, "parallel": 2}), model, messages, None)[0]
    three = snaps.key(NS(plan={**plan, "parallel": 3}), model, messages, None)[0]
    assert len({one, two, three}) == 3                          # b12207 does not load one into another
    assert snaps.key(NS(plan={**plan, "parallel": 2, "ctx": 16384}), model, messages, None)[0] == two
    snaps.enabled = lambda: True
    assert snaps.usable(NS(plan={**plan, "parallel": 2}, slot_dir="/x", no_snapshots=False))


# ---------------------------------------------------------------------------------------------- 2.52.0
def test_a_sparse_model_larger_than_memory_runs_from_the_drive_and_a_dense_one_does_not():
    from types import SimpleNamespace as NS
    from kimilm.models import Models, sparse_share
    GB = 2**30
    models = object.__new__(Models)
    models.db = NS(setting=lambda k, d=None: d)
    hw = {"ram_mb": 31 * 1024, "gpus": []}
    # what fits is judged as before
    assert models.fit(int(5.4 * GB), None, None, hw)["cpu"] == "fits"
    assert models.fit(21 * GB, None, None, hw)["cpu"] == "tight"
    # 70 GB on 31 GB of memory: too big when every weight works for every token
    dense = models.fit(70 * GB, None, None, hw)
    assert dense["cpu"] == "too_big" and "drive" not in dense
    # the same size as a mixture of experts with 5 % at work per token: it runs, from the drive
    sparse = models.fit(70 * GB, None, None, hw, sparse=6 / 120)
    assert sparse["cpu"] == "drive" and sparse["need_mb"] == dense["need_mb"], sparse
    assert 0.1 < sparse["drive"]["in_memory"] < 0.3 and sparse["drive"]["at_work_mb"] == int(3.5 * 1024), sparse
    # the part at work must itself fit with room to spare: 8 GB of memory is not enough for 3.5 GB at work and
    # this context
    assert models.fit(70 * GB, None, None, {"ram_mb": 8 * 1024, "gpus": []}, sparse=6 / 120)["cpu"] == "too_big"
    # half or more at work is not sparse enough to live on a drive
    assert models.fit(70 * GB, None, None, hw, sparse=0.5)["cpu"] == "too_big"
    # the share: from a name, or from the file's own expert counts
    assert abs(sparse_share(name="Qwen3.5-35B-A3B-GGUF") - 3 / 35) < 1e-9
    assert sparse_share(name="Qwen3.5-9B-GGUF") is None and sparse_share() is None
    assert abs(sparse_share({"expert_count": 128, "expert_used_count": 8}) - (0.15 + 0.85 / 16)) < 1e-9
    assert sparse_share({"expert_count": 1}) is None and sparse_share({"expert_count": 8, "expert_used_count": 8}) is None
    meta = {"expert_count": 64, "expert_used_count": 4}
    assert models.fit(40 * GB, None, None, hw)["cpu"] == "too_big"
    assert models.fit(40 * GB, None, 8192, hw, sparse=sparse_share(meta))["cpu"] == "drive"
    # words for the list: slow, not "too big"
    assert Models.speed_label(3.0, {"cpu": "drive", "gpu": None}, hw) == "slow"
    assert Models.speed_label(3.0, {"cpu": "too_big", "gpu": None}, hw) == "too big"


def test_virtual_memory_is_told_apart_as_compressed_and_on_the_drive():
    from kimilm.hardware import snapshot, virtual_memory
    swaps = ("Filename\t\t\t\tType\t\tSize\t\tUsed\t\tPriority\n"
             "/dev/zram0                              partition\t8388604\t\t1024\t\t100\n"
             "/var/swap/swapfile                      file\t\t32505852\t0\t\t10\n")
    vm = virtual_memory(swaps)
    assert vm["swap_compressed_mb"] == 8191 and vm["swap_drive_mb"] == 31743 and vm["swap_mb"] == 8191 + 31743
    none = virtual_memory("Filename\t\t\t\tType\t\tSize\t\tUsed\t\tPriority\n")
    assert none["swap_mb"] == 0 and none["swap_drive_mb"] == 0 and none["swap_compressed_mb"] == 0
    hw = snapshot()
    assert {"swap_mb", "swap_free_mb", "swap_compressed_mb", "swap_drive_mb"} <= set(hw) and hw["ram_mb"] > 0


# ---------------------------------------------------------------------------------------------- 2.53.0
def test_a_routine_that_keeps_failing_is_switched_off_and_a_changed_task_forgets_it(tmp_path):
    from types import SimpleNamespace as NS
    from kimilm.db import DB
    from kimilm.scheduler import Scheduler
    db = DB(tmp_path / "s.db")
    logs = []
    app = NS(db=db, jobs=NS(tasks={}), bus=NS(publish=lambda *a, **k: None), log=logs.append)
    sch = Scheduler(app)
    sid = sch.create({"name": "Tracker", "cron": "*/15 * * * *", "prompt": "track", "harness": "planner"})["id"]
    assert sch.routine(sid) is None and sch.save_routine(sid, "   ") is None          # nothing to keep
    kept = sch.save_routine(sid, "print('one')\n", "Print one", model="qwen-9b")
    assert kept["enabled"] and kept["runs"] == 0 and sch.routine(sid)["code"] == "print('one')\n"
    assert sch.list()[0]["routine"]["summary"] == "Print one" and "code" not in sch.list()[0]["routine"]
    sch.routine_ran(sid, True, 2.4, "exit code 0\none")
    assert sch.routine(sid)["runs"] == 1 and sch.routine(sid)["seconds"] == 2.4
    # two failures: still tried (the model repairs in between, or the cause passes)
    for n in (1, 2):
        assert sch.routine_ran(sid, False, 1.0, "FAILED (exit code 1)")["failures"] == n
        assert sch.routine(sid) is not None
    sch.routine_ran(sid, True, 2.0, "exit code 0")                                    # a good run clears the count
    assert sch.routine(sid)["failures"] == 0
    for _ in range(3):
        sch.routine_ran(sid, False, 1.0, "FAILED (exit code 1)")
    assert sch.routine(sid) is None                                                   # three in a row: not tried again
    off = sch.routine(sid, any_state=True)
    assert off["enabled"] is False and "three runs in a row" in off["why_off"] and sch.list()[0]["routine"]["why_off"]
    assert sch.enable_routine(sid, True)["failures"] == 0 and sch.routine(sid)        # the user switches it on again
    # switched off for all tasks in Settings: kept, not used, not replaced
    db.set_setting("schedule_routines", False)
    assert sch.routine(sid) is None and sch.routine(sid, any_state=True) and sch.save_routine(sid, "print(2)") is None
    db.set_setting("schedule_routines", True)
    # a new name or time is the same task; a new request or harness is another task
    sch.update(sid, {"name": "Weather tracker", "when": "every 30 minutes"})
    assert sch.routine(sid)
    sch.update(sid, {"prompt": "track"})                                              # the same words: still kept
    assert sch.routine(sid)
    sch.update(sid, {"prompt": "track something else"})
    assert sch.routine(sid, any_state=True) is None and any("forgotten" in line for line in logs)
    sch.save_routine(sid, "print(3)")
    sch.update(sid, {"harness": "agent"})
    assert sch.routine(sid, any_state=True) is None
    sch.save_routine(sid, "print(4)")
    sch.delete(sid)
    assert db.setting(f"schedule_routine:{sid}", None) is None


def test_runs_of_a_scheduled_task_share_the_tasks_folder(tmp_path):
    from types import SimpleNamespace as NS
    from kimilm.app_state import App
    app = object.__new__(App)
    settings = {}
    app.db = NS(setting=lambda k, d=None: settings.get(k, d))
    app.paths = NS(workspace=lambda name: tmp_path / "workspaces" / name)
    assert app.workspace("chat_1") == tmp_path / "workspaces" / "chat_1"              # a chat: a folder of its own
    settings["chat_workspace:chat_1"] = "schedule-sch_9"
    settings["chat_workspace:chat_2"] = "schedule-sch_9"
    assert app.workspace("chat_1") == app.workspace("chat_2") == tmp_path / "workspaces" / "schedule-sch_9"
    for bad in ("../outside", "a/b", "", "x" * 81, 7):                                # never a path out of the store
        settings["chat_workspace:chat_3"] = bad
        assert app.workspace("chat_3") == tmp_path / "workspaces" / "chat_3", bad


def test_the_weather_tool_gives_code_the_numbers():
    import json as js
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from types import SimpleNamespace as NS
    from urllib.parse import urlsplit
    from kimilm.tools import web

    class Service(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            if urlsplit(self.path).path == "/v1/search":
                found = "name=Atlantis" not in self.path
                out = {"results": [{"name": "Nairobi", "admin1": "Nairobi County", "country": "Kenya", "latitude": -1.28,
                                    "longitude": 36.82}]} if found else {}
            else:
                out = {"timezone": "Africa/Nairobi", "current": {
                    "time": "2026-12-11T15:45", "temperature_2m": 22.8, "apparent_temperature": 23.5,
                    "relative_humidity_2m": 62, "precipitation": 0.03, "weather_code": 51, "wind_speed_10m": 17.6,
                    "wind_direction_10m": 45},
                    "daily": {"time": ["2026-12-11"], "weather_code": [61], "temperature_2m_max": [24.0],
                              "temperature_2m_min": [15.1], "precipitation_probability_max": [80]}}
            data = js.dumps(out).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
    server = ThreadingHTTPServer(("127.0.0.1", 0), Service)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    settings = {"weather_places_url": base + "/v1/search", "weather_api_url": base + "/v1/forecast"}
    ctx = NS(app=NS(db=NS(setting=lambda k, d=None: settings.get(k, d))), progress=lambda *a, **k: None)
    try:
        rows = js.loads(asyncio.run(web.weather(ctx, ["Nairobi", "Atlantis"], days=1, as_json=True)))
        assert rows[0] == {"place": "Nairobi, Nairobi County, Kenya", "time": "2026-12-11T15:45", "timezone": "Africa/Nairobi",
                           "temperature": 22.8, "feels_like": 23.5, "humidity_percent": 62, "wind_speed": 17.6,
                           "wind_direction_degrees": 45, "precipitation_mm": 0.03, "conditions": "light drizzle",
                           "weather_code": 51, "units": {"temperature": "°C", "wind_speed": "km/h"},
                           "days": [{"date": "2026-12-11", "low": 15.1, "high": 24.0, "conditions": "slight rain",
                                     "precipitation_chance_percent": 80}]}, rows[0]
        assert rows[1]["place"] == "Atlantis" and "no place of that name" in rows[1]["error"]      # in its place
        text = asyncio.run(web.weather(ctx, ["Nairobi"]))                                          # as before for a model
        assert text.startswith("Nairobi, Nairobi County, Kenya: 22.8 °C") and "Source: Open-Meteo" in text
        assert asyncio.run(web.weather(ctx, ["Nairobi"], as_json="false")).startswith("Nairobi, ")
    finally:
        server.shutdown()


# ---------------------------------------------------------------------------------------------- 2.54.0
def test_a_models_helper_files_are_not_offered_as_models():
    """Reported on 12 December: in unsloth/Qwen4-35B-A3B-GGUF the app recommended a 431 MB draft model, the only
    "Q8_0" that fitted; every chat and evaluation on it failed to load."""
    from types import SimpleNamespace as NS
    from kimilm.models import Models, helper_arch, helper_kind
    for path, kind in (("MTP/dflash-Qwen4-35B-A3B-Q8_0.gguf", "draft"), ("dflash-Qwen4-35B-A3B-Q4_K_M.gguf", "draft"),
                       ("MTP/mtp-Qwen4-35B-A3B-Q4_K.gguf", "draft"), ("mmproj-Qwen4-35B-A3B-F16.gguf", "vision"),
                       ("engram/Qwen4-35B-A3B-engram-Q8_0.gguf", "other"), ("Qwen4-35B-A3B.imatrix.gguf", "other"),
                       ("LFM2.5-VL-3B-DFlash-drafter.gguf", "draft"), ("dflash-draft-3.6-q8_0.gguf", "draft"),
                       ("Qwen4-35B-A3B-UD-Q4_K_M.gguf", None), ("UD-Q4_K_XL/Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf", None),
                       ("Qwen3-Next-80B-A3B-Instruct-Q4_K_M.gguf", None), ("gemma-4-26B-A4B-agentic.i1-Q3_K_M.gguf", None),
                       ("Qwen3.5-9B-Q4_K_M.gguf", None), ("Storyteller-First-Draft-12B-Q4_K_M.gguf", None)):
        assert helper_kind(path) == kind, (path, helper_kind(path))
    assert "draft model" in helper_arch({"architecture": "dflash"}) and helper_arch({"architecture": "qwen35moe"}) is None
    # the repository of the report: the recommended file is a model, never the helper that happens to fit
    GB = 2**30
    tree = [{"type": "file", "path": p, "size": int(s * GB)} for p, s in (
        ("Qwen4-35B-A3B-UD-IQ1_S.gguf", 21.3), ("Qwen4-35B-A3B-UD-Q3_K_XL.gguf", 30.9),
        ("Qwen4-35B-A3B-UD-Q4_K_M.gguf", 35.2), ("Qwen4-35B-A3B-Q8_0.gguf", 60.0),
        ("UD-Q4_K_XL/Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf", 18.0),
        ("UD-Q4_K_XL/Qwen4-35B-A3B-UD-Q4_K_XL-00002-of-00002.gguf", 18.2),
        ("MTP/dflash-Qwen4-35B-A3B-Q8_0.gguf", 0.431), ("MTP/dflash-Qwen4-35B-A3B-Q4_K_M.gguf", 0.24),
        ("MTP/mtp-Qwen4-35B-A3B-Q4_K.gguf", 1.58), ("mmproj-F16.gguf", 0.9), ("README.md", 0.0))]
    models = object.__new__(Models)
    models.db = NS(setting=lambda k, d=None: d)
    models._hf_headers = lambda: {}
    import kimilm.models as M
    real_fetch, real_snap = M.fetch_json, None
    hw = {"ram_mb": 31 * 1024, "gpus": []}

    async def fake_fetch(url, headers=None):
        return tree
    M.fetch_json = fake_fetch
    import kimilm.hardware as H
    real_snap, H.snapshot = H.snapshot, lambda: hw
    try:
        out = asyncio.run(models.repo_files("unsloth/Qwen4-35B-A3B-GGUF"))
    finally:
        M.fetch_json, H.snapshot = real_fetch, real_snap
    names = [f["file"] for f in out["files"]]
    assert names == ["Qwen4-35B-A3B-UD-IQ1_S.gguf", "Qwen4-35B-A3B-UD-Q3_K_XL.gguf", "Qwen4-35B-A3B-UD-Q4_K_M.gguf",
                     "UD-Q4_K_XL/Qwen4-35B-A3B-UD-Q4_K_XL.gguf", "Qwen4-35B-A3B-Q8_0.gguf"], names
    assert sorted(h["path"] for h in out["helpers"]) == ["MTP/dflash-Qwen4-35B-A3B-Q4_K_M.gguf",
                                                         "MTP/dflash-Qwen4-35B-A3B-Q8_0.gguf", "MTP/mtp-Qwen4-35B-A3B-Q4_K.gguf"]
    assert out["vision"] and len(next(f for f in out["files"] if "XL-" not in f["file"] and "Q4_K_XL" in f["file"])["parts"]) == 2
    fits = {f["file"]: f["fit"]["cpu"] for f in out["files"]}
    assert fits["Qwen4-35B-A3B-UD-IQ1_S.gguf"] == "tight" and fits["Qwen4-35B-A3B-UD-Q4_K_M.gguf"] == "drive"   # a mixture of experts
    assert not any(f.get("recommended") for f in out["files"] if f["size"] < GB)
    # a helper whose name gives nothing away is still never the recommended file: far too small to be a quantization
    files = [{"file": "model-Q4_K_M.gguf", "quant": "Q4_K_M", "size": 40 * GB, "fit": {"cpu": "too_big", "gpu": None}},
             {"file": "aux-Q8_0.gguf", "quant": "Q8_0", "size": int(0.3 * GB), "fit": {"cpu": "fits", "gpu": None}}]
    assert models.recommend_file(files, hw) is None
    small = [{"file": "tiny-Q4_K_M.gguf", "quant": "Q4_K_M", "size": int(0.8 * GB), "fit": {"cpu": "fits", "gpu": None}},
             {"file": "tiny-Q8_0.gguf", "quant": "Q8_0", "size": int(1.4 * GB), "fit": {"cpu": "fits", "gpu": None}}]
    assert models.recommend_file(small, hw)["file"] == "tiny-Q8_0.gguf"                 # small models: as before


def test_a_helper_file_is_refused_with_its_reason_not_started():
    from kimilm.runtime import Runtime
    said = Runtime.not_a_model({"id": "dflash-qwen4-35b-a3b-q8-0", "meta": {"architecture": "dflash"},
                                "path": "/models/unsloth__Qwen4-35B-A3B-GGUF/dflash-Qwen4-35B-A3B-Q8_0.gguf"})
    assert "dflash-Qwen4-35B-A3B-Q8_0.gguf is a draft model" in said and "cannot answer on its own" in said
    # one added before its header was read for this: its name is enough
    assert Runtime.not_a_model({"id": "x", "meta": {}, "path": "/m/dflash-Qwen4-35B-A3B-Q8_0.gguf"})
    assert Runtime.not_a_model({"id": "q", "meta": {"architecture": "qwen35moe"}, "path": "/m/Qwen3.6-35B-A3B-Q4_K_M.gguf"}) is None
    assert Runtime.not_a_model({"id": "q", "meta": {"architecture": "qwen3next"}, "path": "/m/Qwen3-Next-80B-A3B-Instruct-Q4_K_M.gguf"}) is None


# ---------------------------------------------------------------------------------------------- 2.55.0
def _pool_plan(**more):
    from kimilm.runtime import PLAN_KEYS
    return {**{k: None for k in PLAN_KEYS}, "pooled": True, "hybrid": False, "ctx": 12288, "parallel": 2,
            "threads": 4, "exe": "llama-server", "compute": "cpu", **more}


def test_a_loaded_model_is_one_pool_of_context_that_replies_book():
    """Asked on 18 December: agents that use the same model should share the model that is loaded. Its weights
    were shared since 2.31.0; its context was cut into equal shares fixed at load, so a wider team or one larger
    reply meant loading the model again. Now it is one pool, and each reply books what it needs."""
    from kimilm.runtime import Runtime, Server, pool_slots, pool_tokens
    plan = _pool_plan()
    assert pool_tokens(plan) == 24576 and pool_slots(plan) == 6          # a slot for every 4,096 tokens
    assert pool_slots({**plan, "hybrid": True}) == 4                     # hybrid models keep checkpoints per slot
    assert pool_slots({**plan, "pooled": False}) == 2                    # switched off: a share for each, as before
    assert pool_slots(_pool_plan(ctx=4096, parallel=1)) == 1
    assert pool_slots(_pool_plan(ctx=32768, parallel=4)) == 8            # never more than eight
    # the model server is started with one pool, and with a share for each slot when switched off
    rt = object.__new__(Runtime)
    rt.api_key = "k"
    cmd = rt._command({"id": "m", "path": "/m.gguf"}, plan, 1234)
    assert "--kv-unified" in cmd and "--no-cache-idle-slots" in cmd and "--no-kv-unified" not in cmd
    assert cmd[cmd.index("-c") + 1] == "24576" and cmd[cmd.index("-np") + 1] == "6"
    cmd = rt._command({"id": "m", "path": "/m.gguf"}, {**plan, "pooled": False}, 1234)
    assert "--no-kv-unified" in cmd and "--kv-unified" not in cmd and cmd[cmd.index("-np") + 1] == "2"

    async def scene():
        s = Server({"id": "m"}, plan, "k")
        # it serves every request whose one reply fits the pool, however many at once the request hoped for
        assert s.serves({**plan, "ctx": 16384, "parallel": 4}) and s.serves({**plan, "ctx": 24576, "parallel": 1})
        assert not s.serves({**plan, "ctx": 32768}) and not s.serves({**plan, "threads": 3})
        fixed = Server({"id": "m"}, {**plan, "pooled": False}, "k")
        assert fixed.serves({**plan, "pooled": False, "ctx": 8192}) and not fixed.serves({**plan, "pooled": False, "ctx": 16384})
        assert not fixed.serves({**plan, "pooled": False, "parallel": 3})            # as before 2.55.0
        leave = {}

        async def run(name, need, owner, got):
            assert s.admits(need), name
            task = s.hold(need, owner)
            got[name] = s.slots[task]
            leave[name] = asyncio.Event()
            await leave[name].wait()
            s.let_go(task)

        async def start(name, need, owner, got):
            t = asyncio.create_task(run(name, need, owner, got))
            await asyncio.sleep(0)
            return t

        got = {}
        a = await start("a", 12288, "chat-a", got)
        b = await start("b", 8192, "chat-b", got)
        assert got == {"a": 0, "b": 1} and s.in_use == 20480 and s.users == 2
        assert not s.admits(8192) and s.admits(4096)                     # 20,480 of 24,576 are spoken for
        leave["b"].set()
        await b
        assert s.admits(8192) and s.in_use == 12288
        # a chat comes back to its own slot; somebody new gets a slot nobody used; a's conversation stays put
        again = {}
        b2 = await start("b", 8192, "chat-b", again)
        z = await start("z", 4096, "chat-z", again)
        assert again == {"b": 1, "z": 2}
        for name in ("a", "b", "z"):
            leave[name].set()
        await asyncio.gather(a, b2, z)
        assert s.users == 0 and s.in_use == 0 and not s.booked and not s.slots
        back = {}
        a2 = await start("a", 12288, "chat-a", back)
        assert back == {"a": 0}
        # every slot used once: a newcomer takes the one used longest ago among the free ones
        more = {}
        tasks = [await start(n, 2048, n, more) for n in ("p", "q", "r")]
        assert [more[n] for n in ("p", "q", "r")] == [3, 4, 5]
        for n in ("p", "q", "r"):
            leave[n].set()
        await asyncio.gather(*tasks)
        y = await start("y", 2048, "chat-y", more)
        assert more["y"] == 1                                            # b's, left first; never a's, which is in use
        leave["a"].set(), leave["y"].set()
        await asyncio.gather(a2, y)
        # every slot taken: no room, whatever the pool says
        many = Server({"id": "m"}, _pool_plan(ctx=8192, parallel=1), "k")
        assert many.n_slots == 2
        t1, t2 = await start_on(many, 1024), await start_on(many, 1024)
        assert not many.admits(1024)
        for t, ev in (t1, t2):
            ev.set()
            await t

    async def start_on(server, need):
        ev = asyncio.Event()

        async def run():
            task = server.hold(need)
            await ev.wait()
            server.let_go(task)
        t = asyncio.create_task(run())
        await asyncio.sleep(0)
        return t, ev
    asyncio.run(scene())


def test_runs_take_turns_on_a_loaded_model_and_it_loads_again_only_for_a_reply_larger_than_its_pool():
    from types import SimpleNamespace as NS
    from kimilm import runtime as R
    GB = 2**30
    settings = {"max_loaded_models": 3, "spare_slots": 1}

    async def scene():
        rt = object.__new__(R.Runtime)
        rt.db = NS(setting=lambda k, d=None: settings.get(k, d), update=lambda *a, **k: None,
                   get=lambda table, mid: {"id": mid, "path": "/m.gguf", "settings": {}})
        rt.bus = NS(publish=lambda *a, **k: None)
        rt.servers, rt.loading, rt.queues, rt.reserved = {}, {}, {}, 0
        rt.cond, rt.cloud, rt.status, rt.last_server, rt.last_used = asyncio.Condition(), None, {"state": "idle"}, None, 0
        rt._free_bytes = lambda: 64 * GB
        rt._need_bytes = lambda model, plan: GB
        rt.plan = lambda model, compute, overrides: _pool_plan(**{"ctx": 8192, "parallel": 1, **(overrides or {})})
        loads = []

        async def start(model, plan):
            s = R.Server(model, plan, "k")
            s.proc = NS(poll=lambda: None, terminate=lambda: None, wait=lambda t=None: 0, kill=lambda: None)
            loads.append((plan["ctx"], plan["parallel"]))
            rt.servers[model["id"]] = s
            return s
        rt._start = start
        order, said, leave = [], [], {}

        async def run(name, ctx, hoped=1):
            leave[name] = asyncio.Event()
            async with rt.lease("m", overrides={"ctx": ctx, "parallel": hoped}, owner=name,
                                on_wait=lambda text: said.append((name, text))) as server:
                order.append(name)
                assert R.Runtime.limit_for(server) == ctx and R.Runtime.slot_for(server) is not None
                await leave[name].wait()

        async def go(name, ctx, hoped=1):
            t = asyncio.create_task(run(name, ctx, hoped))
            for _ in range(20):
                await asyncio.sleep(0)
            return t

        async def end(name, task):
            leave[name].set()
            await task
            for _ in range(20):
                await asyncio.sleep(0)

        planner = await go("planner", 8192)
        assert loads == [(8192, 2)]                                 # loaded once, with room for one more reply
        server = rt.servers["m"]
        slot = server.slots[next(iter(server.slots))]
        await end("planner", planner)
        # a team of three that hoped to run four at once: no loading again; two at a time on the pool there is
        a1, a2, a3 = [await go(n, 8192, 4) for n in ("a1", "a2", "a3")]
        assert order == ["planner", "a1", "a2"] and loads == [(8192, 2)] and rt.servers["m"] is server
        assert said == [("a3", "Waiting for room on m: 2 runs are using 16,384 of its 16,384 tokens of context; "
                               "this needs 8,192…")]
        # small background work (learning from a chat) is let in at once and books nothing, and it uses the
        # model as it is loaded even when the settings have changed meanwhile: it never loads it again
        seen = {}

        async def learn():
            async with rt.lease("m", as_loaded=True, need=1500) as s:
                seen["light"] = (R.Runtime.limit_for(s), s.in_use, s.users)
        await asyncio.wait_for(learn(), 2)
        assert seen["light"] == (2048, 16384, 3)
        planned = rt.plan
        rt.plan = lambda model, compute, overrides: {**planned(model, compute, overrides), "pooled": False}
        await asyncio.wait_for(learn(), 2)
        rt.plan = planned
        assert loads == [(8192, 2)] and rt.servers["m"] is server and server.users == 2
        await end("a1", a1)
        assert order[-1] == "a3"
        # the planner looks at a result while two agents work: it waits its turn and gets its own slot back
        again = await go("planner", 8192)
        await end("a2", a2)
        assert order[-1] == "planner" and server.slots[again] == slot
        await end("a3", a3)
        # first come, first served: a small request does not slip past a large one that waits
        large = await go("large", 16384)
        small = await go("small", 4096)
        assert order[-1] == "planner" and len(rt.queues["m"]) == 2
        await end("planner", again)
        assert order[-1] == "large" and loads == [(8192, 2)]        # a reply of the whole pool, without loading again
        await end("large", large)
        assert order[-1] == "small"
        # a waiting lease that is stopped gives up its place
        blocked = await go("blocked", 16384)
        blocked.cancel()
        await asyncio.gather(blocked, return_exceptions=True)
        for _ in range(20):
            await asyncio.sleep(0)
        assert rt.queues["m"] == []
        await end("small", small)
        # one reply larger than the whole pool: now, and only now, the model loads again
        huge = await go("huge", 32768)
        assert loads == [(8192, 2), (32768, 2)] and rt.servers["m"] is not server and rt.servers["m"].pool == 65536
        await end("huge", huge)
        # a run sizing its team asks how many replies the loaded model holds, not what memory would allow
        rt.ceiling = lambda mid: 65536
        assert rt.pool_holds("m", 12000) == 5 and rt.pool_holds("m", 30000) == 2 and rt.pool_holds("m", 60000) == 1
        assert rt.pool_holds("m", 100000, top=131072) is None and rt.pool_holds("other", 8000) is None
    asyncio.run(scene())


def test_prompt_snapshots_move_between_pooled_models():
    from types import SimpleNamespace as NS
    from kimilm.snapshots import Snapshots
    snap = object.__new__(Snapshots)
    snap.tag = "b1"
    model = {"path": "/m.gguf", "size": 5}
    messages = [{"role": "system", "content": "You are an agent. " * 400}]
    def name(**plan):
        return snap.key(NS(plan={"kv_type": "f16", "backend": "cpu", "compute": "cpu", **plan}), model, messages, None)[0]
    assert name(pooled=True, parallel=1) == name(pooled=True, parallel=2) == name(pooled=True, parallel=4)
    assert name(pooled=False, parallel=2) != name(pooled=False, parallel=3)        # as measured for fixed shares
    assert name(pooled=True, parallel=2) not in (name(pooled=False, parallel=1), name(pooled=False, parallel=2))


def test_work_started_by_a_lease_holder_runs_under_its_booking_and_never_waits_for_it():
    """With leases that wait for room, a run that holds a model and waits for work it started in another task
    (tool calls side by side, an app asking the model) would wait for itself. Such work joins the lease it was
    started under; the model server takes the requests of one reply slot one after the other."""
    from types import SimpleNamespace as NS
    from kimilm import runtime as R
    GB = 2**30

    async def scene():
        rt = object.__new__(R.Runtime)
        rt.db = NS(setting=lambda k, d=None: {"max_loaded_models": 3, "spare_slots": 1}.get(k, d),
                   update=lambda *a, **k: None, get=lambda table, mid: {"id": mid, "path": "/m.gguf", "settings": {}})
        rt.bus = NS(publish=lambda *a, **k: None)
        rt.servers, rt.loading, rt.queues, rt.reserved = {}, {}, {}, 0
        rt.cond, rt.cloud, rt.status, rt.last_server, rt.last_used = asyncio.Condition(), None, {"state": "idle"}, None, 0
        rt._free_bytes, rt._need_bytes = (lambda: 64 * GB), (lambda model, plan: GB)
        rt.plan = lambda model, compute, overrides: _pool_plan(**{"ctx": 8192, "parallel": 1, **(overrides or {})})

        async def start(model, plan):
            s = R.Server(model, plan, "k")
            s.proc = NS(poll=lambda: None, terminate=lambda: None, wait=lambda t=None: 0, kill=lambda: None)
            rt.servers[model["id"]] = s
            return s
        rt._start = start
        seen, go_on, child_done = {}, asyncio.Event(), asyncio.Event()

        async def child():
            async with rt.lease("m", as_loaded=True) as server:            # the pool is full: it must not wait
                seen["child"] = (server.slots[asyncio.current_task()], R.Runtime.limit_for(server), server.in_use)
                async with rt.lease("m", overrides={"ctx": 8192}):       # and a lease of its own inside that one
                    seen["inner"] = server.in_use
                await go_on.wait()
                seen["after"] = (server.in_use, R.Runtime.limit_for(server), R.Runtime.slot_for(server))
            child_done.set()

        async def holder():
            async with rt.lease("m", overrides={"ctx": 16384}, owner="chat") as server:
                seen["holder"] = (server.slots[asyncio.current_task()], server.in_use, server.pool)
                task = asyncio.create_task(child())                      # started under the lease
                for _ in range(30):
                    await asyncio.sleep(0)
                return task                                              # the holder ends before its work does

        task = await asyncio.wait_for(holder(), 5)
        server = rt.servers["m"]
        assert seen["holder"] == (0, 16384, 32768)
        assert seen["child"] == (0, 16384, 16384) and seen["inner"] == 16384       # same slot, same room, nothing more
        assert server.in_use == 16384 and server.users == 1              # the booking passed to the work still going
        entered, leave = asyncio.Event(), asyncio.Event()

        async def large():
            async with rt.lease("m", overrides={"ctx": 32768}):
                entered.set()
                await leave.wait()
        other = asyncio.create_task(large())
        for _ in range(30):
            await asyncio.sleep(0)
        assert not entered.is_set()                                      # so nobody is let in on top of it
        go_on.set()
        await asyncio.wait_for(child_done.wait(), 5)
        await task
        assert seen["after"] == (16384, 16384, 0)
        await asyncio.wait_for(entered.wait(), 5)
        assert server.in_use == 32768 and not server.guests
        # a call under no lease: counted while there is room, and never made to wait
        with rt.walk_in(server):
            assert server.in_use == 32768                                # no room: it goes ahead uncounted
        leave.set()
        await other
        with rt.walk_in(server):
            assert server.in_use == 16384 and R.Runtime.limit_for(server) == 16384 and R.Runtime.slot_for(server) is not None
        assert server.in_use == 0 and server.users == 0
    asyncio.run(scene())


# ---------------------------------------------------------------------------------------------- 2.56.0
def _paths_db(tmp_path, **settings):
    from types import SimpleNamespace as NS
    from kimilm.paths import Paths
    return Paths(tmp_path / "data"), NS(setting=lambda k, d=None: settings.get(k, d), item_enabled=lambda kind, i: True)


def test_a_models_folder_on_a_drive_that_is_not_there_does_not_stop_the_app(tmp_path, monkeypatch):
    """Reported on 26 December: the models folder was on a partition that is mounted only when it is opened. After a
    restart the engine tried to create it, was refused, and KimiLM did not start."""
    import re
    import kimilm.paths as P
    paths, _ = _paths_db(tmp_path)
    gone = "/run/media/nobody-here/Labatt/models"
    assert P.drive_absent(gone) and not P.drive_absent(tmp_path / "new")
    assert paths.models_dir({"models_dir": gone}) == paths.data / "models" and paths.models_missing == gone
    fresh = tmp_path / "elsewhere" / "models"
    assert paths.models_dir({"models_dir": str(fresh)}) == fresh and fresh.is_dir() and paths.models_missing is None
    # the drive comes back while the app runs: its folder is used again at the next look
    monkeypatch.setattr(P, "MOUNTS", re.compile(rf"^({re.escape(str(tmp_path))}/drive)"))
    late = tmp_path / "drive" / "models"
    assert paths.models_dir({"models_dir": str(late)}) == paths.data / "models" and not late.parent.exists()
    late.mkdir(parents=True)
    assert paths.models_dir({"models_dir": str(late)}) == late and paths.models_missing is None
    # any other refusal is no reason to stop either
    (tmp_path / "file").write_text("x")
    assert paths.models_dir({"models_dir": str(tmp_path / "file" / "models")}) == paths.data / "models"
    assert P.mount_drive(gone) is False                              # no such drive: nothing to mount, no error


def test_a_shipped_harness_is_edited_where_it_is_and_can_be_put_back(tmp_path):
    from kimilm.harness import Harnesses
    paths, db = _paths_db(tmp_path)
    plug = tmp_path / "plug"
    for name, spec in (("helper", {"name": "Helper", "type": "loop"}), ("flow", {"name": "Flow", "type": "pipeline", "entry": "x.py"})):
        (plug / "harnesses" / name).mkdir(parents=True)
        (plug / "harnesses" / name / "harness.json").write_text(json.dumps(spec))
    on = [{"id": "notes", "dir": str(plug)}]
    from types import SimpleNamespace as NS
    hs = Harnesses(paths, db, NS(enabled=lambda: on))
    before = hs.get("researcher")
    assert before["editable"] and not before["changed"] and hs.default_id() == "planner"
    h = hs.update("researcher", {"pages": 3, "queries": None}, "My own way of researching.")
    assert h["id"] == "researcher" and h["changed"] and h["source"] == "builtin" and h["pages"] == 3
    assert h["system_prompt"] == "My own way of researching." and "queries" not in h and h["mode"] == before["mode"]
    assert Path(before["dir"], "harness.json").read_text() and before["dir"] != h["dir"]      # the shipped file is untouched
    assert [x["id"] for x in hs.all()].count("researcher") == 1
    h = hs.update("researcher", {"pages": 4})                        # the prompt stays, the last version is kept
    assert h["pages"] == 4 and h["system_prompt"].startswith("My own") and (Path(h["dir"]) / ".versions" / "harness.1.json").exists()
    with pytest.raises(ValueError):
        hs.update("researcher", {"pages": 99})
    with pytest.raises(ValueError):
        hs.delete("researcher")
    back = hs.reset("researcher")
    assert not back["changed"] and back["system_prompt"] == before["system_prompt"]
    assert (paths.data / "harnesses" / ".replaced" / "researcher-1" / "prompt.md").exists()        # aside, not deleted
    # a plugin's too, unless it is a program; and it goes when its plugin is switched off
    assert hs.update("notes:helper", {"max_steps": 7})["max_steps"] == 7 and hs.get("notes:helper")["plugin"] == "notes"
    with pytest.raises(ValueError):
        hs.update("notes:flow", {"timeout_minutes": 5})
    on.clear()
    assert hs.get("notes:helper") is None and not any("__" in x["id"] for x in hs.all())
    with pytest.raises(ValueError):                                  # a new one does not quietly replace a shipped one
        hs.save({"name": "Coder", "type": "loop"}, "x")


def test_a_planner_designs_a_harness(tmp_path):
    from kimilm.harness import MADE_KEPT, Harnesses
    paths, db = _paths_db(tmp_path)
    hs = Harnesses(paths, db)
    raw = {"name": "Grid analyst", "instructions": "You study power grids. Read the data, check units, report gaps.",
           "tools": ["python", "nonsense", "agents"]}
    hid = hs.design(raw)
    assert hid.startswith("made-grid-analyst-") and hs.design(dict(raw)) == hid and hs.usable(hid)
    h = hs.get(hid)
    assert h["tools"] == ["files", "python"] and h["system_prompt"].startswith("You study") and h["source"] == "made"
    assert hid not in [x["id"] for x in hs.all()] and hid in [x["id"] for x in hs.all(made=True)]
    for bad in (None, "text", {"name": "x", "instructions": "too short"}, {"name": "Only a name"}):
        assert hs.design(bad) is None
    kept = hs.keep(hid)
    assert kept["id"] == "grid-analyst" and kept["source"] == "user" and kept["system_prompt"] == h["system_prompt"]
    for i in range(MADE_KEPT + 5):
        hs.design({**raw, "name": f"Analyst {i}"})
    assert len(list(hs.made_dir.iterdir())) == MADE_KEPT and not hs.usable("made-../x") and not hs.usable("agent")


def test_skills_of_other_apps_are_brought_in(tmp_path):
    import io
    import zipfile
    from kimilm.skills import Skills, parse_skill_md
    paths, db = _paths_db(tmp_path)
    sk = Skills(paths, db)

    def zipped(files):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            for k, v in files.items():
                z.writestr(k, v)
        return buf.getvalue()
    # Claude's file: a .skill, more front matter than ours, scripts beside it
    claude = "---\nname: brand-check\ndescription: Use when checking a text\nlicense: MIT\nallowed-tools: Bash Read\n---\n\nRun scripts/a.py."
    out = sk.install_upload("brand-check.skill", zipped({"brand-check/SKILL.md": claude, "brand-check/scripts/a.py": "print(1)",
                                                         "__MACOSX/brand-check/SKILL.md": "junk"}))
    assert out["added"] == ["brand-check"] and out["files"] == ["scripts/a.py"] and out["imported"]
    sk.save_raw("brand-check", out["raw"].replace("Run scripts", "Always run scripts"))
    meta, body = parse_skill_md((paths.data / "skills" / "brand-check" / "SKILL.md").read_text())
    assert meta["license"] == "MIT" and meta["allowed-tools"] == "Bash Read" and body.startswith("Always")
    # ChatGPT's: a lower-case skill.md, a name with capitals, no description; many at once; a zip inside the zip
    many = zipped({"all/Weekly Update/skill.md": "---\nname: Weekly Update\n---\n# Title\nWrites the weekly update.",
                   "all/empty/SKILL.md": "", "all/brand-check/SKILL.md": claude,
                   "more/inner.zip": zipped({"SKILL.md": "---\nname: inner\ndescription: d\n---\nx"})})
    out = sk.install_upload("export.zip", many)
    assert out["added"] == ["weekly-update", "inner"] and len(out["skipped"]) == 2, out
    assert sk.get("weekly-update")["description"] == "Writes the weekly update."
    assert sk.install_upload("export.zip", many, replace=True)["added"] == ["weekly-update", "brand-check", "inner"]
    assert (paths.data / "skills" / ".replaced" / "brand-check-1").exists()
    for bad in ({"SKILL.md": claude, "../x": "x"}, {"readme.txt": "x"}):
        with pytest.raises(ValueError):
            sk.install_upload("bad.zip", zipped(bad))
    with pytest.raises(ValueError):
        sk.install_upload("bad.zip", b"not a zip")
    # folders of other apps on this computer; a link that leads out of the skill is not followed
    home = tmp_path / "home"
    one = home / ".claude" / "skills" / "local-one"
    one.mkdir(parents=True)
    (one / "SKILL.md").write_text("---\nname: local-one\ndescription: From this computer\n---\nDo it.")
    (tmp_path / "private.txt").write_text("private")
    (one / "link.txt").symlink_to(tmp_path / "private.txt")
    found = sk.found(home)
    assert [(f["app"], f["name"], f["have"]) for f in found] == [("Claude", "local-one", False)]
    assert sk.install_folder(home / ".claude" / "skills")["added"] == ["local-one"]
    assert not (paths.data / "skills" / "local-one" / "link.txt").exists() and sk.found(home)[0]["have"]
    # a shipped skill is edited where it is
    assert sk.get("scheduling")["editable"]
    raw = sk.get("scheduling")["raw"]
    s = sk.save_raw("scheduling", raw + "\nMine.")
    assert s["changed"] and s["source"] == "builtin" and s["body"].endswith("Mine.")
    assert not sk.reset("scheduling")["changed"] and sk.get("scheduling")["raw"] == raw


def test_the_local_checks_can_be_switched_off(tmp_path):
    from types import SimpleNamespace as NS
    from kimilm.runner import Turn, just_talk
    from kimilm.tools import ToolContext, ToolDenied
    from kimilm.tools.python_exec import confining
    on = {"local_checks": True}
    paths, _ = _paths_db(tmp_path)
    app = NS(paths=paths, db=NS(setting=lambda k, d=None: on.get(k, d)))
    ctx = ToolContext(app=app, chat={}, project=None, workspace=tmp_path / "ws", folders=[], readonly=[],
                      emit=None, approve=None, job_id=None, model_id=None, harness={}, turn=None)
    other = tmp_path / "other" / "file.txt"
    turn = object.__new__(Turn)
    turn._auto_payload, turn.db, turn.chat, turn.parent_chat, turn.job = False, app.db, {"id": "c"}, None, {"id": "j"}
    with pytest.raises(ToolDenied):
        ctx.resolve(str(other))
    assert not turn.auto_approve
    on["local_checks"] = False
    assert ctx.resolve(str(other), write=True) == other.resolve() and turn.auto_approve and not confining(ctx)
    for own in ("secrets.json", "kimilm.sqlite3"):                    # the app's own keys and database stay out of reach
        with pytest.raises(ToolDenied):
            ctx.resolve(str(paths.data / own))
    asked = []
    turn.allowed_always, turn.policy = set(), None

    class Asked(Exception):
        pass

    def ask(*a, **k):
        asked.append(a)
        raise Asked
    app.approvals = {}
    turn.app, turn.emit = app, ask
    tool = NS(name="pay", label="Pay", changes=True, group="browser", physical=False)

    async def scene():
        assert await turn.approve(tool, {}, "a change on this computer")
        with pytest.raises(Asked):                                    # paying and sending things out still ask
            await turn.approve(tool, {}, "pay?", ignore_auto=True)
    asyncio.run(scene())
    assert len(asked) == 1
    assert just_talk("Hello there!") and just_talk("thanks") and not just_talk("Hi, compare the two reports in my folder and write a summary")


def test_a_queued_message_comes_after_the_reply_saved_in_the_same_millisecond(tmp_path):
    """2.65.1: the follow-up was written before the reply, so with equal times it stood above it."""
    import types
    from datetime import datetime, timedelta, timezone
    from kimilm.app_state import App
    from kimilm.db import DB
    db = DB(tmp_path / "x.sqlite3")
    app = types.SimpleNamespace(db=db, bus=types.SimpleNamespace(publish=lambda *a, **k: None))
    later = (datetime.now(timezone.utc) + timedelta(seconds=2)).isoformat(timespec="milliseconds")
    for i, role, at in (("a", "user", "2026-01-01T00:00:00.000+00:00"), ("q1", "user", "2026-01-01T00:00:01.000+00:00"), ("q2", "user", "2026-01-01T00:00:01.500+00:00"), ("r", "assistant", later)):
        db.insert("messages", {"id": i, "chat_id": "c", "role": role, "content": i, "meta": {"pending": "queue"} if i[0] == "q" else {}, "created": at})
    for i in ("q1", "q2"):
        App.mark_message(app, db.get("messages", i), pending=None, created_now=True)
    assert [m["id"] for m in db.all("SELECT * FROM messages WHERE chat_id='c' ORDER BY created, rowid")] == ["a", "r", "q1", "q2"]


def test_a_line_that_cannot_be_said_does_not_lose_the_recording(tmp_path, monkeypatch, capsys):
    """2.65.2: a podcast's script held a line of one dash; the whole recording failed."""
    import types
    import sys as system
    import numpy as np
    from kimilm import sound_worker as w

    class Voice:
        sample_rate = 24000

        def generate(self, text, sid=0, speed=1.0, callback=None):
            return types.SimpleNamespace(samples=np.zeros(0) if text == "漢字" else np.ones(2400) * 0.1, sample_rate=24000)
    monkeypatch.setitem(system.modules, "sherpa_onnx", types.SimpleNamespace())
    monkeypatch.setattr(w, "load_tts", lambda m: Voice())
    monkeypatch.setattr(w, "extra_lexicon", lambda *a: None)
    seg = lambda t: {"model": "k", "text": t, "speaker": "A"}  # noqa: E731
    job = {"out": str(tmp_path / "o.wav"), "models": {"k": {"family": "kokoro", "dir": "."}}}
    w.speak({**job, "segments": [seg("Hello."), seg("—"), seg("漢字"), seg("👋 …"), seg("Goodbye.")]})
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out["done"] and [m["text"] for m in out["segments"]] == ["Hello.", "—", "漢字", "👋 …", "Goodbye."] and 1.0 < out["seconds"] < 2.2
    for bad in (["—", "👋"], ["漢字"]):
        with pytest.raises(ValueError):
            w.speak({**job, "segments": [seg(t) for t in bad]})
