"""Tools about the agent itself: memory, skills, scheduled tasks and harnesses."""
import os
from pathlib import Path

from . import Tool, ToolError


async def remember(ctx, text, scope="project"):
    if scope == "project" and not ctx.project:
        scope = "global"
    if scope == "global" and ctx.app.memory.isolated(ctx.project):
        scope = "project"                  # this project keeps its memory to itself
    scope_id = ctx.project["id"] if scope == "project" else (ctx.chat["id"] if scope == "chat" else "")
    try:
        row, created = ctx.app.memory.add(scope, text, scope_id, "fact", "agent", ctx.chat["id"])
    except ValueError as exc:
        raise ToolError(str(exc)) from exc
    ctx.emit("memory_saved", item={"id": row["id"], "text": row["text"], "scope": scope})
    return ("Saved to memory" if created else "Updated an existing memory") + f" ({scope}): {row['text']}"


async def search_memory(ctx, query):
    rows = await ctx.app.knowledge.search_memory(query, ctx.chat, ctx.project)
    return "\n".join(f"- ({r['scope']}) {r['text']}" for r in rows) or "Nothing in memory matches."


def _when(iso):
    return (iso or "")[:10]


async def search_chats(ctx, query):
    hits = await ctx.app.knowledge.search_chats(query, ctx.chat, ctx.project, k=8)
    if not hits:
        return ("No earlier chat matches. (This project keeps its chats to itself.)"
                if ctx.app.memory.isolated(ctx.project) else "No earlier chat matches.")
    out = []
    for h in hits:
        where = f" · project {h['project_name']}" if h.get("project_name") else ""
        lines = [f"- chat_id {h['id']}: “{h.get('title') or 'untitled'}” ({_when(h.get('updated'))}{where})"]
        for m in h["matches"]:
            lines.append(f"    {m['role']}: {m['snippet']}")
        out.append("\n".join(lines))
    return "\n".join(out) + "\n\nUse read_chat with a chat_id to read more of one."


async def read_chat(ctx, chat_id, query=""):
    k = ctx.app.knowledge
    if chat_id == ctx.chat["id"]:
        raise ToolError("That is this chat; its messages are already in front of you")
    if not ctx.app.db.get("chats", chat_id) or not k.may_read_chat(chat_id, ctx.chat, ctx.project):
        raise ToolError("No chat with that id that this chat may read (use search_chats to find one)")
    return k.read_chat(chat_id, query) or "That chat is empty."


async def search_knowledge(ctx, query):
    if not ctx.project:
        return "This chat is not in a project, so there are no knowledge files to search."
    hits = await ctx.app.knowledge.search_knowledge(ctx.project["id"], query, k=8)
    if not hits:
        return "Nothing in the project's knowledge files matches."
    return "\n\n".join(f"[{h['doc']}] {h['text']}" for h in hits)


async def update_project_notes(ctx, text, section="Status"):
    if not ctx.project:
        raise ToolError("This chat is not in a project; use remember instead")
    try:
        _, added = ctx.app.memory.add_note(ctx.project["id"], section, text)
    except ValueError as exc:
        raise ToolError(str(exc)) from exc
    if added:
        ctx.emit("memory_saved", item={"id": "notes", "text": text, "scope": "notes"})
    return (f"Added to the project notes under {section}." if added else "The notes already say that.")


async def load_skill(ctx, name):
    skill = ctx.app.skills.get(name)
    if not skill or not skill["enabled"]:
        names = ", ".join(s["name"] for s in ctx.app.skills.enabled())
        raise ToolError(f"No enabled skill named {name!r}. Available: {names}")
    ctx.loaded_skills.add(skill["id"])
    ctx.emit("skill_loaded", skill=skill["name"])
    files = ""
    if skill["files"]:                         # 2.71.0: how the links in the text are followed, and where its programs are
        files = ("\n\nFiles in this skill: " + ", ".join(skill["files"]) + f".\nA link in the text above, such as [Title](references/x.md), is "
                 f"one of these files: read it with read_skill_file(name=\"{skill['name']}\", path=\"references/x.md\"). Read only the ones the task needs.")
        if any(f.replace("\\", "/").startswith("scripts/") for f in skill["files"]):
            files += (f"\nIts programs are in {Path(skill['dir']) / 'scripts'}. Run one in run_python, for example: import subprocess, sys; "
                      f"r = subprocess.run([sys.executable, r\"{Path(skill['dir']) / 'scripts'}{os.sep}NAME.py\", \"--help\"], capture_output=True, text=True); "
                      "print(r.stdout, r.stderr). Results go to your own working folder, never into the skill's.")
    if skill.get("imported"):                  # 2.56.0: written for another app: its tools have other names here
        from ..skills import TOOL_NAMES
        files += (f"\n\nThis skill was written for another app. Its folder is {skill['dir']}. The tools it names are "
                  f"called differently here: {TOOL_NAMES}.")
    return f"# Skill: {skill['name']}\n{skill['body']}{files}"


