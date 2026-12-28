"""2.57.0: KimiLM offered to other programs: agents, tasks, knowledge and media over MCP and REST, and the
OpenAI-compatible endpoint. The same stand-ins as the other suites.

    cd engine && python -m pytest -q tests/test_endpoints.py
"""
import json
import time

import httpx
import pytest
from test_apps import engine  # noqa: F401  (the fixture)


@pytest.fixture(scope="module")
def dev(engine):  # noqa: F811
    info = engine["client"].get("/api/devapi").json()
    return httpx.Client(base_url=f"http://127.0.0.1:{engine['dev_port']}", timeout=120, trust_env=False,
                        headers={"Authorization": f"Bearer {info['key']}"})


def call(dev, tool, /, **args):
    r = dev.post(f"/v1/{tool}", json=args)
    assert r.status_code == 200, r.text
    return r.json()["result"]


def model_id(c):
    return c.get("/api/bootstrap").json()["models"][0]["id"]


def ask(dev, model, messages, **more):
    return dev.post("/v1/chat/completions", json={"model": model, "messages": messages, **more})


def test_an_agent_can_be_asked_followed_and_continued(engine, dev):
    c = engine["client"]
    got = call(dev, "ask_agent", prompt="hello there", harness="agent", wait_seconds=60)
    assert got["state"] == "done" and got["reply"], got
    chat = c.get(f"/api/chats/{got['chat_id']}").json()
    assert chat["origin"] == "api"
    again = call(dev, "ask_agent", prompt="and once more", chat_id=got["chat_id"], wait_seconds=60)
    assert again["chat_id"] == got["chat_id"] and again["state"] == "done"
    assert len(c.get(f"/api/chats/{got['chat_id']}").json()["messages"]) == 4
    # the person's own chats are not for other programs to go on in, or to stop
    mine = c.post("/api/chats", json={"harness": "agent"}).json()
    assert dev.post("/v1/ask_agent", json={"prompt": "x", "chat_id": mine["id"]}).status_code == 400
    assert dev.post("/v1/stop_agent", json={"chat_id": mine["id"]}).status_code == 400
    assert dev.post("/v1/ask_agent", json={"prompt": "x", "harness": "nope"}).status_code == 400
    assert {"id": "planner"}.items() <= next(h for h in call(dev, "list_harnesses") if h["id"] == "planner").items()


def test_what_a_program_starts_asks_before_it_changes_something(engine, dev):
    """Unattended work of the user's approves its own actions; the same work started by a program does not."""
    c = engine["client"]
    assert c.get("/api/bootstrap").json()["settings"]["unattended_auto_approve"] is True
    got = call(dev, "ask_agent", prompt="write a note", harness="agent", wait_seconds=60)
    assert got["state"] == "waiting for approval" and got["approvals"], got
    for a in c.get(f"/api/chats/{got['chat_id']}").json()["pending_approvals"]:
        c.post(f"/api/approvals/{a['approval_id']}", json={"allow": False})
    assert call(dev, "agent_status", chat_id=got["chat_id"], wait_seconds=60)["state"] == "done"
    # a long-running task is unattended by nature: here it carries the mark that makes it ask
    task = call(dev, "start_long_task", task="Research greetings around the world")
    time.sleep(0.5)
    settings = c.get("/api/bootstrap").json()["settings"]
    assert not [k for k in settings if k.startswith("chat_asks:")]                 # the window is not told about each chat
    call(dev, "stop_agent", chat_id=task["chat_id"])
    assert c.get(f"/api/chats/{task['chat_id']}").json()["origin"] == "api"


def test_the_mark_reaches_the_agents_of_a_team():
    from kimilm.runner import Turn
    turn = Turn.__new__(Turn)
    chats = {"lead": {"id": "lead", "parent_chat_id": None}, "sub": {"id": "sub", "parent_chat_id": "lead"},
             "agent": {"id": "agent", "parent_chat_id": "sub", "origin": "schedule"}}
    marks = {"chat_asks:lead": True}

    class DB:
        setting = staticmethod(lambda k, d=None: marks.get(k, d))
        get = staticmethod(lambda _t, i: chats.get(i))
    turn.db, turn.chat = DB, chats["agent"]
    assert turn.asks
    marks.clear()
    assert not turn.asks


