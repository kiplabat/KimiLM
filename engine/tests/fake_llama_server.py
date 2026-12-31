#!/usr/bin/env python3
"""A stand-in for llama-server for engine tests: same command-line flags and OpenAI-style endpoints, scripted
answers. Tool calls: if tools are offered and the last user message contains 'list files', it calls list_files
once; 'write' → write_file; then answers. JSON-schema requests get a minimal valid object.

Planner (2.4.0): a plan request answers 'team' when the conversation says "as a team" (or when 'direct' is not
allowed) with two tasks, t2 depending on t1; a checkpoint asks t1 to fix its work once when the request says
"retry-me", and answers agents' questions; agents call ask_lead when their task says "ask the planner".

Sequenced runs (2.5.0): "forgetful plan" gives three steps without depends_on (t2 only names t1 in its goal), like a
small planner does; "explode" in a step's goal makes its agent fail with a server error; the result check
('met') fails once for goals with "retry-me" and always for goals with "never-pass"; "hang-once" makes the
server send nothing for a long time, once per model file (a file beside the model remembers it, because the
engine restarts this process); /tokenize counts four characters per token.

Long-running tasks (2.9.0): a "next move" request (schema with decision + steps) is scripted from the number of
steps done, which the prompt states: three steps Survey → Draft → Polish, then finish. Words in the request
change the script: "hits a blocker" (the first agent reports one, the planner changes the plan), "needs my
answer" (the planner asks after the first step), "planner breaks" (the second move fails with a server error),
"note-step" (the first step writes a file), "slow-steps". An agent whose brief asks for a handoff ends its reply
with one. A set-up request (schema with team + limits) answers with values out of range, to be repaired.

Failure recovery (2.15.0): "stubborn planner" gives a step that fails, then the same step again (which the app
refuses), and only then another way; "hopeless task" gives a different failing step every time, until the app
pauses the task.

Fail fast (2.20.0): "fail-fast plan: <goal>" gives one step with that goal. Agents: "gate files" reads two files
that are not there (the same error twice); "broken code" runs code that fails the same way each time; "snake
program" calls run_python although its kit has no Python, then (with all its tools) writes the step's file in code;
"need my permission" reports at once that it needs a key. A fresh agent (its brief says an earlier attempt
"stopped early") just answers. "Long task: needs a key it lacks" is a long-running task whose first step reports
that; after my answer the planner gives a step that uses the mirror.

Roundtables (2.46.0): a set-up request (schema with topic + agenda) seats an Optimist and a Pessimist (and a double
to be dropped); "table that cannot be set" fails that call; "unhurried table" writes its turns slowly. A turn (the system prompt says "roundtable") is a line
of words that differ from turn to turn. Words in the request change the turns: "parrot table" (every turn is the
same sentence), "closes early" (a first try that ends the debate, then a real turn), "chatty seats" (a turn that
goes on in another speaker's name). The note-taker settles one point; the closing summary gives a verdict.

Hand-overs, sizes and long replies (2.47.0). Agents: "silent finish" says "I will write the file now.", writes
note.txt and then ends without a word; asked by the app for its result it gives one, unless its task says "stays
silent". "thin reply" writes note.txt and answers only "Saved to note.txt.". The result check of such steps passes
only when the content of the file reached it. "sized plan" gives two steps with sizes (a light one-line step and a
heavy long one). "recite the long list" answers with item-1 … item-60 and honours max_tokens (one word is one
token), ending with finish_reason "length" until the list is through; "write the big file" calls write_file with
250 words and is cut off in the middle of the call's arguments when max_tokens is smaller. "machine talk table"
makes a roundtable's first try of every turn a turn about context windows and loaded models.

Fewer and shorter calls (2.49.0). "ponder at length" thinks for 400 pieces before it answers; when the request
carries reasoning_budget_tokens and says "keeps to its budget" it stops thinking at the budget, as a model server
that knows the field does. "three look-ups at once" reads a.txt, b.txt and c.txt: in one reply with three tool
calls when the request allows several (parallel_tool_calls), else one call per reply. "look up by code" runs a
Python program that reads the same files with kimilm.call_many.

Cold start (2.50.0). "name your tools" answers with the names of the tools the request carried and the line of the
request that says which were left out. "plan prompt check" makes a planner-mode plan whose step says which
system prompt the plan call had. "the last step stays silent" writes nothing in a plan's last step, so that the
app has to ask for the answer. A step told "It is the last step" answers "The whole answer: …".

Side by side (2.51.0). The server knows its number of reply slots (-np). "which reply slot" answers with the
id_slot the request carried. A saved slot remembers the number of slots of the server that saved it and does
not load into a server with another number, as measured on llama.cpp b12207. A model whose file name holds
"slowload" takes three seconds to start. "take your time" answers after three seconds without holding up other
requests.

One pool (2.55.0). Started with --kv-unified, the -c context is one pool for all reply slots, as measured on
llama.cpp b12207: a reply may fill more than an equal share; a conversation stays in its slot; when room is short
the idle conversation used longest ago is cleared; when the replies being written together outgrow the pool every
one of them fails with "Context size has been exceeded"; a request larger than the pool is refused with 400. A
request with return_progress is told its prompt size before the reply starts. "what does the pool hold" answers
with the pool's size, what each slot holds and which slots were cleared. A request weighs 200 tokens unless its
words say "weighs N tokens". A state saved by a pooled server loads into any pooled server, and into no other.

Routines (2.53.0). "keep a tally" runs a program that adds a line to tally.txt and prints the count; it stops with
an error when the folder holds break.flag. Told about routines (the request says "routine=true") it marks the
program as the task's routine; shown a routine that failed, it runs a repaired one (without the flag check).
"spoil the tally" marks its program as the routine and then writes another file. "tally in a chat" marks a
program as a routine where there is no scheduled task. "track the weather" writes the routine of the report: it
asks the weather tool for Nairobi's readings as JSON and adds a line to nairobi_weather.csv."""
import argparse
import asyncio
import json
import re
import sys
import time
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

p = argparse.ArgumentParser()
p.add_argument("-m")
p.add_argument("--port", type=int)
p.add_argument("--host")
p.add_argument("--api-key")
p.add_argument("--alias")
p.add_argument("--list-devices", action="store_true")
p.add_argument("-ngl", default="auto")
p.add_argument("--device", "-dev")
p.add_argument("-t", type=int, default=4)
p.add_argument("-tb")      # declared so "-tb 12" is not read as "-t b"
p.add_argument("--spec-type", default="none")
p.add_argument("--slot-save-path")
p.add_argument("--cache-ram", default="8192")
p.add_argument("-np", type=int, default=1)
p.add_argument("-c", type=int, default=0)
p.add_argument("--kv-unified", action="store_true")
# The engine's random API key can start with "-" (about 1 start in 64); argparse would then read it as a flag
# and exit, which looked like a rare random test failure. Pass it as --api-key=VALUE. llama-server is not affected.
argv = sys.argv[1:]
for i, a in enumerate(argv[:-1]):
    if a == "--api-key":
        argv[i:i + 2] = [f"--api-key={argv[i + 1]}"]
        break
args, _ = p.parse_known_args(argv)
if not args.list_devices and args.device != "none":     # report placement like llama.cpp does (read by the runtime)
    on_gpu = 33 if args.ngl in ("auto", "all") else min(33, int(args.ngl))
    print(f"load_tensors: offloaded {on_gpu}/33 layers to GPU", flush=True)
    print(f"load_tensors:   CPU_Mapped model buffer size = {(33 - on_gpu) * 10 + 5}.00 MiB", flush=True)
    print(f"load_tensors:      Vulkan0 model buffer size = {on_gpu * 10}.00 MiB", flush=True)
    print("llama_kv_cache:    Vulkan0 KV buffer size =   64.00 MiB", flush=True)
if args.list_devices:
    import os
    print("Available devices:\n" + os.environ.get("FAKE_DEVICES", "  Vulkan0: Fake GPU (8192 MiB, 8000 MiB free)"))
    sys.exit(0)
