"""Runs one chat turn with the chosen harness and model, streaming everything to the UI.

Loop harnesses (mode):
  chat      one reply, no tools
  agent     tool loop with a step limit
  planner   short plan → each step with tools → final answer
  research  fixed stages run by code (plan searches → search → rank → read → download files → extract facts →
            cited report). The model only answers small questions, so it cannot loop.
  team      a planner turns the request into a sequence of steps (orchestrator.py): steps run one after another,
            each starts when the results it needs are accepted, every result is checked and sent round again
            until it passes, then the planner writes the answer. "agent" and "planner" turns hand multi-step
            requests to it automatically (Settings → Teams), and the delegate tool uses it too.
  mission   a long-running task (missions.py, 2.9.0): the planner keeps its understanding of the problem, gives
            one step at a time to an agent, reads the handoff the agent leaves and decides the next step from
            it, changing the plan when the findings call for it, until the task is done or a limit is reached.
Pipeline harnesses: a Python program run as a task; its output streams into the chat.

Every tool-using turn has a loop guard: repeated or near-identical calls are refused (the model is told why), tools
have per-turn caps (searches especially), several unproductive results in a row trigger a "change approach" note and
then a forced write-up, and a time limit stops the turn with a summary of what was found.

The user can send follow-ups while a reply is being written: queued ones run right after it; "steer" ones are handed
to the agent at its next step.

Each turn is saved as one assistant message whose meta.steps lists text, tool calls and results in order, so a
reloaded chat looks exactly like the live one.

Recovery (2.5.0): a model call that hangs or loses its server (llm.LLMTimeout, llm.LLMUnreachable) restarts the
model and is tried once more before the turn gives up with a clear message. Turns that belong to a planned run
load their model with the context the run needs (orchestrator.RunFit), and give memory back when the run ends."""
import asyncio
import hashlib
import json
import os
import platform
import re
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

from . import media, reason as reason_, run_script as launcher, toolcheck, with_old_names
from .cloud import USAGE, CloudError
from .db import new_id, now
from .llm import LLMContextFull, LLMError, LLMTimeout, LLMUnreachable, estimate_tokens
from .loops import Circle, distinct
from .mcp import tool_key
from .orchestrator import KIT_WORDS, Orchestra, RunFit, looks_multistep, make_prop, team_tools
from .procs import end_tree
from .providers import is_cloud
from .recovery import public as public_entry, signature
from .runtime import RuntimeError_
from . import textcalls
from .tools import ALWAYS, GROUPS, ON_REQUEST, Tool, ToolContext, ToolDenied, ToolError, builtin_tools, whole_computer

TOOL_RESULT_LIMIT = 6000      # characters of a tool result a model is given (online models, and the default)
ROLES = ("worker", "strategist", "vision")
SNAPSHOT_GROUPS = ("files", "python", "setup", "connector")   # 2.32.0: changes worth a snapshot first
ROLE_HELP = ("worker = a model on this computer for routine, well-defined parts; strategist = the strongest model "
             "(often online) for planning and hard reasoning; vision = a model that can see images and video.")
PLAN_SCHEMA_STEP = {"type": "object", "required": ["title"], "properties": {
    "title": {"type": "string", "maxLength": 90}, "detail": {"type": "string", "maxLength": 300}}}
TEXT_TOOLCALL = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", re.S)
URL_RE = re.compile(r"https?://[^\s)>\]]+")

BASE_PROMPT = """You are KimiLM, an assistant on the user's own computer. {where}
The computer runs {os}. Today's date is given with each request.
Be direct and practical. Use Markdown. Never invent file contents, numbers or sources: read, fetch or compute them."""

AGENT_RULES = """You can use tools. Use one when it helps; otherwise just answer. After tool results, continue until \
the task is done, then give a clear final answer (what you did, what you found, where files are).
Never repeat a tool call you already made; if something did not work twice, try a different approach or answer with \
what you have. When code or a command fails, read the error, fix the cause and run it again; check results before \
you rely on them. If a search says NO RELEVANT RESULTS, do not search for the same thing again.
Changes (writing files, running code, scheduling, connector actions that change things) are shown to the user for \
approval by the app; if one is declined, do not retry it — explain or choose another way."""

# 2.29.0: with auto-approve on, small models still wrote "shall I go ahead?" and stopped; they are told plainly
AUTO_RULE = """Every action in this work is approved in advance: do not ask the user for permission or confirmation, \
and do not stop to ask whether to go on. Act, then say what you did. Only paying for something, sending one of the \
user's files to a website and sending private material to an online model still ask, and the app does that itself."""
INSTALL_RULE = """If the work needs a program that is not on this computer (a browser, a command-line tool, a Python \
or Node package, an app), do not stop and do not ask the user to install it: install_program checks whether it is there and installs it, \
then carry on. Saying a tool is missing is not a result."""


_PRIVATE_TOOLS = None
PRIVATE_MEMORY_TOOLS = {"search_chats": "chats", "read_chat": "chats", "search_knowledge": "knowledge",
                        "search_memory": "memory"}


def private_tool_names():
    """Tools whose results can contain the user's files (file reads, images, Python output)."""
    global _PRIVATE_TOOLS
    if _PRIVATE_TOOLS is None:
        from .tools import builtin_tools
        _PRIVATE_TOOLS = {t.name for t in builtin_tools() if t.group in ("files", "vision", "python")} | \
            set(PRIVATE_MEMORY_TOOLS)
    return _PRIVATE_TOOLS


_TOOL_NAMES = None
# a tool that stands for its group, when an agent says it needs "python" or "the browser" (report_failure)
GROUP_EXAMPLE = {"python": "run_python", "browser": "browser_open", "web": "web_fetch", "images": "generate_image",
                 "sound": "speak", "video": "make_video", "vision": "look_at_image"}


def builtin_tool_names():
    """The names of every built-in tool (an agent may call one its kit left out: 2.20.0 hands it over)."""
    global _TOOL_NAMES
    if _TOOL_NAMES is None:
        _TOOL_NAMES = {t.name for t in builtin_tools()}
    return _TOOL_NAMES


class TurnStopped(Exception):
    pass


def _norm_args(args):
    return json.dumps(args or {}, sort_keys=True, ensure_ascii=False).lower()


def _terms(text):
    from .tools.web import terms_of
    return set(terms_of(text))


class LoopGuard:
    """Stops agents from going round in circles. Shared by every model call of a turn."""
    UNPRODUCTIVE = ("NO RELEVANT RESULTS", "Error:", "There is no tool called", "The arguments were not valid JSON",
                    "Blocked:")
    # Results that can't change by doing something on this computer: an exact repeat stays blocked even after a
    # change. Everything else (reading or listing files, running code, connector reads) may be repeated once a
    # change succeeded, because the answer can be different now (e.g. read_file after edit_file).
    WORLD_TOOLS = ("web_search", "web_fetch", "download_file")

    def __init__(self, turn):
        lim, h, db = turn.limits, turn.harness, turn.db
        self.max_calls = int(lim.get("max_tool_calls") or h.get("max_tool_calls") or 40)
        self.caps = {"web_search": int(lim.get("max_searches") or h.get("max_searches") or 6),
                     "web_fetch": 14, "download_file": 15, "look_at_video": 6, "delegate": 2}
        self.caps.update({k: int(v) for k, v in (h.get("tool_limits") or {}).items()})
        minutes = float(lim.get("time_limit_minutes") or h.get("time_limit_minutes") or
                        db.setting("turn_time_limit_minutes", 30) or 30)
        if getattr(turn, "spoken", False):                    # 2.64.0: somebody is waiting: a few minutes, then say how it stands
            minutes, self.max_calls = min(minutes, float(db.setting("voice_time_limit_minutes", 5) or 5)), min(self.max_calls, 14)
        self.minutes = minutes
        self.deadline = time.monotonic() + minutes * 60
        self.counts = Counter()
        self.total = 0
        self.done = {}            # call signature -> short result
        self.results = set()      # hashes of results already seen
        self.searches = []        # term sets of earlier searches
        self.streak = 0           # unproductive results in a row
        self.blocked = 0
        self.nudged_at = 0
        self.stop_reason = None
        self.errors = Counter()   # tool + what its error says -> times: two failures must not be the same (2.15.0)
        self.advice = None        # what the model is told with the result of a call that failed the same way twice
        # 2.20.0: an agent of a run fails fast. The app stops it as soon as the answer is plain (recovery.tripwire)
        # instead of a third time, and code that failed gets one fix (the same error twice stops it)
        self.fast = bool(getattr(turn, "fast", False))
        self.tripped = None       # (class, reason, tool, error, wanted) when the app stopped the agent
        self.circle = Circle()    # 2.64.0: calls that succeed and come back in the same order (loops.py)
        self.looping = False      # the stop is about going round, not about time or the number of calls
        self.refused = 0          # paths refused because they were outside the agent's folders

    def check(self, name, args):
        """None if the call may run, else the message returned to the model instead of running it."""
        sig = name + _norm_args(args)
        if sig in self.done:
            return (f"Blocked: you already called {name} with exactly these arguments. Result was: "
                    f"{self.done[sig][:400]}\nUse that result, or do something different.")
        if self.total >= self.max_calls:
            return f"Blocked: this reply has used its {self.max_calls} tool calls. Write your answer now."
        cap = self.caps.get(name)
        if cap is not None and self.counts[name] >= cap:
            return (f"Blocked: {name} was already used {cap} times in this reply (the limit). Work with what you "
                    "have, try another kind of source, or answer now.")
        if name == "web_search":
            terms = _terms((args or {}).get("query", ""))
            for prev in self.searches:
                if terms and prev and len(terms & prev) / len(terms | prev) >= 0.6:
                    return ("Blocked: this search is nearly the same as one you already ran. Searching again with "
                            "similar words gives the same results. Use different words, open a specific source with "
                            "web_fetch, or answer with what you have.")
        return None

    def record(self, name, args, ok, result, blocked=False, changed=False, declined=False, world=False,
               connector=False, wanted=None):
        sig = name + _norm_args(args)
        if blocked:
            self.blocked += 1
            self.streak += 1
            return
        if self.fast and not self.tripped:
            self.trip(name, ok, result, declined, world, connector, wanted)
        if changed:   # a successful change (file written, code run, connector action): earlier reads may be stale
            world = tuple(n + "{" for n in self.WORLD_TOOLS)
            self.done = {s: r for s, r in self.done.items() if s.startswith(world)}
        self.total += 1
        self.counts[name] += 1
        self.done[sig] = result
        going = self.circle.add(name, _norm_args(args), result)
        if going and not self.stop_reason:
            self.stop_reason, self.looping = f"it was going round in circles ({', then '.join(going)}, again and again)", True
        if name == "web_search":
            self.searches.append(_terms((args or {}).get("query", "")))
        if not ok:
            # the same tool failing with the same error: once more is a try, a third time is a loop
            first = (result.strip().splitlines() or [""])[0]
            key = name + "|" + signature(first)
            self.errors[key] += 1
            if self.errors[key] == 2 and not self.tripped:
                self.advice = (f"Note from the app: {name} has now failed twice with the same error. Calling it "
                               "again the same way will fail the same way. Change what causes the error, or use "
                               "another tool or another source; if there is none, say so in your answer.")
            elif self.errors[key] >= 3 and not self.stop_reason:
                self.stop_reason = f"{name} failed three times with the same error ({first[:140]})"
                self.looping = True
        digest = hashlib.sha1(result[:4000].encode("utf-8", "ignore")).hexdigest()
        useless = (not ok) or result.startswith(self.UNPRODUCTIVE) or digest in self.results
        self.results.add(digest)
        self.streak = self.streak + 1 if useless else 0

    def trip(self, name, ok, result, declined, world, connector, wanted):
        """Decide whether this call's failure stops a fast agent now (recovery.tripwire)."""
        from .recovery import CODE_TOOLS, REFUSED_PATH, code_error, tripwire
        code = code_error(result) if ok and name in CODE_TOOLS else None
        if ok and not code:
            return
        first = code or (result.strip().splitlines() or [""])[0]
        key = ("code|" if code else name + "|") + signature(first)
        times = (self.errors[key] + 1) if not code else self.errors.get(key, 0) + 1
        if code:                          # code failures are answers, not tool errors: counted here
            self.errors[key] = times
        if REFUSED_PATH.search(first):
            self.refused += 1
        found = tripwire(name, first, declined=declined, world=world, connector=connector, code=bool(code),
                         times=times, refused=self.refused, wanted=wanted)
        if found:
            self.tripped = {"class": found[0], "reason": found[1], "tool": name, "error": first[:300],
                            "wanted": wanted}
            self.stop_reason = found[1]

    def fresh_start(self):
        """After a way out was found (Turn.unstick): what was done stays known, the counting begins again."""
        self.stop_reason, self.looping, self.tripped = None, False, None
        self.streak = self.blocked = self.nudged_at = 0
        self.errors.clear()
        self.circle = Circle()

    def nudge(self):
        if self.streak >= 3 and self.streak != self.nudged_at:
            self.nudged_at = self.streak
            return ("Note from the app: your last few tool calls did not produce anything new. Do not repeat them. "
                    "Either try a clearly different approach (another source, another tool) or stop using tools "
                    "and answer with what you have, saying what you could not find.")
        return None

    def should_stop(self):
        if self.stop_reason:
            return self.stop_reason
        if time.monotonic() > self.deadline:
            self.stop_reason = f"the time limit of {self.minutes:g} minutes was reached"
        elif self.streak >= 6:
            self.stop_reason, self.looping = "the last six tool calls produced nothing new", True
        elif self.blocked >= 5:
            self.stop_reason, self.looping = "the agent kept repeating calls that were already made", True
        if self.fast and self.stop_reason and not self.tripped and not self.stop_reason.startswith("the time limit"):
            # going round in circles: a write-up by the model would only cost another turn (2.20.0)
            self.tripped = {"class": "approach", "reason": self.stop_reason, "tool": None, "error": "", "wanted": None}
        return self.stop_reason


RESEARCH_PLAN = {"type": "object", "required": ["action", "queries"], "properties": {
    "action": {"enum": ["research", "answer"]},
    "queries": {"type": "array", "maxItems": 5, "items": {"type": "string", "maxLength": 120}},
    "want_files": {"type": "boolean"},
    "known_sources": {"type": "array", "maxItems": 4, "items": {"type": "string", "maxLength": 200}}}}
EXTRACT_SCHEMA = {"type": "object", "required": ["relevant", "facts"], "properties": {
    "relevant": {"type": "boolean"},
    "facts": {"type": "array", "maxItems": 8, "items": {"type": "string", "maxLength": 400}},
    "files": {"type": "array", "maxItems": 4, "items": {"type": "integer"}}}}


WHOLE_RESULT = 8_000_000      # characters of a connector's answer kept for saving (the model reads far less)
TOGETHER_RULE = ("Speed: every reply of yours costs time, so make few of them. Calls that do not depend on each "
                 "other go in ONE reply (three look-ups: three tool calls in the same reply; they run at the same "
                 "time). Do not make a call to plan, to check what tools exist, or to repeat a result: use a tool "
                 "that gives the fact directly (weather for weather), then answer.")
CODE_LOOKUPS = (" For many look-ups (more than about five, or one per row of a table) write one run_python "
                "program: `from kimilm import call, call_many`; call_many([('web_search', {'query': q}) for q in "
                "queries]) runs them together and returns the answers in order.")
SKILL_READERS = ("load_skill", "read_skill_file")
# 2.50.0: a chat's tool list is fitted to what the chat asks for (Turn.fit_groups). These groups are always there;
# the others come when the words of the chat call for them. A model reads its whole tool list before the first
# reply (about 8 tokens a second on a laptop: the Agent harness's full list was over ten minutes of reading), and it
# holds the list in its context for the whole chat.
CORE_GROUPS = ("files", "web", "python", "setup")
CHAT_WORDS = {      # how a person asks in a chat, beside the words of a step's goal (orchestrator.KIT_WORDS)
    "memory": r"forget|recall|last time|we (discussed|talked|agreed)|you (said|told)|i told you|\bnotes?\b|"
              r"decision|decided|knowledge",
    "sound": r"aloud|out loud|pronounce|listen|what is said|\.(wav|mp3|m4a|ogg|flac|opus)\b",
    "video": r"\.(mp4|mov|mkv|webm)\b",
    "vision": r"\.(png|jpe?g|gif|webp|bmp)\b|look at",
    "agents": r"agents?\b|team\b|delegat|in parallel|helpers?\b|sub-?agents?",
    "automation": r"automat|\bwhen(ever)?\b.{0,60}\b(arriv|appear|chang|add|drop|plug|connect|finish|fail|start|below|above|new)|"
                  r"\bwatch (the|this|that|my|for|a)\b|trigger|webhook|every (night|evening|month|monday|tuesday|wednesday|thursday|friday|saturday|sunday)|"
                  r"each (day|week|morning)|daily|weekly|at \d{1,2}(:\d\d)? ?(am|pm)",
    "python": r"\d\s*[-+*/×÷^%]\s*\d|percent|how (many|much)|convert|table of|spreadsheet|\bpdf\b|\bdocx?\b|pptx?\b",
}
# 2.53.0: what a scheduled run is told about routines (with the request, never in the system prompt)
ROUTINE_HINT = ("This is a scheduled task: this same request runs {when}. Your working folder is the task's own, "
                "the same at every run: a file you keep there is there next time. If a run is the same steps every "
                "time and needs no reading or judging by you (look something up, compute, add to a "
                "file), do this whole run as ONE Python program in one step: run_python with routine=true. The "
                "program does everything, look-ups included (`from kimilm import call`; "
                "call('weather', places=['Nairobi'], as_json=True) returns a list with one dict of numbers per "
                "place, already parsed), adds to its files "
                "without erasing what earlier runs wrote, and prints a short report. When it succeeds it is kept, "
                "and later runs execute it without you, in seconds. If every run needs your own reading and "
                "judgement, work as usual and leave routine out.")
TRIGGER_HINT = ("What started this run is in the file event.json in your working folder: {\"events\": [{\"summary\", and "
                "the event's own fields}]}, one or several. It is different at every run: a program that does the run reads "
                "it from there and never has it written into its code. Save results in your working folder, not where the "
                "task watches: what is written there starts it again.")
ROUTINE_FAILED = ("This task keeps a program for its runs (a routine), and in this run it failed:\n{result}\n\nThe "
                  "program:\n```python\n{code}\n```\nFind the cause. Then either run the corrected program with "
                  "run_python and routine=true (it replaces the one kept), or, if a program cannot do this task, "
                  "do this run yourself.")
PLAN_SYSTEM = ("You plan work that you will then carry out yourself in this chat, one step at a time. For the steps "
               "you will have these tools: {names}. One tool call can cover several things of the same kind (weather "
               "takes several places), and several calls can go in one reply.")
LAST_STEP = ("It is the last step. When it is done, reply with the final answer to my whole request: the results of "
             "every step (the facts and numbers themselves), files created, and anything left open.")
# look-ups: they change nothing and keep nothing between calls, so several may run at once and code may call them
LOOKUPS = ("web_search", "web_fetch", "weather", "read_file", "list_files", "search_files")
CONTINUE_RULE = ("(From the app) Your reply was cut off at its length limit. Continue exactly where it stopped, with "
                 "the next words: repeat nothing, do not start over, and do not comment on being cut off.")
ASK_RESULT = ("(From the app) You stopped without writing your result. Write it now, from what you have found and "
              "done so far: the result itself (facts, numbers, file paths), and what is still missing. Use a tool "
              "only if something is not finished.")
SAVE_RULE = ("Tool results: any tool call can take one more argument, save_to (a file path): the app then writes the "
             "tool's whole result to that file and gives you only its start. Use it to keep what a tool returns "
             "(a service's answer, a page, a listing) instead of typing it again with write_file. A result too long "
             "to read whole is kept in a file whose path is given with it: read that file in parts or process it "
             "with run_python; do not call the tool again for the same thing.")


