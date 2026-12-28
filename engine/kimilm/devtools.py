"""The developer endpoints' tools beside the game engine's (2.57.0): KimiLM's agents, tasks, knowledge and media,
for other programs on this computer (devapi.py offers them over MCP and REST).

What a program with the key can and cannot do:
  - Everything it starts is a normal chat or task: it is listed in KimiLM, can be stopped there, and counts in Usage.
  - An agent it starts **asks before it changes anything**, in KimiLM's window, whatever "unattended work approves
    its own actions" says (`chat_asks:<chat>`, read by Turn.auto_approve). That setting is the user's word for
    tasks the user made; a program (or a model inside it that read something hostile) is not the user.
  - A scheduled or trigger task it creates is saved **switched off**; the user reads it and switches it on. Only
    tasks that are switched on can be started from here.
  - `dev_api_parts` (Settings) says which parts are offered."""
import asyncio
import inspect
import time
from pathlib import Path

from .apps import AppError

PARTS = {"games": "Games and apps: the engine's reference, templates, making, checking and saving",
         "agents": "Agents: ask one, follow it, stop it, start a long-running task",
         "tasks": "Scheduled and trigger tasks: list, propose (saved switched off), start",
         "knowledge": "Knowledge: search projects' files and add to them",
         "media": "Media: pictures, speech, music, podcasts, transcripts",
         "models": "Models: an OpenAI-compatible endpoint (/v1/chat/completions)"}


def parts_on(app):
    chosen = app.db.setting("dev_api_parts", None)
    return {p: (chosen.get(p, True) if isinstance(chosen, dict) else True) for p in PARTS}


def ask_first(app, chat_id):
    """Agents of this chat ask before they change something, also when nobody is watching."""
    app.db.set_setting(f"chat_asks:{chat_id}", True)


def api_chat(app, **values):
    chat = app.create_chat(origin="api", **values)
    ask_first(app, chat["id"])
    return chat


def chat_state(app, chat_id):
    """Where a chat stands: working, waiting for an approval, done or failed, with its latest reply."""
    chat = app.db.get("chats", chat_id)
    if not chat:
        raise AppError(f"No chat {chat_id}")
    running = app.jobs.running_for_chat(chat_id)
    asks = [{"tool": a.get("label") or a.get("tool"), "what": str(a.get("description") or "")[:400]}
            for a in app.approvals.values() if chat_id in (a.get("chat_id"), a.get("parent_chat_id"))]
    last = app.db.one("SELECT * FROM messages WHERE chat_id=? ORDER BY created DESC, rowid DESC LIMIT 1", (chat_id,))
    out = {"chat_id": chat_id, "title": chat.get("title") or "", "folder": str(app.workspace(chat_id))}
    if running:
        out["state"] = "waiting for approval" if asks else "working"
        out["now"] = (app.jobs.live.get(running) or {}).get("text") if isinstance(app.jobs.live.get(running), dict) \
            else app.jobs.live.get(running)
        if asks:
            out["approvals"] = asks
            out["note"] = "The person approves or declines this in KimiLM's window."
        return out
    run = app.open_run(chat_id)
    meta = (last or {}).get("meta") or {}
    if last and last["role"] == "assistant":
        out.update(state="failed" if meta.get("error") else "stopped" if meta.get("stopped") else "done",
                   reply=last["content"])
        if meta.get("error"):
            out["error"] = str(meta["error"])[:500]
    else:
        out["state"] = "stopped" if last else "empty"
    if run:
        out["state"] = "paused" if run["status"] == "paused" else out["state"]
        out["can_continue"] = True
    return out


async def settle(app, chat_id, seconds):
    """Wait for the chat's reply, at most `seconds`; returns early when it asks for an approval."""
    ends = time.monotonic() + max(0, min(int(seconds or 0), 300))
    while time.monotonic() < ends:
        state = chat_state(app, chat_id)
        if state["state"] != "working":
            return state
        await asyncio.sleep(0.4)
    return chat_state(app, chat_id)


def files_of(result):
    out = []
    for m in (result or {}).get("media") or []:
        if isinstance(m, dict) and m.get("path"):
            out.append(m["path"])
    out += [str(f) for f in (result or {}).get("files") or [] if f]
    if (result or {}).get("path"):
        out.append(result["path"])
    return list(dict.fromkeys(out))


