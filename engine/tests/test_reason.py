"""Thought, reason, logic (2.71.0): work that looks at itself before it goes round again."""
import time
from types import SimpleNamespace

import pytest

from kimilm import reason
from test_engine import engine, run_team, team_of, tiny_gguf  # noqa: F401


def test_the_same_objection_in_other_words():
    same = [("The report does not include a source for the 2030 figure.", "No source was given for the 2030 figure in the report"),
            ("the conclusion section is missing", "There is no conclusion section."),
            ("It lacks a comparison of the prices", "The prices are not compared in the result; a comparison is required.")]
    other = [("row 3 is missing", "row 7 is missing"), ("sales.csv was not read", "costs.csv was not read"),
             ("add a second greeting", "the file report.csv was not saved"), ("the units are missing", "the sources are missing"), ("", "x")]
    assert all(reason.alike(a, b) and reason.alike(b, a) for a, b in same)
    assert not any(reason.alike(a, b) for a, b in other)


def test_what_changed_and_what_did_not():
    text = "The clinic opened in 1998 and serves four villages. It has two doctors, and the nearest hospital is 60 km away."
    assert reason.unchanged(text, text.replace("It has", "It  has").upper())
    assert not reason.unchanged(text, text.replace("two doctors", "three doctors and a nurse who visits every second week"))
    assert not reason.unchanged(text, text.replace("60", "80"))              # one number put right is a change
    long = text * 12                                                         # … and so is one sentence in a long report
    assert not reason.unchanged(long, long + " It was founded by Amina Said.") and not reason.unchanged(long, long.replace("four", "four small", 1))
    assert reason.grounded("serves four villages", text) and not reason.grounded("serves five villages", text)
    assert not reason.grounded("a", text) and not reason.grounded("", text)


def test_an_agent_may_say_that_it_is_already_there():
    assert reason.dispute('Already there: "The clinic opened in 1998"') == "The clinic opened in 1998"
    assert reason.dispute("Already there: two doctors") == "two doctors"
    assert reason.dispute("The clinic opened in 1998.") is None


def test_the_answer_of_a_second_look_is_weighed_and_not_believed():
    result, said = "The clinic opened in 1998.", ["the year is missing"]
    look = {"thought": "", "quote": "opened in 1998", "reason": "it is there", "wrong": "check", "next": "accept", "say": ""}
    assert reason.conclude(look, result, said)["next"] == "accept"
    assert reason.conclude({**look, "quote": "opened in 2001"}, result, said)["next"] == "other_way"     # not in the result
    assert reason.conclude({**look, "wrong": "result"}, result, said)["next"] == "other_way"             # contradicts itself
    assert reason.conclude(look, result, said, hard=True)["next"] == "other_way"                         # code found the fault
    fix = {**look, "wrong": "result", "next": "correct", "say": "The year is not there"}
    assert reason.conclude(fix, result, said) == {"next": "other_way", "say": "", "why": "it had nothing to say that was not said before"}
    assert reason.conclude({**fix, "say": "Put the founding date in the first line"}, result, said)["next"] == "correct"
    test = {**look, "wrong": "test", "next": "new_test", "say": "the year is given"}
    assert reason.conclude(test, result, said)["next"] == "new_test"
    assert reason.conclude(test, result, said, retested=True)["next"] == "other_way"                     # a test is changed once
    assert reason.conclude(None, result, said)["next"] == "other_way"


def test_an_answer_that_hides_a_failed_program_or_is_the_last_one_again():
    failed = {"type": "tool", "name": "run_python", "ok": True, "result": "FAILED (exit code 1)\nTraceback\nValueError: no column price"}
    assert "no column price" in reason.contradiction([failed], "The table is ready.")
    assert reason.contradiction([failed], "The program failed: there is no column price.") is None
    assert reason.contradiction([failed, {**failed, "result": "exit code 0"}], "The table is ready.") is None
    long = "The bus leaves at nine from the north gate and comes back at five in the afternoon, so take water, a hat and something to eat with you."
    assert reason.said_before(long, long, "But the north gate is closed on Sundays.") and not reason.said_before(long, long, "Say that again please")


@pytest.fixture(scope="module")
def model(engine):  # noqa: F811
    c = engine["client"]
    tiny_gguf(engine["tmp"] / "fake-model-Q4_K_M.gguf")
    m = c.post("/api/models/import", json={"path": str(engine["tmp"] / "fake-model-Q4_K_M.gguf")}).json()
    c.put(f"/api/models/{m['id']}", json={"compute": "cpu", "ctx": 8192})
    time.sleep(0.2)
    return engine


def log_of(msg):
    return " ".join(line["text"] for line in team_of(msg)["log"])


def test_a_planner_that_overlooked_something_finds_out(model):
    """The check objects again and again, never in the same words, to a result that is right."""
    _, status, msg = run_team(model["client"], "As a team (blind-check): collect some greetings, then summarise them in one line.")
    t1 = next(t for t in team_of(msg)["tasks"] if t["id"] == "t1")
    assert status == "done" and t1["status"] == "done" and not t1["partial"] and t1["attempts"] == 2, t1
    assert "came back with the same result as before" in log_of(msg) and "on a second look" in log_of(msg)


def test_a_planner_cannot_talk_itself_into_accepting(model):
    _, status, msg = run_team(model["client"], "As a team (bluffing-check): collect some greetings, then summarise them in one line.")
    t1 = next(t for t in team_of(msg)["tasks"] if t["id"] == "t1")
    assert status == "done" and t1["partial"] and t1["attempts"] == 3, t1
    assert "words that are not in it" in log_of(msg) and "fresh agent" in log_of(msg)


def test_a_test_that_asks_for_the_wrong_thing_is_corrected_once_and_said(model):
    _, status, msg = run_team(model["client"], "As a team (odd-test): collect some greetings, then summarise them in one line.")
    t1 = next(t for t in team_of(msg)["tasks"] if t["id"] == "t1")
    assert status == "done" and t1["status"] == "done" and not t1["partial"], t1
    assert "The test of t1 was corrected" in log_of(msg) and "corrected test" in t1["note"]


def test_the_planner_does_not_make_the_same_move_twice():
    from kimilm.missions import Mission
    m = SimpleNamespace(handoffs=[{"id": "s1", "status": "failed"}], refused=[], news=None, failing=lambda: 1, understanding="The site blocks us because of the missing key, so the key has to be found first.",
                        tasks={"s1": {"id": "s1", "name": "Fetch", "goal": "Download the price table from the site", "status": "failed"}})
    m.doubtful = lambda: Mission.doubtful(m)
    move = {"decision": "continue", "understanding": m.understanding, "steps": [{"name": "Fetch again", "goal": "Get the price table downloaded from the site"}]}
    assert "same aim" in Mission.same_move(m, move)
    assert Mission.same_move(m, {**move, "understanding": "The key was never needed; the table moved to another address, which has to be looked up."}) is None
    assert Mission.same_move(m, {**move, "steps": [{"name": "Ask", "goal": "Look for the table in the archive"}]}) is None
