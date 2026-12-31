"""Skills: folders with a SKILL.md (frontmatter `name` + `description`, then instructions) and optional files.

Only each skill's one-line description is in the prompt; the agent loads the full instructions when a task needs
them (load_skill).

2.56.0: every skill is edited where it is: the first change to a built-in or plugin skill makes the user's version of
it under the same id (`own`), and `reset` puts the shipped one back. Skills made for Claude or ChatGPT are the same
kind of folder (the Agent Skills format) and are brought in as they are: a .skill or .zip with one skill or many, a
SKILL.md, or a folder on this computer (`found`, `install_folder`). Where one names the tools of the app it was
written for, load_skill says what they are called here."""
import io
import json
import re
import shutil
import zipfile
from pathlib import Path

import yaml

from .harness import aside, edited_name
from .paths import BUILTIN

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,63}$")


def parse_skill_md(text):
    meta, body = {}, text
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", text, re.S)
    if m:
        try:
            meta = yaml.safe_load(m.group(1)) or {}
        except yaml.YAMLError:
            # 2.46.0: a description with a colon in it ("…a dataset: profiling, cleaning…") is not valid YAML when
            # it is not in quotes, and the skill then had no description at all, so no agent ever chose it (the
            # built-in data-analysis skill was one). The lines are read as they are written instead.
            meta = {}
            for line in m.group(1).splitlines():
                key, sep, value = line.partition(":")
                if sep and re.match(r"^[A-Za-z_][\w-]*$", key.strip()):
                    meta[key.strip()] = value.strip().strip("\"'")
        body = m.group(2)
    return meta if isinstance(meta, dict) else {}, body.strip()


def render_skill_md(name, description, body, more=None):
    """more: the other fields of its front matter (licence, metadata, …), kept as they were."""
    front = yaml.safe_dump({**(more or {}), "name": name, "description": description}, sort_keys=False,
                           allow_unicode=True).strip()
    return f"---\n{front}\n---\n\n{body.strip()}\n"


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")[:64] or "skill"


# where other apps keep their skills on this computer
ELSEWHERE = (("Claude", ".claude/skills"), ("Codex (ChatGPT)", ".codex/skills"), ("Agent Skills", ".agents/skills"))
MOST_FILES, MOST_BYTES = 2000, 200 * 2**20       # one import: more than this is not a skill
MARK = ".imported.json"
# the tools other apps' skills name, and what does the same here
TOOL_NAMES = ("bash, shell or a terminal → run_command; code_execution, python or a notebook → run_python; view, Read or "
              "cat → read_file; create_file or Write → write_file; str_replace, Edit or apply_patch → edit_file; "
              "Glob, Grep or ls → search_files, list_files; WebSearch or web.run → web_search; WebFetch → web_fetch; "
              "a file the skill names (scripts/…, references/…) → read_skill_file, or run it from the skill's folder")


def summary_of(body):
    """The first line of plain text, for a skill whose front matter has no description."""
    for line in body.splitlines():
        line = line.strip().strip("*_`> ")
        if line and not line.startswith(("#", "-", "|", "<", "!")):
            return line[:240]
    return ""


