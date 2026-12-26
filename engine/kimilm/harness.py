"""Harnesses: how the agent works on a request.

type "loop"      the model works in a loop with tools. mode = chat (no tools) | agent (tools, step limit) |
                 planner (writes a short plan, then does each step, then reports) | research (fixed research
                 stages run by the app: search, read, download, notes, cited report) | team (a planner runs agents
                 as a task graph — see orchestrator.py: each agent starts when the results it needs are accepted,
                 and the planner reads every result and accepts it, sends it back, or changes the plan). A team
                 harness may set lead_role "strategist" (the planner is the strongest model, often online) and
                 worker_role (the role agents get a model by: "worker" runs them on this computer when possible).
                 review is kept for older harness files: the planner always reads every result now.
                 mission (2.9.0, missions.py) is a long-running task: the planner keeps a written understanding
                 of the problem, gives one step at a time to an agent, reads the handoff that agent leaves, and
                 decides the next step from it, until the task is done or a limit is reached.
                 roundtable (2.46.0, roundtable.py) is a discussion the app runs turn by turn: seats (voices with a
                 stance and skills) speak in turn for a number of turns or minutes, the app keeps the transcript
                 and the notes, and a summary closes it. "seats" fixes who sits at the table; without it the
                 table is set for each request.
"skills" (2.46.0) names skills whose instructions every agent with this harness has from the start, whatever its
tools: what it works by is then part of the harness and not left to the model to look up.
type "pipeline"  a fixed sequence of steps written in Python (like a dataset publisher). The model is
                 asked only bounded questions inside it; the engine runs it as a task and streams its progress.

A harness is a folder with harness.json and, optionally, prompt.md (instructions) or pipeline code.

2.56.0: every harness that is not code is edited where it is. Saving a change to a built-in (or a plugin's) harness
writes the changed version into the user's folder under the same id, and that version is the one that is used
everywhere; `reset` puts the shipped one back. An update of the app does not touch a changed harness.
A planner may also design a harness for a step (`design`): it is kept in data/harnesses-designed under an id that
starts with "made-", used by id like any other, and listed only on the Harnesses page, where it can be kept."""
import hashlib
import io
import json
import os
import re
import shutil
import zipfile
from pathlib import Path

from jsonschema import Draft202012Validator

from .paths import BUILTIN

