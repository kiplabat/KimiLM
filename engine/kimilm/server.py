"""Local HTTP API for the desktop window. Listens on 127.0.0.1 only and requires the per-launch token the app
generates (header `Authorization: Bearer …`, or `?token=` for event streams and file links)."""
import asyncio
import hmac
import json
import mimetypes
import os
import re
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, File, Request, UploadFile, WebSocket
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse

from . import VERSION
from .app_state import App
from .db import new_id, now
from .events import sse
from .hardware import snapshot
from .paths import drive_absent
from .runtime import RuntimeError_

TOKEN = os.environ.get("KIMILM_TOKEN", "")


def media_job_action(window, job_id, action):
    """Pause, resume, continue or forget a request of the Images or the Video window."""
    try:
        if action == "pause":
            return window.work.pause(job_id)
        if action == "resume":
            return window.work.resume(job_id)
        if action == "continue":
            return window.continue_job(job_id)
        if action == "forget":
            window.work.forget(job_id)
            return {"ok": True}
    except KeyError:
        raise KeyError(f"There is no such request any more: {job_id}") from None
    raise ValueError("action must be pause, resume, continue or forget")


def create_app(data_dir=None, resources_dir=None, token=None):
    token = token or TOKEN
    state = {}

    @asynccontextmanager
    async def lifespan(_):
        app_ = App(data_dir, resources_dir)
        state["app"] = app_
        await app_.start()
        yield
        await app_.stop()

    api = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    A = lambda: state["app"]  # noqa: E731

    @api.middleware("http")
    async def guard(request: Request, call_next):
        host = (request.headers.get("host") or "").split(":")[0]
        if host not in ("127.0.0.1", "localhost", "testserver"):
            return JSONResponse({"error": "forbidden host"}, 403)
        path = request.url.path
        if path.startswith("/api/bridge/"):        # code run by run_python: its own token, checked by the route
            return await call_next(request)
        if path.startswith("/api/") and path != "/api/health":
            supplied = request.headers.get("authorization", "").removeprefix("Bearer ").strip() or \
                request.query_params.get("token", "")
            if not token or not hmac.compare_digest(supplied, token):
                return JSONResponse({"error": "unauthorised"}, 401)
        return await call_next(request)

    @api.exception_handler(ValueError)
    async def bad(_, exc):
        return JSONResponse({"error": str(exc)}, 400)

    @api.exception_handler(KeyError)
    async def missing(_, exc):
        return JSONResponse({"error": f"Not found: {exc}"}, 404)

    @api.exception_handler(RuntimeError_)
    async def conflict(_, exc):
        return JSONResponse({"error": str(exc)}, 409)

    @api.exception_handler(RuntimeError)
    async def runtime_error(_, exc):
        return JSONResponse({"error": str(exc)}, 409)

    async def body(request):
        try:
            return await request.json()
        except Exception:
            return {}

    # ------------------------------------------------------------------ general
    @api.get("/api/health")
    async def health():
        return {"ok": True, "version": VERSION}

    @api.get("/api/bootstrap")
    async def bootstrap():
        a = A()
        settings = {r["key"]: r["value"] for r in a.db.all("SELECT * FROM settings")
                    if not r["key"].startswith(("chat_allow:", "chat_auto_approve:", "connector_approval:",
                                                "chat_online:", "cloud_price_list", "cloud_budget_warned",
                                                "chat_policy:", "chat_mission:", "chat_asks:", "chat_app:"))}
        return {"version": VERSION, "settings": settings, "data_dir": str(a.paths.data),
                "models_dir": str(a.paths.models_dir({"models_dir": a.db.setting("models_dir")})),
                "models_dir_missing": a.paths.models_missing,       # 2.56.0: its drive is not there
                "secrets_backend": a.secrets.backend, "secrets_secure": a.secrets.secure,
                "models": a.models.installed(), "default_model": a.models.default_model(),
                "cloud_models": a.providers.models(),
                "online": {"spent": round(a.providers.spent(), 4), "budget": a.providers.budget(),
                           "privacy": a.db.setting("cloud_privacy", "ask"),
                           "ready": any(p["ready"] for p in a.providers.list())},
                "runtime": {"installed": list(a.runtime.backends()), "status": a.runtime.status, "tag": a.runtime.tag,
                            "loaded": a.loaded_with_holders()},
                "harnesses": [{k: h.get(k) for k in ("id", "name", "description", "type", "mode", "enabled", "source", "error")}
                              for h in a.harnesses.all()],
                "has_hf_token": a.secrets.has("hf_token")}

    @api.get("/api/settings")
    async def get_settings():
        a = A()
        from . import confine
        # code_confinement (2.48.0, read only): the kernel's Landlock version, 0 where code cannot be confined
        return {**{r["key"]: r["value"] for r in a.db.all("SELECT * FROM settings")},
                "code_confinement": confine.available(), "code_confinement_kind": confine.kind()}

    @api.put("/api/settings")
    async def put_settings(request: Request):
        a = A()
        data = await body(request)
        for key, value in data.items():
            if key == "hf_token":
                a.secrets.set("hf_token", value)
                continue
            if key in ("code_confinement", "code_confinement_kind", "phones"):          # read only: what this computer can do, not a setting
                continue
            if key == "models_dir" and value:
                if drive_absent(value):
                    raise ValueError(f"The drive of {value} is not mounted. Open it in your file manager first.")
                try:
                    Path(value).mkdir(parents=True, exist_ok=True)
                except OSError as exc:
                    raise ValueError(f"That folder cannot be used: {exc.strerror or exc}") from exc
            a.db.set_setting(key, value)
            if key == "telemetry_enabled":
                await asyncio.to_thread(a.telemetry.set_enabled, bool(value))
        a.bus.publish("settings_changed")
        return {"ok": True}

    @api.get("/api/hardware")
    async def hardware():
        """The computer, with each graphics card's usable memory as the GPU runtimes see it (integrated graphics
        report only a small reserved amount to Windows but can use up to half of the computer's memory)."""
        a = A()
        snap = await asyncio.to_thread(snapshot)
        devices = await asyncio.to_thread(lambda: {b: a.runtime.list_devices(b) for b in a.runtime.backends()
                                                   if b not in ("cpu", "custom")})
        snap["gpu_backends"] = await asyncio.to_thread(a.runtime.gpu_backends)
        for g in snap["gpus"]:
            key = g["name"].lower().replace("(r)", "").replace("(tm)", "")
            seen = [(b, d) for b, ds in devices.items() for d in ds
                    if d.get("name") and key[:18] in d["name"].lower().replace("(r)", "").replace("(tm)", "")]
            g["runtimes"] = sorted({b for b, _ in seen})
            if seen:
                g["usable_mb"] = max(d["total_mb"] for _, d in seen)
            if g.get("integrated"):
                g["reserved_mb"] = g.get("vram_mb", 0)
                g["shared_mb"] = g.get("usable_mb") or snap["ram_mb"] // 2
        return snap

    @api.get("/api/events")
    async def events(request: Request, since: int = 0):
        last = request.headers.get("last-event-id")
        start = int(last) if last and last.isdigit() else since

        async def gen():
            async for event in A().bus.stream(start):
                if await request.is_disconnected():
                    break
                yield sse(event)
        return StreamingResponse(gen(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    # ------------------------------------------------------------------ Performance and Usage (2.27.0)
    @api.get("/api/telemetry")
    async def telemetry(seconds: int = 300):
        """The last `seconds` of samples (second by second up to an hour, then minute by minute), the marks
        (models loaded, tasks started) in that time, and the machine the samples describe."""
        return await asyncio.to_thread(A().telemetry.history, seconds)

    @api.get("/api/telemetry/stream")
    async def telemetry_stream(request: Request):
        async def gen():
            async for sample in A().telemetry.subscribe():
                if await request.is_disconnected():
                    break
                yield ": ping\n\n" if sample is None else f"data: {json.dumps(sample, default=str)}\n\n"
        return StreamingResponse(gen(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    @api.get("/api/telemetry/processes")
    async def telemetry_processes():
        return await asyncio.to_thread(A().telemetry.processes)

    @api.get("/api/telemetry/summary")
    async def telemetry_summary(seconds: int = 300):
        return await asyncio.to_thread(A().telemetry.summary, seconds)

    @api.get("/api/notifications")
    async def notifications():
        """2.29.0: the latest notifications (newest last), for the window's list."""
        return {"notifications": list(A().bus.notices)}

    # ------------------------------------------------------------------ devices and programs (2.29.0)
    @api.get("/api/devices")
    async def devices_list():
        a = A()
        found = await a.devices.look(fresh=True)
        from . import bench
        st = await asyncio.to_thread(bench.status_sync) if os.name != "nt" else {"kimios": False}
        st.pop("devices", None)
        return {"devices": [{**d, "actions": a.devices.actions(d), "trusted": a.devices.trusted(d)} for d in found],
                "watch": bool(a.db.setting("devices_watch", True)), "bench": st}

    @api.get("/api/devices/one")
    async def device_one(id: str):
        return await A().devices.describe(id)

    @api.post("/api/devices/control")
    async def device_control(request: Request):
        data = await body(request)
        a = A()
        folder = a.paths.data / "devices"
        folder.mkdir(parents=True, exist_ok=True)
        text = await a.devices.control(data.get("id"), data.get("action"), data.get("arguments") or {},
                                       workspace=folder)
        return {"result": text, "folder": str(folder)}

    # 2.33.0: a display in detail: the monitor's own settings (DDC/CI) and how the computer drives it
    @api.get("/api/devices/display")
    async def device_display(id: str):
        from . import display
        a = A()
        d = await a.devices.get(id)
        out = {"supported": display.supported(), "internal": bool(d.get("internal"))}
        if not out["supported"]:
            return out
        if not d.get("internal"):
            try:
                await a.devices.need("ddcutil")
                out["monitor"] = await display.monitor_state(a, d.get("port"))
            except Exception as exc:                                    # noqa: BLE001 — shown, not raised
                out["monitor"] = {"error": str(exc)}
        lay = await display.layout(a)
        me = display.find_screen(lay, d.get("port") or "") if lay["how"] else None
        out["layout"] = {"how": lay["how"], "note": lay.get("note"), "screen": me,
                         "others": [o["name"] for o in lay["outputs"] if me is None or o["name"] != me["name"]]}
        return out

    @api.post("/api/devices/display")
    async def device_display_set(request: Request):
        data = await body(request)
        a = A()
        if data.get("setting"):
            text = await a.devices.control(data.get("id"), "monitor_set",
                                           {"setting": data["setting"], "value": data.get("value")})
        else:
            text = await a.devices.control(data.get("id"), "screen_set", data.get("layout") or {})
        return {"result": text}

    @api.put("/api/devices/trust")
    async def device_trust(request: Request):
        data = await body(request)
        a = A()
        d = await a.devices.get(data.get("id"))
        a.db.set_setting(f"device_trust:{d.get('key') or d['id']}", bool(data.get("trusted")))
        return {"trusted": bool(data.get("trusted"))}

    # ------------------------------------------------------------------ KimiOS's bench (2.30.0)
    @api.get("/api/bench")
    async def bench_list():
        from . import bench
        return await asyncio.to_thread(bench.status_sync)   # 2.32.0: with the reason when it is missing

    @api.get("/api/bench/device")
    async def bench_device(id: str):
        from . import bench
        return await bench.envelope({"op": "device", "device": id})

    @api.get("/api/bench/history")
    async def bench_history(id: str, since: float = -1e12, limit: int = 2400):
        from . import bench
        try:
            return await bench.envelope({"op": "history", "device": id, "since": since, "limit": limit})
        except bench.BenchError as exc:
            if "no driver" in str(exc):
                return {"rows": [], "time": None, "no_driver": True}
            raise

    @api.post("/api/bench/event")
    async def bench_event(request: Request):
        from . import bench
        data = await body(request)
        return await bench.simulator({"device": data.get("id"), "event": data.get("event"),
                                      "args": data.get("args") or {}})

    @api.post("/api/bench/stop")
    async def bench_stop(request: Request):
        from . import bench
        data = await body(request)
        return await bench.envelope({"op": "controller_stop", "device": data.get("id")})

    # 2.34.0: a control panel's way to KimiOS's controllers: check a spec, and run it (the guard still applies)
    @api.post("/api/bench/controller")
    async def bench_controller(request: Request):
        from . import bench
        data = await body(request)
        spec = data.get("spec")
        checked = await bench.envelope({"op": "controller_check", "device": data.get("id"), "spec": spec})
        if not data.get("start") or not checked.get("valid"):
            return {"valid": bool(checked.get("valid")), "problems": checked.get("problems") or [], "started": False}
        got = await bench.envelope({"op": "controller_start", "device": data.get("id"), "spec": spec,
                                    "by": str(data.get("by") or "a control panel")[:80]})
        return {"valid": True, "problems": [], "started": True, "status": got.get("status")}

    # ------------------------------------------------------------------ apps: device panels and games (2.34.0)
    @api.get("/api/apps")
    async def apps_list(kind: str = "", device: str = ""):
        a = A()
        return {"apps": await asyncio.to_thread(a.apps.list, kind or None, device or None),
                "examples": a.apps.examples()}

    @api.post("/api/apps")
    async def apps_new(request: Request):
        """Build a new app ({prompt, kind, name, device_id, model, dims}) or add an example ({example, device_id})."""
        a = A()
        data = await body(request)
        device = None
        if data.get("device_id"):
            device = a.apps.device_ref(await a.devices.describe(data["device_id"]))
        if data.get("example"):
            return await asyncio.to_thread(a.apps.add_example, data["example"], device)
        return a.apps.build(prompt=data.get("prompt"), name=data.get("name") or "", kind=data.get("kind") or "game",
                            device=device, model=data.get("model") or None, dims=data.get("dims") or None,
                            project_id=data.get("project_id") or None)

    @api.post("/api/apps/import")
    async def apps_import(request: Request):
        a = A()
        ctype = request.headers.get("content-type", "")
        if ctype.startswith("multipart/"):
            form = await request.form()
            f = form.get("file")
            if f is None:
                raise ValueError("Choose an app file (.kimiapp)")
            data = await f.read()
            return await asyncio.to_thread(a.apps.import_bytes, data, f"the file {f.filename}")
        data = await body(request)
        return await a.apps.import_url(data.get("url"))

    # 2.35.0: kimios-registry: apps shared on purpose (reviewed by pull request), and installing them
    @api.get("/api/apps/registry")
    async def apps_registry():
        return {"apps": await A().apps.registry()}

    @api.post("/api/apps/registry/install")
    async def apps_registry_install(request: Request):
        data = await body(request)
        return await A().apps.install_from_registry(data.get("path"))

    @api.post("/api/apps/{app_id}/share")
    async def apps_share(app_id: str, request: Request):
        data = await body(request)
        return await asyncio.to_thread(A().apps.share, app_id, data.get("note") or "")

    @api.get("/api/apps/{app_id}")
    async def apps_get(app_id: str):
        return await asyncio.to_thread(A().apps.get, app_id)

    @api.put("/api/apps/{app_id}")
    async def apps_update(app_id: str, request: Request):
        a = A()
        data = await body(request)
        if data.get("device_id"):                       # bind an imported panel to one of this computer's devices
            a.apps.bind(app_id, a.apps.device_ref(await a.devices.describe(data["device_id"])))
        a.apps.update(app_id, data)
        return await asyncio.to_thread(a.apps.get, app_id)

    @api.delete("/api/apps/{app_id}")
    async def apps_delete(app_id: str):
        return await asyncio.to_thread(A().apps.delete, app_id)

    @api.post("/api/apps/{app_id}/build")
    async def apps_build(app_id: str, request: Request):
        """Rebuild with a prompt (a better model, a change): a new version; the old ones stay."""
        data = await body(request)
        return A().apps.build(app_id=app_id, prompt=data.get("prompt"), model=data.get("model") or None,
                              fresh=bool(data.get("fresh")))

    @api.post("/api/apps/{app_id}/versions/{n}")
    async def apps_use_version(app_id: str, n: int):
        A().apps.use_version(app_id, n)
        return await asyncio.to_thread(A().apps.get, app_id)

    @api.delete("/api/apps/{app_id}/versions/{n}")
    async def apps_delete_version(app_id: str, n: int):
        A().apps.delete_version(app_id, n)
        return await asyncio.to_thread(A().apps.get, app_id)

    @api.get("/api/apps/{app_id}/export")
    async def apps_export(app_id: str):
        path = await asyncio.to_thread(A().apps.export, app_id)
        return FileResponse(path, filename=path.name, media_type="application/zip")

    @api.get("/api/apps/{app_id}/storage")
    async def apps_storage(app_id: str):
        return {"storage": A().apps.storage(app_id)}

    @api.put("/api/apps/{app_id}/storage")
    async def apps_storage_set(app_id: str, request: Request):
        data = await body(request)
        return A().apps.storage_set(app_id, data.get("key"), data.get("value"))

    @api.post("/api/apps/{app_id}/ask")
    async def apps_ask(app_id: str, request: Request):
        data = await body(request)
        return await A().apps.ask(app_id, data.get("prompt"), data.get("schema"), data.get("max_tokens") or 400,
                                  once=bool(data.get("once")))

    @api.post("/api/apps/{app_id}/open")
    async def apps_open(app_id: str, request: Request):
        """2.68.0: an open app says what Kimi may do in it (kimi.agent.expose); closed: it offers nothing any more."""
        data = await body(request)
        return A().apps.closed(app_id) if data.get("closed") else A().apps.expose(app_id, data.get("about"), data.get("tools"))

    @api.post("/api/apps/{app_id}/answer")
    async def apps_answer(app_id: str, request: Request):
        return A().apps.answer(app_id, await body(request))

    @api.post("/api/apps/{app_id}/agent")
    async def apps_agent(app_id: str, request: Request):
        """2.68.0: Kimi works for the person in this open app, in a chat of its own; {stop: chat id} stops it."""
        a, data = A(), await body(request)
        if data.get("stop"):
            if a.db.setting(f"chat_app:{data['stop']}", None) != app_id:
                raise KeyError(data["stop"])
            jid = a.jobs.running_for_chat(data["stop"])
            return {"stopped": a.jobs.cancel(jid) if jid else False}
        return a.apps.agent(app_id, data.get("prompt"), data.get("chat"), once=bool(data.get("once")))

    @api.post("/api/chats/{chat_id}/app")
    async def chat_app(chat_id: str, request: Request):
        """2.69.0: the chat goes on in an app: {app: id} links them, {app, build: true} has what was talked about built there."""
        data = await body(request)
        return await A().apps.work_here(str(data.get("app") or ""), chat_id, (data.get("prompt") or "") if data.get("build") else None)

    @api.post("/api/gamemode")
    async def gamemode(request: Request):
        """2.41.0: a game was shown or hidden in the window (game mode, scope G4)."""
        data = await body(request)
        return await A().gamemode.game(data.get("app_id") or "", bool(data.get("shown")))

    @api.get("/api/gamemode")
    async def gamemode_status():
        return A().gamemode.status()

    @api.get("/api/devapi")
    async def devapi_info():
        """2.41.0: the developer endpoints (MCP and REST): address, key, tools and a config to paste."""
        return A().devapi.info()

    @api.put("/api/devapi")
    async def devapi_set(request: Request):
        data = await body(request)
        a = A()
        if "enabled" in data:
            a.db.set_setting("dev_api", bool(data["enabled"]))
        if data.get("port"):
            a.db.set_setting("dev_api_port", max(1024, min(65535, int(data["port"]))))
        if data.get("renew_key"):
            a.devapi.key(renew=True)
        if isinstance(data.get("parts"), dict):              # 2.57.0: which parts of KimiLM are offered
            from .devtools import PARTS
            a.db.set_setting("dev_api_parts", {p: bool(data["parts"].get(p, True)) for p in PARTS})
        await a.devapi.restart()
        return a.devapi.info()

    @api.get("/api/app-ads")
    async def app_ads():
        """2.43.0: the adverts the games show (kimi-game's ads/manifest.json with its pictures), read for apps,
        which have no network of their own."""
        return await A().apps.ads()

    @api.post("/api/apps/{app_id}/media")
    async def apps_media(app_id: str, request: Request):
        """2.41.0: a picture or a track an app asks for, made by the person's models and kept with the app."""
        data = await body(request)
        return await A().apps.media(app_id, data.get("kind"), data.get("prompt"), data.get("opts") or {},
                                    once=bool(data.get("once")))

    @api.post("/api/apps/{app_id}/versions/{n}/preview")
    async def apps_preview(app_id: str, n: int):
        """2.35.0: try a version for a few seconds in a headless browser (stand-ins for the device and the model)."""
        return await A().apps.preview(app_id, n)

    @api.post("/api/apps/{app_id}/install")
    async def apps_install(app_id: str):
        return await A().apps.install(app_id)

    @api.post("/appframe/{key}/_result")
    async def app_frame_result(key: str, request: Request):
        """2.36.0: what a preview page saw (accepted only while that preview runs; the key is the app's own)."""
        raw = await request.body()
        if len(raw) > 200_000:
            return JSONResponse({"error": "too large"}, 413)
        try:
            return A().apps.preview_result(key, json.loads(raw or b"{}"))
        except (KeyError, ValueError):
            return JSONResponse({"error": "not found"}, 404)

    @api.get("/appframe/{key}/{path:path}")
    async def app_frame(key: str, path: str, request: Request):
        """An app's files, for its sandboxed frame (no token: the key in the address is the app's and this start's
        alone). index.html gets KimiLM's part first; every answer carries the frame's own policy."""
        a = A()
        if path == "_result":         # 2.36.0: a preview page's answer comes back by POST (see app_frame_post)
            return JSONResponse({"error": "not found"}, 404)
        if path == "_wait":           # 2.35.0: holds a preview page's load until its result is written
            try:
                a.apps.frame_file(key, "_preview.js")
            except KeyError:
                return JSONResponse({"error": "not found"}, 404)
            for _ in range(100):      # 2.36.0: until the page has sent its result (then it is pictured), at most 10 s
                if a.apps.preview_results.get(key) is not None:
                    break
                await asyncio.sleep(0.1)
            await asyncio.sleep(0.4)
            return Response(content=b"GIF89a\x01\x00\x01\x00\x00\x00\x00;", media_type="image/gif",
                            headers={"Cache-Control": "no-store", "Access-Control-Allow-Origin": "*"})
        try:
            target, _app_id, _n = a.apps.frame_file(key, path)
        except KeyError:
            return JSONResponse({"error": "not found"}, 404)
        headers = {"Content-Security-Policy": a.apps.frame_policy(request.headers.get("host", "")),
                   "Access-Control-Allow-Origin": "*", "Cache-Control": "no-store",
                   "X-Content-Type-Options": "nosniff"}
        if path == "_preview.html":                                   # 2.35.0: an app being tried
            from fastapi.responses import HTMLResponse
            host = request.headers.get("host", "")
            headers["Content-Security-Policy"] = headers["Content-Security-Policy"].replace(
                "frame-src 'none'", f"frame-src 'self' http://{host}")       # the page holds the app in a frame
            return HTMLResponse(a.apps.preview_page(key), headers=headers)
        if target.name == "index.html" and (path or "index.html").endswith("index.html") and "_lib/" not in path:
            from fastapi.responses import HTMLResponse
            html = await asyncio.to_thread(target.read_text, encoding="utf-8", errors="replace")
            return HTMLResponse(a.apps.page(html), headers=headers)
        media = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        if target.suffix in (".js", ".mjs"):
            media = "text/javascript"
        if "_lib/" in path:
            headers["Cache-Control"] = "max-age=86400"
        return FileResponse(target, media_type=media, headers=headers)

    @api.get("/api/snapshots")
    async def snapshots_list():
        """2.32.0: KimiOS's snapshots of the home folder (Activity → Undo)."""
        from . import undo
        if not undo.available():
            return {"available": False, "snapshots": []}
        try:
            rows = (await asyncio.to_thread(undo.run, "list"))["snapshots"]
        except undo.UndoError as exc:
            return {"available": True, "snapshots": [], "error": str(exc)}
        return {"available": True, "snapshots": list(reversed(rows)), "home": str(Path.home())}

    @api.get("/api/snapshots/changes")
    async def snapshot_changes(id: str = "latest", path: str = "~"):
        from . import undo
        try:
            return await asyncio.to_thread(undo.run, "changes", id, path)
        except undo.UndoError as exc:
            raise ValueError(str(exc)) from None

    @api.post("/api/snapshots/restore")
    async def snapshot_restore(request: Request):
        from . import undo
        data = await body(request)
        try:
            return await asyncio.to_thread(undo.run, "restore", str(data.get("id") or "latest"), str(data.get("path") or ""))
        except undo.UndoError as exc:
            raise ValueError(str(exc)) from None

    @api.get("/api/programs")
    async def programs():
        from . import installer
        return {"installed": installer.installed(A()), "computer": installer.computer()}

    @api.get("/api/programs/find")
    async def program_find(name: str, kind: str = "auto"):
        from . import installer
        return await installer.find(A(), name, kind)

    @api.post("/api/programs")
    async def program_install(request: Request):
        from . import installer
        data = await body(request)
        a, name, kind = A(), str(data.get("name") or ""), str(data.get("kind") or "auto")
        if not installer.NAME.match(name):
            raise ValueError("Give the program's plain name")

        async def go(row):
            def status(text):
                a.jobs.progress(row["id"], text)
            return await installer.install(a, name, kind, data.get("package") or "", on_status=status,
                                           owner=row["id"], by="You (Settings or Devices)")
        return a.jobs.create("install", f"Install {name}", go, notify=True)

    @api.delete("/api/programs/{name}")
    async def program_remove(name: str):
        from . import installer
        return {"removed": await installer.remove(A(), name)}

    @api.get("/api/usage")
    async def usage(days: int = 30):
        return await asyncio.to_thread(A().meter.summary, days)

    @api.get("/api/usage/export")
    async def usage_export(days: int = 30):
        rows = await asyncio.to_thread(A().meter.export_rows, days)
        cols = ["when", "model_name", "model_id", "online", "purpose", "harness", "chat_id", "read_tokens",
                "cached_tokens", "written_tokens", "read_ms", "write_ms", "total_ms", "cost", "status", "error", "calls"]
        from .energy import COLUMNS
        cols += COLUMNS                                    # 2.60.0: energy, heat, and how they were measured
        q = lambda v: '"' + str("" if v is None else v).replace('"', '""') + '"'
        text = "\n".join([",".join(cols)] + [",".join(q(r.get(c)) for c in cols) for r in rows]) + "\n"
        return StreamingResponse(iter([text]), media_type="text/csv",
                                 headers={"Content-Disposition": f'attachment; filename="kimilm-usage-{days}d.csv"'})

    # ------------------------------------------------------------------ energy, heat, environment (2.60.0)
    @api.get("/api/energy")
    async def energy(days: int = 30, basis: str = "net", test: str = ""):
        return await asyncio.to_thread(A().energy_report.summary, days, basis, test or None)

    @api.get("/api/energy/status")
    async def energy_status():
        return A().energy.status()

    @api.put("/api/energy/settings")
    async def energy_settings(request: Request):
        return await A().energy.configure(await body(request))

    @api.post("/api/energy/test")
    async def energy_test(request: Request):
        """The controlled test. With "plan": true, only what it would do and how long it would take."""
        a, data = A(), await body(request)
        if data.get("plan"):
            plan = a.energy_report.plan(data)
            return {**plan, "seconds": await asyncio.to_thread(a.energy_report.forecast, plan),
                    "quick": await asyncio.to_thread(a.energy_report.quick, plan)}
        row = a.energy_report.start_test(data)
        return {"job_id": row["id"], "plan": row["payload"]}

    @api.get("/api/energy/record")
    async def energy_record(days: int = 30, test: str = ""):
        """The computer, the method, the settings and every call, in one file: to check a result or do it again."""
        data = await asyncio.to_thread(A().energy_report.record, days, test or None)
        return JSONResponse(data, headers={"Content-Disposition": 'attachment; filename="kimilm-energy.json"'})

    @api.delete("/api/usage")
    async def usage_clear():
        await asyncio.to_thread(A().meter.clear)
        return {"ok": True}

    # ------------------------------------------------------------------ code → connected services (2.19.0)
    @api.post("/api/bridge/call")
    async def bridge_call(request: Request):
        data = await body(request)
        token = request.headers.get("x-kimilm-bridge", "")
        try:
            result = await A().bridge.call(token, data.get("tool"), data.get("arguments"))
        except PermissionError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, 403)
        except Exception as exc:                       # the code gets the reason, as the agent would
            return JSONResponse({"ok": False, "error": str(exc)[:2000] or type(exc).__name__}, 200)
        return {"ok": True, "result": result}

    @api.post("/api/bridge/tools")
    async def bridge_tools(request: Request):
        try:
            return {"ok": True, "tools": A().bridge.tools(request.headers.get("x-kimilm-bridge", ""))}
        except PermissionError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, 403)

    # ------------------------------------------------------------------ programs KimiLM runs (2.19.0)
    @api.get("/api/procs")
    async def procs_list():
        return {"procs": await asyncio.to_thread(A().procs.listing)}

    @api.delete("/api/procs/{pid}")
    async def procs_end(pid: int):
        return await asyncio.to_thread(A().procs.end, pid)

    @api.post("/api/shutdown")
    async def shutdown():
        asyncio.get_running_loop().call_later(0.3, lambda: os._exit(0))
        await A().stop()
        return {"ok": True}

    # ------------------------------------------------------------------ online models (2.3.0)
    def _online_settings(a):
        return {"cloud_privacy": a.db.setting("cloud_privacy", "ask"),
                "cloud_budget_monthly": a.providers.budget(),
                "cloud_enabled": a.db.setting("cloud_enabled", True) is not False,
                "cloud_max_parallel": a.db.setting("cloud_max_parallel", 4),
                "cloud_unknown_price": a.db.setting("cloud_unknown_price") or {"in": 5.0, "out": 25.0}}

    @api.get("/api/online")
    async def online_overview():
        a = A()
        return {"providers": a.providers.list(), "models": a.providers.models(), "usage": a.providers.usage_summary(),
                "settings": _online_settings(a), "roster": a.router.roster()}

    @api.put("/api/online/settings")
    async def online_settings(request: Request):
        a = A()
        data = await body(request)
        if "cloud_privacy" in data and data["cloud_privacy"] not in ("ask", "local_unless_on", "auto"):
            raise ValueError("cloud_privacy must be ask, local_unless_on or auto")
        if "cloud_budget_monthly" in data:
            data["cloud_budget_monthly"] = max(0.0, float(data["cloud_budget_monthly"] or 0))
        if "cloud_max_parallel" in data:
            data["cloud_max_parallel"] = max(1, min(16, int(data["cloud_max_parallel"] or 4)))
        for key in ("cloud_privacy", "cloud_budget_monthly", "cloud_enabled", "cloud_max_parallel",
                    "cloud_unknown_price"):
            if key in data:
                a.db.set_setting(key, data[key])
        a.bus.publish("settings_changed")
        return _online_settings(a)

    @api.put("/api/online/providers/{pid}/key")
    async def online_key(pid: str, request: Request):
        a = A()
        data = await body(request)
        a.providers.set_key(pid, (data.get("key") or "").strip())
        if not data.get("key"):
            return {"ok": True}
        result = await a.providers.test(pid)
        added = []
        if not a.db.one("SELECT 1 AS x FROM cloud_models WHERE provider=?", (pid,)):
            for m in await a.providers.suggested(pid):
                added.append(a.providers.add_model(pid, m)["name"])
        return {**result, "added": added}

    @api.post("/api/online/providers/{pid}/test")
    async def online_test(pid: str):
        return await A().providers.test(pid)

    @api.put("/api/online/providers/{pid}")
    async def online_provider_update(pid: str, request: Request):
        a = A()
        a.providers.update(pid, await body(request))
        return {"ok": True}

    @api.delete("/api/online/providers/{pid}")
    async def online_provider_remove(pid: str):
        A().providers.remove(pid)
        return {"ok": True}

    @api.post("/api/online/custom")
    async def online_custom(request: Request):
        data = await body(request)
        if not (data.get("base") or "").startswith(("http://", "https://")):
            raise ValueError("The address must start with http:// or https:// (e.g. http://localhost:1234/v1)")
        pid = A().providers.add_custom(data.get("name") or "Custom endpoint", data["base"], data.get("key"))
        return {"id": pid}

    @api.get("/api/online/providers/{pid}/models")
    async def online_provider_models(pid: str, q: str = ""):
        a = A()
        listing = await a.providers.fetch_models(pid)
        have = {r["remote_id"] for r in a.db.all("SELECT remote_id FROM cloud_models WHERE provider=?", (pid,))}
        words = [w for w in q.lower().split() if w]
        rows = [{**m, "added": m["remote_id"] in have} for m in listing
                if all(w in (m["remote_id"] + " " + m["name"]).lower() for w in words)]
        return {"models": rows[:400], "total": len(listing)}

    @api.post("/api/online/models")
    async def online_model_add(request: Request):
        data = await body(request)
        return await A().providers.add_by_id(data["provider"], data["remote_id"])

    @api.put("/api/online/models/{model_id:path}")
    async def online_model_update(model_id: str, request: Request):
        return A().providers.update_model(model_id, await body(request))

    @api.delete("/api/online/models/{model_id:path}")
    async def online_model_delete(model_id: str):
        a = A()
        if a.db.setting("default_model") == model_id:
            a.db.set_setting("default_model", "auto")
        a.providers.delete_model(model_id)
        return {"ok": True}

    @api.get("/api/online/usage")
    async def online_usage(month: str = ""):
        return A().providers.usage_summary(month or None)

    @api.put("/api/chats/{chat_id}/online")
    async def chat_online(chat_id: str, request: Request):
        a = A()
        data = await body(request)
        a.db.set_setting(f"chat_online:{chat_id}", bool(data.get("allowed")))
        return {"ok": True, "allowed": bool(data.get("allowed")), "cost": a.providers.chat_cost(chat_id)}

    @api.get("/api/chats/{chat_id}/online")
    async def chat_online_get(chat_id: str):
        a = A()
        return {"allowed": bool(a.db.setting(f"chat_online:{chat_id}", False)), "cost": a.providers.chat_cost(chat_id),
                "privacy": a.db.setting("cloud_privacy", "ask")}

    # ------------------------------------------------------------------ runtime + models
    @api.get("/api/suggestions")
    async def suggestions_list():
        """Better ways of working found in the user's own chats (2.24.0); empty unless switched on."""
        return await asyncio.to_thread(A().suggestions.list)

    @api.post("/api/suggestions/{sid}/dismiss")
    async def suggestions_dismiss(sid: str):
        return A().suggestions.dismiss(sid)

    @api.post("/api/suggestions/{sid}/accept")
    async def suggestions_accept(sid: str):
        try:
            return A().suggestions.accept(sid)
        except KeyError:
            raise KeyError("That suggestion is no longer there") from None

    @api.get("/api/explore")
    async def explore_status():
        """Measuring better setups while idle (2.24.0): on or off, why it is not running now, what was tried."""
        return A().explorer.status()

    @api.get("/api/runtime")
    async def runtime_info():
        a = A()
        info = await asyncio.to_thread(a.runtime.info)
        info["learning"] = len(getattr(a.memory, "pending", None) or {})   # chats not yet learned from (2.55.0)
        return info

    @api.post("/api/runtime/install")
    async def runtime_install(request: Request):
        backend = (await body(request))["backend"]
        a = A()
        if backend not in a.runtime.installing:
            a.jobs.follow("install", f"Install the model engine ({backend})", a.runtime.install_backend(backend),
                          lambda: a.runtime.installing.get(backend) or {}, payload={"what": "model engine", "backend": backend})
        return {"ok": True}

    @api.delete("/api/runtime/{backend}")
    async def runtime_remove(backend: str):
        A().runtime.remove_backend(backend)
        return {"ok": True}

    @api.post("/api/runtime/unload")
    async def runtime_unload(request: Request):
        """Unload a model (or all). With force (2.26.0), whatever is using it is stopped first: the chat replies,
        evaluations or tasks holding it are cancelled (what they finished is kept), then the model unloads."""
        data = await body(request) if request.headers.get("content-length") not in (None, "0") else {}
        a, model_id = A(), (data or {}).get("model_id")
        if (data or {}).get("force"):
            stopped = a.stop_holders(model_id)
            for _ in range(60):                    # up to 15 s for them to give the model back
                if not a.runtime.holders_of(model_id):
                    break
                await asyncio.sleep(0.25)
            await a.runtime.unload(model_id)
            return {"ok": True, "stopped": stopped}
        await a.runtime.unload(model_id)
        return {"ok": True}

    # ------------------------------------------------------------------ pictures (2.11.0)
    @api.get("/api/images")
    async def images_overview():
        return await asyncio.to_thread(A().images.status)

    @api.put("/api/images/settings")
    async def images_settings(request: Request):
        a = A()
        data = await body(request)
        if "image_compute" in data:
            if data["image_compute"] not in ("auto", "cpu", "vulkan", "cuda", "metal", "custom"):
                raise ValueError("image_compute must be auto, cpu, vulkan, cuda or metal")
            a.db.set_setting("image_compute", data["image_compute"])
        if "image_timeout_minutes" in data:
            a.db.set_setting("image_timeout_minutes", max(1, min(720, int(data["image_timeout_minutes"] or 60))))
        if "pause_stop_minutes" in data:          # 0: a paused picture or video waits until it is continued
            a.db.set_setting("pause_stop_minutes", max(0, min(1440, int(data["pause_stop_minutes"] or 0))))
        a.bus.publish("images_changed")
        return await asyncio.to_thread(a.images.status)

    @api.post("/api/images/engine")
    async def images_engine_install(request: Request):
        a = A()
        backend = (await body(request)).get("backend")
        if backend not in a.images.available_engines():
            raise ValueError(f"No {backend} build of the image engine exists for this computer")

        async def run():
            try:
                await a.images.install_engine(backend)
            finally:                               # a failure is also reported through event image_engine
                a.bus.publish("images_changed")
        if backend not in a.images.installing:
            a.jobs.follow("install", f"Install the image engine ({backend})", run(),
                          lambda: a.images.installing.get(backend) or {}, payload={"what": "image engine", "backend": backend})
        return {"ok": True}

    @api.delete("/api/images/engine/{backend}")
    async def images_engine_remove(backend: str):
        A().images.remove_engine(backend)
        A().bus.publish("images_changed")
        return {"ok": True}

    @api.post("/api/images/recipes/{key}/download")
    async def images_recipe_download(key: str):
        return {k: v for k, v in A().images.start_download(key).items() if k != "cancel"}

    @api.delete("/api/images/recipes/{key}/download")
    async def images_recipe_cancel(key: str):
        A().images.cancel_download(key)
        return {"ok": True}

    @api.get("/api/images/online/{provider}/models")
    async def images_online_models(provider: str):
        a = A()
        from .images import ONLINE
        if provider not in ONLINE:
            raise ValueError("Online pictures come from OpenAI or Google. Claude reads pictures but does not make them.")
        if not a.providers.ready(provider):
            raise ValueError(f"Add the {ONLINE[provider]['name']} key first")
        return await a.images.online_candidates(provider)

    @api.post("/api/images/models")
    async def images_model_add(request: Request):
        a = A()
        data = await body(request)
        if data.get("kind") == "online":
            return a.images.add_online(data.get("provider"), data.get("remote_id"), data.get("name"))
        return a.images.add_local(data.get("name"), data.get("files") or {}, data.get("settings"),
                                  edit=data.get("edit") or "img2img")

    @api.put("/api/images/models/{model_id}")
    async def images_model_update(model_id: str, request: Request):
        return A().images.update(model_id, await body(request))

    @api.delete("/api/images/models/{model_id}")
    async def images_model_remove(model_id: str, files: int = 0):
        A().images.remove(model_id, delete_files=bool(files))
        return {"ok": True}

    @api.post("/api/images/generate")
    async def images_generate(request: Request):
        data = await body(request)
        if not str(data.get("prompt") or "").strip():
            raise ValueError("Say what the picture should show")
        return A().images.start_job(data)

    @api.delete("/api/images/jobs/{job_id}")
    async def images_job_stop(job_id: str):
        A().images.stop_job(job_id)
        return {"ok": True}

    # pause, continue and forget a request of the Images window (2.17.0). `continue` goes on with a request that
    # was stopped, cut off or failed: the pictures it made are kept, the others are made
    @api.post("/api/images/jobs/{job_id}/{action}")
    async def images_job_action(job_id: str, action: str):
        return media_job_action(A().images, job_id, action)

    @api.post("/api/images/upload")
    async def images_upload(file: UploadFile = File(...)):
        """A picture to change, from the Images window (kept in the app's own folder)."""
        folder = A().paths.data / "images" / "sources"
        folder.mkdir(parents=True, exist_ok=True)
        dest = folder / (new_id("src_") + Path(file.filename or "picture.png").suffix.lower())
        size = 0
        with dest.open("wb") as f:
            while chunk := await file.read(1 << 20):
                size += len(chunk)
                if size > 50 * 2**20:
                    f.close()
                    dest.unlink(missing_ok=True)
                    raise ValueError("Pictures up to 50 MB")
                f.write(chunk)
        return {"path": str(dest), "name": file.filename}

    @api.get("/api/images/library")
    async def images_library(limit: int = 60, chat_id: str = ""):
        return {"images": A().images.library(max(1, min(300, limit)), chat_id or None)}

    @api.delete("/api/images/library/{media_id}")
    async def images_forget(media_id: str, file: int = 0):
        A().images.forget(media_id, delete_file=bool(file))
        return {"ok": True}

    # ------------------------------------------------------------------ sound (2.12.0)
    # ------------------------------------------------------------------ phones (2.62.0; the page they use: phone.py)
    @api.get("/api/phone")
    async def phone_status():
        return await asyncio.to_thread(A().phone.status)

    @api.put("/api/phone")
    async def phone_configure(request: Request):
        return await A().phone.configure(await body(request))

    @api.post("/api/phone/scan")
    async def phone_scan(request: Request):
        """2.68.0: an app in the window wants pictures from a paired phone's camera ({on, app}), says something on the
        phone ({say}), or is done."""
        return A().phone.scan(await body(request))

    @api.get("/api/phone/frame")
    async def phone_frame():
        data = A().phone.picture()
        return Response(data, media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    @api.post("/api/phone/code")
    async def phone_code():
        return A().phone.new_code()

    @api.delete("/api/phone/{phone_id}")
    async def phone_remove(phone_id: str):
        A().phone.remove(phone_id)
        return A().phone.status()

    # ------------------------------------------------------------------ talking with Kimi (2.61.0)
    @api.websocket("/api/voice/live")
    async def voice_live(socket: WebSocket):
        """The conversation: the window sends sound and is sent sound and what happens (live.py). The guard above sees
        only http, so a socket is checked here: this computer, a page of the app's own, and the token."""
        host = (socket.headers.get("host") or "").split(":")[0]
        origin = re.sub(r"^https?://", "", socket.headers.get("origin") or "").split(":")[0]
        if host not in ("127.0.0.1", "localhost", "testserver") or (origin and origin not in ("127.0.0.1", "localhost", "testserver")) \
                or not token or not hmac.compare_digest(socket.query_params.get("token", ""), token):
            await socket.close(code=4401)
            return
        await socket.accept()
        await A().live.serve(socket, awake=socket.query_params.get("awake") == "1")

    @api.get("/api/voice")
    async def voice_status():
        return await asyncio.to_thread(A().live.status)

    # ------------------------------------------------------------------ Kimi's face (2.66.0)
    @api.get("/api/faces")
    async def faces_status():
        return A().faces.status()

    @api.put("/api/faces")
    async def faces_choose(request: Request):
        """{"voice": id, "face": id or null for the usual one}"""
        data = await body(request)
        return A().faces.choose(data["voice"], data.get("face"))

    @api.get("/api/faces/{name}")
    async def faces_file(name: str):
        from .faces import file
        return FileResponse(file(name), headers={"Cache-Control": "max-age=86400"})

    @api.post("/api/films")
    async def film_begin(request: Request):
        """{"media": id of a recording, "shape": square | wide | tall}: what the lips do; the window then sends the pictures"""
        data = await body(request)
        return await A().faces.begin(data["media"], data.get("shape") or "square")

    @api.post("/api/films/{film_id}/frames")
    async def film_frames(film_id: str, request: Request):
        return await A().faces.frames(film_id, await request.body())

    @api.post("/api/films/{film_id}/end")
    async def film_end(film_id: str):
        return await A().faces.end(film_id)

    @api.delete("/api/films/{film_id}")
    async def film_drop(film_id: str):
        A().faces.drop(film_id)
        return {"ok": True}

    @api.post("/api/voice/setup")
    async def voice_setup():
        return A().live.setup()

    @api.post("/api/voice/learn")
    async def voice_learn(request: Request):
        """{"audio": a recording of the user saying "Hey Kimi"}: how it is heard, kept when it was not known yet."""
        audio = Path((await body(request))["audio"])
        try:
            return await A().live.learn(audio)
        finally:                                          # 2.62.0: a recording made for this is not kept
            if audio.resolve().is_relative_to((A().paths.data / "sound" / "uploads").resolve()):
                audio.unlink(missing_ok=True)

    @api.post("/api/music/learn")
    async def music_learn():
        """2.65.0: learn the songs of the music folders (setting music_folders), so that they are known when heard."""
        A().music.index()
        return A().music.status()

    # ------------------------------------------------------------------ the calendar on this computer (2.63.0)
    @api.get("/api/diary")
    async def diary_list():
        a = A()
        return {"events": [{**e, "past": a.diary.end(e) < datetime.now().isoformat()} for e in a.diary.all()], "file": str(a.paths.data / "calendar.ics")}

    @api.post("/api/diary")
    async def diary_add(request: Request):
        """{title, when: "tomorrow at 3 pm" or 2027-01-05 15:00, minutes, people, place, remind}"""
        from .diary import moment
        data = await body(request)
        got = moment(str(data.get("when") or ""))
        if not got:
            raise ValueError("Say a day and a time, such as tomorrow at 3 pm")
        row, clash = A().diary.add(data.get("title"), got[0], data.get("minutes") if data.get("minutes") is not None else got[1],
                                   data.get("people") or "", data.get("place") or "", data.get("remind") if data.get("remind") is not None else 10)
        return {"event": row, "clash": clash}

    @api.delete("/api/diary/{event_id}")
    async def diary_remove(event_id: str):
        A().diary.remove(event_id)
        return {"ok": True}

    @api.get("/api/sound")
    async def sound_overview():
        return await asyncio.to_thread(A().sound.status)

    @api.put("/api/sound/settings")
    async def sound_settings(request: Request):
        a = A()
        data = await body(request)
        if "voice" in data:
            if data["voice"]:
                a.sound.voice(data["voice"])                 # must be a voice that exists
            a.db.set_setting("sound_voice", data["voice"] or "")
        if "parallel" in data:                               # 2.71.0: jobs at the same time (0: chosen for you)
            a.db.set_setting("sound_parallel", max(0, min(12, int(data["parallel"] or 0))))
            a.sound.pool.changed.set()
        if "keep_seconds" in data:                           # how long a speech model stays loaded after its last job
            a.db.set_setting("sound_keep_seconds", max(0, min(3600, float(data["keep_seconds"] or 0))))
        a.bus.publish("sound_changed")
        return await asyncio.to_thread(a.sound.status)

    @api.post("/api/sound/catalog/{key}/download")
    async def sound_download(key: str):
        return {k: v for k, v in A().sound.start_download(key).items() if k != "cancel"}

    @api.delete("/api/sound/catalog/{key}/download")
    async def sound_download_cancel(key: str):
        A().sound.cancel_download(key)
        return {"ok": True}

    @api.get("/api/sound/online/{provider}/{role}/models")
    async def sound_online_models(provider: str, role: str):
        a = A()
        if provider in ("openai", "google") and not a.providers.ready(provider):
            raise ValueError("Add the provider's key first")
        return await a.sound.online_candidates(provider, role)

    @api.post("/api/sound/models")
    async def sound_model_add(request: Request):
        data = await body(request)
        if data.get("path"):
            return A().sound.add_folder(data.get("key"), data.get("path"))
        return A().sound.add_online(data.get("provider"), data.get("role"), data.get("remote_id"))

    @api.put("/api/sound/models/{model_id}")
    async def sound_model_update(model_id: str, request: Request):
        return A().sound.update(model_id, await body(request))

    @api.delete("/api/sound/models/{model_id}")
    async def sound_model_remove(model_id: str):
        A().sound.remove(model_id)
        return {"ok": True}

    # Voices from recordings (2.18.0, voices.py): the sentences to read, a check of each take, the voices with
    # their takes, and hearing a voice. Only the user makes, changes and deletes voices: there are no tools for it.
    @api.get("/api/sound/voices/script")
    async def sound_voice_script():
        return A().voices.script()

    @api.get("/api/sound/voices/mine")
    async def sound_voices_mine():
        return {"voices": await asyncio.to_thread(A().voices.mine)}

    @api.post("/api/sound/voices/check")
    async def sound_voice_check(request: Request):
        data = await body(request)
        return await A().voices.check(data.get("audio"), data.get("sentence"), data.get("text"), data.get("words", True))

    @api.post("/api/sound/voices/discard")
    async def sound_voice_discard(request: Request):
        return {"removed": A().voices.discard((await body(request)).get("paths") or [])}

    @api.post("/api/sound/voices")
    async def sound_voice_add(request: Request):
        data = await body(request)
        return await A().voices.create(data.get("name"), data.get("consent"), audio=data.get("audio"),
                                       takes=data.get("takes") or None, transcript=data.get("transcript") or "",
                                       note=data.get("note") or "")

    @api.get("/api/sound/voices/{voice_id}")
    async def sound_voice_get(voice_id: str):
        return await asyncio.to_thread(A().voices.get, voice_id)

    @api.put("/api/sound/voices/{voice_id}")
    async def sound_voice_update(voice_id: str, request: Request):
        return await A().voices.update(voice_id, await body(request))

    @api.post("/api/sound/voices/{voice_id}/takes")
    async def sound_voice_take(voice_id: str, request: Request):
        data = await body(request)
        return await A().voices.add_take(voice_id, data.get("audio"), data.get("sentence"), data.get("text"),
                                         data.get("check"))

    @api.delete("/api/sound/voices/{voice_id}/takes/{take_id}")
    async def sound_voice_take_remove(voice_id: str, take_id: str):
        return await A().voices.remove_take(voice_id, take_id)

    @api.post("/api/sound/voices/{voice_id}/sample")
    async def sound_voice_sample(voice_id: str, request: Request):
        data = await body(request)          # which: "lead" (the voice as it is) or "all" (taken from each take in turn)
        return A().voices.sample(voice_id, data.get("text") or "", "all" if data.get("which") == "all" else "lead")

    @api.delete("/api/sound/voices/{voice_id}")
    async def sound_voice_remove(voice_id: str):
        A().voices.delete(voice_id)
        return {"ok": True}

    @api.post("/api/sound/jobs")
    async def sound_job(request: Request):
        data = await body(request)
        kind = data.get("kind")
        if kind == "speak" and not (str(data.get("text") or "").strip() or data.get("lines")):
            raise ValueError("Write what should be said")
        if kind == "music" and not str(data.get("prompt") or "").strip():
            raise ValueError("Describe the music")
        if kind == "transcribe" and not data.get("audio"):
            raise ValueError("Choose a recording")
        if kind == "podcast" and not (data.get("sources") or str(data.get("text") or "").strip()):
            raise ValueError("Choose a document, or paste the text")
        if kind not in ("speak", "transcribe", "music", "mix", "podcast"):
            raise ValueError("kind must be speak, transcribe, music, mix or podcast")
        return A().sound.start_job(kind, data)

    @api.delete("/api/sound/jobs/{job_id}")
    async def sound_job_stop(job_id: str):
        A().sound.stop_job(job_id)
        return {"ok": True}

    # 2.73.0: pause, continue and forget, as for pictures and video
    @api.post("/api/sound/jobs/{job_id}/{action}")
    async def sound_job_action(job_id: str, action: str):
        return media_job_action(A().sound, job_id, action)

    @api.get("/api/sound/music-time")
    async def sound_music_time(model: str = "", seconds: float = 30, versions: int = 1, quick: int = 0):
        """How long a piece will take here, from what earlier ones took; null before the first."""
        return await asyncio.to_thread(A().sound.music_time, model, seconds, versions, bool(quick))

    @api.get("/api/sound/voices/{voice_id}/preview")
    async def sound_voice_preview(voice_id: str):
        """A few words in a voice, to know what one chooses; with what the mouth does, for its face."""
        return await A().sound.preview(voice_id)

    @api.post("/api/sound/music-engine")
    async def sound_music_engine(request: Request):
        """Install the music programs from KimiLM's own release, or point at a folder that holds them."""
        a = A()
        data = await body(request)
        if "folder" in data:
            a.sound.set_music_engine(data["folder"])
        elif "device" in data:                            # 2.65.2: auto | gpu | cpu
            if data["device"] not in ("auto", "gpu", "cpu"):
                raise ValueError("Choose auto, gpu or cpu")
            a.db.set_setting("music_device", data["device"])
            a.db.set_setting("music_gpu_lost", {})
            a.db.set_setting("music_beside", None)
            a.sound.pool.drawing.clear()
            a.sound.pool.drawing_model.clear()
        elif "timeout_minutes" in data:
            n = int(data["timeout_minutes"] or 0)             # 2.73.0: 0 takes the limit away
            a.db.set_setting("music_limit_minutes", max(5, min(2880, n)) if n > 0 else 0)
        elif "parts" in data:
            if data["parts"] not in ("auto", "always", "never"):
                raise ValueError("Choose auto, always or never")
            a.db.set_setting("music_parts", data["parts"])
        elif not getattr(a.sound, "engine_installing", None):
            a.jobs.follow("install", "Install the music engine", a.sound.install_music_engine(),
                          lambda: getattr(a.sound, "engine_last", None) or {},
                          stop=lambda: (getattr(a.sound, "engine_last", None) or {}).update(cancel=True),
                          payload={"what": "music engine"})
        return await asyncio.to_thread(a.sound.status)

    @api.delete("/api/sound/music-engine")
    async def sound_music_engine_remove():
        a = A()
        a.sound.remove_music_engine()
        a.db.set_setting("music_engine_dir", "")
        return await asyncio.to_thread(a.sound.status)

    @api.post("/api/sound/upload")
    async def sound_upload(file: UploadFile = File(...)):
        """A recording from the Sound window or the microphone (kept in the app's own folder)."""
        folder = A().paths.data / "sound" / "uploads"
        folder.mkdir(parents=True, exist_ok=True)
        name = re.sub(r"[^\w.-]+", "-", Path(file.filename or "recording.webm").stem)[:60] or "file"
        dest = folder / f"{name}-{new_id('')[-6:]}{Path(file.filename or 'recording.webm').suffix.lower() or '.webm'}"
        size = 0
        with dest.open("wb") as f:
            while chunk := await file.read(1 << 20):
                size += len(chunk)
                if size > 500 * 2**20:
                    f.close()
                    dest.unlink(missing_ok=True)
                    raise ValueError("Recordings up to 500 MB")
                f.write(chunk)
        return {"path": str(dest), "name": file.filename}

    @api.get("/api/sound/peaks")
    async def sound_peaks(path: str, n: int = 240):
        """How loud a recording is over its length, for drawing it in the composer."""
        p = (await get_file(path)).path                  # the same files the window may be shown
        return await asyncio.to_thread(A().sound.peaks, p, max(20, min(1000, n)))

    @api.get("/api/sound/library")
    async def sound_library(limit: int = 80, chat_id: str = ""):
        return {"items": A().sound.audio_library(max(1, min(300, limit)), chat_id or None)}

    @api.delete("/api/sound/library/{media_id}")
    async def sound_forget(media_id: str, file: int = 0):
        A().sound.forget(media_id, delete_file=bool(file))
        return {"ok": True}

    # ------------------------------------------------------------------ video (2.14.0)
    @api.get("/api/video")
    async def video_overview():
        return await asyncio.to_thread(A().video.status)

    @api.post("/api/video/settings")
    async def video_settings(request: Request):
        a = A()
        data = await body(request)
        a.video.set_online(on=data.get("online"), model=data.get("model"), cost=data.get("cost"))
        if "timeout_minutes" in data:
            a.db.set_setting("video_timeout_minutes", max(5, min(1440, int(data["timeout_minutes"] or 240))))
        return await asyncio.to_thread(a.video.status)

    @api.post("/api/video/jobs")
    async def video_job(request: Request):
        data = await body(request)
        kind = data.get("kind")
        if kind == "storyboard" and not (str(data.get("idea") or "").strip() or data.get("sources") or str(data.get("text") or "").strip()):
            raise ValueError("Say what the video is about, or choose a document")
        if kind == "make" and not data.get("scenes"):
            raise ValueError("A video needs at least one scene")
        if kind == "edit" and not (data.get("source") or data.get("clips")):
            raise ValueError("Choose the video to change")
        if kind == "clip" and not str(data.get("prompt") or "").strip():
            raise ValueError("Describe the clip")
        if kind not in ("storyboard", "make", "edit", "clip"):
            raise ValueError("kind must be storyboard, make, edit or clip")
        return A().video.start_job(kind, data)

    @api.delete("/api/video/jobs/{job_id}")
    async def video_job_stop(job_id: str):
        A().video.stop_job(job_id)
        return {"ok": True}

    @api.post("/api/video/jobs/{job_id}/{action}")
    async def video_job_action(job_id: str, action: str):
        return media_job_action(A().video, job_id, action)

    @api.post("/api/video/recipes/{key}/download")
    async def video_download(key: str):
        return {k: v for k, v in A().video.start_download(key).items() if k != "cancel"}

    @api.delete("/api/video/recipes/{key}/download")
    async def video_download_cancel(key: str):
        A().video.cancel_download(key)
        return {"ok": True}

    @api.post("/api/video/models")
    async def video_model_add(request: Request):
        data = await body(request)
        return A().video.add_local(data.get("name") or "", data.get("files") or {}, data.get("settings") or {})

    @api.delete("/api/video/models/{model_id}")
    async def video_model_remove(model_id: str):
        A().video.remove_model(model_id)
        return {"ok": True}

    @api.post("/api/video/upload")
    async def video_upload(file: UploadFile = File(...), keep: int = 0):
        """A video from the Video window: a file to change, or a recording from the camera or the screen
        (`keep=1` puts it in the library)."""
        from .video import IMAGE_EXT, VIDEO_EXT, VideoError, info
        a = A()
        folder = a.paths.data / "video" / "uploads"
        folder.mkdir(parents=True, exist_ok=True)
        given = Path(file.filename or "recording.webm")
        ending = given.suffix.lower() or ".webm"
        if ending not in VIDEO_EXT + IMAGE_EXT + (".mp3", ".wav", ".m4a", ".srt"):
            raise ValueError(f"{ending} is not a video, a picture, a recording or a subtitle file")
        name = re.sub(r"[^\w.-]+", "-", given.stem)[:60] or "file"
        dest = folder / f"{name}-{new_id('')[-6:]}{ending}"
        size = 0
        with dest.open("wb") as f:
            while chunk := await file.read(1 << 20):
                size += len(chunk)
                if size > 4 * 2**30:
                    f.close()
                    dest.unlink(missing_ok=True)
                    raise ValueError("Videos up to 4 GB")
                f.write(chunk)
        out = {"path": str(dest), "name": file.filename}
        if ending in VIDEO_EXT:
            try:
                out["info"] = await asyncio.to_thread(info, dest)
            except VideoError as exc:
                dest.unlink(missing_ok=True)
                raise ValueError(str(exc)) from exc
            if keep:
                out["record"] = await asyncio.to_thread(a.video.keep, dest, given.stem)
        return out

    @api.get("/api/video/info")
    async def video_info(path: str):
        from .video import VideoError, info
        try:
            return await asyncio.to_thread(info, path)
        except VideoError as exc:
            raise ValueError(str(exc)) from exc

    @api.get("/api/video/library")
    async def video_library(limit: int = 80, chat_id: str = ""):
        return {"videos": A().video.library(max(1, min(300, limit)), chat_id or None)}

    @api.delete("/api/video/library/{media_id}")
    async def video_forget(media_id: str, file: int = 0):
        A().video.forget(media_id, delete_file=bool(file))
        return {"ok": True}

    # ------------------------------------------------------------------ long-running tasks (2.9.0)
    @api.get("/api/busy")
    async def busy():
        """What is running right now (the desktop shell keeps the computer awake while this is not empty)."""
        a = A()
        # pictures, sound, video, downloads and installs are tasks too (2.14.0): one list counts them all
        rows = [a.db.get("jobs", jid) or {} for jid in list(a.jobs.tasks)]
        return {"active": len(rows), "titles": [r.get("title") or "Task" for r in rows][:6],
                "waiting": sum(r.get("status") == "waiting" for r in rows)}

    @api.post("/api/missions/plan")
    async def missions_plan(request: Request):
        """A sentence → a proposed set-up (team, limits, what it may do without asking; with scheduled=true
        also when it runs). Nothing is started or saved: the window shows it for the user to change or confirm."""
        from .missions import ALLOWABLE, plan_setup
        data = await body(request)
        setup = await plan_setup(A(), data.get("text"), scheduled=bool(data.get("scheduled")),
                                 model=data.get("model"))
        return {"setup": setup, "allowable": ALLOWABLE}

    @api.get("/api/missions")
    async def missions_list():
        from .missions import ALLOWABLE, default_limits
        a = A()
        return {"missions": a.missions(), "allowable": ALLOWABLE, "default_limits": default_limits(a.db)}

    @api.post("/api/missions")
    async def missions_start(request: Request):
        a, data = A(), await body(request)
        job = a.start_mission(data.get("text") or "", setup=data.get("setup"), project_id=data.get("project_id"),
                              model=data.get("model"), folders=data.get("folders"),
                              connectors=data.get("connectors"))
        return {"job_id": job["id"], "chat_id": job["chat_id"]}

    @api.put("/api/missions/{run_id}/limits")
    async def missions_limits(run_id: str, request: Request):
        return {"limits": A().set_mission_limits(run_id, await body(request))}

    @api.get("/api/runs")
    async def runs_list(limit: int = 60):
        """Planned runs, newest first, with what each one cost."""
        return {"runs": A().runs(min(max(1, limit), 300))}

    @api.get("/api/runs/{run_id}")
    async def runs_get(run_id: str):
        run = A().run_detail(run_id)
        if not run:
            raise KeyError("run")
        return run

    @api.get("/api/models/records")
    async def models_records():
        """How each kind of step has fared on each model on this computer (what model choice learns from)."""
        a = A()
        rows = a.db.all("SELECT * FROM step_stats ORDER BY harness, model_id")
        return {"records": [{"harness": r["harness"], "model": r["model_id"],
                             "model_name": (a.models.get_any(r["model_id"]) or {}).get("name") or r["model_id"],
                             "judged": r.get("judged") or 0, "passed": r.get("passed") or 0,
                             "rounds": round(float(r.get("rounds") or 0), 1), "runs": r.get("runs") or 0,
                             "seconds": round(float(r.get("seconds") or 0)), "calls": round(float(r.get("calls") or 0), 1),
                             "read_tps": round(float(r.get("read_tps") or 0), 1),
                             "write_tps": round(float(r.get("write_tps") or 0), 1)} for r in rows]}

    @api.get("/api/evals")
    async def evals_list():
        """The built-in evaluation: its tasks, earlier runs, and the run in progress."""
        a = A()
        return {"tasks": a.evals.tasks(), "runs": a.evals.list(), "current": a.evals.current}

    @api.post("/api/evals/run")
    async def evals_run(request: Request):
        data = await body(request)
        return A().evals.start(model=data.get("model"), only=data.get("only") or data.get("skills"))

    @api.get("/api/exam")
    async def exam_view():
        """2.64.0: the quick test of every model: what it is good and weak at, and the one running now."""
        a = A()
        return {"models": a.exam.view(), "current": a.exam.current, "untested": a.exam.untested()}

    @api.post("/api/exam")
    async def exam_start(request: Request):
        """{"models": [ids]}; without it, every model that was never tested (or all of them, when all were)."""
        data = await body(request) if request.headers.get("content-length") not in (None, "0") else {}
        return A().exam.start((data or {}).get("models"))

    @api.get("/api/abilities")
    async def abilities_view():
        """2.32.0: what each model is good at (Check this setup, by skill) and the models a planner may choose."""
        from . import abilities
        a = A()
        cands = abilities.candidates(a)
        names = {c["id"]: c for c in cands}
        for r in a.db.all("SELECT id, name FROM models"):
            names.setdefault(r["id"], {"id": r["id"], "name": r["name"], "kind": "local"})
        profs = abilities.profiles(a)
        rows = []
        for mid, p in profs.items():
            c = names.get(mid) or {"id": mid, "name": mid, "kind": "cloud" if mid.startswith("cloud:") else "local"}
            rows.append({"id": mid, "name": c.get("name") or mid, "kind": c.get("kind"), "usable": mid in
                         {x["id"] for x in cands}, **p})
        rows.sort(key=lambda r: (-r["passed"] / max(1, r["ran"]), r["name"]))
        return {"skills": [{"id": k, "label": l, "about": t} for k, l, t in abilities.SKILLS], "models": rows,
                "untested": [{"id": c["id"], "name": c["name"], "kind": c["kind"]} for c in cands if c["id"] not in profs],
                "candidates": [{"id": c["id"], "name": c["name"], "kind": c["kind"]} for c in cands],
                "choose_step_models": bool(a.db.setting("choose_step_models", True)),
                "planner_model": a.db.setting("planner_model", "decide")}

    @api.post("/api/evals/{run_id}/continue")
    async def evals_continue(run_id: str):
        return A().evals.continue_run(run_id)

    @api.delete("/api/evals/{run_id}")
    async def evals_delete(run_id: str):
        out = A().evals.delete(run_id)
        A().bus.publish("chats_changed")
        return out

    @api.post("/api/evals/pause")
    async def evals_pause():
        return A().evals.pause()

    @api.post("/api/evals/resume")
    async def evals_resume():
        return A().evals.resume()

    @api.post("/api/evals/stop")
    async def evals_stop():
        a = A()
        if a.evals.current and a.evals.current.get("job_id"):
            a.jobs.cancel(a.evals.current["job_id"])
        return {"ok": True}

    @api.post("/api/runtime/snapshots/clear")
    async def snapshots_clear():
        """Delete the saved prompt snapshots (they are made again the next time a prompt is read)."""
        removed = await asyncio.to_thread(A().runtime.snapshots.clear)
        for s in A().runtime.servers.values():
            s.warm.clear()
        return {"removed": removed, **A().runtime.snapshots.info()}

    @api.get("/api/runtime/log")
    async def runtime_log():
        return {"log": A().runtime.log_tail(120)}

    @api.get("/api/models")
    async def models_list():
        a = A()
        rows = a.models.installed()
        hw = await asyncio.to_thread(snapshot)
        for r in rows:
            r["fit"] = a.models.fit(r["size"] or 0, r.get("meta"), (r.get("settings") or {}).get("ctx"), hw)
            if r["exists"]:
                try:
                    r["suggested"] = await asyncio.to_thread(a.models.suggest, r)
                except Exception as exc:          # a suggestion must never break the page
                    a.log(f"suggestion for {r['id']}: {type(exc).__name__}: {exc}")
        return {"models": rows, "default": a.models.default_model(), "status": a.runtime.status,
                "loaded": a.loaded_with_holders(),
                "downloads": a.models.list_downloads()}

    @api.get("/api/models/catalog")
    async def models_catalog():
        return await A().models.catalog()

    @api.get("/api/models/search")
    async def models_search(q: str):
        return {"results": await A().models.search(q)}

    @api.get("/api/models/files")
    async def models_files(repo: str):
        return await A().models.repo_files(repo)

    @api.get("/api/models/browse")
    async def models_browse(category: str = "all", sort: str = "fit", q: str = "", trusted: bool = True,
                            vision: bool = False):
        return await A().models.browse(category, sort, q, trusted, vision)

    @api.post("/api/models/download")
    async def models_download(request: Request):
        """{catalog_key} or {repo, file}; vision (default true) also fetches the vision part when there is one."""
        a, data = A(), await body(request)
        vision = data.get("vision", True)
        if data.get("catalog_key"):
            item, group, listing = await a.models.resolve_catalog(data["catalog_key"], with_listing=True)
            mmproj = listing.get("mmproj_file") if vision else None
            return {"id": a.models.start_download(item["repo"], group, item["name"], item["key"], mmproj)}
        listing = await a.models.repo_files(data["repo"])
        group = next((g for g in listing["files"] if g["file"] == data["file"]), None)
        if not group:
            raise ValueError("That file is not in the repository")
        mmproj = listing.get("mmproj_file") if vision else None
        return {"id": a.models.start_download(data["repo"], group, data.get("name"), None, mmproj)}

    @api.post("/api/models/{model_id}/vision")
    async def models_add_vision(model_id: str):
        return await A().models.add_vision(model_id)

    @api.get("/api/downloads")
    async def downloads():
        return {"downloads": A().models.list_downloads()}

    @api.post("/api/downloads/{dl_id}/resume")
    async def resume_download(dl_id: str):
        return {"id": A().models.resume_download(dl_id)}

    @api.delete("/api/downloads/{dl_id}")
    async def cancel_download(dl_id: str):
        A().models.cancel_download(dl_id)
        return {"ok": True}

    @api.post("/api/models/import")
    async def models_import(request: Request):
        data = await body(request)
        return await asyncio.to_thread(A().models.import_file, data["path"], data.get("name"), data.get("mmproj"))

    @api.get("/api/models/local")
    async def models_local():
        return await asyncio.to_thread(A().models.scan_local)

    @api.put("/api/models/{model_id}")
    async def models_update(model_id: str, request: Request):
        a, data = A(), await body(request)
        if data.pop("make_default", False):
            a.db.set_setting("default_model", model_id)
        if "name" in data:
            a.db.update("models", model_id, {"name": data.pop("name")})
        return a.models.update_settings(model_id, data)

    @api.delete("/api/models/{model_id}")
    async def models_delete(model_id: str):
        A().models.delete(model_id)
        return {"ok": True}

    @api.post("/api/models/{model_id}/load")
    async def models_load(model_id: str, request: Request):
        a, data = A(), await body(request)
        async with a.runtime.lease(model_id, data.get("compute")):
            pass
        return a.runtime.status

    @api.post("/api/models/{model_id}/benchmark")
    async def models_benchmark(model_id: str):
        a = A()
        return await a.models.benchmark(model_id, a.llm)

    @api.post("/api/models/{model_id}/tune")
    async def models_tune(model_id: str):
        """Find the fastest setup: try CPU only, everything on the GPU, a CPU/GPU split (and MoE experts on the
        CPU), keep the fastest. Runs in the background; progress comes as "tune" events."""
        a = A()
        return a.models.tune(model_id, a.llm)

    @api.get("/api/models/{model_id}/tune")
    async def models_tune_status(model_id: str):
        return A().models.tunes.get(model_id) or {"state": "idle"}

    @api.delete("/api/models/{model_id}/tune")
    async def models_tune_stop(model_id: str):
        return A().models.stop_tune(model_id)

    @api.get("/api/models/{model_id}/suggested")
    async def models_suggested(model_id: str):
        a = A()
        model = a.db.get("models", model_id)
        if not model:
            raise KeyError(model_id)
        return await asyncio.to_thread(a.models.suggest, model)

    @api.post("/api/models/{model_id}/suggested")
    async def models_apply_suggested(model_id: str):
        """Use suggested configuration: the settings stay editable afterwards."""
        a = A()
        return await asyncio.to_thread(a.models.apply_suggested, model_id)

    # ------------------------------------------------------------------ projects
    @api.get("/api/projects")
    async def projects():
        rows = A().db.all("SELECT p.*, (SELECT COUNT(*) FROM chats c WHERE c.project_id=p.id AND c.archived=0) AS chat_count "
                          "FROM projects p WHERE archived=0 ORDER BY updated DESC")
        return {"projects": rows}

    @api.post("/api/projects")
    async def project_create(request: Request):
        a, data = A(), await body(request)
        pid = new_id("prj_")
        a.db.insert("projects", {"id": pid, "name": data.get("name") or "New project",
                                 "instructions": data.get("instructions", ""), "folders": data.get("folders") or [],
                                 "default_model": data.get("default_model"), "default_harness": data.get("default_harness"),
                                 "connectors": data.get("connectors") or [], "created": now(), "updated": now()})
        a.bus.publish("projects_changed")
        return a.db.get("projects", pid)

    @api.get("/api/projects/{pid}")
    async def project_get(pid: str):
        a = A()
        row = a.db.get("projects", pid)
        if not row:
            raise KeyError(pid)
        row["chats"] = a.db.all("SELECT id, title, updated, origin FROM chats WHERE project_id=? AND archived=0 "
                                "AND parent_chat_id IS NULL ORDER BY updated DESC", (pid,))
        row["memories"] = a.memory.list("project", pid)
        row["knowledge"] = a.knowledge.docs(pid)
        return row

    @api.put("/api/projects/{pid}")
    async def project_update(pid: str, request: Request):
        a, data = A(), await body(request)
        allowed = {k: v for k, v in data.items() if k in ("name", "instructions", "folders", "default_model",
                                                         "default_harness", "connectors", "memory_enabled", "archived",
                                                         "memory_mode")}
        for k in ("memory_enabled", "archived"):
            if k in allowed:
                allowed[k] = int(bool(allowed[k]))
        if "memory_mode" in allowed and allowed["memory_mode"] not in ("shared", "isolated"):
            raise ValueError("memory_mode is shared or isolated")
        if "notes" in data:
            a.memory.set_notes(pid, data["notes"] or "")
        allowed["updated"] = now()
        a.db.update("projects", pid, allowed)
        a.bus.publish("projects_changed")
        return a.db.get("projects", pid)

    @api.delete("/api/projects/{pid}")
    async def project_delete(pid: str):
        a = A()
        a.db.run("UPDATE chats SET project_id=NULL WHERE project_id=?", (pid,))
        a.db.run("DELETE FROM memories WHERE scope='project' AND scope_id=?", (pid,))
        a.knowledge.remove_project(pid)
        a.db.delete("projects", pid)
        a.bus.publish("projects_changed")
        return {"ok": True}

    # ------------------------------------------------------------------ knowledge files (2.4.0)
    @api.get("/api/projects/{pid}/knowledge")
    async def knowledge_list(pid: str):
        return {"docs": A().knowledge.docs(pid)}

    @api.post("/api/projects/{pid}/knowledge")
    async def knowledge_upload(pid: str, file: UploadFile = File(...)):
        a = A()
        if not a.db.get("projects", pid):
            raise KeyError(pid)
        tmp = a.paths.data / "tmp"
        tmp.mkdir(exist_ok=True)
        dest = tmp / (new_id("up_") + "-" + Path(file.filename or "file").name)
        size = 0
        with dest.open("wb") as f:
            while chunk := await file.read(1 << 20):
                size += len(chunk)
                if size > 200 * 2**20:
                    f.close()
                    dest.unlink(missing_ok=True)
                    raise ValueError("Knowledge files can be up to 200 MB")
                f.write(chunk)
        try:
            return a.knowledge.add_file(pid, dest, name=Path(file.filename or "file").name, move=True)
        finally:
            dest.unlink(missing_ok=True)

    @api.post("/api/projects/{pid}/knowledge/paths")
    async def knowledge_add_paths(pid: str, request: Request):
        """Files picked on this computer (the desktop app passes their paths): copied into the project."""
        a, data = A(), await body(request)
        if not a.db.get("projects", pid):
            raise KeyError(pid)
        added, errors = [], []
        for p in (data.get("paths") or [])[:50]:
            try:
                added.append(a.knowledge.add_file(pid, p))
            except (ValueError, OSError) as exc:
                errors.append(f"{Path(p).name}: {exc}")
        return {"added": added, "errors": errors}

    @api.delete("/api/knowledge/{doc_id}")
    async def knowledge_remove(doc_id: str):
        A().knowledge.remove(doc_id)
        return {"ok": True}

    @api.post("/api/knowledge/{doc_id}/reindex")
    async def knowledge_reindex(doc_id: str):
        A().knowledge.reindex(doc_id)
        return {"ok": True}

    # ------------------------------------------------------------------ search (2.4.0)
    @api.get("/api/search")
    async def search(q: str, project_id: str = "", limit: int = 20):
        """The sidebar's search: every chat (or one project's), by words and, with the search model, by meaning."""
        a = A()
        project = a.db.get("projects", project_id) if project_id else None
        return {"results": await a.knowledge.search_chats(q, project=project, k=min(50, limit), everything=True)}

    @api.get("/api/search/status")
    async def search_status():
        a = A()
        return {"model": a.embedder.status(), "reranker": a.reranker.status(), "index": a.knowledge.stats()}

    @api.post("/api/search/reranker")
    async def reranker_download():
        return A().reranker.download()

    @api.post("/api/search/reranker/cancel")
    async def reranker_cancel():
        A().reranker.cancel()
        return {"ok": True}

    @api.delete("/api/search/reranker")
    async def reranker_remove():
        a = A()
        await a.reranker.remove()
        return a.reranker.status()

    @api.post("/api/search/model")
    async def search_model_download():
        return A().embedder.download()

    @api.post("/api/search/model/cancel")
    async def search_model_cancel():
        A().embedder.cancel()
        return {"ok": True}

    @api.delete("/api/search/model")
    async def search_model_remove():
        a = A()
        await a.embedder.remove()
        return a.embedder.status()

    # ------------------------------------------------------------------ chats
    @api.get("/api/chats")
    async def chats(project_id: str = "", q: str = "", limit: int = 200):
        a = A()
        sql = ("SELECT id, project_id, title, model, harness, origin, pinned, updated FROM chats WHERE archived=0 "
               "AND parent_chat_id IS NULL AND COALESCE(origin, '') != 'eval'")   # evaluation chats: Settings
        params = []
        if project_id == "none":
            sql += " AND project_id IS NULL"
        elif project_id:
            sql += " AND project_id=?"
            params.append(project_id)
        if q:
            sql += " AND (title LIKE ? OR id IN (SELECT chat_id FROM messages WHERE content LIKE ?))"
            params += [f"%{q}%", f"%{q}%"]
        sql += " ORDER BY pinned DESC, updated DESC LIMIT ?"
        params.append(limit)
        rows = a.db.all(sql, params)
        running = {a.db.get("jobs", jid)["chat_id"] for jid in a.jobs.tasks if a.db.get("jobs", jid)}
        for r in rows:
            r["running"] = r["id"] in running
        return {"chats": rows}

    @api.post("/api/chats")
    async def chat_create(request: Request):
        data = await body(request)
        return A().create_chat(project_id=data.get("project_id"), title=data.get("title", ""),
                               model=data.get("model"), harness=data.get("harness"),
                               connectors=data.get("connectors"), folders=data.get("folders"),
                               thinking=data.get("thinking"))

    @api.post("/api/chats/{chat_id}/run/resume")
    async def run_resume(chat_id: str):
        """Continue this chat's stopped or cut-off run from its accepted steps."""
        return {"job_id": A().resume_run(chat_id)["id"]}

    @api.post("/api/chats/{chat_id}/run/dismiss")
    async def run_dismiss(chat_id: str):
        A().dismiss_run(chat_id)
        return {"ok": True}

    @api.get("/api/chats/{chat_id}")
    async def chat_get(chat_id: str):
        a = A()
        chat = a.db.get("chats", chat_id)
        if not chat:
            raise KeyError(chat_id)
        chat["messages"] = a.db.all("SELECT * FROM messages WHERE chat_id=? ORDER BY created, rowid", (chat_id,))
        chat["running_job"] = a.jobs.running_for_chat(chat_id)
        chat["pending_approvals"] = [{"approval_id": k, **{x: v.get(x) for x in ("tool", "label", "description")}}
                                     for k, v in a.approvals.items() if v["chat_id"] == chat_id]
        chat["auto_approve"] = bool(a.db.setting(f"chat_auto_approve:{chat_id}", False))
        chat["pending_approvals"] += [{"approval_id": k, "agent": v.get("agent"), "agent_chat_id": v["chat_id"],
                                       **{x: v.get(x) for x in ("tool", "label", "description")}}
                                      for k, v in a.approvals.items() if v.get("parent_chat_id") == chat_id]
        chat["memories"] = a.memory.list("chat", chat_id)
        chat["open_run"] = a.open_run(chat_id)       # a run that can be continued (2.7.0)
        try:
            chat["effective"] = a.effective_settings(chat)   # what the pickers show (2.26.0)
        except Exception as exc:
            a.log(f"effective settings for {chat_id}: {type(exc).__name__}: {exc}")
            chat["effective"] = None
        app_id = a.db.setting(f"chat_app:{chat_id}", None)       # 2.69.0: the app this chat works in
        chat["app"] = {"id": app_id, "name": a.apps.linked_name(chat_id)} if app_id and a.apps.linked_name(chat_id) else None
        chat["workspace"] = str(a.workspace(chat_id))
        chat["agents"] = a.db.all("SELECT id, title, agent_name, model, harness, updated FROM chats "
                                  "WHERE parent_chat_id=? ORDER BY created", (chat_id,))
        for ag in chat["agents"]:
            ag["running"] = bool(a.jobs.running_for_chat(ag["id"]))
        from .orchestrator import is_paused
        chat["paused"] = is_paused(a, chat_id)
        orch = a.orchestras.get(chat_id)
        if orch:                                   # a team is running: the board, for a page opened mid-run
            orch.publish()
            chat["orchestra"] = orch.step
        if chat.get("parent_chat_id"):
            parent = a.db.get("chats", chat["parent_chat_id"])
            chat["parent"] = {"id": parent["id"], "title": parent["title"]} if parent else None
        return chat

    @api.put("/api/chats/{chat_id}")
    async def chat_update(chat_id: str, request: Request):
        a, data = A(), await body(request)
        if "auto_approve" in data:
            a.db.set_setting(f"chat_auto_approve:{chat_id}", bool(data.pop("auto_approve")))
        allowed = {k: v for k, v in data.items() if k in ("title", "model", "harness", "connectors", "folders",
                                                         "thinking", "project_id", "pinned", "archived")}
        if "settings" in data:
            from .app_state import clean_limits
            allowed["settings"] = clean_limits(data["settings"])
        for k in ("thinking", "pinned", "archived"):
            if k in allowed:
                allowed[k] = int(bool(allowed[k]))
        if allowed:
            a.db.update("chats", chat_id, allowed)
        a.bus.publish("chats_changed")
        return await chat_get(chat_id)

    @api.delete("/api/chats/{chat_id}")
    async def chat_delete(chat_id: str):
        a = A()
        jid = a.jobs.running_for_chat(chat_id)
        if jid:
            a.jobs.cancel(jid)
        for child in a.db.all("SELECT id FROM chats WHERE parent_chat_id=?", (chat_id,)):
            await chat_delete(child["id"])
        a.db.run("DELETE FROM messages WHERE chat_id=?", (chat_id,))
        a.db.run("DELETE FROM memories WHERE scope='chat' AND scope_id=?", (chat_id,))
        a.db.delete("chats", chat_id)
        a.bus.publish("chats_changed")
        return {"ok": True}

    @api.post("/api/chats/{chat_id}/messages")
    async def chat_send(chat_id: str, request: Request):
        """mode: 'queue' (default) or 'steer' when the chat is busy. team: [{name, harness, model, task, limits}]
        to have a team of agents work on this message in parallel."""
        a, data = A(), await body(request)
        text = (data.get("text") or "").strip()
        if not text and not data.get("attachments"):
            raise ValueError("Type a message")
        team = [t for t in (data.get("team") or []) if isinstance(t, dict)][:int(a.db.setting("max_parallel_agents", 4)) * 2]
        if team:
            if a.jobs.running_for_chat(chat_id):
                raise ValueError("Wait for the current reply before starting a team")
            job = a.start_turn(chat_id, text, data.get("attachments") or [], payload={"team": team})
            return {"job_id": job["id"], "state": "started"}
        return a.post_message(chat_id, text, data.get("attachments") or [], data.get("mode") or "queue")

    @api.post("/api/chats/{chat_id}/messages/{message_id}/resend")
    async def chat_resend(chat_id: str, message_id: str):
        return A().resend(chat_id, message_id)

    @api.delete("/api/chats/{chat_id}/messages/{message_id}")
    async def chat_message_delete(chat_id: str, message_id: str):
        a = A()
        row = a.db.get("messages", message_id)
        if not row or row["chat_id"] != chat_id or row["role"] != "user" or \
                not ((row.get("meta") or {}).get("pending") or (row.get("meta") or {}).get("not_sent")):
            raise ValueError("Only queued or unsent messages can be removed")
        a.db.delete("messages", message_id)
        a.bus.publish("chat", chat_id=chat_id, type="message_deleted", message_id=message_id)
        return {"ok": True}

    @api.post("/api/chats/{chat_id}/retry")
    async def chat_retry(chat_id: str):
        a = A()
        rows = a.db.all("SELECT * FROM messages WHERE chat_id=? ORDER BY created, rowid", (chat_id,))
        last_user = next((r for r in reversed(rows) if r["role"] == "user"), None)
        if not last_user:
            raise ValueError("Nothing to retry")
        for r in rows[rows.index(last_user):]:
            a.db.delete("messages", r["id"])
        job = a.start_turn(chat_id, last_user["content"], (last_user.get("meta") or {}).get("attachments") or [])
        return {"job_id": job["id"]}

    @api.post("/api/chats/{chat_id}/stop")
    async def chat_stop(chat_id: str):
        a = A()
        jid = a.jobs.running_for_chat(chat_id)
        return {"stopped": a.jobs.cancel(jid) if jid else False}

    @api.post("/api/chats/{chat_id}/pause")
    async def chat_pause(chat_id: str, request: Request):
        """Pause a running agent (or a whole team) at its next step; its model is given back while it waits."""
        from .orchestrator import pause_chat
        data = await body(request)
        pause_chat(A(), chat_id, (data.get("reason") or "paused by you")[:200])
        return {"paused": True}

    @api.post("/api/chats/{chat_id}/resume")
    async def chat_resume(chat_id: str):
        from .orchestrator import resume_chat
        resume_chat(A(), chat_id)
        return {"paused": False}

    @api.post("/api/chats/{chat_id}/upload")
    async def chat_upload(chat_id: str, file: UploadFile = File(...)):
        a = A()
        folder = a.workspace(chat_id) / "uploads"
        folder.mkdir(exist_ok=True)
        name = Path(file.filename or "file").name
        dest = folder / name
        n = 1
        while dest.exists():
            dest = folder / f"{Path(name).stem}-{n}{Path(name).suffix}"
            n += 1
        size = 0
        with dest.open("wb") as f:
            while chunk := await file.read(1 << 20):
                size += len(chunk)
                if size > 500 * 2**20:
                    raise ValueError("Files up to 500 MB")
                f.write(chunk)
        textlike = (mimetypes.guess_type(name)[0] or "").startswith("text") or Path(name).suffix.lower() in (
            ".csv", ".md", ".json", ".txt", ".py", ".r", ".tsv", ".yaml", ".yml", ".sql", ".js", ".ts")
        return {"name": dest.name, "path": str(dest), "size": size, "inline": textlike and size <= 12000}

    @api.get("/api/chats/{chat_id}/files")
    async def chat_files(chat_id: str):
        root = A().workspace(chat_id)
        files = [{"path": str(p), "name": str(p.relative_to(root)), "size": p.stat().st_size}
                 for p in sorted(root.rglob("*")) if p.is_file() and not any(x.startswith(".") for x in p.relative_to(root).parts)]
        return {"root": str(root), "files": files[:500]}

    @api.get("/api/file")
    async def get_file(path: str):
        a = A()
        p = Path(path).resolve()
        roots = [a.paths.data.resolve()]
        for prj in a.db.all("SELECT folders_json FROM projects"):
            roots += [Path(f).resolve() for f in (prj["folders"] or [])]
        for c in a.db.all("SELECT folders_json FROM chats"):
            roots += [Path(f).resolve() for f in (c["folders"] or [])]
        if not any(p == r or r in p.parents for r in roots) or not p.is_file():
            raise KeyError(path)
        if p.name in ("secrets.json",) or p.suffix == ".sqlite3":
            raise KeyError(path)
        return FileResponse(p)

    @api.post("/api/approvals/{approval_id}")
    async def approve(approval_id: str, request: Request):
        data = await body(request)
        ap = A().approvals.get(approval_id)
        if not ap:
            raise KeyError(approval_id)
        if not ap["future"].done():
            ap["future"].set_result({"allow": bool(data.get("allow")), "always": bool(data.get("always"))})
        return {"ok": True}

    # ------------------------------------------------------------------ memory
    @api.get("/api/memory")
    async def memory_list(scope: str = "", scope_id: str = None):
        a = A()
        rows = a.memory.list(scope or None, scope_id)
        names = {p["id"]: p["name"] for p in a.db.all("SELECT id, name FROM projects")}
        chats_ = {c["id"]: c["title"] for c in a.db.all("SELECT id, title FROM chats")}
        hnames = {h["id"]: h["name"] for h in a.harnesses.all()}
        for r in rows:
            r["scope_name"] = names.get(r["scope_id"]) or chats_.get(r["scope_id"]) or hnames.get(r["scope_id"]) or ""
        return {"memories": rows, "enabled": a.db.setting("memory_enabled", True),
                "learn": a.db.setting("learn_enabled", True)}

    @api.post("/api/memory")
    async def memory_add(request: Request):
        data = await body(request)
        row, _ = A().memory.add(data.get("scope", "global"), data["text"], data.get("scope_id", ""),
                                data.get("kind", "fact"), "user")
        return row

    @api.put("/api/memory/{mid}")
    async def memory_update(mid: str, request: Request):
        return A().memory.update(mid, await body(request))

    @api.delete("/api/memory/{mid}")
    async def memory_delete(mid: str):
        A().memory.delete(mid)
        return {"ok": True}

    @api.post("/api/memory/learn/{chat_id}")
    async def memory_learn(chat_id: str):
        saved = await A().memory.learn(chat_id)
        return {"saved": saved}

    # ------------------------------------------------------------------ skills
    @api.get("/api/skills")
    async def skills():
        a = A()
        return {"skills": a.skills.all(),
                "suggestions": a.db.all("SELECT * FROM skill_suggestions WHERE status='open' ORDER BY created DESC")}

    @api.get("/api/skills/{skill_id:path}/detail")
    async def skill_get(skill_id: str):
        s = A().skills.get(skill_id)
        if not s:
            raise KeyError(skill_id)
        return s

    @api.get("/api/skills/{skill_id:path}/file")
    async def skill_file(skill_id: str, path: str):
        """2.71.0: a file a skill's instructions link to (references/…, scripts/…)."""
        return A().skills.file(skill_id, path)

    @api.put("/api/skills/{skill_id:path}/file")
    async def skill_file_save(skill_id: str, path: str, request: Request):
        a = A()
        out = a.skills.save_file(skill_id, path, (await body(request)).get("text", ""))
        a.bus.publish("skills_changed")
        return out

    @api.post("/api/skills")
    async def skill_create(request: Request):
        a, data = A(), await body(request)
        s = a.skills.save(data["name"], data.get("description", ""), data.get("body", ""))
        a.bus.publish("skills_changed")
        return s

    @api.put("/api/skills/{skill_id:path}/raw")
    async def skill_save(skill_id: str, request: Request):
        a = A()
        s = a.skills.save_raw(skill_id, (await body(request))["raw"])
        a.bus.publish("skills_changed")
        return s

    @api.put("/api/skills/{skill_id:path}/enabled")
    async def skill_enable(skill_id: str, request: Request):
        A().db.set_item_enabled("skill", skill_id, (await body(request)).get("enabled", True))
        return {"ok": True}

    @api.post("/api/skills/{skill_id:path}/copy")
    async def skill_copy(skill_id: str):
        return A().skills.copy_to_user(skill_id)

    @api.delete("/api/skills/{skill_id:path}/delete")
    async def skill_delete(skill_id: str):
        A().skills.delete(skill_id)
        return {"ok": True}

    @api.post("/api/skills-upload")
    async def skill_upload(file: UploadFile = File(...), replace: bool = False):
        a = A()
        out = await asyncio.to_thread(a.skills.install_upload, file.filename or "skill.md", await file.read(), replace)
        a.bus.publish("skills_changed")
        return out

    @api.get("/api/skills-found")
    async def skills_found():
        """Skills of other apps on this computer (2.56.0)."""
        return {"skills": await asyncio.to_thread(A().skills.found)}

    @api.post("/api/skills-import")
    async def skills_import(request: Request):
        """Bring in folders on this computer: {"folders": [...], "replace": false}."""
        a, data = A(), await body(request)
        added, skipped = [], []
        for folder in (data.get("folders") or [])[:200]:
            try:
                got = await asyncio.to_thread(a.skills.install_folder, folder, bool(data.get("replace")))
                added += got["added"]
                skipped += got["skipped"]
            except ValueError as exc:
                skipped.append(str(exc))
        a.bus.publish("skills_changed")
        if not added:
            raise ValueError("; ".join(skipped) or "Choose a folder first")
        return {"added": added, "skipped": skipped}

    @api.post("/api/skills/{skill_id:path}/reset")
    async def skill_reset(skill_id: str):
        a = A()
        s = a.skills.reset(skill_id)
        a.bus.publish("skills_changed")
        return s

    @api.post("/api/skill-suggestions/{sid}/{action}")
    async def skill_suggestion(sid: str, action: str):
        a = A()
        sug = a.db.get("skill_suggestions", sid)
        if not sug:
            raise KeyError(sid)
        if action == "apply":
            skill = a.skills.get(sug["skill"])
            if not skill:
                raise ValueError("That skill no longer exists")
            body_text = skill["body"].rstrip()
            if "## Learned adjustments" not in body_text:
                body_text += "\n\n## Learned adjustments"
            body_text += f"\n- {sug['suggestion']}"
            a.skills.save(skill["name"], skill["description"], body_text, skill_id=a.skills.own(skill["id"]))
        a.db.update("skill_suggestions", sid, {"status": "applied" if action == "apply" else "dismissed"})
        a.bus.publish("skills_changed")
        return {"ok": True}

    # ------------------------------------------------------------------ harnesses
    @api.get("/api/harnesses")
    async def harnesses():
        return {"harnesses": A().harnesses.all(made=True), "default": A().harnesses.default_id()}

    @api.get("/api/harnesses/{hid:path}/detail")
    async def harness_get(hid: str):
        h = A().harnesses.get(hid)
        if not h:
            raise KeyError(hid)
        h["lessons"] = A().memory.list("harness", hid)
        return h

    @api.post("/api/harnesses")
    async def harness_create(request: Request):
        data = await body(request)
        return A().harnesses.save(data["spec"], data.get("prompt"))

    @api.put("/api/harnesses/{hid:path}/spec")
    async def harness_update(hid: str, request: Request):
        a, data = A(), await body(request)
        h = a.harnesses.update(hid, data.get("spec", {}), data.get("prompt"))
        a.bus.publish("harnesses_changed")
        return h

    @api.post("/api/harnesses/{hid:path}/reset")
    async def harness_reset(hid: str):
        a = A()
        h = a.harnesses.reset(hid)
        a.bus.publish("harnesses_changed")
        return h

    @api.post("/api/harnesses/{hid:path}/keep")
    async def harness_keep(hid: str):
        a = A()
        h = a.harnesses.keep(hid)
        a.bus.publish("harnesses_changed")
        return h

    @api.put("/api/harnesses/{hid:path}/enabled")
    async def harness_enable(hid: str, request: Request):
        A().db.set_item_enabled("harness", hid, (await body(request)).get("enabled", True))
        return {"ok": True}

    @api.post("/api/harnesses/{hid:path}/copy")
    async def harness_copy(hid: str):
        return A().harnesses.copy_to_user(hid)

    @api.delete("/api/harnesses/{hid:path}/delete")
    async def harness_delete(hid: str):
        A().harnesses.delete(hid)
        return {"ok": True}

    @api.post("/api/harnesses-upload")
    async def harness_upload(file: UploadFile = File(...)):
        return A().harnesses.install_upload(file.filename or "harness.json", await file.read())

    # ------------------------------------------------------------------ plugins
    @api.get("/api/plugins")
    async def plugins():
        a = A()
        rows = []
        for p in a.plugins.all():
            item = {k: v for k, v in p.items()}
            if not p.get("error"):
                item["values"] = a.plugins.settings(p)
                item["skills"] = [s for s in a.skills.all() if s["plugin"] == p["id"]]
                item["harness_list"] = [h for h in a.harnesses.all() if h["plugin"] == p["id"]]
            rows.append(item)
        return {"plugins": rows}

    @api.put("/api/plugins/{pid}/enabled")
    async def plugin_enable(pid: str, request: Request):
        A().plugins.set_enabled(pid, (await body(request)).get("enabled", True))
        return {"ok": True}

    @api.put("/api/plugins/{pid}/settings")
    async def plugin_settings(pid: str, request: Request):
        a = A()
        values = a.plugins.save_settings(pid, await body(request))
        for c in a.plugins.get(pid).get("connectors", []):
            await a.connectors.reset(f"{pid}:{c['id']}")
        return values

    @api.post("/api/plugins/{pid}/setup")
    async def plugin_setup(pid: str):
        return await A().plugins.run_setup(pid)

    @api.post("/api/plugins/{pid}/actions/{action_id}")
    async def plugin_action(pid: str, action_id: str):
        a = A()
        plugin = a.plugins.get(pid)
        action = next((x for x in plugin.get("actions", []) if x["id"] == action_id), None)
        if not action:
            raise KeyError(action_id)

        async def go(row):
            out = await a.plugins.run_script(pid, action["run"], action.get("args", []), timeout=3600,
                                             on_line=lambda line: (a.jobs.log(row["id"], line),
                                                                   a.jobs.progress(row["id"], line[-160:])))
            if out["code"] != 0:
                raise RuntimeError((out["output"] or "failed")[-400:])
            return {"output": out["output"][-4000:], "result": out["result"]}
        job = a.jobs.create("action", f"{plugin['name']}: {action['label']}", go, notify=True)
        return {"job_id": job["id"]}

    @api.delete("/api/plugins/{pid}")
    async def plugin_delete(pid: str):
        A().plugins.uninstall(pid)
        return {"ok": True}

    @api.post("/api/plugins-upload")
    async def plugin_upload(file: UploadFile = File(...)):
        return A().plugins.install_zip(await file.read())

    @api.post("/api/plugins-create")
    async def plugin_create(request: Request):
        a, data = A(), await body(request)
        conns = [c for c in a.connectors.all() if c["id"] in (data.get("connectors") or []) and c["source"] == "user"]
        return a.plugins.create(data["name"], data.get("description", ""), data.get("skills") or [],
                                data.get("harnesses") or [], skills_mgr=a.skills, harness_mgr=a.harnesses,
                                db_connectors=conns)

    @api.get("/api/plugins/{pid}/export")
    async def plugin_export(pid: str):
        path = A().plugins.export_zip(pid)
        return FileResponse(path, filename=path.name)

    # ------------------------------------------------------------------ connectors
    @api.get("/api/connectors")
    async def connectors():
        from .mcp import PRESETS
        a = A()
        rows = a.connectors.all()
        for r in rows:
            r["approval"] = a.connectors.approval_mode(r)
        return {"connectors": rows, "presets": PRESETS}

    @api.post("/api/connectors")
    async def connector_create(request: Request):
        return A().connectors.create(await body(request))

    # MCP servers as other apps describe them (2.10.0): look at what is on this computer, take a configuration
    # over (pasted text, or servers picked from an app's file), and hand KimiLM's own on
    @api.get("/api/connectors-found")
    async def connectors_found():
        from .mcp_config import find_configs, masked
        found = await asyncio.to_thread(find_configs)
        return {"found": [{**f, "servers": [masked(s) for s in f["servers"]]} for f in found]}

    @api.post("/api/connectors-preview")
    async def connectors_preview(request: Request):
        """What a pasted configuration contains, before anything is added."""
        from .mcp_config import masked, parse
        return {"servers": [masked(s) for s in parse((await body(request)).get("text") or "")]}

    @api.post("/api/connectors-import")
    async def connectors_import(request: Request):
        """{text} = a pasted configuration; {path, app, names} = servers of an app found on this computer (the
        file is read again here, so its secrets never pass through the window)."""
        from .mcp_config import find_configs, parse
        data = await body(request)
        if data.get("path"):
            found = await asyncio.to_thread(find_configs)
            group = next((f for f in found if f["path"] == data["path"] and f["app"] == data.get("app")), None)
            if not group:
                raise ValueError("That configuration file is not there any more")
            entries = group["servers"]
        else:
            entries = parse(data.get("text") or "")
        names = data.get("names")
        if names:
            entries = [e for e in entries if e["name"] in names]
        if not entries:
            raise ValueError("Nothing to add")
        return A().connectors.import_servers(entries)

    @api.get("/api/connectors-export")
    async def connectors_export(ids: str = ""):
        return A().connectors.export_config([i for i in ids.split(",") if i] or None)

    @api.post("/api/connectors/{cid:path}/signout")
    async def connector_signout(cid: str):
        await A().connectors.sign_out(cid)
        return {"ok": True}

    @api.post("/api/connectors/{cid:path}/prompt")
    async def connector_prompt(cid: str, request: Request):
        """A prompt the server offers, filled in with the given arguments: text to send in a chat."""
        data = await body(request)
        return {"text": await A().connectors.prompt(cid, data.get("name") or "", data.get("arguments") or {})}

    @api.get("/api/connectors/{cid:path}/resource")
    async def connector_resource(cid: str, uri: str):
        return {"text": await A().connectors.read_resource(cid, uri)}

    @api.put("/api/connectors/{cid:path}/config")
    async def connector_update(cid: str, request: Request):
        return await A().connectors.update(cid, await body(request))

    @api.delete("/api/connectors/{cid:path}/delete")
    async def connector_delete(cid: str):
        await A().connectors.delete(cid)
        return {"ok": True}

    @api.post("/api/connectors/{cid:path}/test")
    async def connector_test(cid: str):
        try:
            return await A().connectors.test(cid)
        except Exception as exc:
            return {"ok": False, "error": f"{type(exc).__name__}: {str(exc)[:400]}"}

    # ------------------------------------------------------------------ schedules
    @api.get("/api/schedules")
    async def schedules():
        return {"schedules": A().scheduler.list()}

    @api.post("/api/schedules/parse")
    async def schedule_parse(request: Request):
        from .scheduler import describe, next_after, parse_when
        cron = parse_when((await body(request)).get("when", ""))
        return {"cron": cron, "when": describe(cron), "next": next_after(cron).isoformat(timespec="minutes")}

    @api.post("/api/schedules")
    async def schedule_create(request: Request):
        return A().scheduler.create(await body(request))

    @api.put("/api/schedules/{sid}")
    async def schedule_update(sid: str, request: Request):
        return A().scheduler.update(sid, await body(request))

    @api.delete("/api/schedules/{sid}")
    async def schedule_delete(sid: str):
        A().scheduler.delete(sid)
        return {"ok": True}

    # 2.53.0: the program a scheduled task keeps for its runs (Scheduler.routine)
    @api.get("/api/schedules/{sid}/routine")
    async def schedule_routine(sid: str):
        routine = A().scheduler.routine(sid, any_state=True)
        if not routine:
            raise KeyError(sid)
        return routine

    @api.put("/api/schedules/{sid}/routine")
    async def schedule_routine_set(sid: str, request: Request):
        return A().scheduler.enable_routine(sid, bool((await body(request)).get("enabled", True))) or {}

    @api.delete("/api/schedules/{sid}/routine")
    async def schedule_routine_forget(sid: str):
        A().scheduler.forget_routine(sid, "removed by the user")
        return {"ok": True}

    @api.post("/api/schedules/{sid}/run")
    async def schedule_run(sid: str):
        job = A().scheduler.run_now(sid)
        return {"job_id": job["id"], "chat_id": job["chat_id"]}

    # ------------------------------------------------------------------ trigger tasks (2.58.0)
    @api.get("/api/triggers")
    async def triggers_list():
        from . import triggers as t
        return {"triggers": A().triggers.list(), "kinds": t.KINDS, "modes": t.MODES, "metrics": t.METRICS,
                "outside": t.OUTSIDE, "least": t.LEAST, "usual": t.USUAL}

    @api.post("/api/triggers/plan")
    async def triggers_plan(request: Request):
        """A sentence → a proposed trigger task: what starts it, the work, the team, the permissions."""
        from .missions import ALLOWABLE, plan_setup
        data = await body(request)
        return {"setup": await plan_setup(A(), data.get("text"), trigger=True, model=data.get("model")), "allowable": ALLOWABLE}

    @api.post("/api/triggers/try")
    async def triggers_try(request: Request):
        """What a trigger sees now. Nothing is remembered and nothing starts."""
        data = await body(request)
        return await A().triggers.try_out(data.get("trigger"), data.get("id"))

    @api.get("/api/triggers/tools")
    async def triggers_tools(connector: str):
        """The tools of a service that can be asked again and again: the ones that change nothing."""
        rows = await A().connectors.list_tools(connector)
        return {"tools": [{"name": r["name"], "description": r["description"][:200], "parameters": r["parameters"]}
                          for r in rows if r["readonly"]]}

    async def trigger_values(data):
        if not isinstance(data.get("trigger"), dict):
            raise ValueError("Say what starts the task")
        from .triggers import clean
        await A().triggers.check_connector(clean(data["trigger"], A()))
        return data

    @api.post("/api/triggers")
    async def triggers_create(request: Request):
        return A().scheduler.create(await trigger_values(await body(request)))

    @api.put("/api/triggers/{sid}")
    async def triggers_update(sid: str, request: Request):
        a, data = A(), await body(request)
        row = a.db.get("schedules", sid)
        if not row or not row.get("trigger"):
            raise KeyError(sid)
        if data.get("trigger"):
            data["trigger"] = {**row["trigger"], **data["trigger"]} if data["trigger"].get("type", row["trigger"]["type"]) == \
                row["trigger"]["type"] else data["trigger"]
            await trigger_values(data)
        return a.scheduler.update(sid, data)

    @api.delete("/api/triggers/{sid}")
    async def triggers_delete(sid: str):
        A().scheduler.delete(sid)
        return {"ok": True}

    @api.post("/api/triggers/{sid}/run")
    async def triggers_run(sid: str):
        job = A().scheduler.run_now(sid)
        return {"job_id": job["id"], "chat_id": job["chat_id"]}

    @api.get("/api/triggers/{sid}/events")
    async def triggers_events(sid: str, limit: int = 100):
        return {"events": A().triggers.events(sid, limit)}

    @api.post("/api/triggers/{sid}/events/{eid}/again")
    async def triggers_again(sid: str, eid: str):
        return {"event": A().triggers.again(sid, eid)}

    @api.delete("/api/triggers/{sid}/events")
    async def triggers_clear(sid: str):
        A().triggers.drop_waiting(sid)
        return {"ok": True}

    @api.get("/api/triggers/{sid}/address")
    async def triggers_address(sid: str):
        a = A()
        if ((a.db.get("schedules", sid) or {}).get("trigger") or {}).get("type") != "webhook":
            raise KeyError(sid)
        return {"address": a.triggers.address(sid), "secret": a.triggers.secret(sid), "answers": a.devapi.enabled}

    @api.post("/api/triggers/{sid}/address")
    async def triggers_new_secret(sid: str):
        a = A()
        if ((a.db.get("schedules", sid) or {}).get("trigger") or {}).get("type") != "webhook":
            raise KeyError(sid)
        return {"address": a.triggers.address(sid), "secret": a.triggers.secret(sid, renew=True), "answers": a.devapi.enabled}

    # ------------------------------------------------------------------ jobs
    @api.get("/api/jobs")
    async def jobs(status: str = "", kinds: str = "", limit: int = 150):
        """Everything that works or worked in the background: chats, scheduled and long tasks, pictures, sound, video,
        downloads and installs. `kinds` narrows it (comma-separated)."""
        a = A()
        rows = a.jobs.list(limit=max(1, min(500, limit)), status=status or None,
                           kinds=[k for k in kinds.split(",") if k] or None)
        open_evals = {r["id"] for r in a.evals.list(limit=50) if r.get("can_continue")}
        for r in rows:                       # 2.26.0: a stopped evaluation can be continued from Activity too
            if r.get("kind") == "eval" and r["id"] not in a.jobs.tasks:
                r["eval_id"] = (r.get("payload") or {}).get("eval")
                r["can_continue"] = r["eval_id"] in open_evals
        return {"jobs": rows, "running": len(a.jobs.tasks)}

    @api.get("/api/jobs/{job_id}")
    async def job_get(job_id: str):
        row = A().jobs.get(job_id)
        if not row:
            raise KeyError(job_id)
        return row

    @api.delete("/api/jobs/{job_id}")
    async def job_forget(job_id: str):
        return {"forgotten": A().jobs.forget(job_id)}

    @api.post("/api/jobs/{job_id}/cancel")
    async def job_cancel(job_id: str):
        return {"cancelled": A().jobs.cancel(job_id)}

    # a task that is one piece of media work on this computer can be paused where it is and continued (2.17.0)
    @api.post("/api/jobs/{job_id}/pause")
    async def job_pause(job_id: str):
        return {"paused": A().jobs.pause(job_id)}

    @api.post("/api/jobs/{job_id}/resume")
    async def job_resume(job_id: str):
        return {"resumed": A().jobs.resume(job_id)}

    # ------------------------------------------------------------------ the window's files
    ui_dir = os.environ.get("KIMILM_UI_DIR")
    if ui_dir and Path(ui_dir).exists():
        root = Path(ui_dir).resolve()

        @api.get("/{path:path}")
        async def ui(path: str):
            target = (root / path).resolve()
            if path and target.is_file() and root in target.parents:
                return FileResponse(target)
            return FileResponse(root / "index.html")

    return api
