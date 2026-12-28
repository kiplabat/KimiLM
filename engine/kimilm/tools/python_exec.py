"""Run code: Python with the app's own Python (pandas, matplotlib, openpyxl are included), and commands in a shell
(PowerShell on Windows) for tests, git and build tools. Both run in the chat's folders, and they always ask first
unless the chat/task auto-approves.

2.48.0: on Linux the code is confined by the kernel to the folders the chat may use (confine.py, setting
`confine_code`): it and everything it starts can read the system and this Python, read and change the chat's
folders, and nothing else; its home folder is a folder of its own inside the chat's workspace. On Windows and macOS
code still runs with everything the user may do (said in Settings). A run can say what it is for (`description`,
shown to the user), a command's working folder carries over to the chat's next command (not on Windows), and
output too long to return is kept whole in a file.

When code fails, the result points at the failing line of the script with a few lines around it, so a model can
fix its own code and run it again (the loop guard allows re-running after a change).

2.19.0: both run through `procs.Procs.run`: a program is ended with everything it started when it runs too long
or the agent's task ends; it runs at low priority, a few at a time; the time limit has a ceiling. In run_python,
`from kimilm import call` calls the agent's connected services from the code (`pyhelper/kimilm.py`)."""
import asyncio
import os
import re
import sys
import time
from pathlib import Path

from .. import confine, installer
from ..procs import HELPERS, python_argv
from . import Tool, ToolDenied, ToolError

OUTPUT_LIMIT = 9000
DENIED = re.compile(r"Permission denied|PermissionError|Operation not permitted|EACCES", re.I)


def confining(ctx):
    """Is code of this chat confined to its folders? (The setting is on and this kernel can do it.)"""
    return bool(ctx.app.db.setting("local_checks", True)) and bool(ctx.app.db.setting("confine_code", True)) and (
        bool(confine.available()) or bool(confine.kind() and ctx.app.db.setting("confine_elsewhere", False)))


def home_of(ctx):
    """The home folder confined code gets: its own, inside the chat's workspace, so that programs which look for
    their settings and caches at home find a place they may use instead of a refusal."""
    home = ctx.workspace / ".home"
    home.mkdir(parents=True, exist_ok=True)
    return home


def confined(ctx, argv, cwd, env):
    """(the command line to start, True when it is confined). Confined: read and change the chat's folders, its
    workspace and the folder it runs in; read the system, this Python, the app's code, what agents installed and
    the skills; nothing else. The app's own data (its database, its stored keys) is not among them."""
    if not confining(ctx):
        return argv, False
    rw = [*ctx.roots, cwd, home_of(ctx)]
    ro = [sys.prefix, sys.base_prefix, sys.exec_prefix, Path(confine.__file__).resolve().parent.parent,
          installer.tools_dir(ctx.app), *[Path(r) for r in ctx.readonly]]
    if getattr(ctx.app.paths, "resources", None):
        ro.append(ctx.app.paths.resources)
    env["HOME"] = str(home_of(ctx))
    env.setdefault("XDG_CACHE_HOME", str(home_of(ctx) / ".cache"))
    if confine.kind() == "integrity":                      # Windows: a place for temporary files it may write to
        tmp = home_of(ctx) / "tmp"
        tmp.mkdir(exist_ok=True)
        env.update(TEMP=str(tmp), TMP=str(tmp))
    return confine.command(argv, rw=rw, ro=ro), True


def denied_hint(ctx, out):
    """What a model is told when confined code was refused a file: where it may work, so it does not try again."""
    if not DENIED.search(out or ""):
        return ""
    return ("\nHint: code runs confined to this chat's folders (" + ", ".join(str(r) for r in ctx.roots) + "). It "
            "cannot read or change anything else on this computer, and trying again the same way gives the same "
            "refusal. Work on files inside those folders; if the task needs another folder, say so (the user "
            "adds it to the chat).")