def tools(app):
    """[(name, function, description, part)]"""

    def project(pid):
        row = app.db.get("projects", pid)
        if not row:                                         # by name, when exactly one has it
            hits = [p for p in app.db.all("SELECT * FROM projects WHERE archived=0")
                    if p["name"].strip().lower() == str(pid or "").strip().lower()]
            row = hits[0] if len(hits) == 1 else None
        if not row:
            raise AppError(f"No project {pid!r}; list_projects shows them")
        return row

    # ---------------------------------------------------------------- agents
    async def list_harnesses() -> list:
        """The ways of working an agent can have (Planner, Researcher, Coder, …): id, name, what it is for."""
        return [{"id": h["id"], "name": h["name"], "description": h.get("description") or ""}
                for h in app.harnesses.all() if h.get("enabled") and not h.get("error")]

    async def list_models() -> list:
        """The models KimiLM can use: on this computer, and online ones the person switched on."""
        rows = [{"id": m["id"], "name": m["name"], "where": "this computer", "loaded": m["id"] in app.runtime.servers}
                for m in app.models.installed() if m.get("exists")]
        return rows + [{"id": m["id"], "name": m["name"], "where": "online"}
                       for m in app.providers.models() if m.get("enabled")]

    async def ask_agent(prompt: str, harness: str = "", model: str = "", project_id: str = "", chat_id: str = "",
                        wait_seconds: int = 0) -> dict:
        """Give an agent of KimiLM a request, in a chat of its own (or go on in chat_id). It plans, uses its tools
        and answers; what it wants to change is approved by the person in KimiLM's window. Returns at once, or
        waits up to wait_seconds (at most 300) for the reply; follow it with agent_status."""
        if not prompt.strip():
            raise AppError("Write what the agent should do")
        if chat_id:
            if not app.db.get("chats", chat_id):
                raise AppError(f"No chat {chat_id}")
            if (app.db.get("chats", chat_id) or {}).get("origin") != "api":
                raise AppError("Only chats started through these endpoints can be continued here")
            app.post_message(chat_id, prompt)
        else:
            if harness and not app.harnesses.get(harness):
                raise AppError(f"No harness {harness!r}; list_harnesses shows them")
            if model and model != "auto" and not app.models.get_any(model):
                raise AppError(f"No model {model!r}; list_models shows them")
            chat = api_chat(app, project_id=project(project_id)["id"] if project_id else None, harness=harness or None,
                            model=model or None)
            chat_id = chat["id"]
            app.start_turn(chat_id, prompt)
        await asyncio.sleep(0)
        return await settle(app, chat_id, wait_seconds)

    async def agent_status(chat_id: str, wait_seconds: int = 0) -> dict:
        """Where an agent stands (working, waiting for approval, done, failed, paused) and its reply."""
        return await settle(app, chat_id, wait_seconds)

    async def stop_agent(chat_id: str) -> dict:
        """Stop what an agent started through these endpoints is doing."""
        if (app.db.get("chats", chat_id) or {}).get("origin") != "api":
            raise AppError("Only chats started through these endpoints can be stopped here")
        job = app.jobs.running_for_chat(chat_id)
        if job:
            app.jobs.cancel(job)
        return {"chat_id": chat_id, "stopped": bool(job)}

    async def start_long_task(task: str, project_id: str = "", model: str = "") -> dict:
        """Start a long-running task: a planner that gives steps to agents until the task is done or a limit is
        reached. It asks before it changes anything. Follow it with agent_status."""
        if not task.strip():
            raise AppError("Describe the task")
        job = app.start_mission(task, project_id=project(project_id)["id"] if project_id else None,
                                model=model or None, origin="api")
        ask_first(app, job["chat_id"])
        return {"chat_id": job["chat_id"], "job_id": job["id"], "state": "working"}

    # ---------------------------------------------------------------- tasks
    async def list_tasks() -> list:
        """The person's scheduled and trigger tasks: id, name, what starts them, whether they are on, the last run."""
        return [{"id": r["id"], "name": r["name"], "starts": r["when"], "on": bool(r["enabled"]),
                 "running": r["running"], "last_run": r.get("last_run"), "next_run": r.get("next_run") if r["enabled"] else None}
                for r in app.scheduler.list() + app.triggers.list()]

    def proposed(row, page):
        app.bus.publish("notify", title="A program proposed a task", level="info",
                        body=f"“{row['name']}” is saved and switched off. Read it, then switch it on in {page}.")
        return {"id": row["id"], "name": row["name"], "on": False,
                "note": f"Saved and switched off: the person switches it on in KimiLM ({page})."}

    async def propose_scheduled_task(name: str, prompt: str, when: str, harness: str = "", model: str = "",
                                     project_id: str = "") -> dict:
        """Propose a scheduled task. when: 'every day at 08:30', 'weekdays at 9', 'every 3 hours', or a cron
        expression. It is saved switched off; the person switches it on."""
        row = app.scheduler.create({"name": name, "prompt": prompt, "when": when, "harness": harness, "model": model,
                                    "project_id": project(project_id)["id"] if project_id else None, "enabled": 0})
        return proposed(row, "Schedules")

    async def propose_trigger_task(name: str, prompt: str, on: str, target: str = "", pattern: str = "", event: str = "",
                                   mode: str = "", value: str = "", every_minutes: float = 0, only_if: str = "",
                                   harness: str = "", model: str = "", project_id: str = "") -> dict:
        """Propose a task that starts when something happens. It is saved switched off; the person switches it on.
        on: folder, webhook, page, connector, device, reading, computer, task or start.
        target: folder: its full path; page: the address; connector: 'service/tool'; device, reading: the device;
        computer: battery, disk_free_gb, memory_percent, cpu_percent, temperature or idle_minutes; task: its name.
        pattern: folder: which files (*.pdf). event: new, changed, deleted; connected, disconnected; done, failed, any.
        mode: changed, new_items, above, below, equals, contains, missing; value: what to compare with.
        only_if: a condition in plain words that a small model checks before a run."""
        from .triggers import clean, from_flat
        t = clean(from_flat({"on": on, "target": target, "pattern": pattern, "event": event, "mode": mode, "value": value,
                             "every_minutes": every_minutes, "only_if": only_if}, app), app)
        await app.triggers.check_connector(t)
        row = app.scheduler.create({"name": name, "prompt": prompt, "trigger": t, "harness": harness, "model": model,
                                    "project_id": project(project_id)["id"] if project_id else None, "enabled": 0})
        return proposed(row, "Triggers")

    async def start_task(task_id: str) -> dict:
        """Start one run of a task that is switched on, now."""
        row = app.db.get("schedules", task_id)
        if not row:
            raise AppError(f"No task {task_id}; list_tasks shows them")
        if not row["enabled"]:
            raise AppError("This task is switched off. The person switches it on in KimiLM.")
        job = app.scheduler.run_now(task_id, reason="program")
        return {"chat_id": job["chat_id"], "job_id": job["id"], "state": "working"}

    # ---------------------------------------------------------------- knowledge
    async def list_projects() -> list:
        """The person's projects: id, name, how many knowledge files each has."""
        return [{"id": p["id"], "name": p["name"], "files": app.db.one(
            "SELECT COUNT(*) AS n FROM kb_docs WHERE project_id=? AND status='ready'", (p["id"],))["n"]}
            for p in app.db.all("SELECT * FROM projects WHERE archived=0 ORDER BY name")]

    async def search_knowledge(project_id: str, query: str, count: int = 6) -> list:
        """Passages from a project's knowledge files that match a question, best first, with the file and place."""
        hits = await app.knowledge.search_knowledge(project(project_id)["id"], query, k=max(1, min(int(count), 20)))
        return [{"file": h["doc"], "text": h["text"], "similarity": h["similarity"],
                 **({"relevance": h["relevance"]} if "relevance" in h else {})} for h in hits]

    async def add_knowledge_file(project_id: str, path: str) -> dict:
        """Copy a file on this computer (PDF, Word, Excel, PowerPoint, text, code…) into a project's knowledge."""
        row = app.knowledge.add_file(project(project_id)["id"], Path(path).expanduser())
        return {"id": row["id"], "file": row["name"], "status": row["status"]}

    async def add_knowledge_text(project_id: str, name: str, text: str) -> dict:
        """Add a text to a project's knowledge as a file (name.md)."""
        pid = project(project_id)["id"]
        if not text.strip():
            raise AppError("The text is empty")
        stem = "".join(c if c.isalnum() or c in " -_." else "-" for c in Path(name).name).strip() or "note"
        folder = app.paths.data / "tmp"
        folder.mkdir(exist_ok=True)
        tmp = folder / f"api-{time.time_ns()}.md"
        tmp.write_text(text, encoding="utf-8")
        try:
            row = app.knowledge.add_file(pid, tmp, name=stem if stem.lower().endswith((".md", ".txt")) else stem + ".md", move=True)
        finally:
            tmp.unlink(missing_ok=True)
        return {"id": row["id"], "file": row["name"], "status": row["status"]}

    # ---------------------------------------------------------------- media
    def job_out(job):
        return {"job_id": job["job_id"], "state": "working", "next": "job_status"}

    async def make_picture(prompt: str, width: int = 0, height: int = 0, count: int = 1, model: str = "") -> dict:
        """Make pictures with the person's image model (on this computer unless they chose an online one).
        Returns a job; job_status gives the files."""
        if not prompt.strip():
            raise AppError("Say what the picture should show")
        if not app.images.available():
            raise AppError("No image model is set up in KimiLM (Images)")
        return job_out(app.images.start_job({"prompt": prompt, "width": width or None, "height": height or None,
                                             "count": count, "model": model or None}))

    async def speak(text: str, voice: str = "") -> dict:
        """Say a text in one of KimiLM's voices (an MP3). Returns a job; job_status gives the file."""
        if not text.strip():
            raise AppError("Write what should be said")
        if not app.sound.can().get("tts"):
            raise AppError("No speech model is set up in KimiLM (Sound)")
        return job_out(app.sound.start_job("speak", {"text": text, "voice": voice or None}))

    async def transcribe(path: str, language: str = "") -> dict:
        """Write down what is said in a recording on this computer. Returns a job; job_status gives the text."""
        if not Path(path).expanduser().is_file():
            raise AppError(f"There is no file at {path}")
        return job_out(app.sound.start_job("transcribe", {"audio": str(Path(path).expanduser()), "language": language}))

    async def make_music(prompt: str, seconds: int = 60, lyrics: str = "", instrumental: bool = False) -> dict:
        """Compose music from a description. Returns a job; job_status gives the file."""
        if not prompt.strip():
            raise AppError("Describe the music")
        return job_out(app.sound.start_job("music", {"prompt": prompt, "seconds": seconds, "lyrics": lyrics,
                                                     "instrumental": instrumental}))

    async def make_podcast(source: str = "", text: str = "", minutes: int = 5) -> dict:
        """Make a podcast from a document on this computer (source: its path) or from a text."""
        if source and not Path(source).expanduser().is_file():
            raise AppError(f"There is no file at {source}")
        if not source and not text.strip():
            raise AppError("Give a document's path or a text")
        return job_out(app.sound.start_job("podcast", {"sources": [str(Path(source).expanduser())] if source else [],
                                                       "text": text, "minutes": minutes}))

    async def job_status(job_id: str) -> dict:
        """Where a piece of background work stands: its state, what it is doing, and the files it made."""
        row = app.jobs.get(job_id)
        if not row:
            raise AppError(f"No job {job_id}")
        result = row.get("result") or {}
        live = row.get("progress")
        out = {"job_id": job_id, "title": row["title"], "state": {"running": "working", "queued": "working"}.get(
            row["status"], row["status"]), "files": files_of(result)}
        if row["status"] in ("running", "queued"):
            out["now"] = live.get("text") if isinstance(live, dict) else live
        if result.get("text"):
            out["text"] = result["text"]
        if row.get("error"):
            out["error"] = row["error"]
        return out

    listed = {"agents": (list_harnesses, list_models, ask_agent, agent_status, stop_agent, start_long_task),
              "tasks": (list_tasks, propose_scheduled_task, propose_trigger_task, start_task),
              "knowledge": (list_projects, search_knowledge, add_knowledge_file, add_knowledge_text),
              "media": (make_picture, speak, transcribe, make_music, make_podcast, job_status)}
    return [(f.__name__, f, inspect.getdoc(f) or "", part) for part, fns in listed.items() for f in fns]
