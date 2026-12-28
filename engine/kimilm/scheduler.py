"""Scheduled tasks: run a prompt (or a pipeline harness) on a schedule, in its own chat, while the app is open
(it can start with Windows and sit in the tray). Missed runs can catch up once when the app starts again.

2.9.0: a scheduled task can carry a set-up (missions.plan_setup writes one from a sentence; the user confirms
it): kind "mission" runs it as a long-running task with that team and those limits, and "allow" lists what the
run may do without asking (tool groups). Anything else still asks and notifies, so "approve everything" is no
longer the only way to run unattended.

2.51.0: a run that is due while the task's previous run is still going is no longer dropped. One late run is kept
(not one per missed time: a task that takes 30 minutes and is due every 15 would pile up without end) and it
starts as soon as the previous run ends. The list says so, with how long the task's runs take, so that a task
whose runs outlast its interval is seen for what it is.

2.53.0: routines. A task that does the same steps at every run (look something up, compute, add to a file) took a
model 22 to 31 minutes a run on a slow laptop, every time from nothing. Such a task can now keep the program that
did a run (the model writes it with run_python and `routine=true`, and the run itself proves it). Later runs
execute the program, without loading a model; if it fails, the model takes that run and may repair it. The
routine is kept with the task (setting `schedule_routine:<id>`), shown and removable in Schedules, switched off
after three failures in a row, and forgotten when the task's request or harness changes. Every run of a task works
in the task's own folder (`workspaces/schedule-<id>`), so a file a run keeps is there for the next.

2.58.0: a task whose row has a `trigger` starts when something happens (triggers.py). It has no time (`cron` empty)
and is not in this list; everything about its runs is here."""
import asyncio
import re
from datetime import datetime, timedelta, timezone

from croniter import croniter

from . import triggers
from .db import new_id, now

DAYS = {"monday": 1, "tuesday": 2, "wednesday": 3, "thursday": 4, "friday": 5, "saturday": 6, "sunday": 0,
        "mon": 1, "tue": 2, "wed": 3, "thu": 4, "fri": 5, "sat": 6, "sun": 0}


