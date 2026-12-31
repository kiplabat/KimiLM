"""2.62.0: the page for a phone: who gets in, what a phone can do, and what it cannot.

    cd engine && python -m pytest -q tests/test_phone.py
"""
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx
import pytest
from test_apps import free_port
from test_engine import tiny_gguf, wait_job

from kimilm import confine

HERE = Path(__file__).resolve().parent


@pytest.fixture(scope="module")
def engine(tmp_path_factory):
    data = tmp_path_factory.mktemp("phone")
    llama = data / ("llama.cmd" if os.name == "nt" else "llama")
    llama.write_text(f'@"{sys.executable}" "{HERE / "fake_llama_server.py"}" %*\n' if os.name == "nt" else
                     f'#!/bin/sh\nexec "{sys.executable}" "{HERE / "fake_llama_server.py"}" "$@"\n')
    llama.chmod(0o755)
    env = {k: v for k, v in os.environ.items() if "proxy" not in k.lower()}
    env.update({"KIMILM_TOKEN": "t", "KIMILM_LLAMA_SERVER": str(llama), "KIMILM_SECRETS": "file", "KIMILM_DEV_API_PORT": str(free_port()),
                "KIMILM_NO_APP_PREVIEW_ON_START": "1", "KIMILM_PHONE_ADDRESS": "127.0.0.1"})
    proc = subprocess.Popen([sys.executable, "-m", "kimilm", "serve", "--port", "0", "--data-dir", str(data)], cwd=HERE.parent, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    port = next(int(line.split()[1]) for line in proc.stdout if line.startswith("KIMILM_READY"))
    c = httpx.Client(base_url=f"http://127.0.0.1:{port}", headers={"Authorization": "Bearer t"}, timeout=30, trust_env=False)
    model = data / "fake-Q4_K_M.gguf"
    tiny_gguf(model)
    assert c.post("/api/models/import", json={"path": str(model)}).status_code == 200
    s = c.put("/api/phone", json={"enabled": True, "port": free_port()}).json()
    assert s["running"] and not s["error"], s
    yield {"client": c, "url": f"https://127.0.0.1:{s['port']}", "data": data}
    try:
        c.post("/api/shutdown")
    except httpx.HTTPError:
        pass
    proc.wait(20)


def phone(engine, pair=True):
    p = httpx.Client(base_url=engine["url"], verify=False, trust_env=False, timeout=20)
    if pair:
        code = engine["client"].post("/api/phone/code").json()
        assert code["url"].endswith("/#" + code["code"]) and "<svg" in code["qr"] and code["fingerprint"].count(":") == 31
        assert p.post("/pair", json={"code": code["code"].lower(), "name": "My phone"}).status_code == 200
    return p


def test_it_is_off_until_switched_on_and_a_stranger_gets_nothing(engine):
    p = phone(engine, pair=False)
    assert "Pair this phone" in p.get("/").text and "default-src 'none'" in p.get("/").headers["content-security-policy"]
    for path in ("/state", "/chat/x", "/events", "/api/settings", "/api/chats", "/docs"):
        assert p.get(path).status_code == 401, path
    assert p.post("/send", json={"text": "hello"}).status_code == 401
    assert p.get("/state", headers={"Authorization": "Bearer t"}).status_code == 401              # the window's key is not one here
    assert oct((engine["data"] / "phone" / "key.pem").stat().st_mode)[-3:] == "600" or os.name == "nt"


def test_a_code_is_for_one_phone_and_five_guesses(engine):
    c, p = engine["client"], phone(engine, pair=False)
    code = c.post("/api/phone/code").json()["code"]
    assert [p.post("/pair", json={"code": "WRONG"}).status_code for _ in range(5)] == [403] * 5
    assert p.post("/pair", json={"code": code}).status_code == 403                                 # guessed at too often: void
    code = c.post("/api/phone/code").json()["code"]
    r = p.post("/pair", json={"code": code, "name": "One"})
    cookie = r.headers["set-cookie"].lower()
    assert r.status_code == 200 and all(x in cookie for x in ("httponly", "secure", "samesite=strict"))
    assert phone(engine, pair=False).post("/pair", json={"code": code}).status_code == 403          # used up
    key = p.cookies["kimi_phone"]
    assert key not in json.dumps(c.get("/api/bootstrap").json()) and key.encode() not in b"".join(f.read_bytes() for f in engine["data"].glob("*.sqlite*"))
    row = next(x for x in c.get("/api/phone").json()["phones"] if x["name"] == "One")
    assert p.get("/state").status_code == 200
    c.delete(f"/api/phone/{row['id']}")
    assert p.get("/state").status_code == 401                                                       # removed: out at once


def test_other_pages_and_other_names_cannot_use_a_paired_phone(engine):
    p = phone(engine)
    assert p.get("/state").status_code == 200
    assert p.post("/send", json={"text": "x"}, headers={"Origin": "https://evil.example"}).status_code == 403
    assert p.get("/state", headers={"Host": "evil.example"}).status_code == 403                     # a name pointed at this address
    assert p.post("/send", content=b'{"text": "x"}', headers={"Content-Type": "text/plain"}).status_code == 415


def test_chatting_stopping_and_approving_from_a_phone(engine):
    c, p, seen = engine["client"], phone(engine), []

    def listen():
        try:
            with p.stream("GET", "/events", timeout=30) as r:
                for line in r.iter_lines():
                    if line.startswith("data: "):
                        seen.append(json.loads(line[6:]))
        except httpx.HTTPError:
            pass
    threading.Thread(target=listen, daemon=True).start()
    time.sleep(0.5)
    chat = p.post("/send", json={"text": "hello there"}).json()["chat_id"]
    for _ in range(100):
        d = p.get(f"/chat/{chat}").json()
        if len(d["messages"]) > 1 and not d["running"]:
            break
        time.sleep(0.1)
    assert d["messages"][0]["text"] == "hello there" and d["messages"][1]["role"] == "assistant"
    assert any(e["t"] == "token" and e["chat_id"] == chat for e in seen) and any(x["id"] == chat for x in p.get("/state").json()["chats"])
    # an approval, seen and answered on the phone
    c.put("/api/settings", json={"default_harness": "agent"})
    chat = p.post("/send", json={"text": "write a file"}).json()["chat_id"]
    for _ in range(100):
        asks = p.get("/state").json()["asks"]
        if asks:
            break
        time.sleep(0.1)
    assert asks[0]["chat_id"] == chat and asks[0]["here"] and asks[0]["what"]
    assert p.post("/approve", json={"id": asks[0]["id"], "allow": False}).status_code == 200
    job = c.get(f"/api/chats/{chat}").json()["running_job"]
    if job:
        wait_job(c, job)
    assert not p.get("/state").json()["asks"]
    chat = p.post("/send", json={"text": "tell me a long story"}).json()["chat_id"]
    time.sleep(1)
    assert p.post("/stop", json={"chat_id": chat}).json()["stopped"]
    assert p.get("/chat/nothing").status_code == 404 and p.post("/send", json={"text": " "}).status_code == 400
    assert p.post("/leave", json={}).status_code == 204 and p.get("/state").status_code == 401


def test_switched_off_nobody_is_answered(engine):
    c = engine["client"]
    assert not c.put("/api/phone", json={"enabled": False}).json()["running"] and c.post("/api/phone/code").status_code == 400
    with pytest.raises(httpx.HTTPError):
        phone(engine, pair=False).get("/")
    assert c.put("/api/phone", json={"enabled": True}).json()["running"]


# ------------------------------------------------------------------------------------------- code held to its folders
@pytest.mark.skipif(not confine.kind(), reason="this system cannot hold a program to its folders")
def test_a_confined_program_changes_only_its_folders(tmp_path):
    home = Path.home() / f"kimilm-confine-{os.getpid()}"
    mine, other = home / "mine", home / "other"
    mine.mkdir(parents=True), other.mkdir()
    (other / "secret.txt").write_text("secret")
    code = ("import sys, pathlib\nout = []\n"
            "def tried(f):\n    try:\n        f(); out.append('yes')\n    except OSError:\n        out.append('no')\n"
            f"m, o = pathlib.Path({str(mine)!r}), pathlib.Path({str(other)!r})\n"
            "tried(lambda: (m / 'a.txt').write_text('a'))\ntried(lambda: (o / 'b.txt').write_text('b'))\n"
            "tried(lambda: (o / 'secret.txt').unlink())\ntried(lambda: (o / 'secret.txt').read_text())\n"
            "print(*out); print('on stderr', file=sys.stderr); sys.exit(7)")
    (mine / "p.py").write_text(code)
    try:
        r = subprocess.run(confine.command([sys.executable, str(mine / "p.py")], rw=[mine], ro=[sys.prefix, sys.base_prefix], cwd=mine), capture_output=True, text=True, timeout=60)
        got = r.stdout.split()
        assert got[:3] == ["yes", "no", "no"], (r.stdout, r.stderr)
        assert got[3] == ("yes" if confine.kind() == "integrity" else "no")                          # Windows: reading is not held back
        assert r.returncode == 7 and "on stderr" in r.stderr and (other / "secret.txt").exists()
    finally:
        import shutil
        shutil.rmtree(home, ignore_errors=True)


def test_the_phone_lends_its_camera_only_while_an_app_asks(engine):
    """2.68.0: Kimi Lab scans an object through a paired phone. Pictures are taken only while the window asks for them."""
    c, jpg = engine["client"], b"\xff\xd8\xff\xe0" + b"0" * 500
    head = {"Content-Type": "image/jpeg"}
    p = phone(engine)
    assert p.post("/frame", content=jpg, headers=head).json() == {"on": False}
    assert c.get("/api/phone/frame").status_code == 404
    assert "Scan" in c.post("/api/phone/scan", json={"on": True, "app": "Kimi Lab"}).json()["how"]
    assert p.get("/state").json()["scan"] == "Kimi Lab" and "getUserMedia" in p.get("/scan.js").text
    c.post("/api/phone/scan", json={"say": "Higher now"})
    assert p.post("/frame", content=jpg, headers=head).json() == {"on": True, "say": "Higher now"}
    assert c.get("/api/phone/frame").content == jpg
    assert p.post("/frame", content=b"not a picture", headers=head).status_code == 400
    assert p.post("/frame", content=jpg[:3] + b"0" * (4 * 2**20), headers=head).status_code in (400, 403, 413)
    assert phone(engine, pair=False).post("/frame", content=jpg, headers=head).status_code == 401
    c.post("/api/phone/scan", json={"on": False})
    assert p.post("/frame", content=jpg, headers=head).json() == {"on": False} and c.get("/api/phone/frame").status_code == 404
