"""A quick exam for every model (2.64.0), so that KimiLM and Kimi know which one to use for what.

"Check this setup" (evals.py) is thorough: whole tasks with agents and tools, half an hour to hours per model on a
laptop. Most installed models therefore never had one, and choosing among them was a guess by size. The exam is a dozen
single questions, each with an answer code can check, in a few minutes per model: one question for each kind of work
(abilities.SKILLS), and for talking (does it pick the right tool of a short list, does it answer briefly). A question
that a model is too slow for counts as slow, not as wrong.

The results go where those of Check this setup go (abilities.profiles), so the planner, Auto, Kimi and the agents she
starts all choose by them; whole tasks weigh more. A model is examined when the computer is idle (explore.py), when
asked ("Kimi, test my models"), or from Models."""
import asyncio
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from . import VERSION
from .db import now

ACT = [{"type": "function", "function": {"name": "act", "description": "Use a tool on this computer. The request lists tools that fit it.",
        "parameters": {"type": "object", "properties": {"tool": {"type": "string"}, "arguments": {"type": "object"}}, "required": ["tool", "arguments"]}}}]
KIT = ("Tools that fit (use them with act; * is required):\n- screen_brightness(percent: number, change: number, screen): Set the brightness of a screen.\n"
       "- calendar_add(title*, when*, minutes: number): Put a meeting or event in the calendar.\n- web_search(query*): Search the web.\n- find_files(name*): Find files on this computer.\n\n")
LONG = " ".join(f"Site {i} was visited in week {i % 52 + 1}; the pump, the fence and the meter were in order." + (" The pump of site 41 was replaced in week 9." if i == 41 else
                " Site 41 lost its new pump to a flood in week 30." if i == 117 else "") for i in range(1, 150))


def nums(t):
    return re.sub(r"(?<=\d),(?=\d{3})", "", t or "")


def last(t):
    rows = [x for x in re.split(r"\n+", (t or "").strip()) if x.strip()]
    return rows[-1].lower() if rows else ""


def called(end, tool, *want):
    for c in end.get("tool_calls") or []:
        a = json.loads(c["function"]["arguments"] or "{}")
        inner = a.get("arguments") if isinstance(a.get("arguments"), dict) else {}
        if a.get("tool") == tool and all(re.search(w, json.dumps(inner), re.I) for w in want):
            return True
    return False


def runs(text, test):
    """The program in the reply passes the test (its own process, no input, ten seconds)."""
    m = re.search(r"```(?:python)?\s*\n(.*?)```", text or "", re.S)
    code = (m.group(1) if m else text or "") + "\n" + test
    from . import confine
    with tempfile.TemporaryDirectory() as folder:         # written by a model: it may use this folder and nothing else
        argv = [sys.executable, "-I", "-c", code]
        if confine.kind():
            argv = confine.command(argv, rw=[folder], ro=[sys.prefix, sys.base_prefix, sys.exec_prefix, Path(confine.__file__).resolve().parent.parent])
        try:
            r = subprocess.run(argv, capture_output=True, text=True, timeout=10, cwd=folder, env={k: v for k, v in os.environ.items() if k in ("PATH", "SYSTEMROOT", "TEMP", "TMP", "LANG")},
                               creationflags=0x08000000 if sys.platform == "win32" else 0)
        except (subprocess.TimeoutExpired, OSError):
            return False
    return r.returncode == 0 and "PASSED" in r.stdout


def parsed(text):
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return {}


STEPS = {"type": "object", "required": ["steps"], "properties": {"steps": {"type": "array", "maxItems": 8, "items": {
    "type": "object", "required": ["id", "goal", "depends_on"], "properties": {"id": {"type": "string"}, "goal": {"type": "string"}, "depends_on": {"type": "array", "items": {"type": "string"}}}}}}}
FIELDS = {"type": "object", "required": ["number", "date", "total"], "properties": {"number": {"type": "string"}, "date": {"type": "string"}, "total": {"type": "number"}}}