def test_a_proposed_task_is_saved_switched_off(engine, dev):
    c = engine["client"]
    made = call(dev, "propose_scheduled_task", name="Proposed", prompt="hello", when="every day at 07:00", harness="agent")
    row = next(s for s in c.get("/api/schedules").json()["schedules"] if s["id"] == made["id"])
    assert not row["enabled"] and made["on"] is False
    assert dev.post("/v1/start_task", json={"task_id": made["id"]}).status_code == 400            # not until it is on
    c.put(f"/api/schedules/{made['id']}", json={"enabled": True})
    run = call(dev, "start_task", task_id=made["id"])
    assert call(dev, "agent_status", chat_id=run["chat_id"], wait_seconds=60)["state"] == "done"
    assert any(t["id"] == made["id"] and t["on"] for t in call(dev, "list_tasks"))
    c.delete(f"/api/schedules/{made['id']}")


def test_knowledge_can_be_added_and_searched(engine, dev):
    c = engine["client"]
    prj = c.post("/api/projects", json={"name": "Solar"}).json()
    made = call(dev, "add_knowledge_text", project_id="solar", name="../../plants", text="The Garissa plant reached 23.4 percent.")
    assert made["file"] == "plants.md"
    for _ in range(50):
        hits = call(dev, "search_knowledge", project_id=prj["id"], query="Garissa plant percent")
        if hits:
            break
        time.sleep(0.1)
    assert hits[0]["file"] == "plants.md" and "23.4" in hits[0]["text"]
    assert any(p["id"] == prj["id"] and p["files"] == 1 for p in call(dev, "list_projects"))
    assert dev.post("/v1/search_knowledge", json={"project_id": "nope", "query": "x"}).status_code == 400


def test_media_says_what_is_missing(engine, dev):
    assert "No image model" in dev.post("/v1/make_picture", json={"prompt": "a tree"}).json()["error"]
    assert "No speech model" in dev.post("/v1/speak", json={"text": "hello"}).json()["error"]
    assert dev.post("/v1/transcribe", json={"path": "/no/such.wav"}).status_code == 400
    assert dev.post("/v1/job_status", json={"job_id": "nope"}).status_code == 400


def test_parts_can_be_switched_off(engine, dev):
    c = engine["client"]
    try:
        info = c.put("/api/devapi", json={"parts": {"agents": False, "models": False}}).json()
        assert "ask_agent" not in info["tools"] and "save_app" in info["tools"]
        for _ in range(50):
            try:
                if dev.get("/v1").status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(0.1)
        assert dev.post("/v1/ask_agent", json={"prompt": "x"}).status_code in (404, 405)
        assert dev.post("/v1/chat/completions", json={"messages": [{"role": "user", "content": "x"}]}).status_code in (404, 405)
    finally:
        c.put("/api/devapi", json={"parts": {}})
        for _ in range(50):
            try:
                if dev.get("/v1/models").status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(0.1)


# ------------------------------------------------------------------------------------ the OpenAI API
def test_openai_models_and_a_model_on_this_computer(engine, dev):
    c = engine["client"]
    mid = model_id(c)
    names = {m["id"] for m in dev.get("/v1/models").json()["data"]}
    assert {"kimilm", "kimilm/planner", mid} <= names
    r = ask(dev, mid, [{"role": "user", "content": "hello"}], max_tokens=50).json()
    assert r["object"] == "chat.completion" and r["choices"][0]["message"]["content"].strip()
    assert r["choices"][0]["finish_reason"] == "stop"
    text, ends = "", []
    with dev.stream("POST", "/v1/chat/completions", json={"model": mid, "stream": True, "stream_options": {"include_usage": True},
                                                          "messages": [{"role": "user", "content": "hello"}]}) as s:
        assert s.headers["content-type"].startswith("text/event-stream")
        for line in s.iter_lines():
            if line.startswith("data: ") and line != "data: [DONE]":
                d = json.loads(line[6:])
                for ch in d["choices"]:
                    text += ch["delta"].get("content") or ""
                    ends.append(ch["finish_reason"])
        assert line == "" or line == "data: [DONE]"
    assert text.strip() == r["choices"][0]["message"]["content"].strip() and "stop" in ends


