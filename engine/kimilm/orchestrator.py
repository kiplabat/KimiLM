"""Orchestrated runs (2.5.0): a planner turns a request into a sequence of steps, and code runs them in order.

What changed from 2.4 and why. A small local planner often forgot which step needs which result, so agents
started together, worked without their inputs (and made them up), and every one of them kept a model and a full
context in memory. Now:

  Sequence   Steps run one after another, in plan order (Settings → Teams can allow steps side by side). A step
             starts only when the steps it needs are accepted. Needs are also found in code: a step that mentions
             another step in its goal depends on it, and a planned step with no stated need builds on the step
             before it. A step whose input failed does not run on invented input.
  Loop       Every step is a small cycle: the agent works, code checks the result (an answer, no error, the files
             it had to save), then a short strict check by the planner's model against the step's "done when".
             If it does not pass, the agent gets only what is missing and tries again, up to the step's rounds.
             The same objection twice means a fresh agent with a different approach. When the rounds are used up
             the best attempt is kept and marked incomplete, or the step fails.
  Forecast   Before a step starts its prompt is measured, its growth and output are predicted from earlier steps
             (forecast.py), and the model is loaded with the context the run needs (one reply slot), not the
             largest context for every slot.
  Memory     A model stays loaded only while a remaining step uses it; waiting steps hold nothing.
  Recovery   Every model call is watched (llm.py). A step that hangs, runs out of memory or overflows its context
             is stopped, classified and tried again with a fitting change; a failed planner call falls back to
             code, so one bad call cannot end the run.

2.7.0 adds: the run's state is saved after every change (table `runs`), so a run that was stopped, or cut off
by a crash or restart, continues from its accepted steps (Orchestra.restore); each step of the general agent
gets only the tool groups its goal calls for (lean_kit), the full set on a fresh attempt; a step that keeps
failing moves to a stronger model if one is installed; the result check can run on a smaller model
(`check_model`); and briefs ask for a result length that fits the computer's writing speed.

2.9.0 adds what long-running tasks need (missions.py builds on this class): a run asks `advance` for more steps
when its steps are all settled, `over_limit` decides when it has to stop, `extra_state` and `load_extra` save
and restore what a subclass adds, and agents inherit the turn's unattended policy (what they may do without
asking).

2.47.0: what a step hands back is put together by code (handover.py): the agent's closing text, or what it wrote
before its last tool call, and the content of the files it left, read from the disk. The check and the next
steps read that, so work that was done is not asked for again because its reply was one line. Every step is
sized before it starts (sizing.py): the planner says how much it writes and how much work it is, or the app reads
that off its goal; from it come the reply room, the tool steps, the time and whether the agent thinks first.

2.71.0: a result that comes back unchanged, or an objection that comes back in other words, is not sent round again:
the run looks at the disagreement once more, with its own check as one of the things that may be wrong (reason.py,
`second_look`). An agent may answer an objection with "Already there: …"; its earlier result then stands and the
quotation is looked up in it. The planner does not give the same answer to the same question twice.

Agents can read the board and ask the planner a question. Chats, projects and scheduled tasks use this
automatically when a request looks multi-step; team harnesses, the team builder and `delegate` always use it."""
import asyncio
import hashlib
import json
import re
import time
from pathlib import Path

from . import handover, reason, recovery, sizing
from .meter import purpose as usage_purpose
from .db import new_id, now
from .forecast import pretty_seconds, pretty_tokens
from .llm import LLMError, estimate_tokens
from .abilities import SKILL_IDS
from .loops import distinct
from .providers import is_cloud
from .tools import Tool

ACTIONS = ("accept", "retry", "message", "pause", "resume", "cancel", "update", "add", "answer", "finish")
SETTLED = ("done", "failed", "cancelled")
ACTIVE = ("running",)
VERBS = re.compile(
    r"\b(find|collect|gather|download|scrape|fetch|research|look up|analy[sz]e|compare|evaluate|assess|calculate|"
    r"compute|model|forecast|chart|plot|visuali[sz]e|summari[sz]e|write|draft|build|create|make|implement|code|"
    r"program|test|debug|fix|refactor|review|check|verify|clean|merge|convert|translate|design|plan|prepare|"
    r"publish|report|present|deploy|organi[sz]e|extract|read)\b", re.I)
LIST_ITEM = re.compile(r"^\s*(?:\d+[.)]|[-*•])\s+\S", re.M)
TEAM_WORDS = re.compile(r"\b(agents?|team|in parallel|at the same time|several steps|step by step|end[- ]to[- ]end|"
                        r"pipeline|workflow|project plan)\b", re.I)


def looks_multistep(text):
    """Cheap first filter (no model call): could this request need more than one agent? The planner decides."""
    t = (text or "").strip()
    if len(t) < 40:
        return False
    verbs = {m.group(0).lower() for m in VERBS.finditer(t)}
    items = len(LIST_ITEM.findall(t))
    return items >= 2 or bool(TEAM_WORDS.search(t)) or (len(verbs) >= 3 and len(t) >= 120) or \
        (len(verbs) >= 2 and len(t) >= 400)


# ---------------------------------------------------------------------- pausing any chat's agent loop
def pause_chat(app, chat_id, reason="paused"):
    p = app.pauses.get(chat_id)
    if p is None:
        p = app.pauses[chat_id] = {"event": asyncio.Event(), "reason": reason}
    p["event"].clear()
    p["reason"] = reason
    orch = app.orchestras.get(chat_id)
    if orch:                                 # pausing a team pauses its running agents and the scheduler
        for t in orch.tasks.values():
            if t["status"] == "running" and t.get("chat_id"):
                pause_chat(app, t["chat_id"], reason)
    app.bus.publish("chat", chat_id=chat_id, type="paused", reason=reason)


def resume_chat(app, chat_id):
    p = app.pauses.pop(chat_id, None)
    if p:
        p["event"].set()
    orch = app.orchestras.get(chat_id)
    if orch:
        for t in orch.tasks.values():
            if t.get("chat_id") and t["chat_id"] in app.pauses and not t.get("held_by_lead"):
                resume_chat(app, t["chat_id"])
        orch.wake()
    app.bus.publish("chat", chat_id=chat_id, type="resumed")


def is_paused(app, chat_id):
    p = app.pauses.get(chat_id)
    return bool(p and not p["event"].is_set())




# ---------------------------------------------------------------------- sizing a run's models (memory first)
class RunFit:
    """How the models of one run are loaded: the context each model needs for the run's largest step, and the
    number of reply slots. Every chat of the run (the planner's and each agent's) points at the same RunFit, so
    they all ask for the same settings and a model is loaded once for the run."""
    BASE = 12000

    def __init__(self, sequence=True, mode=None):
        self.need = {}            # model id -> tokens of context one reply needs
        self.cap = {}             # model id -> upper limit after the model ran out of memory
        self.top = {}             # model id -> context it may grow to past its own setting (2.26.0: it ran out)
        # 2.31.0: sequence (one step at a time) | parallel (the model's own reply slots) | auto (as many reply
        # slots as the plan has independent steps, as far as memory allows; sized once per run)
        self.mode = mode or ("sequence" if sequence else "parallel")
        self.sequence = self.mode == "sequence"
        self.slots = {}           # model id -> reply slots this run loads it with (auto)

    def want(self, model_id, tokens):
        """Raise a model's need (it never shrinks during a run, so the model is not reloaded back and forth)."""
        self.need[model_id] = max(int(tokens), self.need.get(model_id, 0))

    def tokens(self, model_id):
        n = self.need.get(model_id, self.BASE)
        return min(n, self.cap[model_id]) if model_id in self.cap else n

    def grow(self, model_id, tokens):
        """A step ran out of context: the run may load this model larger than its own setting from now on."""
        self.want(model_id, tokens)
        self.top[model_id] = max(int(tokens), self.top.get(model_id, 0))

    def overrides(self, runtime, model_id):
        out = runtime.fit(model_id, self.tokens(model_id), self.slots.get(model_id, 1) if self.mode == "auto" else 1,
                          top=self.top.get(model_id))
        if self.mode == "parallel":
            out.pop("parallel")   # steps side by side: keep the model's own number of reply slots
        return out


# ---------------------------------------------------------------------- schemas
# 2.46.0: the tool groups a planner (or a task's set-up) may give to one agent. Every agent keeps the tools to
# install what it lacks; starting agents of its own is not for a planner to hand out.
GRANTABLE = ("files", "web", "browser", "browsing", "python", "memory", "skills", "automation", "vision", "images",
             "sound", "video", "devices")


def clean_grant(raw, keep_files=False):
    """Tool groups as a planner or a set-up names them → the ones that exist, each once; None when it named none."""
    out = [g for g in dict.fromkeys(raw or []) if g in GRANTABLE] if isinstance(raw, (list, tuple)) else []
    if out and keep_files and "files" not in out:
        out.insert(0, "files")                # a step's agent always can read what it builds on and leave files
    return out or None


def make_prop(db):
    """The field in which a planner designs a harness for a step (2.56.0); nothing when that is switched off."""
    if not db.setting("design_harnesses", True):
        return {}
    return {"make": {"type": "object", "required": ["name", "instructions"], "properties": {
        "name": {"type": "string", "maxLength": 40}, "instructions": {"type": "string", "maxLength": 1200},
        "tools": {"type": "array", "maxItems": 8, "items": {"enum": list(GRANTABLE)}}}}}


MAKE_TEXT = ("- make: your own harness for a step, when none of the listed ones fits its work: name (the kind of "
             "specialist), instructions (its role, its method step by step, the rules of quality, what it hands back; "
             "80 to 200 words) and tools (the groups it needs). With 'make', leave 'harness' out. Steps of the same "
             "kind repeat the same 'make'. The listed harnesses are only a start: design one whenever a specialist "
             "would do the step better.\n")


def _task_props(harness_ids, roles, agents=None, models=None, skills=None, use_skills=None, grant=None, sized=False,
                make=None):
    props = {"id": {"type": "string", "maxLength": 12}, "name": {"type": "string", "maxLength": 40},
             "goal": {"type": "string", "maxLength": 900}, "done_when": {"type": "string", "maxLength": 240},
             "depends_on": {"type": "array", "maxItems": 6, "items": {"type": "string", "maxLength": 12}},
             "loop": {"type": "boolean"}, "team": {"type": "boolean"},
             "expects": {"type": "array", "maxItems": 4, "items": {"type": "string", "maxLength": 80}},
             "role": {"enum": list(roles)}, "harness": {"enum": list(harness_ids)}, **(make or {})}
    if agents:
        props["agent"] = {"enum": list(agents)}
    if skills:    # 2.32.0: the kind of work a step is, and (from Check this setup) the model that does it best
        props["skill"] = {"enum": list(skills)}
    if models:
        props["model"] = {"enum": list(models)}
        props["model_why"] = {"type": "string", "maxLength": 200}
    if use_skills:    # 2.46.0: the skills (reusable instructions) a step's agent works by, and the tools it gets
        props["use_skills"] = {"type": "array", "maxItems": 3, "items": {"enum": list(use_skills)}}
    if grant:
        props["tools"] = {"type": "array", "maxItems": len(grant), "items": {"enum": list(grant)}}
    if sized:         # 2.47.0: how much the step writes in one go, and how much doing it is (sizing.py)
        props["writes"] = {"enum": list(sizing.WRITES)}
        props["work"] = {"enum": list(sizing.WORK)}
    return props


def plan_schema(harness_ids, roles, max_tasks, allow_direct, agents=None, parts=False, models=None, skills=None,
                planners=None, use_skills=None, grant=None, sized=False, make=None):
    props = {"approach": {"enum": ["direct", "team"] if allow_direct else ["team"]},
             "reason": {"type": "string", "maxLength": 200}}
    if planners:  # 2.32.0: hand the planning of this request to a model that plans better
        props["planner"] = {"enum": list(planners)}
        props["planner_why"] = {"type": "string", "maxLength": 200}
    if parts:     # 2.31.0: the independent parts first, so a small planner looks for them before writing steps
        props["parts"] = {"type": "array", "maxItems": 6, "items": {"type": "string", "maxLength": 120}}
    if models and allow_direct:     # 2.32.0: with approach 'direct', the model that does the whole request
        props["model"] = {"enum": list(models)}
        props["model_why"] = {"type": "string", "maxLength": 200}
    return {"type": "object", "required": ["approach", "tasks"], "properties": {
        **props,
        "tasks": {"type": "array", "minItems": 0 if (allow_direct or planners) else 1, "maxItems": max_tasks,
                  "items": {"type": "object", "required": ["id", "name", "goal", "done_when"],
                            "properties": _task_props(harness_ids, roles, agents, models, skills, use_skills,
                                                      grant, sized, make)}},
        "final": {"type": "string", "maxLength": 300}}}


def check_schema(harness_ids, roles, agents=None, make=None):
    props = {"do": {"enum": list(ACTIONS)}, "task": {"type": "string", "maxLength": 12},
             "text": {"type": "string", "maxLength": 900}}
    props.update({k: v for k, v in _task_props(harness_ids, roles, agents, make=make).items() if k != "id"})
    return {"type": "object", "required": ["actions"], "properties": {
        "summary": {"type": "string", "maxLength": 300},
        "actions": {"type": "array", "maxItems": 10, "items": {
            "type": "object", "required": ["do", "task"], "properties": props}}}}


# the reason comes first, so a small model thinks before it gives its verdict
VERIFY_SCHEMA = {"type": "object", "required": ["reason", "met"], "properties": {
    "reason": {"type": "string", "maxLength": 300}, "met": {"type": "boolean"}}}
VERIFY_SYSTEM = ("You check one result against its acceptance test. Be strict and literal: the result must really "
                 "contain what the test asks for (the facts, numbers, sources, files, or code that was actually "
                 "run). What is in the files the step left counts as part of the result: their content is shown "
                 "as the app read it, and a reply that only points to such a file passes when the file holds what "
                 "the test asks for. A result that says something is missing, could not be found or could not be "
                 "done does not pass. Do not judge style. Answer in JSON: 'reason' = in one or two sentences what "
                 "is missing or wrong (or 'complete'), then 'met' = true or false.")


def _clip(text, n):
    text = (text or "").strip()
    return text if len(text) <= n else text[:n] + f"\n…({len(text) - n:,} more characters)"


def _words(text):
    return set(re.findall(r"[a-z0-9]{3,}", (text or "").lower()))


def same_objection(a, b):
    """Is this feedback the one the agent already got? Then repeating it will not help."""
    wa, wb = _words(a), _words(b)
    return bool(wa and wb) and len(wa & wb) / len(wa | wb) >= 0.7


# What a step's goal has to mention for a tool group to be handed to its agent (files are always given).
KIT_WORDS = {
    "web": r"web|online|internet|search|look ?up|url|https?:|site|page|latest|news|download|research|source|publish|api\b|"
           r"weather|forecast|temperature|\bprice of\b|exchange rate|today",       # 2.49.0: facts of the day
    "browser": r"browser|click|button|log ?in|sign ?in|\bform\b|fill in|menu|navigate|web ?site|portal|web app",
    "python": r"python|code|script|run\b|test|comput|calculat|analy[sz]|csv|xlsx|excel|data|chart|plot|graph|command|"
              r"shell|git\b|install|build|convert|parse|json|sql|statistic|average|sum\b|count",
    "memory": r"remember|memory|earlier chat|previous chat|chat history|knowledge|project notes?",
    "skills": r"skill",
    "automation": r"schedul|harness|every (day|week|hour|morning)|recurring|remind|\bgame\b|control panel|"
                  r"build (me )?an? app|make (me )?an? app",                 # 2.35.0: build_app
    "vision": r"image|photo|picture|screenshot|video|diagram|scan",
    "images": r"image|picture|illustrat|logo|poster|draw|artwork|icon\b|banner|cover art|thumbnail|wallpaper|"
              r"photo of|retouch|inpaint|change the background",
    "sound": r"audio|sound|voice|speak|speech|narrat|podcast|music|song|jingle|transcri|recording|subtitle|read aloud|"
             r"dictat|\bmp3\b|\bwav\b",
    "video": r"video|clip\b|footage|film|movie|animation|animate|slideshow|explainer|reel\b|trailer|\bmp4\b|subtitle|"
             r"screen recording",
    # 2.29.0: what is plugged in
    "devices": r"device|phone|android|iphone|tablet|raspberry|\bpi\b|pico|arduino|esp32|microcontroller|sensor|"
               r"usb|serial|display|monitor|screen brightness|hdmi|bluetooth|headphone|headset|speaker|earbud|"
               r"keyboard|mouse|dongle|plugged|attached|connected to (the|my|this) (computer|laptop)",
}