def plan_ok(r):
    steps = {s["id"]: s for s in parsed(r["content"]).get("steps") or []}
    free = [s for s in steps.values() if not [d for d in s["depends_on"] if d in steps]]
    last_ = [s for s in steps.values() if len([d for d in s["depends_on"] if d in steps]) >= 1]
    return 3 <= len(steps) <= 6 and len(free) >= 2 and bool(last_)


# id, skills, question, how it is asked, check
QUESTIONS = [
    ("tool", ["tools", "talk"], KIT + "Book a call with Achieng on Friday at ten.", {"tools": ACT}, lambda r: called(r, "calendar_add", "achieng", "fri")),
    ("tool2", ["tools", "talk"], KIT + "The screen is too bright for me, put it at a third.", {"tools": ACT}, lambda r: called(r, "screen_brightness", r"3[0-5]")),
    ("brief", ["talk", "writing"], "You are talking with the user; your answer is read aloud. One or two short sentences, no lists.\n\nWhy do solar panels make less power when they are hot?", {},
     lambda r: 5 <= len(r["content"].split()) <= 60 and not re.search(r"^\s*(?:[-*#]|\d+\.)", r["content"], re.M) and bool(re.search(r"volt|efficien|resist|semiconduct|electron", r["content"], re.I))),
    ("sum", ["data"], "Rows: North 120, South 95, North 210, East 310, South 149, East 400. What is the total for South and East together? Give the number alone on the last line.", {}, lambda r: "954" in nums(last(r["content"]))),
    ("logic", ["reasoning"], "Amina is older than Bilal. Chebet is younger than Bilal. Dawit is older than Amina. Who is the second oldest? Give the name alone on the last line.", {}, lambda r: "amina" in last(r["content"])),
    ("rate", ["reasoning", "data"], "A tank holds 600 litres. A pump fills it at 40 litres a minute while a leak loses 10 litres a minute. After how many minutes is it full, starting empty? Give the number alone on the last line.", {},
     lambda r: bool(re.search(r"\b20\b", nums(last(r["content"]))))),
    ("code", ["coding"], "Write a Python function median(values) that returns the median of a list of numbers (the mean of the two middle ones when the count is even) and does not change the list. Only the code.", {},
     lambda r: runs(r["content"], "a=[3,1,2]\nassert median(a)==2 and a==[3,1,2]\nassert median([4,1,3,2])==2.5\nprint('PASSED')")),
    ("fix", ["coding"], "This should return the words that appear more than once, each once, in order of first appearance, but it is wrong:\n\ndef repeated(words):\n    return [w for w in words if words.count(w) > 1]\n\n"
     "Write the corrected function. Only the code.", {}, lambda r: runs(r["content"], "assert repeated(['a','b','a','c','b','a'])==['a','b']\nassert repeated(['x'])==[]\nprint('PASSED')")),
    ("fields", ["extraction"], "Invoice KB-2207 of 3 March 2026. Pumps 2 x 18,900. Transport 1,200. Total due: KES 39,000. Thank you.\n\nGive number, date (as written) and total as JSON.", {"schema": FIELDS},
     lambda r: (lambda d: d.get("number") == "KB-2207" and "3 March 2026" in str(d.get("date")) and d.get("total") == 39000)(parsed(r["content"]))),
    ("short", ["writing"], "Rewrite in at most 25 words, keeping the date and the place: “Please be informed that owing to unforeseen circumstances relating to the maintenance of the main line, the water supply in the east ward "
     "is going to be interrupted on 14 March from the morning until the late afternoon.” Only the new text.", {}, lambda r: len(r["content"].split()) <= 28 and "14 March" in r["content"] and "east" in r["content"].lower()),
    ("sources", ["research"], "Source A (2024): the project will cost 2.4 million. Source B (audit, 2026): the final cost was 3.1 million. Source C (2025): 5,860 homes are connected.\n\n"
     "What did the project finally cost, and which source says so? One sentence.", {}, lambda r: "3.1" in r["content"] and bool(re.search(r"\bB\b|audit", r["content"]))),
    ("plan", ["planning"], "Plan only: compare the prices in panels.csv and batteries.csv in a chart, then write a brief that uses the chart. Give the steps as JSON; steps that do not need each other have an empty depends_on.", {"schema": STEPS}, plan_ok),
    ("long", ["long"], LONG + "\n\nHow many weeks did the new pump of site 41 last? Give the number alone on the last line.", {}, lambda r: bool(re.search(r"\b21\b", last(r["content"])))),
]
SECONDS = 150                # for one question; the long one is left out when reading it alone would take longer