SCHEMA = {
    "type": "object",
    "required": ["name", "type"],
    "properties": {
        "name": {"type": "string", "minLength": 2, "maxLength": 60},
        "description": {"type": "string", "maxLength": 400},
        "type": {"enum": ["loop", "pipeline"]},
        "mode": {"enum": ["chat", "agent", "planner", "research", "team", "mission", "roundtable"]},
        "skills": {"type": "array", "maxItems": 8, "items": {"type": "string", "maxLength": 64}},
        "seats": {"type": "array", "maxItems": 6, "items": {
            "type": "object", "required": ["name"], "properties": {
                "name": {"type": "string", "minLength": 2, "maxLength": 24},
                "about": {"type": "string", "maxLength": 240},
                "skills": {"type": "array", "maxItems": 3, "items": {"type": "string", "maxLength": 64}},
                "harness": {"type": "string"}, "model": {"type": "string"},
                "role": {"enum": ["worker", "strategist", "vision"]}}}},
        "turns": {"type": "integer", "minimum": 2, "maximum": 5000},
        "minutes": {"type": "number", "minimum": 0, "maximum": 10080},
        "turn_words": {"type": "integer", "minimum": 30, "maximum": 400},
        "notes_every": {"type": "integer", "minimum": 2, "maximum": 60},
        "tools": {"type": "array", "items": {"type": "string"}},
        "connectors": {"type": "boolean"},
        "max_steps": {"type": "integer", "minimum": 1, "maximum": 60},
        "plan_max_steps": {"type": "integer", "minimum": 1, "maximum": 12},
        "temperature": {"type": "number", "minimum": 0, "maximum": 2},
        "thinking": {"type": "boolean"},
        "tool_mode": {"enum": ["native", "json"]},
        "prompt": {"type": "string"},
        "prompt_file": {"type": "string"},
        "memory": {"type": "boolean"},
        "learn": {"type": "boolean"},
        "max_native_tools": {"type": "integer", "minimum": 1, "maximum": 128},
        "max_reply_tokens": {"type": "integer", "minimum": 64, "maximum": 32768},
        "max_tool_calls": {"type": "integer", "minimum": 1, "maximum": 200},
        "max_searches": {"type": "integer", "minimum": 1, "maximum": 30},
        "time_limit_minutes": {"type": "number", "minimum": 1, "maximum": 1440},
        "tool_limits": {"type": "object", "additionalProperties": {"type": "integer", "minimum": 0}},
        "queries": {"type": "integer", "minimum": 1, "maximum": 8},
        "pages": {"type": "integer", "minimum": 1, "maximum": 15},
        "max_downloads": {"type": "integer", "minimum": 0, "maximum": 20},
        "entry": {"type": "string"},
        "args": {"type": "array", "items": {"type": "string"}},
        "args_map": {"type": "object", "additionalProperties": {"type": "string"}},
        "inputs": {"type": "object"},
        "input_prompt": {"type": "string"},
        "needs": {"type": "array", "items": {"enum": ["browser", "model"]}},
        "timeout_minutes": {"type": "integer", "minimum": 1, "maximum": 1440},
        "icon": {"type": "string"},
        "lead_role": {"enum": ["strategist", "worker"]},
        "worker_role": {"enum": ["worker", "strategist", "vision"]},
        "review": {"type": "boolean"},
    },
    "allOf": [
        {"if": {"properties": {"type": {"const": "pipeline"}}}, "then": {"required": ["entry"]}},
    ],
}
VALIDATOR = Draft202012Validator(SCHEMA)


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")[:48] or "harness"


def aside(folder, root):
    """Move a folder out of the way, under a name that is free."""
    root.mkdir(parents=True, exist_ok=True)
    n = 1
    while (root / f"{folder.name}-{n}").exists():
        n += 1
    shutil.move(str(folder), str(root / f"{folder.name}-{n}"))


def validate(spec):
    errors = sorted(VALIDATOR.iter_errors(spec), key=lambda e: e.path)
    if errors:
        e = errors[0]
        where = "/".join(str(p) for p in e.path) or "harness"
        raise ValueError(f"{where}: {e.message}")


INTERNAL = ("id", "source", "plugin", "dir", "editable", "error", "enabled", "system_prompt", "changed", "lessons")
MADE = "made-"
MADE_KEPT = 60              # designed harnesses kept on disk; the ones used longest ago go first


def edited_name(harness_id):
    """The folder of a changed plugin harness or skill in the user's folder ("plugin:name" is no folder name)."""
    return harness_id.replace(":", "__")


