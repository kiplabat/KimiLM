"""The skills KimiLM ships and the files their links lead to (2.71.0)."""
import re
import types
from pathlib import Path

import pytest

from kimilm.paths import BUILTIN
from kimilm.skills import Skills, parse_skill_md
from test_engine import engine  # noqa: F401

ALL = sorted(p.parent for p in (BUILTIN / "skills").glob("*/SKILL.md"))


def shelf(tmp_path):
    db = types.SimpleNamespace(item_enabled=lambda *a: True)
    (tmp_path / "skills").mkdir(exist_ok=True)
    return Skills(types.SimpleNamespace(data=tmp_path), db)


@pytest.mark.parametrize("folder", ALL, ids=lambda p: p.name)
def test_a_skill_is_whole(folder):
    meta, body = parse_skill_md((folder / "SKILL.md").read_text(encoding="utf-8"))
    assert meta["name"] == folder.name and meta["description"] and len(body) > 1200
    texts = {f: re.sub(r"```.*?```|`[^`\n]*`", "", f.read_text(encoding="utf-8"), flags=re.S) for f in folder.rglob("*.md")}
    for f, text in texts.items():
        for link in re.findall(r"\]\(([^)\s]+)\)", text):
            assert link.startswith(("http", "#")) or (f.parent / link).is_file() or (folder / link).is_file(), (f.name, link)
        assert not re.search(r"clasp\b", text, re.I), f
    for f in folder.glob("references/*.md"):                       # a file nobody is led to is never read
        assert f.name in body, f


def test_the_skills_a_harness_starts_with_fit_whole():
    """A harness carries the first 4,000 characters of its skills (runner.preloaded_skills)."""
    import json
    names = {n for h in (BUILTIN / "harnesses").glob("*/harness.json") for n in json.loads(h.read_text(encoding="utf-8")).get("skills") or []}
    assert names
    for n in names:
        assert len(parse_skill_md((BUILTIN / "skills" / n / "SKILL.md").read_text(encoding="utf-8"))[1]) <= 4000, n


def test_your_own_skills_come_first_in_the_list(tmp_path):
    s = shelf(tmp_path)
    s.save("my-minutes", "Use when writing minutes", "Do it well.")
    assert s.index().splitlines()[0].startswith("- my-minutes:") and s.index(limit=3).count("\n") == 2


def test_a_link_in_a_skill_opens_its_file(engine):  # noqa: F811
    c = engine["client"]
    got = c.get("/api/skills/acoustics/file", params={"path": "references/spaces.md"}).json()
    assert got["markdown"] and got["path"] == "references/spaces.md" and "Rooms" in got["text"]
    assert c.get("/api/skills/acoustics/file", params={"path": "./references/spaces.md#decay"}).status_code == 200
    for bad in ("../data-science/SKILL.md", "references/none.md", "/etc/passwd", ""):
        assert c.get("/api/skills/acoustics/file", params={"path": bad}).status_code == 404, bad
    r = c.put("/api/skills/acoustics/file", params={"path": "references/spaces.md"}, json={"text": "# Mine\n"})
    assert r.status_code == 200 and r.json()["text"] == "# Mine\n"
    mine = c.get("/api/skills/acoustics/detail").json()
    assert mine["changed"] and "Rooms" in (BUILTIN / "skills/acoustics/references/spaces.md").read_text(encoding="utf-8")       # the shipped one is as it was
    assert not [f for f in mine["files"] if ".versions" in f]
    c.post("/api/skills/acoustics/reset")
    assert "Rooms" in c.get("/api/skills/acoustics/file", params={"path": "references/spaces.md"}).json()["text"]


def test_an_agent_is_told_how_to_follow_a_link_and_run_a_program(tmp_path):
    import asyncio

    from kimilm.tools.meta import load_skill, read_skill_file
    ctx = types.SimpleNamespace(app=types.SimpleNamespace(skills=shelf(tmp_path)), loaded_skills=set(), emit=lambda *a, **k: None)
    text = asyncio.run(load_skill(ctx, "acoustics"))
    assert 'read_skill_file(name="acoustics"' in text and str(Path("acoustics") / "scripts") in text
    assert "Rooms" in asyncio.run(read_skill_file(ctx, "acoustics", "references/spaces.md"))
    import subprocess
    import sys
    out = subprocess.run([sys.executable, str(BUILTIN / "skills/acoustics/scripts/acoustic.py"), "check"], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    with pytest.raises(Exception, match="It has: "):
        asyncio.run(read_skill_file(ctx, "acoustics", "references/nowhere.md"))
