"""2.64.0: nothing goes round in circles, and the models are known by what they showed.

    cd engine && python -m pytest -q tests/test_loops.py"""
import json
import time
import types

from test_voice import Talk, engine, replies  # noqa: F401

from kimilm import abilities, exam
from kimilm.db import DB
from kimilm.loops import Babble, Circle, News, distinct
from kimilm.runner import LoopGuard
from kimilm.spoken import understand


def feed(text, strict=False, step=5):
    b = Babble(strict)
    for i in range(0, len(text), step):
        if b.add(text[i:i + step]):
            return b
    return None


def test_a_reply_that_repeats_itself_is_cut_where_it_began():
    start = "The pump stopped because the filter was blocked. "
    b = feed(start + "I will check the filter again and then I will report back. " * 40)
    assert b and len(b.text) < 500 and b.kept() == (start + "I will check the filter again and then I will report back.")
    assert feed("ha" * 600) and feed("\n" * 900) and feed("Let me think. " * 60).kept() == "Let me think."
    steps = feed("Plan:\n" + "\n".join(f"Step {i}: check the file once more and continue" for i in range(1, 60)))
    assert steps and steps.kept().endswith("Step 1: check the file once more and continue")


def test_what_only_looks_alike_is_left_alone():
    table = "| Town | 2024 | 2025 |\n|---|---|---|\n" + "\n".join(f"| Town {i} | {i * 7} | {i * 9} |" for i in range(80))
    code = "```python\n" + "\n".join(f"    values.append(row[{i}]) if row[{i}] else None" for i in range(60)) + "\n```\nDone."
    prose = " ".join(f"In year {i} the district of number {i * 3} connected {i * 17} homes, which was {'more' if i % 2 else 'fewer'} than the plan for {i + 1900}." for i in range(1, 60))
    data = json.dumps({"path": "a.csv", "content": "\n".join(f"{y},{y * 3},ok" for y in range(1, 200))})
    assert not feed(table) and not feed(code) and not feed(prose) and not feed(data, strict=True)
    assert not feed(json.dumps({"zeros": [0] * 60}), strict=True) and not feed("-" * 120 + "\nTitle\n" + "=" * 120)


def test_calls_that_come_back_in_the_same_order():
    c = Circle()
    done = [c.add(n, a, r) for n, a, r in [("edit_file", "a→b", "Edited x"), ("run_python", "test", "exit code 1 (took 0.31 s)"), ("edit_file", "b→a", "Edited x"), ("run_python", "test", "exit code 1 (took 0.52 s)")] * 3]
    assert done[:-1] == [None] * 11 and done[-1] == ["edit_file", "run_python"]
    c = Circle()
    assert not any(c.add("read_file", f"page {i}", f"line {'x' * i}") for i in range(20))                  # going through a file is not a circle


def guard():
    turn = types.SimpleNamespace(limits={}, harness={}, db=types.SimpleNamespace(setting=lambda k, d=None: d))
    return LoopGuard(turn)


def test_the_guard_sees_a_circle_of_changes_that_all_succeed():
    g = guard()
    for i in range(3):
        for args in ({"old_text": "a", "new_text": "b"}, {"old_text": "b", "new_text": "a"}):
            assert g.check("edit_file", args) is None                                                       # nothing else stops it
            g.record("edit_file", args, True, "Edited notes.txt", changed=True)
    assert g.should_stop() and g.looping and "round in circles" in g.stop_reason
    g.fresh_start()
    assert g.should_stop() is None and not g.looping


def test_steps_that_bring_nothing_and_steps_written_twice():
    n = News()
    assert n.add({"done": "Collected the prices of twelve pumps from three suppliers in Nairobi", "files": ["prices.csv"]})
    for i in range(3):
        assert not n.add({"done": "Collected the prices of pumps from the suppliers in Nairobi", "files": ["prices.csv"]})
    assert n.quiet == 3 and n.add({"found": "Mombasa sells cheaper: freight adds nine percent", "files": []}) and n.quiet == 0
    assert distinct(["Read a.csv", "Read b.csv", "read A.csv "], str) == ["Read a.csv", "Read b.csv"]


# ------------------------------------------------------------------------------------------------- the models
GOOD = {"tool": {"tool_calls": [{"function": {"arguments": json.dumps({"tool": "calendar_add", "arguments": {"title": "Call with Achieng", "when": "Friday at 10"}})}}]},
        "tool2": {"tool_calls": [{"function": {"arguments": json.dumps({"tool": "screen_brightness", "arguments": {"percent": 33}})}}]},
        "brief": "Heat lowers the voltage of the cells, so they give less power.", "sum": "95 + 149 + 310 + 400\n954", "logic": "Dawit, Amina, Bilal, Chebet.\nAmina", "rate": "600 / 30\n**20**",
        "code": "```python\ndef median(values):\n    s = sorted(values)\n    n = len(s)\n    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2\n```",
        "fix": "def repeated(words):\n    return [w for w in dict.fromkeys(words) if words.count(w) > 1]", "fields": json.dumps({"number": "KB-2207", "date": "3 March 2026", "total": 39000}),
        "short": "Water in the east ward will be off on 14 March, from morning to late afternoon.", "sources": "It cost 3.1 million, according to the audit (source B).",
        "plan": json.dumps({"steps": [{"id": "a", "goal": "panels", "depends_on": []}, {"id": "b", "goal": "batteries", "depends_on": []}, {"id": "c", "goal": "chart", "depends_on": ["a", "b"]}, {"id": "d", "goal": "brief", "depends_on": ["c"]}]}),
        "long": "Week 9 to week 30.\n21"}