class Harnesses:
    def __init__(self, paths, db, plugins=None):
        self.paths, self.db, self.plugins = paths, db, plugins

    def _sources(self):
        yield "builtin", None, BUILTIN / "harnesses"
        if self.plugins:
            for plugin in self.plugins.enabled():
                yield "plugin", plugin["id"], Path(plugin["dir"]) / "harnesses"
        yield "user", None, self.paths.data / "harnesses"

    @property
    def made_dir(self):
        return self.paths.data / "harnesses-designed"

    def all(self, made=False):
        """Every harness. made: also the ones planners designed for a step (they are not offered in menus)."""
        out = {}
        for source, plugin_id, root in [*self._sources(), *([("made", None, self.made_dir)] if made else [])]:
            if not root.exists():
                continue
            for hj in sorted(root.glob("*/harness.json")):
                try:
                    spec = json.loads(hj.read_text(encoding="utf-8"))
                    validate(spec)
                    error = None
                except (OSError, json.JSONDecodeError, ValueError) as exc:
                    spec, error = {"name": hj.parent.name, "type": "loop"}, str(exc)[:200]
                hid = f"{plugin_id}:{hj.parent.name}" if plugin_id else hj.parent.name
                origin, owner, changed = source, plugin_id, False
                if source == "user":
                    hid = hid.replace("__", ":", 1)
                    if hid in out:             # the user's version of a built-in or plugin harness (2.56.0)
                        origin, owner, changed = out[hid]["source"], out[hid]["plugin"], True
                    elif "__" in hj.parent.name:
                        continue               # its plugin is switched off or gone: so is the changed version
                out[hid] = {**spec, "id": hid, "source": origin, "plugin": owner, "dir": str(hj.parent),
                            "changed": changed, "error": error,
                            "editable": source == "user" or spec.get("type") != "pipeline",
                            "enabled": self.db.item_enabled("harness", hid)}
        return list(out.values())

    def get(self, harness_id):
        h = next((h for h in self.all(made=str(harness_id or "").startswith(MADE)) if h["id"] == harness_id), None)
        if not h:
            return None
        prompt = h.get("prompt") or ""
        pf = h.get("prompt_file") or ("prompt.md" if (Path(h["dir"]) / "prompt.md").exists() else None)
        if pf and (Path(h["dir"]) / pf).exists():
            prompt = (Path(h["dir"]) / pf).read_text(encoding="utf-8")
        h["system_prompt"] = prompt
        return h

    def default_id(self):
        return self.db.setting("default_harness", "planner")

    # ------------------------------------------------------------------ designed by a planner (2.56.0)
    def design(self, raw, tools=None):
        """A planner's harness for one step → its id, or None when what it wrote is not a harness (a name and
        instructions are needed). The same design gives the same id, so agents that work alike share a prompt."""
        from .orchestrator import clean_grant
        if not isinstance(raw, dict):
            return None
        name = " ".join(str(raw.get("name") or "").split())[:60]
        text = str(raw.get("instructions") or "").strip()[:4000]
        if len(name) < 2 or len(text) < 20:
            return None
        spec = {"name": name, "type": "loop", "mode": "agent", "connectors": True, "max_steps": 12,
                "temperature": 0.3, "memory": True, "learn": False, "prompt_file": "prompt.md",
                "description": " ".join(text.split())[:160],
                "tools": clean_grant(raw.get("tools") or tools, keep_files=True) or ["files", "web", "python"]}
        try:
            validate(spec)
        except ValueError:
            return None
        key = hashlib.sha256(json.dumps([spec, text], sort_keys=True).encode()).hexdigest()[:8]
        folder = self.made_dir / f"{MADE}{slugify(name)[:36]}-{key}"
        if not (folder / "harness.json").exists():
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "prompt.md").write_text(text + "\n", encoding="utf-8")
            (folder / "harness.json").write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.utime(folder)
        kept = sorted((p for p in self.made_dir.glob(MADE + "*") if p.is_dir()), key=lambda p: p.stat().st_mtime)
        for old in kept[:-MADE_KEPT]:
            shutil.rmtree(old, ignore_errors=True)
        return folder.name

    def usable(self, harness_id):
        """A designed harness that is still there (it is in no menu, so no list of ids has it)."""
        return bool(str(harness_id or "").startswith(MADE) and (self.made_dir / harness_id / "harness.json").exists())

    def keep(self, harness_id):
        """A designed harness joins the user's own, under its plain name."""
        h = self.get(harness_id)
        if not h or h["source"] != "made":
            raise ValueError("Only a harness a planner designed can be kept")
        return self.save(h, h["system_prompt"])

    # ------------------------------------------------------------------ editing
    def save(self, spec, prompt=None, harness_id=None):
        # a field sent as null is one the user emptied: the harness then has no value of its own for it
        spec = {k: v for k, v in spec.items() if k not in INTERNAL and v is not None}
        if spec.get("type") == "pipeline" and not harness_id:
            raise ValueError("Pipeline harnesses contain code: install them as a zip or plugin, not from the form")
        validate(spec)
        folder = self.paths.data / "harnesses" / (harness_id or slugify(spec["name"]))
        if harness_id is None and (folder.exists() or any(h["id"] == folder.name for h in self.all())):
            raise ValueError("A harness with that name exists already")
        folder.mkdir(parents=True, exist_ok=True)
        if (folder / "harness.json").exists():             # the version before this one is kept (2.56.0)
            versions = folder / ".versions"
            n = len(list(versions.glob("harness.*.json"))) + 1 if versions.exists() else 1
            versions.mkdir(exist_ok=True)
            shutil.copy2(folder / "harness.json", versions / f"harness.{n}.json")
            if (folder / "prompt.md").exists():
                shutil.copy2(folder / "prompt.md", versions / f"prompt.{n}.md")
        if prompt is not None:
            (folder / "prompt.md").write_text(prompt, encoding="utf-8")
            spec.pop("prompt", None)
            spec["prompt_file"] = "prompt.md"
        (folder / "harness.json").write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return self.get(folder.name.replace("__", ":", 1))

    def update(self, harness_id, spec, prompt=None):
        """Change a harness where it is. The first change to a shipped one makes the user's version of it: its
        files are brought over, and from then on that version is used under the same id."""
        h = self.get(harness_id)
        if not h:
            raise KeyError(harness_id)
        if not h["editable"]:
            raise ValueError("This harness is a program (a pipeline): its steps are code, not settings")
        if h["source"] == "made":
            raise ValueError("Keep this harness first: then it is yours to change")
        merged = {**h, **spec}
        validate({k: v for k, v in merged.items() if k not in INTERNAL and v is not None})
        root = self.paths.data / "harnesses"
        folder = Path(h["dir"])
        if root.resolve() not in folder.resolve().parents:
            shutil.copytree(folder, root / edited_name(harness_id))
            folder = root / edited_name(harness_id)
        return self.save(merged, prompt, harness_id=folder.name)

    def reset(self, harness_id):
        """The shipped version again. The changed one is moved aside (harnesses/.replaced), not deleted."""
        h = self.get(harness_id)
        if not h or not h.get("changed"):
            raise ValueError("This harness is as it was shipped")
        aside(Path(h["dir"]), self.paths.data / "harnesses" / ".replaced")
        return self.get(harness_id)

    def copy_to_user(self, harness_id):
        h = self.get(harness_id)
        if not h:
            raise KeyError(harness_id)
        dest = self.paths.data / "harnesses" / slugify(h["name"] + "-copy")
        if dest.exists():
            raise ValueError("A copy already exists")
        shutil.copytree(h["dir"], dest, ignore=shutil.ignore_patterns(".versions"))
        spec = json.loads((dest / "harness.json").read_text(encoding="utf-8"))
        spec["name"] = h["name"] + " (copy)"
        (dest / "harness.json").write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
        return self.get(dest.name)

    def delete(self, harness_id):
        h = self.get(harness_id)
        if not h or h["source"] not in ("user", "made"):
            raise ValueError("Built-in and plugin harnesses can be switched off or reset, not deleted")
        shutil.rmtree(h["dir"])

    def install_upload(self, filename, data):
        if filename.lower().endswith(".json"):
            spec = json.loads(data.decode("utf-8"))
            if spec.get("type") == "pipeline":
                raise ValueError("A pipeline harness needs its code: upload it as a zip")
            return self.save(spec)
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            names = [n for n in z.namelist() if not n.endswith("/")]
            hj = sorted((n for n in names if n.endswith("harness.json")), key=lambda n: n.count("/"))
            if not hj:
                raise ValueError("The zip has no harness.json")
            prefix = hj[0][: -len("harness.json")]
            spec = json.loads(z.read(hj[0]).decode("utf-8"))
            validate(spec)
            dest = self.paths.data / "harnesses" / slugify(spec["name"])
            if dest.exists():
                raise ValueError("A harness with that name exists already")
            for n in names:
                if not n.startswith(prefix):
                    continue
                rel = Path(n[len(prefix):])
                if rel.is_absolute() or ".." in rel.parts:
                    raise ValueError("Unsafe path inside the zip")
                (dest / rel).parent.mkdir(parents=True, exist_ok=True)
                (dest / rel).write_bytes(z.read(n))
            return self.get(dest.name)