SLOTS = args.np
POOL = args.c if args.kv_unified else 0     # 2.55.0: tokens all reply slots share (0: a share for each slot)
HELD, BUSY, ORDER, PURGED = {}, {}, {}, []  # slot -> tokens it holds; -> tokens of the reply being written; use order
app = FastAPI()


def minimal(schema):
    if "oneOf" in schema:
        return minimal(schema["oneOf"][0])
    if "enum" in schema:
        return schema["enum"][0]
    if "const" in schema:
        return schema["const"]
    t = schema.get("type")
    if t == "object":
        out = {}
        for k in schema.get("required", []):
            out[k] = minimal(schema["properties"][k])
        if "memories" in schema.get("properties", {}):
            out["memories"] = [{"scope": "global", "kind": "preference", "text": "Prefers short answers with tables."}]
        if "lessons" in schema.get("properties", {}):
            out["lessons"] = ["Narrow subjects find downloadable CSV files more often than broad ones."]
        if "steps" in schema.get("properties", {}):
            out["steps"] = [{"title": "Look at the folder", "detail": ""}, {"title": "Report", "detail": ""}]
        return out
    if t == "array":
        return []
    if t == "string":
        return "fake summary of the earlier conversation" if schema.get("maxLength", 0) > 1000 else "x" * max(schema.get("minLength", 1), 1)
    if t in ("integer", "number"):
        return 0
    if t == "boolean":
        return False
    return None


def text_of(content):
    if isinstance(content, list):
        return " ".join(p.get("text", "") for p in content if p.get("type") == "text") + \
            f" [{sum(p.get('type') == 'image_url' for p in content)} images]"
    return content or ""