def keep_output(ctx, out, tool, head):
    """Output too long to return: the start and the end, and where the whole of it is (2.48.0: it was cut and
    the middle was lost). head: the share of the limit given to the start."""
    if len(out) <= OUTPUT_LIMIT:
        return out
    where = ""
    turn = getattr(ctx, "turn", None)
    if turn is not None:
        try:
            where = f": the whole output ({len(out):,} characters) is in {turn.keep_result(out, None, tool)}"
        except Exception:                           # the output is still returned, cut
            where = ""
    first = int(OUTPUT_LIMIT * head)
    return out[:first] + f"\n…(output trimmed{where})…\n" + out[-(OUTPUT_LIMIT - first):]


def _snapshot(folder):
    out = {}
    try:
        for p in folder.rglob("*"):
            if p.is_file() and ".runs" not in p.parts:
                out[str(p)] = p.stat().st_mtime
                if len(out) > 5000:
                    break
    except OSError:
        pass
    return out


def limit_of(ctx, asked):
    """The time a program may run: what the call asks, never more than `code_timeout_max_seconds` (2.19.0: a
    model once asked for hours)."""
    usual = int(ctx.app.db.setting("python_timeout_seconds", 180) or 180)
    most = int(ctx.app.db.setting("code_timeout_max_seconds", 900) or 900)
    try:
        asked = int(asked) if asked not in (None, "") else usual
    except (TypeError, ValueError):
        asked = usual
    return max(5, min(asked, most))


def owner_of(ctx):
    return ctx.job_id


def waiting(ctx):
    def said(text):
        if text is None:
            ctx.progress("Waiting for another program to finish (at most "
                         f"{ctx.app.db.setting('code_runs_at_once', 2)} run at once)…")
    return said


async def run_python(ctx, code, timeout=None, description="", routine=False):
    timeout = limit_of(ctx, timeout)
    runs = ctx.workspace / ".runs"
    runs.mkdir(parents=True, exist_ok=True)
    script = runs / f"run_{int(time.time() * 1000)}.py"
    script.write_text(code, encoding="utf-8")
    cwd = ctx.primary
    before = await asyncio.to_thread(_snapshot, cwd)
    env = installer.with_path(ctx.app, {**os.environ, "MPLBACKEND": "Agg", "PYTHONIOENCODING": "utf-8",
                                        "PYTHONUTF8": "1", "KIMILM_WORKSPACE": str(ctx.workspace)})
    env.pop("KIMILM_TOKEN", None)
    bridge = ctx.app.bridge.open(ctx) if getattr(ctx, "turn", None) is not None else None
    if bridge:                                         # kimilm.call(...) reaches this agent's connectors
        env.update(bridge["env"])
    said = " ".join(str(description or "").split())[:120]
    ctx.emit("status", text=f"Running Python: {said}" if said else "Running Python…")
    try:
        argv = python_argv(script, HELPERS, extra=[installer.python_dir(ctx.app)])   # packages agents installed
        argv, held = confined(ctx, argv, cwd, env)
        code_, out = await ctx.app.procs.run(argv, cwd=cwd, env=env, timeout=timeout,
                                             kind="python", label=said or (code.strip().splitlines() or [""])[0],
                                             owner=owner_of(ctx), on_line=waiting(ctx))
    except asyncio.TimeoutError:
        raise ToolError(f"The code ran longer than {timeout} seconds and was stopped, with every program it "
                        "started. Make it faster or do less in one run (save results to files and continue from "
                        "them), or pass a larger timeout if the work really needs it.") from None
    finally:
        if bridge:
            ctx.app.bridge.close(bridge["token"])
    after = await asyncio.to_thread(_snapshot, cwd)
    changed = [p for p, t in after.items() if before.get(p) != t]
    hint = denied_hint(ctx, out) if held and code_ != 0 else ""
    out = keep_output(ctx, out, "run_python", 0.5)
    for p in changed[:20]:
        ctx.emit("file_changed", path=p, action="written")
    files = ("\nFiles created/changed:\n" + "\n".join(changed[:20])) if changed else ""
    if code_ != 0:
        return (f"FAILED (exit code {code_})\n{out.strip() or '(no output)'}{where_it_failed(out, script, code)}"
                f"{hint}{files}\nRead the error, fix the cause in your code, and run it again (do not repeat the "
                "same code).")
    kept = ""
    turn = getattr(ctx, "turn", None)
    if routine and turn is not None and hasattr(turn, "offer_routine"):
        # 2.53.0: in a scheduled task, a program that did the whole run is kept, and later runs execute it
        kept = "\n" + turn.offer_routine(code, said)
    return f"exit code 0\n{out.strip() or '(no output)'}{files}{kept}"