async def read_skill_file(ctx, name, path):
    skill = ctx.app.skills.get(name)
    if not skill:
        raise ToolError(f"No skill named {name!r}")
    try:
        p = ctx.app.skills.path_of(skill, path)
    except KeyError as exc:
        raise ToolError(f"{skill['name']} has no file {path!r}. It has: {', '.join(skill['files']) or 'no other files'}") from exc
    return p.read_text(encoding="utf-8", errors="replace")[:30000]


async def save_skill(ctx, name, description, instructions):
    existing = ctx.app.skills.get(name, with_body=False)
    try:
        if existing:
            skill = ctx.app.skills.save(name, description, instructions, skill_id=ctx.app.skills.own(existing["id"]))
        else:
            skill = ctx.app.skills.save(name, description, instructions)
    except ValueError as exc:
        raise ToolError(str(exc)) from exc
    ctx.app.bus.publish("skills_changed")
    return f"Skill '{skill['name']}' saved. It is now available to every chat (Skills page to edit or switch off)."


async def create_schedule(ctx, name, prompt, when, harness="", model=""):
    from ..scheduler import parse_when
    try:
        cron = parse_when(when)
    except ValueError as exc:
        raise ToolError(str(exc)) from exc
    row = ctx.app.scheduler.create({
        "name": name, "prompt": prompt, "cron": cron, "harness": harness or ctx.chat.get("harness") or "",
        "model": model or ctx.model_id or "", "project_id": ctx.project["id"] if ctx.project else None,
        "connectors": ctx.chat.get("connectors") or []})
    return f"Scheduled task '{name}' created ({cron}); next run {row['next_run']}. Manage it on the Schedules page."


async def list_schedules(ctx):
    rows = ctx.app.scheduler.list()
    out = [f"- {r['name']}: {r['cron']} ({'on' if r['enabled'] else 'off'}), next {r['next_run']}" for r in rows]
    out += [f"- {r['name']}: {r['when']} ({'on' if r['enabled'] else 'off'})" for r in ctx.app.triggers.list()]
    return "\n".join(out) or "No scheduled tasks yet."


async def create_trigger_task(ctx, name, prompt, on, harness="", model="", **flat):
    """2.58.0: a task that starts when something happens (triggers.py)."""
    from ..triggers import clean, describe, from_flat
    try:
        t = clean(from_flat({"on": on, **flat}, ctx.app), ctx.app)
        await ctx.app.triggers.check_connector(t)
    except (ValueError, KeyError, ConnectionError) as exc:
        raise ToolError(str(exc)) from exc
    row = ctx.app.scheduler.create({
        "name": name, "prompt": prompt, "trigger": t, "harness": harness or ctx.chat.get("harness") or "",
        "model": model or ctx.model_id or "", "project_id": ctx.project["id"] if ctx.project else None,
        "connectors": ctx.chat.get("connectors") or []})
    asks = "" if t["self_approve"] else (" What starts it comes from outside this computer, so its runs ask before they change "
                                         "something; the user can change that on the Triggers page.")
    where = " Its address and secret are on the Triggers page." if t["type"] == "webhook" else ""
    return f"Trigger task '{row['name']}' created: {describe(t, ctx.app)}.{where}{asks} Manage it on the Triggers page."


def _trigger_fields():
    from ..triggers import FLAT
    return FLAT["properties"]


async def save_harness(ctx, name, description, mode, instructions, tools=None, max_steps=8, skills=None):
    spec = {"name": name, "description": description, "type": "loop", "mode": mode,
            "tools": tools or ["files", "web", "memory", "skills"], "max_steps": int(max_steps or 8),
            "connectors": True}
    if skills:        # 2.46.0: skills the harness always has loaded (only ones that exist)
        known = {s["name"] for s in ctx.app.skills.all()}
        spec["skills"] = [s for s in dict.fromkeys(skills) if s in known][:8]
    try:
        h = ctx.app.harnesses.save(spec, prompt=instructions)
    except ValueError as exc:
        raise ToolError(str(exc)) from exc
    ctx.app.bus.publish("harnesses_changed")
    return f"Harness '{h['name']}' saved (id {h['id']}). Pick it in the chat's harness menu."