def decide(body):
    names = {t["function"]["name"] for t in body.get("tools") or []}
    if names == {"act"}:                                       # 2.63.0: a spoken turn: one tool, the others named with the request
        said = next((text_of(m.get("content")) for m in reversed(body["messages"]) if m["role"] == "user"), "")
        kit = re.findall(r"^- (\w+)\(", said, re.M)
        if "find another way" in said and body["messages"][-1]["role"] != "tool":
            return {"tool": ("act", {"tool": "find_tool", "arguments": {"what": "notes of a project"}})}
        d = decide({**body, "tools": [{"function": {"name": n}} for n in kit], "messages": body["messages"]}) if "wrong tool please" not in said or body["messages"][-1]["role"] == "tool" \
            else {"tool": ("weathr", {"places": ["Nairobi"]})}
        if d.get("tool"):
            d = {**d, "tool": ("act", {"tool": d["tool"][0], "arguments": d["tool"][1]})}
        return d
    msgs = body["messages"]
    tools = {t["function"]["name"] for t in body.get("tools") or []}
    last_user = next((m for m in reversed(msgs) if m["role"] == "user"), {"content": ""})
    after_tool = msgs and msgs[-1]["role"] == "tool"
    text = text_of(last_user.get("content"))
    said = " ".join(text_of(m.get("content")) for m in msgs if m["role"] == "user")
    if ("keep a tally" in text or "spoil the tally" in text or "tally in a chat" in text) and "run_python" in tools:
        made = [m for m in msgs if m["role"] == "assistant" and m.get("tool_calls")]      # 2.53.0: routines
        tally = ("import os\n{check}n = len(open('tally.txt').read().splitlines()) if os.path.exists('tally.txt') "
                 "else 0\nopen('tally.txt', 'a').write(f'run {{n + 1}}\\n')\nprint(f'tally: {{n + 1}} runs')\n")
        broken = "if os.path.exists('break.flag'):\n    raise SystemExit('the tally is broken')\n"
        if not made:
            if "in this run it failed" in text:
                return {"tool": ("run_python", {"code": "# repaired\n" + tally.format(check=""), "routine": True,
                                                "description": "Add this run to the tally (repaired)"})}
            marked = "routine=true" in text or "tally in a chat" in text
            return {"tool": ("run_python", {"code": tally.format(check=broken), "description": "Add this run to the tally",
                                            **({"routine": True} if marked else {})})}
        if "spoil the tally" in text and len(made) == 1 and "write_file" in tools:
            return {"tool": ("write_file", {"path": "extra.txt", "content": "one more thing"})}
        return {"text": "Tallied."}
    if "track the weather" in said and ("track the weather" in text or "Now do step" in text) and "run_python" in tools:
        # 2.53.0: the tracker of the report, as a routine (in planner mode: the one step of its plan)
        if after_tool:
            return {"text": "The reading is in nairobi_weather.csv."}
        return {"tool": ("run_python", {"routine": True, "description": "Add Nairobi's weather to the file", "code": (
            "import csv, os\nfrom kimilm import call\n"
            "w = call('weather', places=['Nairobi'], as_json=True)[0]\n"
            "new = not os.path.exists('nairobi_weather.csv')\n"
            "with open('nairobi_weather.csv', 'a', newline='') as f:\n"
            "    out = csv.writer(f)\n"
            "    if new:\n"
            "        out.writerow(['time', 'temperature', 'humidity_percent', 'wind_speed', 'precipitation_mm'])\n"
            "    out.writerow([w['time'], w['temperature'], w['humidity_percent'], w['wind_speed'], w['precipitation_mm']])\n"
            "print(f\"{w['place']}: {w['temperature']} {w['units']['temperature']} at {w['time']}\")\n")})}
    if "which reply slot" in text and not after_tool:          # 2.51.0: the slot the app chose for this lease
        return {"text": f"reply slot {body.get('id_slot')} of {SLOTS}"}
    if "what does the pool hold" in text and not after_tool:
        held = ", ".join(f"slot {s} holds {n}" for s, n in sorted(HELD.items())) or "nothing"
        return {"text": f"pool {POOL} in {SLOTS} slots: {held}; cleared {sorted(set(PURGED))}; "
                        f"this is slot {body.get('id_slot')}"}
    if ("name your tools" in text or ("name your tools" in said and "Now do step" in text)) and not after_tool:
        left = next((ln for ln in said.splitlines() if ln.startswith("Tools not loaded")), "nothing left out")
        return {"text": "TOOLS " + " ".join(sorted(tools)) + " || " + left}
    if "It is the last step" in text and not after_tool:       # 2.50.0: planner mode, the last step answers
        users_ = " ".join(text_of(m.get("content")) for m in msgs if m["role"] == "user")
        return {"text": "" if "the last step stays silent" in users_ else "The whole answer: both steps are done."}
    if "show system prompt" in text and not after_tool:        # tests read what reached the prompt
        return {"text": (msgs[0]["content"][:14000] + " || " + text[:6000]).replace("\n", " ")}
    if msgs and msgs[0]["role"] == "system" and text_of(msgs[0].get("content")).startswith("You take part in a roundtable"):
        if "machine talk table" in text and "Your last try was not kept" not in text:      # 2.47.0
            return {"text": "Before anything else we must settle our context window: the loaded model has a token "
                            "limit, and with this much RAM and no GPU the context size decides everything here."}
        return {"text": roundtable_turn(text), "delay": 0.06 if "unhurried table" in text else 0}
    for trigger, tool, key in (("search earlier chats for ", "search_chats", "query"),
                               ("search knowledge for ", "search_knowledge", "query"),
                               ("note decision: ", "update_project_notes", "text"),
                               ("read resource ", "read_connector_resource", "uri"),
                               ("paint a picture of ", "generate_image", "prompt"),
                               ("say aloud: ", "speak", "text"), ("write down what is said in ", "transcribe_audio", "path"),
                               ("compose music: ", "generate_music", "prompt"), ("podcast of ", "make_podcast", "source"),
                               ("film a clip of ", "generate_video_clip", "prompt")):
        if trigger in text and tool in tools and not after_tool:
            args = {key: text.split(trigger, 1)[1].strip()}
            if tool == "update_project_notes":
                args["section"] = "Decisions"
            return {"tool": (tool, args)}
    # apps (2.34.0): the App builder writes index.html ("Build a game called …"); with "save with the tool" in the
    # request it then calls save_app itself, otherwise the app saves the draft when the turn ends. "broken app"
    # writes a script with a syntax error, so save_app answers with what to fix.
    if "Make me a game:" in text and "build_app" in tools and not after_tool:                   # 2.35.0
        wish = text.split("Make me a game:", 1)[1].strip().splitlines()[0]
        return {"tool": ("build_app", {"description": wish, "kind": "game", "dims": "2D"})}
    if "Build a game called" in text and "write_file" in tools and not after_tool:
        broken = "broken app" in text
        page = ("<!doctype html><html><head><title>Stand-in</title></head><body><canvas id=c></canvas><script>"
                + ("let x = ;" if broken else "addEventListener('keydown', () => {}); kimi.storage.set('ok', 1);")
                + "</script></body></html>")
        return {"tool": ("write_file", {"path": "index.html", "content": page})}
    if "save with the tool" in text and "save_app" in tools and after_tool and not any(
            (c.get("function") or {}).get("name") == "save_app" for m in msgs for c in (m.get("tool_calls") or [])):
        return {"tool": ("save_app", {"notes": "saved by the stand-in"})}
    if "film about " in text and "make_video" in tools and not after_tool:        # video (2.14.0)
        subject = text.split("film about ", 1)[1].strip()
        return {"tool": ("make_video", {"title": f"About {subject}", "scenes": [
            {"narration": f"This is {subject}.", "picture": f"a photo of {subject}"},
            {"narration": "And that is all there is to say.", "picture": f"{subject} at sunset"}]})}
    if "cut the video " in text and "edit_video" in tools and not after_tool:     # "cut the video <path> to <a>-<b>"
        path, _, part = text.split("cut the video ", 1)[1].partition(" to ")
        a, _, b = part.partition("-")
        return {"tool": ("edit_video", {"source": path.strip(), "start": float(a), "end": float(b)})}
    if "podcast from the attached" in text and "make_podcast" in tools and not after_tool:
        return {"tool": ("make_podcast", {"minutes": 3})}
    if "repaint " in text and "edit_image" in tools and not after_tool:      # "repaint <path> so that <what>"
        path, _, what = text.split("repaint ", 1)[1].partition(" so that ")
        return {"tool": ("edit_image", {"image": path.strip(), "prompt": what.strip()})}
    if "sloppy call for " in text and not after_tool:     # a call that is nearly right (2.16.0): repaired by the app
        return {"tool": ("Read-File", {"arguments": {"file": text.split("sloppy call for ", 1)[1].split()[0], "max_chars": "200"}})}
    if "call without a path" in text and not after_tool:  # one that cannot be repaired: said, with how to call it
        return {"tool": ("read_file", {"max_chars": 10})}
    if after_tool and msgs[-1].get("content", "").startswith(("- chat_id", "[", "Added to the project notes",
                                                              "No earlier chat")):
        return {"text": "Found: " + msgs[-1]["content"][:600].replace("\n", " ")}
    users = " ".join(text_of(m.get("content")) for m in msgs if m["role"] == "user")
    if "images]" in text and "[0 images]" not in text:
        return {"text": "I can see " + text.split("[")[-1].rstrip("]")}
    if "babble on without end" in text:                           # 2.64.0: a model that says one thing for ever
        return {"text": "Here is what I found. " + "round and round it goes, and nothing comes of it, " * 400, "delay": 0.001}
    if tools and "keep looping" in users and "list_files" in tools:   # a model stuck in a loop
        return {"tool": ("list_files", {"path": "."})}
    if "slow" in users and not tools:
        return {"text": " ".join(["word"] * 25), "delay": 0.12}
    if "slowly" in text and tools and not after_tool and "list_files" in tools:
        return {"tool": ("list_files", {"path": "."}), "delay": 1.5}
    if "Message from me while you were working" in text:
        return {"text": "Noted your new message: " + text.split(":)")[-1].strip()[:60]}
    if "three look-ups at once" in users and "read_file" in tools:         # 2.49.0: several calls in one reply
        asked = [m for m in msgs if m["role"] == "assistant" and m.get("tool_calls")]
        names = ["a.txt", "b.txt", "c.txt"]
        if body.get("parallel_tool_calls") and not asked:
            return {"tools": [("read_file", {"path": n}) for n in names]}
        if not body.get("parallel_tool_calls") and len(asked) < 3:
            return {"tool": ("read_file", {"path": names[len(asked)]})}
        return {"text": "All three files are read."}
    if "Build what we worked out above in" in text or "in kimi lab please" in text.lower():        # 2.69.0: writes the call as text, then goes on
        if "use_app" in tools and not after_tool:
            return {"tool": ("use_app", {"app": "Kimi Lab"})}
        used = [c["function"]["name"] for m in msgs for c in m.get("tool_calls") or []]
        if "circuit" in tools and "circuit" not in used:
            call = ('circuit(name="Phone charger", parts=[{"id": "BT1", "kind": "dc", "v": 12}, {"id": "R1", "kind": "res", "r": 70}, {"id": "R2", "kind": "res", "r": 50}], '
                    'nets=[["BT1.+", "R1.1"], ["R1.2", "R2.1"], ["BT1.-", "R2.2", "GND"]], goals=[{"label": "Output", "what": "avg", "at": "R2.1", "lo": 4.5, "hi": 5.5}], time=0.01)')
            return {"text": f"I will draw the circuit.\n\n```python\n{call}\n```\n" + f"Wait, let me check. This is correct.\n\n```python\n{call}\n```\n" * 6
                            + "\nI have designed and simulated it. The simulation showed a stable 6 V."}
        if after_tool:
            return {"text": "The lab says: " + text_of(msgs[-1].get("content"))[:600]}
    if "only talk about the lab" in users and "circuit" in tools:                               # … or never uses a tool at all
        return {"text": "I have simulated the circuit. The simulation results show 6 V."}
    if "make the ball smaller" in users and "look" in tools:      # 2.68.0: an agent that works in an open app
        done = sum(1 for m in msgs if m["role"] == "tool")
        return ({"tool": ("look", {})} if not done else {"tool": ("scale", {"k": 0.5})} if done == 1 else
                {"text": "It is half as big now: " + text_of(msgs[-1].get("content"))[:200]})
    if "look up by code" in text and "run_python" in tools and not after_tool:
        return {"tool": ("run_python", {"description": "Read the three files at once", "code": (
            "from kimilm import call_many, tools\n"
            "answers = call_many([('read_file', {'path': n}) for n in ('a.txt', 'b.txt', 'c.txt')])\n"
            "print(len(answers), sorted(tools())[:3])\n"
            "for a in answers:\n    print(str(a).strip()[-12:])\n")})}
    if "You stopped without writing your result" in text:        # 2.47.0: the app asks for the missing result
        return {"text": "" if "stays silent" in users else "The result: the note says hello."}
    if "tell me a long story" in text.lower():                  # 2.61.0: time to interrupt it
        return {"text": "Once upon a time, a small fox lived by the river. " + " ".join(
            f"On day {w} the fox walked to the {p} and met a friend." for w, p in zip(
                "one two three four five six seven eight nine ten".split(), "hill lake forest bridge farm mill tower garden market harbour".split())),
                "delay": 0.05}
    if "what did i miss" in text.lower():
        return {"text": "Interrupted." if "interrupted your last answer" in text else "Nothing was interrupted."}
    if "recite the long list" in users:                          # a reply longer than its room (2.47.0)
        said = sum(text_of(m.get("content")).count("item-") for m in msgs if m["role"] == "assistant")
        room = int(body.get("max_tokens") or 2048)
        rest = [f"item-{i}" for i in range(said + 1, 61)]
        return {"text": " ".join(rest[:room]), "finish": "length" if len(rest) > room else "stop"}
    if "write the big file" in text and "write_file" in tools and not after_tool:
        return {"tool": ("write_file", {"path": "big.txt", "content": " ".join(f"w{i}" for i in range(250))}),
                "cut": int(body.get("max_tokens") or 2048) < 250}
    if after_tool and "silent finish" in users:
        return {"text": ""}
    if after_tool and "thin reply" in users:
        return {"text": "Saved to note.txt."}
    if "silent finish" in text and "write_file" in tools and not after_tool:
        return {"say": "I will write the file now.", "tool": ("write_file", {"path": "note.txt", "content": "hello"})}
    task, calls = step_goal(text), sum(1 for m in msgs if m["role"] == "assistant" and m.get("tool_calls"))
    if task and "stopped early" not in text:      # fail fast (2.20.0): agents that cannot finish
        if "gate files" in task and "read_file" in tools and calls < 3:
            return {"tool": ("read_file", {"path": f"gate-{calls + 1}.txt"})}
        if "broken code" in task and "run_python" in tools and calls < 3:
            return {"tool": ("run_python", {"code": f"# try {calls + 1}\nraise ValueError('the gate is shut')"})}
        if "need my permission" in task and "report_failure" in tools and not after_tool:
            return {"tool": ("report_failure", {"tried": "asked the archive for the file", "need": "permission",
                                                "error": "the archive needs a key", "detail": "an API key for the archive"})}
    if task and "snake program" in task and not after_tool:
        if "run_python" not in tools:             # its kit has no Python: it calls it anyway
            return {"tool": ("run_python", {"code": "print('hello')"})}
        path = re.search(r"exactly these paths \(the app checks them\):\n- (.+)", text)
        return {"tool": ("run_python", {"code": f"open(r'{path.group(1).strip()}', 'w').write('hello from the snake')"})}
    m = re.search(r"\(From the app\) Not finished: these files your task must leave are not there:\n- (\S+)", text)
    if m and "write_file" in tools and not after_tool:    # the app's reminder of a missing file (2.19.0)
        return {"tool": ("write_file", {"path": m.group(1), "content": "the report"})}
    if tools and not after_tool:
        # 2.19.0: a tool's answer kept with save_to; a long answer read; paging in code; a program that hangs
        m = re.search(r"save the guide to (\S+)", text)
        if m and any(n.endswith("get_guide") for n in tools):
            return {"tool": (next(n for n in tools if n.endswith("get_guide")), {"save_to": m.group(1)})}
        if "read the guide" in text and any(n.endswith("get_guide") for n in tools):
            return {"tool": (next(n for n in tools if n.endswith("get_guide")), {})}
        m = re.search(r"page through the items into (\S+)", text)
        if m and "run_python" in tools:
            return {"tool": ("run_python", {"code": PAGING.replace("OUT", m.group(1))})}
        m = re.search(r"hang in code(?: for (\d+) seconds)?", text)
        if m and "run_python" in tools:
            args = {"code": HANG}
            if m.group(1):
                args["timeout"] = int(m.group(1))
            return {"tool": ("run_python", args)}
        said = text.lower()                                              # talking (2.61.0)
        if "start a long running task" in said.replace("-", " ") and "start_long_task" in tools:
            return {"tool": ("start_long_task", {"task": "Long task: collect the prices"})}
        if "keep listening longer" in said and "change_setting" in tools:
            return {"tool": ("change_setting", {"name": "voice_follow_seconds", "value": "20"})}
        if "every morning" in said and "create_schedule" in tools:
            return {"tool": ("create_schedule", {"name": "Morning news", "prompt": "Tell me the news", "when": "every day at 08:00"})}
        if "list files" in text and "list_files" in tools:
            return {"tool": ("list_files", {"path": "."})}
        if "write" in text and "write_file" in tools:
            return {"tool": ("write_file", {"path": "note.txt", "content": "hello"})}
        if "ask the planner" in text.split("Your task", 1)[-1].split("Done when")[0] and "ask_lead" in tools:
            return {"tool": ("ask_lead", {"question": "Which language?"})}
        if "whoami" in text:
            name = next((n for n in tools if n.endswith("whoami")), None)
            if name:
                return {"tool": (name, {})}
    if after_tool:
        return {"text": f"Done. The tool said: {msgs[-1]['content'][:60]}" + handoff(text)}
    if "The planner reviewed your result" in text and "add a second greeting" in text:         # an agent that does what it is told
        return {"text": "Hello from the fake model. Good day: that is the second greeting." + handoff(text)}
    # memory chosen for the request arrives in a <context> block on the latest message (2.4.2)
    ctx = text.split("</context>")[0] if "<context>" in text else ""
    return {"text": "Hello from the fake model. " + ("I remember: " + ctx[-80:] if "remembered" in ctx else "")
            + handoff(text)}