ORDERS = ("auto", "sequence", "parallel")


def order_setting(db):
    """How a run orders its steps (2.31.0: auto by default)."""
    v = db.setting("agent_order", "auto")
    return v if v in ORDERS else "auto"


def plan_width(tasks, model=None):
    """How many waiting steps could run at the same time: the largest level of the plan's graph (steps whose
    longest chain of needs has the same length), counting only steps on `model` when it is given."""
    depth = {}

    def level(tid, seen=()):
        if tid in depth:
            return depth[tid]
        t = tasks.get(tid)
        if not t or tid in seen:
            return 0
        d = 1 + max([level(x, seen + (tid,)) for x in t.get("depends_on") or [] if x in tasks] or [0])
        depth[tid] = d
        return d
    counts = {}
    for tid, t in tasks.items():
        if t.get("status") not in ("waiting", "paused") and t.get("status") not in ACTIVE:
            continue
        if model is not None and (t.get("model") or "") != model:
            continue
        counts[level(tid)] = counts.get(level(tid), 0) + 1
    return max(counts.values() or [0])


def crew_facts(turn):
    """What a planner must know about every agent it starts (2.29.0), said in its own words in each planning prompt:
    agents think before they act, they install what they lack, and (when it is so) nobody is asked to approve."""
    s = turn.db.setting
    out = []
    if s("thinking_default", True):
        out.append("Every agent you start thinks before it acts (thinking mode is on by default): give it goals that "
                   "need judgement and it reasons them through; you need not tell it to think step by step.")
    if s("install_programs", True):
        out.append("Every agent can install a program it lacks with install_program (a browser, a command-line "
                   "tool, a Python or Node package, an app). A missing program is never a reason to stop or to "
                   "ask me: say in the goal that the agent installs what it needs, or give installing a step of its "
                   "own.")
    if getattr(turn, "auto_approve", False):
        out.append("The agents' actions are approved in advance: nobody is asked, so plan steps that act.")
    return " ".join(out)


def lean_kit(goal, harness_groups=None):
    """The tool groups a step needs, from the words of its goal. A smaller tool list is less for the model to
    read and to hold in context, and a small model picks the right tool more often from a short list."""
    groups = ["files"] + [g for g, words in KIT_WORDS.items() if re.search(words, goal or "", re.I)]
    if harness_groups is not None:
        groups = [g for g in groups if g in harness_groups]
    return groups


# the fields of a step that are saved so a run can continue after a stop, a crash or a restart
SAVED = ("id", "name", "goal", "done_when", "depends_on", "role", "harness", "agent", "model", "limits", "status",
         "auto_model", "chosen", "kit", "started_at", "skill", "model_why", "model_by", "use_skills", "may",
         "attempts", "output", "files", "loop", "expects", "rounds", "feedback", "partial", "note", "result_file",
         "looks", "done_when_was", "answered",
         "chat_id", "used", "forecast", "brief_tokens", "kind", "best", "error", "result_state", "full_kit",
         "more_time", "tried_fresh", "size", "size_by", "handed", "thin", "evidence")


