"""The computer itself, as tools for someone who is talking (2.63.0): sound, screens, apps, games, files and folders,
Bluetooth, what is being played, how busy it is, what KimiLM used, the model that answers, agents, the calendar.

They are made to be called without a model as well (spoken.py: "turn the volume down" needs none), so each takes
words, not ids, and answers with a sentence that can be read aloud. None of them deletes, sends or runs anything, so
none asks; what does (files, commands, boards, plugins) stays with the tools that ask first."""
import asyncio
import configparser
import difflib
import os
import re
import shutil
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

from ..devices import DeviceError, sh
from ..diary import moment, recase, spoken_day, spoken_time
from . import Tool, ToolDenied, ToolError

WIN, MAC = os.name == "nt", sys.platform == "darwin"
RUNS = {".desktop", ".sh", ".bash", ".exe", ".bat", ".cmd", ".com", ".ps1", ".msi", ".vbs", ".js", ".jse", ".wsf", ".jar", ".appimage", ".lnk", ".url",
        ".py", ".pyw", ".scr", ".hta", ".reg", ".run", ".command", ".app", ".scpt", ".workflow", ".flatpakref", ".rpm", ".deb", ".pkg", ".dmg"}
SKIP = {"node_modules", "__pycache__", "venv", "site-packages", "proc", "sys", "dev", "run", "tmp", "ostree", "sysroot", "$RECYCLE.BIN", "Windows", "AppData", "Library"}


def clean(text):
    return " ".join(re.findall(r"[a-z0-9]+", str(text or "").lower()))


def best(words, names):
    """The names that `words` may mean, best first: the same, then one inside the other, then nearly the same letters
    (a recogniser writes "a pecks" for Apex)."""
    want = clean(words)
    if not want:
        return []
    rows = []
    for name in names:
        have = clean(name)
        if not have:
            continue
        near = difflib.SequenceMatcher(None, want.replace(" ", ""), have.replace(" ", "")).ratio()
        score = 3 if want == have else 2 + near if f" {want} " in f" {have} " or (len(have) > 2 and f" {have} " in f" {want} ") else near if near >= 0.72 else 0
        if score:
            rows.append((score, name))
    rows.sort(key=lambda r: -r[0])
    return [n for s, n in rows if s >= rows[0][0] - 0.15]


def level(value):
    if value in (None, ""):
        return None
    try:
        return float(str(value).strip().rstrip("%"))
    except ValueError:
        raise ToolError("Give a number") from None


# ------------------------------------------------------------------------------------------------- sound
def windows_keys(code, times=1):
    import ctypes
    for _ in range(times):
        ctypes.windll.user32.keybd_event(code, 0, 0, 0)
        ctypes.windll.user32.keybd_event(code, 0, 2, 0)


async def sound_volume(ctx, percent=None, change=None, mute=None, output=""):
    percent, change = level(percent), level(change)
    if percent is None and change is None and mute is None:
        raise ToolError("Say how loud (percent), by how much (change), or mute")
    if isinstance(mute, str):
        mute = mute.lower() not in ("false", "no", "off", "0")
    if WIN:                                              # its volume keys move two percent each
        if mute is not None:
            windows_keys(0xAD)
            return "Sound switched off or on."
        if percent is not None:
            windows_keys(0xAE, 50)
            windows_keys(0xAF, round(min(100, max(0, percent)) / 2))
            return f"Volume {min(100, max(0, percent)):.0f} percent."
        windows_keys(0xAF if change > 0 else 0xAE, max(1, round(abs(change) / 2)))
        return "A little louder." if change > 0 else "A little quieter."
    if MAC:
        if mute is not None:
            script = f"set volume output muted {'true' if mute else 'false'}"
        elif percent is not None:
            script = f"set volume output volume {min(100, max(0, percent)):.0f}"
        else:
            script = f"set volume output volume ((output volume of (get volume settings)) + ({change:.0f}))"
        code, out = await sh(["osascript", "-e", script], 10, ctx.app)
        if code:
            raise ToolError(out.strip()[-200:])
        return "Done."
    sinks = await ctx.app.devices._audio()
    if not sinks:
        raise ToolError("The sound system does not answer, so I can't change the volume.")
    if output:
        names = best(output, [s["name"] for s in sinks])
        hit = next((s for s in sinks if names and s["name"] == names[0]), None)
        if not hit and re.search(r"head|ear|blue", str(output), re.I):
            hit = next((s for s in sinks if s["connection"] == "Bluetooth"), None)
        if not hit:
            raise ToolError("There is no sound output of that name. There are: " + ", ".join(s["name"] for s in sinks))
    else:
        hit = next((s for s in sinks if s.get("default")), sinks[0])
    dv = ctx.app.devices
    try:
        if mute is not None:
            await dv._do_mute(hit, {"on": mute}, None, None)
            if percent is None and change is None:
                return "Muted." if mute else "The sound is on again."
        now = level(hit.get("volume")) or 0
        to = min(100, max(0, percent if percent is not None else now + change))
        if hit.get("muted") and mute is None and to > 0:
            await dv._do_mute(hit, {"on": False}, None, None)
        await dv._do_volume(hit, {"percent": to}, None, None)
    except DeviceError as exc:
        raise ToolError(str(exc)) from None
    return f"Volume {to:.0f} percent" + (f" on {hit['name']}." if output else ".")


# ------------------------------------------------------------------------------------------------- screens
def backlight(root):
    for bl in sorted((Path(root) / "sys/class/backlight").glob("*")):
        try:
            return 100 * int((bl / "brightness").read_text()) / int((bl / "max_brightness").read_text())
        except (OSError, ValueError, ZeroDivisionError):
            continue
    return None