def describe_settings(app, harness, model_id, limits, auto=False, route_reason="", server=None, run_fit=None,
                      ctx=None):
    """2.26.0: what a chat runs with, and who set each value: you (the chat's limits), the harness, the app's
    settings, or KimiLM sizing it for the chat. Shown in the chat's pickers, before and after a reply."""
    lim, h, db = limits or {}, harness or {}, app.db

    def pick(key, default, setting=None):
        if lim.get(key) not in (None, ""):
            return lim[key], "you"
        if h.get(key) not in (None, ""):
            return h[key], "harness"
        if setting and db.setting(setting) not in (None, ""):
            return db.setting(setting), "settings"
        return default, "default"
    local = bool(model_id) and model_id != "auto" and not is_cloud(model_id)
    out = {"model": model_id, "auto": bool(auto), "route_reason": route_reason or "", "harness": h.get("name"),
           "harness_id": h.get("id"), "local": local}
    row = app.models.get_any(model_id) if model_id and model_id != "auto" else None
    out["model_name"] = (row or {}).get("name") or model_id
    for key, default, setting in (("max_steps", 10, None), ("max_reply_tokens", 2048, "max_reply_tokens"),
                                  ("time_limit_minutes", 30, "turn_time_limit_minutes"),
                                  ("max_tool_calls", 40, None), ("max_searches", 6, None)):
        out[key], out[key + "_by"] = pick(key, default, setting)
    out["temperature"], out["temperature_by"] = pick("temperature", 0.4)
    plan = (getattr(server, "plan", None) or {}) if server is not None else {}
    if not plan and local:                     # nothing running yet: as it is loaded now, else its own setting
        loaded = app.runtime.servers.get(model_id)
        plan = loaded.plan if loaded is not None and loaded.alive else {}
    if ctx and plan:                           # 2.55.0: what this chat booked of the model's shared context
        plan = {**plan, "ctx": int(ctx)}
    elif plan.get("pooled") and lim.get("ctx"):   # not running: its own limit, which the loaded pool serves
        plan = {**plan, "ctx": min(int(lim["ctx"]), int(plan.get("ctx") or 0) * int(plan.get("parallel") or 1))}
    ceiling = app.runtime.ceiling(model_id) if local else 0
    if lim.get("ctx"):
        out["ctx"], out["ctx_by"] = int(plan.get("ctx") or lim["ctx"]), "you"
    elif plan.get("ctx"):
        out["ctx"] = int(plan["ctx"])
        out["ctx_by"] = "run" if run_fit is not None else "sized" if out["ctx"] != ceiling else "model"
    elif local:
        out["ctx"], out["ctx_by"] = ceiling, "model"
    out["ctx_max"] = (app.runtime.trained_ctx(model_id) or None) if local else None
    system = set(app.connectors.system_ids()) if h.get("mode") != "chat" and h.get("connectors", True) else set()
    out["system_connectors"] = [c.get("name") or c["id"] for c in app.connectors.all() if c["id"] in system]
    return out


TALK = re.compile(r"^\s*(hi|hello|hey|thanks|thank you|good (morning|afternoon|evening|night)|ok(ay)?|great|bye|"
                  r"how are you|who are you|what can you do)\b[^\n]{0,40}$", re.I)


def just_talk(text):
    """A greeting or a thank-you: the Planner, which every new chat starts with (2.56.0), answers it without a plan."""
    return bool(TALK.match(text or ""))


def _stem(word):
    word = word.lower()
    for end in ("ings", "ing", "es", "s"):
        if len(word) > len(end) + 3 and word.endswith(end):
            return word[:-len(end)]
    return word


def rank_tools(tools, query):
    """2.28.0: connector tools for a search, best first. Words match their stems ("settings" finds "setting"),
    and a word in the tool's name counts more than one in its description. A query that matches nothing gives
    nothing; an empty query gives every tool in order."""
    words = [_stem(w) for w in re.findall(r"[a-zA-Z0-9]+", query or "") if len(w) > 1]
    if not words:
        return list(tools)
    scored = []
    for i, t in enumerate(tools):
        name = t.name.lower().rsplit("__", 1)[-1].replace("_", " ")
        text = (t.description or "").lower()
        score = sum(3 if w in name else 1 if w in text else 0 for w in words)
        if score:
            scored.append((-score, i, t))
    return [t for _s, _i, t in sorted(scored, key=lambda x: (x[0], x[1]))]


def resolve_tool(tools, name):
    """A connector tool named without its prefix ("setting_set" for "mcp__kimios_kimios__setting_set"), when
    exactly one tool has that name."""
    short = str(name or "").strip().lower().rsplit("__", 1)[-1]
    hits = [t for t in tools if t.name.lower().rsplit("__", 1)[-1] == short] if short else []
    return hits[0] if len(hits) == 1 else None