class Orchestra:
    """One run inside a chat turn. `turn` is the lead's Turn (its model plans and checks)."""
    kind = "run"                              # saved in runs.kind; missions.Mission is "mission"

    def __init__(self, turn, roster=None, overall=None, fit=None):
        self.turn, self.app, self.db = turn, turn.app, turn.db
        self.id = new_id("team_")
        self.tasks = {}                       # id -> task dict (insertion order = plan order)
        self.events = asyncio.Queue()
        self.roster = [dict(r) for r in roster] if roster else None
        self.agent_chats = {}                 # agent name -> chat id (same agent = same context)
        self.handles = {}
        self.settled = {}                     # id -> asyncio.Event
        self.questions = {}                   # id -> asyncio.Future (ask_lead)
        self.overall = overall if overall is not None else turn.last_user_text()
        self.final_hint = ""
        self.finished = False
        self.dir = turn.workspace / "team"
        self.dir.mkdir(parents=True, exist_ok=True)
        s = self.db.setting
        # 2.31.0: auto (the default) runs the parts of a plan that do not need each other at the same time, on
        # reply slots of one loaded model sized to memory; sequence: one step at a time; parallel: as each model's
        # own Simultaneous replies allow
        self.order = order_setting(self.db)
        # 2.31.0: how deep this planner sits (0: the main planner; 1: a sub-planner of one of its steps; …)
        self.depth = int((turn.job.get("payload") or {}).get("team_depth") or 0)
        self.sequence = self.order == "sequence"
        self.chain = False                    # planned steps with no stated need build on the step before
        self.max_tasks = int(s("max_team_tasks", 8))
        self.max_parallel = 1 if self.sequence else int(s("max_parallel_agents", 4))
        self.rounds = max(1, min(8, int(s("step_rounds", 3) or 3)))
        self.verify_results = bool(s("verify_results", True))
        self.time_limit = float(s("team_time_limit_minutes", 120)) * 60
        self.max_checks = self.max_tasks * 3 + 4
        self.checks = 0
        self.started = time.monotonic()
        self.fit = fit                        # RunFit when this run sizes its models (None: use them as loaded)
        self.used = set()                     # local models this run started steps on
        self.designed = set()                 # harnesses the planner designed in this run (2.56.0)
        self.warm = set()                     # (model, harness) pairs whose fixed prompt part is already cached
        self.step = {"type": "orchestra", "id": self.id, "tasks": [], "log": [], "folder": str(self.dir),
                     "mode": self.order, "models": [], "totals": {}}
        self._wake = asyncio.Event()
        self._tick = time.monotonic()
        self.outcome = "done"                 # how drive() ended: done | stopped | interrupted
        self.resumes = 0
        self.lean = bool(s("lean_tools", True))
        self.choices = None                   # 2.32.0: the models steps may run on, with their measured skills
        self.planned_by = None                # 2.32.0: the model that wrote the plan when it was not the turn's
        self.escalate = bool(s("escalate_models", True))
        self.failures = []                    # every failed attempt at a step, with its class (recovery.py)
        # 2.20.0: the register. An entry is written the moment an agent reports that it cannot finish, or the app
        # stops it; the planner is woken by it and decides by rule where the answer is clear (fast_review)
        self.register = []
        self.target = float(s("fail_fast_target_seconds", 10) or 10)
        self.size_steps = bool(s("size_steps", True))      # 2.47.0: steps are sized before they start (sizing.py)

    # ------------------------------------------------------------------ saved state: a run can continue later
    def save(self, status="running"):
        """Write the run's state to the database (after every start and every settled step)."""
        try:
            state = {"overall": self.overall, "final_hint": self.final_hint, "sequence": self.sequence,
                     "chain": self.chain, "roster": self.roster, "dir": str(self.dir), "log": self.step["log"][-40:],
                     "agent_chats": self.agent_chats,
                     "need": dict(self.fit.need) if self.fit is not None else {},
                     "failures": self.failures[-60:],
                     "register": [recovery.public(e) for e in self.register[-60:]],
                     "tasks": [{k: t.get(k) for k in SAVED} for t in self.tasks.values()], **self.extra_state()}
            row = {"chat_id": self.turn.chat["id"], "status": status, "state": state, "resumes": self.resumes,
                   "kind": self.kind, "updated": now()}
            if self.db.get("runs", self.id):
                self.db.update("runs", self.id, row)
            else:                             # a new run in this chat replaces older ones that were left open
                self.db.run("UPDATE runs SET status='superseded' WHERE chat_id=? AND status IN "
                            "('interrupted','stopped','running','paused')", (self.turn.chat["id"],))
                keep = int(self.db.setting("runs_kept", 300))        # the history keeps the newest runs
                self.db.run("DELETE FROM runs WHERE id NOT IN (SELECT id FROM runs ORDER BY created DESC LIMIT ?)",
                            (keep,))
                self.db.insert("runs", {"id": self.id, "created": now(), **row})
        except Exception as exc:              # saving must never stop a run
            self.app.log(f"saving run {self.id}: {type(exc).__name__}: {exc}")

    def extra_state(self):
        """What a subclass saves with the run (missions: understanding, handoffs, limits)."""
        return {}

    def load_extra(self, state):
        """The other half of extra_state, called when a saved run is continued."""

    @classmethod
    def restore(cls, turn, row, fit=None):
        """Continue a saved run: accepted steps keep their results; a step that was working, being checked or
        waiting starts again (the interrupted attempt is not counted); failed steps stay failed."""
        state = row.get("state") or {}
        self = cls(turn, roster=state.get("roster"), overall=state.get("overall"), fit=fit)
        self.load_extra(state)
        self.id = self.step["id"] = row["id"]
        self.final_hint = state.get("final_hint") or ""
        self.chain = bool(state.get("chain"))
        self.resumes = int(row.get("resumes") or 0) + 1
        self.step["log"] = list(state.get("log") or [])
        self.failures = list(state.get("failures") or [])
        self.register = list(state.get("register") or [])
        if state.get("dir"):
            self.dir = Path(state["dir"])
            self.dir.mkdir(parents=True, exist_ok=True)
            self.step["folder"] = str(self.dir)
        if self.fit is not None:
            for model, tokens in (state.get("need") or {}).items():
                self.fit.want(model, tokens)
        for saved in state.get("tasks") or []:
            t = {"output": "", "files": [], "feedback": [], "attempts": 0, "depends_on": [], "limits": {}, **saved}
            if t["status"] in ("running", "review", "paused"):
                t["attempts"] = max(0, int(t.get("attempts") or 0) - 1)
                t.update(status="waiting", chat_id=None, error=None, result_state=None)
            elif t["status"] == "cancelled" and t.get("note") in ("the run ended before this step", "left paused"):
                t.update(status="waiting", note=None)
            self.tasks[t["id"]] = t
            self.settled[t["id"]] = asyncio.Event()
            if t["status"] in SETTLED:
                self.settled[t["id"]].set()
        done = sum(t["status"] == "done" for t in self.tasks.values())
        self.logline(f"Continuing this run: {done} of {len(self.tasks)} steps were already accepted.")
        return self

    # ------------------------------------------------------------------ helpers
    @property
    def harness_ids(self):
        return [h["id"] for h in self.turn.team_harnesses()]

    def harness_for(self, raw, default="agent"):
        """The harness of a step or a team member: the one its planner designed for it (2.56.0), else the one it
        named, if there is such a one."""
        hs = self.app.harnesses
        made = hs.design(raw.get("make"), raw.get("tools")) if raw.get("make") and make_prop(self.db) else None
        if made:
            if made not in self.designed:
                self.designed.add(made)
                self.logline(f"The planner designed a harness: {hs.get(made)['name']} (Harnesses page, to read or keep).")
            return made
        named = raw.get("harness")
        return named if named in self.harness_ids or hs.usable(named) else default

    def roles(self):
        from .runner import ROLES
        return ROLES

    def agents(self):
        return [r["name"] for r in self.roster] if self.roster else None

    def wake(self):
        self._wake.set()

    def logline(self, text):
        self.step["log"].append({"at": round(time.monotonic() - self.started, 1), "text": text})
        self.step["log"] = self.step["log"][-80:]
        self.publish()

    def view(self, t):
        model = self.app.models.get_any(t["model"]) if t.get("model") else None
        out = {k: t.get(k) for k in ("id", "name", "agent", "done_when", "depends_on", "role", "harness", "model",
                                     "status", "attempts", "chat_id", "progress", "note", "files", "wait_reason",
                                     "rounds", "loop", "partial", "forecast", "used", "result_file", "kind", "kit", "team",
                                     "skill", "model_why", "model_by", "use_skills", "may", "size", "size_by",
                                     "handed")}
        out["goal"] = _clip(t.get("goal"), 400)
        out["output"] = _clip(t.get("output"), 700)
        if t.get("flag"):                     # how its latest round stopped, when it stopped fast (2.20.0)
            f = t["flag"]
            out["flag"] = {k: f.get(k) for k in ("by", "class", "reason", "need", "decision", "decided_in")}
        out["model_name"] = (model or {}).get("name") or t.get("model")
        out["online"] = is_cloud(t.get("model"))
        out["paused"] = bool(t.get("chat_id") and is_paused(self.app, t["chat_id"])) or t["status"] == "paused"
        return out

    def publish(self):
        for t in self.tasks.values():
            if t["status"] == "running" and t.get("job_id"):
                t["progress"] = self.app.jobs.live.get(t["job_id"], t.get("progress") or "")
        self.step["tasks"] = [self.view(t) for t in self.tasks.values()]
        loaded = {s["model_id"]: s for s in self.app.runtime.loaded()}
        models = []
        for mid in dict.fromkeys([self.turn.model_id] + [t.get("model") for t in self.tasks.values()]):
            if not mid:
                continue
            row = self.app.models.get_any(mid) or {}
            live = loaded.get(mid)
            models.append({"id": mid, "name": row.get("name") or mid, "online": is_cloud(mid),
                           "loaded": bool(live), "ctx": (live or {}).get("ctx"),
                           "memory_mb": (live or {}).get("memory_mb")})
        self.step["models"] = models
        done = [t for t in self.tasks.values() if t.get("used")]
        self.step["totals"] = {"tokens": sum(t["used"].get("tokens", 0) for t in done),
                               "seconds": round(time.monotonic() - self.started)}
        self.step["register"] = [recovery.public(e) for e in self.register[-30:]]
        self.step["measures"] = self.measures()
        self.turn.emit("orchestra", **{k: v for k, v in self.step.items() if k != "type"})

    def model_name(self, model_id):
        return (self.app.models.get_any(model_id) or {}).get("name") or model_id

    # ------------------------------------------------------------------ the plan, validated and repaired in code
    def _clean(self, raw, existing=()):
        """Validate planned steps: unique ids, known needs only, needs found in the text, no cycles."""
        out, seen = [], set(existing)
        for i, r in enumerate(raw or [], 1):
            goal = (r.get("goal") or "").strip()
            if not goal:
                continue
            tid = re.sub(r"[^a-zA-Z0-9_-]", "", str(r.get("id") or "")) or f"t{len(seen) + 1}"
            while tid in seen:
                tid = f"t{len(seen) + i}"
            seen.add(tid)
            harness = self.harness_for(r)
            role = r.get("role") if r.get("role") in self.roles() else None
            agent = (str(r.get("agent") or "").strip()[:40]) or None
            loop = bool(r.get("loop"))
            expects = [str(x).strip()[:80] for x in (r.get("expects") or []) if str(x).strip()][:4]
            limits = dict(r.get("limits") or {})
            given = clean_grant(r.get("tools"), keep_files=True) if self.grantable() else None
            if given and not limits.get("tools"):
                limits["tools"] = given        # 2.46.0: the planner said which tools this step's agent gets
            item = {"id": tid, "name": (str(r.get("name") or tid).strip() or tid)[:40], "goal": goal[:1500],
                    "done_when": (r.get("done_when") or "").strip()[:300], "depends_on": list(r.get("depends_on") or []),
                    "role": role, "harness": harness, "agent": agent, "model": r.get("model"),
                    "skill": r.get("skill") if r.get("skill") in SKILL_IDS else None,
                    "model_why": (str(r.get("model_why") or "").strip()[:200]) or None,
                    "model_by": r.get("model_by") or ("planner" if r.get("model") and r.get("model_why") else None),
                    "limits": limits, "status": "waiting", "attempts": 0, "output": "", "files": [],
                    # 2.46.0: use_skills: skills whose instructions the agent starts with; may: the tool groups its
                    # team member was given in the task's set-up (a limit no later step or recovery goes beyond)
                    "use_skills": self.known_skills(r.get("use_skills")), "may": clean_grant(r.get("may")),
                    # 2.47.0: how much it writes and how much work it is, as the planner said (add() fills in
                    # what it did not say)
                    "size": sizing.clean(r) if self.size_steps else None,
                    "loop": loop, "expects": expects, "rounds": self.rounds + 2 if loop else self.rounds,
                    "feedback": [], "_stated": bool(r.get("depends_on")),
                    # 2.31.0: an explicit [] says "needs nothing": it may run at once; left out says nothing
                    "_alone": isinstance(r.get("depends_on"), list) and not r.get("depends_on"),
                    # 2.31.0: a step that is itself several pieces of work goes to a sub-planner with agents of its own
                    "team": bool(r.get("team")) and self.can_nest()}
            if self.roster and agent:
                spec = next((x for x in self.roster if x["name"] == agent), None)
                if spec:
                    item["harness"] = spec.get("harness") or item["harness"]
                    item["model"] = spec.get("model") or item["model"]
                    item["limits"] = spec.get("limits") or item["limits"]
                    item["role"] = spec.get("role") or item["role"]
            out.append(item)
        if self.roster:
            names = [r["name"] for r in self.roster]
            for i, t in enumerate(x for x in out if not x.get("agent") or x["agent"] not in names):
                spec = self.roster[i % len(self.roster)]
                t.update(agent=spec["name"], harness=spec.get("harness") or t["harness"],
                         model=spec.get("model") or t["model"], limits=spec.get("limits") or t["limits"])
        known = list(existing) + [t["id"] for t in out]
        earlier = list(existing)
        for t in out:
            deps = [d for d in dict.fromkeys(t["depends_on"]) if d in known and d != t["id"]]
            # a step that names another step in its goal needs that step's result, stated or not
            text = f"{t['goal']} {t['done_when']}"
            for other in known:
                if other != t["id"] and other not in deps and re.search(
                        rf"(?<![A-Za-z0-9_-]){re.escape(other)}(?![A-Za-z0-9_-])", text, re.I):
                    deps.append(other)
            # a planned step that states no need builds on the step before it; with steps side by side (2.31.0)
            # only a step that said depends_on: [] runs alone: a forgetful planner's step still waits for its input
            if self.chain and not deps and earlier and (self.sequence or not t.get("_alone")):
                deps.append(earlier[-1])
            t["depends_on"] = deps
            t.pop("_stated", None)
            t.pop("_alone", None)
            earlier.append(t["id"])
        # break cycles: walk in order, keep only edges to tasks that cannot reach back
        graph = {t["id"]: set(t["depends_on"]) for t in out}
        graph.update({k: set(v["depends_on"]) for k, v in self.tasks.items()})

        def reaches(a, b, seen_=None):
            seen_ = seen_ or set()
            if a == b:
                return True
            seen_.add(a)
            return any(reaches(n, b, seen_) for n in graph.get(a, ()) if n not in seen_)
        for t in out:
            for d in list(t["depends_on"]):
                if reaches(d, t["id"]):
                    t["depends_on"].remove(d)
                    graph[t["id"]].discard(d)
        return out

    def _order(self):
        """Keep plan order, but never a step before one it needs."""
        placed, order, left = set(), [], list(self.tasks.values())
        while left:
            pick = next((t for t in left if all(d in placed or d not in self.tasks for d in t["depends_on"])), left[0])
            left.remove(pick)
            placed.add(pick["id"])
            order.append(pick)
        self.tasks = {t["id"]: t for t in order}

    def add(self, items):
        for t in self._clean(items, existing=self.tasks):
            self.tasks[t["id"]] = t
            self.settled[t["id"]] = asyncio.Event()
        self._order()
        self.size_new()
        self.assign_by_skill([t for t in self.tasks.values() if t["status"] == "waiting" and not t.get("model")])
        auto = [t for t in self.tasks.values() if t["status"] == "waiting" and
                (not t.get("model") or str(t["model"]).startswith("role:") or t["model"] == "auto")]
        for t in auto:
            t["auto_model"] = True             # nobody fixed its model: it may be chosen from measured results
        self.turn.assign_models(auto)

    # ------------------------------------------------------------------ 2.47.0: every step is sized before it starts
    def size_new(self):
        """Steps that are not sized yet get their size: what the planner said, completed from the step's own
        words where it said nothing (or only half)."""
        if not self.size_steps:
            return
        for t in self.tasks.values():
            if t.get("size_by") or t["status"] != "waiting":
                continue
            said = t.get("size") or {}
            kit = lean_kit(f"{t['goal']} {t.get('done_when') or ''}")
            guessed = sizing.guess(t["goal"], t.get("done_when"), t.get("expects"), t.get("loop"), kit)
            t["size"] = {**guessed, **said}
            t["size_by"] = "planner" if len(said) == 2 else "planner and app" if said else "app"

    def resize(self, t):
        """A step that did not pass and had run out of its tool steps or its room to write was sized too small:
        its next round gets one size up."""
        grown = sizing.grow(t.get("size"), t.get("outgrew"))
        if not grown:
            return
        was = sizing.describe(t["size"])
        t["size"], t["size_by"] = grown, "app, after it ran out"
        self.logline(f"{t['id']} was sized too small ({was}): its next round is sized {sizing.describe(grown)}.")

    def sized(self, t):
        """The limits a step's size gives it (reply room, tool steps, minutes): {} for a step that has none,
        and never a limit somebody set on purpose (those are in the step's own limits and win)."""
        if not t.get("size") or t.get("team"):
            return {}
        h = self.harness_of(t)
        base = float(h.get("time_limit_minutes") or self.db.setting("turn_time_limit_minutes", 30) or 30)
        out = sizing.limits_for(t["size"], int(h.get("max_steps") or 10), base,
                                (t.get("forecast") or {}).get("seconds", 0),
                                has_tools=h.get("mode", "agent") != "chat" and h.get("tools") != [])
        own = t.get("limits") or {}
        return {k: v for k, v in out.items() if not own.get(k)}

    # ------------------------------------------------------------------ 2.46.0: skills and tools given by the planner
    def skill_names(self):
        """The skills a planner may give to a step's agent: the ones that are installed and switched on."""
        if not self.db.setting("assign_skills", True):
            return []
        return [s["name"] for s in self.app.skills.enabled()][:40]

    def grantable(self):
        return list(GRANTABLE) if self.db.setting("grant_tools", True) else []

    def known_skills(self, names):
        known = set(self.skill_names())
        return [n for n in dict.fromkeys(names or []) if n in known][:3] if isinstance(names, (list, tuple)) else []

    def assign_text(self):
        """What a planner reads about giving a step's agent its skills and its tools."""
        names, groups = self.skill_names(), self.grantable()
        return (("- use_skills: skills (reusable instructions) the step's agent starts with, when one fits its work: "
                 + ", ".join(names) + ". Leave it out when none fits.\n" if names else "")
                + ("- tools: the tool groups the step's agent gets, only the ones the step needs (a short tool list "
                   "makes a small model faster and surer): " + ", ".join(groups) + ". Left out, the app chooses "
                   "them from the goal. An agent never gets more than its harness has.\n" if groups else ""))

    def skills_text(self, t):
        """The instructions of the skills a step was given, for its agent's first message: it works by them from
        its first word and does not have to find and load them."""
        out = []
        for name in t.get("use_skills") or []:
            skill = self.app.skills.get(name)
            if skill and skill.get("enabled"):
                out.append(f"# Skill: {skill['name']}\n{(skill.get('body') or '').strip()[:3000]}")
        if not out:
            return ""
        return "\n\nSkills for this step (they are loaded: work by them, no need to load them again):\n\n" + \
            "\n\n".join(out)

    # ------------------------------------------------------------------ 2.32.0: models chosen by measured skill
    def model_choices(self):
        """The models this run may give steps to (installed local ones, online ones this chat may use) and their
        profiles from Check this setup. Empty when choosing is off or there is nothing to choose between."""
        if self.choices is None:
            self.choices = {"cands": [], "profs": {}}
            if self.db.setting("choose_step_models", True) and not self.roster:
                try:
                    from . import abilities
                    cands = abilities.candidates(self.app, self.turn.chat, self.turn.project)
                    if len(cands) > 1:
                        self.choices = {"cands": cands, "profs": abilities.profiles(self.app)}
                except Exception as exc:          # never stops a plan
                    self.app.log(f"model choices: {type(exc).__name__}: {exc}")
        return self.choices

    def choice_ids(self):
        return [c["id"] for c in self.model_choices()["cands"]]

    def assign_by_skill(self, items):
        """A step the planner gave a kind of work but no model: the model that did that kind best here, if one
        clearly did better than the planner's own model. Otherwise it is left to the usual choice."""
        ch = self.model_choices()
        if not ch["profs"]:
            return
        from . import abilities
        for t in items:
            if not t.get("skill"):
                continue
            mid, why = abilities.best_for(t["skill"], ch["cands"], ch["profs"], self.turn.model_id)
            if mid:
                t.update(model=mid, model_why=why, model_by="results")
                self.logline(f"{t['id']} ({abilities.LABEL[t['skill']]}) runs on {self.model_name(mid)}: {why}.")

    def models_text(self, allow_direct):
        """What the planner reads about the models it can use, or "" with nothing to choose between."""
        ch = self.model_choices()
        if not ch["cands"]:
            return ""
        from . import abilities
        return ("- skill: the kind of work each step is: " + "; ".join(f"{k} = {about}" for k, _l, about in
                                                                       abilities.SKILLS) + ".\n"
                "- model: which model does the step (an id from the list below) and model_why: in one sentence, "
                "which result below shows it is the best one for this step. Choose by the step's skill: the model "
                "that passed most tasks of that kind; among equals the faster one and one on this computer. Only "
                "one model on this computer is loaded at a time, so steps that run at the same time do best on "
                "the same local model, and a model that is not loaded takes a while to load. An online model "
                "costs money: give it the steps the local models fail at. Steps on a model not tested for their "
                "skill are a guess: say so in model_why. These facts about models are for choosing only: never "
                "write them (sizes, speeds, what is loaded, context) into a step's goal or your notes; the app "
                "looks after models and memory, and an agent told about them talks about them instead of working.\n"
                + ("  With approach 'direct', 'model' (top level) is the model that does the whole request.\n"
                   if allow_direct else "")
                + "  Models you can use (Check this setup ran small tasks of each kind on them; passed/tried):\n"
                + abilities.brief(ch["cands"], ch["profs"], self.db.setting("default_model")) + "\n")

    async def use_model_for_direct(self, out):
        """The planner chose 'direct' and named another model for the whole request: the turn continues on it."""
        mid = out.get("model")
        turn = self.turn
        if not mid or mid == turn.model_id or mid not in self.choice_ids():
            return
        why = (out.get("model_why") or "").strip()
        await turn.drop_model()
        turn.model_id = mid
        turn.note(f"The planner gave this request to {self.model_name(mid)}" + (f": {why}" if why else "."))
        turn.record_effective()

    def better_planners(self):
        """2.32.0: models that plan better than the turn's own (Settings → Teams → Planner model)."""
        mode = self.db.setting("planner_model", "decide") or "decide"
        if mode == "default" or self.depth > 0 or self.planned_by:
            return []
        ch = self.model_choices()
        if not ch["cands"]:
            return []
        from . import abilities
        return abilities.planners(ch["cands"], ch["profs"], self.turn.model_id)

    async def plan_on(self, model_id, messages, prompt, schema):
        """One planning call on another model (leased for it; the turn's own model stays the steps' default)."""
        rt = self.app.runtime
        overrides = None
        if not is_cloud(model_id):
            overrides = rt.fit(model_id, int(sum(len(str(m.get("content") or "")) for m in messages) / 3) + 6000, 1)
            if not is_cloud(self.turn.model_id):
                await self.turn.drop_model()      # one local model at a time: the turn's model is free to unload
            self.used.add(model_id)
        async with rt.lease(model_id, on_wait=self.turn.status, overrides=overrides) as server:
            with usage_purpose("planner"):
                return await self.app.llm.json(messages + [{"role": "user", "content": prompt}], schema,
                                               max_tokens=1400, temperature=0.2, server=server)

    def preset(self, items):
        """Steps given directly (team builder with tasks, the delegate tool): no planning call."""
        self.add([{"id": r.get("id") or f"t{i}", **r} for i, r in enumerate(items, 1)])
        return bool(self.tasks)

    # ------------------------------------------------------------------ planning
    async def plan(self, messages, allow_direct=True):
        """Ask the planner for a sequence of steps. False when it decides one agent should simply do the work."""
        turn = self.turn
        turn.status("The planner is looking at the request…")
        options = "; ".join(f"{h['id']}: {h.get('description', '')[:70]}" for h in turn.team_harnesses())
        from .runner import ROLE_HELP
        roster = ""
        if self.roster:
            roster = ("\nAgents you have (give every step to one of them with 'agent'; the same agent keeps its "
                      "context between its steps): " + "; ".join(
                          f"{r['name']} (harness {r.get('harness') or 'agent'}" +
                          (f", task hint: {r['task'][:200]}" if r.get("task") else "") + ")" for r in self.roster))
        direct = ("Choose approach 'direct' with no tasks when one agent can do this alone in about ten tool "
                  "steps or fewer — that is the usual case; a plan costs time. " if allow_direct else "")
        limit = min(self.max_tasks, 6)
        services = self.services_text()
        prompt = (
            "You plan work for AI agents on the user's computer. " + direct +
            f"Otherwise write a plan of 2 to {limit} steps for my last request (fewer is better). "
            + ("The steps run one after another, in the order you write them.\n" if self.sequence else
               "First look for the parts of the request that do not need each other (two topics to research, "
               "several files to process, separate sections to draft): write them in 'parts' and make each its own "
               "step with no depends_on — those steps run at the same time, on separate agents. A step that "
               "uses another step's result lists it in depends_on and starts when it is done.\n") +
            "- One agent does each step with tools (files in my folders, the web, Python and shell commands, memory, "
            "skills, connectors). goal: everything that agent needs to know (paths, sources, formats, limits); it "
            "sees only its goal and the results it builds on. done_when: a test the result can be checked against.\n"
            + (f"- {crew_facts(turn)}\n" if crew_facts(turn) else "")
            + ("- Connected services the agents have tools for (what each promises):\n" + services + "\n  When a "
               "service offers what a step needs, say in its goal which service and tool to use. Send an agent to "
               "search or browse the web only for what no service offers.\n" if services else "") +
            ("- depends_on: the ids of the earlier steps whose results this step needs; it receives them. With no "
               "depends_on a step receives the result of the step before it.\n" if self.sequence else
               "- depends_on: the ids of the steps whose results this step needs (it receives them and waits for "
               "them); write [] for a step that needs no other step's result — it starts at once, alongside the "
               "others. Left out, a step waits for the step before it.\n") +
            ("- team: true for a step that is itself a job of several parts (three sources to research and compare, "
               "a set of files to build): a sub-planner splits it and runs agents of its own at the same time, and "
               "hands back one result. Plain steps leave it out.\n" if self.can_nest() else "") +
            "- loop: true for a step that usually takes several rounds of try, check and fix (writing and running "
            "code, collecting until complete, drafting to a standard).\n"
            "- expects: names of files the step must save (leave out if none).\n"
            f"- role: {ROLE_HELP} harness: {options}. Use 'coder' for writing or running code"
            + (", and 'browser' for a step that has to use a website (clicking through, forms, a download behind "
               "a click)" if "browser" in self.harness_ids else "") + ".\n"
            "- Usual shapes: find → extract → analyse → write; write code → run and fix → review; get data → clean → "
            "chart → report; outline → draft → edit. Do not add a step only to check another step: every result is "
            "checked for you.\n"
            '- Two examples of good steps: {"id":"t1","name":"Collect prices","goal":"Read prices.csv in the project '
            'folder and list each product with its 2024 and 2025 price.","done_when":"a table with every product and '
            'both prices","harness":"agent"} then {"id":"t2","name":"Price changes","goal":"Using the table from t1, '
            'compute the percentage change per product with Python and save changes.csv.","done_when":"changes.csv '
            'exists and lists every product with its change","depends_on":["t1"],"loop":true,"expects":["changes.csv"]}.\n'
            + (sizing.planner_text() if self.size_steps else "")
            + (MAKE_TEXT if make_prop(self.db) else "") + self.assign_text() + self.models_text(allow_direct) +
            "- 'final' says what the final answer must contain." + roster)
        # 2.32.0: a model that measured clearly better at planning may take the planning over (Settings → Teams)
        better = self.better_planners()
        ids = self.choice_ids()
        handoff = ""
        if better and (self.db.setting("planner_model", "decide") or "decide") == "decide":
            handoff = ("\n- planner: if another model would plan this request clearly better, write its id in "
                       "'planner' and the reason in 'planner_why', and leave tasks empty: it writes the plan "
                       "instead (its plan takes a moment more; worth it for a request with several parts or hard "
                       "reasoning, not for a simple one). Models that planned better than you here: "
                       + "; ".join(f"{c['id']} ({why})" for c, why in better[:3]) + ".")
        schema = plan_schema(self.harness_ids, self.roles(), limit, allow_direct, self.agents(),
                             parts=not self.sequence, models=ids or None, skills=SKILL_IDS if ids else None,
                             planners=[c["id"] for c, _ in better[:3]] if handoff else None,
                             use_skills=self.skill_names() or None, grant=self.grantable() or None,
                             sized=self.size_steps, make=make_prop(self.db))
        out = None
        try:
            if better and (self.db.setting("planner_model", "decide") or "decide") == "best":
                c, why = better[0]
                out = await self.handed_plan(c, why, messages, prompt + " JSON only.", schema)
            if out is None:
                with usage_purpose("planner"):           # counted as the planner's work in Usage (2.27.0)
                    out = (await turn.complete(messages + [{"role": "user", "content": prompt + handoff + " JSON only."}],
                                               schema=schema, max_tokens=1400, temperature=0.2))["json"]
                c = next((c for c, _ in better if c["id"] == out.get("planner")), None) if handoff else None
                if c is not None:
                    again = await self.handed_plan(c, (out.get("planner_why") or "").strip(), messages,
                                                   prompt + " JSON only.", schema)
                    out = again or out
        except LLMError as exc:
            if allow_direct:
                turn.app.log(f"planning failed, one agent does the work: {exc}")
                return False
            out = {"approach": "team", "tasks": [{"id": "t1", "name": "Agent", "goal": self.overall,
                                                  "done_when": "the request is answered"}]}
            turn.note(f"The planner's plan could not be read ({str(exc)[:120]}); one agent takes the whole task.")
        if out.get("approach") != "team" or not out.get("tasks"):
            if allow_direct:
                await self.use_model_for_direct(out)
                return False
            out["tasks"] = [{"id": "t1", "name": "Agent", "goal": self.overall, "done_when": "the request is answered"}]
        self.final_hint = (out.get("final") or "").strip()
        known = set(self.choice_ids())
        for r in out["tasks"]:                 # 2.32.0: a model the run cannot use is no choice
            if isinstance(r, dict) and r.get("model") and r["model"] not in known:
                r.pop("model", None)
                r.pop("model_why", None)
        self.chain = self.chain_planned()
        stated = sum(len(t.get("depends_on") or []) for t in out["tasks"])
        if not self.roster:                    # 2.64.0: a small planner writes the same step twice
            out["tasks"] = distinct(out["tasks"], lambda t: t.get("goal") if isinstance(t, dict) else t)
        self.add(out["tasks"][:self.max_tasks])
        if not self.tasks:
            return False
        found = sum(len(t["depends_on"]) for t in self.tasks.values()) - stated
        reason = (out.get("reason") or "").strip()
        n = len(self.tasks)
        width = plan_width(self.tasks)
        self.logline(f"Planned {n} task{'s' if n > 1 else ''}"
                     + (" to run one after another" if self.sequence and n > 1 else
                        f", up to {width} at the same time" if width > 1 else "")
                     + (f": {reason}" if reason else ".")
                     + (f" Added {found} link{'s' if found != 1 else ''} between steps that the plan implied."
                        if found > 0 else ""))
        return True

    async def handed_plan(self, c, why, messages, prompt, schema):
        """The planning goes to a model that plans better; its plan is used. None when that call fails (the turn's
        own planner then plans as before)."""
        self.planned_by = c["id"]
        self.logline(f"Planning handed to {c['name']}" + (f": {why}." if why else "."))
        self.turn.status(f"{c['name']} is planning…")
        schema = dict(schema)
        props = dict(schema["properties"])
        props.pop("planner", None)
        props.pop("planner_why", None)
        schema["properties"] = props
        try:
            return await self.plan_on(c["id"], messages, prompt, schema)
        except Exception as exc:
            if isinstance(exc, asyncio.CancelledError):
                raise
            self.logline(f"{c['name']} could not plan ({type(exc).__name__}: {str(exc)[:120]}); planning here.")
            self.planned_by = None
            return None

    async def approve_plan(self):
        """Settings → Teams → 'Ask me before a plan starts'. Scheduled and auto-approved chats start right away."""
        turn = self.turn
        if not self.db.setting("plan_approval", False) or turn.auto_approve or turn.chat.get("origin") == "schedule":
            return
        lines = []
        for i, t in enumerate(self.tasks.values(), 1):
            f = t.get("forecast") or {}
            lines.append(f"{i}. {t['name']} — {_clip(t['goal'], 220)}"
                         + (f"\n   after {', '.join(t['depends_on'])}" if t["depends_on"] else "")
                         + (f"\n   about {pretty_tokens(f['tokens'])} tokens, {pretty_seconds(f['seconds'])}"
                            if f else ""))
        tool = Tool("run_plan", "", {}, None, "team", changes=True, label="Start this plan")
        if not await turn.approve(tool, {"steps": [t["name"] for t in self.tasks.values()]},
                                  "Run this plan?\n\n" + "\n".join(lines)):
            from .runner import TurnStopped
            raise TurnStopped("You declined the plan, so nothing was run. Change the request, or turn off "
                              "'Ask me before a plan starts' in Settings → Teams.")

    # ------------------------------------------------------------------ forecasting and sizing
    def harness_of(self, t):
        return self.app.harnesses.get(t.get("harness") or "agent") or {"id": "agent", "mode": "agent"}

    def reply_limit(self, t):
        """Room for one reply of this step: a limit set on purpose, else what its size gives (2.47.0), else the
        harness's, else the app's setting."""
        return int((t.get("limits") or {}).get("max_reply_tokens") or self.sized(t).get("max_reply_tokens")
                   or self.harness_of(t).get("max_reply_tokens") or self.db.setting("max_reply_tokens", 2048))

    def dep_budget(self, t):
        """Characters of each earlier result a step is given, so its brief fits the model's context."""
        n = max(1, len(t["depends_on"]))
        model = t.get("model") or self.turn.model_id
        top = 32768 if is_cloud(model) else self.app.runtime.ceiling(model)
        room = max(1200, top - 3000 - self.reply_limit(t) - 2500)
        return max(1200, min(9000 // n, room * 3 // n))

    async def forecast(self, t, brief=None):
        """Predict a step's tokens, context and time; raise its model's need for the run."""
        model = t.get("model") or self.turn.model_id
        fc = self.app.forecaster
        if brief is None:       # before it can start: its own text plus room for the results it will be given
            tokens, exact = estimate_tokens(self.brief(t, planned=True)), False
            tokens += sum(min(self.dep_budget(t) // 3, 1500) for _ in t["depends_on"])
        else:
            tokens, exact = await fc.count(brief, model)
        snaps = self.app.runtime.snapshots       # a saved snapshot means the system prompt and tools are not read
        saved = not is_cloud(model) and snaps.enabled() and any(snaps.folder(model).glob("*.bin"))
        f = fc.step(self.harness_of(t), model, tokens, self.reply_limit(t), exact=exact,
                    cached_fixed=saved or (model, t.get("harness")) in self.warm,
                    reserve=sizing.reserve(t.get("size")) if not (t.get("limits") or {}).get("max_reply_tokens")
                    else None)
        t["forecast"] = f
        t["brief_tokens"] = tokens
        if self.fit is not None and not is_cloud(model):
            self.fit.want(model, f["ctx"])
        return f

    async def size_run(self, messages):
        """Forecast every step and decide the context each model is loaded with for this run."""
        turn = self.turn
        if self.fit is not None and not is_cloud(turn.model_id):
            lead = sum(estimate_tokens(m["content"] if isinstance(m.get("content"), str) else
                                       json.dumps(m.get("content"), default=str)) for m in messages)
            self.fit.want(turn.model_id, int((lead + 3500 + min(turn.max_reply, 2048)) * 1.3))
        for t in self.tasks.values():
            if t["status"] == "waiting":
                await self.forecast(t)
        if self.fit is None:
            return
        said = []
        for model in dict.fromkeys(t.get("model") or turn.model_id for t in self.tasks.values()):
            if is_cloud(model):
                continue
            ov = self.fit.overrides(self.app.runtime, model)
            top = self.app.runtime.ceiling(model)
            said.append(f"{self.model_name(model)} with a {ov['ctx']:,}-token context"
                        + (f" (its setting allows {top:,})" if top > ov["ctx"] else ""))
        slots = self.size_slots()
        if slots:
            said.append(slots)
        total = sum((t.get("forecast") or {}).get("seconds", 0) for t in self.tasks.values())
        if said:
            self.logline("Forecast: this run needs " + "; ".join(said) + f". About {pretty_seconds(total)} of "
                         "model time.")

    def can_nest(self):
        """May a step of this run be a team of its own? Not one at a time, and not deeper than the setting."""
        return not self.sequence and self.depth < int(self.db.setting("max_team_depth", 2) or 0)

    def fleet(self):
        """Every run sharing this run's model sizing: this one, the runs of its sub-teams, and the run above."""
        if self.fit is None:
            return [self]
        return [o for o in self.app.orchestras.values() if getattr(o, "fit", None) is self.fit] or [self]

    def busy_on(self, model):
        """Agents working on a model across the whole hierarchy. A sub-team's step does not count: its planner
        only plans and checks (the reserved slot), and counting it would starve its own agents."""
        n = 0
        for o in self.fleet():
            for t in o.tasks.values():
                if t["status"] in ACTIVE and not t.get("team") and (t.get("model") or o.turn.model_id) == model:
                    n += 1
        return n

    def chain_planned(self):
        """Planned steps that state no need build on the step before. Side by side (2.31.0), a step must say
        depends_on: [] to run at once; one that says nothing still waits for the step before it."""
        return not self.roster

    def size_slots(self):
        """2.31.0 (auto): load each local model with as many reply slots as the plan has steps that can run at
        the same time on it (one more for the planner's checks), as far as memory allows. Sized once; never
        shrinks during a run (no reloading back and forth). Returns a line for the log, or ''."""
        if self.order != "auto" or self.fit is None or self.depth > 0:
            return ""                         # sub-teams use the slots the main planner sized (no reloads)
        lines = []
        cap = int(self.db.setting("max_parallel_agents", 4) or 4)
        for model in dict.fromkeys(t.get("model") or self.turn.model_id for t in self.tasks.values()):
            if is_cloud(model):
                continue
            scope = model if any(t.get("model") for t in self.tasks.values()) else None
            # a sub-team runs agents of its own: room for two
            width = min(cap, plan_width(self.tasks, scope) + sum(1 for t in self.tasks.values() if t.get("team")
                                                                and t["status"] == "waiting"))
            if width <= 1 or self.fit.slots.get(model, 1) >= width + 1:
                continue
            held = self.app.runtime.pool_holds(model, self.fit.tokens(model), top=self.fit.top.get(model))
            if held is not None:
                # 2.55.0: the model is loaded, and everything on it shares one pool of context. The run uses it
                # as it is: as many agents at a time as the pool holds (the planner takes its turn in the same
                # pool; nothing is kept aside for it), and no loading again for a wider team.
                n = min(width, held) + 1
            else:
                n = self.app.runtime.slots_for(model, self.fit.tokens(model), width + 1, top=self.fit.top.get(model))
            if n > self.fit.slots.get(model, 1):
                self.fit.slots[model] = n
            agents = max(1, self.fit.slots.get(model, 1) - 1)
            lines.append(f"{agents} agent{'s' if agents > 1 else ''} at a time on {self.model_name(model)}"
                         + (f" (the plan has {width} parts that can run together; the model is loaded with room "
                            f"for {agents})" if agents < width and held is not None else
                            f" (the plan has {width} parts that can run together; memory allows {agents})"
                            if agents < width else ""))
        return "; ".join(lines)

    # ------------------------------------------------------------------ running
    def deps_ready(self, t):
        return all(self.tasks.get(d, {}).get("status") == "done" for d in t["depends_on"])

    def deps_dead(self, t, _seen=None):
        """True when a step it needs failed or was cancelled, directly or further up the chain."""
        seen = _seen or set()
        seen.add(t["id"])
        for d in t["depends_on"]:
            dep = self.tasks.get(d)
            if not dep or d in seen:
                continue
            if dep["status"] in ("failed", "cancelled") or (dep["status"] == "waiting" and self.deps_dead(dep, seen)):
                return True
        return False

    def capacity(self, model):
        if is_cloud(model):
            return int(self.db.setting("cloud_max_parallel", 4))
        if self.order == "auto":
            # the run's reply slots on this model, one kept for the planner's checks (2.31.0)
            slots = (self.fit.slots.get(model, 1) if self.fit is not None else 1)
            return max(1, slots - 1)
        m = self.app.models.get_any(model) or {}
        return max(1, int((m.get("settings") or {}).get("parallel") or 1))

    def startable(self):
        running = [t for t in self.tasks.values() if t["status"] in ACTIVE or t["status"] == "review"]
        if self.sequence:
            # one step at a time, in plan order; a waiting step holds no model and no reply slot
            for t in self.tasks.values():
                if t["status"] != "waiting":
                    continue
                if not self.deps_ready(t):
                    missing = [d for d in t["depends_on"] if self.tasks.get(d, {}).get("status") != "done"]
                    t["wait_reason"] = ("cannot start: " if self.deps_dead(t) else "waiting for ") + ", ".join(missing)
                    continue
                if running:
                    t["wait_reason"] = f"next, after {running[0]['id']}"
                    return []
                t["wait_reason"] = None
                return [t]
            return []
        busy_agents = {t["agent"] for t in running if t.get("agent")}
        per_model = {}
        for t in running:
            per_model[t["model"]] = per_model.get(t["model"], 0) + 1
        if self.order == "auto":                # 2.31.0: slots are shared by every level of the hierarchy
            for m in list(per_model):
                if not is_cloud(m):
                    per_model[m] = self.busy_on(m)
        out = []
        # 2.32.0: steps on a model that is loaded (or online) first, so models are not swapped back and forth
        rt = getattr(self.app, "runtime", None)
        loaded = {s["model_id"] for s in (rt.loaded() if hasattr(rt, "loaded") else [])} | set(per_model) \
            | {self.turn.model_id}
        ready = sorted(self.tasks.values(), key=lambda t: 0 if is_cloud(t.get("model") or self.turn.model_id)
                       or (t.get("model") or self.turn.model_id) in loaded else 1)
        for t in ready:
            if t["status"] != "waiting" or not self.deps_ready(t):
                continue
            if len([r for r in running if not r.get("team")]) + len(out) >= self.max_parallel and not t.get("team"):
                t["wait_reason"] = "waiting for a free agent slot"
                continue
            if t.get("agent") and t["agent"] in busy_agents:
                t["wait_reason"] = f"{t['agent']} is busy with another task"
                continue
            model = t.get("model") or self.turn.model_id
            if self.order == "auto" and not is_cloud(model):
                other = next((m for m in per_model if m != model and not is_cloud(m) and per_model[m]), None)
                if other:
                    # local models side by side are what bloated memory before (2.5.0): one at a time
                    t["wait_reason"] = f"waiting for the steps on {self.model_name(other)} (one local model at a time)"
                    continue
            if not t.get("team") and per_model.get(model, 0) >= self.capacity(model):
                t["wait_reason"] = (f"waiting for a free reply slot on {self.model_name(model)}" if self.order == "auto"
                                    else f"waiting for {self.model_name(model)} (raise its Simultaneous replies to "
                                    "run more at once)")
                continue
            t["wait_reason"] = None
            if not t.get("team"):
                per_model[model] = per_model.get(model, 0) + 1
            if t.get("agent"):
                busy_agents.add(t["agent"])
            out.append(t)
        return out

    def connector_ids(self):
        turn = self.turn
        return list(turn.chat.get("connectors") or []) or list((turn.project or {}).get("connectors") or [])

    def services_text(self):
        """What the chat's connectors promise, for a planner: it writes 'use the X service' only if it knows
        that X has the endpoint (2.15.0). Built from what each server said when it was last connected."""
        ids = self.connector_ids()
        return self.app.connectors.digest(ids) if ids else ""

    def brief(self, t, planned=False, redo=None):
        """What an agent is told when its step starts: only its goal and the results it builds on."""
        ids = list(self.tasks)
        where = f"step {ids.index(t['id']) + 1} of {len(ids)}" if t["id"] in ids else "one step"
        parts = [f"You do {where} of a plan that a planner runs. Other agents do the other steps."]
        if t.get("team"):
            parts.append("This step is a job of several parts: you lead it. Plan it into steps for agents of your "
                         "own (the parts that do not need each other run at the same time), check their results, "
                         "and hand back one complete result for the step.")
        if self.overall and self.overall.strip() != t["goal"].strip():
            parts.append(f"Overall request (for context only — do just your task): {_clip(self.overall, 700)}")
        parts.append(f"Your task ({t['id']} “{t['name']}”): {t['goal']}")
        if t.get("done_when"):
            parts.append(f"Done when: {t['done_when']}")
        if t.get("expects"):
            # the exact paths (2.19.0): "team/guide.json" was read as a folder inside the team folder, and a
            # small model could not tell where its relative paths land
            parts.append("Leave these files, at exactly these paths (the app checks them):\n"
                         + "\n".join(f"- {self.expected_path(n)}" for n in t["expects"]))
        names = self.app.connectors.names(self.connector_ids())
        if names:
            parts.append("Connected services you have tools for: " + ", ".join(names) + ". When one of them offers "
                         "what your task needs, use its tools: they are made for it. Search or browse the web only "
                         "for what they do not offer.")
        deps = [self.tasks[d] for d in t["depends_on"] if d in self.tasks]
        if deps and not planned:
            budget = self.dep_budget(t)
            parts.append("Results you build on (accepted by the planner):\n\n" + "\n\n".join(
                f"### {d['id']} {d['name']}" + (" (incomplete: " + _clip(d.get('note'), 200) + ")" if d.get("partial") else "")
                + f"\n{handover.with_evidence(d['output'], d['evidence'], budget) if d.get('thin') and d.get('evidence') else _clip(d['output'], budget)}"
                + (f"\nFull text: {d['result_file']}" if d.get("result_file") and len(d["output"] or "") > budget else "")
                + (f"\nFiles: {', '.join(d['files'][:12])}" if d.get("files") else "") for d in deps))
        if redo:
            parts.append(redo)
        budget = sizing.budget_text(self.sized(t)) if not planned else ""
        if budget:
            parts.append(budget)
        parts.append(f"Shared team folder: {self.dir} — save files other agents or the final answer need there.\n"
                     "Use only the results above and what you find or compute with your tools. If something you need "
                     "is not there, say exactly what is missing and stop: never rebuild it from memory or from "
                     "earlier chats.\n"
                     "Work efficiently: use tools only as needed. If code fails, read the error, fix the cause and run "
                     "it again; check outputs before you rely on them. Use ask_lead only for a question the planner "
                     "can answer.\n"
                     + recovery.AGENT_RULES + "\n" + recovery.FAIL_FAST_RULE + "\n"
                     "Finish with your result: what you did, the result itself (facts, numbers, sources, file paths), "
                     "and whether 'done when' is met." + self.length_hint(t))
        return "\n\n".join(parts)

    def length_hint(self, t):
        """Writing is the slowest thing a local model does, so a result should be as long as it needs to be and
        no longer: about `writing_budget_seconds` of writing at this computer's speed, long material in a file."""
        budget = float(self.db.setting("writing_budget_seconds", 180) or 0)
        model = t.get("model") or self.turn.model_id
        local = budget > 0 and not is_cloud(model)
        words = None
        if local:
            _, writes = self.app.forecaster.speeds(model)
            words = int(max(120, min(700, writes * budget * 0.7)) // 10 * 10)
        if t.get("size") and not (t.get("limits") or {}).get("max_reply_tokens"):
            # 2.47.0: as long as the step's size says, and never longer than this computer writes in its time
            return sizing.length_text(t["size"], words)
        if not local:
            return ""
        return (f" Keep the reply under about {words} words; put anything longer (full texts, tables, code) in a "
                "file in the shared team folder and give its path.")

    def _files_since(self, since):
        try:
            return [str(p) for p in sorted(self.dir.rglob("*")) if p.is_file() and p.stat().st_mtime >= since - 1
                    and p.parent.name != "results"][:30]
        except OSError:
            return []

    async def admit(self, t, model):
        """Compare what loading the step's model needs with free memory; shrink the context if it would not fit."""
        if self.fit is None or is_cloud(model):
            return
        rt = self.app.runtime
        ov = self.fit.overrides(rt, model)
        mem = rt.memory(model, ov)
        if not mem["need"] or mem["need"] <= (mem["free"] + mem["reclaimable"]) * 0.9:
            return
        floor = max(4096, int(((t.get("forecast") or {}).get("prompt", 3000) + 1024) * 1.15))
        ctx = ov["ctx"]
        while ctx // 2 >= floor:
            ctx //= 2
            self.fit.cap[model] = ctx
            ov = self.fit.overrides(rt, model)
            mem = rt.memory(model, ov)
            if mem["need"] <= (mem["free"] + mem["reclaimable"]) * 0.9:
                self.logline(f"Memory is short: {self.model_name(model)} is loaded with a {ov['ctx']:,}-token context "
                             f"for {t['id']} (needs {mem['need'] / 2**30:.1f} GB, {mem['free'] / 2**30:.1f} GB free).")
                return
        self.logline(f"Memory is short for {t['id']}: {self.model_name(model)} needs about {mem['need'] / 2**30:.1f} GB "
                     f"and {mem['free'] / 2**30:.1f} GB is free. Trying anyway; close other apps if it fails.")

    async def start(self, t, text=None, fresh=False):
        if fresh:
            t.pop("before", None)              # a fresh agent has no earlier result of its own to compare with
        from .app_state import clean_limits
        parent = self.turn.chat
        model = t.get("model") or self.turn.model_id
        if model and not self.app.models.get_any(model):
            model = self.turn.model_id
        if t.get("auto_model") and not t.get("chat_id") and not t.get("chosen") and not is_cloud(model) \
                and self.db.setting("learned_model_choice", True):
            t["chosen"] = True                 # once per step: from what steps like this did on each model here
            picked, why = self.app.forecaster.choose(t.get("harness") or "agent", model,
                                                     [c["id"] for c in self.app.router.local()])
            if why and picked != model:
                self.logline(f"{t['id']} runs on {self.model_name(picked)}: {why}.")
                model = picked
        t["model"] = model
        if fresh:                                   # a new agent with an empty context
            if t.get("chat_id"):
                self.app.team_of_chat.pop(t["chat_id"], None)
                self.app.run_fit.pop(t["chat_id"], None)
            if t.get("agent") and self.agent_chats.get(t["agent"]) == t.get("chat_id"):
                self.agent_chats.pop(t["agent"], None)
            t["chat_id"] = None
        chat_id = t.get("chat_id") or (self.agent_chats.get(t["agent"]) if t.get("agent") else None)
        message = text or self.brief(t)
        limits = dict(t.get("limits") or {})
        if self.lean and not limits.get("tools") and (t.get("harness") or "agent") == "agent" and not t.get("full_kit"):
            groups = self.harness_of(t).get("tools")
            limits["tools"] = lean_kit(f"{t['goal']} {t.get('done_when') or ''}", groups)
        if t.get("may"):
            # what its team member was given in the set-up is a limit: the kit chosen for the step stays inside it
            limits["tools"] = [g for g in (limits.get("tools") or t["may"]) if g in t["may"]] or list(t["may"])
        t["kit"] = limits.get("tools")
        # 2.47.0: the step's size gives the limits nobody set on purpose (reply room, tool steps, minutes), and
        # light work does not think first (Settings: "Light steps think first" turns that back on)
        limits.update(self.sized(t))
        think = sizing.thinks(t.get("size"), bool(self.db.setting("light_steps_think", False))) \
            if self.size_steps and not t.get("team") else None
        if think is None and t.get("chat_id"):
            think = bool(self.db.setting("thinking_default", True))       # the same agent's next step may be heavier
        if not chat_id:
            message += self.skills_text(t)     # 2.46.0: a new agent starts with the skills its step was given
            name = t.get("agent") or t["name"]
            chat = self.app.create_chat(project_id=parent.get("project_id"), title=f"{name}: {t['goal'][:60]}",
                                        model=model, harness=t.get("harness") or "agent",
                                        connectors=parent.get("connectors"),
                                        folders=self.turn.folders() + [str(self.dir)], origin="agent",
                                        settings=clean_limits(limits), parent_chat_id=parent["id"],
                                        agent_name=name, thinking=think)
            chat_id = chat["id"]
            if t.get("agent"):
                self.agent_chats[t["agent"]] = chat_id
            await self.forecast(t, message)
        else:
            row = {"model": model, "harness": t.get("harness") or "agent", "settings": clean_limits(limits)}
            if think is not None:
                row["thinking"] = int(bool(think))
            self.db.update("chats", chat_id, row)
        await self.admit(t, model)
        t["chat_id"] = chat_id
        self.app.team_of_chat[chat_id] = (self, t["id"])
        if self.fit is not None:
            self.app.run_fit[chat_id] = self.fit
        if not is_cloud(model):
            self.used.add(model)
        t["attempts"] += 1
        t["status"] = "running"
        t["started_at"] = time.time()
        t["timed_out"] = False
        t.pop("flag", None)                    # a new round starts with a clean slate (2.20.0)
        # a step may run this long before it is stopped: generous against the forecast and the reply time limit
        minutes = self.step_minutes(t)
        if t.get("team"):                      # a sub-team runs a plan of its own
            minutes = max(minutes, float(self.db.setting("team_time_limit_minutes", 120) or 120) / 2)
        t["deadline"] = time.monotonic() + max((minutes + 10) * 60, (t.get("forecast") or {}).get("seconds", 0) * 4)
        payload = {"auto_approve": self.turn.auto_approve, "policy": getattr(self.turn, "policy", None)}
        if t.get("team"):
            # 2.31.0: this step's agent is a sub-planner: it splits the step and runs agents of its own
            payload.update({"sub_team": True, "team_depth": self.depth + 1})
        job = self.app.start_turn(chat_id, message, kind="agent", payload=payload)
        t["job_id"] = job["id"]
        self.handles[t["id"]] = self.app.spawn(self._watch(t, job["id"]))
        self.save()
        self.publish()

    async def _watch(self, t, job_id):
        task = self.app.jobs.tasks.get(job_id)
        while task:
            try:
                await asyncio.shield(task)
            except asyncio.CancelledError:
                if not task.done():
                    raise
            except Exception:
                pass
            nxt = self.app.jobs.running_for_chat(t["chat_id"])   # a message sent to it ran as a follow-up
            task = self.app.jobs.tasks.get(nxt) if nxt else None
            if task:
                t["job_id"] = nxt
        job = self.db.get("jobs", t["job_id"]) or {}
        msg = self.db.one("SELECT content, meta_json FROM messages WHERE chat_id=? AND role='assistant' "
                          "ORDER BY created DESC, rowid DESC LIMIT 1", (t["chat_id"],)) or {}
        meta = msg.get("meta") or {}
        error = meta.get("error") or (job.get("error") if job.get("status") != "done" else None)
        t["error"] = error
        t["files"] = self._files_since(t.get("started_at") or 0)
        # 2.47.0: what the step hands back is put together by code (handover.py): its closing text, or what it
        # wrote before its last tool call, and the content of the files it left as read from the disk
        try:
            pk = handover.packet(msg.get("content"), meta.get("steps"), t["files"],
                                 [str(self.expected_path(n)) for n in t.get("expects") or [] if self.has_output(n)],
                                 bases=[str(self.dir)] + list(self.turn.folders()))
        except Exception as exc:               # reading the result must never lose it
            self.app.log(f"reading what {t['id']} handed back: {type(exc).__name__}: {exc}")
            pk = {"result": msg.get("content") or "", "evidence": "", "files": [], "thin": False, "handed": "",
                  "source": "reply"}
        t["output"], t["evidence"], t["thin"], t["handed"] = pk["result"], pk["evidence"], pk["thin"], pk["handed"]
        t["files"] = list(dict.fromkeys(pk["files"] + t["files"]))[:30]
        if pk["handed"] and not meta.get("fail_fast"):
            self.logline(f"{t['id']}" + (f" ({t['agent']})" if t.get("agent") else "") + f" {pk['handed']}.")
        # 2.47.0: a step that used up its tool steps or its room to write was sized too small (review: one size up)
        notes = " ".join(str(s.get("text") or "") for s in meta.get("steps") or [] if s.get("type") == "note")
        t["outgrew"] = [k for k, mark in (("work", "steps this harness allows"), ("writes", "reached its length limit"))
                        if mark in notes]
        t["failures"] = recovery.tool_failures(meta.get("steps"))     # what its tools reported as failed
        t["guard"] = meta.get("guard")                                # why it stopped using tools, if the app made it
        if meta.get("fail_fast") and not t.get("flag"):              # (live, flag() has already set it)
            t["flag"] = {**meta["fail_fast"], "mono": time.monotonic()}
        t["progressing"] = recovery.progressing(meta.get("steps"), meta.get("guard"))
        from .runner import private_tool_names
        if any(s.get("type") == "tool" and s.get("name") in private_tool_names() for s in meta.get("steps", [])):
            self.turn.private.add("files")        # its result may quote your files: ask before it goes online
        stats = meta.get("stats") or {}
        if stats.get("cost"):
            self.turn.stats["cost"] = round(float(self.turn.stats.get("cost") or 0) + float(stats["cost"]), 6)
        tokens = int(stats.get("prompt_tokens") or 0) + int(stats.get("cached_tokens") or 0) + \
            int(stats.get("output_tokens") or 0)
        used = t.get("used") or {"tokens": 0, "seconds": 0}
        t["used"] = {"tokens": used["tokens"] + tokens, "seconds": round(used["seconds"] + float(stats.get("seconds") or 0)),
                     "peak": max(int(used.get("peak") or 0), int(stats.get("peak_prompt") or 0)),
                     # the timeline of a step: what was read, what came from the cache, what was written
                     "read": int(used.get("read") or 0) + int(stats.get("prompt_tokens") or 0),
                     "cached": int(used.get("cached") or 0) + int(stats.get("cached_tokens") or 0),
                     "written": int(used.get("written") or 0) + int(stats.get("output_tokens") or 0),
                     "calls": int(used.get("calls") or 0) + int(stats.get("model_calls") or 0),
                     "tools": int(used.get("tools") or 0) + sum(1 for s in meta.get("steps", []) if s.get("type") == "tool")}
        ok = not error and bool(t["output"])
        try:
            if t["attempts"] == 1 or t.get("_fresh"):   # later rounds in the same chat start from a longer prompt
                self.app.forecaster.record(t.get("harness") or "agent", t["model"], stats,
                                           int(t.get("brief_tokens") or 0), ok)
            self.warm.add((t["model"], t.get("harness")))
        except Exception as exc:
            self.app.log(f"learning from step {t['id']}: {type(exc).__name__}: {exc}")
        if t["status"] != "cancelled":
            t["status"] = "review"
            t["result_state"] = "stopped" if job.get("status") == "cancelled" else ("failed" if not ok else "done")
        await self.events.put(("finished", t["id"]))
        self.wake()

    def settle(self, t, status, note=None):
        t["status"] = status
        if note:
            t["note"] = note
        if status == "done":
            self._save_result(t)
        self.settled[t["id"]].set()
        if status in ("cancelled",) and t.get("job_id"):
            self.app.jobs.cancel(t["job_id"])
        if self.outcome == "done":             # (not while a stopped run is being wound down: its saved state stays)
            self.save()

    def _save_result(self, t):
        """Every accepted result is a file in the team folder: later steps can read all of it, and the run's
        state lives in files rather than in a growing conversation."""
        try:
            folder = self.dir / "results"
            folder.mkdir(parents=True, exist_ok=True)
            slug = re.sub(r"[^a-z0-9]+", "-", t["name"].lower()).strip("-")[:40] or "result"
            path = folder / f"{t['id']}-{slug}.md"
            path.write_text(f"# {t['id']} {t['name']}\n\nGoal: {t['goal']}\n\n"
                            + (f"Incomplete: {t.get('note')}\n\n" if t.get("partial") else "")
                            + (t.get("output") or ""), encoding="utf-8")
            t["result_file"] = str(path)
        except OSError:
            pass

    # ------------------------------------------------------------------ the loop of one step: check, then fix
    def code_check(self, t):
        """Checks that cost no model call. Returns the problems found (an empty list passes)."""
        problems = []
        if t.get("error"):
            problems.append(f"it ended with an error: {t['error'][:300]}")
        if not (t.get("output") or "").strip():
            problems.append("it gave no result")
        for name in t.get("expects") or []:
            if not self.has_output(name):
                problems.append(f"the file {self.expected_path(name)} was not saved")
        return problems

    def expected_path(self, name):
        """Where a file a step must leave belongs: an absolute path as it is; otherwise in the team folder, with a
        leading "team/" (how planners often write it) taken off."""
        p = Path(str(name).strip().strip('"'))
        if p.is_absolute():
            return p
        parts = [x for x in p.parts if x not in (".", "")]
        if len(parts) > 1 and parts[0].lower() in ("team", self.dir.name.lower()):
            parts = parts[1:]
        return self.dir.joinpath(*parts) if parts else self.dir

    def has_output(self, name):
        """The file is at its expected path, or (as before 2.19.0) a file of that name is anywhere in the team
        folder, and it is not empty."""
        p = self.expected_path(name)
        try:
            if p.is_file() and p.stat().st_size > 0:
                return True
            return any(f.name.lower() == p.name.lower() and f.stat().st_size > 0 for f in self.dir.rglob("*") if f.is_file())
        except OSError:
            return False

    async def verify(self, t):
        """A short, strict check by the planner's model: does the result meet 'done when'? (met, what is missing)"""
        if not self.verify_results or not (t.get("done_when") or "").strip():
            return True, ""
        turn = self.turn
        self.checks += 1
        turn.status(f"Checking the result of {t['id']}…")
        ctx = turn.ctx_tokens()
        room = max(1500, min(9000, (ctx - 1200) * 3))
        user = (f"Task: {_clip(t['goal'], 600)}\n\nAcceptance test (done when): {t['done_when']}\n\n"
                f"Result:\n{handover.with_evidence(t['output'], t.get('evidence'), room)}"
                + (f"\n\nFiles saved: {', '.join(t['files'][:12])}" if t.get("files") else ""))
        checker = self.check_model()
        try:
            if checker:                        # a smaller local model does the check (Settings → Teams)
                overrides = None
                if self.fit is not None:
                    self.fit.want(checker, 6000)
                    overrides = self.fit.overrides(self.app.runtime, checker)
                self.used.add(checker)
                async with self.app.runtime.lease(checker, on_wait=turn.status, overrides=overrides) as server:
                    with usage_purpose("check"):
                        out = await self.app.llm.json([{"role": "system", "content": VERIFY_SYSTEM},
                                                       {"role": "user", "content": user}], VERIFY_SCHEMA,
                                                      max_tokens=220, server=server)
            else:
                await turn.hold_model()
                with usage_purpose("check"):
                    out = (await turn.complete([{"role": "system", "content": VERIFY_SYSTEM},
                                                {"role": "user", "content": user}], schema=VERIFY_SCHEMA,
                                               max_tokens=220, temperature=0.1))["json"]
        except Exception as exc:               # the check itself failed: code checks passed, so accept and say so
            if isinstance(exc, asyncio.CancelledError):
                raise
            turn.app.log(f"checking {t['id']} failed: {type(exc).__name__}: {exc}")
            self.logline(f"The check of {t['id']} could not be made ({type(exc).__name__}); its result is accepted "
                         "on the code checks alone.")
            return True, ""
        finally:
            if not is_cloud(turn.model_id):
                await turn.drop_model()        # the next step gets the model
        return bool(out.get("met")), (out.get("reason") or "").strip()

    def check_model(self):
        """The model that checks results when it is not the planner's own: 'check_model' in Settings is empty
        (the planner's model), 'smallest' (the smallest installed local model, if smaller than the planner's),
        or a model's id. A small model checks in a fraction of the time; whether its verdicts are good enough
        on a given computer is what the evaluation (Settings) is for."""
        choice = self.db.setting("check_model", "") or ""
        if not choice or choice == "planner":
            return None
        rows = [r for r in self.db.all("SELECT id, size FROM models") if r.get("size")]
        mine = next((r["size"] for r in rows if r["id"] == self.turn.model_id), None)
        if choice == "smallest":
            rows = sorted((r for r in rows if r["id"] != self.turn.model_id), key=lambda r: r["size"])
            if rows and (mine is None or rows[0]["size"] < mine * 0.75 or is_cloud(self.turn.model_id)):
                return rows[0]["id"]
            return None
        return choice if any(r["id"] == choice for r in rows) and choice != self.turn.model_id else None

    def keep_best(self, t, problems, hard):
        """Remember the best attempt so far (no hard problem beats one with; then the longer result)."""
        score = (0 if hard else 1, len(t.get("output") or ""))
        best = t.get("best")
        if not best or score > best["score"]:
            t["best"] = {"score": score, "output": t.get("output") or "", "files": list(t.get("files") or []),
                         "problems": list(problems), "hard": hard, "evidence": t.get("evidence") or "",
                         "thin": bool(t.get("thin"))}

    async def review(self, t):
        """A step's agent finished: accept it, send it round again, or stop the loop with the best attempt."""
        if t["status"] != "review":
            return
        state = t.get("result_state")
        if state == "stopped" and not t.get("timed_out"):
            self.settle(t, "failed", "stopped")
            self.logline(f"{t['id']} was stopped.")
            return
        if t.get("flag") and not t.get("timed_out"):   # it stopped fast: no check, the planner decides by rule
            return await self.fast_review(t, t["flag"])
        # 2.71.0: did this round change anything? An agent may say that the objection is wrong ("Already there: …"):
        # then the result it was about is the one that counts, not the one line that says so
        before, claim = t.pop("before", None), None
        if before and not t.get("timed_out"):
            claim = reason.dispute(t.get("output"))
            if claim is not None:
                t["output"], t["evidence"], t["thin"] = before["output"], before["evidence"], before["thin"]
                t["files"] = list(dict.fromkeys(before["files"] + (t.get("files") or [])))
        problems = self.code_check(t) if not t.get("timed_out") else ["it ran past its time limit and was stopped"]
        hard = bool(problems)
        same = bool(before) and not hard and before["prints"] == self.prints(t) and (
            claim is not None or reason.unchanged(before["output"], t.get("output")))
        if not problems and t.get("expects") and recovery.files_only(t.get("done_when"), t["expects"]):
            # 'done when' asks only for files, and code found them all: accepted at once, no model call (2.20.0)
            t["kind"] = None
            self.judge(t, True)
            self.settle(t, "done", None if t["attempts"] == 1 else f"passed in round {t['attempts']}")
            self.logline(f"Accepted {t['id']}: its files are there" + (f" (round {t['attempts']})" if t["attempts"] > 1
                                                                       else "") + ".")
            return
        if same:                               # nothing changed: the check would say the same, so it is not asked again
            problems = [t["feedback"][-1]]
            self.logline(f"{t['id']} " + ("says that what was asked for is already there." if claim is not None
                                          else "came back with the same result as before."))
        elif not problems:
            met, missing = await self.verify(t)
            if met:
                t["kind"] = None
                self.judge(t, True)
                self.settle(t, "done", None if t["attempts"] == 1 else f"passed in round {t['attempts']}")
                self.logline(f"Accepted {t['id']}" + (f" in round {t['attempts']}" if t["attempts"] > 1 else "") + ".")
                return
            problems = [missing or "it does not meet its 'done when'"]
        why = "; ".join(problems)
        repeated = any(same_objection(x, why) or reason.alike(x, why) for x in t["feedback"])
        look = None
        if not hard and t["attempts"] > 1 and int(t.get("looks") or 0) < 2 and (
                same or repeated or t["attempts"] >= t["rounds"]):
            look = await self.second_look(t, why, same, claim)
            if look and look["next"] == "accept":
                t["kind"] = None
                self.judge(t, True)
                self.settle(t, "done", f"passed on a second look in round {t['attempts']}")
                self.logline(f"Accepted {t['id']} on a second look: the check had overlooked “{_clip(look['say'], 160)}”.")
                return
            if look and look["next"] == "new_test":
                t["done_when_was"], t["done_when"] = t.get("done_when_was") or t["done_when"], look["say"]
                self.logline(f"The test of {t['id']} was corrected ({_clip(look['why'], 200)}): “{t['done_when']}”.")
                met, missing = await self.verify(t)
                if met:
                    t["kind"] = None
                    self.judge(t, True)
                    self.settle(t, "done", f"passed the corrected test: {t['done_when']}")
                    self.logline(f"Accepted {t['id']} on its corrected test.")
                    return
                why = missing or "it does not meet the corrected 'done when'"
                problems, repeated, same = [why], False, False
        self.keep_best(t, problems, hard)
        self.resize(t)
        # what kind of failure this was decides what the next round changes (recovery.py)
        kind = recovery.classify(t.get("error"), timed_out=t.get("timed_out"), guard=t.get("guard"),
                                 failures=t.get("failures"), objection=None if hard else why, repeated=repeated)
        t["kind"] = kind
        rec = recovery.record(t, why, kind, minutes=self.step_minutes(t))
        earlier = [r for r in self.failures if r["step"] == t["id"] and r["class"] == rec["class"]
                   and r["sig"] == rec["sig"]]
        self.failures.append(rec)
        if t["attempts"] >= t["rounds"] or self.finished:
            return self.exhausted(t, why)
        if kind in ("permission", "missing"):          # another round cannot give what is not there
            rec["change"] = "not tried again: " + recovery.CLASSES[kind]["label"]
            return self.exhausted(t, why)
        if look and look["next"] == "stop":            # 2.71.0: the second look found that no round can change it
            rec["change"] = "not tried again: " + _clip(look["say"] or look["why"], 160)
            return self.exhausted(t, why + (f" ({_clip(look['say'], 200)})" if look["say"] else ""))
        t["feedback"].append(why)
        if look and look["say"]:
            t["feedback"].append(look["say"])          # … and what it says now is not said again either
        t["note"] = why
        model = t["model"]
        if kind == "transient" and len(earlier) < recovery.CLASSES["transient"]["repeat"]:
            wait = float(self.db.setting("retry_wait_seconds", 15)) * 3 ** len(earlier)
            rec["change"] = f"the same again after {wait:g} seconds"
            self.logline(f"{t['id']} met a passing fault ({why[:120]}): the same again in {wait:g} seconds.")
            await asyncio.sleep(wait)
            t["_fresh"] = False
            return await self.start(t, "That looked like a passing fault, not a mistake of yours: "
                                    + _clip(why, 300) + "\n\nDo the same once more, then finish your task and reply "
                                    "with the complete result.")
        if kind == "timeout" and t.get("progressing") and not t.get("more_time"):
            minutes, more = self.step_minutes(t), self.more_time(t)
            if more:
                t["more_time"], t["_fresh"] = True, False
                rec["change"] = f"more time: {minutes:g} → {more:g} minutes"
                self.logline(f"{t['id']} ran out of time while it was still getting somewhere: it gets {more:g} "
                             f"minutes instead of {minutes:g} and continues.")
                return await self.start(t, f"You ran out of time while you were still getting somewhere. You now "
                                        f"have {more:g} minutes. Continue from where you stopped: do not redo what "
                                        "is already done. Then reply with the complete result.")
        if kind == "memory" and self.fit is not None and not is_cloud(model):
            now_ctx = self.fit.overrides(self.app.runtime, model)["ctx"]
            if now_ctx > 4096:
                self.fit.cap[model] = max(4096, now_ctx // 2)
                rec["change"] = f"a smaller context ({self.fit.cap[model]:,} tokens)"
                self.logline(f"{t['id']} ran out of memory; {self.model_name(model)} is reloaded with a "
                             f"{self.fit.cap[model]:,}-token context.")
        elif kind == "context" and self.fit is not None and not is_cloud(model):
            self.fit.cap.pop(model, None)
            self.fit.want(model, self.fit.tokens(model) * 2)
            rec["change"] = f"a larger context ({self.fit.overrides(self.app.runtime, model)['ctx']:,} tokens)"
            self.logline(f"{t['id']} did not fit its context; {self.model_name(model)} gets a larger one "
                         f"({self.fit.overrides(self.app.runtime, model)['ctx']:,} tokens).")
        twice = bool(earlier)                 # the same failure as an earlier round of this step
        fresh = (repeated or same or twice or kind in ("timeout", "stall", "context", "memory", "transient")
                 or bool(look and look["next"] == "other_way")) and not (look and look["next"] == "correct")
        t["_fresh"] = fresh
        if fresh:
            t["full_kit"] = True              # a fresh attempt gets every tool of its harness
            before = t["model"]
            if self.escalate and (repeated or twice):
                self.step_up(t)
            if twice and t["model"] == before and t.get("tried_fresh") == rec["sig"]:
                # a fresh agent already failed this very way: a third identical attempt would fail the same
                rec["change"] = "not tried again the same way"
                return self.exhausted(t, why + " (the same failure again, and nothing was left to change)")
            if twice:
                t["tried_fresh"] = rec["sig"]
            rec["change"] = (rec["change"] + ", " if rec["change"] else "") + "a fresh agent" + (
                f" on {self.model_name(t['model'])}" if t["model"] != before else "") + " told to go another way"
            self.logline(f"Round {t['attempts'] + 1} of {t['rounds']} for {t['id']} with a fresh agent"
                         + (" (the same result again)" if same else " (the same objection twice)" if repeated else
                            " (the same failure twice)" if twice else f" ({kind})") + f": {why[:160]}")
            avoid = "; ".join(f"{f['tool']}" + (f" ({f['what']})" if f.get("what") else "") + f": {f['error'][:110]}"
                              for f in (t.get("failures") or [])[:3])
            await self.start(t, self.brief(t, redo=(
                f"An earlier attempt at this task did not pass: {_clip(why, 500)}\n"
                + (f"What failed in it (do not do these again the same way): {avoid}\n" if avoid else "")
                + (f"What to do differently: {_clip(look['say'], 500)}\n" if look and look["say"] else "")
                + self.left_text(t)
                + "Take a different approach this time" +
                (", and keep it short: work in smaller pieces and read less at once." if kind in ("timeout", "context", "memory") else "."))),
                fresh=True)
        else:
            say = look["say"] if look and look["next"] == "correct" else ""
            rec["change"] = "the same agent was told what to fix" + (", in a new way" if say else "")
            self.logline(f"Round {t['attempts'] + 1} of {t['rounds']} for {t['id']}: {(say or why)[:160]}")
            t["before"] = {"output": t.get("output") or "", "evidence": t.get("evidence") or "", "thin": bool(t.get("thin")),
                           "files": list(t.get("files") or []), "prints": self.prints(t)}
            await self.start(t, "The planner reviewed your result and asks for this:\n" + _clip(why, 800)
                             + (f"\nWhat to change: {_clip(say, 600)}" if say else "")
                             + "\n\nFix it, check it, and reply with the complete corrected result."
                             + ("" if hard else " " + reason.DISPUTE_RULE))

    # ------------------------------------------------------------------ thought, reason, logic (2.71.0)
    def prints(self, t):
        """The files of a step by their content, to tell whether a round changed any of them."""
        out = {}
        for name in list(t.get("files") or []) + [str(self.expected_path(n)) for n in t.get("expects") or []]:
            p = Path(name)
            try:
                out[p.name] = hashlib.sha1(p.read_bytes()).hexdigest() if p.stat().st_size < 20_000_000 else str(p.stat().st_mtime_ns)
            except OSError:
                continue
        return out

    async def second_look(self, t, why, same, claim=None):
        """The disagreement goes in circles, or is about to end in a failure: the planner looks at it once more, and at
        its own check. What it answers is weighed by code (reason.conclude). None when it could not be asked."""
        turn = self.turn
        t["looks"] = int(t.get("looks") or 0) + 1
        self.checks += 1
        turn.status(f"Looking again at {t['id']}: is it the result that is wrong, or the check?")
        room = max(1500, min(9000, (turn.ctx_tokens() - 1800) * 3))
        result = handover.with_evidence(t["output"], t.get("evidence"), room)
        said = list(dict.fromkeys([*t["feedback"], why]))
        note = ("The agent changed nothing after the last objection" + (f" and says it is already there: “{_clip(claim, 300)}”" if claim else "")
                + ".") if same else ""
        try:
            await turn.hold_model()
            with usage_purpose("check"):
                out = (await turn.complete([{"role": "system", "content": reason.QUESTION},
                                            {"role": "user", "content": reason.ask(_clip(t["goal"], 700), t.get("done_when"), result, said[-4:], note)}],
                                           schema=reason.SCHEMA, max_tokens=520, temperature=0.2))["json"]
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            turn.app.log(f"a second look at {t['id']} failed: {type(exc).__name__}: {exc}")
            return None
        finally:
            if not is_cloud(turn.model_id):
                await turn.drop_model()
        look = reason.conclude(out, result, said, retested=bool(t.get("done_when_was")))
        words = {"accept": "the result was right", "new_test": "the test was wrong", "correct": "a new instruction",
                 "other_way": "another way", "stop": "no round can change it"}[look["next"]]
        self.logline(f"Second look at {t['id']}: {words}" + (f" — {_clip(look['why'], 200)}" if look["why"] else "") + ".")
        return look

    # ------------------------------------------------------------------ fail fast (2.20.0)
    def flag(self, tid, entry):
        """An agent of this run cannot finish: it said so (report_failure) or the app stopped it (a tripwire). The
        entry is written to the register now, shown in the run's log and in the task's trail (Activity), and the
        planner is woken; the agent's turn ends without another model call."""
        t = self.tasks.get(tid)
        if not t or t["status"] != "running":
            return
        entry.update(step=tid, name=t["name"], agent=t.get("agent"), round=t["attempts"],
                     second=round(time.monotonic() - self.started, 1))
        t["flag"] = entry
        self.register.append(entry)
        del self.register[:-200]
        need = recovery.NEEDS.get(entry.get("need"))
        line = ((f"{tid}" + (f" ({t['agent']})" if t.get("agent") else "") + " reported that it cannot finish"
                 if entry.get("by") == "agent" else f"The app stopped {tid} at once")
                + f": {_clip(entry.get('reason'), 200)}" + (f"; it needs {need}" if need else ""))
        self.logline(line)
        self.app.jobs.trail(self.turn.job["id"], line, "note", ok=False)
        self.wake()

    def decided(self, t, flag, text):
        """The planner's decision about an entry of the register, with the seconds it took from the moment the
        entry was written (model calls are not part of it: a decision that needs one is timed to the hand-over)."""
        secs = round(max(0.0, time.monotonic() - float(flag.get("mono") or time.monotonic())), 2)
        flag.update(decision=text, decided_in=secs)
        if not any(e is flag for e in self.register):
            self.register.append(flag)
        line = f"{t['id']}: decided in {secs:.1f} s — {text}."
        self.logline(line)
        self.app.jobs.trail(self.turn.job["id"], line, "note")

    def left_text(self, t):
        """What an earlier attempt at a step left behind, for the fresh agent that takes it over (2.47.0): it
        checks and keeps what is right instead of doing all of it again."""
        files = [f for f in (t.get("files") or []) if Path(f).is_file()][:8]
        if not files:
            return ""
        return ("It left these files. Read them first and keep what is right: redo only what is wrong or "
                "missing, not the whole task:\n" + "\n".join(f"- {f}" for f in files) + "\n")

    def redo_text(self, flag, hint=""):
        """What a fresh agent is told about the attempt that stopped before it."""
        avoid = "; ".join(f"{f['tool']}: {_clip(f.get('error'), 110)}" for f in (flag.get("failures") or [])[:3])
        need = recovery.NEEDS.get(flag.get("need"))
        return (f"An earlier attempt at this task stopped early: {_clip(flag.get('reason'), 400)}\n"
                + (f"It said it needed {need}" + (f" ({_clip(flag.get('detail'), 200)})" if flag.get("detail") else "")
                   + ".\n" if need else "")
                + (f"What failed in it (do not do these again the same way): {avoid}\n" if avoid else "")
                + (hint + "\n" if hint else "") + "Take a different approach this time.")

    def handover(self, t, flag):
        """A step that needs a tool its agent does not have goes to an agent that has it: the same agent with all of
        its harness's tools when its lean kit left the tool out, else another harness of the team that has it.
        Returns what was changed, or None when no agent has it."""
        wanted = flag.get("wanted")
        if not wanted:
            return None
        from .tools import GROUPS, ON_REQUEST, builtin_tools
        group = next((x.group for x in builtin_tools() if x.name == wanted), None)
        if not group or (group == "python" and not self.db.setting("allow_python", True)):
            return None

        def groups_of(h):
            g = h.get("tools")
            everything = {x for x in GROUPS if x not in ON_REQUEST}
            if g is None:
                return everything if h.get("mode", "agent") != "chat" else set()
            return (everything | {x for x in g if x in ON_REQUEST}) if "*" in g else set(g)
        current = self.harness_of(t)
        kit = (t.get("limits") or {}).get("tools") or t.get("kit")
        if t.get("may") and group not in t["may"]:
            return None                        # 2.46.0: the set-up does not give this agent that tool: nobody adds it
        if group in groups_of(current) and kit and group not in kit:
            t["full_kit"] = True
            t["limits"] = {k: v for k, v in (t.get("limits") or {}).items() if k != "tools"}
            return f"the same kind of agent with all its tools ({wanted} was not in its kit)"
        for h in self.turn.team_harnesses():
            if h["id"] != current.get("id") and group in groups_of(h):
                t["harness"], t["full_kit"] = h["id"], True
                t["limits"] = {k: v for k, v in (t.get("limits") or {}).items() if k != "tools"}
                return f"handed to a {h.get('name') or h['id']} agent, which has {wanted}"
        return None

    async def fast_review(self, t, flag):
        """An agent's round ended fast (2.20.0): it reported that it cannot finish, or the app stopped it. It is not
        checked: the failure is plain. What happens next is decided by rule where the answer is clear (recovery.
        fast_rule): a passing fault is tried again, a missing tool goes to an agent that has it, a stronger model or
        more time is given where that is what it needs, files not left are asked for with save_to, and what only
        the user can give is asked for. Where it is not clear, fast_settle decides (a planned run: a fresh agent
        told what failed; a long-running task: its planner, with the entry in hand)."""
        why = flag.get("reason") or "it could not finish"
        kind = flag.get("class") or "approach"
        t["kind"] = kind
        self.keep_best(t, [why], True)
        rec = recovery.record(t, why, kind, minutes=self.step_minutes(t))
        rec.update(by=flag.get("by"), need=flag.get("need"))
        earlier = [r for r in self.failures if r["step"] == t["id"] and r["class"] == rec["class"]
                   and r["sig"] == rec["sig"]]
        self.failures.append(rec)
        t["feedback"].append(why)
        t["note"] = why
        rule = recovery.fast_rule(flag)
        flag["rule"] = rule
        last = t["attempts"] >= t["rounds"] or self.finished
        if not last and rule == "retry" and len(earlier) < recovery.CLASSES["transient"]["repeat"]:
            wait = float(self.db.setting("retry_wait_seconds", 15)) * 3 ** len(earlier)
            rec["change"] = f"the same again after {wait:g} seconds"
            self.decided(t, flag, f"a passing fault: the same again after {wait:g} seconds")
            await asyncio.sleep(wait)
            t["_fresh"] = False
            return await self.start(t, "That looked like a passing fault, not a mistake of yours: " + _clip(why, 300)
                                    + "\n\nDo the same once more, then finish your task and reply with the complete "
                                    "result.")
        if not last and rule == "more_time":
            minutes, more = self.step_minutes(t), self.more_time(t)
            if more:
                t["more_time"], t["_fresh"] = True, False
                rec["change"] = f"more time: {minutes:g} → {more:g} minutes"
                self.decided(t, flag, f"more time: {minutes:g} → {more:g} minutes")
                return await self.start(t, f"You stopped: {_clip(why, 300)}. You now have {more:g} minutes. Continue "
                                        "from where you stopped: do not redo what is already done. Then reply with "
                                        "the complete result.")
        change, hint = None, ""
        if rule == "install" and (last or earlier or not self.db.setting("install_programs", True)):
            rule = flag["rule"] = "handover"      # installing was already tried (or is off): as before
        if not last and rule == "install":
            change = "a fresh agent that installs what is missing first"
            hint = ("What stopped the last agent is a program that is not installed. Install it first with "
                    "install_program (check_only says how it would be installed; kind browser for the browser "
                    "tools' browser), then do the step. Do not report that it is missing.")
        elif not last and rule == "handover":
            change = self.handover(t, flag)
            if not change:
                rule = flag["rule"] = "ask"
        elif not last and rule == "stronger":
            before = t["model"]
            if self.escalate:
                self.step_up(t)
            if t["model"] != before:
                change = f"a stronger model: {self.model_name(t['model'])}"
        elif not last and rule == "output" and not earlier:
            change = "a fresh agent told to save each file with save_to"
            hint = ("Leave each file at its exact path: pass save_to on the tool call whose answer is the file's "
                    "content, or page through a service in one run_python program with `from kimilm import call` "
                    "and write the file there. Never retype a tool's answer.")
        if change:
            t["_fresh"], t["full_kit"] = True, True
            rec["change"] = change
            self.decided(t, flag, change)
            return await self.start(t, self.brief(t, redo=self.redo_text(flag, hint)), fresh=True)
        return await self.fast_settle(t, flag, rec, rule, why, last, earlier)

    async def fast_settle(self, t, flag, rec, rule, why, last, earlier):
        """No rule gave a way on: in a planned run a fresh agent is told what failed and to go another way, unless
        the same failure came before or no round is left; what only the user can give ends the step, and the
        answer says what is needed. (A long-running task hands the entry to its planner instead: missions.py.)"""
        if rule is None and not last and not earlier:
            change = "a fresh agent told what failed and to go another way"
            t["_fresh"], t["full_kit"] = True, True
            rec["change"] = change
            self.decided(t, flag, change)
            return await self.start(t, self.brief(t, redo=self.redo_text(flag)), fresh=True)
        decision = ("it needs you: the step stops here and the answer says what is needed" if rule == "ask" else
                    "no round is left: the step stops here" if last else
                    "the same failure as before: the step stops here")
        rec["change"] = "not tried again: " + decision.split(": ", 1)[0]
        self.decided(t, flag, decision)
        return self.exhausted(t, why)

    def measures(self):
        """How fast failures are handled, so the balance can be judged (shown in the run's card): how many there
        were and who saw them, the seconds from an entry to the planner's decision against the target, rounds per
        step, and agents that gave up although nothing outside them was missing (they may have managed)."""
        reg = self.register
        decided = [float(e["decided_in"]) for e in reg if e.get("decided_in") is not None]
        tried = [t for t in self.tasks.values() if t.get("attempts")]
        return {"failures": len(reg), "by_agent": sum(e.get("by") == "agent" for e in reg),
                "by_app": sum(e.get("by") == "app" for e in reg),
                "decide_max": max(decided) if decided else None,
                "decide_avg": round(sum(decided) / len(decided), 2) if decided else None,
                "target": self.target, "met": all(d <= self.target for d in decided) if decided else None,
                "rounds": round(sum(int(t["attempts"]) for t in tried) / len(tried), 2) if tried else 0,
                "early": sum(bool(e.get("early")) for e in reg)}

    def step_minutes(self, t):
        """The minutes one attempt at this step may take."""
        return float((t.get("limits") or {}).get("time_limit_minutes") or self.sized(t).get("time_limit_minutes")
                     or self.harness_of(t).get("time_limit_minutes")
                     or self.db.setting("turn_time_limit_minutes", 30) or 30)

    def minutes_left(self):
        """How long this run may still work (a long-running task answers with its own limit)."""
        return (self.time_limit - (time.monotonic() - self.started)) / 60

    def more_time(self, t):
        """The longer time a step gets after it ran out of time while still getting somewhere: twice as long, and
        never past what the run itself has left. None when that would not be a real difference."""
        minutes = self.step_minutes(t)
        more = min(minutes * 2, max(0.0, self.minutes_left() - 2), 480.0)
        if more < minutes * 1.3:
            return None
        more = float(int(more))
        limits = dict(t.get("limits") or {})
        limits["time_limit_minutes"] = more
        steps = int(limits.get("max_steps") or self.sized(t).get("max_steps") or self.harness_of(t).get("max_steps")
                    or 10)
        limits["max_steps"] = min(60, steps * 2)           # more time is of no use without more steps to take
        t["limits"] = limits
        return more

    def step_up(self, t):
        """A step that failed the same way twice moves to a stronger model, if one is installed and allowed."""
        strong, _why = self.app.router.pick("strategist", chat=self.turn.chat, project=self.turn.project)
        names = {c["id"]: c for c in self.app.router.local()}
        if not strong or strong == t["model"]:
            return
        if is_cloud(strong):
            if "files" in self.turn.private:   # the step may hold your files: keep it on this computer
                return
        elif names.get(strong, {}).get("strength", 0) <= names.get(t["model"], {}).get("strength", 0):
            return
        self.logline(f"{t['id']} moves from {self.model_name(t['model'])} to {self.model_name(strong)}: "
                     "the same objection came twice.")
        self.judge(t, False)                   # the first model did not manage this step
        t["model"] = strong

    def judge(self, t, passed):
        """Remember how this kind of step went on this model (model choice learns from it)."""
        try:
            self.app.forecaster.judge(t.get("harness") or "agent", t["model"], passed, t.get("attempts") or 1)
        except Exception as exc:
            self.app.log(f"recording the verdict on {t['id']}: {type(exc).__name__}: {exc}")

    def exhausted(self, t, why):
        """The rounds are used up: keep the best attempt if it is usable, else the step fails."""
        self.judge(t, False)
        best = t.get("best") or {}
        if best and not best.get("hard") and best.get("output"):
            t["output"], t["files"] = best["output"], best["files"] or t.get("files") or []
            t["evidence"], t["thin"] = best.get("evidence") or "", bool(best.get("thin"))
            t["partial"] = True
            self.settle(t, "done", f"best of {t['attempts']} rounds; still open: {_clip('; '.join(best['problems']), 240)}")
            self.logline(f"Kept the best attempt of {t['id']} after {t['attempts']} rounds (marked incomplete).")
        else:
            self.settle(t, "failed", f"not done after {t['attempts']} round{'s' if t['attempts'] > 1 else ''}: {_clip(why, 240)}")
            self.logline(f"{t['id']} failed after {t['attempts']} round{'s' if t['attempts'] > 1 else ''}: {why[:160]}")

    def watch_limits(self):
        """Stop a step that runs far past its forecast (time spent paused or waiting for you does not count)."""
        now_, gap = time.monotonic(), time.monotonic() - self._tick
        self._tick = now_
        for t in self.tasks.values():
            if t["status"] != "running" or not t.get("deadline"):
                continue
            job = self.db.get("jobs", t.get("job_id") or "") or {}
            if job.get("status") == "waiting" or (t.get("chat_id") and is_paused(self.app, t["chat_id"])) \
                    or is_paused(self.app, self.turn.chat["id"]):
                t["deadline"] += gap
            elif now_ > t["deadline"]:
                t["timed_out"] = True
                self.logline(f"{t['id']} ran far past its forecast and was stopped.")
                self.app.jobs.cancel(t["job_id"])

    async def free_unneeded(self):
        """Unload models no remaining step uses (the planner's own model stays for its checks and the answer)."""
        if not self.used:
            return
        needed = {t.get("model") or self.turn.model_id for t in self.tasks.values() if t["status"] not in SETTLED}
        needed.add(self.turn.model_id)
        spare = {m for m in self.used if m not in needed}
        if not spare:
            return
        gone = await self.app.runtime.release(only=spare)
        self.used -= set(gone)
        if gone:
            self.logline("Unloaded " + ", ".join(self.model_name(m) for m in gone) + ": no remaining step uses it.")

    def close(self):
        """After the final answer: forget the run's sizing; say which models the turn should unload when it ends."""
        for chat_id in [c for c, f in list(self.app.run_fit.items()) if f is self.fit and c != self.turn.chat["id"]]:
            self.app.run_fit.pop(chat_id, None)
        spare = {m for m in self.used if m != self.turn.model_id}
        if self.turn.chat.get("origin") == "schedule" or self.db.setting("unload_after_run", False):
            spare.add(self.turn.model_id)       # nobody is waiting to write a follow-up
        self.turn.unload_after |= {m for m in spare if m and not is_cloud(m)}

    # ------------------------------------------------------------------ the planner's wider decisions
    def board_text(self, fresh_ids):
        lines = []
        for t in self.tasks.values():
            state = t["status"]
            if state == "waiting":
                missing = [d for d in t["depends_on"] if self.tasks.get(d, {}).get("status") != "done"]
                state = f"waiting for {', '.join(missing)}" if missing else "ready to start"
            elif state == "running":
                state = f"running ({t.get('progress') or 'working'})"
            elif state in ("failed", "cancelled") and t.get("note"):
                state = f"{state} ({_clip(t['note'], 160)})"
            lines.append(f"- {t['id']} “{t['name']}” [{t.get('role') or 'worker'}, {t.get('harness')}"
                         f"{', agent ' + t['agent'] if t.get('agent') else ''}] — {state}"
                         + (f"; depends on {', '.join(t['depends_on'])}" if t['depends_on'] else "")
                         + (f"; attempt {t['attempts']}" if t['attempts'] > 1 else ""))
        return "\n".join(lines)

    def fresh_text(self, questions, notes):
        out = []
        for tid, q in questions:
            before = self.tasks[tid].get("answered") or []
            out.append(f"### Question from {tid} “{self.tasks[tid]['name']}” (answer it with do=answer)\n{q}"
                       + ("\nYou already answered it: " + "; ".join(f"“{_clip(a, 200)}” to “{_clip(x, 120)}”" for x, a in before[-3:])
                          + ". It asks again, so that did not help: say something new, or tell it to go on without." if before else ""))
        out += notes
        return "\n\n".join(out)

    async def checkpoint(self, messages, questions=(), notes=()):
        """One planner call for what code cannot decide: an agent's question, or a run that is stuck."""
        turn = self.turn
        self.checks += 1
        out = {"actions": []}
        try:
            await turn.hold_model()
            turn.status("The planner is deciding what to do…")
            prompt = (
                f"You lead a team working on my request. Board:\n{self.board_text([])}\n\nNew since your last check:\n\n"
                f"{self.fresh_text(questions, notes)}\n\n"
                "Decide what happens next. You may: 'answer' a question (text), 'message' a running task with "
                "information it needs, 'pause' or 'resume' a task, 'cancel' a task that is no longer needed, 'update' "
                "a task that has not started (new goal, done_when or depends_on), 'add' tasks (task = new id, plus "
                "name, goal, done_when, depends_on) — for example a different way to get what a failed task could "
                "not — or 'finish' when nothing more can usefully be done. Only give actions that are needed. "
                "JSON only.")
            with usage_purpose("planner"):
                out = (await turn.complete(messages + [{"role": "user", "content": prompt}],
                                           schema=check_schema(self.harness_ids, self.roles(), self.agents(),
                                                               make_prop(self.db)),
                                           max_tokens=900, temperature=0.2))["json"]
        except Exception as exc:
            if isinstance(exc, asyncio.CancelledError):
                raise
            turn.app.log(f"planner checkpoint failed: {type(exc).__name__}: {exc}")
            out = {"actions": []}
        finally:
            if not is_cloud(turn.model_id):
                await turn.drop_model()   # workers on the same local model get it back
        return await self.apply(out, {tid: self.questions[tid] for tid, _ in questions if tid in self.questions}, dict(questions))

    async def apply(self, out, questions, asking=None):
        said, asking = [], asking or {}
        for a in out.get("actions") or []:
            kind, tid, text = a.get("do"), str(a.get("task") or ""), (a.get("text") or "").strip()
            t = self.tasks.get(tid)
            if kind == "finish":
                open_ = [x for x in self.tasks.values() if x["status"] in ("running", "review") or
                         (x["status"] == "waiting" and not self.deps_dead(x))]
                if open_:        # a small planner likes to stop early: steps that can still run are run
                    said.append("wanted to finish, but " + ", ".join(x["id"] for x in open_) + " can still run")
                    continue
                self.finished = True
                said.append("finished the work")
                continue
            if kind == "add":
                if len(self.tasks) >= self.max_tasks * 2:
                    continue
                goal = str(a.get("goal") or text or "")          # 2.64.0: what failed this way, or is done, is not added again
                same = next((x for x in self.tasks.values() if goal and (len(distinct([x["goal"], goal], str)) == 1 if x["status"] == "done" else
                                                                        x["status"] == "failed" and recovery.same_goal(x["goal"], goal))), None)
                if same and (same["status"] == "done" or recovery.refusal({"goal": goal, "harness": a.get("harness") or same.get("harness"), "model": a.get("model") or same.get("model")}, self.failures)):
                    said.append(f"wanted {same['id']} once more, which {'is done' if same['status'] == 'done' else 'already failed that way'}: not added")
                    continue
                before = set(self.tasks)
                chain, self.chain = self.chain, False      # an added step needs only what it says it needs
                self.add([{**a, "id": tid or None}])
                self.chain = chain
                new = [x for x in self.tasks if x not in before]
                for n in new:
                    await self.forecast(self.tasks[n])
                if new:
                    said.append("added " + ", ".join(f"{n} “{self.tasks[n]['name']}”" for n in new))
                continue
            if not t:
                continue
            if kind == "message" and t["status"] == "running" and text:
                told = t.setdefault("told", [])
                if any(reason.alike(text, x) for x in told):         # it has been told; saying it again changes nothing
                    said.append(f"had already told {tid} that")
                    continue
                told.append(text[:600])
                self.app.post_message(t["chat_id"], f"[From the planner] {text}", mode="steer")
                said.append(f"told {tid}: {text[:120]}")
            elif kind == "pause":
                if t["status"] == "running" and t.get("chat_id"):
                    t["held_by_lead"] = True
                    pause_chat(self.app, t["chat_id"], text or "paused by the planner")
                elif t["status"] == "waiting":
                    t["status"] = "paused"
                said.append(f"paused {tid}")
            elif kind == "resume":
                t.pop("held_by_lead", None)
                if t.get("chat_id") and is_paused(self.app, t["chat_id"]):
                    resume_chat(self.app, t["chat_id"])
                if t["status"] == "paused":
                    t["status"] = "waiting"
                said.append(f"resumed {tid}")
            elif kind == "cancel" and t["status"] not in SETTLED:
                self.settle(t, "cancelled", text or "no longer needed")
                said.append(f"cancelled {tid}")
            elif kind == "update" and t["status"] in ("waiting", "paused"):
                for key in ("goal", "done_when", "name"):
                    if a.get(key):
                        t[key] = str(a[key])[:1500]
                if text and not a.get("goal"):
                    t["goal"] = f"{t['goal']}\n\nNote from the planner: {text}"
                if isinstance(a.get("depends_on"), list):
                    t["depends_on"] = [d for d in a["depends_on"] if d in self.tasks and d != tid]
                    self._order()
                if a.get("role") in self.roles() and a["role"] != t.get("role"):
                    t["role"], t["model"] = a["role"], None
                    self.turn.assign_models([t])
                said.append(f"updated {tid}")
            elif kind == "answer" and tid in questions and text:
                fut, asked = questions.pop(tid), asking.get(tid, "")
                before = t.setdefault("answered", [])
                if any(reason.alike(text, a) for _, a in before):     # 2.71.0: the same answer would bring the same question
                    text = ("I said this before and have nothing to add: " + _clip(text, 300) + "\nDo not ask again. Decide with what "
                            "you have and write down what you assumed, or call report_failure and name exactly what is missing.")
                    said.append(f"had no new answer for {tid} and told it to decide")
                else:
                    said.append(f"answered {tid}")
                before.append([asked[:300], text[:300]])
                if not fut.done():
                    fut.set_result(text)
        for tid, fut in questions.items():
            if not fut.done():
                fut.set_result("The planner did not answer; use your best judgement and say what you assumed.")
        if out.get("summary"):
            self.turn.note(f"Planner: {out['summary'].strip()[:300]}")
        if said:
            self.logline("Planner " + "; ".join(said) + ".")
        self.publish()

    # ------------------------------------------------------------------ hooks for runs that keep going (missions)
    async def advance(self, messages):
        """Every step is settled. True when more steps were added and the run goes on; a planned run is simply
        finished at this point."""
        return False

    def over_limit(self):
        """A sentence saying why the run has to stop now, or None. A planned run has one limit: its time."""
        if time.monotonic() - self.started > self.time_limit:
            return "The run reached its time limit; the planner writes up what is done."
        return None

    # ------------------------------------------------------------------ the scheduler
    async def drive(self, messages):
        """Run the plan until every step is settled. Returns the accepted steps."""
        turn, app = self.turn, self.app
        app.orchestras[turn.chat["id"]] = self
        turn.steps.append(self.step)
        try:
            await self.size_run(messages)
            if not self.resumes:
                await self.approve_plan()
            self.save()
        except BaseException:
            app.orchestras.pop(turn.chat["id"], None)
            raise
        if not is_cloud(turn.model_id):
            await turn.drop_model()
        self.publish()
        stalled_once = False
        try:
            while not self.finished:
                why = self.over_limit()
                if why:
                    turn.note(why)
                    break
                batch = []
                while not self.events.empty():
                    batch.append(self.events.get_nowait())
                for e in batch:
                    if e[0] == "finished":
                        await self.review(self.tasks[e[1]])
                        self.publish()
                questions = [(e[1], e[2]) for e in batch if e[0] == "question"
                             and e[1] in self.questions and not self.questions[e[1]].done()]
                if questions:
                    if self.checks >= self.max_checks:
                        await self.apply({"actions": []}, {tid: self.questions[tid] for tid, _ in questions})
                    else:
                        await self.checkpoint(messages, questions)
                await self.free_unneeded()
                if not is_paused(app, turn.chat["id"]):
                    for t in self.startable():
                        await self.start(t)
                running = [t for t in self.tasks.values() if t["status"] in ACTIVE]
                pending = [t for t in self.tasks.values() if t["status"] in ("waiting", "paused")]
                if not running and self.events.empty():
                    if not pending:
                        if await self.advance(messages):
                            continue
                        break
                    if is_paused(app, turn.chat["id"]):
                        self._wake.clear()
                        turn.status("The run is paused. Press Resume to continue.")
                        await self._wake.wait()
                        continue
                    blocked = [t for t in pending if t["status"] == "waiting" and self.deps_dead(t)]
                    held = [t for t in pending if t["status"] == "paused"]
                    if stalled_once or self.checks >= self.max_checks:
                        for t in pending:
                            self.settle(t, "cancelled", "could not start: a step it needs failed or was cancelled"
                                        if t in blocked else "left paused")
                        break
                    stalled_once = True
                    note = ("### Stalled\nNothing is running. " +
                            (f"These tasks cannot start because a task they need failed or was cancelled: "
                             f"{', '.join(t['id'] for t in blocked)}. " if blocked else "") +
                            (f"These tasks are paused: {', '.join(t['id'] for t in held)}. " if held else "") +
                            "Add a task that gets what is missing another way and update the blocked tasks to depend "
                            "on it, or resume or cancel them, or finish.")
                    await self.checkpoint(messages, notes=[note])
                    continue
                stalled_once = False
                done = sum(t["status"] in SETTLED for t in self.tasks.values())
                now_running = running[0] if running else None
                if len(running) > 1:              # 2.31.0: steps side by side
                    turn.status(f"{len(running)} steps at the same time ({done} of {len(self.tasks)} done): "
                                + ", ".join(t["name"] for t in running[:4]))
                else:
                    turn.status(f"Step {min(done + 1, len(self.tasks))} of {len(self.tasks)}"
                                + (f": {now_running['name']}" if now_running else ""))
                self.watch_limits()
                if self.events.empty():
                    self._wake.clear()
                    try:
                        await asyncio.wait_for(self._wake.wait(), timeout=2.0)
                    except asyncio.TimeoutError:
                        pass
                    if self.events.empty():
                        self.publish()
                elif not self.sequence:
                    await asyncio.sleep(0.5)          # results that arrive together are handled together
        except asyncio.CancelledError:
            self.outcome = "stopped"
            for t in self.tasks.values():
                if t.get("job_id") and t["status"] in ACTIVE:
                    app.jobs.cancel(t["job_id"])
            raise
        except BaseException:
            self.outcome = "interrupted"
            raise
        finally:
            if self.outcome != "done":               # keep the state as it was, so the run can be continued
                self.save(self.outcome)
            for t in self.tasks.values():
                if t["status"] == "review":          # finished, but the run stopped before it was checked
                    self.settle(t, "done" if t.get("result_state") == "done" else "failed")
                elif t["status"] not in SETTLED:
                    self.settle(t, "cancelled", "the run ended before this step")
                if t.get("chat_id"):
                    app.team_of_chat.pop(t["chat_id"], None)
                    if is_paused(app, t["chat_id"]):
                        resume_chat(app, t["chat_id"])
            for fut in self.questions.values():
                if not fut.done():
                    fut.set_result("The team has finished.")
            app.orchestras.pop(turn.chat["id"], None)
            if self.outcome == "done":
                self.save("done")
            self.publish()
        try:
            await self.free_unneeded()
        except Exception as exc:
            app.log(f"unloading after a run: {type(exc).__name__}: {exc}")
        return [t for t in self.tasks.values() if t["status"] == "done"]

    def results_text(self, budget):
        out = []
        for t in self.tasks.values():
            if t["status"] == "done":
                text = _clip(t["output"], budget)
                if t.get("thin") and t.get("evidence"):     # 2.47.0: its reply points at files: what they hold
                    text = handover.with_evidence(t["output"], t["evidence"], budget)
                out.append(f"### {t['id']} {t['name']}" + (f" — incomplete: {t.get('note')}" if t.get("partial") else "")
                           + (f" — its test was changed on the way, from “{t['done_when_was']}” to “{t['done_when']}”: say so"
                              if t.get("done_when_was") else "")
                           + f"\n{text}" +
                           (f"\nFiles: {', '.join(t['files'][:15])}" if t.get("files") else ""))
            else:
                out.append(f"### {t['id']} {t['name']} — {t['status']}: {t.get('note') or t.get('error') or ''}")
        return "\n\n".join(out)

    async def final(self, messages):
        """The planner writes the answer. If that call fails, the results are put together in code instead, so a
        finished run is never lost to one bad call."""
        turn = self.turn
        done = [t for t in self.tasks.values() if t["status"] == "done"]
        open_ = [t for t in self.tasks.values() if t["status"] != "done" or t.get("partial")]
        try:
            await turn.hold_model()
            ctx = turn.ctx_tokens()
            budget = max(1500, int((ctx - turn.max_reply - 3000) * 3 / max(1, len(self.tasks) + 2)))
            turn.status("The planner is writing the answer…")
            messages.append({"role": "user", "content": (
                f"Your team has finished. Results:\n\n{self.results_text(budget)}\n\nShared team folder: {self.dir}\n\n"
                "Now write the final answer to my request" + (f" ({self.final_hint})" if self.final_hint else "") +
                ". Keep facts, numbers, sources and file paths. Say plainly which steps failed, were not run or are "
                "incomplete, and do not present their missing results as done.")})
            turn.text = []
            await turn.stream_text(messages, None)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            turn.app.log(f"writing the final answer failed: {type(exc).__name__}: {exc}")
            text = (f"The planner could not write the final answer ({str(exc)[:160]}), so here are the results of "
                    f"the steps as they are. {len(done)} of {len(self.tasks)} steps were accepted"
                    + (f"; not done or incomplete: {', '.join(t['id'] + ' ' + t['name'] for t in open_)}" if open_ else "")
                    + f".\n\n{self.results_text(6000)}\n\nShared team folder: {self.dir}")
            turn.steps.append({"type": "text", "text": text})
            turn.text = [text]
            turn.emit("token", text=text)

    # ------------------------------------------------------------------ tools for the agents in the team
    async def ask(self, tid, question):
        fut = asyncio.get_running_loop().create_future()
        self.questions[tid] = fut
        await self.events.put(("question", tid, question))
        self.wake()
        return fut


def team_tools(orch, tid, turn):
    """Added to an agent's tools while it works in a run. (There is no 'wait for a teammate' any more: a step
    starts only when the results it needs exist, so an agent never sits loaded while it waits.)"""
    async def team_board(ctx):
        lines = [orch.board_text([])]
        for t in orch.tasks.values():
            if t["status"] == "done" and t["id"] != tid:
                lines.append(f"\n### {t['id']} {t['name']} (accepted)\n{_clip(t['output'], 1500)}"
                             + (f"\nFull text: {t['result_file']}" if t.get("result_file") else ""))
        return "\n".join(lines) + f"\n\nShared team folder: {orch.dir}"

    async def ask_lead(ctx, question):
        fut = await orch.ask(tid, question)
        turn.status("Waiting for the planner's answer…")
        await turn.drop_model()
        try:
            return "The planner says: " + await asyncio.wait_for(fut, timeout=30 * 60)
        except asyncio.TimeoutError:
            return "The planner did not answer in time; use your best judgement and say what you assumed."
        finally:
            await turn.hold_model()

    async def report_failure(ctx, tried, need="other", error="", detail=""):
        # 2.20.0: said the moment the agent knows; its turn ends now and the planner decides within seconds
        need = need if need in recovery.NEEDS else "other"
        reason = f"it cannot finish: it needs {recovery.NEEDS[need]}" + (f" ({_clip(detail, 160)})" if detail else "")
        turn.flag_failure("agent", reason=reason, error=error, need=need, tried=tried, detail=detail)
        return "Reported to the planner. Stop now: your turn ends here, and the planner decides what happens next."

    S = lambda props, req: {"type": "object", "properties": props, "required": req}  # noqa: E731
    return [
        Tool("report_failure", "Say at once that you cannot finish your task, instead of trying again: what you "
             "tried, the exact error, and what you need. Your turn ends and the planner decides within seconds.",
             S({"tried": {"type": "string", "description": "what you tried, in one or two sentences"},
                "error": {"type": "string", "description": "the exact error or what went wrong"},
                "need": {"type": "string", "enum": list(recovery.NEEDS),
                         "description": "what would let the task be finished"},
                "detail": {"type": "string", "description": "exactly what is needed (a tool's name, a file, a fact)"}},
               ["tried", "need"]), report_failure, "team", label="Report a failure",
             summary=lambda a: f"Cannot finish: {a.get('need', '')} — {str(a.get('error') or a.get('tried') or '')[:160]}"),
        Tool("team_board", "See the plan's steps, their status and the accepted results of the other agents.",
             S({}, []), team_board, "team", label="Team board", summary=lambda a: "Read the team board"),
        Tool("ask_lead", "Ask the planner a question when you are blocked (missing information or a decision "
             "only the planner can make).", S({"question": {"type": "string"}}, ["question"]), ask_lead, "team",
             label="Ask the planner", summary=lambda a: f"Ask the planner: {a.get('question', '')[:200]}"),
    ]