TRACE_LINE = re.compile(r'File "([^"]+)", line (\d+)')


def where_it_failed(stderr, script, code):
    """The failing line of the script with its neighbours, and a hint for common errors."""
    lines = code.splitlines()
    hits = [int(n) for f, n in TRACE_LINE.findall(stderr or "") if os.path.basename(f) == script.name]
    out = ""
    if hits and 0 < hits[-1] <= len(lines):
        n = hits[-1]
        around = [f"{'>>' if i == n else '  '} {i:>4}  {lines[i - 1]}" for i in range(max(1, n - 3), min(len(lines), n + 2) + 1)]
        out += f"\n\nThe error is at line {n} of your code:\n" + "\n".join(around)
    missing = re.search(r"No module named '([\w.]+)'", stderr or "")
    if missing:
        out += (f"\nHint: the module '{missing.group(1)}' is not installed in the app's Python. Install it with "
                f"install_program(name='{missing.group(1).split('.')[0]}', kind='python') and run the code again.")
    if "FileNotFoundError" in (stderr or ""):
        out += "\nHint: paths are relative to the chat's main folder; list_files shows what is there."
    return out


def working_folder(ctx, folder=""):
    """Where a command runs: the folder the call names; else the folder the chat's last command ended in (2.48.0:
    `cd` carries over, as in a terminal), if it is still there and still one of the chat's; else the main folder."""
    if folder:
        return ctx.resolve(folder, write=True)
    last = ctx.app.__dict__.setdefault("command_folders", {}).get(ctx.chat.get("id"))
    if last:
        try:
            kept = ctx.resolve(last, write=True)
            if kept.is_dir():
                return kept
        except ToolDenied:
            pass
    return ctx.primary


def remember_folder(ctx, marker, cwd):
    """Read where the command ended (the wrapper wrote it to `marker`) and keep it for the chat's next command.
    Returns the new folder when it changed and is one the chat may use, else None."""
    try:
        ended = Path(marker.read_text(encoding="utf-8").strip())
        marker.unlink()
    except (OSError, ValueError):
        return None
    try:
        ended = ctx.resolve(ended, write=True)
    except ToolDenied:
        return None                                # it walked out of the chat's folders: the next one starts inside
    ctx.app.__dict__.setdefault("command_folders", {})[ctx.chat.get("id")] = str(ended)
    return ended if ended != cwd else None