VOCAB = ("amber birch cedar delta ember fjord grove harbor island jasper kettle lagoon meadow nectar orchard "
         "pebble quarry ridge saffron timber umber valley willow yarrow zephyr anchor basalt canyon dune estuary "
         "fallow glacier heath inlet juniper knoll ledge marsh nettle oasis prairie quill reef steppe thicket "
         "upland vale wharf yew zenith arbor brook cairn dell eddy fen").split()


def roundtable_turns(last):
    """How many turns the talk in a roundtable prompt has so far (the ones that left the prompt included)."""
    talk = last.split("(latest last):\n", 1)[-1].split("\n\nNow it is")[0].split("\n\nThis call you are not a seat")[0]
    shown = 0 if "(nobody has spoken yet)" in talk else len([b for b in talk.split("\n\n") if b.strip()])
    first = re.search(r"The talk from turn (\d+)", last)
    return shown + (int(first.group(1)) - 1 if first else 0)


def roundtable_turn(last):
    """One turn of a roundtable, or its closing summary (2.46.0)."""
    import random
    n = roundtable_turns(last)
    if "you write the closing summary" in last:
        return f"Verdict: after {n} turns the table holds that a first test is worth running. Next: run that test."
    name = re.search(r"Now it is (.+?)'s turn\.", last).group(1)
    line = " ".join(random.Random(n * 7919 + 13).sample(VOCAB, 10))
    if "parrot table" in last:
        return "The impossibility is the only possibility, and that is all there is."
    if "closes early" in last and "(From the app) Your last try was not kept" not in last:
        return "There is no more to it, so this debate ends here."
    if "chatty seats" in last:
        other = "Pessimist" if name != "Pessimist" else "Optimist"
        return f"{name}: I say {line}.\n{other}: and I answer with something nobody asked me for at all."
    if "The host has just spoken" in last:
        return f"To the host's point, {line}."
    return f"I say {line}."


def step_goal(last, said=None):
    """The agent's own task in a brief of a planned run ("Your task …") or a long-running task ("Your step …").
    In a later round of the same step the last message is the planner's objection: all of it counts then."""
    for mark in ("Your task", "Your step"):
        if mark in (said if said is not None else last):
            return last.split("Done when")[0].split(mark)[-1]
    return ""


PAGING = """import csv
from kimilm import call, tools
assert "list_items" in tools(), tools()
rows, page = [], 1
while True:
    got = call("list_items", page=page, per_page=10)
    rows += got["items"]
    if not got["has_more"]:
        break
    page += 1
with open("OUT", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=["id", "title"])
    w.writeheader()
    w.writerows(rows)
print(f"{len(rows)} items from {page} pages")
"""
HANG = """import os, subprocess, sys, time
child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"])
with open("hang-pids.txt", "w") as f:
    f.write(f"{os.getpid()} {child.pid}")
time.sleep(600)
"""


def handoff(text):
    """Agents of a long-running task end with a handoff block (their brief asks for it)."""
    m = re.search(r"Your step \((s\d+) “(.+?)”\)", text)
    if not m or "## Handoff" not in text:
        return ""
    found = "blocker: the site is down" if "report a blocker" in step_goal(text) else "nothing new"
    return (f"\n\n## Handoff\nDone: finished {m.group(2)} with a greeting\nFound: {found}\n"
            f"Next: do the next part after {m.group(2)}")