def windows_monitors(percent, change):
    """External screens over DDC/CI with Windows' own monitor functions; how many took it."""
    import ctypes
    from ctypes import wintypes

    class Physical(ctypes.Structure):
        _fields_ = [("handle", wintypes.HANDLE), ("text", wintypes.WCHAR * 128)]
    found = []
    kind = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
    ctypes.windll.user32.EnumDisplayMonitors(None, None, kind(lambda m, _d, _r, _l: found.append(m) or 1), 0)
    dx, done = ctypes.windll.dxva2, 0
    for m in found:
        n = wintypes.DWORD()
        if not dx.GetNumberOfPhysicalMonitorsFromHMONITOR(wintypes.HMONITOR(m), ctypes.byref(n)) or not n.value:
            continue
        rows = (Physical * n.value)()
        if not dx.GetPhysicalMonitorsFromHMONITOR(wintypes.HMONITOR(m), n, rows):
            continue
        for p in rows:
            low, now, top = wintypes.DWORD(), wintypes.DWORD(), wintypes.DWORD()
            if dx.GetMonitorBrightness(wintypes.HANDLE(p.handle), ctypes.byref(low), ctypes.byref(now), ctypes.byref(top)) and top.value > low.value:
                span = top.value - low.value
                want = percent if percent is not None else 100 * (now.value - low.value) / span + change
                done += bool(dx.SetMonitorBrightness(wintypes.HANDLE(p.handle), int(low.value + span * min(100, max(0, want)) / 100)))
        dx.DestroyPhysicalMonitors(n, rows)
    return done


async def screen_brightness(ctx, percent=None, change=None, screen=""):
    percent, change = level(percent), level(change)
    if percent is None and change is None:
        raise ToolError("Say how bright (percent), or by how much (change)")
    want = clean(screen)
    every = bool(re.search(r"\b(?:all|both|every|screens|monitors|displays)\b", want))
    outside = bool(re.search(r"\b(?:external|monitor|monitors|second|other|big|tv|outside)\b", want))
    inside = bool(re.search(r"\b(?:laptop|built|internal|main|own|this)\b", want))
    if MAC:
        raise ToolError("macOS does not let programs set the screen's brightness. Use the brightness keys.")
    if WIN:
        done = []
        if every or inside or not want:
            to = f"{percent:.0f}" if percent is not None else ("[Math]::Max(0,[Math]::Min(100,(Get-CimInstance -Namespace root/WMI -ClassName "
                                                               f"WmiMonitorBrightness | Select-Object -First 1).CurrentBrightness + ({change:.0f})))")
            script = ("$ErrorActionPreference='Stop'; Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods | "
                      f"Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{{Timeout=[uint32]1;Brightness=[byte]({to})}} | Out-Null")
            code, _ = await sh(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], 20, ctx.app)
            done += ["this screen"] if code == 0 else []
        if every or outside or not done:
            n = await asyncio.to_thread(windows_monitors, percent, change)
            done += [f"{n} external screen{'s' if n > 1 else ''}"] if n else []
        if not done:
            raise ToolError("No screen here lets the computer set its brightness.")
        return f"Brightness changed on {' and '.join(done)}."
    dv = ctx.app.devices
    screens = [d for d in await dv.look(fresh=True) if d["kind"] == "display"]
    if not screens:
        raise ToolError("I can't see any screen that the computer controls.")
    named = best(want, [d["name"] for d in screens]) if want and not every else []
    if every:
        chosen = screens
    elif named:
        chosen = [d for d in screens if d["name"] == named[0]]
    elif outside:
        chosen = [d for d in screens if not d.get("internal")]
    elif want and not inside and want not in ("screen", "display", "the screen"):
        raise ToolError("There is no screen of that name. There are: " + ", ".join(d["name"] for d in screens))
    else:
        chosen = [d for d in screens if d.get("internal")] or screens
    if not chosen:
        raise ToolError("No external screen is connected.")

    async def one(d):
        to = percent
        if to is None:
            now = backlight(dv.root) if d.get("internal") else None
            if now is None and not d.get("internal"):
                from .. import display
                state = await display.monitor_state(ctx.app, d.get("port"))
                row = next((r for r in state["settings"] if r["kind"] == "C" and r["name"].lower().startswith("bright")), None)
                now = 100 * row["current"] / row["max"] if row and row["max"] else None
            if now is None:
                raise DeviceError("its brightness could not be read")
            to = now + change
        to = min(100, max(5 if d.get("internal") else 0, to))      # a laptop's screen at nothing is a black screen
        await dv._do_brightness(d, {"percent": to}, None, ctx.progress)
        return to
    done, bad = [], []
    for d in chosen:
        try:
            done.append((d, await one(d)))
        except (DeviceError, OSError, KeyError, ValueError) as exc:
            bad.append(f"{d['name']}: {exc}")
    if not done:
        raise ToolError("; ".join(bad))
    said = f"Brightness {done[0][1]:.0f} percent" + (f" on {len(done)} screens" if len(done) > 1 else f" on {done[0][0]['name']}" if len(screens) > 1 else "") + "."
    return said + (" It did not work on " + "; ".join(bad) if bad else "")


# ------------------------------------------------------------------------------------------------- apps and games
def installed_programs():
    """[{name, id, how, game}] of the programs a person sees in the menu."""
    out, seen = [], set()
    if WIN:
        for base in (os.environ.get("ProgramData"), os.environ.get("APPDATA")):
            for p in sorted((Path(base) / "Microsoft/Windows/Start Menu/Programs").rglob("*.lnk")) if base else []:
                if p.stem.lower() not in seen and not re.search(r"uninstall|readme|website|help", p.stem, re.I):
                    seen.add(p.stem.lower())
                    out.append({"name": p.stem, "id": str(p), "game": "games" in str(p.parent).lower()})
        return out
    if MAC:
        for base in ("/Applications", "/System/Applications", str(Path.home() / "Applications")):
            out += [{"name": p.stem, "id": str(p), "game": False} for p in sorted(Path(base).glob("*.app")) + sorted(Path(base).glob("*/*.app"))]
        return out
    home = Path.home()
    folders = [Path(os.environ.get("XDG_DATA_HOME") or home / ".local/share"), home / ".local/share/flatpak/exports/share", Path("/var/lib/flatpak/exports/share"),
               *(Path(x) for x in (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":") if x), Path("/usr/share")]
    for folder in folders:
        for f in sorted((folder / "applications").glob("**/*.desktop")):
            if f.name in seen:
                continue
            ini = configparser.ConfigParser(interpolation=None, strict=False)
            try:
                ini.read_string(f.read_text(encoding="utf-8", errors="replace"))
                e = ini["Desktop Entry"]
            except (configparser.Error, OSError, KeyError):
                continue
            seen.add(f.name)
            if e.get("Type", "Application") != "Application" or e.get("NoDisplay", "").lower() == "true" or e.get("Hidden", "").lower() == "true":
                continue
            out.append({"name": e.get("Name") or f.stem, "id": f.name[:-8], "file": str(f), "also": e.get("GenericName", ""), "game": "Game;" in e.get("Categories", "") + ";"})
    return out