def test_openai_passes_the_callers_tools_through(engine, dev):
    mid = model_id(engine["client"])
    tool = {"type": "function", "function": {"name": "list_files", "description": "x",
                                             "parameters": {"type": "object", "properties": {"path": {"type": "string"}}}}}
    r = ask(dev, mid, [{"role": "user", "content": "please list files"}], tools=[tool]).json()
    m = r["choices"][0]
    assert m["finish_reason"] == "tool_calls" and m["message"]["tool_calls"][0]["function"]["name"] == "list_files"
    json.loads(m["message"]["tool_calls"][0]["function"]["arguments"])


def test_openai_agent_goes_on_in_the_same_chat(engine, dev):
    c = engine["client"]
    talk = [{"role": "system", "content": "Be brief."}, {"role": "user", "content": "hello from a program"}]
    first = ask(dev, "kimilm/agent", talk).json()["choices"][0]["message"]["content"]
    made = [x for x in c.get("/api/chats").json()["chats"] if x["origin"] == "api"]
    talk += [{"role": "assistant", "content": first + "\n"}, {"role": "user", "content": "and a second question"}]
    assert ask(dev, "kimilm/agent", talk).status_code == 200
    after = [x for x in c.get("/api/chats").json()["chats"] if x["origin"] == "api"]
    assert len(after) == len(made), "the same conversation started another chat"
    # a conversation KimiLM does not know: a chat that holds what was said before
    ask(dev, "kimilm/agent", [{"role": "user", "content": "A"}, {"role": "assistant", "content": "B"},
                              {"role": "user", "content": "hello again"}])
    newest = c.get("/api/chats").json()["chats"]
    new = next(x for x in newest if x["origin"] == "api" and x["id"] not in {m["id"] for m in after})
    assert [m["content"] for m in c.get(f"/api/chats/{new['id']}").json()["messages"]][:3] == ["A", "B", "hello again"]


def test_openai_refuses_what_it_cannot_do(engine, dev):
    mid = model_id(engine["client"])
    hi = [{"role": "user", "content": "hi"}]
    assert ask(dev, "cloud:openai:x", hi).status_code == 404
    assert ask(dev, "nope", hi).json()["error"]["code"] == "model_not_found"
    assert ask(dev, "kimilm", hi, tools=[{"type": "function", "function": {"name": "x"}}]).status_code == 400
    assert ask(dev, "kimilm", [{"role": "assistant", "content": "x"}]).status_code == 400
    assert ask(dev, mid, hi, n=2).status_code == 400
    assert ask(dev, mid, [{"role": "user", "content": "word " * 60000}]).json()["error"]["code"] == "context_length_exceeded"
    assert ask(dev, mid, [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": "data:image/png;base64,AA=="}}]}]).status_code == 400
    assert dev.post("/v1/chat/completions", content=b"{").status_code == 400
    assert ask(dev, mid, [{"role": "user", "content": "explode"}]).status_code in (200, 500)
    assert httpx.post(str(dev.base_url) + "/v1/chat/completions", json={"messages": hi}, trust_env=False).status_code == 401


def test_openai_a_caller_that_goes_away_stops_the_work(engine, dev):
    c = engine["client"]
    with dev.stream("POST", "/v1/chat/completions", json={"model": "kimilm/agent", "stream": True, "messages": [
            {"role": "user", "content": "take your time and say hello"}]}) as s:
        next(s.iter_lines())
    deadline = time.time() + 15
    while time.time() < deadline and c.get("/api/busy").json()["active"]:
        time.sleep(0.2)
    assert c.get("/api/busy").json()["active"] == 0
