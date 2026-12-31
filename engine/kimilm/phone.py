"""KimiLM on a phone (2.62.0): a small page of its own on the home network, for a phone that was paired.

The window's API stays where it is, on this computer only. This is another server, off until switched on, that can do
little: list and read chats, send a message, stop a reply, answer an approval, and see what is running. It has no way
to files, settings, models or keys.

2.66.0: and it is one of Kimi's ears and mouths. `/talk` is the same conversation as in the window (live.py), one at a
time wherever it is held; music, speech, podcasts from pasted text and notes from the phone's microphone are asked for
here and made there. Only recordings of the library can be heard, by their id: a phone never names a file.

How a phone comes in. The connection is encrypted with a certificate made here at first use (the phone warns once
that nobody vouches for it: its fingerprint is shown beside the code to compare). In Settings a code is made, good for one phone and
five minutes, shown as a QR picture; it is after the # of the address, which browsers do not send. The phone gives
the code and gets a key of its own in a cookie that scripts cannot read; here only the key's hash is kept. A phone
can be removed at any time. Five wrong codes and the code is gone.

A page elsewhere cannot use a paired phone's cookie (SameSite, and the Origin is checked), and a name that was pointed
at this computer's address is refused (the Host must be an address or end in .local). Moving a real device, and what always asks,
is approved on the computer, not here.

2.68.0: and an eye. While an app in the window asks for it (Kimi Lab scanning an object), a paired phone can send
pictures from its camera, one after another; only the newest is kept, in memory, and nothing when nobody asks."""
import asyncio
import hashlib
import hmac
import ipaddress
import json
import os
import secrets
import socket
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .db import now

PORT = 48320
CODE_SECONDS, WRONG_MOST = 300, 5
LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
COOKIE = "kimi_phone"
PAGE = Path(__file__).with_name("phone.html")
SCRIPTS = {"face.js": Path(__file__).with_name("faces") / "face.js", "talk.js": Path(__file__).with_name("phone_talk.js"), "mic.js": Path(__file__).with_name("phone_mic.js"), "scan.js": Path(__file__).with_name("phone_scan.js")}
FRAME_MOST = 3 * 2**20                                    # one picture from the camera
HEAR_MOST = 40 * 2**20                                    # a note from the microphone: over an hour


def addresses():
    """This computer's addresses on private networks, the one used for the way out first."""
    if os.environ.get("KIMILM_PHONE_ADDRESS"):            # tests, or a computer with an address of its own kind
        return [os.environ["KIMILM_PHONE_ADDRESS"]]
    found = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))                  # nothing is sent: it only asks which address would be used
            found.append(s.getsockname()[0])
    except OSError:
        pass
    try:
        import psutil
        found += [a.address for rows in psutil.net_if_addrs().values() for a in rows if a.family == socket.AF_INET]
    except Exception:                                    # noqa: BLE001
        pass
    out = []
    for a in dict.fromkeys(found):
        ip = ipaddress.ip_address(a)
        if ip.is_private and not ip.is_loopback and not ip.is_link_local:
            out.append(a)
    return out


