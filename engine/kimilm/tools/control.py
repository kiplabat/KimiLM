"""KimiLM's own controls as tools (2.61.0): what a person does in its windows, for someone who is talking instead.
Schedules, triggers, pictures, sound and video have tools of their own; here is the rest: open a page, start a
long-running task, see and stop what is working, run a schedule now, and change a setting.

Settings that protect the user (approvals, confinement, code, installing, online spending and privacy) are not here,
whoever asks: an agent must not be able to loosen what holds it. The answer says where the user finds them."""
import re

from . import Tool, ToolError

PAGES = {"home": "new chat start", "activity": "tasks running", "performance": "speed telemetry", "usage": "statistics energy tokens",
         "apps": "applications", "games": "", "devices": "hardware", "tasks": "long-running tasks long tasks missions",
         "schedules": "scheduled tasks schedule", "triggers": "trigger tasks", "images": "pictures image", "sound": "audio podcast podcasts music voices",
         "video": "videos", "models": "model", "plugins": "connectors plugins and connectors mcp", "skills": "skill", "harnesses": "harness",
         "memory": "memories", "settings": "setting preferences options"}
LABEL = {"tasks": "Long-running tasks", "sound": "Audio", "plugins": "Plugins and connectors", "home": "a new chat"}

# name: (what it is, kind, limits). bool | int | float | voice | model | harness
SETTINGS = {
    "notify_sound": ("a short sound when something needs the user", "bool", None),
    "notify_done_seconds": ("tell the user a chat is done when it took longer than so many seconds", "int", (0, 3600)),
    "devices_watch": ("tell the user when a device is plugged in", "bool", None),
    "game_mode": ("game mode", "bool", None),
    "default_model": ("the model new chats use", "model", None),
    "default_harness": ("how new chats work (harness)", "harness", None),
    "unload_after_minutes": ("free a model's memory after so many idle minutes", "int", (0, 1440)),
    "max_loaded_models": ("models loaded at once", "int", (1, 8)),
    "thinking_default": ("new chats think before answering", "bool", None),
    "thinking_seconds": ("longest thinking, in seconds", "int", (0, 600)),
    "max_reply_tokens": ("longest reply, in tokens", "int", (256, 16384)),
    "memory_enabled": ("use what is in memory", "bool", None),
    "learn_enabled": ("learn from chats", "bool", None),
    "explore_when_idle": ("look for faster set-ups when the computer is idle", "bool", None),
    "energy_enabled": ("measure the energy of every piece of work", "bool", None),
    "sound_voice": ("Kimi's voice, by name", "voice", None),
    "voice_face": ("show Kimi's face while talking", "bool", None),
    "voice_speed": ("how fast Kimi speaks, 1 is normal", "float", (0.6, 1.8)),
    "voice_follow_seconds": ("how long Kimi keeps listening after an answer, in seconds", "int", (3, 120)),
    "voice_interrupt": ("the user can interrupt Kimi by talking", "bool", None),
    "voice_waiting": ("Kimi says something while a model loads or works", "bool", None),
    "voice_strict": ("Kimi answers only what is said to it, and asks when unsure", "bool", None),
    "voice_remember_moves": ("remember how spoken requests were done, to do them at once the next time", "bool", None),
    "voice_announce": ("Kimi says when a task is finished", "bool", None),
}
YES, NO = ("on", "yes", "true", "1", "enable", "enabled"), ("off", "no", "false", "0", "disable", "disabled")


def find_page(words):
    w = re.sub(r"[^a-z ]", " ", str(words or "").lower())
    w = re.sub(r"\s+", " ", re.sub(r"\b(the|my|page|screen|tab|window|please)\b", " ", w)).strip()
    for page, other in PAGES.items():
        names = {page, LABEL.get(page, "").lower().replace("-", " ")} - {""}
        if w in names or w.rstrip("s") in {n.rstrip("s") for n in names} or (w and w in other.split()) or (w and f" {w} " in f" {other.replace('-', ' ')} " and " " in w):
            return page
    return None


def page_name(page):
    return LABEL.get(page, page.capitalize())


async def open_page(ctx, page):
    p = find_page(page)
    if not p:
        raise ToolError("Pages: " + ", ".join(PAGES))
    ctx.app.bus.publish("open_page", page=p)
    return f"Opened {page_name(p)}."


async def start_long_task(ctx, task):
    job = ctx.app.start_mission(task, project_id=ctx.project["id"] if ctx.project else None, model=ctx.model_id or None, notify=True)
    return f"The long-running task has started (chat_id {job['chat_id']}). The user can follow it under Long-running tasks and is told when it needs them."


def working(app, but=None):
    return [j for j in app.jobs.list(limit=40, status="active") if j.get("chat_id") != but]