class Skills:
    def __init__(self, paths, db, plugins=None):
        self.paths, self.db = paths, db
        self.plugins = plugins

    def _sources(self):
        yield "builtin", None, BUILTIN / "skills"
        if self.plugins:
            for plugin in self.plugins.enabled():
                yield "plugin", plugin["id"], Path(plugin["dir"]) / "skills"
        yield "user", None, self.paths.data / "skills"

    def all(self):
        out = {}
        for source, plugin_id, root in self._sources():
            if not root.exists():
                continue
            for md in sorted(root.glob("*/SKILL.md")):
                try:
                    meta, body = parse_skill_md(md.read_text(encoding="utf-8"))
                except OSError:
                    continue
                folder = md.parent.name
                skill_id = f"{plugin_id}:{folder}" if plugin_id else folder
                origin, owner, changed = source, plugin_id, False
                if source == "user":
                    skill_id = folder.replace("__", ":", 1)
                    if skill_id in out:        # the user's version of a built-in or plugin skill
                        origin, owner, changed = out[skill_id]["source"], out[skill_id]["plugin"], True
                    elif "__" in folder:
                        continue               # its plugin is switched off or gone: so is the changed version
                try:
                    came = json.loads((md.parent / MARK).read_text(encoding="utf-8")).get("from")
                except (OSError, ValueError, AttributeError):
                    came = None
                out[skill_id] = {
                    "id": skill_id, "name": str(meta.get("name") or folder), "description": str(meta.get("description") or "").strip(),
                    "source": origin, "plugin": owner, "dir": str(md.parent), "editable": True,
                    "changed": changed, "imported": came,
                    "enabled": self.db.item_enabled("skill", skill_id), "size": len(body),
                }
        return list(out.values())

    def get(self, skill_id, with_body=True):
        skill = next((s for s in self.all() if s["id"] == skill_id or s["name"] == skill_id), None)
        if not skill:
            return None
        if with_body:
            text = (Path(skill["dir"]) / "SKILL.md").read_text(encoding="utf-8")
            skill["raw"] = text
            skill["body"] = parse_skill_md(text)[1]
            skill["files"] = [str(p.relative_to(skill["dir"])) for p in Path(skill["dir"]).rglob("*")
                              if p.is_file() and p.name not in ("SKILL.md", MARK)
                              and ".versions" not in p.parts][:100]
        return skill

    # what of a skill can be shown and changed in the window (2.71.0): text, by its ending
    TEXT = (".md", ".txt", ".py", ".js", ".ts", ".json", ".yaml", ".yml", ".csv", ".tsv", ".html", ".css", ".r", ".sh", ".toml", ".xml", ".sql", ".svg")

    def path_of(self, skill, path):
        """A file of a skill, by the path its instructions name it with. Never outside the skill's folder."""
        root = Path(skill["dir"]).resolve()
        rel = str(path or "").split("#")[0].split("?")[0].strip().replace("\\", "/").removeprefix("./")
        p = (root / rel).resolve()
        if not rel or root not in p.parents or ".versions" in p.parts or not p.is_file():
            raise KeyError(f"The skill {skill['name']} has no file {path!r}")
        return p

    def file(self, skill_id, path):
        """2.71.0: one of a skill's own files, as text: what a link in its instructions leads to."""
        skill = self.get(skill_id, with_body=False)
        if not skill:
            raise KeyError(skill_id)
        p = self.path_of(skill, path)
        rel = p.relative_to(Path(skill["dir"]).resolve()).as_posix()
        text = p.read_text(encoding="utf-8", errors="replace") if p.suffix.lower() in self.TEXT and p.stat().st_size < 2_000_000 else None
        return {"skill": skill["id"], "path": rel, "text": text, "size": p.stat().st_size, "markdown": p.suffix.lower() == ".md"}

    def save_file(self, skill_id, path, text):
        """Change one of a skill's text files; a built-in skill becomes the user's version first, as with SKILL.md."""
        skill = self.get(skill_id, with_body=False)
        if not skill:
            raise KeyError(skill_id)
        rel = self.path_of(skill, path).relative_to(Path(skill["dir"]).resolve())
        if rel.name == "SKILL.md" or rel.suffix.lower() not in self.TEXT:
            raise ValueError("Only the text files beside SKILL.md are changed here")
        p = self.paths.data / "skills" / self.own(skill_id) / rel
        versions = p.parent / ".versions"
        versions.mkdir(exist_ok=True)
        shutil.copy2(p, versions / f"{p.stem}.{len(list(versions.glob(p.stem + '.*'))) + 1}{p.suffix}")
        p.write_text(str(text), encoding="utf-8")
        return self.file(skill_id, path)

    def enabled(self):
        return [s for s in self.all() if s["enabled"]]

    def index(self, limit=60, width=100):
        """One line per skill for a prompt. width: characters of each description (the short list, for agents
        that were not given the skills group but can still load one, cuts at a word)."""
        # 2.71.0: the user's own skills first: with more built-in ones than fit, it was always the user's that were cut
        rows = sorted(self.enabled(), key=lambda s: s.get("source") == "builtin" and not s.get("changed"))[:limit]

        def short(text):
            text = " ".join((text or "").split())
            return text if len(text) <= width else text[:width].rsplit(" ", 1)[0] + "…"
        return "\n".join(f"- {s['name']}: {short(s['description'])}" for s in rows)

    def roots(self):
        return [s["dir"] for s in self.enabled()]

    # ------------------------------------------------------------------ editing
    def save(self, name, description, body, skill_id=None):
        name = slugify(name)
        if not NAME_RE.match(name):
            raise ValueError("Skill names use lowercase letters, numbers and dashes")
        if not description.strip():
            raise ValueError("Add a one-line description: it is what tells the agent when to use the skill")
        folder = self.paths.data / "skills" / (skill_id or name)
        if skill_id is None and folder.exists():
            raise ValueError(f"A skill named {name!r} already exists; edit it instead")
        folder.mkdir(parents=True, exist_ok=True)
        more = {}
        if (folder / "SKILL.md").exists():
            more = parse_skill_md((folder / "SKILL.md").read_text(encoding="utf-8"))[0]
            versions = folder / ".versions"
            versions.mkdir(exist_ok=True)
            n = len(list(versions.glob("SKILL.*.md"))) + 1
            shutil.copy2(folder / "SKILL.md", versions / f"SKILL.{n}.md")
        (folder / "SKILL.md").write_text(render_skill_md(name, description, body, more), encoding="utf-8")
        return self.get(folder.name.replace("__", ":", 1))

    def own(self, skill_id):
        """The folder name of the user's version of a skill; made from the shipped one at the first change."""
        skill = self.get(skill_id, with_body=False)
        if not skill:
            raise KeyError(skill_id)
        root, folder = self.paths.data / "skills", Path(skill["dir"])
        if root.resolve() in folder.resolve().parents:
            return folder.name
        shutil.copytree(folder, root / edited_name(skill["id"]))
        return edited_name(skill["id"])

    def reset(self, skill_id):
        """The shipped version again. The changed one is moved aside (skills/.replaced), not deleted."""
        skill = self.get(skill_id, with_body=False)
        if not skill or not skill.get("changed"):
            raise ValueError("This skill is as it was shipped")
        aside(Path(skill["dir"]), self.paths.data / "skills" / ".replaced")
        return self.get(skill["id"])

    def save_raw(self, skill_id, raw):
        skill = self.get(skill_id, with_body=False)
        if not skill:
            raise KeyError(skill_id)
        meta, body = parse_skill_md(raw)
        return self.save(str(meta.get("name") or skill["name"]), str(meta.get("description") or skill["description"]),
                         body, skill_id=self.own(skill["id"]))

    def copy_to_user(self, skill_id):
        skill = self.get(skill_id, with_body=False)
        if not skill:
            raise KeyError(skill_id)
        dest = self.paths.data / "skills" / slugify(skill["name"])
        if dest.exists():
            raise ValueError("You already have a skill with that name")
        shutil.copytree(skill["dir"], dest)
        return self.get(dest.name)

    def delete(self, skill_id):
        skill = self.get(skill_id, with_body=False)
        if not skill or skill["source"] != "user":
            raise ValueError("Built-in and plugin skills can be switched off or reset, not deleted")
        shutil.rmtree(skill["dir"])

    # ------------------------------------------------------------------ bringing skills in (2.56.0)
    def install_upload(self, filename, data, replace=False):
        """A .zip or .skill file (one skill or many, also zips inside a zip), or a single .md file. Returns the
        first skill, with every one that was added in `added` and what was left out, and why, in `skipped`."""
        lower = filename.lower()
        if lower.endswith((".zip", ".skill")):
            added, skipped = [], []
            self._unzip(data, Path(filename).stem, replace, added, skipped, [0, 0])
            if not added:
                raise ValueError("; ".join(skipped) or "The file has no SKILL.md")
            return {**self.get(added[0]), "added": added, "skipped": skipped}
        text = data.decode("utf-8-sig")
        meta, body = parse_skill_md(text)
        name = slugify(str(meta.get("name") or Path(filename).stem))
        self._add({"SKILL.md": data}, name, filename, replace)
        return {**self.get(name), "added": [name], "skipped": []}

    def _unzip(self, data, stem, replace, added, skipped, spent, depth=0):
        try:
            z = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile as exc:
            raise ValueError("That file is not a zip") from exc
        with z:
            infos = [i for i in z.infolist() if not i.is_dir() and "__MACOSX/" not in i.filename
                     and not i.filename.endswith(".DS_Store")]
            for i in infos:
                rel = Path(i.filename)
                if rel.is_absolute() or ".." in rel.parts or "\\" in i.filename:
                    raise ValueError("Unsafe path inside the zip")
            spent[0] += len(infos)
            spent[1] += sum(i.file_size for i in infos)
            if spent[0] > MOST_FILES or spent[1] > MOST_BYTES:
                raise ValueError(f"The file is too large for skills (more than {MOST_FILES} files or "
                                 f"{MOST_BYTES // 2**20} MB)")
            roots = [i.filename[:-len("SKILL.md")] for i in infos if Path(i.filename).name.lower() == "skill.md"]
            roots = [r for r in roots if not any(o != r and r.startswith(o) for o in roots)]     # not one inside another
            for root in sorted(roots):
                files = {i.filename[len(root):]: z.read(i) for i in infos if i.filename.startswith(root)}
                name = Path(root.rstrip("/")).name or stem
                try:
                    added.append(self._add(files, name, stem, replace))
                except ValueError as exc:
                    skipped.append(f"{name}: {exc}")
            if depth < 1:
                for i in infos:
                    if i.filename.lower().endswith((".skill", ".zip")) and not any(i.filename.startswith(r) for r in roots):
                        try:
                            self._unzip(z.read(i), Path(i.filename).stem, replace, added, skipped, spent, depth + 1)
                        except ValueError as exc:
                            skipped.append(f"{Path(i.filename).name}: {exc}")

    def _add(self, files, folder_name, came_from, replace=False):
        """Write one skill ({relative path: bytes}) into the user's skills. Returns its id."""
        main = next((k for k in files if k.lower() == "skill.md"), None)
        try:
            text = files[main].decode("utf-8-sig")
        except (KeyError, UnicodeDecodeError) as exc:
            raise ValueError("its SKILL.md cannot be read") from exc
        meta, body = parse_skill_md(text)
        name = slugify(str(meta.get("name") or folder_name))
        if not NAME_RE.match(name):
            raise ValueError("it has no usable name")
        description = str(meta.get("description") or "").strip() or summary_of(body)
        if not description:
            raise ValueError("it has no description, which is what tells an agent when to use it")
        root = self.paths.data / "skills"
        dest = root / name
        if dest.exists() or any(s["id"] == name for s in self.all()):
            if not replace:
                raise ValueError(f"you already have a skill named {name!r}")
            if dest.exists():
                aside(dest, root / ".replaced")
        for rel, content in files.items():
            if rel == main:
                continue
            (dest / rel).parent.mkdir(parents=True, exist_ok=True)
            (dest / rel).write_bytes(content)
        dest.mkdir(parents=True, exist_ok=True)
        good = meta.get("name") == name and str(meta.get("description") or "").strip()
        (dest / "SKILL.md").write_text(text if good else render_skill_md(name, description, body, meta), encoding="utf-8")
        (dest / MARK).write_text(json.dumps({"from": str(came_from)}), encoding="utf-8")
        return name

    def found(self, home=None):
        """Skills other apps keep on this computer (Claude, Codex, the shared folder), not yet brought in."""
        have = {s["id"] for s in self.all()}
        out = []
        for app, rel in ELSEWHERE:
            root = Path(home or Path.home()) / rel
            for md in sorted(root.glob("*/SKILL.md")) if root.is_dir() else []:
                try:
                    meta, body = parse_skill_md(md.read_text(encoding="utf-8-sig"))
                except (OSError, UnicodeDecodeError):
                    continue
                name = slugify(str(meta.get("name") or md.parent.name))
                out.append({"app": app, "path": str(md.parent), "name": name, "have": name in have,
                            "description": (str(meta.get("description") or "").strip() or summary_of(body))[:240]})
        return out

    def install_folder(self, folder, replace=False):
        """One skill's folder, or a folder of skills."""
        folder = Path(folder).expanduser()
        if not folder.is_dir():
            raise ValueError("There is no such folder")
        roots = [folder] if (folder / "SKILL.md").exists() else [m.parent for m in sorted(folder.glob("*/SKILL.md"))]
        if not roots:
            raise ValueError("The folder has no SKILL.md, and no folders with one")
        added, skipped = [], []
        for root in roots[:200]:
            files, size = {}, 0
            for p in root.rglob("*"):
                if p.is_symlink() or not p.is_file() or ".git" in p.parts or root.resolve() not in p.resolve().parents:
                    continue
                size += p.stat().st_size
                if size > MOST_BYTES or len(files) >= MOST_FILES:
                    break
                files[p.relative_to(root).as_posix()] = p.read_bytes()
            try:
                if size > MOST_BYTES or len(files) >= MOST_FILES:
                    raise ValueError("it is too large for a skill")
                added.append(self._add(files, root.name, str(root), replace))
            except ValueError as exc:
                skipped.append(f"{root.name}: {exc}")
        if not added:
            raise ValueError("; ".join(skipped))
        return {**self.get(added[0]), "added": added, "skipped": skipped}