async def run_command(ctx, command, folder="", timeout=None, description=""):
    timeout = limit_of(ctx, timeout)
    cwd = working_folder(ctx, folder)
    if not cwd.is_dir():
        raise ToolError(f"{cwd} is not a folder")
    env = installer.with_path(ctx.app, {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1",
                                        "KIMILM_WORKSPACE": str(ctx.workspace)})
    env.pop("KIMILM_TOKEN", None)
    if os.name == "nt":
        argv = ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command",
                "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; $ProgressPreference='SilentlyContinue'; "
                + command]
        marker = None
    else:
        # the folder the command ends in is written down, so that the chat's next command starts there
        runs = ctx.workspace / ".runs"
        runs.mkdir(parents=True, exist_ok=True)
        marker = runs / f"cwd_{int(time.time() * 1000)}"
        env["KIMILM_CWD_FILE"] = str(marker)
        argv = ["/bin/bash", "-lc", command + '\n__kimilm_rc=$?\npwd -P > "$KIMILM_CWD_FILE" 2>/dev/null\n'
                                              'exit $__kimilm_rc']
    said = " ".join(str(description or "").split())[:120]
    ctx.emit("status", text=f"Running: {said or command[:80]}")
    before = await asyncio.to_thread(_snapshot, cwd)
    argv, held = confined(ctx, argv, cwd, env)
    try:
        code_, out = await ctx.app.procs.run(argv, cwd=cwd, env=env, timeout=timeout, kind="command",
                                             label=said or command, owner=owner_of(ctx), on_line=waiting(ctx))
    except asyncio.TimeoutError:
        raise ToolError(f"The command ran longer than {timeout} seconds and was stopped, with every program it "
                        "started (it may be waiting for input; pass options that make it non-interactive)") from None
    except FileNotFoundError as exc:
        raise ToolError(f"Could not start the shell: {exc}") from exc
    after = await asyncio.to_thread(_snapshot, cwd)
    changed = [p for p, t in after.items() if before.get(p) != t]
    for p in changed[:20]:
        ctx.emit("file_changed", path=p, action="written")
    hint = denied_hint(ctx, out) if held and code_ != 0 else ""
    out = keep_output(ctx, out, "run_command", 0.25)      # errors are usually at the end: keep more of the end
    files = ("\nFiles created/changed:\n" + "\n".join(changed[:20])) if changed else ""
    head = f"exit code {code_}" if code_ == 0 else f"FAILED (exit code {code_})"
    moved = remember_folder(ctx, marker, cwd) if marker is not None else None
    now_in = f"\nThe working folder is now {moved}: your next command starts there." if moved else ""
    return f"{head} in {cwd}\n{out.strip() or '(no output)'}{hint}{files}{now_in}"


WHAT_FOR = {"type": "string", "description": "what this run is for, in a few plain words (shown to the user)"}
TOOLS = [
    Tool("run_python", "Run a Python script (pandas, numpy, scipy, scikit-learn, matplotlib, seaborn, requests, "
         "openpyxl, python-docx, python-pptx and lxml are there) in the chat's main "
         "folder and return its printed output. Save charts/files to disk; print results you need. In the code, "
         "`from kimilm import call, call_many` calls your look-up tools (web_search, web_fetch, weather, read_file, "
         "…) and a connected service's tools from the code: call('tool_name', arg=value) returns the answer; "
         "call_many([('web_fetch', {'url': u}) for u in urls]) runs many at the same time and returns the answers "
         "in order (for many look-ups in one run).",
         {"type": "object", "properties": {"code": {"type": "string"}, "timeout": {"type": "integer"},
                                           "description": WHAT_FOR,
                                           "routine": {"type": "boolean", "description": (
                                               "Only in a scheduled task: true when this one program does the "
                                               "whole run. If it succeeds it is kept, and the task's later runs "
                                               "execute it without you.")}},
          "required": ["code"]},
         run_python, "python", changes=True, label="Run Python",
         summary=lambda a: (f"{a['description']}\n" if a.get("description") else "") + "Run Python:\n"
         + (a.get("code") or "")[:600]),
    Tool("run_command", "Run a command in a shell (PowerShell on Windows, bash elsewhere) in one of the chat's "
         "folders: tests (pytest, npm test), git, build tools, the computer's own Python or Node. Returns the exit "
         "code and output. Commands must not wait for input. A `cd` carries over to your next command.",
         {"type": "object", "properties": {"command": {"type": "string"},
                                           "folder": {"type": "string", "description": "folder to run in (default: "
                                                                                       "where your last command "
                                                                                       "ended, else the chat's main "
                                                                                       "folder)"},
                                           "timeout": {"type": "integer"}, "description": WHAT_FOR},
          "required": ["command"]},
         run_command, "python", changes=True, label="Run command",
         summary=lambda a: (f"{a['description']}\n" if a.get("description") else "")
         + f"Run in {a.get('folder') or 'the working folder'}:\n{(a.get('command') or '')[:600]}"),
]
