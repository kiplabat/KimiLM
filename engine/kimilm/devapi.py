"""KimiLM's developer endpoints (2.41.0): what KimiLM can do, offered to other programs.

Every tool here is offered twice, from one definition:
  MCP    Streamable HTTP at http://127.0.0.1:<port>/mcp: Claude Code, VS Code, Cursor, another KimiLM, KimiOS or
         any MCP client can call it.
  REST   POST http://127.0.0.1:<port>/v1/<tool> with a JSON body of the same arguments; GET /v1 lists the tools
         with their argument schemas.
Both listen on this computer only (127.0.0.1) on a fixed port (setting `dev_api_port`, 47821 by default), and need
the developer key (`Authorization: Bearer <key>`), shown in Settings and kept in the credential store. The
setting `dev_api` (on by default) turns them off.

The first tools were the game engine's: its reference, the templates, and making, checking, trying and saving
games (the same work the App builder does, for a model or an IDE outside KimiLM).

2.57.0: the rest of KimiLM joins them (devtools.py: agents, tasks, knowledge, media), and the same port speaks the
OpenAI API (openai_api.py: GET /v1/models, POST /v1/chat/completions), so that Open WebUI, an editor or a script can
use KimiLM's agents and the models on this computer. `dev_api_parts` says which parts are offered."""
from __future__ import annotations

import asyncio
import hmac
import inspect
import json
import os
import secrets

from fastapi import Request

from . import VERSION, devtools
from .apps import LIB, AppError, app_files, check_files

DEFAULT_PORT = 47821


def _tools(app):
    """The tools of the parts that are switched on: (name, async function, description)."""
    on = devtools.parts_on(app)
    games = _game_tools(app)
    return (games if on["games"] else [t for t in games if t[0] == "kimilm_info"]) + [
        (n, f, d) for n, f, d, part in devtools.tools(app) if on[part]]


def _game_tools(app):
    """The tools, as (name, async function, description). Arguments come from each function's signature."""
    apps = app.apps

    def draft(app_id):
        d = apps._dir(app_id) / "draft"
        if not d.exists():
            apps.reset_draft(app_id, fresh=not apps.manifest(app_id).get("current"))
        return d

    async def kimilm_info() -> dict:
        """KimiLM's version and the parts these endpoints offer."""
        return {"kimilm": VERSION, "engine": "kimi/game", "templates": [t["kind"] for t in apps.templates()],
                "tools": [n for n, _, _ in TOOLS_CACHE.get(id(app), [])]}

    async def game_engine_reference() -> str:
        """The kimi/game reference (about 2,500 tokens): read it before writing a game. Games import from "kimi/game"
        in a module script; KimiLM serves the engine and three.js to every app."""
        return (LIB / "kimi-game" / "REFERENCE.md").read_text(encoding="utf-8")

    async def list_game_templates() -> list:
        """The game templates: whole working games of each kind (50–90 lines) to start from."""
        return apps.templates()

    async def get_game_template(kind: str) -> str:
        """A template's index.html (a module script on kimi/game)."""
        f = LIB / "kimi-game" / "templates" / f"{''.join(c for c in kind.lower() if c.isalnum())}.html"
        if not f.is_file():
            raise AppError("No such template. There are: " + ", ".join(t["kind"] for t in apps.templates()))
        return f.read_text(encoding="utf-8")

    async def list_apps(kind: str = "") -> list:
        """The person's apps (kind "game" or "device", or all): id, name, kind, version in use."""
        return apps.list(kind or None)

    async def create_game(name: str, about: str = "", template: str = "", dims: str = "") -> dict:
        """Make a new game in KimiLM's Games, its draft started from a template (chosen from `about` when not
        given). Then read and write its files, check it, and save it. Returns the app and the template used."""
        m = apps.create(name, "game", about=about[:400], dims=dims or None, source="built")
        apps.reset_draft(m["id"], fresh=True)
        kind = template or apps.pick_template(f"{name} {about}", dims)
        apps.use_template(m["id"], kind)
        return {"app": apps.summary(apps.manifest(m["id"])), "template": kind, "files": app_files(draft(m["id"]))}

    async def list_app_files(app_id: str) -> list:
        """The files in an app's draft (what the next save will keep)."""
        return app_files(draft(app_id))

    async def read_app_file(app_id: str, path: str = "index.html") -> str:
        """A file from an app's draft."""
        d = draft(app_id).resolve()
        f = (d / path).resolve()
        if d not in f.parents or not f.is_file():
            raise AppError(f"No file {path} in the draft")
        return f.read_text(encoding="utf-8", errors="replace")

    async def write_app_file(app_id: str, path: str, content: str) -> dict:
        """Write (replace) a file in an app's draft. index.html is the page; other files load from beside it."""
        d = draft(app_id).resolve()
        f = (d / path).resolve()
        if d not in f.parents:
            raise AppError("Files stay inside the app's folder")
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(content, encoding="utf-8")
        return {"written": path, "bytes": len(content.encode())}

    async def check_app(app_id: str) -> dict:
        """Check an app's draft the way a save does (syntax of every script, things apps cannot use)."""
        m = apps.manifest(app_id)
        problems, warnings = check_files(draft(app_id), m["kind"])
        return {"ok": not problems, "problems": problems, "warnings": warnings}

    async def save_app(app_id: str, notes: str = "") -> dict:
        """Save the draft as the app's next version (it becomes the one in use), then try it for a few seconds in
        a hidden browser. Returns the version and what the preview saw (including the engine's report)."""
        got = apps.save_version(app_id, notes=notes, by="developer endpoint")
        try:
            tried = await apps.preview(app_id, got["version"])
        except Exception as exc:                   # noqa: BLE001 — the save stands
            tried = {"skipped": str(exc)[:200]}
        return {"version": got["version"], "warnings": got.get("warnings") or [], "preview": tried,
                "preview_text": apps.preview_text(tried)}

    async def preview_app(app_id: str, version: int = 0) -> dict:
        """Try a saved version for a few seconds (keys pressed, a click) and say what happened."""
        tried = await apps.preview(app_id, version or None)
        return {"preview": tried, "preview_text": apps.preview_text(tried)}

    async def build_game_with_kimilm(prompt: str, name: str = "", dims: str = "") -> dict:
        """Have KimiLM's own App builder (the person's local or chosen model) make a game from a description, in a
        chat of its own. Returns at once; follow it with app_status."""
        got = apps.build(prompt=prompt, name=name, kind="game", dims=dims or None)
        return {"app": got["app"], "chat_id": got["chat_id"], "job_id": got["job_id"]}

    async def app_status(app_id: str) -> dict:
        """An app now: its versions, the one in use, whether it is being built, and the last preview."""
        m = apps.manifest(app_id)
        cur = next((v for v in m.get("versions") or [] if v["n"] == m.get("current")), None)
        return {"app": apps.summary(m), "building": bool(m.get("building")),
                "versions": [v["n"] for v in m.get("versions") or []], "preview": (cur or {}).get("preview")}

    return [(f.__name__, f, inspect.getdoc(f) or "") for f in (
        kimilm_info, game_engine_reference, list_game_templates, get_game_template, list_apps, create_game,
        list_app_files, read_app_file, write_app_file, check_app, save_app, preview_app, build_game_with_kimilm,
        app_status)]