class Turn:
    voice = None                                  # 2.61.0: set when the message was spoken (live.py)
    kit = None                                    # 2.63.0: a spoken turn: every tool there is (spoken_tools)
    def __init__(self, app, chat_id, job):
        self.app, self.db = app, app.db
        self.job = job
        self.chat = self.db.get("chats", chat_id)
        self.project = self.db.get("projects", self.chat["project_id"]) if self.chat.get("project_id") else None
        hid = self.chat.get("harness") or (self.project or {}).get("default_harness") or app.harnesses.default_id()
        self.harness = app.harnesses.get(hid) or app.harnesses.get("agent")
        if (job.get("payload") or {}).get("team") and self.harness.get("mode") != "team":
            # the user put a team together in the composer: the team lead runs this turn
            self.harness = app.harnesses.get("team-lead") or {**self.harness, "mode": "team", "name": "Team"}
        # 2.69.0: a chat that goes on in an app (Apps.work_here): the app helper does it, unless the chat's own agent has tools
        if app.db.setting(f"chat_app:{chat_id}", None) and ((job.get("payload") or {}).get("harness") == "app-helper" or self.harness.get("mode", "agent") != "agent"):
            self.harness = app.harnesses.get("app-helper") or self.harness
        self.model_id = self.chat.get("model") or (self.project or {}).get("default_model") or app.models.default_model()
        self.auto = self.model_id in (None, "", "auto")   # the router picks the model per request
        self.route_reason = ""
        self.route_role = None
        self.private = set()         # private material in this turn's messages (memory, attachments, files)
        self.cloud_ok = set()        # … that the user let an online model see in this turn
        self._last_native = None     # provider state of the last online reply (signatures, reasoning)
        self.limits = dict(self.chat.get("settings") or {})
        self.message_id = new_id("msg_")
        self.steps = []
        self.reasoning = []
        self.text = []
        self.stats = {"model_calls": 0, "prompt_tokens": 0, "output_tokens": 0, "seconds": 0, "cached_tokens": 0}
        self.tool_map = {}
        self.workspace = app.workspace(chat_id)       # a scheduled task's runs share the task's folder (2.53.0)
        team = app.team_of_chat.get(chat_id)
        if team:      # agents of one run share the run's folder, so their prompts start the same (and are cached)
            self.workspace = team[0].dir
        self.run_fit = app.run_fit.get(chat_id)   # how a planned run loads its models (None: as set in Models)
        self.unload_after = set()                 # models to unload when this turn ends
        # 2.29.0: auto-approve is read at every approval, not once: switching it on in the chat (or in the lead's
        # chat of a team, or for unattended work in Settings) lets a waiting agent go on at once
        self._auto_payload = bool(job.get("payload", {}).get("auto_approve"))
        self.parent_chat = self.db.get("chats", self.chat["parent_chat_id"]) if self.chat.get("parent_chat_id") else None
        # What this turn may do without asking (2.9.0): {"allow": [tool groups]} set when a scheduled or
        # long-running task was set up. Anything outside it still asks (and notifies), so an unattended run
        # never does more than was agreed.
        self.policy = job.get("payload", {}).get("policy") or self.db.setting(f"chat_policy:{chat_id}", None)
        self.allowed_always = set(self.db.setting(f"chat_allow:{chat_id}", []) or [])
        self.ctx = None
        self.server = None
        self._lease = None
        self.fast = bool(team)                    # an agent of a run fails fast (2.20.0): see flag_failure
        self.flagged = None                       # the register entry this agent wrote, once it could not finish
        self.voice = (job.get("payload") or {}).get("voice")      # 2.61.0: spoken (live.py): {"heard": what of an interrupted answer}
        self.guard = LoopGuard(self)
        self.ctx_need = 0                         # context this turn found it needs (it ran out once): 2.26.0
        self.kit = None                           # 2.63.0: every tool there is, for a spoken turn: the model sees `act` (spoken_tools)
        self.looked_at = set()                    # files read only because a spoken turn may look at the whole computer
        self._room = None                         # tokens of the model's shared context this turn booked (2.55.0)

    # ------------------------------------------------------------------ approving on its own (2.29.0)
    @property
    def unattended(self):
        """Work nobody is watching: a scheduled run, a long-running task, or an agent of one."""
        def of(chat):
            return bool(chat) and (chat.get("origin") == "schedule" or chat.get("harness") == "long-task")
        payload = self.job.get("payload") or {}
        return (self.job.get("kind") == "schedule" or bool(payload.get("mission")) or of(self.chat)
                or of(self.parent_chat))

    @property
    def auto_approve(self):
        if self._auto_payload:
            return True
        s = self.db.setting
        if not s("local_checks", True):     # 2.56.0: the user switched the questions off for this computer
            return True
        if s(f"chat_auto_approve:{self.chat['id']}", False):
            return True
        if self.parent_chat and s(f"chat_auto_approve:{self.parent_chat['id']}", False):
            return True                     # the lead's chat was switched to approve: so are its agents
        return bool(self.unattended and s("unattended_auto_approve", True) and not self.asks)

    @property
    def asks(self):
        """2.57.0: this chat, or one that leads it, was started by another program (`chat_asks`): the user's word that
        their own unattended tasks approve themselves does not cover it."""
        chat, seen = self.chat, 0
        while chat and seen < 8:
            if self.db.setting(f"chat_asks:{chat['id']}", False):
                return True
            lead = chat.get("parent_chat_id")
            known = getattr(self, "parent_chat", None) if chat is self.chat else None      # read once, at the start
            chat, seen = (known or self.db.get("chats", lead)) if lead else None, seen + 1
        return False

    @auto_approve.setter
    def auto_approve(self, value):
        self._auto_payload = bool(value)

    # ------------------------------------------------------------------ settings
    @property
    def max_reply(self):
        if self.kit is not None and not self.limits.get("max_reply_tokens"):
            return 900                                    # it is read aloud; long material goes into a file (write_file needs the room)
        return int(self.limits.get("max_reply_tokens") or self.harness.get("max_reply_tokens") or
                   self.db.setting("max_reply_tokens", 2048))

    @property
    def temperature(self):
        t = self.limits.get("temperature")
        return float(t if t not in (None, "") else self.harness.get("temperature", 0.4))

    @property
    def vision(self):
        return bool(self.server and self.server.plan.get("mmproj"))

    # ------------------------------------------------------------------ model lease (released while waiting on others)
    async def hold_model(self):
        if self._lease is None:
            overrides = None
            if self.run_fit is not None and not is_cloud(self.model_id):
                overrides = self.run_fit.overrides(self.app.runtime, self.model_id)
            elif not is_cloud(self.model_id) and self.model_id:
                overrides = self.chat_overrides()
            # owner (2.55.0): on a model whose replies share one pool, a chat comes back to its own reply slot
            self._lease = self.app.runtime.lease(self.model_id, on_wait=self.status, overrides=overrides,
                                                 owner=self.chat["id"])
            waited = time.monotonic()
            try:
                self.server = await self._lease.__aenter__()
            except RuntimeError_ as exc:
                self._lease = None
                if is_cloud(self.model_id) and self.auto:
                    return await self.switch_to_local(str(exc).split(". ")[0].lower())
                if is_cloud(self.model_id):
                    raise TurnStopped(str(exc))
                raise
            # 2.50.0: where the time of a reply goes (shown under it): getting the model, reading the instructions
            # for the first time, reading, writing, tools
            self.spent("model", time.monotonic() - waited)
            limit_for = getattr(self.app.runtime, "limit_for", None)
            self._room = limit_for(self.server) if limit_for else None
            self._prep_seen = float(getattr(self.server, "prep_seconds", 0) or 0)
            self._prep_tokens_seen = int(getattr(self.server, "prep_tokens", 0) or 0)
            plan = getattr(self.server, "plan", None)
            if isinstance(plan, dict) and plan.get("compute"):          # where it ran: said with the speed
                self.stats["ran_on"] = ("GPU" if plan["compute"] == "gpu" else "CPU") + (
                    f", {plan['threads']} threads" if plan.get("threads") else "")
            if self.ctx is not None:
                self.ctx.model_id = self.model_id
            self.record_effective()

    def chat_overrides(self):
        """2.26.0: how a chat's model is loaded when no planned run sizes it. The context set in the chat's limits
        wins; otherwise the context is sized for this chat (its history, the tools, its steps and the reply), larger
        than the model's own setting when it needs it and memory allows. None: the model as set in Models."""
        rt = self.app.runtime
        asked = int(self.limits.get("ctx") or 0)
        if asked:
            trained = rt.trained_ctx(self.model_id) or asked
            return {"ctx": max(2048, min(asked, trained)), "parallel": 1}
        need = self.rough_need()
        if self.harness.get("mode", "agent") not in ("chat", "roundtable"):
            steps = int(self.limits.get("max_steps") or self.harness.get("max_steps") or 10)
            need += min(steps * 900, 6000)
        need = max(need, self.ctx_need)
        kept = rt.keep(self.model_id, need)
        if kept:
            return kept
        if self.ctx_need or self.db.setting("fit_context", True):
            return rt.size_for(self.model_id, need)
        return None

    def ctx_tokens(self, default=8192):
        """The context this turn's replies may fill. On a model whose replies share one pool (2.55.0) that is
        what this turn's lease booked, not what the model was loaded with."""
        if self.server is None:
            return default
        return int(self._room or (getattr(self.server, "plan", None) or {}).get("ctx") or default)

    def effective(self):
        return describe_settings(self.app, self.harness, self.model_id, self.limits, auto=self.auto,
                                 route_reason=self.route_reason, server=self.server, run_fit=self.run_fit,
                                 ctx=self._room)

    def record_effective(self):
        try:
            eff = self.effective()
        except Exception as exc:                 # never fails a reply
            self.app.log(f"effective settings: {type(exc).__name__}: {exc}")
            return
        self.db.set_setting(f"chat_effective:{self.chat['id']}", eff)
        self.emit("effective", effective=eff)

    async def drop_model(self):
        lease, self._lease = self._lease, None
        self.server = None
        self._room = None
        if lease is not None:
            await lease.__aexit__(None, None, None)

    # ------------------------------------------------------------------ online models (2.3.0)
    def _needs_vision(self):
        row = self.db.one("SELECT meta_json FROM messages WHERE chat_id=? AND role='user' ORDER BY created DESC, "
                          "rowid DESC LIMIT 1", (self.chat["id"],))
        return any(media.kind_of(a.get("path", "")) for a in ((row or {}).get("meta") or {}).get("attachments", []))

    def resolve_auto(self):
        """Auto: the router picks the model for this request (a strategist for hard work, a local worker else)."""
        mid, reason, _role = self.app.router.auto(self.chat, self.project, self.harness, self.last_user_text(),
                                                  self._needs_vision())
        if mid:
            self.model_id, self.route_reason, self.route_role = mid, reason, _role
        else:
            self.model_id = None

    def local_model_id(self):
        """A model on this computer (pipelines and learning run locally)."""
        if self.model_id and self.model_id != "auto" and not is_cloud(self.model_id):
            return self.model_id
        mid, _ = self.app.router.pick("worker", chat=self.chat, project=self.project, prefer_local=True)
        return mid if mid and not is_cloud(mid) else None

    PRIVATE_LABELS = {"memory": "your memory notes", "attachments": "the files you attached",
                      "files": "what it read from files and folders on this computer",
                      "knowledge": "passages from the project's knowledge files",
                      "notes": "the project's notes", "chats": "text from your earlier chats"}

    async def before_model_call(self, messages):
        """Before anything goes to an online model: the monthly budget (Auto falls back to local models) and the
        privacy check (asks before your memory, attachments or file contents are sent, unless allowed)."""
        if not is_cloud(self.model_id):
            return
        if self.app.providers.on_this_computer(self.model_id):
            return                              # 2.47.0: an engine on this computer: nothing leaves it, nothing is paid
        if self.auto and self.app.providers.over_budget():
            return await self.switch_to_local("this month's online budget is used up")
        need = set(self.private)
        for m in messages:
            c = m.get("content")
            if m.get("role") == "user" and (
                    (isinstance(c, list) and any(p.get("type") == "image_url" for p in c)) or
                    (isinstance(c, str) and "[Attached " in c)):
                need.add("attachments")
        need -= self.cloud_ok
        if not need or self.db.setting("cloud_privacy", "ask") == "auto":
            return
        row = self.app.models.get_any(self.model_id) or {}
        tool = Tool("send_to_online_model", "", {}, None, "online", changes=True, label="Send to an online model")
        what = ", ".join(self.PRIVATE_LABELS[c] for c in sorted(need))
        description = (f"Send this to {row.get('name') or self.model_id} (online, {row.get('provider_name') or ''})? "
                       f"It would see {what}. 'Always in this chat' stops asking here; 'Keep it on this computer' "
                       "continues with a local model instead.")
        if await self.approve(tool, {"model": row.get("name"), "would_see": sorted(need)}, description,
                              ignore_auto=True):
            self.cloud_ok |= need
            return
        await self.switch_to_local("you chose to keep it on this computer")

    async def switch_to_local(self, reason):
        mid, name = self.app.router.pick("vision" if self.vision else "worker", chat=self.chat, project=self.project,
                                         prefer_local=True)
        if not mid or is_cloud(mid):
            raise TurnStopped(f"Not sent to the online model ({reason}), and there is no model on this computer to "
                              "use instead. Download one in Models.")
        await self.drop_model()
        self.model_id = mid
        self.note(f"Continuing with {name} because {reason}.")
        await self.hold_model()

    # ------------------------------------------------------------------ events
    def emit(self, type_, **data):
        self.app.bus.publish("chat", chat_id=self.chat["id"], job_id=self.job["id"], type=type_,
                             message_id=self.message_id, **data)

    def status(self, text):
        self.emit("status", text=text)
        self.app.jobs.progress(self.job["id"], text)
        self.app.jobs.trail(self.job["id"], text)          # the task's trail: what it did, with times (Activity)

    def note(self, text):
        self.steps.append({"type": "note", "text": text})
        self.emit("note", text=text)

    # ------------------------------------------------------------------ approvals
    async def approve(self, tool, args, description, ignore_auto=False):
        # 2.30.0: a tool that can move, heat, cool or switch something (KimiOS physicalHint) asks a person every
        # time for a real device, whatever the approval settings; a simulated one (sim-…) is like any other change
        physical = bool(getattr(tool, "physical", False)) and \
            not str((args or {}).get("device") or "").startswith("sim-")
        if physical:
            ignore_auto = True
        elif not tool.changes:
            return True
        if (self.auto_approve and not ignore_auto) or (tool.name in self.allowed_always and not physical):
            return True
        group = "browser" if tool.group == "browsing" else tool.group      # a specialist's browser tools too
        if self.policy and not ignore_auto and group in (self.policy.get("allow") or []):
            return True
        approval_id = new_id("ap_")
        fut = asyncio.get_running_loop().create_future()
        self.app.approvals[approval_id] = {"future": fut, "chat_id": self.chat["id"], "job_id": self.job["id"],
                                           "tool": tool.name, "label": tool.label or tool.name, "description": description,
                                           "parent_chat_id": self.chat.get("parent_chat_id"),
                                           "agent": self.chat.get("agent_name"), "always_asks": bool(ignore_auto), "physical": physical}
        self.emit("approval", approval_id=approval_id, tool=tool.name, label=tool.label or tool.name,
                  description=description, arguments=_preview(args))
        if self.chat.get("parent_chat_id"):  # agents in a team ask in the lead's chat too
            self.app.bus.publish("chat", chat_id=self.chat["parent_chat_id"], type="agent_approval",
                                 approval_id=approval_id, agent=self.chat.get("agent_name") or "Agent",
                                 agent_chat_id=self.chat["id"], tool=tool.name, label=tool.label or tool.name,
                                 description=description, arguments=_preview(args))
        self.app.jobs.set_status(self.job["id"], "waiting")
        self.app.bus.publish("notify", title="Approval needed", level="action", approval_id=approval_id,
                             body=f"{self.chat.get('title') or 'A chat'}: {tool.label or tool.name}",
                             detail=str(description or "")[:300],
                             chat_id=self.chat.get("parent_chat_id") or self.chat["id"])
        timeout = float(self.db.setting("approval_timeout_minutes", 360)) * 60
        ends = time.monotonic() + timeout
        try:
            while True:
                # 2.29.0: auto-approve switched on while this waits (here, in the lead's chat or in Settings)
                # answers it at once
                if not ignore_auto and self.auto_approve:
                    decision = {"allow": True, "auto": True}
                    break
                left = ends - time.monotonic()
                if left <= 0:
                    decision = {"allow": False, "reason": "timed out"}
                    break
                try:
                    decision = await asyncio.wait_for(asyncio.shield(fut), min(2.0, left))
                    break
                except asyncio.TimeoutError:
                    continue
        finally:
            self.app.approvals.pop(approval_id, None)
            self.app.jobs.set_status(self.job["id"], "running")
        self.emit("approval_done", approval_id=approval_id, allow=bool(decision.get("allow")))
        if self.chat.get("parent_chat_id"):
            self.app.bus.publish("chat", chat_id=self.chat["parent_chat_id"], type="agent_approval_done",
                                 approval_id=approval_id)
        if decision.get("allow") and decision.get("always"):
            self.allowed_always.add(tool.name)
            self.db.set_setting(f"chat_allow:{self.chat['id']}", sorted(self.allowed_always))
        return bool(decision.get("allow"))

    # ------------------------------------------------------------------ prompt building
    def folders(self):
        folders = list((self.project or {}).get("folders") or []) + list(self.chat.get("folders") or [])
        return [f for f in dict.fromkeys(folders) if Path(f).exists()]

    def tool_groups(self):
        groups = self.harness.get("tools")
        everything = [g for g in GROUPS if g not in ON_REQUEST]    # "all tools" does not mean a specialist's kit
        if groups is None:
            groups = everything if self.harness.get("mode", "agent") != "chat" else []
        if "*" in groups:
            groups = everything + [g for g in groups if g in ON_REQUEST]
        groups = set(groups)
        if self.limits.get("tools"):
            groups &= set(self.limits["tools"])
        if not self.db.setting("allow_python", True):
            groups.discard("python")
        if not self.vision:
            groups.discard("vision")
        if not self.app.images.available():   # no image model is set up: the picture tools would only fail
            groups.discard("images")
        if not self.app.sound.available():
            groups.discard("sound")
        # the video tools are always there: a video from pictures, narration and music needs no video model
        if self.chat.get("parent_chat_id"):   # agents in a team do not start their own teams
            groups.discard("agents")
        if self.voice is not None and self.harness.get("mode", "agent") in ("agent", "planner"):      # 2.61.0: spoken: what the windows do, by tools
            groups.add("control")
        groups = self.fit_groups(groups)
        if self.db.setting("install_programs", True):     # 2.29.0: every agent can install what it lacks
            groups |= set(ALWAYS)
        else:
            groups -= set(ALWAYS)
        return groups

    def left_out_count(self):
        """How many tools the fitting left out (the same tools build_tools would have listed)."""
        left = set(getattr(self, "left_out", None) or [])
        if not left:
            return 0
        extra = [t for t in builtin_tools() if t.group in left]
        if "sound" in left:
            hidden = self.app.sound.hidden_tools()
            extra = [t for t in extra if t.name not in hidden]
        if "video" in left and not self.app.video.can()["clip"]:
            extra = [t for t in extra if t.name != "generate_video_clip"]
        if getattr(self, "skills_added", False):
            extra = [t for t in extra if t.name not in SKILL_READERS]       # these two are in the list already
        return len(extra) + ("agents" in left)

    def asked_text(self):
        """What the user wrote in this chat (every message, so a tool that was needed once stays), and whether
        anything to look at was attached."""
        rows = self.db.all("SELECT * FROM messages WHERE chat_id=? AND role='user' ORDER BY created, rowid",
                           (self.chat["id"],))
        seen = any(media.kind_of(a.get("path", "")) for r in rows for a in ((r.get("meta") or {}).get("attachments") or []))
        return "\n".join(str(r.get("content") or "") for r in rows), seen

    def fit_groups(self, groups):
        """The tool groups this chat needs (2.50.0, setting `fit_tools`): the core (CORE_GROUPS) and every other
        group of the harness that the words of the chat call for. What is left out is named with the request
        (request_context), so the model can say what it lacks and the user can ask for it by name.

        Only for a chat a person talks to, on a local model: a step of a run has the kit its planner chose
        (limits.tools), an online model reads a long list in a second, work nobody watches has nobody to ask for
        a missing tool, and a harness can opt out (`fit_tools`: false)."""
        self.left_out = []
        if not self.db.setting("fit_tools", True) or self.harness.get("fit_tools") is False \
                or not self.model_id or self.model_id == "auto" or is_cloud(self.model_id) or self.unattended \
                or self.chat.get("parent_chat_id") or self.limits.get("tools") \
                or self.harness.get("mode", "agent") not in ("agent", "planner") \
                or self.app.team_of_chat.get(self.chat["id"]):
            return groups
        text, seen = self.asked_text()
        text = text + "\n" + str((self.job.get("payload") or {}).get("text") or "")
        keep = set()
        for g in groups:
            words = "|".join(w for w in (KIT_WORDS.get(g), CHAT_WORDS.get(g), re.escape(g)) if w)
            # 2.61.0: a spoken turn has the core only when its words call for it too: a person who talks waits for
            # every token of the tool list to be read
            if g == "control" or (g in CORE_GROUPS and self.voice is None) or re.search(words, text, re.I) or (g == "vision" and seen) \
                    or (g == "memory" and self.chat.get("project_id")):      # a project's notes and files
                keep.add(g)
        self.left_out = sorted(g for g in groups if g not in keep and g not in ALWAYS)
        return keep

    # ------------------------------------------------------------------ talking (2.63.0)
    @property
    def spoken(self):
        """A spoken turn on a local model works with one small tool, `act`, and reaches everything through it."""
        return self.voice is not None and not is_cloud(self.model_id) and self.harness.get("mode", "agent") in ("agent", "planner", "chat") \
            and self.harness.get("type") != "pipeline" and self.db.setting("voice_kit", True) and not self.chat.get("parent_chat_id")

    def every_tool(self):
        """Every built-in tool that can work on this computer now."""
        groups = {g for g in GROUPS}
        if not self.db.setting("allow_python", True):
            groups.discard("python")
        if not self.db.setting("install_programs", True):
            groups -= set(ALWAYS)
        if not self.vision:
            groups.discard("vision")
        if not self.app.images.available():
            groups.discard("images")
        hidden = self.app.sound.hidden_tools()
        clip = self.app.video.can()["clip"]
        return [t for t in builtin_tools() if t.group in groups and t.name not in hidden and (clip or t.name != "generate_video_clip")]

    async def spoken_tools(self):
        """What a spoken turn can do: everything. All the tools (KimiLM's, the operating system's, every connected
        service's) are in tool_map; the model is given one, `act`, whose text never changes, so that its instructions
        are read once and restored from a snapshot afterwards. The few tools that fit the words are named with the
        request (request_context). That is some 300 tokens to read where the full list was several thousand."""
        from .tools.computer import MINE
        tools = self.every_tool()
        connectors = self.app.connectors
        ids = [c["id"] for c in connectors.all() if c.get("enabled", True)]

        async def listed(cid):
            try:
                return cid, await asyncio.wait_for(connectors.list_tools(cid), 12)
            except Exception as exc:                      # noqa: BLE001 — a service that is away must not hold up an answer
                self.app.log(f"voice: {cid}: {type(exc).__name__}: {exc}")
                return cid, []
        for cid, rows in await asyncio.gather(*(listed(c) for c in ids)):
            conf = connectors.get(cid, reveal=False)
            if conf:
                tools += [self._connector_tool(cid, conf, t, connectors.approval_mode(conf)) for t in rows]
        if any(t.source.startswith("connector:") and re.search(r"(?:create|add|insert|schedule)\w*[_-]?(?:calendar|event|meeting)|(?:calendar|event)s?[_-](?:create|add|insert)", t.name, re.I) for t in tools):
            tools = [t for t in tools if t.name not in MINE]          # the user's own calendar goes before KimiLM's
        self.kit = tools
        self.tool_map = {t.name: t for t in tools}
        self.services, self.skills_added = None, False
        return [Tool("act", "Use a tool on this computer. The request lists tools that fit it; find_tool finds others.",
                     {"type": "object", "properties": {"tool": {"type": "string"}, "arguments": {"type": "object"}}, "required": ["tool", "arguments"]},
                     None, "control", label="Act")]

    def kit_lines(self, text):
        """The tools that fit the words, one line each, and the skills. How many follows how fast the model reads."""
        from .spoken import shortlist, signature
        reads, _ = self.app.forecaster.speeds(self.model_id)
        most = 4 if reads < 25 else 6 if reads < 120 else 10
        lines = [signature(t)[:330] for t in shortlist(self.kit, text, most)]
        want = {_stem(w) for w in re.findall(r"[a-z]{4,}", text.lower())}
        skills = sorted(((len(want & {_stem(w) for w in re.findall(r"[a-z]{4,}", f"{s['name']} {s['description']}".lower())}), s["name"]) for s in self.app.skills.enabled()), reverse=True)
        fit = [n for k, n in skills[:2] if k >= 2 or (k and "skill" in text.lower())]
        return "\n".join(lines) + (f"\nSkills that may fit (act with load_skill first): {', '.join(fit)}" if fit else "")

    def unwrap(self, call):
        """`act` → the tool it names. Returns (call, None), or (call, text) when there is nothing to run."""
        from .spoken import shortlist, signature
        a = call.get("arguments") if isinstance(call.get("arguments"), dict) else {}
        name = str(a.get("tool") or a.get("name") or "").strip()
        inner = a.get("arguments", a.get("args"))
        if isinstance(inner, str):
            try:
                inner = json.loads(inner)
            except ValueError:
                inner = None
        if not isinstance(inner, dict):
            inner = {k: v for k, v in a.items() if k not in ("tool", "name", "arguments", "args")}
        if "(" in name:                                    # it copied the line of the list
            name = name.split("(")[0].strip("- ")
        if name in ("find_tool", "find_tools", "act", ""):
            rows = shortlist(self.kit, " ".join(str(v) for v in inner.values()) or name, 8)
            return call, "Tools:\n" + "\n".join(signature(t)[:330] for t in rows)
        if name not in self.tool_map:
            hit = resolve_tool(self.kit, name)
            if not hit:
                rows = shortlist(self.kit, name.replace("_", " "), 5)
                return call, f"There is no tool {name!r}. These are close:\n" + "\n".join(signature(t)[:330] for t in rows)
            name = hit.name
        return {**call, "name": name, "arguments": inner}, None

    async def run_spoken(self):
        """A request that needed no model to understand (spoken.understand): the tool runs and its result is said.
        True: that was all. False: a model is to answer with what the tool found (run_loop makes the call then)."""
        from .spoken import tell
        do = (self.voice or {}).get("do")
        if not do or do.get("answer"):
            return False
        self.new_ctx()
        self.tool_map = {t.name: t for t in self.every_tool()}
        self.route_reason, self.model_id, self.auto = None, None, False
        if do["tool"] not in self.tool_map:               # a service's or the system's own tool, remembered (spoken.Moves)
            await self.spoken_tools()
            self.kit = None
        if do["tool"] not in self.tool_map:
            text = {"generate_image": "There is no picture model yet. Open Images, and I can get one for you.",
                    "generate_music": "There is no music model yet. Open Audio, and choose one under Voices and models."}.get(do["tool"], "I can't do that on this computer yet.")
        else:
            result = await self.run_tool({"id": "said", "name": do["tool"], "arguments": dict(do["args"])})
            step = self.steps[-1]
            text = "Okay, I won't." if step.get("declined") and "declined" in str(result).lower() else tell(do["tool"], do["args"], result, step.get("ok", True))
        self.text = [text]
        self.stats["instant"] = True
        self.emit("token", text=text)
        return True

    def learn_move(self):
        """Remember how this spoken request was done, when one tool call did it: the next time needs no thinking."""
        used = [s for s in self.steps if s.get("type") == "tool" and s.get("name") in self.tool_map]
        if self.kit is None or len(used) != 1 or not used[0].get("ok") or self.stats.get("instant") or (self.voice or {}).get("do"):
            return
        tool = self.tool_map[used[0]["name"]]
        system = tool.source.startswith("connector:") and tool.source.split(":", 1)[1] in self.app.connectors.system_ids()
        if tool.changes and not (system or tool.group in ("control", "devices")):
            return                                        # a mail is not sent again because the same words were said
        if tool.destructive or tool.physical or tool.name in ("start_agent", "start_long_task", "build_app", "run_command", "run_python", "write_file", "calendar_add", "create_schedule", "create_trigger_task", "use_model"):
            return
        self.app.live.moves.keep(self.last_user_text(), tool.name, used[0].get("arguments") or {}, used[0].get("result"))

    async def build_tools(self):
        if self.spoken:
            return await self.spoken_tools()
        await self.app.apps.ready(self.chat["id"], self.status)     # 2.69.0: the app this chat works in is opened again
        if self.harness.get("mode") == "chat":
            return []
        groups = self.tool_groups()
        if self.voice is not None and not groups & {"python", "files"}:
            groups = groups - set(ALWAYS)
        tools = [t for t in builtin_tools() if t.group in groups]
        if self.voice is not None:                # spoken: KimiLM's own controls first, they are in every such list
            tools.sort(key=lambda t: t.group != "control")
        elif getattr(self, "left_out", None):       # a fitted list: the core first, so that fitted lists start the same
            tools.sort(key=lambda t: t.group not in CORE_GROUPS)
        # 2.47.0: an agent can call a skill at any time. Reading a skill changes nothing, so the two tools that
        # load one come with every agent that has tools at all, whatever its harness's groups or the kit its step
        # was given (saving skills stays with the "skills" group). The prompt then lists the skills by name.
        self.skills_added = False
        if tools and "skills" not in groups and self.voice is None and self.db.setting("skills_any_time", True) and self.app.skills.enabled():
            tools += [t for t in builtin_tools() if t.name in SKILL_READERS]
            self.skills_added = True
        if "sound" in groups:                      # only the sound tools that have a model to work with
            hidden = self.app.sound.hidden_tools()
            tools = [t for t in tools if t.name not in hidden]
        if "video" in groups and not self.app.video.can()["clip"]:      # no video model: no clip tool
            tools = [t for t in tools if t.name != "generate_video_clip"]
        if "agents" in groups:
            tools.append(self._delegate_tool())
        if self.voice is None and not self.unattended and not self.chat.get("parent_chat_id"):
            tools += self.app.apps.use_tool(self.chat["id"], self.asked_text()[0] + "\n" + str((self.job.get("payload") or {}).get("text") or ""))      # 2.69.0
        tools += self.app.apps.helper_tools(self.chat["id"])       # 2.68.0: Kimi helps in an open app, with the app's own tools
        team = self.app.team_of_chat.get(self.chat["id"])
        if team:                                   # this chat is an agent in a running team
            tools += team_tools(team[0], team[1], self)
        connector_ids = list(self.chat.get("connectors") or []) or list((self.project or {}).get("connectors") or [])
        # 2.24.0: the operating system's own tools (KimiOS) come with every agent, like the built-in tools
        connector_ids += [c for c in self.app.connectors.system_ids() if c not in connector_ids]
        connector_tools, connected = [], []
        if self.harness.get("connectors", True) and connector_ids:
            for cid in connector_ids:
                conf = self.app.connectors.get(cid, reveal=False)
                if not conf or not conf.get("enabled", True):
                    continue
                down = self.app.connectors.down(cid) if self.chat.get("parent_chat_id") else None
                if down:                       # an agent of a run does not wait again for a server found dead
                    self.status(f"Connector {conf['name']} is unavailable: {down[:120]}")
                    continue
                try:
                    listed = await self.app.connectors.list_tools(cid)
                except Exception as exc:
                    self.app.connectors.mark_down(cid, exc)
                    self.status(f"Connector {conf['name']} is unavailable: {str(exc)[:120]}")
                    continue
                mode = self.app.connectors.approval_mode(conf)
                connected.append(cid)
                for t in listed:
                    connector_tools.append(self._connector_tool(cid, conf, t, mode))
            with_resources = [cid for cid in connector_ids if self.app.connectors.has(cid, "resources")]
            if with_resources:
                connector_tools += self._resource_tools(with_resources)
        limit = int(self.harness.get("max_native_tools") or self.db.setting("max_native_tools", 28))
        if is_cloud(self.model_id):       # the limit protects small local models; online ones take long tool lists
            limit = max(limit, 128)
        # a fitted list does not move a service's tools into the model's list: counted as if nothing were left out
        if len(tools) + self.left_out_count() + len(connector_tools) > limit and connector_tools:
            tools += self._connector_meta_tools(connector_ids, connector_tools)
            self.connector_index = connector_tools
        else:
            tools += connector_tools
        # the services this reply has tools for, and what each promises (system_prompt)
        self.services = {"names": self.app.connectors.names(connected),
                         "digest": self.app.connectors.digest(connected)} if connector_tools else None
        self.tool_map = {t.name: t for t in tools}
        return tools

    def _connector_tool(self, cid, conf, t, mode):
        async def call(ctx, **args):
            # pictures and files a tool hands back are saved in the chat's folder (so a vision model can look)
            async def once():
                return await self.app.connectors.call(cid, t["name"], args, save_dir=ctx.workspace,
                                                      limit=WHOLE_RESULT)
            # 2.20.0: a service that could not be reached is tried once more after a short wait (nothing was sent
            # the first time; a read is safe to repeat); after that, the agent of a run is stopped at once
            from .recovery import PERMISSION, TRANSIENT
            wait = float(self.db.setting("connector_retry_seconds", 3) or 0)
            try:
                ok, text = await once()
            except ConnectionError as exc:
                if PERMISSION.search(str(exc)):   # it needs you (a sign-in, a key): trying again cannot help
                    raise
                ctx.progress(f"{conf['name']} could not be reached; trying once more…")
                await asyncio.sleep(wait)
                try:
                    ok, text = await once()
                except ConnectionError as again:
                    raise ConnectionError(f"{conf['name']} could not be reached, also when tried again: {again}") \
                        from exc
            else:
                if not ok and t.get("readonly") and TRANSIENT.search(text or ""):
                    await asyncio.sleep(wait)
                    ok, text = await once()
            if not ok:
                raise ToolError(text)
            return text
        changes = mode == "always" or (mode == "changes" and not t["readonly"])
        shown = t.get("title") or t["name"]
        warn = " (it deletes or overwrites)" if t.get("destructive") else ""
        return Tool(tool_key(cid, t["name"]), f"[{conf['name']}] {t['description']}", t["parameters"], call,
                    "connector", changes=changes or bool(t.get("physical")), label=f"{conf['name']}: {shown}",
                    source=f"connector:{cid}", physical=bool(t.get("physical")), destructive=bool(t.get("destructive")),
                    summary=lambda a, n=shown, c=conf["name"]: f"{c} → {n}{warn} {json.dumps(a, ensure_ascii=False)[:300]}")

    def _resource_tools(self, connector_ids):
        """Connected servers that offer resources (documents, records, files to read) get two tools, however
        many servers there are. Reading does not change anything, so it does not ask."""
        names = {cid: (self.app.connectors.get(cid, reveal=False) or {}).get("name") or cid for cid in connector_ids}

        def pick(connector):
            hit = next((cid for cid, name in names.items() if connector in (cid, name)), None) if connector else None
            if hit or len(names) == 1:
                return hit or next(iter(names))
            raise ToolError("Say which connector: " + ", ".join(names.values()))

        async def listing(ctx, connector=""):
            out = []
            for cid in ([pick(connector)] if connector else list(names)):
                rows = await self.app.connectors.resources(cid)
                out.append(f"## {names[cid]}\n" + ("\n".join(
                    f"- {r['uri']}{' (fill in the blanks)' if r.get('template') else ''} — {r['name']}"
                    + (f": {r['description'][:160]}" if r["description"] else "") for r in rows[:80]) or "(nothing)"))
            return "\n\n".join(out)

        async def read(ctx, uri, connector=""):
            return await self.app.connectors.read_resource(pick(connector), uri, save_dir=ctx.workspace)
        S = lambda props, req: {"type": "object", "properties": props, "required": req}  # noqa: E731
        return [Tool("list_connector_resources", "List what connected services offer to read (documents, records, "
                     "files), each with its address (uri).", S({"connector": {"type": "string"}}, []), listing,
                     "connector", label="List connector resources", summary=lambda a: "List what connectors offer to read"),
                Tool("read_connector_resource", "Read one resource of a connected service by its address (uri).",
                     S({"uri": {"type": "string"}, "connector": {"type": "string"}}, ["uri"]), read, "connector",
                     label="Read connector resource", summary=lambda a: f"Read {a.get('uri')}")]

    def _connector_meta_tools(self, connector_ids, connector_tools):
        """Too many connector tools for a small model's prompt: offer a lookup + call pair instead."""
        by_name = {t.name: t for t in connector_tools}

        async def find(ctx, query=""):
            rows = rank_tools(connector_tools, query)
            return "\n\n".join(f"{t.name}: {t.description[:300]}\nparameters: {json.dumps(t.parameters)[:600]}"
                               for t in rows[:12]) or "No matching tools"

        async def use(ctx, tool, arguments=None):
            t = by_name.get(tool) or resolve_tool(connector_tools, tool)
            if not t:
                close = [x.name for x in rank_tools(connector_tools, str(tool).replace("_", " "))[:5]]
                raise ToolError(f"Unknown connector tool {tool!r}; use find_connector_tools first"
                                + (f". Closest: {', '.join(close)}" if close else ""))
            if not await self.approve(t, arguments or {}, t.describe_call(arguments or {})):
                raise ToolDenied("The user declined this action")
            return await t.func(ctx, **(arguments or {}))
        return [Tool("find_connector_tools", "Find connector tools by keyword (shows their parameters).",
                     {"type": "object", "properties": {"query": {"type": "string"}}}, find, "connector",
                     label="Find connector tools"),
                Tool("use_connector_tool", "Call a connector tool found with find_connector_tools.",
                     {"type": "object", "properties": {"tool": {"type": "string"}, "arguments": {"type": "object"}},
                      "required": ["tool"]}, use, "connector", label="Use connector tool",
                     summary=lambda a: f"{a.get('tool')} {json.dumps(a.get('arguments') or {})[:300]}")]

    def _delegate_tool(self):
        harness_ids = [h["id"] for h in self.app.harnesses.all() if h.get("type") == "loop"
                       and h.get("mode") not in ("team", "mission") and h.get("enabled", True)]

        async def delegate(ctx, tasks):
            """Runs through the orchestrator: steps run in order, each waits for the results it needs, and every
            result is checked before it is accepted, so helpers never run uncoordinated. The helpers use this
            agent's model as it is loaded (no resizing in the middle of its turn)."""
            if not isinstance(tasks, list) or not tasks:
                raise ToolError("Give a list of tasks")
            items = [{"id": str(t.get("id") or f"t{i}"), "name": str(t.get("name") or f"Agent {i}")[:40],
                      "goal": str(t.get("task") or "")[:1500], "done_when": str(t.get("done_when") or "")[:300],
                      "depends_on": t.get("depends_on") or [],
                      "harness": t.get("harness") if t.get("harness") in harness_ids else "agent",
                      "make": t.get("make"),
                      "role": t.get("role") if t.get("role") in ROLES else None}
                     for i, t in enumerate(tasks[:int(self.db.setting("max_team_tasks", 8))], 1)]
            orch = Orchestra(self, overall=self.last_user_text())
            if not orch.preset(items):
                raise ToolError("Each task needs a 'task' text")
            system = (getattr(self, "loop_messages", None) or [{"role": "system", "content": ""}])[0]
            try:
                done = await orch.drive([system, {"role": "user", "content": self.last_user_text()}])
            finally:
                await self.hold_model()
            budget = max(1500, 9000 // max(1, len(orch.tasks)))
            return (f"{len(done)} of {len(orch.tasks)} tasks accepted.\n\n" + orch.results_text(budget) +
                    f"\n\nShared team folder: {orch.dir}")
        return Tool("delegate", "Hand parts of the task to other agents, each in its own chat. They run one after "
                    "another in the order given; a task with depends_on receives those tasks' results. Every "
                    "result is checked against its done_when before it is accepted. Returns their results.",
                    {"type": "object", "required": ["tasks"], "properties": {"tasks": {"type": "array", "maxItems": 8,
                     "items": {"type": "object", "required": ["name", "task"], "properties": {
                         "id": {"type": "string", "description": "short id such as t1, used in depends_on"},
                         "name": {"type": "string"}, "task": {"type": "string"},
                         "done_when": {"type": "string", "description": "how to tell the result is good enough"},
                         "depends_on": {"type": "array", "items": {"type": "string"}},
                         "harness": {"enum": harness_ids}, **make_prop(self.db),
                         "role": {"enum": list(ROLES), "description": ROLE_HELP}}}}}},
                    delegate, "agents", label="Start agents",
                    summary=lambda a: "Start agents: " + ", ".join(t.get("name", "?") for t in a.get("tasks") or []))

    def system_prompt(self, tools):
        if self.kit is not None:                          # 2.63.0: short, and the same for every spoken turn
            parts = [self.app.live.instructions()]
            if self.project and (self.project.get("instructions") or "").strip():
                parts.append(f"Project “{self.project['name']}”: {self.project['instructions'].strip()[:1200]}")
            return "\n\n".join(parts)
        model = self.app.models.get_any(self.model_id) if self.model_id else None
        name = (model or {}).get("name") or self.model_id or "local model"
        where = (f"This reply comes from {name}, an online model the user chose for this work; KimiLM's tools "
                 "run on the user's computer." if is_cloud(self.model_id) else
                 f"This reply comes from a local model ({name}): nothing the user shares leaves this computer "
                 "unless a tool sends it (web pages, connectors).")
        parts = [BASE_PROMPT.format(where=where,
                                    os=f"{platform.system()} {platform.release()}")]
        helping = self.app.apps.helper_about(self.chat["id"])      # 2.68.0
        if helping:
            parts.append(helping)
        if self.chat.get("parent_chat_id"):
            # No agent name or task here: agents with the same harness and model then share this whole prompt
            # and the tool list, so the model reads them once per run and takes them from its cache afterwards.
            parts.append("You are one agent in a plan run by a planner. Do only your task, then reply with a clear, "
                         "self-contained result (facts, numbers, file paths) that the planner can check and combine "
                         "with the other agents' results."
                         + (" You can read the team board or ask the planner, and when you cannot finish, say so at "
                            "once with report_failure." if "team_board" in self.tool_map else ""))
        if tools:
            parts.append(AGENT_RULES)
            if self.auto_approve:
                parts.append(AUTO_RULE)
            if "install_program" in self.tool_map:
                parts.append(INSTALL_RULE)
            # Which folders this chat may use is given with each request (request_context), not here: the path of
            # a chat's own folder is different for every chat, and anything that differs in the system prompt
            # makes the model read the whole tool list again. Without it, every chat with the same harness,
            # project and model shares one prompt, and one snapshot of it (snapshots.py).
            parts.append("The folders you may use, and where new files go, are given with each request.")
        if self.db.setting("reasoning_rules", True):       # 2.71.0: thought, reason, logic: the same few lines for every harness
            parts.append(reason_.RULES)
        if self.harness.get("system_prompt"):
            parts.append(self.harness["system_prompt"].strip())
        kit = self.preloaded_skills()
        if kit:
            parts.append(kit)
        if self.project and (self.project.get("instructions") or "").strip():
            parts.append(f"Project “{self.project['name']}” instructions:\n{self.project['instructions'].strip()}")
        # Memory, notes and knowledge passages chosen for this request are NOT here: they change from request to
        # request, and anything that changes in the system prompt makes the model re-read everything after it
        # (including the tool list) on every turn. They go on the latest message instead (request_context).
        recall = getattr(self, "recall_blocks", {})
        if "search_chats" in self.tool_map:
            parts.append("When I refer to something from an earlier conversation, look it up with search_chats and "
                         "read_chat instead of guessing." + (" This project has knowledge files: use "
                                                             "search_knowledge to look things up in them."
                                                             if recall.get("has_docs") else ""))
        if "load_skill" in self.tool_map:
            # an agent whose kit has no skills group still can load one (2.47.0): it gets the short list
            # 2.71.0: with 36 skills on the shelf the list is kept to the words that choose one; in a small context
            # only their first words, so that the list does not push out the end of what the agent is asked to do
            small = self.ctx_tokens() <= 6000
            index = self.app.skills.index(width=40 if small else 90 if getattr(self, "skills_added", False) else 100)
            if index:
                parts.append("Skills (reusable instructions). If one fits the task, call load_skill first:\n" + index)
        services = getattr(self, "services", None)
        if services:
            # An agent that does not know a service has the endpoint it needs goes to the web for it (2.15.0).
            # With many tools a local model reaches the services' tools through a find / use pair: then what
            # each service promises is listed here, so that it knows the endpoint exists before it looks.
            behind = bool(getattr(self, "connector_index", None))
            parts.append("Connected services: " + ", ".join(services["names"]) + ". They are the first place to go "
                         "for what they offer: use their tools before you search or browse the web for the same "
                         "thing; go to the web only for what they do not offer."
                         + ("\nTheir tools are reached with find_connector_tools (shows a tool's parameters) and "
                            "use_connector_tool (calls it). What each service offers:\n" + services["digest"]
                            if behind else "")
                         + ("\nFor many calls (paging through all results, one call per item), do them in one "
                            "run_python program with `from kimilm import call` instead of one turn each."
                            if "run_python" in self.tool_map else ""))
        if len(self.tool_map) > 1 and self.harness.get("mode", "agent") in ("agent", "planner", "mission"):
            parts.append(TOGETHER_RULE + (CODE_LOOKUPS if "run_python" in self.tool_map else ""))
        if self.tool_map:
            # 2.19.0: a model never retypes what a tool returned, and never works from a cut-off copy of it
            parts.append(SAVE_RULE)
        return "\n\n".join(parts)

    def preloaded_skills(self):
        """2.46.0: the skills a harness names ("skills") are part of its instructions: every agent with the harness
        has them from its first word, with or without the tools to load skills. They sit in the system prompt, the
        same for every chat with this harness, so a model reads them once and takes them from its cache."""
        out = []
        for name in dict.fromkeys(self.harness.get("skills") or []):
            skill = self.app.skills.get(name)
            if not skill or not skill.get("enabled"):
                continue
            if self.ctx is not None:
                self.ctx.loaded_skills.add(skill["id"])
            out.append(f"# Skill: {skill['name']}\n{(skill.get('body') or '').strip()[:4000]}")
        if not out:
            return ""
        return "You work by these skills (they are loaded: follow them, no need to load them again):\n\n" + \
            "\n\n".join(out)

    def history(self):
        rows = self.db.all("SELECT * FROM messages WHERE chat_id=? ORDER BY created, rowid", (self.chat["id"],))
        if self.chat.get("summary_upto"):
            ids = [r["id"] for r in rows]
            if self.chat["summary_upto"] in ids:
                rows = rows[ids.index(self.chat["summary_upto"]) + 1:]
        out = []
        for r in rows:
            meta = r.get("meta") or {}
            if meta.get("pending") or meta.get("not_sent"):
                continue
            if r["role"] == "user":
                item = {"role": "user", "content": self._user_content(r), "_id": r["id"],
                        "_media": [a["path"] for a in meta.get("attachments", []) if media.kind_of(a.get("path", ""))]}
                if out and out[-1]["role"] == "user":     # follow-ups sent while the agent worked: one message
                    out[-1]["content"] += "\n\n" + item["content"]
                    out[-1]["_media"] += item["_media"]
                    out[-1]["_id"] = r["id"]
                else:
                    out.append(item)
            elif r["role"] == "assistant":
                used = [s for s in meta.get("steps", []) if s.get("type") == "tool"]
                note = ""
                if used:
                    note = "\n\n(Tools used: " + "; ".join(
                        f"{s.get('label') or s['name']}{'' if s.get('ok', True) else ' (failed)'}" for s in used[:8]) + ")"
                content = (r["content"] or "").strip() or "(no answer)"
                out.append({"role": "assistant", "content": content + note, "_id": r["id"]})
        return out

    def _user_content(self, row):
        meta = row.get("meta") or {}
        text = row["content"] or ""
        for att in meta.get("attachments", []):
            p = Path(att["path"])
            kind = media.kind_of(p)
            text += f"\n\n[Attached {kind or 'file'}: {att['name']} ({att.get('size', 0):,} bytes) at {p}]"
            if att.get("inline") and p.exists() and p.stat().st_size <= 12000:
                try:
                    text += f"\n```\n{p.read_text(encoding='utf-8', errors='replace')[:12000]}\n```"
                except OSError:
                    pass
        return text

    def last_user_text(self):
        row = self.db.one("SELECT content FROM messages WHERE chat_id=? AND role='user' ORDER BY created DESC, "
                          "rowid DESC LIMIT 1", (self.chat["id"],))
        return (row or {}).get("content") or ""

    async def attach_media(self, messages, history):
        """Put images / video frames of the latest message in front of a vision model."""
        last = history[-1] if history else None
        if not last or last["role"] != "user" or not last.get("_media"):
            return messages
        files = [p for p in last["_media"] if Path(p).exists()]
        if not files:
            return messages
        if not self.vision:
            self.note("This model cannot see images or videos, so it only knows the file names. Pick a model with "
                      "the eye icon (vision) to have them analysed.")
            return messages
        ctx = self.ctx_tokens()
        frames = max(3, min(8, (ctx - 3000) // 700))
        parts = [{"type": "text", "text": messages[-1]["content"]}]
        self.status("Looking at the attached media…")
        for p in files[:6]:
            try:
                parts += await asyncio.to_thread(media.parts_for, p, frames)
            except Exception as exc:
                parts.append({"type": "text", "text": f"({Path(p).name} could not be opened: {type(exc).__name__})"})
        messages[-1] = {"role": "user", "content": parts}
        return messages

    async def fit_history(self, system, tools, messages):
        ctx_tokens = self.ctx_tokens()
        # 2.47.0: a step sized to write a lot has a large reply limit. Room kept for a reply that may come must
        # not push out the request that is there: a 6,144-token reserve in an 8,192-token context cut the end off
        # an agent's brief. The reserve is the reply limit up to 2,048 tokens, beyond that at most a third of
        # the context; a reply that then does not fit gets a larger context the usual way (make_room).
        reserve = min(self.max_reply, max(2048, ctx_tokens // 3))
        fixed = estimate_tokens(system) + estimate_tokens(json.dumps([t.schema() for t in tools]))
        media_tokens = 900 * len((messages[-1] if messages else {}).get("_media") or []) if self.vision else 0
        budget = ctx_tokens - reserve - fixed - media_tokens - 200
        total = sum(estimate_tokens(m["content"]) for m in messages)
        if total <= budget * 0.85 or len(messages) <= 3:
            if total > budget:  # one huge message: trim it
                last = messages[-1]
                limit = max(2000, int(budget * 3.2))
                if isinstance(last["content"], str) and len(last["content"]) > limit:   # only when something is cut
                    # 2.71.0: out of the middle. The end is what to do and how to finish (an agent's rules and its
                    # handoff, a person's question under a pasted text): cut off there, an agent did half of its task
                    end = min(1800, limit // 3)
                    last["content"] = last["content"][:limit - end] + "\n…(a part was left out here to fit the model's memory)…\n" + last["content"][-end:]
            return messages
        keep = messages[-3:]
        older = messages[:-3]
        self.status("Summarising the earlier conversation to fit the model's context…")
        try:
            summary = await self.app.memory.summarise(self.chat, older)
            self.chat["summary"] = summary
            self.db.update("chats", self.chat["id"], {"summary": summary, "summary_upto": older[-1]["_id"]})
            self.stats["model_calls"] += 1
        except Exception:
            pass
        return keep

    # ------------------------------------------------------------------ follow-ups ("steer")
    def take_steer(self, messages):
        rows = self.app.pending_messages(self.chat["id"], "steer")
        for r in rows:
            self.app.mark_message(r, pending=None, steered=True)
            messages.append({"role": "user", "content": "(Message from me while you were working — take it into "
                                                        f"account from now on:)\n{r['content']}"})
            self.steps.append({"type": "steer", "text": r["content"], "message_id": r["id"]})
            self.emit("steer", text=r["content"], steer_id=r["id"])
        return bool(rows)

    # ------------------------------------------------------------------ running
    def rough_need(self):
        """About how much context this turn needs (history, tools, its steps, the reply)."""
        if self.chat.get("summary"):
            history = 3000
        else:
            rows = self.db.all("SELECT content FROM messages WHERE chat_id=?", (self.chat["id"],))
            history = sum(estimate_tokens(r["content"]) for r in rows)
        tools = 0 if self.harness.get("mode") in ("chat", "roundtable") else 3000 + 4500
        return int((history + tools + self.max_reply) * 1.2)

    def prefit(self):
        """A request that will probably become a planned run loads its model sized for the run from the start
        (one reply slot, the context its steps need) instead of the largest setting, so it is loaded once."""
        if self.chat.get("parent_chat_id") or self.run_fit is not None or is_cloud(self.model_id) or \
                not self.db.setting("fit_context", True) or (self.job.get("payload") or {}).get("no_team"):
            return
        mode = self.harness.get("mode", "agent")
        team_mode = self.db.setting("team_mode", "auto")
        likely = mode in ("team", "mission") or bool((self.job.get("payload") or {}).get("resume_run")) or (mode in ("agent", "planner") and (
            team_mode == "always" or (team_mode == "auto" and looks_multistep(self.last_user_text()))))
        if not likely:
            return
        from .orchestrator import order_setting
        fit = RunFit(mode=order_setting(self.db))
        fit.want(self.model_id, min(self.rough_need(), 24000))
        self.run_fit = self.app.run_fit[self.chat["id"]] = fit

    async def refit(self, messages, tools, max_steps):
        """The request stays with one agent after all: size the context for that (history, tools, its steps)."""
        if self.run_fit is None or is_cloud(self.model_id) or self.server is None:
            return
        size = sum(estimate_tokens(m["content"] if isinstance(m.get("content"), str) else
                                   json.dumps(m.get("content"), default=str)) for m in messages)
        size += estimate_tokens(json.dumps([t.schema() for t in tools])) if tools else 0
        self.run_fit.want(self.model_id, int((size + min(max_steps * 900, 6000) + self.max_reply) * 1.3))
        if self.run_fit.overrides(self.app.runtime, self.model_id).get("ctx") != self.ctx_tokens(0):
            await self.drop_model()
            await self.hold_model()

    async def run(self):
        try:
            await self._run()
        finally:
            if not self.chat.get("parent_chat_id"):
                self.app.run_fit.pop(self.chat["id"], None)
            if self.unload_after:              # the run's models are not needed any more: give the memory back
                try:
                    await self.app.runtime.release(only=self.unload_after)
                except Exception as exc:
                    self.app.log(f"unloading after a run: {type(exc).__name__}: {exc}")

    async def _run(self):
        started = time.monotonic()
        USAGE.set({"chat_id": self.chat["id"], "job_id": self.job["id"], "harness": self.harness.get("id"),
                   "purpose": "agent" if self.chat.get("parent_chat_id") else
                   ("schedule" if self.chat.get("origin") == "schedule" else
                    "eval" if self.chat.get("origin") == "eval" else "chat")})
        if self.harness.get("type") != "pipeline" and self.auto:
            self.resolve_auto()
        self.emit("assistant_start", harness=self.harness["name"], model=self.model_id,
                  agent=self.chat.get("agent_name"))
        if self.route_reason:
            self.note(self.route_reason)
        try:
            if self.harness.get("type") == "pipeline":
                await self.run_pipeline()
            else:
                if await self.run_routine():          # 2.53.0: the task's own program did this run: no model
                    self.finish(time.monotonic() - started)
                    return
                if self.voice is not None and await self.run_spoken():
                    self.finish(time.monotonic() - started)
                    return
                if not self.model_id or self.model_id == "auto":
                    raise TurnStopped("No model is installed yet. Open Models and download one (the recommended "
                                      "one is marked).")
                self.prefit()
                if self.harness.get("mode") == "mission":
                    await self.run_mission()
                elif self.harness.get("mode") == "team":
                    await self.run_orchestra()
                elif self.harness.get("mode") == "roundtable":
                    await self.run_roundtable()
                else:
                    await self.hold_model()
                    await self.run_loop()
        except asyncio.CancelledError:
            self.steps.append({"type": "note", "text": "Stopped by the user."})
            await self._safe_drop()
            self.finish(time.monotonic() - started, stopped=True)
            raise
        except (TurnStopped, CloudError) as exc:
            await self._safe_drop()
            self.steps.append({"type": "error", "text": str(exc)})
            self.emit("error", text=str(exc))
            self.finish(time.monotonic() - started, error=str(exc))
            return
        except Exception as exc:
            await self._safe_drop()
            msg = f"{type(exc).__name__}: {str(exc)[:500]}"
            self.steps.append({"type": "error", "text": msg})
            self.emit("error", text=msg)
            self.finish(time.monotonic() - started, error=msg)
            raise
        await self._safe_drop()
        self.keep_routine()
        self.finish(time.monotonic() - started)

    # ------------------------------------------------------------------ a scheduled task's routine (2.53.0)
    def routine_task(self):
        """The scheduled task this turn is a plain run of, when such tasks may keep routines; else None."""
        sid = self.job.get("schedule_id")
        if not sid or self.job.get("kind") != "schedule" or self.chat.get("parent_chat_id") \
                or self.harness.get("type") == "pipeline" or self.harness.get("mode", "agent") not in ("agent", "planner") \
                or (self.job.get("payload") or {}).get("mission") or not self.app.scheduler.routines_on():
            return None
        return sid

    async def run_routine(self):
        """Do this run with the program the task keeps, when it has one. True: the run is done, and no model was
        loaded. False: there is none, or it failed; the model then takes this run and is shown the failure."""
        sid = self.routine_task()
        if not sid or not (self.job.get("payload") or {}).get("routine"):
            return False
        routine = self.app.scheduler.routine(sid)
        if not routine:
            return False
        self.new_ctx()
        await self.build_tools()
        if "run_python" not in self.tool_map:
            return False
        self.status("Running the task's routine…")
        self.steps.append({"type": "note", "text": "This run is done by the task's routine: the program an earlier "
                                                   "run wrote and proved. No model is loaded for it."})
        began = time.monotonic()
        result = await self.run_tool({"id": "routine", "name": "run_python", "arguments": {
            "code": routine["code"], "description": routine.get("summary") or "The task's routine"}})
        took = time.monotonic() - began
        self.spent("tools", took)
        ok = isinstance(result, str) and result.startswith("exit code 0")
        self.app.scheduler.routine_ran(sid, ok, took, result)
        if ok:
            report = result[len("exit code 0"):].strip()
            self.text = [report or "(the routine ran and printed nothing)"]
            self.emit("token", text=self.text[0])
            self.stats["routine"] = True
            return True
        self.routine_failure = {"code": routine["code"], "result": str(result)[-1500:]}
        self.steps.append({"type": "note", "text": "The routine failed. The model takes this run and may repair it."})
        self.ctx = None
        self.tool_map = {}
        return False

    def offer_routine(self, code, summary=""):
        """Called by run_python when a program that succeeded was marked routine=true. Returns what the model is
        told. The program is kept when the run ends, and only if the run changed nothing else after it."""
        if not self.routine_task():
            return "(routine=true is for scheduled tasks: nothing was kept.)"
        self.routine_candidate = {"code": code, "summary": summary, "at": time.monotonic()}
        self.routine_spoiled = None
        self._routine_call = True
        return ("This program is now the task's routine: its later runs execute it without you. Reply with a short "
                "report of this run and stop. Do not change anything else in this run: if you do, the program was "
                "not the whole run and is not kept.")

    def keep_routine(self):
        """At the end of a scheduled run: keep the program the run proved (see offer_routine)."""
        candidate = getattr(self, "routine_candidate", None)
        sid = self.routine_task()
        if not candidate or not sid or self.guard.stop_reason:
            return
        if getattr(self, "routine_spoiled", None):
            self.steps.append({"type": "note", "text": (
                f"The program was not kept as the task's routine: the run went on to change more "
                f"({self.routine_spoiled}), so the program was not the whole run.")})
            return
        self.app.scheduler.save_routine(sid, candidate["code"], candidate.get("summary"), model=self.model_id)
        self.steps.append({"type": "note", "text": "Kept as the task's routine: its later runs execute this program "
                                                   "without a model. It is shown, and can be removed, in Schedules."})

    async def _safe_drop(self):
        try:
            await self.drop_model()
        except Exception as exc:
            self.app.log(f"releasing the model after a turn: {type(exc).__name__}: {exc}")

    def finish(self, seconds, stopped=False, error=None):
        self.stats["seconds"] = round(seconds, 1)
        content = "".join(self.text).strip()
        model = self.app.models.get_any(self.model_id) if self.model_id and self.model_id != "auto" else None
        meta = {"steps": self.steps, "model": self.model_id, "harness": self.harness["id"],
                "model_name": (model or {}).get("name"), "online": is_cloud(self.model_id), "auto": self.auto,
                "harness_name": self.harness["name"], "stats": self.stats,
                "reasoning": "".join(self.reasoning)[-20000:], "skills_loaded": sorted(self.ctx.loaded_skills) if self.ctx else [],
                "stopped": stopped, "error": error, "job_id": self.job["id"]}
        if getattr(self, "plan", None):
            meta["plan"] = self.plan
        if self.guard.stop_reason:
            meta["guard"] = self.guard.stop_reason
        if self.flagged:
            meta["fail_fast"] = public_entry(self.flagged)
        self.db.insert("messages", {"id": self.message_id, "chat_id": self.chat["id"], "role": "assistant",
                                    "content": content, "meta": meta, "created": now()})
        self.db.update("chats", self.chat["id"], {"updated": now()})
        self.emit("assistant_end", content=content, meta=meta)
        if not error and not stopped and self.harness.get("learn", True) and self.harness.get("type") != "pipeline" \
                and not self.chat.get("parent_chat_id") and self.chat.get("origin") != "eval" \
                and not self.stats.get("routine") and not self.stats.get("instant"):      # 2.53.0: a routine's run has no conversation to learn from
            self.app.memory.schedule_learning(self.chat["id"])

    def new_ctx(self):
        self.ctx = ToolContext(app=self.app, chat=self.chat, project=self.project, workspace=self.workspace,
                               folders=self.folders(), readonly=self.app.skills.roots(), emit=self.emit,
                               approve=self.approve, job_id=self.job["id"], model_id=self.model_id,
                               harness=self.harness, turn=self)
        if self.voice is not None and self.db.setting("voice_reads_computer", True):
            self.ctx.places = whole_computer()
        return self.ctx

    async def recall(self):
        """Memory, project notes and knowledge passages for this request (chosen by relevance, so it is async)."""
        blocks = {}
        query = self.last_user_text()
        if self.harness.get("memory", True):
            try:
                blocks["memory"] = await self.app.memory.context(self.chat, self.project, self.harness["id"], query)
            except Exception as exc:
                self.app.log(f"memory context: {type(exc).__name__}: {exc}")
            if self.project and self.app.memory.enabled(self.project):
                notes = (self.project.get("notes") or "").strip()
                if notes:
                    blocks["notes"] = (f"Project notes (kept by the user and you; add decisions and status with "
                                       f"update_project_notes):\n{notes[-4000:]}")
                blocks["has_docs"] = bool(self.db.one("SELECT 1 FROM kb_docs WHERE project_id=? AND status='ready'",
                                                      (self.project["id"],)))
                if blocks["has_docs"] and query:
                    try:
                        blocks["knowledge"], n = await self.app.knowledge.knowledge_block(self.project, query)
                        if n:
                            self.status(f"Found {n} matching passage{'s' if n > 1 else ''} in the project's files")
                    except Exception as exc:
                        self.app.log(f"knowledge passages: {type(exc).__name__}: {exc}")
        self.recall_blocks = blocks

    def request_context(self):
        """What memory, project notes and knowledge files say about this request: put in front of the latest
        message, so the system prompt and tool list stay identical between turns and the model reuses them from
        its cache instead of re-reading them (on a laptop CPU that is minutes per turn)."""
        recall = getattr(self, "recall_blocks", {})
        if self.kit is not None:
            text = self.last_user_text()
            at = datetime.now()
            parts = [f"It is {at.strftime('%A %d %B %Y, %H:%M')}.", "Tools that fit (use them with act; * is required):\n" + self.kit_lines(text)]
            if self.voice.get("heard") is not None:
                parts.append("The user interrupted your last answer." + (f" They heard: “{self.voice['heard'][-200:]}”" if self.voice["heard"] else ""))
            if self.voice.get("speaker"):
                parts.append(f"{self.voice['speaker']} is speaking (known by voice).")
            if self.voice.get("mood") == "unhappy":
                parts.append("The user is not satisfied with you. Say in a few plain words what went wrong as far as you can tell, without excuses or flattery, and put it right now; "
                             "if it is not clear what they wanted, ask that one thing.")
            if self.voice.get("noisy"):
                parts.append("It is noisy where the user is: words may be wrong.")
            for key, most in (("memory", 700), ("notes", 500), ("knowledge", 1500)):
                if recall.get(key):
                    self.private.add(key)
                    parts.append(str(recall[key])[:most])
            if self.chat.get("summary"):
                parts.append("Earlier: " + self.chat["summary"][-800:])
            return "\n\n".join(parts)
        # The date is here and not in the system prompt (2.6.0): the system prompt and tool list then stay the
        # same from day to day, so their saved snapshot (snapshots.py) is good until they really change.
        parts = [f"Today is {datetime.now().strftime('%A %d %B %Y')}."]
        if self.tool_map:
            folders = self.folders()
            parts.append("Folders you may use: " + ", ".join(dict.fromkeys(folders + [str(self.workspace)])) +
                         f"\nRelative paths start in {folders[0] if folders else self.workspace}. "
                         f"Files you create without a folder go to {self.workspace}."
                         + ("" if self.db.setting("local_checks", True) else
                            " Any other path on this computer may be used too, when the request needs it."))
        sid = self.routine_task() if "run_python" in self.tool_map else None
        if sid:                                    # 2.53.0: a scheduled task may keep the program that does its runs
            failure = getattr(self, "routine_failure", None)
            if failure:
                parts.append(ROUTINE_FAILED.format(result=failure["result"], code=failure["code"][:3000]))
            elif not self.app.scheduler.routine(sid):
                from .scheduler import describe
                from .triggers import describe as describe_trigger
                row = self.db.get("schedules", sid) or {}
                try:
                    when = f"each time something happens ({describe_trigger(row['trigger'], self.app)})" if row.get("trigger") else describe(row.get("cron") or "").lower() or "again and again"
                except Exception:
                    when = "again and again"
                parts.append(ROUTINE_HINT.format(when=when))
            if (self.db.get("schedules", sid) or {}).get("trigger"):
                parts.append(TRIGGER_HINT)
        if self.voice is not None:
            from .live import MANNER
            parts.append(MANNER)
            if self.voice.get("heard") is not None:
                parts.append("The user interrupted your last answer." + (f" They heard it up to: “{self.voice['heard']}”"
                             if self.voice["heard"] else " They heard nothing of it."))
        if self.tool_map and getattr(self, "left_out", None):
            parts.append("Tools not loaded for this request: " + ", ".join(
                f"{g} ({GROUPS[g].split(':')[0].split('(')[0].strip().lower()})" for g in self.left_out if g in GROUPS)
                + ". If the request cannot be done without one of them, say which in your answer; do not work "
                  "around it.")
        if self.chat.get("summary"):
            parts.append("Summary of the earlier conversation:\n" + self.chat["summary"])
        if recall.get("memory"):
            self.private.add("memory")
            parts.append(recall["memory"] + "\nUse these when relevant; the user can edit them on the Memory page.")
        if recall.get("notes"):
            self.private.add("notes")
            parts.append(recall["notes"])
        if recall.get("knowledge"):
            self.private.add("knowledge")
            parts.append(recall["knowledge"])
        return "\n\n".join(parts)

    @staticmethod
    def with_context(messages, context):
        if not context:
            return messages
        for m in reversed(messages):
            if m.get("role") == "user":
                note = f"<context>\n{context}\n</context>\n\n"
                if isinstance(m.get("content"), list):
                    m["content"] = [{"type": "text", "text": note}] + m["content"]
                else:
                    m["content"] = note + (m.get("content") or "")
                break
        return messages

    async def base_messages(self, tools):
        await self.recall()
        system = self.system_prompt(tools)
        context = self.request_context()
        history = self.history()
        if self.kit is not None:                          # talk is short: the last turns, cut in steps, so the start stays cached
            history = history[max(0, (len(history) - 9) // 6 * 6):] if len(history) > 14 else history
            history = [{**m, "content": m["content"][:900]} if isinstance(m["content"], str) and m is not history[-1] else m for m in history]
        history = await self.fit_history(system + ("\n\n" + context if context else ""), tools, history)
        messages = [{"role": "system", "content": system}] + [
            {k: v for k, v in m.items() if not k.startswith("_")} for m in history]
        return self.with_context(await self.attach_media(messages, history), context)

    async def run_loop(self):
        self.new_ctx()
        mode = self.harness.get("mode", "agent")
        tools = await self.build_tools() if mode != "research" else []
        messages = await self.base_messages(tools)
        if await self.continue_run(messages):
            return
        if self.kit is not None:
            do = self.voice.get("do")
            if do:                                        # understood without a model: only the answer is left to write
                call = {"id": "said", "name": "act", "arguments": {"tool": do["tool"], "arguments": dict(do["args"])}}
                messages.append({"role": "assistant", "content": "", "tool_calls": [{"id": "said", "type": "function",
                                 "function": {"name": "act", "arguments": json.dumps(call["arguments"])}}]})
                messages.append({"role": "tool", "tool_call_id": "said", "content": await self.run_tool(call)})
            await self.agent_loop(messages, tools, 8)
            self.learn_move()
            return
        if mode in ("agent", "planner") and tools and self.wants_team():
            orch = Orchestra(self, fit=self.run_fit)
            if await orch.plan(messages, allow_direct=self.db.setting("team_mode", "auto") != "always"):
                try:
                    await orch.drive(messages)
                    return await orch.final(messages)
                finally:
                    orch.close()
            self.status("Working…")
        if mode in ("agent", "planner") and tools:
            await self.refit(messages, tools, int(self.limits.get("max_steps") or self.harness.get("max_steps") or 10))
        if mode == "research":
            await self.run_research(messages)
        elif mode == "chat" or not tools:
            await self.stream_text(messages, None)
        elif mode == "planner" and not just_talk(self.last_user_text()):
            await self.run_planner(messages, tools)
        else:
            steps = int(self.limits.get("max_steps") or self.harness.get("max_steps") or 10)
            await self.agent_loop(messages, tools, steps)

    # ---- one model call, streaming text, collecting tool calls
    def think_budget(self):
        """Tokens one reply may spend thinking (2.49.0): what this model writes in `thinking_seconds` on this
        computer, and never more than `thinking_tokens`. None: no limit by time (an online model, or the setting
        is 0). 0: not worth thinking at all at this speed (under about fifty tokens).

        A fast computer keeps its 2,048 tokens. One that writes five tokens a second thinks for 150 tokens
        instead of up to seven minutes; one that writes two thinks for 60."""
        seconds = float(self.db.setting("thinking_seconds", 30) or 0)
        if seconds <= 0 or is_cloud(self.model_id):
            return None
        cap = int(self.db.setting("thinking_tokens", 2048) or 0)
        _, writes = self.app.forecaster.speeds(self.model_id)
        tokens = int(writes * seconds)
        return 0 if tokens < 48 else min(cap, tokens) if cap else tokens

    def result_limit(self):
        """How much of a tool result this model is given. Reading costs time in proportion to speed, so the
        limit follows the reading speed measured on this computer: about `reading_budget_seconds` of reading
        per result. A slow laptop gets the important first part quickly; a fast graphics card gets much more
        than the old fixed 6,000 characters. Online models keep the fixed limit (they are billed per token)."""
        budget = float(self.db.setting("reading_budget_seconds", 60) or 0)
        speed = float(getattr(self.server, "read_tps", 0) or 0) if self.server is not None else 0
        if is_cloud(self.model_id) or budget <= 0 or speed <= 0:
            return TOOL_RESULT_LIMIT
        if self.kit is not None:                          # somebody is waiting for a word: a quarter of the time
            return int(max(900, min(8000, speed * budget * 0.9)))
        return int(max(2500, min(24000, speed * budget * 3.6)))

    async def recover_model(self, exc):
        """The model hung or its server went away: stop that server and load a fresh one."""
        server = self.server
        self.note(f"The model stopped responding ({str(exc)[:160]}). Restarting it and trying again.")
        self.app.log(f"restarting {self.model_id} in chat {self.chat['id']}: {type(exc).__name__}: {exc}")
        await self.drop_model()
        if server is not None:
            await self.app.runtime.restart(server)
        await self.hold_model()

    async def make_room(self, exc, messages, reply_tokens):
        """2.26.0: the conversation outgrew the model's context. Load the model larger (up to what it was trained
        for and what memory allows) and try again; when it cannot grow, shorten the older tool results instead."""
        m = re.search(r"n_prompt_tokens\"?\s*:\s*(\d+)", str(exc))
        prompt = int(m.group(1)) if m else sum(estimate_tokens(x["content"] if isinstance(x.get("content"), str)
                                                               else json.dumps(x.get("content"), default=str))
                                               for x in messages)
        need = int((prompt + reply_tokens) * 1.25) + 2048
        current = self.ctx_tokens(0)
        bigger = None
        if self.run_fit is not None:
            self.run_fit.grow(self.model_id, need)
            bigger = self.run_fit.overrides(self.app.runtime, self.model_id)
        else:
            self.ctx_need = max(self.ctx_need, need)
            bigger = self.app.runtime.size_for(self.model_id, need)
        if bigger and int(bigger.get("ctx") or 0) > current:
            self.note(f"The conversation outgrew the context it had on the model ({current:,} tokens). Going on "
                      f"with {int(bigger['ctx']):,}.")
            await self.drop_model()
            await self.hold_model()
            if self.ctx_tokens(0) > current:
                return
        if self.shorten_results(messages):
            self.note(f"The model's context ({current:,} tokens) is full and memory does not allow a larger one: "
                      "older tool results were shortened to make room.")
            return
        raise self.context_gave_up(exc)

    @staticmethod
    def shorten_results(messages, keep_last=2, head=400):
        """Shorten every tool result but the last few. Returns whether anything changed."""
        idx = [i for i, m in enumerate(messages) if m.get("role") == "tool" and isinstance(m.get("content"), str)]
        changed = False
        for i in idx[:-keep_last] if keep_last else idx:
            text = messages[i]["content"]
            if len(text) > head + 200:
                messages[i] = {**messages[i], "content": text[:head] + f"\n[… {len(text) - head:,} more characters "
                               "left out to fit the model's context; run the tool again if you need them]"}
                changed = True
        return changed

    @staticmethod
    def context_gave_up(exc):
        return TurnStopped("The conversation does not fit the model's context, even after loading it larger and "
                           f"shortening older results ({str(exc)[:160]}). Start a new chat for the next part, set a "
                           "larger Context in this chat's Limits, or use a model with a longer context.")

    @staticmethod
    def gave_up(exc):
        return TurnStopped(f"The model stopped responding twice in a row ({str(exc)[:200]}). It was restarted in "
                           "between. Try again with a smaller context or a smaller model, or close other apps to "
                           "free memory.")

    async def stream_text(self, messages, tools, final=True, max_tokens=None, _retry=False, _no_think=False,
                          _room=None, _lead="", _part=0):
        """One model call: its text is streamed to the chat, its tool calls are collected.
        2.47.0: a reply that reaches its length limit is no longer left cut off. Text is continued where it
        stopped (_lead: what was written so far, _part: how many times it was continued), up to the setting
        'continue_replies'; a tool call cut off in the middle of its arguments is written again once with three
        times the room (_room); and a model that thought and then wrote nothing is asked again without thinking."""
        thinking = (bool(self.chat.get("thinking")) or bool(self.harness.get("thinking"))) and not _no_think and self.voice is None
        buffer = []
        await self.before_model_call(messages)
        self.stats["model_calls"] += 1
        self.status("Thinking…" if self.stats["model_calls"] == 1 else "Working…")
        end = None
        thinking = (thinking or (self.route_role == "strategist" and is_cloud(self.model_id))) and not _no_think
        allowance = int(_room or max_tokens or self.max_reply)
        # 2.49.0: thinking is given time, not a fixed 2,048 tokens: what this model writes in `thinking_seconds`
        # (think_budget). On a computer that writes two tokens a second 2,048 tokens were a quarter of an hour
        # before every tool call.
        budget = self.think_budget() if thinking else None
        if budget == 0:
            thinking = False
        if thinking and not is_cloud(self.model_id) and not _room:
            # 2.29.0: a local model's thinking is written inside the reply's tokens: it gets room of its own
            allowance += int(self.db.setting("thinking_tokens", 2048) or 0) if budget is None else budget
        again = dict(final=final, max_tokens=max_tokens, _room=_room, _lead=_lead, _part=_part)
        thought, thought_n, over = False, 0, False
        apps, written = {t.name: t.parameters for t in tools or [] if t.group == "open_app"}, None
        calls_at_once = bool(tools) and not is_cloud(self.model_id) and bool(self.db.setting("parallel_tool_calls", True))
        replies = self.app.llm.stream(messages, on_status=self.status,
                                      tools=[t.schema() for t in tools] if tools else None, max_tokens=allowance,
                                      temperature=self.temperature, thinking=thinking, server=self.server,
                                      think_tokens=budget if thinking else None, parallel_tools=calls_at_once)
        try:
            async for kind, value in replies:
                if kind == "token":
                    if _lead and not buffer and value[:1].isalnum() and _lead[-1:].isalnum():
                        value = " " + value         # a continued reply starts a new word
                    buffer.append(value)
                    self.emit("token", text=value)
                    if apps and "`" in value and textcalls.closed("".join(buffer)):    # 2.69.0: it wrote the call instead of making it
                        written = textcalls.find("".join(buffer), apps)[0]
                        if written:
                            break
                elif kind == "reasoning":
                    thought = True
                    thought_n += 1
                    self.reasoning.append(value)
                    self.emit("reasoning", text=value)
                    if budget and not buffer and thought_n > budget * 1.5 + 64:
                        over = True               # the model server did not hold it to its budget: the app does
                        break
                elif kind == "end":
                    end = value
            self.stats["think_tokens"] = int(self.stats.get("think_tokens") or 0) + thought_n
            if written:                           # nothing it writes after this knows the result: it is stopped, and the call is run
                await replies.aclose()
                self.stats["output_tokens"] += len(buffer)
                end = {"tool_calls": [], "timings": {}, "finish_reason": "stop", "native": None}
            if over:
                await replies.aclose()            # the model stops writing when nobody listens
                self.stats["output_tokens"] += thought_n
                self.status("It thought past its time; asking for the answer now…")
                self.note(f"Thinking was cut after about {thought_n:,} tokens (its time is "
                          f"{float(self.db.setting('thinking_seconds', 30) or 0):g} seconds: Settings → Speed).")
                return await self.stream_text(messages, tools, _no_think=True, **again)
        except CloudError as exc:
            if not (self.auto and is_cloud(self.model_id)) or buffer:
                raise
            await self.switch_to_local(f"the online model failed ({str(exc)[:160]})")
            return await self.stream_text(messages, tools, **again)
        except (LLMTimeout, LLMUnreachable) as exc:
            if is_cloud(self.model_id):
                raise
            if _retry:
                raise self.gave_up(exc) from exc
            await self.recover_model(exc)
            if buffer:                              # drop the half-written text; it is written again
                self.emit("text_replace", text=_lead)
            return await self.stream_text(messages, tools, _retry=True, _no_think=_no_think, **again)
        except LLMContextFull as exc:
            if is_cloud(self.model_id) or _retry == "context":
                raise self.context_gave_up(exc) from exc
            await self.make_room(exc, messages, int(_room or max_tokens or self.max_reply))
            if buffer:
                self.emit("text_replace", text=_lead)
            return await self.stream_text(messages, tools, _retry="context", _no_think=_no_think, **again)
        self._count(end)
        self._last_native = end.get("native")
        text = "".join(buffer)
        calls = end["tool_calls"]
        if not calls and tools and "<tool_call>" in text:  # model wrote the call as text
            for m in TEXT_TOOLCALL.finditer(text):
                try:
                    obj = json.loads(m.group(1))
                    calls.append({"id": new_id("call_"), "name": obj.get("name"), "arguments": obj.get("arguments") or {}})
                except json.JSONDecodeError:
                    pass
            if calls:
                text = TEXT_TOOLCALL.sub("", text).strip()
                self.emit("text_replace", text=_lead + text)
        if not calls and tools and ("```" in text or text.lstrip()[:1] in "{[" or re.match(r"\s*\w+\(", text)):
            # 2.69.0: … or as Python or JSON in a code block. Python only for an open app's tools (their names are no words
            # of a program), JSON also for tools that only look. A code example is never taken for a call to something else.
            found, before = textcalls.find(text, {**{t.name: t.parameters for t in tools if not t.changes and "```json" in text}, **apps})
            for name, args in found:
                calls.append({"id": new_id("call_"), "name": name, "arguments": args})
            if calls:
                text = before
                self._last_native = None
                self.stats["written_calls"] = int(self.stats.get("written_calls") or 0) + len(calls)
                self.emit("text_replace", text=_lead + text)
        if not tools and "<tool_call>" in text:   # asked for a final answer but it still tried to call tools
            text = TEXT_TOOLCALL.sub("", text).strip()
            self.emit("text_replace", text=_lead + text)
        if end.get("finish_reason") == "repeat" and not calls:          # 2.64.0: it began to say the same thing again and again (loops.py)
            self.stats["repeats"] = int(self.stats.get("repeats") or 0) + 1
            if not is_cloud(self.model_id) and "<tool_call>" not in text:
                text = end.get("content") or ""
                self.emit("text_replace", text=_lead + text)
            if len(text.strip()) < 80 and not calls and self.stats["repeats"] < 3:
                self.status("It began to repeat itself; asking again…")
                self.emit("text_replace", text=_lead)
                return await self.stream_text(messages + [{"role": "user", "content": "(From the app) Your last try only repeated itself and was cut. Answer briefly, in other words."}],
                                              tools, final=final, max_tokens=max_tokens, _no_think=True, _room=_room, _lead=_lead, _part=_part)
            self.note("The model began to say the same thing again and again; its reply was cut there.")
        cut = end.get("finish_reason") == "length"
        room = int(_room or max_tokens or self.max_reply)
        if cut and not _room and any(isinstance(c.get("arguments"), dict) and "_unparsed" in c["arguments"]
                                     for c in calls):
            # 2.47.0: a tool call cut off in the middle of its arguments (a whole file in one write_file call)
            # cannot be run: it is written again with room for it, and without thinking a second time
            bigger = min(32768, max(room * 3, room + 2048))
            self.note(f"A tool call was cut off by the reply's length limit ({room:,} tokens); it is written again "
                      f"with room for {bigger:,}.")
            if buffer:
                self.emit("text_replace", text=_lead)
            return await self.stream_text(messages, tools, final=final, max_tokens=max_tokens, _no_think=True,
                                          _room=bigger, _lead=_lead, _part=_part)
        if not calls and not text.strip() and thinking and not _no_think and (cut or thought):
            # it thought (until the limit, or until it stopped) and wrote nothing: once more, straight to the answer
            self.status("It thought without answering; asking again without thinking…")
            return await self.stream_text(messages, tools, _no_think=True, **again)
        whole = _lead + text
        more = int(self.db.setting("continue_replies", 3) or 0)
        if cut and not calls and text.strip() and _part < more:
            # 2.47.0: the reply reached its room before it was finished: it goes on where it stopped
            self.status(f"The reply reached its length limit; continuing it ({_part + 1} of {more})…")
            self.stats["continued"] = int(self.stats.get("continued") or 0) + 1
            return await self.stream_text(
                messages + [{"role": "assistant", "content": text}, {"role": "user", "content": CONTINUE_RULE}],
                tools, final=final, max_tokens=max_tokens, _no_think=True, _room=_room, _lead=whole,
                _part=_part + 1)
        if whole.strip():
            self.steps.append({"type": "text", "text": whole})
            self.text = [whole] if final or not calls else self.text
        if cut and not calls:
            self.note(f"The reply reached its length limit ({room:,} tokens"
                      + (f", after being continued {_part} time{'s' if _part != 1 else ''}" if _part else "")
                      + "). Raise 'Reply length' in this chat's limits for longer answers.")
        return whole, calls

    def spent(self, what, seconds):
        """Add to the account of where this reply's time went (stats.time: seconds per kind of work)."""
        if seconds and seconds > 0:
            t = self.stats.setdefault("time", {})
            t[what] = round(float(t.get(what) or 0) + float(seconds), 1)

    def _count(self, end):
        timings = (end or {}).get("timings") or {}
        self.spent("reading", float(timings.get("prompt_ms") or 0) / 1000)
        self.spent("writing", float(timings.get("predicted_ms") or 0) / 1000)
        prep = float(getattr(self.server, "prep_seconds", 0) or 0)
        if prep > float(getattr(self, "_prep_seen", prep)):
            self.spent("instructions", prep - self._prep_seen)       # read once and saved (LLM.prepare)
            tokens = int(getattr(self.server, "prep_tokens", 0) or 0)
            self.stats["instructions_tokens"] = int(self.stats.get("instructions_tokens") or 0) + max(
                0, tokens - int(getattr(self, "_prep_tokens_seen", 0)))
        self._prep_seen, self._prep_tokens_seen = prep, int(getattr(self.server, "prep_tokens", 0) or 0)
        if timings.get("online"):
            self.stats["cost"] = round(float(self.stats.get("cost") or 0) + float(timings.get("cost") or 0), 6)
            if timings.get("cost_estimated"):
                self.stats["cost_estimated"] = True
        self.stats["prompt_tokens"] += int(timings.get("prompt_n") or 0)
        self.stats["cached_tokens"] += int(timings.get("cache_n") or 0)   # reused from the model's cache, not re-read
        size = int(timings.get("prompt_n") or 0) + int(timings.get("cache_n") or 0)   # this call's whole prompt
        if size:
            self.stats.setdefault("first_prompt", size)       # system prompt + tools + the request (forecaster)
            self.stats["peak_prompt"] = max(size, int(self.stats.get("peak_prompt") or 0))
        if timings.get("prompt_per_second") and int(timings.get("prompt_n") or 0) >= 8:
            self.stats["read_tps"] = round(timings["prompt_per_second"], 1)
        self.stats["output_tokens"] += int(timings.get("predicted_n") or 0)
        if timings.get("predicted_per_second"):
            self.stats["tokens_per_second"] = round(timings["predicted_per_second"], 1)

    async def complete(self, messages, **kw):
        await self.before_model_call(messages)
        kw.setdefault("on_status", self.status)
        self.stats["model_calls"] += 1
        try:
            out = await self.app.llm.complete(messages, server=self.server, **kw)
        except CloudError as exc:
            if not (self.auto and is_cloud(self.model_id)):
                raise
            await self.switch_to_local(f"the online model failed ({str(exc)[:160]})")
            out = await self.app.llm.complete(messages, server=self.server, **kw)
        except (LLMTimeout, LLMUnreachable) as exc:
            if is_cloud(self.model_id):
                raise
            await self.recover_model(exc)
            try:
                out = await self.app.llm.complete(messages, server=self.server, **kw)
            except (LLMTimeout, LLMUnreachable) as again:
                raise self.gave_up(again) from again
        self._count(out)
        return out

    async def snapshot_first(self, tool):
        """2.32.0 (KimiOS 0.11.0): before the first change an unattended or auto-approved reply makes (and before
        anything that deletes or overwrites), a snapshot of the home folder, so it can be undone in Activity. Once
        per reply; never stops the work."""
        if getattr(self, "_snapshot_tried", False) or "snapshot" in tool.name or \
                not self.db.setting("snapshot_before_changes", True):
            return
        self._snapshot_tried = True
        from . import undo
        if not undo.available():
            return
        reason = f"before {tool.label or tool.name} in “{(self.chat.get('title') or 'a chat')[:60]}”"
        snap = await undo.take(reason)
        if snap and not snap.get("recent"):
            self.steps.append({"type": "snapshot", "id": snap["id"], "reason": reason})
            self.note(f"A snapshot of your home folder was taken first ({snap['id']}): Activity → Undo shows what "
                      "changed since and puts files back.")

    async def run_tool(self, call, ctx=None):
        """Run one tool call and return what the model is given back. ctx (2.49.0): a context of its own when
        several calls of one reply run at the same time, so that what each tool reports stays with its own step."""
        ctx = ctx or self.ctx
        if self.kit is not None and call["name"] == "act":
            call, said = self.unwrap(call)
            if said:
                return said
        # `save_to` (2.19.0) is the app's, not the tool's: taken off before the call is checked
        args = call["arguments"] if isinstance(call["arguments"], dict) else {}
        save_to = args.pop("save_to", None) if "save_to" not in self.params_of(call["name"]) else None
        # the call is checked against the tool's own parameters first (2.16.0): what is plainly meant is
        # repaired, what cannot be is not run and the model is told exactly what to change
        fixed = toolcheck.repair(self.tool_map, call["name"], call["arguments"])
        call["name"], call["arguments"] = fixed["name"], fixed["args"]
        tool = self.tool_map.get(call["name"])
        step = {"type": "tool", "id": call["id"], "name": call["name"], "arguments": call["arguments"],
                "label": tool.label if tool else call["name"]}
        self.steps.append(step)
        described = tool.describe_call(call["arguments"]) if tool else ""
        self.emit("tool_call", call={**step, "description": described})
        self.app.jobs.trail(self.job["id"], f"{step['label']}: {described}" if described else step["label"], "step",
                            tool=call["name"])
        ctx.notes["call_id"] = call["id"]            # what the tool reports is shown inside this step
        ctx.notes.pop("log", None)
        blocked = self.guard.check(call["name"], call["arguments"]) if tool else None
        if blocked:
            result, ok = blocked, False
            step["blocked"] = True
        elif fixed["error"]:
            result, ok = fixed["error"], False
        else:
            try:
                if call["name"] != "use_connector_tool" and not await self.approve(
                        tool, call["arguments"], tool.describe_call(call["arguments"])):
                    raise ToolDenied("The user declined this action.")
                if tool.changes and (tool.destructive or (self.auto_approve and tool.group in SNAPSHOT_GROUPS)):
                    await self.snapshot_first(tool)  # 2.32.0: KimiOS keeps the home folder as it was first
                if tool.group == "vision" and is_cloud(self.model_id):
                    self.private.add("files")        # the tool sends the picture itself: ask first
                    await self.before_model_call([])
                self.app.jobs.progress(self.job["id"], f"{tool.label or tool.name}")
                ctx.notes.pop("media", None)
                # a picture made on this computer needs memory: this turn's text model is given back meanwhile
                # (it is unloaded only if the image model does not fit beside it) and taken again afterwards
                lend = bool(self.model_id) and not is_cloud(self.model_id) and (
                    (tool.group == "images" and self.app.images.local_default())
                    or (tool.name == "generate_music" and self.app.sound.local_music())
                    or (tool.name == "make_video" and self.app.images.local_default())
                    or (tool.name == "generate_video_clip" and self.app.video.can()["clip_local"]))
                if lend:
                    await self.drop_model()
                try:
                    result = await tool.func(ctx, **(call["arguments"] or {}))
                finally:
                    if lend:
                        await self.hold_model()
                ok = True
                if getattr(self, "_routine_call", False):         # the call that offered the routine itself
                    self._routine_call = False
                elif tool.changes and getattr(self, "routine_candidate", None) and not getattr(self, "routine_spoiled", None):
                    self.routine_spoiled = tool.label or tool.name    # 2.53.0: the program was not the whole run
                made = ctx.notes.pop("media", None)
                if made:                             # pictures the tool made: the chat shows them in the step
                    step["media"] = made
                if tool.group in ("files", "vision", "python"):
                    self.private.add("files")
                if call["name"] in PRIVATE_MEMORY_TOOLS:
                    self.private.add(PRIVATE_MEMORY_TOOLS[call["name"]])
            except ToolDenied as exc:
                result, ok = str(exc), False
                step["declined"] = True
            except (ToolError, ValueError, FileNotFoundError, PermissionError, ConnectionError, KeyError) as exc:
                result, ok = f"Error: {exc}", False
            except TypeError as exc:
                result, ok = f"Error: wrong arguments ({exc})", False
            except Exception as exc:
                result, ok = f"Error: {type(exc).__name__}: {str(exc)[:400]}", False
        result = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False, default=str)
        if fixed["notes"] and not fixed["error"]:         # the model sees the right form of its call once
            result += "\n(Note from the app about your call: " + " ".join(fixed["notes"]) + ")"
            step["repaired"] = fixed["notes"]
        log = ctx.notes.pop("log", None)
        if log:                                           # what the tool said it was doing, kept with the step
            step["trail"] = log
        ctx.notes.pop("call_id", None)
        self.app.jobs.trail(self.job["id"], ("Done: " if ok else "Did not work: ") + step["label"]
                            + ("" if ok else " (" + result.splitlines()[0][:200] + ")" if result else ""), "note", ok=ok)
        # what the tripwire needs to know (2.20.0): a decline, a web page, a service, a tool that is not in the kit
        wanted = call["name"] if (not tool and self.fast and call["name"] in builtin_tool_names()) else None
        self.guard.record(call["name"], call["arguments"], ok, result, blocked=bool(blocked),
                          changed=bool(ok and tool and (tool.changes or call["name"] == "use_connector_tool")),
                          # a path outside the folders is refused as ToolDenied too: only your "no" is a decline
                          declined=bool(step.get("declined")) and "declined" in result.lower(),
                          world=bool(tool and tool.group in ("web", "browser", "browsing")),
                          connector=bool(tool and ((tool.source or "").startswith("connector:")
                                                   or call["name"] == "use_connector_tool")),
                          wanted=wanted)
        if self.guard.advice:                             # the second failure of the same kind: say so with the result
            result, self.guard.advice = f"{result}\n{self.guard.advice}", None
        limit = self.result_limit()
        kept = None
        if ok and save_to:                                # the whole result, written by the app, not retyped
            try:
                kept = self.keep_result(result, save_to)
                result = (f"Saved the whole result ({len(result):,} characters) to {kept}. Read it with read_file "
                          f"or work on it with run_python; it begins:\n" + result[:min(1500, limit)])
            except (ToolError, ToolDenied, OSError) as exc:
                result += f"\n(Note from the app: it could not be saved to {save_to}: {exc})"
        elif ok and len(result) > limit:                  # too long to read whole: kept whole in a file
            try:
                kept = self.keep_result(result, None, call["name"])
                result = (result[:limit] + f"\n…(trimmed; {len(result) - limit:,} more characters. The whole result "
                          f"is in {kept}: read parts of it with read_file, or process it with run_python, instead "
                          "of calling the tool again)")
            except (ToolError, ToolDenied, OSError):
                kept = None
        shown = result[:4000]
        if kept:
            step["saved"] = str(kept)
            if len(result) > 4000:                        # the chat's step says where the whole of it is too
                shown = result[:3400] + f"\n…(the whole result is in {kept})"
        step.update(ok=ok, result=shown)
        self.emit("tool_result", call_id=call["id"], ok=ok, result=shown, declined=step.get("declined", False),
                  blocked=bool(blocked), media=step.get("media"), trail=step.get("trail"), saved=step.get("saved"))
        if self.guard.tripped and not self.flagged:       # stopped by the app (2.20.0): said to the planner now
            self.flag_failure("app", **self.guard.tripped)
        if len(result) > limit:
            result = result[:limit] + f"\n…(trimmed; {len(result) - limit:,} more characters)"
        return result

    def params_of(self, name):
        tool = self.tool_map.get(name)
        return ((tool.parameters or {}).get("properties") or {}) if tool else {}

    # ------------------------------------------------------------------ fail fast (2.20.0)
    def flag_failure(self, by, *, reason, error="", tool=None, wanted=None, need=None, tried="", detail="", **kw):
        """This agent of a run cannot finish. The entry goes to the run's register now (the planner is woken by
        it), and the turn ends without another model call (fast_end). `by`: "agent" (report_failure) or "app"
        (a tripwire)."""
        if self.flagged:
            return self.flagged
        from . import recovery
        fails = recovery.tool_failures(self.steps)
        kind = kw.get("class") or recovery.declared_class(need, error)
        if not wanted and need == "tool":     # the tool it names, or one of the group it names
            words = set(re.findall(r"[a-z_]+", f"{detail} {error}".lower()))
            names = builtin_tool_names()
            wanted = next((w for w in words if w in names), None) or next(
                (n for g, n in GROUP_EXAMPLE.items() if g in words), None)
        entry = {"by": by, "class": kind, "reason": " ".join(str(reason).split())[:300],
                 "tool": tool, "error": " ".join(str(error or "").split())[:300], "wanted": wanted,
                 "need": need, "tried": " ".join(str(tried or "").split())[:400],
                 "detail": " ".join(str(detail or "").split())[:300],
                 "failures": [{k: f.get(k) for k in ("tool", "error", "times")} for f in fails[:4]],
                 # an agent that gave up while nothing outside it was missing and no error had come twice may
                 # have been able to fix it itself: counted, so the balance can be judged (measures)
                 "early": by == "agent" and need in (None, "other", "more_time")
                 and all((f.get("times") or 1) < 2 for f in fails) and not any(f.get("declined") for f in fails),
                 "mono": time.monotonic(), "at": now()}
        self.flagged = entry
        self.guard.stop_reason = self.guard.stop_reason or entry["reason"]
        self.note(("Reported to the planner that it cannot finish: " if by == "agent" else
                   "The app stopped the agent at once: ") + entry["reason"])
        team = self.app.team_of_chat.get(self.chat["id"])
        if team:
            team[0].flag(team[1], entry)
        return entry

    def fast_end(self):
        """The reply of an agent that stopped fast, written by code (no model call): why, what it tried, what it
        needs, what it did get done, and a handoff for the next agent."""
        e = self.flagged or {}
        done = [s for s in self.steps if s.get("type") == "tool" and s.get("ok") and s.get("name") not in
                ("report_failure", "team_board")]
        did = "; ".join(dict.fromkeys(s.get("label") or s["name"] for s in done))[:500] or "nothing usable"
        files = [s.get("saved") or (s.get("arguments") or {}).get("path") for s in done
                 if s.get("saved") or s.get("name") in ("write_file", "edit_file")]
        files = [str(f) for f in files if f][:8]
        failed = "; ".join(f"{f['tool']}" + (f" ×{f['times']}" if (f.get("times") or 1) > 1 else "") + f": {f['error'][:140]}"
                           for f in e.get("failures") or []) or e.get("error") or ""
        from .recovery import NEEDS
        need = NEEDS.get(e.get("need")) or ""
        lines = [("I stopped and reported it to the planner: " if e.get("by") == "agent" else
                  "The app stopped me at once: ") + (e.get("reason") or "it could not be finished") + "."]
        if e.get("tried"):
            lines.append(f"Tried: {e['tried']}")
        if e.get("error"):
            lines.append(f"Error: {e['error']}")
        if need or e.get("detail"):
            lines.append("Needed: " + ", ".join(x for x in (need, e.get("detail")) if x))
        lines.append(f"Done before that: {did}" + (f" (files: {', '.join(files)})" if files else ""))
        if any("## Handoff" in str(m.get("content")) for m in (getattr(self, "loop_messages", None) or [])
               if m.get("role") == "user"):
            lines.append(f"\n## Handoff\nDone: {did}\nFound: {e.get('reason') or 'it could not be finished'}\n"
                         f"Failed: {failed or 'see above'}\nNext: " + (f"give it {need}" if need else
                                                                      "go another way than this one"))
        text = "\n".join(lines)
        self.steps.append({"type": "text", "text": text})
        self.text = [text]
        self.emit("token", text=text)
        self.status("Stopped early: the planner decides what happens next")

    def results_folder(self):
        """Where long tool results are kept: the run's team folder for an agent of a run, else the chat's folder."""
        team = self.app.team_of_chat.get(self.chat["id"])
        base = Path(team[0].dir) if team else self.workspace
        folder = base / "tool-results"
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def keep_result(self, text, path=None, tool=""):
        """Write a tool's whole result to a file and return its path: `path` as the model gave it (relative to its
        main folder; a run's agent's relative path, with or without "team/", lands in the team folder), or a new
        file in the results folder."""
        team = self.app.team_of_chat.get(self.chat["id"])
        if path:
            rel = Path(str(path).strip().strip('"'))
            if team and not rel.is_absolute():
                dest = team[0].expected_path(str(rel))
            else:
                dest = self.ctx.resolve(rel, write=True)
            dest = self.ctx.resolve(dest, write=True)
        else:
            self.kept = getattr(self, "kept", 0) + 1
            slug = re.sub(r"[^a-z0-9]+", "-", tool.lower()).strip("-")[:40] or "result"
            dest = self.results_folder() / f"{time.strftime('%H%M%S')}-{self.kept:02d}-{slug}.txt"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text, encoding="utf-8")
        self.emit("file_changed", path=str(dest), action="written")
        return dest

    def bridge_pool(self):
        """The tools code may call (kimilm.call): the connected services' tools and, since 2.49.0, this agent's own
        look-ups (LOOKUPS: web_search, web_fetch, weather, reading files). A model that wrote one program to look
        three things up was told "There is no tool called 'web_search'" and fell back to one turn per look-up."""
        return [t for t in list(self.tool_map.values()) + list(getattr(self, "connector_index", None) or [])
                if (t.source or "").startswith("connector:") or (t.name in LOOKUPS and t.source == "builtin")]

    async def bridge_call(self, name, arguments):
        """A connected service's tool, called by code that run_python runs (kimilm.call): the same tools, the same
        approvals as a call by the agent itself; written in the task's trail and shown in the step."""
        pool = {t.name: t for t in self.bridge_pool()}
        if not pool:
            raise ToolError("This agent has no tools that code may call")
        # code names a tool as the service does ("list_items"); inside KimiLM it carries the service's prefix
        plain = [k for k in pool if k.endswith("__" + name)]
        if name not in pool and len(plain) == 1:
            name = plain[0]
        fixed = toolcheck.repair(pool, name, arguments if isinstance(arguments, dict) else {})
        if fixed["error"]:
            raise ToolError(fixed["error"])
        tool = pool[fixed["name"]]
        if not await self.approve(tool, fixed["args"], tool.describe_call(fixed["args"])):
            raise ToolDenied("The user declined this action.")
        self.ctx.progress(f"From the code: {tool.label or tool.name}")
        self.app.jobs.trail(self.job["id"], f"From code: {tool.label or tool.name}", "note")
        # several calls may arrive at once (kimilm.call_many): each look-up gets notes of its own
        result = await tool.func(self.own_ctx() if tool.name in LOOKUPS else self.ctx, **fixed["args"])
        return result if isinstance(result, str) else json.dumps(result, ensure_ascii=False, default=str)

    def bridge_tools(self):
        """The tools code may call, by the names the services give them (with the prefix only where two
        services use the same name)."""
        tools = self.bridge_pool()
        short = [t.name.rsplit("__", 1)[-1] for t in tools]
        return {(s if short.count(s) == 1 else t.name): t.description[:300] for s, t in zip(short, tools)}

    def missing_outputs(self):
        """The files this agent's step must leave that are not there yet (asked at most twice per turn)."""
        team = self.app.team_of_chat.get(self.chat["id"])
        if not team or getattr(self, "reminded", 0) >= 2:
            return []
        orch, task_id = team
        t = orch.tasks.get(task_id)
        if not t or not t.get("expects"):
            return []
        return [str(orch.expected_path(n)) for n in t["expects"] if not orch.has_output(n)]

    def wants_team(self):
        """Should the planner look at this request? Cheap filter first; the planner can still say 'direct'."""
        payload = self.job.get("payload") or {}
        if payload.get("sub_team"):           # 2.31.0: a step of a plan given to a sub-planner
            return int(payload.get("team_depth") or 1) <= int(self.db.setting("max_team_depth", 2) or 0)
        if self.chat.get("parent_chat_id") or "delegate" not in self.tool_map or \
                (self.job.get("payload") or {}).get("no_team"):
            return False
        mode = self.db.setting("team_mode", "auto")
        return mode == "always" or (mode == "auto" and looks_multistep(self.last_user_text()))

    async def wait_if_paused(self):
        """Paused by the user or the planner: give the model back and wait (the time does not count)."""
        p = self.app.pauses.get(self.chat["id"])
        if not p or p["event"].is_set():
            return
        reason = p.get("reason") or "paused"
        began = time.monotonic()
        self.note(f"Paused: {reason}.")
        self.status(f"Paused: {reason}")
        await self.drop_model()
        await p["event"].wait()
        self.guard.deadline += time.monotonic() - began
        self.note("Resumed.")
        await self.hold_model()

    async def continue_run(self, messages):
        """This turn continues a run that was stopped or cut off (the Resume button, or automatically when the
        app starts): no new plan, accepted steps are kept, the rest runs. True when it did."""
        run_id = (self.job.get("payload") or {}).get("resume_run")
        row = self.db.get("runs", run_id) if run_id else None
        if not row or not (row.get("state") or {}).get("tasks") or row.get("kind") == "mission":
            return False
        orch = Orchestra.restore(self, row, fit=self.run_fit)
        try:
            await orch.drive(messages)
            await orch.final(messages)
        finally:
            orch.close()
        return True

    async def run_orchestra(self):
        """Team harnesses and the composer's team builder: the planner always runs a team."""
        spec = [dict(a) for a in (self.job.get("payload", {}).get("team") or []) if a.get("name")]
        await self.hold_model()
        self.new_ctx()
        messages = await self.base_messages([])
        if await self.continue_run(messages):
            return
        orch = Orchestra(self, roster=spec or None, fit=self.run_fit)
        if spec and all((a.get("task") or "").strip() for a in spec):
            orch.preset([{"id": f"t{i}", "name": a["name"], "agent": a["name"], "goal": a["task"],
                          "harness": a.get("harness"), "model": a.get("model"), "limits": a.get("limits"),
                          "role": a.get("role")} for i, a in enumerate(spec, 1)])
            orch.logline(f"Your team: {len(orch.tasks)} agents with their own tasks.")
        else:
            await orch.plan(messages, allow_direct=False)
        try:
            await orch.drive(messages)
            await orch.final(messages)
        finally:
            orch.close()

    async def run_mission(self):
        """A long-running task. A chat has at most one open task: a new message in the chat (an answer to the
        planner's question, a new instruction, or Continue) carries on with it instead of starting again."""
        from .missions import Mission, open_mission
        await self.hold_model()
        self.new_ctx()
        messages = await self.base_messages([])
        row = open_mission(self.app, self.chat["id"])
        if row:
            mission = Mission.restore(self, row, fit=self.run_fit)
            mission.came_back((self.job.get("payload") or {}).get("resume_run") == row["id"])
        else:
            mission = Mission(self, setup=(self.job.get("payload") or {}).get("mission"), fit=self.run_fit)
        try:
            await mission.drive(messages)
            await mission.final(messages)
        finally:
            mission.close()

    async def run_roundtable(self):
        """A discussion the app runs turn by turn (2.46.0, roundtable.py). A chat has one table: a new message
        goes on with it (the host speaking), as a stopped or cut-off one goes on where it was."""
        from .roundtable import Roundtable
        await self.hold_model()
        self.new_ctx()
        await Roundtable(self).run()

    async def agent_loop(self, messages, tools, max_steps):
        use_json = self.harness.get("tool_mode") == "json"
        self.loop_messages = messages
        for step in range(max_steps):
            if self.flagged:                      # 2.20.0: reported or stopped by the app: no write-up by the model
                return self.fast_end()
            await self.wait_if_paused()
            self.take_steer(messages)
            reason = self.guard.should_stop()
            if self.guard.tripped and not self.flagged:     # it went round in circles
                self.flag_failure("app", **self.guard.tripped)
            if self.flagged:
                return self.fast_end()
            if reason and step < max_steps - 1 and await self.unstick(messages, reason):
                reason = None
            if reason:
                return await self.write_up(messages, reason)
            if use_json:
                calls, done = await self.json_decide(messages, tools)
                if done:
                    await self.stream_text(messages, None)
                    return
                text = ""
            else:
                try:
                    text, calls = await self.stream_text(messages, tools, final=True)
                except LLMError as exc:
                    if isinstance(exc, (LLMTimeout, LLMUnreachable, LLMContextFull)):
                        raise
                    if "tool" in str(exc).lower() or "500" in str(exc):
                        self.status("This model's template has no native tool calling; switching to JSON mode")
                        use_json = True
                        continue
                    raise
            if not calls:
                if self.take_steer(messages):     # a follow-up arrived while it was answering: carry on
                    messages.insert(len(messages) - 1, {"role": "assistant", "content": text or "(working)"})
                    continue
                if not (text or "").strip() and not getattr(self, "asked_result", False) and step < max_steps - 1:
                    # 2.47.0: it ended after its tool calls without a word. Its reply would have been whatever it
                    # said before its last tool call ("I will write the file now"), which a planner then read as
                    # the result. It is asked once for the result; what is kept is only what it writes now.
                    self.asked_result = True
                    self.text = []
                    messages.append({"role": "user", "content": ASK_RESULT})
                    self.note("The agent stopped without a result, so the app asked it for one.")
                    continue
                empty = self.unproven(text)
                if empty and step < max_steps - 2 and getattr(self, "told_unproven", 0) < 2:
                    # 2.69.0: it tells of a simulation that never ran. Said once or twice; then the reply says so itself.
                    self.told_unproven = getattr(self, "told_unproven", 0) + 1
                    self.text = []
                    self.emit("text_replace", text="")
                    messages.append({"role": "assistant", "content": (text or "")[:1500]})
                    messages.append({"role": "user", "content": (
                        f"(From the app) You have not used any tool of {empty} yet, so nothing was made or measured there, and what you wrote about results is not true. "
                        "Make the tool call now, as a real call and not as text. " + ("Start with `find` or `open`: a ready-made example that is close is the best start. " if {"find", "open"} & set(self.tool_map) else "")
                        + "If my request needs no tool, answer it without saying that you made, ran or measured something.")})
                    self.note(f"It described results without using {empty}, so the app sent it back to do the work.")
                    continue
                if empty:
                    note = f"\n\n**Nothing was run in {empty} for this answer.** The numbers above are the model's own guess. A stronger model may manage it: choose one below and press Retry."
                    self.emit("token", text=note)
                    self.text = [(text or "") + note]
                doubt = self.second_thought(text) if step < max_steps - 2 and not empty else None
                if doubt:                         # 2.71.0: its answer does not follow from what happened, or is the last one again
                    self.text = []
                    self.emit("text_replace", text="")
                    messages.append({"role": "assistant", "content": (text or "")[:1500]})
                    messages.append({"role": "user", "content": "(From the app) " + doubt[1]})
                    self.note(doubt[0])
                    continue
                missing = self.missing_outputs() if step < max_steps - 2 else []
                if missing:                       # 2.19.0: said now, not after the round
                    self.reminded = getattr(self, "reminded", 0) + 1
                    messages.append({"role": "assistant", "content": text or ""})
                    messages.append({"role": "user", "content":
                                     "(From the app) Not finished: these files your task must leave are not there:\n"
                                     + "\n".join(f"- {m}" for m in missing) + "\nWrite each one now at exactly that "
                                     "path (write_file, run_python, or save_to on the tool call that gives its "
                                     "content), then finish."})
                    self.note(f"Reminded the agent of {len(missing)} missing file(s).")
                    continue
                return
            messages.append({"role": "assistant", "content": text or "", "_native": self._last_native,
                             "tool_calls": [{"id": c["id"], "type": "function",
                                             "function": {"name": c["name"], "arguments": json.dumps(c["arguments"])}}
                                            for c in calls]})
            if self.together(calls):
                # 2.49.0: look-ups that do not depend on each other run at the same time: the wait is the
                # slowest one's, not the sum, and the model reads all the answers in its next reply
                self.status(f"Running {len(calls)} look-ups at the same time…")
                self.ctx.notes.setdefault("searches", [])
                began = time.monotonic()
                results = await asyncio.gather(*(self.run_tool(c, self.own_ctx()) for c in calls))
                self.spent("tools", time.monotonic() - began)
                self.stats["at_once"] = int(self.stats.get("at_once") or 0) + len(calls)
                for call, result in zip(calls, results):
                    messages.append({"role": "tool", "tool_call_id": call["id"], "content": result})
                calls = []
            for call in calls:
                if self.flagged:                  # the calls after a stop are not made
                    messages.append({"role": "tool", "tool_call_id": call["id"], "content": "Not run: you stopped."})
                    continue
                began = time.monotonic()
                result = await self.run_tool(call)
                self.spent("tools", time.monotonic() - began)
                messages.append({"role": "tool", "tool_call_id": call["id"], "content": result})
            if any(s.get("name") == "use_app" for s in self.steps[-8:] if s.get("type") == "tool"):
                self.new_tools(tools)
            nudge = self.guard.nudge()
            if nudge:
                self.note("The agent was not making progress, so the app asked it to change approach.")
                messages.append({"role": "user", "content": nudge})
        if self.flagged:
            return self.fast_end()
        await self.write_up(messages, f"it used all {max_steps} steps this harness allows")

    def second_thought(self, text):
        """2.71.0: once per reply, something code can see is wrong with an answer before the user gets it: (what the user
        reads, what the model is told), or None. It says that all is well after its last program failed; or it is word for
        word the answer the user already had and wrote back about."""
        if getattr(self, "thought_twice", False) or self.kit is not None or not self.db.setting("reasoning_rules", True):
            return None
        error, out = reason_.contradiction(self.steps, text), None
        if error:
            out = ("Its answer did not mention that its last program failed, so the app asked it to look again.",
                   f"Your last program failed ({error[:240]}), and your answer does not say so. Those two do not fit together. Either "
                   "fix the cause and run it again, or answer with what really happened: what works, what does not, and why.")
        else:
            rows = [m for m in self.history() if m["role"] in ("user", "assistant")]
            earlier = next((m["content"].split("\n\n(Tools used:")[0] for m in reversed(rows) if m["role"] == "assistant" and isinstance(m["content"], str)), "")
            if reason_.said_before(text, earlier, self.last_user_text()):
                out = ("It was about to give the same answer again, so the app asked it to look again.",
                       "This is word for word the answer I already had, and I wrote back because it did not settle the matter. Read my "
                       "last message again: what do I say that your answer does not take in? You may be wrong about something: name "
                       "what you assumed, check it, and answer that.")
        self.thought_twice = bool(out)
        return out

    def unproven(self, text):
        """2.69.0: the name of the open app when this chat works in one, the reply tells what it did or found there, and
        none of the app's tools was used since the request."""
        mine = {t.name for t in self.tool_map.values() if t.group == "open_app" and t.name != "use_app"}
        if not mine or any(s.get("type") == "tool" and s.get("name") in mine for s in self.steps) or not textcalls.claims(text):
            return ""
        return self.app.apps.linked_name(self.chat["id"])

    def new_tools(self, tools):
        """An app was opened in the middle of a reply (use_app): its tools are there from the next step."""
        for t in self.app.apps.helper_tools(self.chat["id"]):
            if t.name not in self.tool_map:
                self.tool_map[t.name] = t
                tools.append(t)

    def together(self, calls):
        """May these calls of one reply run at the same time? Only look-ups that keep nothing between calls and
        change nothing (LOOKUPS: a search, a page, the weather, a file read), all of them, and more than one."""
        if len(calls) < 2 or self.flagged or not self.db.setting("parallel_tool_calls", True):
            return False
        return all(c.get("name") in LOOKUPS and c.get("name") in self.tool_map
                   and isinstance(c.get("arguments"), dict) and "_unparsed" not in c["arguments"] for c in calls)

    def own_ctx(self):
        """The tool context for one of several calls that run together: the same chat, folders and approvals, and
        its own notes, so that progress lines land in the right step (lists such as the searches are shared)."""
        import dataclasses
        notes = {k: v for k, v in self.ctx.notes.items() if k not in ("call_id", "log", "media")}
        return dataclasses.replace(self.ctx, notes=notes)

    async def unstick(self, messages, reason):
        """2.64.0: the way out of a circle, once per reply. The model is told what goes round and to leave that way; on a
        computer with a better model for this kind of work (by its tests, else a stronger one that is quick enough) that
        one goes on. False when there is no second chance: the reply then says what it has and what it needs."""
        if not self.guard.looping or getattr(self, "unstuck", False) or self.fast or time.monotonic() > self.guard.deadline - 0.15 * self.guard.minutes * 60:
            return False
        self.unstuck = True
        tried = list(dict.fromkeys(f"{s.get('label') or s['name']}" + ("" if s.get("ok") else " (did not work)") for s in self.steps if s.get("type") == "tool"))[-6:]
        self.guard.fresh_start()
        other, why = (None, "") if self.voice is not None or self.limits.get("tools") else self.other_model()
        if other:
            name = (self.app.models.get_any(other) or {}).get("name") or other
            await self.drop_model()
            self.model_id = other
            await self.hold_model()
            self.record_effective()
            self.note(f"It was stuck ({reason}). {name} goes on from here{': ' + why if why else ''}.")
        else:
            self.note(f"It was stuck ({reason}), so the app sent it another way.")
        messages.append({"role": "user", "content": (
            f"(From the app) Stop: {reason}. Tried so far: {'; '.join(tried) or 'nothing that helped'}. Doing it again gives the same. Thought: what do you know for certain, from "
            "a result you have seen, and what did you only assume? Reason: which assumption, if it were wrong, would explain that nothing worked? Check that one first. Logic: take a way that does "
            "not rest on it and that you have not tried: another tool, another source, a smaller part first. If what is missing "
            "is something only I can give, ask me for that one thing and stop.")})
        return True

    def other_model(self):
        """A model on this computer that has a better chance: it did this kind of work better in its tests, or it is
        clearly stronger and writes fast enough to be waited for."""
        if not self.model_id or is_cloud(self.model_id) or not self.db.setting("escalate_models", True) or self.chat.get("origin") == "eval" or self.vision:
            return None, ""
        from .abilities import suited
        mid, why = suited(self.app, self.last_user_text(), self.model_id)
        if mid and not is_cloud(mid):
            return mid, why
        rows = {c["id"]: c for c in self.app.router.local()}
        mine = (rows.get(self.model_id) or {}).get("strength", 0)
        better = [c for c in rows.values() if c["strength"] >= mine + 0.4 and self.app.forecaster.speeds(c["id"])[1] >= 2 and c["id"] != self.model_id]
        return (max(better, key=lambda c: c["strength"])["id"], "it is a stronger model") if better else (None, "")

    async def write_up(self, messages, reason):
        self.wrote_up = True                      # run_planner: this is the answer, it is not asked for again
        self.status("Writing up what was found…")
        self.note(f"Stopped using tools because {reason}.")
        messages.append({"role": "user", "content": f"Stop using tools now ({reason}). In two or three short spoken sentences: what you found or did, what stopped you, and the one thing you need from me or suggest instead."
                         if self.kit is not None else f"Stop using tools now ({reason}). Using only what you have "
                                                     "already found, tell me: what you did, what you found (with "
                                                     "sources/files), and what is still missing or could not be done."})
        self.text = []
        await self.stream_text(messages, None)

    async def json_decide(self, messages, tools):
        """Grammar-constrained decision for models without native tool calling."""
        options = [{"type": "object", "required": ["action"], "properties": {"action": {"const": "answer"}}}]
        for t in tools:
            params = t.parameters if len(json.dumps(t.parameters)) < 2500 else {"type": "object"}
            options.append({"type": "object", "required": ["action", "tool", "arguments"],
                            "properties": {"action": {"const": "use_tool"}, "tool": {"const": t.name},
                                           "arguments": params}})
        guide = ("Decide the next step. Tools:\n" + "\n".join(f"- {t.name}: {t.description[:200]}" for t in tools) +
                 "\nReply with JSON: {\"action\":\"use_tool\",\"tool\":…,\"arguments\":{…}} or {\"action\":\"answer\"}.")
        self.status("Deciding the next step…")
        out = await self.complete(messages + [{"role": "user", "content": guide}], schema={"oneOf": options},
                                  max_tokens=700)
        decision = out["json"]
        if decision.get("action") != "use_tool":
            return [], True
        call = {"id": new_id("call_"), "name": decision["tool"], "arguments": decision.get("arguments") or {}}
        messages.append({"role": "assistant", "content": json.dumps(decision)})
        result = await self.run_tool(call)
        messages.append({"role": "user", "content": f"Tool result for {call['name']}:\n{result}"})
        return [], False

    async def run_planner(self, messages, tools):
        n = int(self.harness.get("plan_max_steps") or 5)
        schema = {"type": "object", "required": ["steps"], "properties": {
            "steps": {"type": "array", "minItems": 1, "maxItems": n, "items": PLAN_SCHEMA_STEP}}}
        self.status("Making a plan…")
        # 2.50.0: the plan is made on a prompt of its own, a few lines that name the tools. Before, the plan call
        # carried the whole system prompt without the tool list: about 1,500 tokens that no other call shares
        # (the tool list follows the system prompt, so the steps' calls start differently), read and saved on
        # their own, and the plan was made without knowing the tools.
        asking = messages
        if messages and messages[0].get("role") == "system" and self.db.setting("lean_plan_prompt", True):
            own = (self.harness.get("system_prompt") or "").strip()
            asking = [{"role": "system", "content": PLAN_SYSTEM.format(
                names=", ".join(t.name for t in tools or []) or "none") + ("\n\n" + own if own else "")}] + messages[1:]
        try:
            plan = (await self.complete(
                asking + [{"role": "user", "content": f"Before doing anything, break this request into at most {n} "
                                                         "concrete steps (fewer is better; one step is fine). A "
                                                         "step is work that needs tools. Do not make steps for "
                                                         "choosing a tool, combining results or presenting them: "
                                                         "the final answer does that. Things to look up that do "
                                                         "not depend on each other are ONE step, also when I ask "
                                                         "for several agents or for things in parallel: you work "
                                                         "alone here. JSON only."}],
                schema=schema, max_tokens=600))["json"]["steps"]
        except LLMError:
            plan = [{"title": "Do the task", "detail": ""}]
        plan = distinct(plan, lambda s: f"{s['title']} {s.get('detail', '')}")        # 2.64.0: no step twice
        self.plan = [{"title": s["title"], "detail": s.get("detail", ""), "state": "todo"} for s in plan]
        self.emit("plan", steps=self.plan)
        total = int(self.limits.get("max_steps") or self.harness.get("max_steps") or 12)
        per_step = max(2, total // max(1, len(plan)))
        answered = False
        messages.append({"role": "assistant", "content": "Plan:\n" + "\n".join(
            f"{i}. {s['title']}" for i, s in enumerate(self.plan, 1))})
        for i, s in enumerate(self.plan, 1):
            if self.flagged:                      # 2.20.0: it stopped fast; its reply is already written
                return
            if self.guard.should_stop():
                s["state"] = "skipped"
                continue
            s["state"] = "doing"
            self.emit("plan", steps=self.plan, current=i - 1)
            self.steps.append({"type": "plan_step", "index": i, "title": s["title"]})
            # 2.50.0: the last step writes the answer. A separate "Give me the final answer" call after it was one
            # more reply (minutes on a slow computer) that wrote again what the steps had just said, and it was
            # sent without the tool list, so the model read the whole conversation once more.
            answers = i == len(self.plan) and not any(p["state"] == "skipped" for p in self.plan)
            if answers and len(self.plan) > 1:
                self.text = []                    # the reply is what this step writes
            messages.append({"role": "user", "content": f"Now do step {i}: {s['title']}. {s['detail']}\n" + (
                "It is the whole plan: when it is done, reply with the answer to my request (the results "
                "themselves, files created, anything left open)." if len(self.plan) == 1 else
                LAST_STEP if answers else "When this step is done, reply with a short result.")})
            await self.agent_loop(messages, tools, per_step)
            messages.append({"role": "assistant", "content": "".join(self.text)[-1500:] or "(done)"})
            s["state"] = "done"
            answered = answers and not self.guard.stop_reason and bool("".join(self.text).strip())
        self.emit("plan", steps=self.plan, current=len(self.plan))
        stopped = self.guard.stop_reason
        last = "".join(self.text).strip()
        if last and ((stopped and getattr(self, "wrote_up", False)) or len(self.plan) == 1 or answered):
            # 2.49.0: no second answer. Work that was stopped has just been written up (what was done, what was
            # found, what is missing), and a plan of one step ends with its result: asking for "the final answer"
            # after either made the model write the same thing again, a whole reply of its time.
            return
        messages.append({"role": "user", "content": ("Some steps were skipped because " + stopped + ". " if stopped else "")
                         + "Give me the final answer now: results, files created, and anything left open."})
        self.text = []
        self.steps.append({"type": "plan_step", "index": len(self.plan) + 1, "title": "Final answer"})
        await self.stream_text(messages, None)

    # ------------------------------------------------------------------ research (fixed stages, cannot loop)
    def pseudo_tool(self, name, label, args, description):
        step = {"type": "tool", "id": new_id("call_"), "name": name, "arguments": args, "label": label}
        self.steps.append(step)
        self.emit("tool_call", call={**step, "description": description})
        return step

    def pseudo_done(self, step, ok, result):
        step.update(ok=ok, result=result[:4000])
        self.emit("tool_result", call_id=step["id"], ok=ok, result=result[:4000], declined=False)

    async def run_research(self, messages):
        from .tools import web
        question = self.last_user_text()
        self.take_steer(messages)
        self.status("Planning the searches…")
        n_queries = int(self.harness.get("queries") or 4)
        try:
            plan = (await self.complete(messages + [{"role": "user", "content": (
                "Plan web research for my last message. If it can be answered from this conversation alone (for "
                "example it asks to reformat or explain earlier results) set action to 'answer'. Otherwise set action "
                f"'research' and write up to {n_queries} different search queries of 3-8 plain words each (different "
                "angles; include the organisation that publishes such information when you know it). Set want_files "
                "true if I want data, tables or documents downloaded. known_sources: full URLs of official pages you "
                "are confident exist for this topic (or none). JSON only.")}], schema=RESEARCH_PLAN, max_tokens=500,
                temperature=0.2))["json"]
        except LLMError:
            plan = {"action": "research", "queries": [question[:120]], "want_files": False, "known_sources": []}
        if plan["action"] == "answer" and self.history()[:-1]:
            self.text = []
            return await self.stream_text(messages, None)
        queries = [q for q in dict.fromkeys(q.strip() for q in plan["queries"] if q.strip())][:n_queries] or [question[:120]]
        want_files = bool(plan.get("want_files")) or bool(re.search(r"(?i)\b(download|dataset|data|csv|excel|xlsx|pdf|report|table)s?\b", question))

        # 1. search -------------------------------------------------------------
        found = {}
        for q in queries:
            step = self.pseudo_tool("web_search", "Search the web", {"query": q}, f"Search: {q}")
            self.status(f"Searching: {q}")
            try:
                rows, report = await web.search(q, 8, self.app)
            except Exception as exc:
                rows, report = [], {"engines": [f"error {type(exc).__name__}"], "dropped": 0}
            for r in rows:
                key = r["url"].split("#")[0].rstrip("/")
                if key in found:
                    found[key]["score"] += r["score"] * 0.6
                    found[key]["queries"].append(q)
                else:
                    found[key] = {**r, "queries": [q]}
            self.pseudo_done(step, bool(rows), ("\n".join(f"- {r['title']} — {r['url']}" for r in rows) or
                                                "No relevant results") + f"\n({'; '.join(report['engines'])})")
        for url in plan.get("known_sources") or []:
            if re.match(r"https?://", url) and url.rstrip("/") not in found:
                found[url.rstrip("/")] = {"title": "Known source", "url": url, "snippet": "", "score": 0.9,
                                          "queries": ["known source"]}
        if self.take_steer(messages):
            question += "\n" + messages[-1]["content"]
        # 2. rank and pick pages -------------------------------------------------
        per_host, picked = Counter(), []
        for r in sorted(found.values(), key=lambda r: -r["score"]):
            host = web.host_of(r["url"])
            if per_host[host] >= 2:
                continue
            per_host[host] += 1
            picked.append(r)
            if len(picked) >= int(self.harness.get("pages") or 6):
                break
        if not picked:
            self.note("No relevant sources were found online for this question.")
            messages.append({"role": "user", "content": (
                "Web research found no relevant sources (searches tried: " + "; ".join(queries) + "). Tell me plainly "
                "that nothing reliable was found, give what you know with a clear warning that it is unverified, and "
                "suggest where I could look (organisations, websites) or better search words.")})
            self.text = []
            return await self.stream_text(messages, None)
        # 3. read pages (in parallel) -------------------------------------------
        sem = asyncio.Semaphore(4)

        async def read(r):
            async with sem:
                step = self.pseudo_tool("web_fetch", "Read page", {"url": r["url"]}, f"Read {r['url']}")
                try:
                    page = await asyncio.wait_for(web.fetch_page(r["url"]), 60)
                except asyncio.TimeoutError:
                    page = {"kind": "error", "url": r["url"], "error": "took too long"}
                ok = page["kind"] not in ("error",)
                self.pseudo_done(step, ok, page.get("error") or f"{page.get('title') or r['title']} "
                                 f"({len(page.get('text') or ''):,} characters, {len(page.get('files') or [])} file links)")
                return r, page
        self.status(f"Reading {len(picked)} sources…")
        pages = await asyncio.gather(*(read(r) for r in picked))
        folder = self.workspace / "research" / datetime.now().strftime("%Y%m%d-%H%M%S")
        folder.mkdir(parents=True, exist_ok=True)
        terms = set(web.terms_of(question + " " + " ".join(queries)))
        downloads = []
        for r, page in pages:            # a link that was itself a data file or PDF: keep it
            if page["kind"] == "binary" or (page["kind"] == "pdf" and want_files):
                downloads.append(r["url"])
        # 4. extract facts, page by page ----------------------------------------
        ctx_chars = max(4000, min(14000, (self.ctx_tokens() - 2200) * 3))
        sources = []
        for r, page in pages:
            if page["kind"] in ("error", "binary") or not (page.get("text") or "").strip():
                continue
            self.take_steer(messages)
            idx = len(sources) + 1
            text = focus(page["text"], terms, ctx_chars)
            files = page.get("files") or []
            file_list = ""
            if want_files and files:
                ranked = sorted(files, key=lambda f: -sum(t in (f["label"] + " " + f["url"]).lower() for t in terms))[:15]
                file_list = "\n\nFile links on the page:\n" + "\n".join(f"{i}. {f['label'] or '(no label)'} — {f['url']}"
                                                                       for i, f in enumerate(ranked, 1))
                files = ranked
            step = self.pseudo_tool("extract", "Take notes", {"source": idx}, f"Notes from {page.get('title') or r['url']}")
            self.status(f"Taking notes from source {idx}…")
            try:
                got = (await self.complete([
                    {"role": "system", "content": "You extract facts from one web page for a research question. Copy "
                     "numbers, dates and names exactly as written. Only facts stated on the page."},
                    {"role": "user", "content": f"Question: {question}\n\nPage: {page.get('title')}\nURL: {page['url']}\n\n"
                     f"{text}{file_list}\n\nReturn relevant=false if the page does not help. facts: up to 8 short "
                     "facts that answer the question." + (" files: numbers of the file links that contain the "
                                                          "requested data (at most 4)." if file_list else "")}],
                    schema=EXTRACT_SCHEMA, max_tokens=900, temperature=0.1))["json"]
            except LLMError as exc:
                self.pseudo_done(step, False, f"Could not take notes ({str(exc)[:120]})")
                continue
            if not got["relevant"] or not got["facts"]:
                self.pseudo_done(step, False, "Not relevant")
                continue
            for i in got.get("files") or []:
                if 1 <= i <= len(files):
                    downloads.append(files[i - 1]["url"])
            sources.append({"n": idx, "title": page.get("title") or r["title"], "url": page["url"],
                            "facts": got["facts"]})
            self.pseudo_done(step, True, "\n".join(f"- {f}" for f in got["facts"]))
        # 5. download files -----------------------------------------------------
        saved = []
        for url in list(dict.fromkeys(downloads))[:int(self.harness.get("max_downloads") or 6)]:
            step = self.pseudo_tool("download_file", "Download", {"url": url}, f"Download {url}")
            try:
                dest, size = await web.save_url(url, folder / "files", max_bytes=100 * 2**20)
                saved.append({"path": str(dest), "url": url, "size": size})
                self.emit("file_changed", path=str(dest), action="downloaded")
                self.pseudo_done(step, True, f"Saved {size:,} bytes to {dest}")
            except Exception as exc:
                self.pseudo_done(step, False, f"Error: {exc}")
        # 6. write the report ---------------------------------------------------
        notes = "\n\n".join(f"[{s['n']}] {s['title']} — {s['url']}\n" + "\n".join(f"- {f}" for f in s["facts"])
                            for s in sources) or "(no page had relevant facts)"
        files_txt = "\n".join(f"- {f['path']} (from {f['url']})" for f in saved)
        (folder / "notes.md").write_text(f"# Research notes\n\nQuestion: {question}\n\nSearches: {'; '.join(queries)}\n\n"
                                         f"{notes}\n\n## Downloaded files\n{files_txt or '(none)'}\n", encoding="utf-8")
        (folder / "sources.json").write_text(json.dumps({"question": question, "queries": queries, "sources": sources,
                                                         "files": saved}, indent=2, ensure_ascii=False), encoding="utf-8")
        self.steps.append({"type": "note", "text": f"Notes and sources saved in {folder}"})
        messages.append({"role": "user", "content": (
            f"Research notes from {len(sources)} sources (numbered):\n\n{notes}\n\n"
            + (f"Files downloaded:\n{files_txt}\n\n" if saved else "") +
            "Now answer my question using only these notes. Cite sources like [1] after each claim, say clearly what "
            "the sources did not cover, and end with a 'Sources' list (number, title, URL)"
            + (" and the downloaded files with their paths" if saved else "") + ".")})
        self.text = []
        self.status("Writing the answer…")
        await self.stream_text(messages, None)

    # ------------------------------------------------------------------ planned runs: who runs each step
    def assign_models(self, agents):
        """Agents without a model get one by role: workers on this computer when possible, strategists on the
        strongest model. With a local lead and no roles, agents share the chat's model as before."""
        default_role = self.harness.get("worker_role") or ("worker" if (self.auto or is_cloud(self.model_id)) else None)
        for a in agents:
            if str(a.get("model") or "").startswith("role:"):      # the team builder's "by role" choices
                a["role"], a["model"] = a["model"][5:], None
            if a.get("model") == "auto":
                a["model"] = None
            if a.get("model"):
                continue
            role = a.get("role") or default_role
            if not role:
                continue
            mid, _name = self.app.router.pick(role, chat=self.chat, project=self.project)
            if mid:
                a["model"] = mid

    def team_harnesses(self):
        return [h for h in self.app.harnesses.all() if h.get("type") == "loop"
                and h.get("mode") not in ("team", "mission") and h.get("enabled", True)]

    # ------------------------------------------------------------------ pipelines
    async def pipeline_inputs(self, user_text):
        schema = self.harness.get("inputs") or {"type": "object", "properties": {}}
        props = schema.get("properties", {})
        values = {}
        url = URL_RE.search(user_text or "")
        for key, spec in props.items():
            if "default" in spec:
                values[key] = spec["default"]
        for key, spec in props.items():
            if url and ("url" in key or spec.get("format") == "uri"):
                values[key] = url.group(0)
        local = self.local_model_id()
        if self.harness.get("input_prompt") and local and props:
            try:
                async with self.app.runtime.lease(local, on_wait=self.status) as server:
                    self.status("Reading your request…")
                    got = await self.app.llm.json([
                        {"role": "system", "content": self.harness["input_prompt"]},
                        {"role": "user", "content": user_text}], {**schema, "additionalProperties": False},
                        max_tokens=300, server=server)
                values.update({k: v for k, v in got.items() if v not in (None, "")})
            except Exception:
                pass
        text_key = next((k for k in ("topic", "query", "prompt", "subject", "text") if k in props), None)
        if text_key and not values.get(text_key) and not url:
            cleaned = (user_text or "").strip()
            if cleaned and cleaned.lower() not in ("run", "go", "start", "run it", "run now"):
                values[text_key] = cleaned[:200]
        if self.job.get("payload", {}).get("inputs"):
            values.update(self.job["payload"]["inputs"])
        return values

    async def run_pipeline(self):
        h = self.harness
        last_user = self.db.one("SELECT * FROM messages WHERE chat_id=? AND role='user' ORDER BY created DESC, rowid DESC LIMIT 1",
                                (self.chat["id"],))
        inputs = await self.pipeline_inputs((last_user or {}).get("content", ""))
        self.steps.append({"type": "pipeline", "harness": h["name"], "inputs": inputs})
        self.emit("pipeline_start", harness=h["name"], inputs=inputs)
        args = list(h.get("args") or [])
        flags = h.get("args_map") or {}
        for key, value in inputs.items():
            flag = flags.get(key)
            if not flag or value in (None, "", False):
                continue
            args += [flag] if value is True else [flag, str(value)]
        env = {"PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1", **with_old_names({
               "KIMILM_WORKSPACE": str(self.workspace), "KIMILM_INPUTS": json.dumps(inputs)})}
        if h.get("plugin"):
            plugin = self.app.plugins.get(h["plugin"])
            if not self.app.plugins.configured(plugin):
                raise TurnStopped(f"Set up the {plugin['name']} plugin first: Plugins & connectors → {plugin['name']} "
                                  "→ fill in the settings and press 'Save, check and connect'.")
            base_env = self.app.plugins.script_env(plugin)
        else:
            base_env = {**os.environ}
            base_env.pop("KIMILM_TOKEN", None)
        base_env.update(env)
        entry = (Path(h["dir"]) / h["entry"]).resolve()
        root = Path(h["dir"]).resolve() if not h.get("plugin") else Path(self.app.plugins.get(h["plugin"])["dir"]).resolve()
        if root not in entry.parents:
            raise TurnStopped("The pipeline's entry file must be inside its folder")
        timeout = int(h.get("timeout_minutes") or 60) * 60
        log_tail = []
        result = {}

        async def execute():
            nonlocal result
            if "browser" in (h.get("needs") or []):
                self.status("Starting the browser helper…")
                base_env.update(with_old_names({"KIMILM_BROWSER_MCP_URL": await self.app.services.browser()}))
            proc = await asyncio.create_subprocess_exec(
                *launcher.command(entry, args), cwd=str(entry.parent), env=launcher.environment(base_env),
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
                creationflags=0x08000000 if os.name == "nt" else 0)
            try:
                async for raw in proc.stdout:
                    line = raw.decode("utf-8", errors="replace").rstrip()
                    if line.startswith("::result "):
                        try:
                            result = json.loads(line[9:])
                        except json.JSONDecodeError:
                            pass
                        continue
                    if line.startswith("::progress "):
                        try:
                            self.status(json.loads(line[11:]).get("text", ""))
                        except json.JSONDecodeError:
                            pass
                        continue
                    log_tail.append(line)
                    del log_tail[:-400]
                    self.emit("log", text=line)
                    self.app.jobs.log(self.job["id"], line)
                await proc.wait()
            except asyncio.CancelledError:
                await asyncio.to_thread(end_tree, proc.pid)        # with every program it started (2.19.0)
                raise
            return proc.returncode

        async def with_model():
            if "model" in (h.get("needs") or []):
                local = self.local_model_id()      # pipelines run on a model on this computer
                if not local:
                    raise TurnStopped("This pipeline needs a model on this computer; download one in Models first.")
                async with self.app.runtime.lease(local, on_wait=self.status) as server:
                    base_env.update({"KIMILM_LLM_API": "openai", "LLM_BASE_URL": server.base_url,
                                     "LLM_API_KEY": server.api_key, "LLM_MODEL": local})
                    return await execute()
            return await execute()

        try:
            code = await asyncio.wait_for(with_model(), timeout)
        except asyncio.TimeoutError:
            raise TurnStopped(f"The pipeline ran longer than {timeout // 60} minutes and was stopped")
        summary = result.get("summary_markdown") or result.get("summary") or "\n".join(log_tail[-25:])
        self.text = [summary]
        self.steps.append({"type": "pipeline_end", "code": code, "result": result, "log_tail": log_tail[-60:]})
        self.emit("pipeline_end", code=code, result=result)
        learner = self.local_model_id()
        if learner and h.get("learn", True):
            outcome = f"exit code {code}\n{summary}\n" + "\n".join(log_tail[-40:])
            self.app.spawn(self.app.memory.reflect(h["id"], h["name"], outcome, learner))


def focus(text, terms, limit):
    """The beginning of a long page plus the lines that mention the question's words (with neighbours)."""
    if len(text) <= limit:
        return text
    lines = text.splitlines()
    keep, size = set(), 0
    for i, line in enumerate(lines):
        if size > min(1500, limit // 4):
            break
        keep.add(i)
        size += len(line) + 1
    scored = sorted(((sum(t in line.lower() for t in terms), i) for i, line in enumerate(lines)),
                    key=lambda x: (-x[0], x[1]))
    for sc, i in scored:
        if sc == 0 or size >= limit:
            break
        for j in (i - 1, i, i + 1):
            if 0 <= j < len(lines) and j not in keep and size + len(lines[j]) < limit:
                keep.add(j)
                size += len(lines[j]) + 1
    out, prev = [], -2
    for i in sorted(keep):
        if i != prev + 1:
            out.append("…")
        out.append(lines[i])
        prev = i
    return "\n".join(out)[:limit]


def _preview(args):
    text = json.dumps(args, ensure_ascii=False, default=str)
    return text if len(text) < 3000 else text[:3000] + "…"