ALSO = {"browser": ("firefox", "chrome", "chromium", "edge", "safari", "brave"), "files": ("files", "nautilus", "dolphin", "finder", "explorer"),
        "file manager": ("files", "nautilus", "dolphin", "finder"), "terminal": ("terminal", "console", "ptyxis", "konsole", "powershell"),
        "calculator": ("calculator",), "camera": ("camera", "snapshot", "cheese"), "mail": ("mail", "thunderbird", "outlook", "geary"),
        "email": ("mail", "thunderbird", "outlook", "geary"), "text editor": ("text editor", "gedit", "notepad", "textedit")}


def find_program(words, rows):
    names = best(words, [r["name"] for r in rows])
    if not names:
        for other in ALSO.get(clean(words), ()):
            names = [r["name"] for r in rows if other in r["name"].lower()]
            if names:
                break
    return next((r for r in rows if names and r["name"] == names[0]), None)


async def launch(ctx, row):
    if WIN:
        await asyncio.to_thread(os.startfile, row["id"])  # noqa: S606 — a program from the user's own Start menu
        return
    if MAC:
        code, out = await sh(["open", "-a", row["id"]], 20, ctx.app)
    else:
        code, out = await sh(["gtk-launch", row["id"]], 20, ctx.app) if shutil.which("gtk-launch") else (127, "")
        if code:
            code, out = await sh(["gio", "launch", row["file"]], 20, ctx.app)
    if code:
        raise ToolError(f"{row['name']} did not start: {out.strip()[-200:]}")


def open_mine(ctx, app):
    ctx.app.bus.publish("open_page", page="apps", id=app["id"])


async def open_app(ctx, name):
    mine = [a for a in await asyncio.to_thread(ctx.app.apps.list) if a["ready"]]
    rows = await asyncio.to_thread(installed_programs)
    hit = find_program(name, [*({"name": a["name"], "mine": a} for a in mine), *rows])
    if not hit:
        raise ToolError(f"There is no app called {name} on this computer.")
    if hit.get("mine"):
        open_mine(ctx, hit["mine"])
    else:
        await launch(ctx, hit)
    return f"Opening {hit['name']}."


async def games(ctx):
    mine = await asyncio.to_thread(ctx.app.apps.list, "game")
    return [{"name": a["name"], "mine": a} for a in mine if a["ready"]] + [r for r in await asyncio.to_thread(installed_programs) if r["game"]]


async def play_game(ctx, name=""):
    rows = await games(ctx)
    if not rows:
        ctx.app.bus.publish("open_page", page="games")
        return "There is no game here yet. I opened Games, where you can add one or have one built."
    hit = find_program(name, rows) if clean(name) not in ("", "game", "a game", "any", "anything", "something") else rows[0] if len(rows) == 1 or clean(name).startswith("any") else None
    if not hit:
        said = ", ".join(r["name"] for r in rows[:6])
        return f"{'I have no game called ' + name + '. ' if clean(name) not in ('', 'game', 'a game', 'something') else ''}You have {said}. Which one?"
    if hit.get("mine"):
        open_mine(ctx, hit["mine"])
    else:
        await launch(ctx, hit)
    return f"Starting {hit['name']}. Have fun!"


KEYS = {"left": "ArrowLeft", "right": "ArrowRight", "up": "ArrowUp", "down": "ArrowDown", "jump": "Space", "fire": "Space", "shoot": "Space", "space": "Space",
        "start": "Enter", "enter": "Enter", "pause": "KeyP", "restart": "KeyR", "escape": "Escape", "forward": "ArrowUp", "back": "ArrowDown", "faster": "ArrowUp",
        "accelerate": "ArrowUp", "brake": "ArrowDown", "slow": "ArrowDown"}


async def game_control(ctx, moves):
    """Moves for the KimiLM game in front: words of KEYS, or single letters and digits."""
    s = ctx.app.live.session
    page = s.page if s else {}
    if page.get("page") != "apps" or not page.get("id"):
        raise ToolError("Open a game first. I can only press keys in the games that run inside KimiLM.")
    out = []
    for w in re.findall(r"[a-z0-9]+", " ".join(moves) if isinstance(moves, list) else str(moves or "").lower())[:12]:
        out += [KEYS[w]] if w in KEYS else [f"Key{w.upper()}"] if re.fullmatch(r"[a-z]", w) else [f"Digit{w}"] if re.fullmatch(r"\d", w) else []
    if not out:
        raise ToolError("Moves are: " + ", ".join(KEYS))
    ctx.app.bus.publish("app_keys", id=page["id"], keys=out)
    return "Okay."


# ------------------------------------------------------------------------------------------------- files and folders
PLACES = {"home": "", "downloads": "Downloads", "download": "Downloads", "documents": "Documents", "pictures": "Pictures", "photos": "Pictures",
          "music": "Music", "videos": "Videos", "desktop": "Desktop"}