def mission_move(body, users):
    """The planner of a long-running task: what happens after `n` steps."""
    last = text_of(body["messages"][-1].get("content"))
    n = int((re.search(r"Steps done so far: (\d+)", last) or [0, 0])[1])
    slow = " slowly" if "slow-steps" in users else ""
    move = {"understanding": f"The task is a relay of greetings; {n} steps are done so far.",
            "reason": f"after {n} steps", "decision": "continue", "steps": [],
            "outline": ["Survey", "Draft", "Polish"]}
    step = lambda name, goal, **kw: {"name": name, "goal": goal, "done_when": "a greeting", **kw}  # noqa: E731
    if "Connected services the agents have tools for" in last:       # what the planner was told about connectors
        told = last.split("Connected services the agents have tools for (what each promises):\n", 1)[1].split("\n")[0]
        move["understanding"] += " The planner was told of these services: " + told[:200]
    if "skilled relay" in users:                      # 2.46.0: steps that are given skills and tools by the planner
        if n == 0:
            move["steps"] = [step("Check", "show system prompt", agent="Checker", harness="reviewer",
                                  use_skills=["closing-summary"], tools=["python", "web"])]
        elif n == 1:
            move["steps"] = [step("Count", "say hello and compute the average with Python and search the web",
                                  agent="Counter", use_skills=["experiment-design"])]
        else:
            move["decision"] = "finish"
        return move
    if "panel first" in users:                        # 2.46.0: a step that is a roundtable, then one that builds on it
        if n == 0:
            move["steps"] = [step("Discuss", "Hold a roundtable of 4 turns on whether greetings should be short.",
                                  agent="Panel", harness="roundtable")]
        elif n == 1:
            move["steps"] = [step("Write up", "say hello and write what the panel settled")]
        else:
            move["decision"] = "finish"
        return move
    if "hits a blocker" in users:
        if n == 0:
            move["steps"] = [step("Fetch", "say hello and report a blocker")]
        elif n == 1 and "blocker: the site is down" in last:
            move.update(reason="the site is down, so use the saved copy", changed=True,
                        outline=["Use the saved copy instead", "Report"],
                        steps=[step("Workaround", "say hello from the saved copy", agent="Archivist", harness="agent")])
        else:
            move["decision"] = "finish"
        return move
    if "needs my answer" in users:
        if n == 0:
            move["steps"] = [step("Prepare", "say hello before painting")]
        elif n == 1 and "My latest message to you:" not in last:
            move.update(decision="ask", question="Which colour should it be?")
        elif n == 1:
            colour = last.split("My latest message to you:", 1)[1].split("\n")[0].strip()
            move["steps"] = [step(f"Paint {colour}"[:40], f"say hello in {colour}")]
        else:
            move["decision"] = "finish"
        return move
    if "stubborn planner" in users:
        if n == 0 or (n == 1 and "Not run, because it repeats a failure" not in last):
            move["steps"] = [step("Fetch", "say hello then explode at the site")]     # the second time: the same again
        elif n == 1:
            move.update(reason="the site fails every time, so read the mirror", changed=True,
                        steps=[step("Mirror", "say hello from the mirror instead", agent="Archivist", harness="agent")])
        else:
            move["decision"] = "finish"
        return move
    if "hopeless task" in users:
        ways = ["explode while reading the archive", "phone the owner and explode there", "use a cached copy then explode",
                "explode after asking a colleague", "explode in a completely new manner tomorrow"]
        if n < 4 and "My latest message to you" not in last:
            move["steps"] = [step(f"Try {n + 1}", f"say hello, {ways[n]}")]
        else:
            move["decision"] = "finish"
        return move
    if "needs a key it lacks" in users:               # 2.20.0: the first agent reports that only I can help
        if n == 0:
            move["steps"] = [step("Fetch", "say hello then need my permission")]
        elif n == 1 and "My latest message to you:" in last:
            move.update(reason="you said to use the mirror", changed=True,
                        steps=[step("Mirror", "say hello from the public mirror", agent="Archivist", harness="agent")])
        else:
            move["decision"] = "finish"
        return move
    if "planner breaks" in users and n == 1:
        return None
    if "note-step" in users and n == 0:
        move["steps"] = [step("Note", "write a note for the user")]
        return move
    plan = [("Survey", "say hello: survey the notes"), ("Draft", "say hello: draft from the survey" + slow),
            ("Polish", "say hello: polish the draft")]
    if "note-step" in users or "planner breaks" in users:
        plan = plan[:2]
    if n < len(plan):
        move["steps"] = [step(*plan[n])]
    else:
        move["decision"] = "finish"
    return move


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.middleware("http")
async def auth(request: Request, call_next):
    if request.url.path.startswith("/v1") and request.headers.get("authorization") != f"Bearer {args.api_key}":
        return JSONResponse({"error": "unauthorised"}, 401)
    return await call_next(request)


@app.get("/v1/models")
async def models():
    return {"data": [{"id": args.alias, "aliases": [args.alias]}]}


@app.post("/v1/embeddings")
async def embeddings(request: Request):
    """Word-hash vectors: texts that share words point the same way (enough to test search by meaning)."""
    import hashlib
    import math
    import re
    body = await request.json()
    inputs = body["input"] if isinstance(body["input"], list) else [body["input"]]
    data = []
    for i, t in enumerate(inputs):
        v = [0.0] * 64
        for w in re.findall(r"\w{3,}", t.lower()):
            v[int(hashlib.md5(w.encode()).hexdigest(), 16) % 64] += 1.0
        n = math.sqrt(sum(x * x for x in v)) or 1.0
        data.append({"index": i, "embedding": [x / n for x in v]})
    return {"data": data, "model": "embedding"}


TIMINGS = {"prompt_n": 50, "prompt_ms": 100.0, "predicted_n": 10, "predicted_ms": 200.0,
           "prompt_per_second": 500.0, "predicted_per_second": 50.0, "cache_n": 0}
CACHED = []     # recent prompts (llama-server keeps several in RAM with --cache-ram and picks the best match)


def rendered_of(body):
    msgs = body.get("messages") or []
    system = msgs[0] if msgs and msgs[0]["role"] == "system" else None
    return (text_of(system.get("content")) if system else "") + json.dumps(body.get("tools") or []) + \
        "".join(m["role"] + text_of(m.get("content")) for m in msgs if m is not system)


def prompt_tokens(body):
    """What a request counts for in the pool and in the progress it is told. The stand-in has no tokenizer and
    never had a context limit: a request weighs 200 tokens unless its words say "weighs N tokens"."""
    import re
    said = re.findall(r"weighs (\d+) tokens", rendered_of(body))
    return int(said[-1]) if said else 200


def pool_take(slot, tokens):
    """One pool for all slots (2.55.0), as b12207 does it. Returns False when the replies being written together
    do not fit: the real server then fails every one of them; here the one that arrives fails."""
    if sum(n for s, n in BUSY.items() if s != slot) + tokens > POOL:
        return False
    idle = sorted((s for s in HELD if s != slot and s not in BUSY), key=lambda s: ORDER.get(s, 0))
    while idle and sum(n for s, n in HELD.items() if s != slot) + tokens > POOL:
        PURGED.append(idle[0])                      # the idle conversation used longest ago is cleared
        HELD.pop(idle.pop(0), None)
    HELD[slot] = BUSY[slot] = tokens
    ORDER[slot] = max(ORDER.values(), default=0) + 1
    return True