class Exam:
    def __init__(self, app):
        self.app, self.db = app, app.db
        self.current = None

    def results(self):
        return self.db.setting("model_exams", {}) or {}

    def view(self):
        from .abilities import LABEL
        out = {}
        for mid, e in self.results().items():
            by = {}
            for r in e["results"]:
                for s in r["skills"]:
                    n = by.setdefault(s, [0, 0])
                    n[0] += r["passed"]
                    n[1] += not r.get("slow")
            out[mid] = {"at": e["at"], "passed": sum(r["passed"] for r in e["results"]), "ran": sum(not r.get("slow") for r in e["results"]), "slow": sum(bool(r.get("slow")) for r in e["results"]),
                        "good": [LABEL.get(s, "talking") for s, (p, n) in by.items() if n and p == n], "weak": [LABEL.get(s, "talking") for s, (p, n) in by.items() if n and p * 2 < n]}
        return out

    def untested(self):
        have = self.results()
        return [r["id"] for r in self.app.models.installed() if r.get("exists") and r["id"] not in have]

    def start(self, models=None):
        """Examine these models (or every one that never was), as a job that can be watched and stopped."""
        if self.current:
            raise ValueError("The models are being tested already.")
        ids = [m for m in (models or self.untested() or [r["id"] for r in self.app.models.installed() if r.get("exists")]) if self.app.models.get_any(m)]
        if not ids:
            raise ValueError("No model is installed yet.")
        self.current = {"models": ids, "model": ids[0], "done": 0}

        async def run(_row):
            try:
                for i, mid in enumerate(ids):
                    self.current = {"models": ids, "model": mid, "done": i}
                    await self.one(mid)
            finally:
                self.current = None
                self.app.bus.publish("models_changed")
        job = self.app.jobs.create("eval", f"Testing {len(ids)} model{'s' if len(ids) > 1 else ''}", run, notify=True)
        return {"job_id": job["id"], "models": ids}

    async def one(self, mid):
        """The exam of one model; what it had is replaced when it is through."""
        rows = []
        async with self.app.runtime.lease(mid) as server:
            for key, skills, question, how, check in QUESTIONS:
                self.app.bus.publish("exam", model_id=mid, done=len(rows), total=len(QUESTIONS), question=key)
                reads = float(getattr(server, "read_tps", 0) or 0)
                if reads and len(question) / 3.6 / reads > SECONDS * 0.7:
                    rows.append({"id": key, "skills": skills, "passed": False, "slow": True, "seconds": 0})
                    continue
                began, passed, slow = time.monotonic(), False, False
                try:
                    out = await asyncio.wait_for(self.app.llm.complete([{"role": "user", "content": question}], server=server, max_tokens=320, temperature=0.0, **how), SECONDS)
                    passed = bool(await asyncio.to_thread(check, out))
                except asyncio.TimeoutError:
                    slow = True
                except asyncio.CancelledError:
                    raise
                except Exception as exc:                  # noqa: BLE001 — a wrong form of answer is a wrong answer
                    self.app.log(f"exam {mid} {key}: {type(exc).__name__}: {str(exc)[:200]}")
                rows.append({"id": key, "skills": skills, "passed": passed, "slow": slow, "seconds": round(time.monotonic() - began, 1)})
        self.db.set_setting("model_exams", {**self.results(), mid: {"at": now(), "version": VERSION, "results": rows}})
        self.app.bus.publish("exam", model_id=mid, done=len(rows), total=len(QUESTIONS), finished=True)
        return rows