async def running_work(ctx):
    rows = working(ctx.app, ctx.chat["id"])
    return "\n".join(f"- {j['id']}: {j['title']} ({j['kind']}, {j['status']}){': ' + str(j.get('progress') or j.get('live') or '')[:120] if j.get('progress') or j.get('live') else ''}"
                     for j in rows) or "Nothing else is working right now."


async def stop_work(ctx, id):
    rows = working(ctx.app, ctx.chat["id"])
    hit = next((j for j in rows if j["id"] == id), None) or next((j for j in rows if str(id).lower() in str(j["title"]).lower()), None)
    if not hit:
        raise ToolError("Nothing by that id or name is working. " + await running_work(ctx))
    ctx.app.jobs.cancel(hit["id"])
    return f"Stopped: {hit['title']}"


async def run_schedule(ctx, name):
    rows = ctx.app.scheduler.list()
    hit = next((r for r in rows if str(name).lower() in (r["id"].lower(), r["name"].lower())), None) or \
        next((r for r in rows if str(name).lower() in r["name"].lower()), None)
    if not hit:
        raise ToolError("No scheduled task by that name. There are: " + (", ".join(r["name"] for r in rows) or "none"))
    ctx.app.scheduler.run_now(hit["id"])
    return f"'{hit['name']}' is running now."


def set_value(app, name, value):
    """Check and save a setting of SETTINGS; returns (value, how it reads)."""
    if name not in SETTINGS:
        raise ValueError("That setting is not one I can change. Those that protect you (approvals, code, programs, online costs) are "
                         "only in Settings. I can change: " + "; ".join(f"{k} ({v[0]})" for k, v in SETTINGS.items()))
    _, kind, limits = SETTINGS[name]
    text = str(value).strip()
    low = text.lower()
    if kind == "bool":
        if low not in YES + NO:
            raise ValueError("Say on or off")
        v = low in YES
    elif kind in ("int", "float"):
        try:
            v = float(text)
        except ValueError:
            raise ValueError(f"{name} is a number") from None
        if not limits[0] <= v <= limits[1]:
            raise ValueError(f"{name} is between {limits[0]} and {limits[1]}")
        v = int(v) if kind == "int" else round(v, 2)
    elif kind == "voice":
        from ..sound import SoundError
        try:
            found = app.sound.voice(text)
        except SoundError as exc:
            raise ValueError(str(exc)) from None
        v, text = found["id"], found["name"]
    else:
        rows = app.models.installed() if kind == "model" else app.harnesses.all()
        hit = next((r for r in rows if low in (str(r["id"]).lower(), str(r["name"]).lower())), None) or \
            next((r for r in rows if low and low in str(r["name"]).lower()), None)
        if not hit:
            raise ValueError("There are: " + ", ".join(str(r["name"]) for r in rows[:30]))
        v, text = hit["id"], hit["name"]
    app.db.set_setting(name, v)
    app.bus.publish("settings_changed")
    if name == "sound_voice":
        app.bus.publish("sound_changed")
    return v, "on" if v is True else "off" if v is False else text


async def change_setting(ctx, name, value):
    try:
        _, reads = set_value(ctx.app, name, value)
    except ValueError as exc:
        raise ToolError(str(exc)) from None
    return f"Set: {SETTINGS[name][0]}: {reads}."


S = lambda props, req: {"type": "object", "properties": props, "required": req}  # noqa: E731
TOOLS = [
    Tool("open_page", "Open a page of KimiLM for the user.", S({"page": {"enum": list(PAGES)}}, ["page"]), open_page, "control",
         label="Open a page", summary=lambda a: f"Open {a.get('page')}"),
    Tool("start_long_task", "Start a long-running task: work of many steps or hours that goes on by itself until it is solved. Give the "
         "whole task in words that stand on their own.", S({"task": {"type": "string"}}, ["task"]), start_long_task, "control",
         changes=True, label="Start a long-running task", summary=lambda a: f"Start a long-running task: {a.get('task', '')[:200]}"),
    Tool("running_work", "What KimiLM is working on now, with the id of each task.", S({}, []), running_work, "control",
         label="See what is running", summary=lambda a: "See what is running"),
    Tool("stop_work", "Stop a task that is running (its id from running_work, or its name).", S({"id": {"type": "string"}}, ["id"]),
         stop_work, "control", changes=True, label="Stop a task", summary=lambda a: f"Stop {a.get('id')}"),
    Tool("run_schedule", "Run a scheduled task now, by its name.", S({"name": {"type": "string"}}, ["name"]), run_schedule, "control",
         changes=True, label="Run a scheduled task now", summary=lambda a: f"Run '{a.get('name')}' now"),
    Tool("change_setting", "Change one of KimiLM's settings (value: on, off, a number or a name).",
         S({"name": {"enum": list(SETTINGS)}, "value": {"type": "string"}}, ["name", "value"]),
         change_setting, "control", label="Change a setting", summary=lambda a: f"Set {a.get('name')} to {a.get('value')}"),
]