def place(words):
    """A folder people call by name, or None."""
    w = clean(re.sub(r"\b(?:my|the|folder|directory|folders)\b", " ", str(words or "").lower()))
    if w in PLACES:
        p = Path.home() / PLACES[w]
        return p if p.is_dir() else None
    return None


def look_for(words, roots, private, kinds=(), seconds=6.0, limit=12):
    """Files and folders whose names hold the words, best and newest first."""
    want = [w for w in clean(words).split() if w not in ("the", "my", "file", "files", "folder", "document", "a", "called", "named", "about", "of")]
    if not want:
        return []
    end, rows, seen = time.monotonic() + seconds, [], set()
    for root in roots:
        for dirpath, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if not d.startswith(".") and d not in SKIP and not private(Path(dirpath) / d)]
            if dirpath in seen:
                dirs[:] = []
                continue
            seen.add(dirpath)
            for name in [*files, *dirs]:
                have = clean(name)
                n = sum(w in have for w in want)
                if n * 2 >= len(want) and n and not name.startswith("."):
                    p = Path(dirpath) / name
                    if kinds and p.suffix.lower() not in kinds or private(p):
                        continue
                    try:
                        rows.append((n / len(want), p.stat().st_mtime, p))
                    except OSError:
                        continue
            if time.monotonic() > end:
                break
    rows.sort(key=lambda r: (-r[0], -r[1]))
    return [r[2] for r in rows[:limit]]


def search_roots(ctx):
    return [*ctx.roots, *([Path.home()] if ctx.places else []), *(p for p in ctx.places if p not in (Path("/"), Path.home()))]


async def find_files(ctx, name, kind=""):
    ends = {"pdf": (".pdf",), "word": (".docx", ".doc", ".odt"), "excel": (".xlsx", ".xls", ".csv", ".ods"), "spreadsheet": (".xlsx", ".xls", ".csv", ".ods"),
            "presentation": (".pptx", ".ppt", ".odp"), "picture": (".png", ".jpg", ".jpeg", ".webp", ".gif", ".heic"), "photo": (".jpg", ".jpeg", ".png", ".heic"),
            "video": (".mp4", ".mkv", ".mov", ".webm", ".avi"), "music": (".mp3", ".flac", ".wav", ".ogg", ".m4a", ".opus")}.get(clean(kind).rstrip("s"), ())
    ctx.progress("Looking through this computer")
    rows = await asyncio.to_thread(look_for, name, search_roots(ctx), ctx.private, ends)
    if not rows:
        return f"I found no file or folder called {name}."
    return "\n".join(f"{p}{'/' if p.is_dir() else ''} ({datetime.fromtimestamp(p.stat().st_mtime):%d %b %Y})" for p in rows if p.exists())


async def open_on_computer(ctx, target):
    """A file, a folder or a web address, in the program the computer uses for it."""
    target = str(target or "").strip()
    if re.match(r"https?://", target, re.I) or re.fullmatch(r"(?:www\.)?[\w-]+(?:\.[\w-]+)*\.(?:com|org|net|io|ke|co|gov|edu|dev|ai|app|info|tv|uk|eu)(?:/\S*)?", target, re.I):
        await ctx.outside(target)
        what, said = target if "://" in target else "https://" + target, re.sub(r"^https?://(?:www\.)?", "", target).split("/")[0]
    else:
        p = place(target)
        if p is None:
            try:
                p = ctx.resolve(target)
            except ToolDenied:
                raise
            except (OSError, ValueError):
                p = None
            if p is None or not p.exists():
                found = await asyncio.to_thread(look_for, target, search_roots(ctx), ctx.private, (), 5, 3)
                if not found:
                    raise ToolError(f"I found no file or folder called {target}.")
                p = found[0]
        if p.is_file() and (p.suffix.lower() in RUNS or (not WIN and os.access(p, os.X_OK) and not p.suffix)):
            raise ToolError(f"{p.name} is a program. I open documents and folders this way, not programs.")
        what, said = str(p), p.name or str(p)
    if WIN:
        await asyncio.to_thread(os.startfile, what)      # noqa: S606 — a document, never a program (RUNS)
    else:
        code, out = await sh(["open", what] if MAC else ["gio", "open", what], 20, ctx.app)
        if code and not MAC:
            code, out = await sh(["xdg-open", what], 20, ctx.app)
        if code:
            raise ToolError(f"It could not be opened: {out.strip()[-200:]}")
    return f"Opened {said}."


# ------------------------------------------------------------------------------------------------- devices, media
async def connect_device(ctx, device, connect=True):
    on = str(connect).lower() not in ("false", "no", "off", "0")
    dv = ctx.app.devices
    rows = [d for d in await dv.look(fresh=True) if d.get("bluetooth")]
    if on and not WIN and not MAC:                       # the list holds what is connected; the paired ones are asked for
        code, text = await sh(["bluetoothctl", "devices", "Paired"], 8, ctx.app)
        paired = re.findall(r"^Device ((?:[0-9A-F]{2}:){5}[0-9A-F]{2}) (.+)$", text, re.M | re.I) if code == 0 else []
        rows += [{"name": name.strip(), "mac": mac, "kind": "bluetooth", "bluetooth": True} for mac, name in paired if mac not in {d.get("mac") for d in rows}]
    if not rows:
        raise ToolError("No Bluetooth device is paired with this computer. Pair it once in the system's settings; then I can connect it.")
    names = best(device, [d["name"] for d in rows])
    hit = next((d for d in rows if names and d["name"] == names[0]), None) or (rows[0] if len(rows) == 1 else None) or \
        next((d for d in rows if d["kind"] == "audio" and re.search(r"head|ear|speaker|buds|pods", str(device), re.I)), None)
    if not hit:
        return "Which one? " + ", ".join(d["name"] for d in rows[:6]) + "?"
    try:
        await (dv._do_connect if on else dv._do_disconnect)(hit, {}, None, None)
    except DeviceError as exc:
        raise ToolError(f"{hit['name']} did not {'connect' if on else 'disconnect'}: {exc}") from None
    return f"{hit['name']} is {'connected' if on else 'disconnected'}."