def timings(body):
    """Like llama-server: speed depends on threads (best at 6 here), CPU vs GPU, and speculative decoding on
    repetitive output; a prompt cache reuses the longest common prefix of the rendered prompt (system, then
    tools, then the conversation — the order of Qwen's chat template)."""
    msgs = body.get("messages") or []
    rendered = rendered_of(body)
    common = 0
    for prev in CACHED:
        n = 0
        for a, b in zip(prev, rendered):
            if a != b:
                break
            n += 1
        common = max(common, n)
    CACHED.insert(0, rendered)
    del CACHED[8:]
    writes = 50.0 - abs(args.t - 6) * 2.5 + (5.0 if args.device == "none" else 0.0)
    last = text_of(msgs[-1].get("content")) if msgs else ""
    if args.spec_type != "none" and "Copy this list exactly" in last:
        writes *= 2
    return {**TIMINGS, "cache_n": common // 4, "prompt_n": max(1, (len(rendered) - common) // 4),
            "predicted_per_second": writes}


def structured(schema, body):
    """Planner answers for the orchestrator; everything else gets a minimal valid object."""
    props = schema.get("properties", {})
    users = " ".join(text_of(m.get("content")) for m in body["messages"] if m["role"] == "user").lower()
    if "track the weather" in users and set(props) == {"steps"}:     # 2.53.0: the whole run is one program
        return {"steps": [{"title": "Write the tracker as one program and run it", "detail": "run_python with routine=true"}]}
    if "plan prompt check" in users and set(props) == {"steps"}:     # 2.50.0: which prompt the plan call had
        system = text_of(body["messages"][0].get("content")) if body["messages"][0]["role"] == "system" else ""
        return {"steps": [{"title": ("lean" if system.startswith("You plan work") else "whole") + " prompt, "
                                    + ("tools named" if "read_file, " in system else "tools not named"), "detail": ""}]}
    if "one-step plan" in users and set(props) == {"steps"}:         # 2.49.0: planner mode, a plan of one step
        return {"steps": [{"title": "Say hello", "detail": ""}]}
    raw = " ".join(text_of(m.get("content")) for m in body["messages"] if m["role"] == "user")
    if "scenes" in props and "title" in props:        # video (2.14.0): the scenes of a short video
        n = int(re.search(r"as (\d+) scenes", raw).group(1))
        subject = "solar pumps" if "MATERIAL:" in raw else (re.search(r"about: (.+?)\.", raw) or [None, "the subject"])[1]
        return {"title": f"A short film about {subject}",
                "scenes": [{"narration": f"Scene {i + 1} tells one thing about {subject}. It is said in a plain way.",
                            "picture": f"A wide photo of {subject}, part {i + 1}, soft morning light",
                            "caption": f"Part {i + 1}"} for i in range(min(n, 3))]}
    if "points" in props and "PART:" in raw:          # podcast (2.13.0): notes of one part of a document
        part = raw.split("PART:", 1)[1].split("JSON only")[0].strip()
        return {"points": [s.strip() + "." for s in part.replace("\n", " ").split(".")[:2] if s.strip()]}
    if "segments" in props and "summary" in props:    # podcast: the outline
        n = int(re.search(r"as (\d+) segments", raw).group(1))
        return {"title": "The Stand-in Report", "summary": "What the document says, in short.",
                "segments": [{"title": t, "points": [f"point about {t.lower()}"]} for t in ["Solar pumps", "Costs and savings", "Next steps"][:max(2, min(3, n))]]}
    if "lines" in props and "EXCERPTS FROM THE DOCUMENT" in raw:      # podcast: one part of the script
        part = re.search(r"Write part (\d+) of (\d+)", raw)
        excerpt = " ".join(raw.split("EXCERPTS FROM THE DOCUMENT:", 1)[1].split()[:7])
        both = "B" in props["lines"]["items"]["properties"]["speaker"]["enum"]
        lines = [{"speaker": "A", "text": f"Part {part.group(1)} of {part.group(2)}. The document says: {excerpt}."},
                 {"speaker": "B" if both else "A", "text": "Uhm... that is **interesting** (laughs), and it costs $45 [pause] really."}]
        return {"lines": lines}
    if "decision" in props and "steps" in props:      # a long-running task's next move (2.9.0)
        return mission_move(body, users)
    if "topic" in props and "agenda" in props:        # a roundtable's table is set (2.46.0)
        if "table that cannot be set" in users:
            return None
        out = {"topic": "Whether the plan in the request can work",
               "agenda": ["What does the plan need?", "What could stop it?", "What should be done first?"]}
        if "seats" in props:
            known = props["seats"]["items"]["properties"].get("skills", {}).get("items", {}).get("enum", [])
            out["seats"] = [{"name": "Optimist", "about": "argues that it can work", "skills": [k for k in known if k == "builder"]},
                            {"name": "Pessimist", "about": "argues that it cannot", "skills": [k for k in known if k == "skeptic"]},
                            {"name": "optimist", "about": "a double to be dropped"}]
        return out
    if "settled" in props and "avoid" in props:       # a roundtable's note-taker
        n = roundtable_turns(text_of(body["messages"][-1].get("content")))
        return {"settled": [f"After turn {n} the table agrees that a small test comes first."],
                "open": ["Which test comes first?"], "avoid": []}
    if "team" in props and "limits" in props:         # the set-up of a task, with values to be repaired
        harnesses = props["team"]["items"]["properties"]["harness"]["enum"]
        out = {"name": "Greeting study", "goal": "Collect greetings and write them up, without asking anything.",
               "done_when": "a report of the greetings exists", "kind": "reply" if "single-reply-task" in users else "mission",
               "team": [{"name": "Researcher", "harness": "agent", "role": "worker", "about": "finds greetings",
                         **({"skills": ["checking-results", "checking-results"], "tools": ["web", "files", "web"]}
                            if "skills" in props["team"]["items"]["properties"] else {})},
                        {"name": "Writer", "harness": "writer" if "writer" in harnesses else "agent",
                         "about": "writes the report"},
                        {"name": "researcher", "harness": "agent", "about": "a duplicate to be dropped"}],
               "limits": {"hours": 5000, "steps": 0, "step_minutes": 1}, "allow": ["files", "files"],
               "outline": ["Collect", "Write"]}
        if "when" in props:
            out["when"] = "every day at 07:30"
        if "trigger" in props:                                        # 2.58.0: what starts a trigger task
            out["trigger"] = {"on": "computer", "target": "battery", "mode": "below", "value": "20"} if "planned trigger" in users \
                else {"on": "folder", "target": "/no/such/folder"}
        return out
    if "approach" in props and "tasks" in props:
        allowed = props["approach"]["enum"]
        ff = re.search(r"fail-fast plan: ([^.\n]+)", raw)
        if "team" in allowed and ff:                              # one step whose agent cannot finish (2.20.0)
            task = {"id": "t1", "name": "Gate", "goal": ff.group(1).strip(), "done_when": "a greeting"}
            if "snake" in task["goal"]:
                task.update(done_when="report.txt is saved in the team folder", expects=["team/report.txt"])
            return {"approach": "team", "reason": "one step", "final": "the result", "tasks": [task]}
        if "team" in allowed and "design a specialist" in users and "make" in props["tasks"]["items"]["properties"]:
            return {"approach": "team", "reason": "a specialist and a writer", "final": "the greeting", "tasks": [
                {"id": "t1", "name": "Greeting", "goal": "say hello", "done_when": "a greeting", "depends_on": [],
                 "make": {"name": "Greeting expert", "tools": ["files"],
                          "instructions": "You are an expert in greetings. Greet, then say who you are."}},
                {"id": "t2", "name": "Summarise", "goal": "summarise t1", "done_when": "one line",
                 "depends_on": ["t1"], "harness": "writer"}]}
        if "team" in allowed and "file-leaving plan" in users:   # a step that must leave a file (2.19.0)
            return {"approach": "team", "reason": "one step", "final": "the report", "tasks": [
                {"id": "t1", "name": "Report", "goal": "say hello and keep a report", "done_when": "a greeting",
                 "expects": ["team/report.txt"]}]}
        if "team" in allowed and "in parts" in users and "This step is a job of several parts" not in users \
                and "with a sub-team" not in users:
            # 2.31.0: two parts that do not need each other, then one that needs both
            return {"approach": "team", "reason": "two independent parts", "parts": ["hellos", "goodbyes"],
                    "final": "both", "tasks": [
                        {"id": "t1", "name": "Hellos", "goal": "say hello at length", "done_when": "a greeting",
                         "depends_on": []},
                        {"id": "t2", "name": "Goodbyes", "goal": "say goodbye at length", "done_when": "a farewell",
                         "depends_on": []},
                        {"id": "t3", "name": "Combine", "goal": "combine t1 and t2", "done_when": "one line",
                         "depends_on": ["t1", "t2"]}]}
        if "team" in allowed and "with a sub-team" in users:
            if "This step is a job of several parts" in users:          # the sub-planner's own plan
                return {"approach": "team", "reason": "split", "final": "the parts", "tasks": [
                    {"id": "t1", "name": "Part A", "goal": "say hello", "done_when": "a greeting", "depends_on": [],
                     "team": True},
                    {"id": "t2", "name": "Part B", "goal": "say goodbye", "done_when": "a farewell", "depends_on": []}]}
            return {"approach": "team", "reason": "a big part and a summary", "final": "the summary", "tasks": [
                {"id": "t1", "name": "Gather", "goal": "gather greetings in two parts", "done_when": "greetings",
                 "depends_on": [], "team": True},
                {"id": "t2", "name": "Summarise", "goal": "summarise t1", "done_when": "one line",
                 "depends_on": ["t1"]}]}
        if "team" in allowed and "forgetful plan" in users:
            return {"approach": "team", "reason": "three steps", "final": "all parts", "tasks": [
                {"id": "t1", "name": "Find", "goal": "say hello" + (" then explode" if "explode-first" in users else ""),
                 "done_when": "a greeting"},
                {"id": "t2", "name": "Summarise", "goal": "summarise what t1 found" + (" slowly" if "slow-steps" in users else ""),
                 "done_when": "one line"},
                {"id": "t3", "name": "Publish", "goal": "publish the summary", "done_when": "a report"}]}
        if "planner" in props and "hand-off plan" in users:      # 2.32.0: the planner hands the planning on
            return {"approach": "team", "planner": props["planner"]["enum"][0], "planner_why": "it planned better here",
                    "tasks": []}
        step_props = props["tasks"]["items"]["properties"]
        if "team" in allowed and "skilled plan" in users and "model" in step_props:   # 2.32.0: models by skill
            ids = step_props["model"]["enum"]
            mine = next((i for i in ids if i.startswith("fake-model")), ids[0])
            return {"approach": "team", "reason": "two kinds of work", "final": "the summary", "tasks": [
                {"id": "t1", "name": "Sources", "goal": "say hello from the sources", "done_when": "a greeting",
                 "depends_on": [], "skill": "research"},
                {"id": "t2", "name": "Write", "goal": "summarise t1", "done_when": "one line", "depends_on": ["t1"],
                 "skill": "writing", "model": mine, "model_why": "it writes well enough and is loaded"}]}
        if "team" in allowed and "sized plan" in users and "writes" in step_props:    # 2.47.0: steps with sizes
            return {"approach": "team", "reason": "a quick look-up and a long write-up", "final": "the report", "tasks": [
                {"id": "t1", "name": "Lookup", "goal": "say hello in one line", "done_when": "a greeting",
                 "depends_on": [], "writes": "line", "work": "light"},
                {"id": "t2", "name": "Report", "goal": "summarise t1 as a full report", "done_when": "a report",
                 "depends_on": ["t1"], "writes": "long", "work": "heavy"}]}
        if "team" in allowed and ("direct" not in allowed or "as a team" in users):
            agents = props["tasks"]["items"]["properties"].get("agent", {}).get("enum")
            marks = "".join(f" ({m})" for m in ("retry-me", "never-pass", "blind-check", "bluffing-check", "odd-test") if m in users)
            return {"approach": "team", "reason": "two steps", "final": "both parts", "tasks": [
                {"id": "t1", "name": "Collect", "goal": "say hello" + marks + (" and ask the planner" if "ask the planner" in users else ""),
                 "done_when": "a greeting", "agent": (agents or ["Collector"])[0], "role": "worker", "harness": "agent"},
                {"id": "t2", "name": "Summarise", "goal": "summarise t1", "done_when": "one line",
                 "depends_on": ["t1"], "agent": (agents or ["Collector", "Writer"])[-1], "role": "worker", "harness": "agent"}]}
        return {"approach": "direct", "tasks": []}
    if "actions" in props:
        last = text_of(body["messages"][-1].get("content"))
        actions = []
        if "Question from t1" in last:
            actions.append({"do": "answer", "task": "t1", "text": "use English"})
        return {"actions": actions}
    if "wrong" in props and "next" in props:        # 2.71.0: the second look at a disagreement (reason.py)
        look = text_of(body["messages"][-1].get("content"))
        base = {"thought": "the result is a greeting", "quote": "", "reason": "seen again", "wrong": "result", "next": "correct", "say": "the second greeting is missing still"}
        if "blind-check" in look:
            return {**base, "wrong": "check", "next": "accept", "quote": "Hello from the fake model"}
        if "bluffing-check" in look:
            return {**base, "wrong": "check", "next": "accept", "quote": "Good evening to all of you"}
        if "odd-test" in look:
            return {**base, "wrong": "test", "next": "new_test", "say": "one greeting is in the result"}
        return base
    if "met" in props and "reason" in props:        # the strict check of one step's result
        task = text_of(body["messages"][-1].get("content")).split("Acceptance test")[0]
        CHECKED[task] = CHECKED.get(task, 0) + 1
        if "blind-check" in task or "bluffing-check" in task:      # the same objection, never in the same words
            return {"reason": ["There is no greeting to be found", "It does not have any greeting", "A greeting was not written"][CHECKED[task] % 3], "met": False}
        if "odd-test" in task:
            return {"reason": "it is not signed by the king", "met": "one greeting is in the result" in text_of(body["messages"][-1].get("content"))}
        if "never-pass" in task:
            return {"reason": "the second greeting is still missing", "met": False}
        if "thin reply" in task or "stays silent" in task:       # 2.47.0: passes only if the file's content came
            shown = text_of(body["messages"][-1].get("content")).split("Files the step left", 1)
            ok = len(shown) == 2 and "hello" in shown[1]
            return {"reason": "complete" if ok else "the result does not contain the note's text", "met": ok}
        if "retry-me" in task and CHECKED[task] == 1:
            return {"reason": "add a second greeting", "met": False}
        return {"reason": "complete", "met": True}
    return minimal(schema)


