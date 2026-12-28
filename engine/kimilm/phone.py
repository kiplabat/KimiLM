"""KimiLM on a phone (2.62.0): a small page of its own on the home network, for a phone that was paired.

The window's API stays where it is, on this computer only. This is another server, off until switched on, that can do
little: list and read chats, send a message, stop a reply, answer an approval, and see what is running. It has no way
to files, settings, models or keys.

How a phone comes in. The connection is encrypted with a certificate made here at first use (the phone warns once
that nobody vouches for it: its fingerprint is shown beside the code to compare). In Settings a code is made, good for one phone and
five minutes, shown as a QR picture; it is after the # of the address, which browsers do not send. The phone gives
the code and gets a key of its own in a cookie that scripts cannot read; here only the key's hash is kept. A phone
can be removed at any time. Five wrong codes and the code is gone.

A page elsewhere cannot use a paired phone's cookie (SameSite, and the Origin is checked), and a name that was pointed
at this computer's address is refused (the Host must be an address or end in .local). Moving a real device, and what always asks,
is approved on the computer, not here."""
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
        self.app.bus.publish("notify", title="A phone was paired", level="info", body=f"{row['name']} can now read and write your chats. Remove it in Settings → Phone.")
        return key

    def who(self, key):
        if not key:
            return None
        h = hashed(key)
        return next((p for p in self.phones() if hmac.compare_digest(p["key"], h)), None)

    def remove(self, phone_id):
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
        return {"chats": rows, "jobs": jobs, "asks": self.asks()}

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

    # ---------------------------------------------------------------- the server
    def asgi(self):
        from fastapi import FastAPI, Request
        from fastapi.responses import HTMLResponse, JSONResponse, Response, StreamingResponse
        api = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
        headers = {"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; img-src data:; "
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
            if request.method == "POST" and not (request.headers.get("content-type") or "").startswith("application/json"):
                return JSONResponse({"error": "refused"}, 415, headers=headers)
            if int(request.headers.get("content-length") or 0) > 100_000:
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
            for k, v in headers.items():
                r.headers[k] = v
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
                    elif kind in ("chats_changed", "job"):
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