def certificate(folder):
    """(certificate file, key file, fingerprint), made at first use and kept for about two years."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
    folder.mkdir(parents=True, exist_ok=True)
    crt, key = folder / "cert.pem", folder / "key.pem"
    if crt.exists() and key.exists():
        try:
            c = x509.load_pem_x509_certificate(crt.read_bytes())
            if c.not_valid_after_utc > datetime.now(timezone.utc) + timedelta(days=3):
                return crt, key, c.fingerprint(hashes.SHA256()).hex(":").upper()
        except ValueError:
            pass
    private = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "KimiLM on this computer")])
    start = datetime.now(timezone.utc) - timedelta(days=1)
    names = [x509.DNSName("kimilm.local"), *[x509.IPAddress(ipaddress.ip_address(a)) for a in addresses()]]
    c = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(private.public_key())
         .serial_number(x509.random_serial_number()).not_valid_before(start).not_valid_after(start + timedelta(days=800))
         .add_extension(x509.SubjectAlternativeName(names), critical=False)
         .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
         .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
         .sign(private, hashes.SHA256()))
    fd = os.open(key, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)      # for this user only
    with os.fdopen(fd, "wb") as f:
        f.write(private.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    crt.write_bytes(c.public_bytes(serialization.Encoding.PEM))
    return crt, key, c.fingerprint(hashes.SHA256()).hex(":").upper()


def hashed(key):
    return hashlib.sha256(key.encode()).hexdigest()


class Phone:
    def __init__(self, app):
        self.app, self.db = app, app.db
        self.server = self.task = None
        self.error, self.print, self.code, self.wrong = "", "", None, 0
        self.leaving = None
        self.wants = None                                 # 2.68.0: {app, say, frame, n, until}: an app is looking through a phone
        self.loose = {}                                   # sounds a talk on the phone may hear that are not in the library: id → file

    @property
    def enabled(self):
        return bool(self.db.setting("phone_enabled", False))

    @property
    def port(self):
        return int(self.db.setting("phone_port", PORT) or PORT)

    def phones(self):
        return self.db.setting("phones", []) or []

    def status(self):
        return {"enabled": self.enabled, "running": bool(self.task and not self.task.done() and self.server and self.server.started), "error": self.error,
                "port": self.port, "addresses": addresses(), "fingerprint": self.print,
                "phones": [{k: p.get(k) for k in ("id", "name", "added", "seen")} for p in self.phones()]}

    # ---------------------------------------------------------------- pairing
    def new_code(self):
        if not self.task or self.task.done():
            raise ValueError("Switch the phone page on first")
        where = addresses()
        if not where:
            raise ValueError("This computer is on no home network now")
        import segno
        code = "".join(secrets.choice(LETTERS) for _ in range(10))
        self.code, self.wrong = {"code": code, "until": time.time() + CODE_SECONDS}, 0
        url = f"https://{where[0]}:{self.port}/#{code}"
        return {"url": url, "code": code, "seconds": CODE_SECONDS, "fingerprint": self.print, "addresses": where,
                "qr": segno.make(url, error="m").svg_inline(scale=5, border=2, dark="#2B211B", light="#FFFFFF")}

    def pair(self, code, name):
        c = self.code
        if not c or time.time() > c["until"]:
            self.code = None
            raise PermissionError("This code is used up or too old. Make a new one on the computer.")
        if not hmac.compare_digest(str(code or "").strip().upper().encode(), c["code"].encode()):
            self.wrong += 1
            if self.wrong >= WRONG_MOST:
                self.code = None
            raise PermissionError("That is not the code.")
        self.code = None
        key = secrets.token_urlsafe(32)
        row = {"id": secrets.token_hex(4), "name": str(name or "Phone").strip()[:40] or "Phone", "added": now(), "seen": now(), "key": hashed(key)}
        self.db.set_setting("phones", [*self.phones(), row])
        self.app.bus.publish("phones_changed")
        self.app.bus.publish("notify", title="A phone was paired", level="info", body=f"{row['name']} can now read and write your chats, talk with Kimi and make recordings. Remove it in Settings → Phone.")
        return key

    def who(self, key):
        if not key:
            return None
        h = hashed(key)
        return next((p for p in self.phones() if hmac.compare_digest(p["key"], h)), None)

    def remove(self, phone_id):
        talk = self.app.live.session                      # a phone that is taken away stops talking at once
        if talk and talk.phone == phone_id:
            asyncio.ensure_future(talk.close("This phone was unpaired"))
        self.db.set_setting("phones", [p for p in self.phones() if p["id"] != phone_id])
        self.app.bus.publish("phones_changed")

    # ---------------------------------------------------------------- what a phone may see and do
    def asks(self, chat_id=None):
        out = []
        for key, a in self.app.approvals.items():
            home = a.get("parent_chat_id") or a.get("chat_id")
            if chat_id in (None, home):
                out.append({"id": key, "chat_id": home, "what": str(a.get("description") or a.get("label") or "")[:500],
                            "here": not a.get("always_asks")})
        return out

    def overview(self):
        rows = self.db.all("SELECT id, title, updated, origin FROM chats WHERE archived=0 AND parent_chat_id IS NULL AND COALESCE(origin, '') != 'eval' "
                           "ORDER BY pinned DESC, updated DESC LIMIT 60")
        for r in rows:
            r["running"] = bool(self.app.jobs.running_for_chat(r["id"]))
        jobs = [{"id": j["id"], "title": j["title"], "kind": j["kind"], "status": j["status"], "chat_id": j.get("chat_id")} for j in self.app.jobs.list(limit=20, status="active")]
        return {"chats": rows, "jobs": jobs, "asks": self.asks(), "scan": (self.wanted() or {}).get("app")}

    def chat(self, chat_id):
        chat = self.db.get("chats", chat_id)
        if not chat or chat.get("archived"):
            raise KeyError(chat_id)
        rows = self.db.all("SELECT id, role, content, meta_json, created FROM messages WHERE chat_id=? ORDER BY created DESC, rowid DESC LIMIT 60", (chat_id,))[::-1]
        return {"id": chat_id, "title": chat.get("title") or "New chat", "running": bool(self.app.jobs.running_for_chat(chat_id)), "asks": self.asks(chat_id),
                "messages": [{"id": m["id"], "role": m["role"], "text": m["content"][:20000], "steps": len([s for s in (m.get("meta") or {}).get("steps", []) if s.get("type") == "tool"]),
                              "error": (m.get("meta") or {}).get("error"), "stopped": bool((m.get("meta") or {}).get("stopped"))} for m in rows]}

    def send(self, chat_id, text):
        text = str(text or "").strip()[:20000]
        if not text:
            raise ValueError("Type a message")
        if chat_id:
            chat = self.db.get("chats", chat_id)
            if not chat or chat.get("archived"):
                raise KeyError(chat_id)
        else:
            chat = self.app.create_chat()
        self.app.post_message(chat["id"], text)
        return {"chat_id": chat["id"]}

    def answer(self, approval_id, allow):
        ap = self.app.approvals.get(approval_id)
        if not ap:
            raise KeyError(approval_id)
        if allow and ap.get("always_asks"):
            raise PermissionError("This one is approved on the computer.")
        if not ap["future"].done():
            ap["future"].set_result({"allow": bool(allow), "always": False})

    # ---------------------------------------------------------------- the camera (2.68.0)
    def scan(self, data):
        if data.get("on"):
            if not self.enabled or not self.task or self.task.done():
                raise ValueError("Switch on the phone page first: KimiLM, Settings, Phone. Then pair your phone there.")
            if not self.phones():
                raise ValueError("Pair your phone first: KimiLM, Settings, Phone, Pair a phone.")
            self.wants = {"app": str(data.get("app") or "An app")[:60], "say": "", "frame": None, "n": 0, "until": time.time() + 1800}
            self.app.bus.publish("phone_scan", on=True)
            return {"how": f"On {self.phones()[-1]['name']}, open KimiLM's page and press Scan."}
        if not self.wants:
            return {"ok": True}
        if data.get("on") is False:
            self.wants = None
            self.app.bus.publish("phone_scan", on=False)
        elif "say" in data:
            self.wants["say"] = str(data["say"] or "")[:200]
        return {"ok": True}

    def wanted(self):
        if self.wants and time.time() > self.wants["until"]:
            self.wants = None
        return self.wants

    def frame(self, data):
        w = self.wanted()
        if not w:
            return {"on": False}
        if data[:3] != b"\xff\xd8\xff":
            raise ValueError("That is no picture")
        w["frame"], w["n"] = data, w["n"] + 1
        self.app.bus.publish("phone_frame", n=w["n"])
        return {"on": True, "say": w["say"]}

    def picture(self):
        w = self.wanted()
        if not w or not w["frame"]:
            raise KeyError("frame")
        return w["frame"]

    # ---------------------------------------------------------------- sound (2.66.0)
    def audio(self):
        a, sound = self.app, self.app.sound
        can, live = sound.can(), a.live.status()
        rows = self.db.all("SELECT * FROM media WHERE kind='audio' OR (kind='video' AND model='kimi-face') ORDER BY created DESC LIMIT 40")
        jobs = [{**{k: j.get(k) for k in ("id", "what", "state", "text", "title", "error")},
                 "words": ((j.get("result") or {}).get("text") or "")[:20000] if j["what"] == "transcribe" else ""}
                for j in list(sound.jobs.values())[-6:][::-1] if j["state"] != "done" or j["what"] == "transcribe"]
        return {"talk": live["ready"], "face": live["face"], "can": {k: bool(can.get(k)) for k in ("music", "tts", "stt")}, "writer": bool(a.router.pick("worker")[0]),
                "voices": [{k: v.get(k) for k in ("id", "name", "language")} for v in sound.voices() if v["ready"]] if can.get("tts") else [],
                "voice": (live["voice"] or {}).get("id"), "jobs": jobs,
                "recordings": [{"id": r["id"], "kind": r["kind"], "created": r["created"], "title": str((r.get("params") or {}).get("title") or r.get("prompt") or Path(r["path"]).stem)[:140]}
                               for r in rows if Path(r["path"]).is_file()]}

    def make(self, data):
        """Only what the phone's page asks for, field by field: nothing here takes the name of a file."""
        kind, text = data.get("kind"), str(data.get("text") or "").strip()[:60000]
        if kind == "speak" and text:
            job = {"text": text[:20000], "voice": str(data.get("voice") or "") or None}
        elif kind == "music" and str(data.get("prompt") or "").strip():
            job = {"prompt": str(data["prompt"]).strip()[:2000], "seconds": max(10, min(240, int(data.get("seconds") or 30))), "instrumental": bool(data.get("instrumental"))}
        elif kind == "podcast" and text:
            job = {"text": text, "minutes": max(1, min(20, float(data.get("minutes") or 5))), "style": "narration" if data.get("style") == "narration" else "conversation"}
        else:
            raise ValueError({"speak": "Write what should be said", "music": "Describe the music", "podcast": "Paste the text"}.get(kind, "The phone cannot ask for that"))
        return {"id": self.app.sound.start_job(kind, job)["id"]}

    def hear(self, data, kind):
        ext = {"audio/webm": ".webm", "audio/mp4": ".m4a", "audio/ogg": ".ogg", "audio/mpeg": ".mp3", "audio/aac": ".aac", "video/webm": ".webm", "video/mp4": ".m4a"}.get(kind)
        if not ext or len(data) < 200:
            raise ValueError("That is no recording")
        folder = self.app.paths.data / "sound" / "uploads"
        folder.mkdir(parents=True, exist_ok=True)
        file = folder / f"phone-{time.strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(3)}{ext}"
        file.write_bytes(data)
        return {"id": self.app.sound.start_job("transcribe", {"audio": str(file)})["id"]}

    def recording(self, media_id):
        row = self.db.get("media", media_id)
        file = Path(row["path"]) if row and row["kind"] in ("audio", "video") else self.loose.get(media_id)
        if not file or not file.is_file():
            raise KeyError(media_id)
        return file

    def lend(self, path):
        """An id by which the phone in a talk may hear this file."""
        row = self.db.one("SELECT id FROM media WHERE path=?", (str(path),))
        if row:
            return row["id"]
        key = "loose_" + secrets.token_hex(8)
        self.loose = {**dict(list(self.loose.items())[-20:]), key: Path(path)}
        return key

    # ---------------------------------------------------------------- the server
    def asgi(self):
        from fastapi import FastAPI, Request, WebSocket
        from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response, StreamingResponse
        api = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
        headers = {"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; script-src 'self' 'unsafe-inline'; worker-src 'self'; media-src 'self'; connect-src 'self' wss:; img-src 'self' data:; "
                   "base-uri 'none'; form-action 'none'; frame-ancestors 'none'", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cache-Control": "no-store"}

        def host_ok(host):
            name = (host or "").rsplit(":", 1)[0].strip("[]")
            if name.endswith(".local"):
                return True
            try:
                ipaddress.ip_address(name)
                return True
            except ValueError:
                return False

        @api.middleware("http")
        async def guard(request: Request, call_next):
            host, origin = request.headers.get("host"), request.headers.get("origin")
            if not host_ok(host) or (origin and origin != f"https://{host}"):
                return JSONResponse({"error": "refused"}, 403, headers=headers)
            hears = request.url.path == "/hear"           # the one place that takes sound and not JSON; a page elsewhere cannot send that type unasked
            sees = request.url.path == "/frame" and (request.headers.get("content-type") or "") == "image/jpeg"      # 2.68.0: nor this one
            if request.method == "POST" and not hears and not sees and not (request.headers.get("content-type") or "").startswith("application/json"):
                return JSONResponse({"error": "refused"}, 415, headers=headers)
            if int(request.headers.get("content-length") or (0 if request.method == "GET" else HEAR_MOST + 1)) > (HEAR_MOST if hears else FRAME_MOST if sees else 100_000):
                return JSONResponse({"error": "too long"}, 413, headers=headers)
            if request.url.path not in ("/", "/pair"):
                phone = self.who(request.cookies.get(COOKIE))
                if not phone:
                    return JSONResponse({"error": "not paired"}, 401, headers=headers)
                request.state.phone = phone
                if str(phone.get("seen") or "")[:16] != now()[:16]:                 # (once a minute is enough)
                    self.db.set_setting("phones", [{**p, "seen": now()} if p["id"] == phone["id"] else p for p in self.phones()])
            try:
                r = await call_next(request)
            except KeyError:
                r = JSONResponse({"error": "not found"}, 404)
            except (ValueError, PermissionError) as exc:
                r = JSONResponse({"error": str(exc)}, 403 if isinstance(exc, PermissionError) else 400)
            keep = r.headers.get("cache-control") if request.url.path.startswith("/faces/") else None
            for k, v in headers.items():
                r.headers[k] = v
            if keep:
                r.headers["Cache-Control"] = keep
            return r

        @api.get("/")
        async def page():
            return HTMLResponse(PAGE.read_text(encoding="utf-8"))

        @api.post("/pair")
        async def pair(request: Request):
            data = await request.json()
            await asyncio.sleep(0.4)                      # guessing takes time
            key = self.pair(data.get("code"), data.get("name"))
            r = JSONResponse({"ok": True})
            r.set_cookie(COOKIE, key, max_age=400 * 86400, httponly=True, secure=True, samesite="strict", path="/")
            return r

        @api.get("/state")
        async def state():
            return self.overview()

        @api.get("/chat/{chat_id}")
        async def chat(chat_id: str):
            return self.chat(chat_id)

        @api.post("/send")
        async def send(request: Request):
            data = await request.json()
            return self.send(data.get("chat_id"), data.get("text"))

        @api.post("/stop")
        async def stop(request: Request):
            jid = self.app.jobs.running_for_chat((await request.json()).get("chat_id"))
            return {"stopped": self.app.jobs.cancel(jid) if jid else False}

        @api.post("/approve")
        async def approve(request: Request):
            data = await request.json()
            self.answer(data.get("id"), bool(data.get("allow")))
            return {"ok": True}

        @api.post("/leave")
        async def leave(request: Request):
            self.remove(request.state.phone["id"])
            r = Response(status_code=204)
            r.delete_cookie(COOKIE, path="/")
            return r

        @api.get("/audio")
        async def audio():
            return await asyncio.to_thread(self.audio)

        @api.post("/audio")
        async def make(request: Request):
            return self.make(await request.json())

        @api.post("/audio/stop")
        async def stop_job(request: Request):
            self.app.sound.stop_job(str((await request.json()).get("id")))
            return {"ok": True}

        @api.post("/hear")
        async def hear(request: Request):
            data = await request.body()
            return self.hear(data, (request.headers.get("content-type") or "").split(";")[0].strip().lower())

        @api.post("/frame")
        async def frame(request: Request):
            """A picture from the phone's camera, for the app in the window that asked."""
            return self.frame(await request.body())

        @api.get("/sound/{media_id}")
        async def sound(media_id: str):
            return FileResponse(self.recording(media_id))

        @api.get("/{name}.js")
        async def script(name: str):
            return FileResponse(SCRIPTS[f"{name}.js"], media_type="text/javascript")

        @api.get("/faces/{name}")
        async def face(name: str):
            from .faces import file
            return FileResponse(file(name), headers={"Cache-Control": "private, max-age=604800"})

        @api.websocket("/talk")
        async def talk(socket: WebSocket):
            """The conversation, from the phone. The guard above sees only http, so the same is asked here: who, from where."""
            host, phone = socket.headers.get("host"), self.who(socket.cookies.get(COOKIE))
            if not host_ok(host) or socket.headers.get("origin") != f"https://{host}" or not phone:
                await socket.close(code=4401)
                return
            await socket.accept()
            await self.app.live.serve(socket, awake=True, phone=phone["id"])

        @api.get("/events")
        async def events(request: Request):
            """What changes: the words of replies, and that something else changed (the page then asks)."""
            pid = request.state.phone["id"]

            async def gen():
                latest = self.app.bus.buffer[-1]["seq"] if self.app.bus.buffer else 0
                async for e in self.app.bus.stream(latest):
                    if self.leaving or await request.is_disconnected() or not any(p["id"] == pid for p in self.phones()):
                        break
                    kind, out = (e or {}).get("kind"), None
                    if kind == "chat" and e.get("type") in ("token", "text_replace"):
                        out = {"t": e["type"], "chat_id": e["chat_id"], "text": e.get("text")}
                    elif kind == "chat" and e.get("type") in ("assistant_start", "assistant_end", "user_message", "approval", "agent_approval", "approval_done", "agent_approval_done", "tool_call"):
                        out = {"t": "chat", "chat_id": e["chat_id"], "what": e["type"], "label": ((e.get("call") or {}).get("description") or "")[:120]}
                    elif kind in ("sound_job", "sound_changed"):
                        out = {"t": "sound"}
                    elif kind in ("chats_changed", "job", "phone_scan"):
                        out = {"t": "list"}
                    yield f"data: {json.dumps(out)}\n\n" if out else ": \n\n"
            return StreamingResponse(gen(), media_type="text/event-stream")
        return api

    async def start(self):
        if not self.enabled or (self.task and not self.task.done()):
            return
        import uvicorn
        self.error, self.leaving = "", None
        try:
            crt, key, self.print = await asyncio.to_thread(certificate, self.app.paths.data / "phone")
            config = uvicorn.Config(self.asgi(), host="0.0.0.0", port=self.port, log_level="warning", lifespan="off", access_log=False,
                                    ssl_certfile=str(crt), ssl_keyfile=str(key), timeout_graceful_shutdown=2)
            self.server = uvicorn.Server(config)
            self.server.install_signal_handlers = lambda: None
        except Exception as exc:                          # noqa: BLE001 — never stop KimiLM over this
            self.error = f"{type(exc).__name__}: {exc}"
            return

        async def serve():
            try:
                await self.server.serve()
                if not self.server.started:
                    self.error = f"port {self.port} is taken"
            except (OSError, SystemExit) as exc:
                self.error = f"port {self.port}: {exc}"
        self.task = asyncio.ensure_future(serve())
        for _ in range(60):
            if self.server.started or self.task.done():
                break
            await asyncio.sleep(0.05)

    async def stop(self):
        self.leaving, self.code = True, None
        if self.server:
            self.server.should_exit = True
        if self.task:
            try:
                await asyncio.wait_for(self.task, 5)
            except Exception:                             # noqa: BLE001
                self.task.cancel()
        self.server = self.task = None

    async def configure(self, data):
        if "port" in data:
            port = int(data["port"])
            if not 1024 <= port <= 65535:
                raise ValueError("The port is between 1024 and 65535")
            self.db.set_setting("phone_port", port)
        if "enabled" in data:
            self.db.set_setting("phone_enabled", bool(data["enabled"]))
        await self.stop()
        await self.start()
        return self.status()