async def media_control(ctx, action):
    a = {"play": "Play", "resume": "Play", "pause": "Pause", "stop": "Pause", "next": "Next", "skip": "Next", "previous": "Previous", "back": "Previous"}.get(clean(action))
    if not a:
        raise ToolError("Say play, pause, next or previous")
    ctx.app.bus.publish("media_control", action=a.lower())       # what KimiLM's own window plays
    if WIN:
        windows_keys({"Next": 0xB0, "Previous": 0xB1}.get(a, 0xB3))
        return "Okay."
    if MAC:
        return "Okay."
    code, out = await sh(["busctl", "--user", "list", "--no-legend"], 6, ctx.app)
    names = re.findall(r"^(org\.mpris\.MediaPlayer2\.\S+)", out, re.M) if code == 0 else []
    for name in names:
        await sh(["busctl", "--user", "call", name, "/org/mpris/MediaPlayer2", "org.mpris.MediaPlayer2.Player", a], 6, ctx.app)
    return "Okay." if names else "Nothing else on this computer is playing."


# ------------------------------------------------------------------------------------------------- how it is doing
def big(n):
    n = float(n or 0)
    return f"{n / 1e6:.1f} million" if n >= 1e6 else f"{n / 1e3:.0f} thousand" if n >= 1e4 else f"{n:,.0f}"


def span(seconds):
    m = round(seconds / 60)
    return f"{seconds:.0f} seconds" if m < 2 else f"{m} minutes" if m < 100 else f"{m / 60:.0f} hours"


