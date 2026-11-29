"""Game mode (2.41.0, scope G4): while a game is in front, the computer favours it, and everything goes back after.

On Linux (KimiOS and Fedora among them):
  power       the power profile goes to "performance" (power-profiles-daemon: powerprofilesctl), and back to what it
              was when the game is closed or hidden
  quiet       GNOME's notification banners are held back (gsettings org.gnome.desktop.notifications show-banners),
              and shown again after
  KimiOS      if a `kimios` command offers `game-mode`, it is used instead, so the system can do more (CPU governor,
              compositor settings) without KimiLM knowing how
Other systems are left as they are (Windows' power plans belong to the person). Setting `game_mode` (on by default)
turns it off. Every change is undone when the game goes away, when KimiLM stops, and if KimiLM starts and finds a
change it made earlier still in place."""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import sys


async def _run(*argv, timeout=5):
    try:
        p = await asyncio.create_subprocess_exec(*argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        out, _ = await asyncio.wait_for(p.communicate(), timeout)
        return p.returncode, (out or b"").decode(errors="replace").strip()
    except (OSError, asyncio.TimeoutError):
        return -1, ""


class GameMode:
    def __init__(self, app):
        self.app = app
        self.on = False
        self.saved = {}                 # what was there before: {"profile": "balanced", "banners": "true"}
        self.lock = asyncio.Lock()
        self.games = set()              # games in front now (windows can overlap)

    @property
    def enabled(self):
        return sys.platform.startswith("linux") and self.app.db.setting("game_mode", True) is not False

    def _state_file(self):
        return self.app.paths.data / "game-mode.json"

    def status(self):
        return {"enabled": self.enabled, "on": self.on, "saved": self.saved, "games": sorted(self.games),
                "can": {"kimios": bool(shutil.which("kimios")), "power": bool(shutil.which("powerprofilesctl")),
                        "quiet": bool(shutil.which("gsettings"))}}

    async def game(self, app_id, shown):
        """A game was shown (or hidden/closed) in KimiLM."""
        async with self.lock:
            (self.games.add if shown else self.games.discard)(str(app_id))
            want = bool(self.games) and self.enabled
            if want and not self.on:
                await self._enter()
            elif not want and self.on:
                await self._leave()
        return self.status()

    async def _enter(self):
        saved = {}
        if shutil.which("kimios"):
            code, _ = await _run("kimios", "game-mode", "on")
            if code == 0:
                saved["kimios"] = True
        if not saved.get("kimios"):
            if shutil.which("powerprofilesctl"):
                code, cur = await _run("powerprofilesctl", "get")
                if code == 0 and cur and cur != "performance":
                    if (await _run("powerprofilesctl", "set", "performance"))[0] == 0:
                        saved["profile"] = cur
            if shutil.which("gsettings") and os.environ.get("DBUS_SESSION_BUS_ADDRESS"):
                code, cur = await _run("gsettings", "get", "org.gnome.desktop.notifications", "show-banners")
                if code == 0 and cur == "true":
                    if (await _run("gsettings", "set", "org.gnome.desktop.notifications", "show-banners", "false"))[0] == 0:
                        saved["banners"] = cur
        self.saved, self.on = saved, True
        try:
            self._state_file().write_text(json.dumps(saved), encoding="utf-8")
        except OSError:
            pass
        self.app.log(f"game mode on: {saved or 'nothing to change here'}")

    async def _leave(self, saved=None):
        saved = self.saved if saved is None else saved
        if saved.get("kimios"):
            await _run("kimios", "game-mode", "off")
        if saved.get("profile"):
            await _run("powerprofilesctl", "set", saved["profile"])
        if saved.get("banners"):
            await _run("gsettings", "set", "org.gnome.desktop.notifications", "show-banners", saved["banners"])
        self.saved, self.on = {}, False
        try:
            self._state_file().unlink(missing_ok=True)
        except OSError:
            pass
        self.app.log("game mode off")

    async def recover(self):
        """At start: undo what an earlier KimiLM left on (it stopped while a game was in front)."""
        f = self._state_file()
        if f.is_file():
            try:
                saved = json.loads(f.read_text(encoding="utf-8"))
            except ValueError:
                saved = {}
            await self._leave(saved)

    async def stop(self):
        async with self.lock:
            self.games.clear()
            if self.on:
                await self._leave()