CHECKED = {}
HUNG = Path(args.m).with_suffix(".hung") if args.m else None


@app.post("/slots/{slot}")
async def slots(slot: int, request: Request):
    """Like llama-server: 'save' writes what the slot holds to a file; 'restore' reads a file into the slot and
    overwrites what it held (a prompt survives that only if a later request moved it to the in-memory cache)."""
    body = await request.json()
    action = request.query_params.get("action")
    if not args.slot_save_path:
        return JSONResponse({"error": {"message": "slot save path is not set"}}, 501)
    path = Path(args.slot_save_path) / Path(body.get("filename") or "x").name
    if not 0 <= slot < args.np:
        return JSONResponse({"error": {"message": "Invalid slot ID"}}, 400)
    if action == "save":
        if not CACHED:
            return JSONResponse({"error": {"message": "empty slot"}}, 400)
        path.write_text(("pool" if POOL else f"slots={args.np}") + "\n" + CACHED[0], encoding="utf-8")
        return {"id_slot": slot, "filename": path.name, "n_saved": len(CACHED[0]) // 4}
    if action == "restore":
        if not path.exists():
            return JSONResponse({"error": {"message": "no such file"}}, 404)
        head, _, text = path.read_text(encoding="utf-8").partition("\n")
        # b12207: a state does not move between servers with other slot counts; one saved by a server with one
        # pool for all slots loads into any such server (2.55.0)
        if head != ("pool" if POOL else f"slots={args.np}"):
            return JSONResponse({"error": {"message": "Unable to restore slot: No available space in KV cache or "
                                                      "invalid slot save file"}}, 400)
        if CACHED:
            CACHED[0] = text
        else:
            CACHED.append(text)
        return {"id_slot": slot, "filename": path.name, "n_restored": len(text) // 4}
    return JSONResponse({"error": {"message": "unknown action"}}, 400)


@app.post("/tokenize")
async def tokenize(request: Request):
    body = await request.json()
    return {"tokens": list(range(len(body.get("content") or "") // 4))}


@app.post("/v1/rerank")
async def rerank(request: Request):
    """2.59.0: how many of the question's words a document has, for its length; "take ages" makes it too slow."""
    body = await request.json()
    if "take ages" in body["query"]:
        await asyncio.sleep(6)
    words = set(re.findall(r"\w{3,}", body["query"].lower()))
    out = [{"index": i, "relevance_score": len(words & set(re.findall(r"\w{3,}", d.lower()))) / (1 + len(d) / 200)}
           for i, d in enumerate(body["documents"])]
    return {"object": "list", "results": sorted(out, key=lambda r: -r["relevance_score"])}


@app.post("/v1/chat/completions")
async def chat(request: Request):
    body = await request.json()
    if not POOL:
        return await answer(body)
    # 2.55.0: one pool of context for all reply slots
    slot = body.get("id_slot")
    if slot is None:
        slot = min((s for s in range(SLOTS) if s not in BUSY), key=lambda s: ORDER.get(s, 0), default=0)
    tokens = prompt_tokens(body)
    if tokens > POOL:
        return JSONResponse({"error": {"code": 400, "type": "exceed_context_size_error", "n_prompt_tokens": tokens,
                                       "n_ctx": POOL, "message": f"request ({tokens} tokens) exceeds the available "
                                       f"context size ({POOL} tokens), try increasing it"}}, 400)
    if not pool_take(slot, tokens + 16):
        return JSONResponse({"error": {"code": 500, "message": "Context size has been exceeded.",
                                       "type": "server_error"}}, 500)
    try:
        out = await answer(body)
    except BaseException:
        BUSY.pop(slot, None)
        raise
    if not isinstance(out, StreamingResponse):
        BUSY.pop(slot, None)
        return out
    inner = out.body_iterator

    async def held():
        try:
            if body.get("return_progress"):          # the prompt's size, before anything is read, then when read
                for processed in (0, tokens):
                    yield "data: " + json.dumps({"choices": [{"index": 0, "delta": {"role": "assistant", "content": None},
                                                              "finish_reason": None}],
                                                 "prompt_progress": {"total": tokens, "cache": 0, "processed": processed,
                                                                     "time_ms": 0}}) + "\n\n"
            async for part in inner:
                yield part
        finally:
            BUSY.pop(slot, None)
    out.body_iterator = held()
    return out


async def answer(body):
    said = " ".join(text_of(m.get("content")) for m in body["messages"] if m["role"] == "user")
    if "hang-once" in said and HUNG is not None and not HUNG.exists():
        HUNG.write_text("hung once")
        time.sleep(40)                              # a stuck model: no bytes at all
    goal = step_goal(text_of(body["messages"][-1].get("content")), said)
    if "take your time" in said:
        await asyncio.sleep(3)                      # 2.51.0: a reply that takes a while, in any chat
    if "slowly" in goal:
        time.sleep(4)                               # a step that takes a while (tests stop a run in the middle)
    if "at length" in goal:
        await asyncio.sleep(2.5)                    # a while, without holding up other requests (2.31.0: side by side)
    if "explode" in goal:
        return JSONResponse({"error": {"message": "the fake model exploded"}}, 500)
    rf = body.get("response_format")
    if rf:
        answer = structured(rf["json_schema"]["schema"], body)
        if answer is None:                          # a planner call that fails (tests: the relay still moves)
            return JSONResponse({"error": {"message": "the fake planner broke"}}, 500)
        content = json.dumps(answer)
        if body.get("stream"):                      # llama-server streams schema answers like any other reply
            def one():
                yield "data: " + json.dumps({"choices": [{"index": 0, "delta": {"role": "assistant", "content": content},
                                                          "finish_reason": None}]}) + "\n\n"
                yield "data: " + json.dumps({"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]}) + "\n\n"
                yield "data: " + json.dumps({"choices": [], "timings": timings(body), "usage": {}}) + "\n\n"
                yield "data: [DONE]\n\n"
            return StreamingResponse(one(), media_type="text/event-stream")
        return {"choices": [{"message": {"role": "assistant", "content": content}, "finish_reason": "stop"}],
                "timings": timings(body)}
    d = decide(body)
    if d.get("delay") and "tool" in d:
        time.sleep(d["delay"])
    if not body.get("stream"):
        msg = {"role": "assistant", "content": d.get("text", "")}
        if "tools" in d:
            msg["tool_calls"] = [{"id": f"call_{i}", "type": "function",
                                  "function": {"name": n, "arguments": json.dumps(a)}}
                                 for i, (n, a) in enumerate(d["tools"], 1)]
        if "tool" in d:
            msg["tool_calls"] = [{"id": "call_1", "type": "function", "function": {"name": d["tool"][0], "arguments": json.dumps(d["tool"][1])}}]
        return {"choices": [{"message": msg, "finish_reason": d.get("finish", "stop")}], "timings": timings(body)}

    def gen():
        def chunk(delta, finish=None):
            return "data: " + json.dumps({"choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}) + "\n\n"
        yield chunk({"role": "assistant", "content": None})
        if body.get("chat_template_kwargs", {}).get("enable_thinking"):
            said = " ".join(text_of(m.get("content")) for m in body["messages"] if m["role"] == "user").lower()
            pieces = 1
            if "ponder at length" in said:           # 2.49.0: a model that thinks for a long time
                pieces = 400
                if "keeps to its budget" in said and body.get("reasoning_budget_tokens") is not None:
                    pieces = min(pieces, int(body["reasoning_budget_tokens"]))
            for k in range(pieces):                  # other words each time: saying one thing for ever is cut (2.64.0, loops.py)
                yield chunk({"reasoning_content": f"thinking {VOCAB[(k * k * 7 + k * 3) % len(VOCAB)]}{k % 11} "})
        if "tools" in d:                             # several tool calls in one reply
            for i, (name, a) in enumerate(d["tools"]):
                yield chunk({"tool_calls": [{"index": i, "id": f"call_{i + 1}", "function": {"name": name, "arguments": ""}}]})
                yield chunk({"tool_calls": [{"index": i, "function": {"arguments": json.dumps(a)}}]})
            yield chunk({}, "tool_calls")
        elif "tool" in d:
            name, a = d["tool"]
            if d.get("say"):                        # words before the call, as models often write them
                yield chunk({"content": d["say"]})
            written = json.dumps(a)
            if d.get("cut"):                        # the reply's room ended in the middle of the arguments
                written = written[:len(written) // 2]
            yield chunk({"tool_calls": [{"index": 0, "id": "call_1", "function": {"name": name, "arguments": ""}}]})
            yield chunk({"tool_calls": [{"index": 0, "function": {"arguments": written}}]})
            yield chunk({}, "length" if d.get("cut") else "tool_calls")
        else:
            for word in d["text"].split(" "):
                yield chunk({"content": word + " "})
                time.sleep(d.get("delay") or 0.005)
            yield chunk({}, d.get("finish", "stop"))
        yield "data: " + json.dumps({"choices": [], "timings": timings(body), "usage": {}}) + "\n\n"
        yield "data: [DONE]\n\n"
    return StreamingResponse(gen(), media_type="text/event-stream")


if "slowload" in str(args.m or ""):          # 2.51.0: a model that takes a while to load
    time.sleep(3)
uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")