S = lambda props, req: {"type": "object", "properties": props, "required": req}  # noqa: E731
TOOLS = [
    Tool("remember", "Save one durable fact or preference to memory so future chats know it.",
         S({"text": {"type": "string"}, "scope": {"enum": ["global", "project", "chat"]}}, ["text"]),
         remember, "memory", label="Remember", summary=lambda a: f"Remember: {a.get('text')}"),
    Tool("search_memory", "Search what has been remembered.", S({"query": {"type": "string"}}, ["query"]),
         search_memory, "memory", label="Search memory", summary=lambda a: f"Search memory: {a.get('query')}"),
    Tool("search_chats", "Search the user's earlier chats (by words and meaning). Returns matching chats with "
         "snippets and their chat_id.", S({"query": {"type": "string"}}, ["query"]), search_chats, "memory",
         label="Search earlier chats", summary=lambda a: f"Search earlier chats: {a.get('query')}"),
    Tool("read_chat", "Read an earlier chat found with search_chats (long chats: the parts matching query).",
         S({"chat_id": {"type": "string"}, "query": {"type": "string"}}, ["chat_id"]), read_chat, "memory",
         label="Read an earlier chat", summary=lambda a: f"Read earlier chat {a.get('chat_id')}"),
    Tool("search_knowledge", "Search the project's knowledge files (documents the user added to the project). "
         "Returns passages with their file names.", S({"query": {"type": "string"}}, ["query"]), search_knowledge,
         "memory", label="Search knowledge files", summary=lambda a: f"Search knowledge files: {a.get('query')}"),
    Tool("update_project_notes", "Add one line to the project's running notes: a decision, a status change or an "
         "open question that matters beyond this chat.",
         S({"text": {"type": "string"}, "section": {"enum": ["Decisions", "Status", "Open questions"]}}, ["text"]),
         update_project_notes, "memory", label="Update project notes",
         summary=lambda a: f"Project notes ({a.get('section') or 'Status'}): {a.get('text')}"),
    Tool("load_skill", "Load a skill's full instructions before doing a task it covers.",
         S({"name": {"type": "string"}}, ["name"]), load_skill, "skills", label="Load skill",
         summary=lambda a: f"Load skill {a.get('name')}"),
    Tool("read_skill_file", "Read a file that belongs to a loaded skill.",
         S({"name": {"type": "string"}, "path": {"type": "string"}}, ["name", "path"]), read_skill_file, "skills",
         label="Read skill file", summary=lambda a: f"Read {a.get('path')} from skill {a.get('name')}"),
    Tool("save_skill", "Create or update a skill (reusable instructions) for the user.",
         S({"name": {"type": "string", "description": "lowercase-with-dashes"},
            "description": {"type": "string", "description": "When to use it, one sentence"},
            "instructions": {"type": "string", "description": "Markdown instructions"}},
           ["name", "description", "instructions"]),
         save_skill, "skills", changes=True, label="Save skill", summary=lambda a: f"Save skill '{a.get('name')}'"),
    Tool("create_schedule", "Create a scheduled task that runs a prompt automatically. `when` examples: "
         "'every day at 08:30', 'weekdays at 9:00', 'every 3 hours', 'every monday at 10:00', or a cron expression.",
         S({"name": {"type": "string"}, "prompt": {"type": "string"}, "when": {"type": "string"},
            "harness": {"type": "string"}, "model": {"type": "string"}}, ["name", "prompt", "when"]),
         create_schedule, "automation", changes=True, label="Create scheduled task",
         summary=lambda a: f"Schedule '{a.get('name')}' {a.get('when')}: {a.get('prompt', '')[:160]}"),
    Tool("create_trigger_task", "Create a task that starts by itself when something happens (not at a time: that is "
         "create_schedule). prompt: what to do each time; the run is given what happened.",
         S({"name": {"type": "string"}, "prompt": {"type": "string"}, **_trigger_fields(),
            "harness": {"type": "string"}, "model": {"type": "string"}}, ["name", "prompt", "on"]),
         create_trigger_task, "automation", changes=True, label="Create trigger task",
         summary=lambda a: f"Start '{a.get('name')}' on {a.get('on')} {a.get('target') or ''}: {a.get('prompt', '')[:160]}"),
    Tool("list_schedules", "List scheduled and trigger tasks.", S({}, []), list_schedules, "automation",
         label="List scheduled tasks", summary=lambda a: "List scheduled tasks"),
    Tool("save_harness", "Create a new harness (a reusable way of working: instructions, tools and step limit).",
         S({"name": {"type": "string"}, "description": {"type": "string"},
            "mode": {"enum": ["chat", "agent", "planner"]}, "instructions": {"type": "string"},
            "tools": {"type": "array", "items": {"enum": ["files", "web", "python", "memory", "skills", "automation",
                                                          "vision", "agents"]}},
            "max_steps": {"type": "integer"},
            "skills": {"type": "array", "items": {"type": "string"},
                       "description": "names of skills it always works by (loaded from the start)"}},
           ["name", "description", "mode", "instructions"]),
         save_harness, "automation", changes=True, label="Save harness",
         summary=lambda a: f"Save harness '{a.get('name')}' ({a.get('mode')})"),
]
