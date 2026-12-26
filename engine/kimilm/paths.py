"""Where things live.

DATA   = the user's data folder (database, workspaces, user skills/harnesses/plugins, logs).
MODELS = model files (can be moved to another drive in Settings; defaults to DATA/models).
ENGINE = this package's folder (built-in harnesses, skills and plugins ship beside it).
RES    = the packaged app's resources folder (bundled llama.cpp, embedded Python), if any.
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ENGINE = Path(__file__).resolve().parent.parent
BUILTIN = ENGINE / "builtin"
DB_NAME = "kimilm.sqlite3"


MOUNTS = re.compile(r"^(/run/media/[^/]+/([^/]+)|/media/[^/]+/([^/]+)|/media/([^/]+)|/mnt/([^/]+)|/Volumes/([^/]+))")


def drive_absent(folder):
    """Is this folder on a drive that is not there? (a mount folder that does not exist, a Windows letter
    without a drive)"""
    folder = Path(folder)
    if os.name == "nt":
        return bool(folder.drive) and not Path(folder.anchor).exists()
    m = MOUNTS.match(str(folder))
    return bool(m) and not Path(m.group(1)).exists()


def mount_drive(folder):
    """Ask the desktop's disk service to mount the drive a folder is on, by its label, as a click on it in the
    Files app does. Linux only, never asks for a password; True when the folder is there afterwards."""
    folder = Path(folder)
    m = re.match(r"^/run/media/[^/]+/([^/]+)", str(folder))
    if not m or not sys.platform.startswith("linux") or not shutil.which("udisksctl"):
        return False
    label = "".join(c if c.isalnum() or c in "#+-.:=@_" else "".join(f"\\x{b:02x}" for b in c.encode())
                    for c in m.group(1))              # as udev writes a label in /dev/disk/by-label
    device = Path("/dev/disk/by-label") / label
    if not device.exists():
        return False
    try:
        subprocess.run(["udisksctl", "mount", "-b", str(device), "--no-user-interaction"], timeout=15,
                       capture_output=True, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return False
    return folder.is_dir()


class Paths:
    models_missing = None          # the chosen models folder while its drive is not there (models_dir)

    def __init__(self, data_dir=None, resources_dir=None):
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share")
        default = base / "KimiLM"
        self.data = Path(data_dir or os.environ.get("KIMILM_DATA_DIR") or default).resolve()
        res = resources_dir or os.environ.get("KIMILM_RESOURCES")
        self.resources = Path(res).resolve() if res else None
        for sub in ("workspaces", "skills", "harnesses", "plugins", "plugin-data", "jobs", "logs", "runtimes",
                    "uploads", "exports"):
            (self.data / sub).mkdir(parents=True, exist_ok=True)

    @property
    def db(self):
        return self.data / DB_NAME

    def models_dir(self, settings=None):
        """The folder for model files. 2.56.0: when the chosen one is on a drive that is not there (not connected,
        or not mounted yet), the app's own folder is used until it is back. Before, the engine tried to create the
        folder of a missing drive, was refused, and the whole app did not start (reported on 26 December)."""
        custom = (settings or {}).get("models_dir")
        self.models_missing = None
        if custom:
            folder = Path(custom)
            try:
                if folder.is_dir():
                    return folder
                if not drive_absent(folder):       # never make a folder where a drive should be
                    folder.mkdir(parents=True, exist_ok=True)
                    return folder
            except OSError:
                pass
            self.models_missing = str(folder)
        folder = self.data / "models"
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def workspace(self, chat_id):
        folder = self.data / "workspaces" / chat_id
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def plugin_data(self, plugin_id):
        folder = self.data / "plugin-data" / plugin_id
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def bundled_runtime(self, backend):
        """llama.cpp shipped inside the installer (CPU build)."""
        if self.resources:
            folder = self.resources / "llama" / backend
            if folder.exists():
                return folder
        return None

    @property
    def python(self):
        """The Python that runs pipelines, skills' scripts and run_python: the engine's own interpreter."""
        return sys.executable