TOOLS_CACHE: dict = {}


def schema_of(fn):
    """A JSON schema for a tool's arguments, from its signature (str, int, bool; defaults make them optional)."""
    props, req = {}, []
    for p in inspect.signature(fn).parameters.values():
        t = {int: "integer", bool: "boolean", float: "number"}.get(p.annotation if not isinstance(p.annotation, str)
                                                                   else {"int": int, "bool": bool, "float": float}.get(p.annotation, str), "string")
        props[p.name] = {"type": t}
        if p.default is inspect.Parameter.empty:
            req.append(p.name)
    return {"type": "object", "properties": props, "required": req}


class DevAPI:
    """The developer endpoints: MCP and REST on one port, from one list of tools."""

    def __init__(self, app):
        self.app = app
        self.server = None
        self.task = None
        self.error = ""
        self.port = None

    @property
    def enabled(self):
        if os.environ.get("KIMILM_DEV_API") == "0":          # tests and embedded runs
            return False
        return self.app.db.setting("dev_api", True) is not False

    def wanted_port(self):
        return int(os.environ.get("KIMILM_DEV_API_PORT") or self.app.db.setting("dev_api_port", DEFAULT_PORT) or DEFAULT_PORT)

    def key(self, renew=False):
        k = None if renew else self.app.secrets.get("dev_api_key")
        if not k:
            k = "kimilm_" + secrets.token_urlsafe(24)
            self.app.secrets.set("dev_api_key", k)
        return k

    def info(self):
        port = self.port or self.wanted_port()
        url = f"http://127.0.0.1:{port}"
        key = self.key()
        return {"enabled": self.enabled, "running": bool(self.server and self.server.started), "error": self.error,
                "port": port, "mcp_url": url + "/mcp", "rest_url": url + "/v1", "key": key,
                "tools": [n for n, _, _ in _tools(self.app)], "parts": devtools.parts_on(self.app),
                "part_names": devtools.PARTS, "openai_url": url + "/v1",
                "mcp_config": {"mcpServers": {"kimilm": {"type": "http", "url": url + "/mcp",
                                                         "headers": {"Authorization": f"Bearer {key}"}}}}}

    def asgi(self):
        """The ASGI app: /mcp (MCP, Streamable HTTP) and /v1 (REST), behind the key and this computer only."""
        from fastapi import FastAPI
        from fastapi.responses import JSONResponse
        from fastmcp import FastMCP

        tools = _tools(self.app)
        TOOLS_CACHE[id(self.app)] = tools
        mcp = FastMCP("KimiLM", instructions="KimiLM on this computer: its agents (ask_agent, then agent_status), the person's "
                      "tasks, their projects' knowledge files (list_projects, search_knowledge), and media. What an "
                      "agent wants to change is approved by the person in KimiLM's window. Make games with the kimi/game engine: read "
                      "game_engine_reference, start from a template with create_game, write files, check_app, then "
                      "save_app (it tries the game and returns the engine's report).", version=VERSION)
        for name, fn, doc in tools:
            mcp.tool(fn, name=name, description=doc)
        inner = mcp.http_app(path="/mcp")
        api = FastAPI(lifespan=inner.lifespan, docs_url=None, redoc_url=None, openapi_url=None)
        key = self.key

        @api.middleware("http")
        async def guard(request: Request, call_next):
            host = (request.headers.get("host") or "").split(":")[0]
            # (host.docker.internal: how a container on Docker Desktop, such as Open WebUI's, reaches this computer)
            # (/hooks/ may come through the user's own tunnel, under another name: only its secret counts there)
            if host not in ("127.0.0.1", "localhost", "testserver", "host.docker.internal") and \
                    not request.url.path.startswith("/hooks/"):
                return JSONResponse({"error": "forbidden host"}, 403)
            if request.url.path.startswith("/hooks/"):          # a trigger task's address: it has a secret of its own
                return await call_next(request)
            supplied = request.headers.get("authorization", "").removeprefix("Bearer ").strip()
            if not hmac.compare_digest(supplied, key()):
                return JSONResponse({"error": "unauthorised: send Authorization: Bearer <KimiLM developer key>"}, 401)
            return await call_next(request)

        async def hook(request: Request, sid: str, given: str = ""):
            """2.58.0: a call that starts a trigger task (triggers.Triggers.receive)."""
            from .triggers import HOOK_BYTES
            raw = b""
            async for chunk in request.stream():
                raw += chunk
                if len(raw) > HOOK_BYTES:
                    return JSONResponse({"error": "larger than 1 MB"}, 413)
            status, out = self.app.triggers.receive(sid, request.headers, raw, given or request.query_params.get("key", ""))
            return JSONResponse(out, status)
        api.add_api_route("/hooks/{sid}", hook, methods=["POST"])
        api.add_api_route("/hooks/{sid}/{given}", hook, methods=["POST"])

        @api.get("/v1")
        async def listing():
            return {"kimilm": VERSION, "tools": [{"name": n, "description": d, "arguments": schema_of(f)} for n, f, d in tools]}

        if devtools.parts_on(self.app)["models"]:
            from .openai_api import OpenAI
            openai = OpenAI(self.app)

            @api.get("/v1/models")
            async def openai_models():
                return openai.models()

            @api.post("/v1/chat/completions")
            async def openai_chat(request: Request):
                return await openai.answer(request)

        for name, fn, _doc in tools:
            async def route(request: Request, fn=fn):
                try:
                    args = await request.json() if (await request.body()) else {}
                except json.JSONDecodeError:
                    return JSONResponse({"error": "the body must be JSON"}, 400)
                try:
                    return {"result": await fn(**(args or {}))}
                except (AppError, ValueError, KeyError, TypeError, RuntimeError) as exc:
                    return JSONResponse({"error": str(exc)}, 400)
            api.add_api_route(f"/v1/{name}", route, methods=["POST"])
        api.mount("/", inner)
        return api

    async def start(self):
        if not self.enabled or self.task:
            return
        import uvicorn
        self.port = self.wanted_port()
        try:
            config = uvicorn.Config(self.asgi(), host="127.0.0.1", port=self.port, log_level="warning", lifespan="on")
            self.server = uvicorn.Server(config)
            self.server.install_signal_handlers = lambda: None   # the main server owns the signals
        except Exception as exc:                                 # noqa: BLE001 — never stop KimiLM over this
            self.error = str(exc)
            return

        async def serve():
            try:
                await self.server.serve()
                if not self.server.started:
                    self.error = f"port {self.port} is taken: choose another in Settings"
            except (OSError, SystemExit) as exc:
                self.error = f"port {self.port}: {exc}"
            except Exception as exc:                             # noqa: BLE001
                self.error = str(exc)
        self.error = ""
        self.task = asyncio.ensure_future(serve())

    async def stop(self):
        if self.server:
            self.server.should_exit = True
        if self.task:
            try:
                await asyncio.wait_for(self.task, 5)
            except (asyncio.TimeoutError, Exception):            # noqa: BLE001
                self.task.cancel()
        self.task = self.server = None

    async def restart(self):
        await self.stop()
        await self.start()