def _time(text):
    m = re.search(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", text)
    if not m:
        return 9, 0
    hour, minute = int(m.group(1)), int(m.group(2) or 0)
    if m.group(3) == "pm" and hour < 12:
        hour += 12
    if m.group(3) == "am" and hour == 12:
        hour = 0
    if not (0 <= hour < 24 and 0 <= minute < 60):
        raise ValueError("That time is not valid")
    return hour, minute


def parse_when(text):
    """Plain-English schedule (or a 5-field cron expression) → cron expression."""
    t = (text or "").strip().lower()
    if re.fullmatch(r"[\d*/,\-]+(\s+[\d*/,\-a-z]+){4}", t):
        if not croniter.is_valid(t):
            raise ValueError("That cron expression is not valid")
        return t
    m = re.search(r"every\s+(\d+)\s*min", t)
    if m:
        n = int(m.group(1))
        if n < 15:
            raise ValueError("The shortest interval is 15 minutes")
        return f"*/{n} * * * *"
    m = re.search(r"every\s+(\d+)\s*h", t)
    if m:
        return f"0 */{int(m.group(1))} * * *"
    if re.search(r"every\s+hour|hourly", t):
        return "0 * * * *"
    time_part = re.sub(r"every\s+\d+\s*\w+|day\s+\d{1,2}\b|\d{1,2}(st|nd|rd|th)\b", "", t)
    hour, minute = _time(time_part) if re.search(r"\d", time_part) else (9, 0)
    if "month" in t:
        m = re.search(r"day\s+(\d{1,2})|(\d{1,2})(?:st|nd|rd|th)", t)
        day = int(m.group(1) or m.group(2)) if m else 1
        if not 1 <= day <= 28:
            raise ValueError("For monthly tasks choose a day from 1 to 28")
        return f"{minute} {hour} {day} * *"
    if "weekday" in t or "work day" in t or "workday" in t:
        return f"{minute} {hour} * * 1-5"
    if "weekend" in t:
        return f"{minute} {hour} * * 0,6"
    days = [DAYS[d] for d in DAYS if re.search(rf"\b{d}s?\b", t)]
    if days:
        return f"{minute} {hour} * * {','.join(str(d) for d in sorted(set(days)))}"
    if re.search(r"day|daily|night|morning|evening|every", t) or re.search(r"\d", t):
        return f"{minute} {hour} * * *"
    raise ValueError("I could not understand that schedule. Try 'every day at 08:30', 'weekdays at 9', "
                     "'every 3 hours' or 'every monday at 10:00'.")


def describe(cron):
    try:
        minute, hour, dom, month, dow = cron.split()
    except ValueError:
        return cron
    if hour.startswith("*/") and minute == "0":
        return f"Every {hour[2:]} hours"
    if minute.startswith("*/"):
        return f"Every {minute[2:]} minutes"
    if hour == "*" and minute == "0":
        return "Every hour"
    at = f"{int(hour):02d}:{int(minute):02d}" if hour.isdigit() and minute.isdigit() else f"{hour}:{minute}"
    names = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
    if dow == "1-5":
        return f"Weekdays at {at}"
    if dow == "0,6":
        return f"Weekends at {at}"
    if dow != "*":
        return ", ".join(names[int(d) % 7] for d in dow.split(",") if d.isdigit()) + f" at {at}"
    if dom != "*":
        return f"Monthly on day {dom} at {at}"
    return f"Every day at {at}"


def interval_seconds(cron):
    """Seconds between two runs of this schedule (from its next two times), or 0."""
    try:
        it = croniter(cron, datetime.now().astimezone())
        first = it.get_next(datetime)
        return int((it.get_next(datetime) - first).total_seconds())
    except Exception:
        return 0


def next_after(cron, after=None):
    base = after or datetime.now().astimezone()
    return croniter(cron, base).get_next(datetime)


class Scheduler:
    def __init__(self, app):
        self.app = app
        self.db = app.db

    def list(self):
        rows = [r for r in self.db.all("SELECT * FROM schedules ORDER BY name") if not r.get("trigger")]
        for r in rows:
            r["when"] = describe(r["cron"])
            r["running"] = self.running(r["id"])
            late = self.db.setting(f"schedule_late:{r['id']}", None) or {}
            r["late"] = bool(late)                       # a run is waiting for the previous one to end
            r["merged"] = int(late.get("merged") or 0)   # due times that the waiting run stands for
            r["typical_seconds"] = self.typical_seconds(r["id"])
            r["interval_seconds"] = interval_seconds(r["cron"])
            routine = self.routine(r["id"], any_state=True)       # without the code: the list is asked for often
            r["routine"] = {k: routine.get(k) for k in ("summary", "saved", "by", "runs", "failures", "enabled",
                                                        "seconds", "last_run", "last_ok", "why_off")} \
                if routine else None
        return rows

    # ------------------------------------------------------------------ routines (2.53.0)
    def routines_on(self):
        return bool(self.db.setting("schedule_routines", True))

    def routine(self, sid, any_state=False):
        """The program this task keeps for its runs, or None. any_state: also one that is switched off."""
        r = self.db.setting(f"schedule_routine:{sid}", None)
        if not isinstance(r, dict) or not r.get("code"):
            return None
        return r if any_state or (r.get("enabled", True) and self.routines_on()) else None

    def save_routine(self, sid, code, summary="", model=None, seconds=0.0):
        row = self.db.get("schedules", sid)
        if not row or not self.routines_on() or not str(code or "").strip():
            return None
        r = {"code": code, "summary": " ".join(str(summary or "").split())[:200], "saved": now(), "by": model,
             "runs": 0, "failures": 0, "enabled": True, "seconds": round(float(seconds or 0), 1)}
        self.db.set_setting(f"schedule_routine:{sid}", r)
        self.app.log(f"schedule {row['name']}: kept a routine ({len(code.splitlines())} lines)")
        self.app.bus.publish("schedules_changed")
        return r

    def routine_ran(self, sid, ok, seconds, output=""):
        r = self.routine(sid, any_state=True)
        if not r:
            return None
        r["last_run"], r["last_ok"] = now(), bool(ok)
        r["last_output"] = str(output or "")[-1200:]
        if ok:
            r["runs"] = int(r.get("runs") or 0) + 1
            r["failures"] = 0
            r["seconds"] = round(float(seconds or 0), 1)
        else:
            r["failures"] = int(r.get("failures") or 0) + 1
            if r["failures"] >= 3:                 # three runs in a row: stop trying it (a model's run can save a new one)
                r["enabled"] = False
                r["why_off"] = "it failed three runs in a row"
        self.db.set_setting(f"schedule_routine:{sid}", r)
        self.app.bus.publish("schedules_changed")
        return r

    def enable_routine(self, sid, enabled=True):
        r = self.routine(sid, any_state=True)
        if not r:
            return None
        r["enabled"] = bool(enabled)
        if enabled:
            r["failures"] = 0
            r.pop("why_off", None)
        self.db.set_setting(f"schedule_routine:{sid}", r)
        self.app.bus.publish("schedules_changed")
        return r

    def forget_routine(self, sid, why=""):
        if self.db.setting(f"schedule_routine:{sid}", None):
            self.db.set_setting(f"schedule_routine:{sid}", None)
            row = self.db.get("schedules", sid) or {}
            self.app.log(f"schedule {row.get('name') or sid}: its routine was forgotten" + (f" ({why})" if why else ""))
            self.app.bus.publish("schedules_changed")

    def running(self, sid):
        return any((self.db.get("jobs", jid) or {}).get("schedule_id") == sid for jid in self.app.jobs.tasks)

    def typical_seconds(self, sid):
        """How long this task's runs take: the middle one of its last five finished runs (0 when none)."""
        rows = self.db.all("SELECT started, finished FROM jobs WHERE schedule_id=? AND status='done' AND started "
                           "IS NOT NULL AND finished IS NOT NULL ORDER BY created DESC LIMIT 5", (sid,))
        took = []
        for r in rows:
            try:
                took.append((datetime.fromisoformat(r["finished"]) - datetime.fromisoformat(r["started"])).total_seconds())
            except (TypeError, ValueError):
                continue
        return int(sorted(took)[len(took) // 2]) if took else 0

    def create(self, data):
        sid = new_id("sch_")
        trigger = triggers.clean(data["trigger"], self.app, sid) if data.get("trigger") else {}
        cron = "" if trigger else data.get("cron") or parse_when(data.get("when", ""))
        if not trigger and not croniter.is_valid(cron):
            raise ValueError("Invalid schedule")
        row = {"id": sid, "name": data.get("name") or ("Trigger task" if trigger else "Scheduled task"), "enabled": int(data.get("enabled", 1)),
               "cron": cron, "prompt": data.get("prompt", ""), "harness": data.get("harness") or "",
               "model": data.get("model") or "", "project_id": data.get("project_id"),
               "inputs": data.get("inputs") or {}, "chat_mode": data.get("chat_mode", "new"),
               "connectors": data.get("connectors") or [], "auto_approve": int(bool(data.get("auto_approve"))),
               "catch_up": int(data.get("catch_up", 1)), "only_on_ac": int(bool(data.get("only_on_ac"))),
               "max_runs_per_day": int(data.get("max_runs_per_day") or 0), "setup": self._setup(data.get("setup")),
               "next_run": None if trigger else next_after(cron).isoformat(timespec="seconds"), "trigger": trigger,
               "created": now(), "updated": now()}
        self.db.insert("schedules", row)
        if trigger.get("type") == "webhook":
            self.app.triggers.secret(sid)
        self.app.bus.publish("schedules_changed")
        self.app.bus.publish("triggers_changed", id=sid)
        return self.db.get("schedules", sid)

    def _setup(self, setup):
        """The set-up as stored: empty for a plain scheduled prompt."""
        if not isinstance(setup, dict) or not setup:
            return {}
        from .missions import clean_setup
        clean = clean_setup(setup, self.app)
        return {k: clean[k] for k in ("kind", "goal", "done_when", "team", "limits", "allow", "outline")}

    def update(self, sid, data):
        row = self.db.get("schedules", sid)
        if not row:
            raise KeyError(sid)
        values = {}
        if "setup" in data:
            values["setup"] = self._setup(data["setup"])
        for key in ("name", "prompt", "harness", "model", "project_id", "inputs", "chat_mode", "connectors"):
            if key in data:
                values[key] = data[key]
        for key in ("enabled", "auto_approve", "catch_up", "only_on_ac"):
            if key in data:
                values[key] = int(bool(data[key]))
        if "max_runs_per_day" in data:
            values["max_runs_per_day"] = int(data["max_runs_per_day"] or 0)
        old = row.get("trigger") or {}
        if old and data.get("trigger"):
            # the options this call leaves out stay as they are; a different kind of start begins anew
            t = data["trigger"]
            values["trigger"] = triggers.clean({**old, **t} if t.get("type", old["type"]) == old["type"] else t, self.app, sid)
        if not old and (data.get("when") or data.get("cron")):
            values["cron"] = data.get("cron") or parse_when(data["when"])
            if not croniter.is_valid(values["cron"]):
                raise ValueError("Invalid schedule")
        if not old:
            values["next_run"] = next_after(values.get("cron", row["cron"])).isoformat(timespec="seconds")
        values["updated"] = now()
        if "enabled" in values and not values["enabled"]:
            self.db.set_setting(f"schedule_late:{sid}", None)       # switched off: no run is waiting any more
        if any(k in values and values[k] != row.get(k) for k in ("prompt", "harness")) or (
                "setup" in values and (values["setup"] or {}).get("kind") == "mission"):
            self.forget_routine(sid, "the task was changed")        # 2.53.0: it was the program of another task
        elif "trigger" in values and values["trigger"]["type"] != old["type"]:
            self.forget_routine(sid, "something else starts it now")
        self.db.update("schedules", sid, values)
        if old:
            if "trigger" in values and not triggers.same_watch(values["trigger"], old):
                self.app.triggers.forget_state(sid)                 # another thing is watched: begin with a first look
            elif values.get("enabled") and not row["enabled"]:
                self.app.triggers.rebase(self.db.get("schedules", sid))
            if values.get("trigger", old)["type"] == "webhook":
                self.app.triggers.secret(sid)
            self.app.triggers.due.pop(sid, None)
            self.app.bus.publish("triggers_changed", id=sid)
        self.app.bus.publish("schedules_changed")
        return self.db.get("schedules", sid)

    def delete(self, sid):
        self.db.set_setting(f"schedule_late:{sid}", None)
        self.db.set_setting(f"schedule_routine:{sid}", None)
        if (self.db.get("schedules", sid) or {}).get("trigger"):
            self.app.triggers.removed(sid)
            self.app.bus.publish("triggers_changed", id=sid)
        self.db.delete("schedules", sid)
        self.app.bus.publish("schedules_changed")

    def runs_today(self, sid):
        start = datetime.now().astimezone().replace(hour=0, minute=0, second=0, microsecond=0)
        return self.db.one("SELECT COUNT(*) AS n FROM jobs WHERE schedule_id=? AND created>=?",
                           (sid, start.astimezone(timezone.utc).isoformat(timespec="seconds")))["n"]

    def run_now(self, sid, reason="manual", events=None):
        """Start a run. events (2.58.0): what started a trigger task; the run gets them with its request."""
        s = self.db.get("schedules", sid)
        if not s:
            raise KeyError(sid)
        if self.running(sid):
            raise ValueError("This task is already running")
        self.db.set_setting(f"schedule_late:{sid}", None)       # this run is the one that was waiting, if any
        chat_id = s.get("chat_id") if s["chat_mode"] == "same" and s.get("chat_id") and \
            self.db.get("chats", s["chat_id"]) else None
        # a schedule with no connectors chosen may use every connector that is switched on and can connect with
        # nobody there (2.15.0): what is installed is what a scheduled task can use
        connectors = s.get("connectors") or self.app.connectors.usable()
        if not chat_id:
            title = f"{s['name']} · {datetime.now().strftime('%d %b %H:%M')}"
            trigger = s.get("trigger") or {}
            # a task that watches a folder may use it; its own folder stays the first, where results go
            folders = [str(self.app.paths.workspace(f"schedule-{sid}")), trigger["path"]] if trigger.get("type") == "folder" else None
            chat = self.app.create_chat(project_id=s.get("project_id"), title=title, model=s.get("model") or None,
                                        harness=s.get("harness") or None, connectors=connectors, folders=folders,
                                        origin="schedule", schedule_id=sid)
            chat_id = chat["id"]
            if self.db.setting("schedule_shared_folder", True):
                # 2.53.0: every run of this task works in the task's folder (App.workspace). Before, each run's
                # chat had a folder of its own, so "add to the file every time" made a new file every time.
                self.db.set_setting(f"chat_workspace:{chat_id}", f"schedule-{sid}")
            if s["chat_mode"] == "same":
                self.db.update("schedules", sid, {"chat_id": chat_id})
        elif not (self.db.get("chats", chat_id) or {}).get("connectors"):
            self.db.update("chats", chat_id, {"connectors": connectors})    # (a choice made in the chat itself stays)
        prompt = s.get("prompt") or "Run."
        notify, trigger = True, s.get("trigger") or {}
        if trigger:
            outside = trigger["type"] in triggers.OUTSIDE
            if events:
                prompt = triggers.request_text(prompt, events, outside)
            triggers.write_event_file(self.app.workspace(chat_id), s, events or [])
            # what somebody else can start asks before it changes something, unless the user trusts this task
            self.db.set_setting(f"chat_asks:{chat_id}", not trigger["self_approve"])
            notify = not trigger.get("quiet")
        setup = s.get("setup") or {}
        policy = {"allow": setup["allow"]} if setup.get("allow") else None
        if setup.get("kind") == "mission":     # a long-running task with the team and limits of its set-up
            job = self.app.start_mission(prompt, setup={**setup, "name": s["name"]}, chat_id=chat_id,
                                         kind="schedule", schedule_id=sid, notify=notify, reason=reason)
            if s["auto_approve"]:
                self.db.set_setting(f"chat_auto_approve:{chat_id}", True)
        else:
            job = self.app.start_turn(chat_id, prompt, kind="schedule", schedule_id=sid, notify=notify,
                                      payload={"auto_approve": bool(s["auto_approve"]), "policy": policy,
                                               "inputs": s.get("inputs") or {}, "reason": reason,
                                               # 2.53.0: the task keeps a program for its runs: this run executes it
                                               "routine": bool(self.routine(sid))})
        self.db.update("schedules", sid, {"last_run": now()})
        return job

    async def loop(self):
        await asyncio.sleep(5)
        first = True
        while True:
            try:
                self.tick(first)
            except Exception as exc:
                self.app.log(f"scheduler: {type(exc).__name__}: {exc}")
            first = False
            await asyncio.sleep(20)

    def tick(self, startup=False):
        current = datetime.now().astimezone()
        for s in self.db.all("SELECT * FROM schedules WHERE enabled=1"):
            if s.get("trigger"):                         # 2.58.0: triggers.py starts it
                continue
            due = datetime.fromisoformat(s["next_run"]) if s.get("next_run") else current
            if due > current:
                # 2.51.0: a run that was due while the previous one was still going starts when that one ends
                late = self.db.setting(f"schedule_late:{s['id']}", None)
                if late and not self.running(s["id"]) and self.may_run(s):
                    try:
                        self.run_now(s["id"], reason="late")
                        self.app.log(f"schedule {s['name']}: started late (was due {late.get('due')}; the run "
                                     f"before it had not ended)")
                    except ValueError as exc:
                        self.app.log(f"schedule {s['name']}: not started ({exc})")
                continue
            missed = current - due > timedelta(minutes=10)
            values = {"next_run": next_after(s["cron"], current).isoformat(timespec="seconds")}
            self.db.update("schedules", s["id"], values)
            if missed and not s["catch_up"]:
                continue
            if not self.may_run(s, say=True):
                continue
            if self.running(s["id"]):
                # still working on the run before: keep one late run (not one per missed time), start it when
                # the run ends
                late = self.db.setting(f"schedule_late:{s['id']}", None) or {}
                self.db.set_setting(f"schedule_late:{s['id']}", {"due": late.get("due") or due.isoformat(timespec="seconds"),
                                                                 "merged": int(late.get("merged") or 0) + 1})
                self.app.log(f"schedule {s['name']}: due while its previous run is still going; it starts when "
                             f"that run ends")
                self.app.bus.publish("schedules_changed")
                continue
            try:
                self.run_now(s["id"], reason="catch-up" if missed else "schedule")
            except ValueError as exc:
                self.app.log(f"schedule {s['name']}: not started ({exc})")
                continue
        self.app.bus.publish("schedules_tick")

    def may_run(self, s, say=False):
        """The task's own conditions: mains power when it asks for it, and its runs a day."""
        from .hardware import power
        if s["only_on_ac"] and not power()["on_ac"]:
            if say:
                self.app.log(f"schedule {s['name']}: skipped (on battery)")
            return False
        return not (s["max_runs_per_day"] and self.runs_today(s["id"]) >= s["max_runs_per_day"])