BAD = {"tool": {"tool_calls": []}, "brief": "- Heat\n- Volts", "sum": "1,284", "logic": "Bilal", "rate": "15", "code": "def median(values):\n    values.sort()\n    return values[len(values)//2]", "fix": "def repeated(words):\n    return words",
       "fields": "{}", "short": "Water.", "sources": "2.4 million", "plan": json.dumps({"steps": [{"id": "a", "goal": "all", "depends_on": []}]}), "long": "30"}


def test_every_question_of_the_exam_tells_right_from_wrong():
    for key, skills, question, how, check in exam.QUESTIONS:
        shape = lambda a: {"content": "", **a} if isinstance(a, dict) else {"content": a, "tool_calls": []}  # noqa: E731
        assert check(shape(GOOD[key])), key
        assert not check(shape(BAD.get(key, ""))), key
        assert set(skills) <= set(abilities.SKILL_IDS) | {"talk"}


def test_the_model_for_a_kind_of_work_is_the_one_that_showed_it(tmp_path):
    db = DB(tmp_path / "x.sqlite3")
    row = lambda k, s, p: {"id": k, "skills": s, "passed": p, "slow": False, "seconds": 3}  # noqa: E731
    db.set_setting("model_exams", {"big": {"at": "2026", "version": "x", "results": [row("code", ["coding"], True), row("fix", ["coding"], True), row("sum", ["data"], False)]},
                                   "small": {"at": "2026", "version": "x", "results": [row("code", ["coding"], False), row("sum", ["data"], True), {**row("long", ["long"], False), "slow": True}]}})
    cands = [{"id": i, "name": i, "kind": "local", "role": "worker", "strength": 3, "speed": 5} for i in ("big", "small")]
    app = types.SimpleNamespace(db=db, router=types.SimpleNamespace(local=lambda: cands, online=lambda *a: ([], "")), runtime=types.SimpleNamespace(loaded=lambda: []))
    assert abilities.profiles(app)["small"]["skills"].keys() == {"coding", "data"}                            # too slow to tell: no verdict
    assert abilities.kind_of("fix the bug in my python script") == "coding" and abilities.kind_of("good morning") is None
    assert abilities.suited(app, "write a python function", "small")[0] == "big" and abilities.suited(app, "what is the average in this csv", "big")[0] == "small"
    assert abilities.suited(app, "write a python function", "big") == (None, "")


def test_the_models_by_voice():
    for text, tool, args in (("What models do I have?", "models", {"do": "list"}), ("Which models are available", "models", {"do": "list"}), ("Unload the Gemma model", "models", {"do": "unload", "model": "gemma"}),
                             ("Free up some memory", "models", {"do": "unload", "model": ""}), ("Test all my models", "models", {"do": "test"}), ("Which model is best for coding?", "best_model", {"work": "coding"})):
        do = understand(text)
        assert do and (do.tool, do.args) == (tool, args), text


def test_stuck_work_gets_one_way_out_and_then_an_answer(engine):  # noqa: F811
    c = engine["client"]
    chat = c.post("/api/chats", json={"harness": "agent"}).json()["id"]
    c.post(f"/api/chats/{chat}/messages", json={"text": "keep looping, please, with the files"})
    msgs = replies(c, chat, 2, 40)
    notes = [s["text"] for s in msgs[1]["meta"]["steps"] if s["type"] == "note"]
    assert sum("was stuck" in n for n in notes) == 1 and any("Stopped using tools" in n for n in notes) and msgs[1]["content"]
    c.post(f"/api/chats/{chat}/messages", json={"text": "babble on without end"})
    row = replies(c, chat, 4, 40)[3]
    assert row["content"].count("round and round it goes") == 1 and any("again and again" in s["text"] for s in row["meta"]["steps"] if s["type"] == "note")


def test_the_exam_runs_and_is_shown(engine):  # noqa: F811
    c = engine["client"]
    before = c.get("/api/exam").json()
    assert before["untested"]
    c.post("/api/exam", json={})
    for _ in range(300):
        now = c.get("/api/exam").json()
        if now["models"] and not now["current"]:
            break
        time.sleep(0.1)
    mid = before["untested"][0]
    assert now["models"][mid]["ran"] + now["models"][mid]["slow"] == len(exam.QUESTIONS) and mid not in now["untested"]
    assert mid in {m["id"] for m in c.get("/api/abilities").json()["models"]}
    t = Talk(engine)
    t.quiet()
    t.speak("What models do I have?")
    assert t.said("You have").startswith("You have 1 model")
    t.ws.close()