def usage_words(app, days, short=False):
    s = app.meter.summary(days)
    t = s.get("totals") or {}
    when = "today" if days <= 1 else f"in the last {days} days"
    if not t.get("calls"):
        return f"No model has worked {when}."
    out = f"{when[0].upper() + when[1:]} your models handled {big(t['tokens'])} tokens" + (f" in {t['chats']} chats" if t["chats"] > 1 else "") + (f", {span(t['seconds'])} of work." if t["seconds"] >= 1 else ".")
    top = next(iter(s.get("by_model") or s.get("models") or []), None)
    if top:
        out += f" {top['name']} did {top['share']:.0f} percent of it."
    if t.get("write_tps") and not short:
        out += f" On average they read {t.get('read_tps') or 0:.0f} tokens a second and write {t['write_tps']:.0f}."
    start = (datetime.now().astimezone() - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    try:
        j = (app.db.one("SELECT SUM(COALESCE(e_read_j, 0) + COALESCE(e_write_j, 0)) AS j FROM model_calls WHERE ts >= ?", (start,)) or {}).get("j")
    except Exception:                                    # noqa: BLE001 — the energy columns belong to 2.60.0
        j = None
    if j:
        out += f" That took {j / 3600:.1f} watt hours of energy." if j >= 3600 else f" That took {j:.0f} joules of energy."
    return out


def now_words(app, short=False):
    import psutil
    m = psutil.virtual_memory()
    out = [f"The processor is {psutil.cpu_percent(0.4):.0f} percent busy and {m.available / 2**30:.0f} of {m.total / 2**30:.0f} gigabytes of memory are free."]
    disk = shutil.disk_usage(Path.home())
    if not short or disk.free < 0.1 * disk.total:
        out.append(f"The disk has {disk.free / 1e9:.0f} gigabytes left.")
    try:
        b = psutil.sensors_battery()
        out += [f"The battery is at {b.percent:.0f} percent{', charging' if b.power_plugged else ''}."] if b else []
        t = [x.current for k, rows in (getattr(psutil, "sensors_temperatures", dict)() or {}).items() if k in ("coretemp", "k10temp", "zenpower", "cpu_thermal") for x in rows]
        out += [f"The processor is at {max(t):.0f} degrees."] if t else []
    except (OSError, AttributeError, NotImplementedError):
        pass
    on = [(app.models.get_any(mid) or {}).get("name") or mid for mid in list(app.runtime.servers)]
    out += [f"Loaded now: {', '.join(on[:3])}."] if on and not short else []
    return " ".join(out)


async def computer_report(ctx, what="both", days=7):
    days = max(1, min(365, int(level(days) or 7)))
    out = []
    if what != "usage":
        out.append(await asyncio.to_thread(now_words, ctx.app, what == "both"))
    if what != "computer":
        out.append(await asyncio.to_thread(usage_words, ctx.app, days, what == "both"))
    return " ".join(out)


# ------------------------------------------------------------------------------------------------- models and agents
def find_model(app, words):
    """An installed or online chat model by the way people say it: "the four B", "Quan 4 billion", "Gemma"."""
    t = f" {str(words or '').lower()} "
    for a, b in ((r"\b(?:quan|quen|queue wen|kwen|gwen|when|q wen|cue when)(?=[\s\d])", "qwen"), (r"\b(?:jemma|gema|jenna)\b", "gemma"), (r"\b(?:lama|lamma)\b", "llama"),
                 (r"\bfive\b", "5"), (r"\bfour\b", "4"), (r"\bthree\b", "3"), (r"\btwo\b", "2"), (r"\bone\b", "1"), (r"\beight\b", "8"), (r"\bnine\b", "9"), (r"\bseven\b", "7"),
                 (r"\btwelve\b", "12"), (r"\btwenty[ -]?six\b", "26"), (r"\bthirty[ -]?five\b", "35"), (r"\bzero point\b|\bpoint\b", "0."), (r"(\d)\s*(?:billion|bee|be|b)\b", r"\1b"), (r"0\.\s+", "0.")):
        t = re.sub(a, b, t)
    rows = [r for r in app.models.installed() if r.get("exists", True) and (r.get("kind") or "chat") == "chat"]
    try:
        rows += app.models.providers.models(enabled_only=True)
    except Exception:                                    # noqa: BLE001 — online models are an extra here
        pass
    size = re.search(r"(?<![\d.])(\d+(?:\.\d+)?)b\b", t)
    words_ = [w for w in re.findall(r"[a-z]+|\d+(?:\.\d+)?b?", t) if w not in ("the", "model", "use", "a", "one", "b", "to", "please", "load", "switch", "parameter", "parameters")]
    scored = []
    for r in rows:
        name = str(r["name"]).lower()
        has = re.findall(r"(?<![\d.a-z])(\d+(?:\.\d+)?)b\b", re.sub(r"[_-]", " ", name))
        if size and size.group(1) not in has[:1]:
            continue
        n = 2 * bool(size) + sum(w in name for w in words_ if len(w) > 2)
        if n:
            scored.append((n, r))
    scored.sort(key=lambda x: -x[0])
    return [r for n, r in scored if n == scored[0][0]] if scored else []


async def use_model(ctx, model):
    db = ctx.app.db
    if clean(model) in ("usual", "usual one", "usual model", "default", "default model", "auto", "automatic"):
        db.set_setting("voice_model", "")
        ctx.app.bus.publish("settings_changed")
        return "Okay, I'll choose the model myself again."
    rows = find_model(ctx.app, model)
    if not rows:
        have = ", ".join(str(r["name"])[:40] for r in ctx.app.models.installed()[:6])
        raise ToolError(f"There is no model like that here. You have {have}." if have else "No model is installed yet.")
    if len(rows) > 1 and len({r["name"] for r in rows}) > 1:
        rows.sort(key=lambda r: r.get("size") or 0)
    hit = rows[0]
    db.set_setting("voice_model", hit["id"])
    db.update("chats", ctx.chat["id"], {"model": hit["id"]})
    ctx.app.bus.publish("settings_changed")
    ctx.app.bus.publish("chats_changed", project_id=ctx.chat.get("project_id"))
    if ctx.app.live.session:
        asyncio.get_running_loop().call_later(0.5, ctx.app.live.session.warm)       # loaded while the user goes on talking
    return f"From now on I use {hit['name']}."


async def models(ctx, do="list", model=""):
    """What is here, what is loaded, how fast it is and what it is good at; load, unload, test."""
    app = ctx.app
    from .. import abilities
    if do in ("load", "unload", "test") and model and clean(model) not in ("all", "all models", "everything", "every model", "them all"):
        found = find_model(app, model)
        if not found:
            raise ToolError(f"There is no model like {model} here.")
        hit = found[0]
    else:
        hit = None
    if do == "unload":
        busy = [s.model_id for s in app.runtime.servers.values() if s.users and (not hit or s.model_id == hit["id"])]
        gone = await app.runtime.release(only=[hit["id"]] if hit else None)
        names = [(app.models.get_any(g if isinstance(g, str) else g.get("model_id")) or {}).get("name") or str(g) for g in gone]
        return (f"Unloaded {', '.join(names)}." if names else "Nothing to unload." if not busy else "") + (" It is in use right now, so it stays until that is done." if busy else "")
    if do == "load":
        if not hit:
            raise ToolError("Which model?")

        async def load():
            async with app.runtime.lease(hit["id"]):
                pass
            app.bus.publish("notify", title=f"{hit['name']} is loaded", level="info", body="")
        app.spawn(load())
        return f"I'm loading {hit['name']}."
    if do == "test":
        got = app.exam.start([hit["id"]] if hit else None)
        return f"I'm testing {len(got['models'])} model{'s' if len(got['models']) > 1 else ''} now. It takes some minutes each, and I'll tell you when it's done."
    profs, view = abilities.profiles(app), app.exam.view()
    rows = []
    for c in abilities.candidates(app, ctx.chat, ctx.project):
        reads, writes = app.forecaster.speeds(c["id"])
        good = view.get(c["id"], {}).get("good") or [abilities.LABEL[k] for k, s in (profs.get(c["id"]) or {}).get("skills", {}).items() if s.get("score") == 1.0 and k in abilities.LABEL]
        bits = ["online" if c["kind"] == "cloud" else f"{c['size_gb']} GB", "loaded" if c["loaded"] and c["kind"] != "cloud" else ""]
        bits += [f"writes {writes:.0f} tokens a second" if c["kind"] != "cloud" and c["speed"] else "", f"good at {', '.join(good[:5])}" if good else "not tested yet"]
        rows.append(f"{c['name']} ({'; '.join(b for b in bits if b)})")
    return "\n".join(rows) or "No model is installed yet."


async def best_model(ctx, work):
    from .. import abilities
    kind = abilities.kind_of(work) or next((k for k, l, _ in abilities.SKILLS if clean(work) in (k, l)), None)
    if not kind:
        raise ToolError("For what kind of work? Coding, writing, data, research, reasoning, planning …")
    profs = abilities.profiles(ctx.app)
    rows = sorted(((s["score"], s["ran"], c) for c in abilities.candidates(ctx.app, ctx.chat, ctx.project) for s in [(profs.get(c["id"]) or {}).get("skills", {}).get(kind)] if s and s["ran"]),
                  key=lambda r: (-r[0], -r[1], -r[2]["speed"]))
    if not rows:
        return f"None of your models was tested for {abilities.LABEL[kind]} yet. Say, test my models."
    top = rows[0]
    return f"For {abilities.LABEL[kind]}, {top[2]['name']}: it passed {round(top[0] * top[1])} of {top[1]} tests." + (f" Next is {rows[1][2]['name']}, with {round(rows[1][0] * rows[1][1])} of {rows[1][1]}." if len(rows) > 1 else "")


async def which_model(ctx):
    live = ctx.app.live
    row = ctx.app.models.get_any(live.model(ctx.app.db.get("chats", ctx.chat["id"]))) or {}
    return f"I'm using {row['name']}." if row else "No model is installed yet."


async def room_sounds(ctx):
    from ..spoken import noise_name
    got = await ctx.app.live.hear_room()
    if not got.get("known"):
        raise ToolError("I can only make out speech. To recognise other sounds, get Room sounds under Audio, Talk.")
    name, back = noise_name([x for x in got["sounds"] if x[0] not in ("Silence", "Speech")]), noise_name(got["all"])
    if name in ("", "silence"):
        return "I heard nothing in particular. It's quiet here."
    return f"That sounded like {name}." + (f" In the background I hear {back}." if back and back not in (name, "silence", "someone talking") else "")


async def start_agent(ctx, task, harness="", model=""):
    """An agent of its own, in a chat of its own: the conversation goes on meanwhile."""
    rows = [h for h in ctx.app.harnesses.all() if h.get("enabled", True)]
    names = best(harness, [h["name"] for h in rows] + [h["id"] for h in rows]) if harness else []
    if harness and not names:
        raise ToolError("Harnesses: " + ", ".join(h["name"] for h in rows))
    h = next((x for x in rows if names and names[0] in (x["name"], x["id"])), None)
    found = find_model(ctx.app, model) if model else []
    if not found:                                        # 2.64.0: the model that does this kind of work best here
        from ..abilities import suited
        mid, _ = suited(ctx.app, task, ctx.app.models.default_model())
        found = [{"id": mid}] if mid else []
    chat = ctx.app.create_chat(project_id=ctx.project["id"] if ctx.project else None, harness=h["id"] if h else ctx.app.harnesses.default_id(),
                               model=found[0]["id"] if found else None, title=" ".join(str(task).split())[:70])
    ctx.app.start_turn(chat["id"], str(task), notify=True)
    return f"{h['name'] if h else 'An agent'} is working on it. I'll tell you when it's done."


# ------------------------------------------------------------------------------------------------- the calendar
def reads(e):
    at = datetime.fromisoformat(e["start"])
    return f"{e['title']} {spoken_day(at)}" + (f" at {spoken_time(at)}" if e["minutes"] else "")


async def calendar_look(ctx, day=""):
    d = ctx.app.diary
    now = datetime.now()
    if re.search(r"week", str(day)):
        start = now + timedelta(days=7 - now.weekday()) if "next" in str(day) else now
        start = start.replace(hour=0, minute=0) if "next" in str(day) else start
        end, name = (start + timedelta(days=7 if "next" in str(day) else 7 - now.weekday())).replace(hour=0, minute=0), "next week" if "next" in str(day) else "this week"
    elif clean(day) in ("", "next", "anything", "upcoming"):
        start, end, name = now, now + timedelta(days=30), "coming up"
    else:
        got = moment(day)
        if not got:
            raise ToolError("Say a day, such as today, tomorrow or Friday")
        start = max(now, got[0].replace(hour=0, minute=0)) if got[0].date() == now.date() else got[0].replace(hour=0, minute=0)
        end, name = got[0].replace(hour=0, minute=0) + timedelta(days=1), spoken_day(got[0])
    rows = d.between(start, end)
    if not rows:
        return f"Nothing is {'on your calendar ' + name if name != 'coming up' else 'coming up in the next month'}."
    rows = rows[:1] if clean(day) == "next" else rows
    one = name in ("today", "tomorrow") or name.split(",")[0] in ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
    said = [f"{e['title']}" + (f" at {spoken_time(datetime.fromisoformat(e['start']))}" if e["minutes"] else ", all day") if one else reads(e) for e in rows[:8]]
    return (f"{name[0].upper() + name[1:]} you have " if one else "You have ") + "; ".join(said) + (f"; and {len(rows) - 8} more" if len(rows) > 8 else "") + "."


async def calendar_add(ctx, title, when, minutes=None, people="", place="", remind=10):
    got = moment(str(when))
    if not got:
        raise ToolError("When? Say a day and a time, such as tomorrow at 3 pm.")
    row, clash = ctx.app.diary.add(title, got[0], level(minutes) if level(minutes) is not None else got[1], people, place, level(remind) if level(remind) is not None else 10)
    return f"It's in your calendar: {reads(row)}." + (f" That is at the same time as {clash[0]['title']}." if clash else "")


def one_event(ctx, words):
    found = ctx.app.diary.find(words)
    if not found:
        raise ToolError(f"There is nothing like {words} in your calendar.")
    if len(found) > 1:
        raise ToolError("Which one? " + "; ".join(reads(e) for e in found[:4]) + "?")
    return found[0]


async def calendar_change(ctx, event, when="", title="", minutes=None, people="", place=""):
    e = one_event(ctx, event)
    new = {"title": title or None, "people": people or None, "place": place or None, "minutes": level(minutes)}
    if when:
        got = moment(str(when))
        if not got:
            raise ToolError("When? Say a day and a time, such as Friday at 10.")
        at, old = got[0], datetime.fromisoformat(e["start"])
        if not re.search(r"today|tonight|tomorrow|day|\d{4}-|january|february|march|april|\bmay\b|june|july|august|september|october|november|december|week|\bin\b", str(when).lower()):
            at = old.replace(hour=at.hour, minute=at.minute)      # "move it to four": the same day
        elif got[1] == 0 and e["minutes"]:
            at = at.replace(hour=old.hour, minute=old.minute)     # "move it to Friday": the same time
        new["start"] = at.isoformat()
        if got[1]:
            new["minutes"] = got[1]
    row = ctx.app.diary.change(e["id"], **{k: v for k, v in new.items() if v is not None})
    return f"Changed: {reads(row)}."


async def calendar_remove(ctx, event):
    e = one_event(ctx, event)
    ctx.app.diary.remove(e["id"])
    return f"Removed from your calendar: {reads(e)}."


S = lambda props, req=(): {"type": "object", "properties": props, "required": list(req)}  # noqa: E731
T, NUM = {"type": "string"}, {"type": "number"}
TOOLS = [
    Tool("sound_volume", "Set the computer's volume: percent, or change (+10, -10), or mute true/false.",
         S({"percent": NUM, "change": NUM, "mute": {"type": "boolean"}, "output": {**T, "description": "which speaker or headphones; empty: the one in use"}}),
         sound_volume, "control", label="Volume", summary=lambda a: "Mute" if a.get("mute") else f"Volume {a.get('percent') if a.get('percent') is not None else a.get('change', '')}"),
    Tool("screen_brightness", "Set the brightness of a screen: percent, or change (+15, -15).",
         S({"percent": NUM, "change": NUM, "screen": {**T, "description": "laptop, external, all, or a screen's name"}}),
         screen_brightness, "control", label="Screen brightness", summary=lambda a: f"Brightness {a.get('percent') if a.get('percent') is not None else a.get('change', '')} {a.get('screen') or ''}"),
    Tool("open_app", "Start an app that is installed on this computer, by its name.", S({"name": T}, ["name"]), open_app, "control",
         label="Open an app", summary=lambda a: f"Open {a.get('name')}"),
    Tool("play_game", "Start a game, by its name; without a name it says which games there are.", S({"name": T}), play_game, "control",
         label="Start a game", summary=lambda a: f"Play {a.get('name') or 'a game'}"),
    Tool("game_control", "Press keys in the KimiLM game that is open: left, right, up, down, jump, start, pause, restart, or letters.",
         S({"moves": T}, ["moves"]), game_control, "control", label="Play", summary=lambda a: f"Press {a.get('moves')}"),
    Tool("find_files", "Find files and folders anywhere on this computer by words of their name.",
         S({"name": T, "kind": {**T, "description": "pdf, word, excel, presentation, picture, video or music"}}, ["name"]), find_files, "control",
         label="Find files", summary=lambda a: f"Look for {a.get('name')}"),
    Tool("open_on_computer", "Open a file, a folder or a web page on the user's screen (a path, a name, or an address).", S({"target": T}, ["target"]),
         open_on_computer, "control", label="Open", summary=lambda a: f"Open {a.get('target')}"),
    Tool("connect_device", "Connect or disconnect a paired Bluetooth device, by its name.", S({"device": T, "connect": {"type": "boolean"}}, ["device"]),
         connect_device, "control", label="Bluetooth", summary=lambda a: f"{'Disconnect' if a.get('connect') is False else 'Connect'} {a.get('device')}"),
    Tool("media_control", "Play, pause, next or previous for the music or video that is playing.", S({"action": {"enum": ["play", "pause", "next", "previous"]}}, ["action"]),
         media_control, "control", label="Player", summary=lambda a: str(a.get("action"))),
    Tool("computer_report", "How the computer is doing now (processor, memory, disk, battery) and what KimiLM used (tokens, time, energy), in numbers.",
         S({"what": {"enum": ["both", "computer", "usage"]}, "days": NUM}), computer_report, "control", label="Look at usage and performance",
         summary=lambda a: "Usage and performance"),
    Tool("use_model", "Choose and load the model that answers in this conversation, by name or size; 'default' for the usual one.", S({"model": T}, ["model"]),
         use_model, "control", label="Choose the model", summary=lambda a: f"Use {a.get('model')}"),
    Tool("models", "The models on this computer: list (what is there, loaded, speed, what each is good at), load, unload (one, or all to free memory), or test them.",
         S({"do": {"enum": ["list", "load", "unload", "test"]}, "model": T}), models, "control", label="Models", summary=lambda a: f"{a.get('do') or 'list'} {a.get('model') or ''}".strip()),
    Tool("best_model", "Which model is best for a kind of work (coding, writing, data, research, reasoning, planning …), by its tests here.", S({"work": T}, ["work"]), best_model, "control",
         label="Best model", summary=lambda a: f"Best model for {a.get('work')}"),
    Tool("which_model", "Which model answers in this conversation.", S({}), which_model, "control", label="Which model", summary=lambda a: "Which model"),
    Tool("room_sounds", "What sounds the microphone heard in the room in the last seconds.", S({}), room_sounds, "control", label="Listen to the room",
         summary=lambda a: "What was that sound?"),
    Tool("start_agent", "Give a task that takes more than a moment (research, a report, code) to an agent that works in the background. Write the whole task. "
         "harness: which way of working, by name.", S({"task": T, "harness": T, "model": T}, ["task"]), start_agent, "control",
         label="Start an agent", summary=lambda a: f"{a.get('harness') or 'Agent'}: {str(a.get('task') or '')[:200]}"),
    Tool("calendar_look", "What is in the user's calendar: today, tomorrow, a day, this week, or next.", S({"day": T}), calendar_look, "control",
         label="Calendar", summary=lambda a: f"Calendar: {a.get('day') or 'coming up'}"),
    Tool("calendar_add", "Put a meeting or event in the calendar.", S({"title": T, "when": {**T, "description": "such as: tomorrow at 3 pm, or 2027-01-05 15:00"},
         "minutes": NUM, "people": T, "place": T, "remind": {**NUM, "description": "minutes before; 10"}}, ["title", "when"]), calendar_add, "control",
         label="Add to the calendar", summary=lambda a: f"{a.get('title')}, {a.get('when')}"),
    Tool("calendar_change", "Move or change an event in the calendar (event: words of its title).",
         S({"event": T, "when": T, "title": T, "minutes": NUM, "people": T, "place": T}, ["event"]), calendar_change, "control",
         label="Change the calendar", summary=lambda a: f"{a.get('event')} → {a.get('when') or a.get('title') or ''}"),
    Tool("calendar_remove", "Take an event out of the calendar.", S({"event": T}, ["event"]), calendar_remove, "control", changes=True,
         label="Remove from the calendar", summary=lambda a: f"Remove {a.get('event')} from the calendar"),
]
MINE = {"calendar_look", "calendar_add", "calendar_change", "calendar_remove"}
__all__ = ["TOOLS", "MINE", "recase"]
