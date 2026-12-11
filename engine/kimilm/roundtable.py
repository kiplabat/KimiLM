"""Roundtables (2.46.0): a conversation between several voices that the app runs, turn by turn.

Why. Asked for a discussion between agents, a planner on a small model writes the whole script itself in one
go: every voice sounds the same, the same lines come back, "the debate ends here" is said after a few lines, and
the file it writes to is one more thing to get wrong (a 48-hour debate on a 9B model stopped being a debate
after its first cycle). Here everything a model is bad at is done by the app, and a model only ever writes one
short turn:

  Order       The app decides who speaks next (the seats take turns) and when the talk ends (a number of turns
              or minutes). No model can end it early or keep it going.
  One turn    One call writes one turn for one seat. Writing stops at the next speaker's name, so no model
              writes another seat's lines.
  Gates       A turn is kept only if it says something (not a repeat of an earlier turn, not a line that was
              already said) and does not close the talk. It gets one more try with what to avoid; after that
              the seat is passed over for this round.
  Transcript  The app writes it: transcript.jsonl (one line per kept turn) and transcript.md in the chat's
              folder. A try that was not kept never reaches it.
  Notes       Every few turns one call notes what is settled, what is open and what must not be said again.
              Older turns then leave the prompt and the notes stay, so the prompt stays small, and between
              two notes it only grows at its end (the model takes the rest from its cache).
  Phases      Opening, exploring, converging and closing statements, by how much of the turns or the time is
              used. The agenda item on the table moves on the same way.
  Saved       The state is saved after every turn (state.json). A talk that was stopped or cut off goes on
              where it was; a message sent while it runs, or after it, is the host speaking.

Seats. Each seat has a name, a stance ("about") and skills: the skills' instructions are the seat's brief. A seat
may name a harness (its instructions and preloaded skills are added to the brief), and a model or a role (it
then speaks through that model: more distinct voices, at the price of loading models in turn). Seats have no
tools: they talk. What a discussion should test or build is a step for another agent, before or after it.

On the subject (2.47.0). A talk that ran as a step of a planned run or a long-running task was given the step's
whole brief as "what the talk starts from": the rules for agents, the folders, the reply format, and whatever a
planner had noted about models and memory. Seats then argued about the computer, the loaded model and the size
of the context instead of the question. Now only the subject reaches the table (subject_of: the step, its test,
the results it builds on and what is known), the rules say that how the talk is run is never its subject, and a
turn that is mostly about the machinery of a talk whose topic is something else is not kept (the gate below).

A harness with mode "roundtable" may fix its seats ("seats"); otherwise one call sets the table for the
request: the topic, the seats (with skills chosen from the installed ones) and an agenda. It runs wherever a
harness runs: in a chat, on a schedule, and as the harness of a step in a planned run or a long-running task
(there its reply is the closing summary, with the handoff the planner reads built by the app)."""
import asyncio
import json
import os
import re
import time
from pathlib import Path

from .db import now
from .llm import LLMContextFull, LLMError, estimate_tokens
from .meter import purpose as usage_purpose
from .providers import is_cloud

DEFAULT_SEATS = [
    {"name": "Skeptic", "about": "doubts every claim until it is shown: looks for what is wrong, missing or untested",
     "skills": ["skeptic"]},
    {"name": "Builder", "about": "turns the talk into something that can be tried: a concrete proposal, a measurement, "
                                 "a next step", "skills": ["builder"]},
    {"name": "Synthesizer", "about": "connects what the others said: what is now agreed, what changed, what is still "
                                     "open", "skills": ["synthesizer"]},
]
HOST = "Host"
DEFAULTS = {"turns": 12, "minutes": 0, "turn_words": 110}
RANGE = {"turns": (2, 5000), "minutes": (1, 10080), "turn_words": (30, 400)}
# skills the app's own calls work by when they are installed and switched on (a user's copy of the same name wins)
SHARED_SKILL = "turn-taking"
NOTES_SKILL = "claims-ledger"
CLOSING_SKILL = "closing-summary"
AGENDA_SKILL = "agenda-setting"

RULES = ("You take part in a roundtable: a discussion between several voices that an app runs turn by turn. In "
         "each call you are told whose turn it is, and you write that one turn and nothing else. The app keeps the "
         "transcript, decides who speaks next and decides when the talk ends: never write another voice's lines, "
         "never write a name in front of your turn, and never say that the discussion is over. The app also looks "
         "after the computer, the models, their memory and context, the files and the time: none of that is the "
         "subject unless the topic itself is about it. Speak about the topic and get to work on it from your first "
         "sentence.")
PHASES = {
    "opening": "This is the opening round: give your opening position on the topic, from your stance.",
    "exploring": "Answer {prev} directly (agree, object or ask), then add one thing nobody has said yet: a fact, an "
                 "example, an objection, a proposal or a question. Stay on what is on the table now.",
    "converging": "The talk is in its last quarter. Say where you stand now, what you concede to the others, and "
                  "what would still change your mind. Nothing that was already said.",
    "closing": "This is the round of closing statements: your position in two sentences, and the one thing you "
               "would do next.",
}
DURATION = re.compile(r"(\d+(?:[.,]\d+)?)\s*-?\s*(minutes?|mins?|hours?|hrs?|days?)\b", re.I)
TURNS = re.compile(r"(\d+)\s*(turns?|exchanges?|rounds?)\b", re.I)
GO_ON = re.compile(r"^\W*(continue|go on|carry on|resume|keep going|proceed|next|more|again|yes|ok(ay)?)?\W*$", re.I)
ENDS = re.compile(r"\b(?:debate|discussion|conversation|roundtable|talk|session|meeting)\s+(?:ends|is over|is now over|"
                  r"concludes|is concluded|has ended|has concluded|is complete|is closed)\b|\bthis concludes\b|"
                  r"\bwe have reached the end\b|\b(?:that|this) is the end\b|\bnothing (?:more|left|else) to "
                  r"(?:say|add|discuss)\b|\bthe final (?:word|answer|impossibility)\b|\bend of (?:the )?"
                  r"(?:debate|discussion|cycle)\b", re.I)
WORD = re.compile(r"[a-z0-9']+")
# the machinery of a talk: what a seat talks about when it argues over how it is run instead of the topic
MACHINERY = re.compile(r"\b(context (?:window|size|length|limit|budget)|token (?:limit|budget|count)s?|"
                       r"tokens? per second|max(?:imum)? tokens|v?ram\b|gpus?\b|cpus?\b|gigabytes?|\d+\s?gb\b|"
                       r"(?:loaded|local|language|underlying) models?|models? (?:is|are|was) loaded|"
                       r"model(?:'s)? (?:size|weights|parameters)|quanti[sz]\w*|llama[. -]?cpp|inference speed|"
                       r"system prompts?|hardware (?:spec\w*|limits?|constraints?)|machine(?:'s)? spec\w*|"
                       r"our (?:own )?(?:context|memory|hardware|model)|this (?:machine|computer|laptop)(?:'s)? "
                       r"(?:spec\w*|memory|limits?))\b", re.I)
# paragraphs of a step's brief that say how an agent works, not what the work is about
OPERATIONAL = ("You do ", "This step is a job", "Connected services", "Leave these files", "Budget for this step",
               "An earlier attempt", "Skills for this step", "# Skill:")
BRIEF_END = ("Shared team folder:", "Shared folder of the task:")


# ---------------------------------------------------------------------- limits, said in the request or set
def own_part(text, agent=False):
    """The part of a request that is the request itself. An agent of a run gets a brief with the whole task
    "for context only": a length named there is the task's, not this step's."""
    text = text or ""
    if not agent:
        return text
    for mark in ("Your step", "Your task"):
        if mark in text:
            return text.split(mark, 1)[1].split("\n\n", 1)[0]
    return text


def subject_of(text, agent=False):
    """What a talk is about, out of the request it was given. A chat's request is its own subject. An agent of a
    run gets a brief: its subject is the step, its test, the results it builds on and what is known so far; the
    paragraphs that tell an agent how to work (folders, rules, budget, the reply format) are left out, because a
    seat that reads them discusses them."""
    text = (text or "").strip()
    if not agent:
        return text
    for mark in BRIEF_END:
        if mark in text:
            text = text.split(mark, 1)[0]
    keep = []
    for para in text.split("\n\n"):
        p = para.strip()
        if p and not p.startswith(OPERATIONAL):
            keep.append(p)
    return "\n\n".join(keep).strip()


def off_subject(text, about):
    """True for a turn that is mostly about the machinery of the talk (models, memory, context, hardware) when
    the subject (`about`: the topic, the agenda and what the talk starts from) says nothing of the kind."""
    hits = {m.group(0).lower() for m in MACHINERY.finditer(text or "")}
    if len(hits) < 2 or MACHINERY.search(about or ""):
        return False
    return len(MACHINERY.findall(text)) >= max(2, len(_words(text)) // 45)


def limits_from(text, seats=3):
    """{"turns", "minutes"} as the request states them ("for 48 hours", "30 turns", "5 rounds"), None where it
    says nothing."""
    out = {"turns": None, "minutes": None}
    m = DURATION.search(text or "")
    if m:
        number = float(m.group(1).replace(",", "."))
        unit = m.group(2).lower()
        out["minutes"] = number * (1440 if unit.startswith("day") else 60 if unit.startswith("h") else 1)
    m = TURNS.search(text or "")
    if m:
        out["turns"] = int(m.group(1)) * (max(2, seats) if m.group(2).lower().startswith("round") else 1)
    return out


def clamp(key, value):
    low, high = RANGE[key]
    return max(low, min(high, value))


# ---------------------------------------------------------------------- gates: what makes a turn worth keeping
def _words(text):
    return WORD.findall((text or "").lower())


def _grams(text, n=3):
    words = _words(text)
    return {tuple(words[i:i + n]) for i in range(len(words) - n + 1)}


def _sentences(text):
    """The sentences of a turn that are long enough to be somebody's line (five words or more), in plain words."""
    out = []
    for raw in re.split(r"(?<=[.!?…])\s+|\n+", text or ""):
        words = _words(raw)
        if len(words) >= 5:
            out.append((" ".join(words), raw.strip()))
    return out


def clean_turn(text, name, names, cut=False):
    """One seat's turn out of what the model wrote: without its own name in front, without anything written for
    another speaker, and (cut: the reply ran into its length limit) without the sentence it could not finish."""
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()
    label = r"\s*(?:[*_#>`\[\(]\s*)*{}\s*(?:[*_`\]\)]\s*)*[:：—–-]\s*(?:[*_`]\s*)*"
    text = re.sub("^" + label.format(re.escape(name)), "", text, flags=re.I).strip()
    for other in names:
        if other.lower() == name.lower():
            continue
        m = re.search("(?:^|\n)" + label.format(re.escape(other)), text, flags=re.I)
        if m:
            text = text[:m.start()].strip()
    text = re.sub(r"\n{3,}", "\n\n", text).strip().strip('"“”').strip()
    if cut:
        ends = [m.end() for m in re.finditer(r"[.!?…](?=\s|$)", text)]
        if ends and ends[-1] > len(text) * 0.4:
            text = text[:ends[-1]]
    return text


def judge(text, earlier, phase="exploring", min_words=6, about=None):
    """None when the turn is kept, otherwise the reason it is not, in words the model can act on.
    earlier: the turns kept before it (dicts with "speaker" and "text"), oldest first. about: the subject of the
    talk (2.47.0): a turn about the machinery instead of the subject is not kept."""
    words = _words(text)
    if len(words) < min_words:
        return "it was empty or only a few words"
    if ENDS.search(text):
        return ("it closes the discussion; the discussion is not over, and the app ends it, not a speaker. Say "
                "nothing about ending")
    if about is not None and off_subject(text, about):
        return ("it is about how this talk is run (the computer, the model, memory or context), which the app "
                "looks after and which is not the topic. Say something about the topic itself")
    recent = earlier[-30:]
    said = {}
    for t in recent:
        for plain, _raw in _sentences(t.get("text")):
            said.setdefault(plain, t.get("speaker"))
    for plain, raw in _sentences(text):
        if plain in said:
            return f"it repeats a line that was already said (“{raw[:90]}”). Do not use that line again"
    mine = _grams(text)
    if len(mine) >= 8:
        for t in recent[-12:]:
            shared = len(mine & _grams(t.get("text"))) / len(mine)
            if shared >= 0.5:
                return (f"most of it repeats what {t.get('speaker') or 'a speaker'} already said. Bring something "
                        "that is new")
    return None


def phase_of(count, seats, progress, last_round, fresh=True):
    if fresh and count < seats:
        return "opening"
    if last_round:
        return "closing"
    return "converging" if progress >= 0.75 else "exploring"


def agenda_item(agenda, progress):
    """The agenda item on the table: the items share the first three quarters of the talk between them."""
    if not agenda:
        return None
    if progress >= 0.75:
        return None                           # converging and closing are about the whole topic
    return min(len(agenda) - 1, int(progress / 0.75 * len(agenda)))


# ---------------------------------------------------------------------- the files of a talk
def read_turns(folder):
    path = Path(folder) / "transcript.jsonl"
    out = []
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue                      # a line cut off by a crash: the turn is written again by its seat
            if isinstance(row, dict) and row.get("text"):
                out.append(row)
    return out


def write_state(folder, state):
    """Written beside the old file and moved over it, so a crash in the middle leaves the old state whole."""
    path = Path(folder) / "state.json"
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def read_state(folder):
    try:
        state = json.loads((Path(folder) / "state.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return state if isinstance(state, dict) and state.get("seats") else None


def clean_seats(raw, app, fallback=None):
    """Seats as the app uses them, whatever a model or a harness file gave: two to six, each with a name of its
    own, only skills that are installed and switched on, only a harness an agent can have, only a model that is
    on this computer."""
    from .runner import ROLES
    skills = {s["name"]: s for s in app.skills.enabled()}
    harnesses = {h["id"] for h in app.harnesses.all() if h.get("type") == "loop" and h.get("enabled", True)
                 and h.get("mode") in ("chat", "agent", "planner")}
    out, seen = [], {HOST.lower()}
    for seat in (raw or [])[:6]:
        if not isinstance(seat, dict):
            continue
        name = re.sub(r"[^\w .'-]", "", " ".join(str(seat.get("name") or "").split()))[:24].strip()
        if len(name) < 2 or name.lower() in seen:
            continue
        seen.add(name.lower())
        model = seat.get("model") or None
        if model and (is_cloud(model) or not app.models.get_any(model)):
            model = None                      # a seat's own model is one on this computer; the chat's model otherwise
        out.append({"name": name, "about": " ".join(str(seat.get("about") or "").split())[:240],
                    "skills": [s for s in dict.fromkeys(seat.get("skills") or []) if s in skills][:3],
                    "harness": seat.get("harness") if seat.get("harness") in harnesses else None,
                    "role": seat.get("role") if seat.get("role") in ROLES else None, "model": model})
    if len(out) < 2:
        return clean_seats(fallback, app) if fallback else []
    return out


def setup_schema(skill_names, fixed_seats):
    props = {"topic": {"type": "string", "maxLength": 300},
             "agenda": {"type": "array", "minItems": 2, "maxItems": 8, "items": {"type": "string", "maxLength": 160}}}
    required = ["topic", "agenda"]
    if not fixed_seats:
        seat = {"type": "object", "required": ["name", "about"], "properties": {
            "name": {"type": "string", "maxLength": 24}, "about": {"type": "string", "maxLength": 200}}}
        if skill_names:
            seat["properties"]["skills"] = {"type": "array", "maxItems": 2, "items": {"enum": list(skill_names)}}
        props["seats"] = {"type": "array", "minItems": 2, "maxItems": 5, "items": seat}
        required.insert(1, "seats")
    return {"type": "object", "required": required, "properties": props}


NOTES_SCHEMA = {"type": "object", "required": ["settled", "open", "avoid"], "properties": {
    key: {"type": "array", "maxItems": 6, "items": {"type": "string", "maxLength": 180}}
    for key in ("settled", "open", "avoid")}}


def clean_notes(raw, old=None):
    """The note-taker's notes, short and without doubles. A list it left empty keeps what was there: one bad call
    does not wipe what the talk has settled."""
    out = {}
    for key in ("settled", "open", "avoid"):
        rows = [" ".join(str(x).split())[:180] for x in ((raw or {}).get(key) or []) if str(x).strip()]
        rows = list(dict.fromkeys(rows))[:6]
        out[key] = rows or list((old or {}).get(key) or [])
    return out


class Roundtable:
    """One roundtable in a chat. `turn` is the chat's Turn: its model speaks for every seat that has none of its
    own, takes the notes and writes the summary."""

    def __init__(self, turn):
        self.turn, self.app, self.db = turn, turn.app, turn.db
        self.h = turn.harness
        self.agent = bool(turn.chat.get("parent_chat_id"))       # a step of a planned run or a long-running task
        # an agent of a run works in the run's shared folder: every step's talk gets a folder of its own there
        self.dir = turn.workspace / ("roundtable-" + turn.chat["id"][-6:] if self.agent else "roundtable")
        self.dir.mkdir(parents=True, exist_ok=True)
        self.state = None
        self.turns = []
        self.fresh = True
        self.began = time.monotonic()
        self.before = 0.0                     # seconds of talk in earlier sessions
        self.start_count = 0                  # turns kept when this session began
        self.start_seconds = 0.0
        self.passed = 0                       # seats passed over in a row
        self.durations = []
        self.shown = []
        self.step = None
        self.system = ""
        self.squeeze = 1.0                    # below 1 after a prompt did not fit: less of the talk is carried
        self.crowded = False                  # the talk since the last notes no longer fits: notes are due

    # ------------------------------------------------------------------ small helpers
    def setting(self, key):
        """A length of the talk: the chat's own limit, else the harness's, else the default."""
        value = self.turn.limits.get(key) if key in self.turn.limits else self.h.get(key)
        try:
            value = float(value)
        except (TypeError, ValueError):
            value = 0
        return value if value > 0 else DEFAULTS[key]

    def elapsed(self):
        return self.before + time.monotonic() - self.began

    def names(self):
        return [s["name"] for s in self.state["seats"]]

    def skill_body(self, name, limit=1800):
        skill = self.app.skills.get(name) if name else None
        if not skill or not skill.get("enabled"):
            return ""
        if self.turn.ctx is not None:         # shown with the reply, like a skill an agent loaded itself
            self.turn.ctx.loaded_skills.add(skill["id"])
        return (skill.get("body") or "").strip()[:limit]

    def show(self, text):
        """Put text into the reply: live in the chat, and kept as the reply's text."""
        turn = self.turn
        if self.step is None:
            self.step = {"type": "text", "text": ""}
            turn.steps.append(self.step)
        self.step["text"] += text
        self.shown.append(text)
        turn.text = ["".join(self.shown)]
        turn.emit("token", text=text)

    def save(self):
        if not self.state:
            return
        self.state["seconds"] = round(self.elapsed(), 1)
        self.state["updated"] = now()
        write_state(self.dir, self.state)

    # ------------------------------------------------------------------ setting the table
    def length(self, request):
        """(turns, minutes) this session may add: what the request says, else the harness; 0 minutes = no clock.
        A request that names only a time is not also held to the default number of turns."""
        seats = len(self.state["seats"]) if self.state else 3
        said = limits_from(own_part(request, self.agent), seats)
        minutes = said["minutes"] if said["minutes"] else (self.setting("minutes") if not said["turns"] else 0)
        turns = said["turns"] if said["turns"] else (RANGE["turns"][1] if said["minutes"] else self.setting("turns"))
        minutes = clamp("minutes", minutes) if minutes else 0
        if self.agent:
            # a step has its own time: the talk and its summary must fit into it
            own = float(self.turn.limits.get("time_limit_minutes") or self.h.get("time_limit_minutes")
                        or self.db.setting("turn_time_limit_minutes", 30) or 30)
            minutes = min(minutes or own, own) * 0.85
        return int(clamp("turns", turns)), float(minutes)

    async def plan(self, request):
        """One call sets the table for a request: the topic, the seats and the agenda. Without an answer the
        talk still happens: the request is the topic and the default seats sit down."""
        turn = self.turn
        fixed = clean_seats(self.h.get("seats"), self.app)
        index = self.app.skills.index()
        names = [s["name"] for s in self.app.skills.enabled()][:40]
        how = self.skill_body(AGENDA_SKILL, 1200)
        prompt = (
            "Set up a roundtable: a discussion between a few voices that an app will run turn by turn. My "
            "request:\n\n" + subject_of(request, self.agent)[:3500] + "\n\nAnswer in JSON:\n"
            "- topic: the question the table discusses, in one sentence.\n"
            + ("" if fixed else
               "- seats: two to five voices that will disagree usefully about it. If my request names the voices, "
               "use those. name: a role name of one or two words. about: the stance it argues from, in one "
               "sentence."
               + (" skills: one or two skills from this list that give the seat its way of working:\n" + index + "\n"
                  if index else "\n"))
            + "- agenda: three to six questions the talk works through, in order, each one narrower than the topic "
            "and answerable; the last one asks what should be done or decided. Every question is about the "
            "subject of my request, never about how the discussion is run (the computer, models, memory, context, "
            "turns or time): the app looks after those.\n"
            + ("How to write an agenda:\n" + how + "\n" if how else "") + "JSON only.")
        out = {}
        try:
            turn.status("Setting the table: topic, seats and agenda…")
            with usage_purpose("planner"):
                out = (await turn.complete(
                    [{"role": "system", "content": "You set up discussions between AI voices. Be concrete."},
                     {"role": "user", "content": prompt}],
                    schema=setup_schema(names, bool(fixed)), max_tokens=900, temperature=0.3))["json"]
        except asyncio.CancelledError:
            raise
        except Exception as exc:                 # the talk does not depend on this call
            self.app.log(f"roundtable {turn.chat['id']}: setting the table failed: {type(exc).__name__}: {exc}")
            turn.note("The table could not be set by the model, so the request is the topic and the usual seats "
                      "sit down.")
        out = out if isinstance(out, dict) else {}
        topic = " ".join(str(out.get("topic") or "").split())[:300]
        if len(topic) < 8:
            topic = " ".join(own_part(request, self.agent).split())[:300]
        agenda = [" ".join(str(x).split())[:160] for x in (out.get("agenda") or []) if len(str(x).split()) >= 2][:8]
        seats = fixed or clean_seats(out.get("seats"), self.app, fallback=DEFAULT_SEATS) or \
            [dict(s, skills=[], harness=None, role=None, model=None) for s in DEFAULT_SEATS]
        return {"version": 1, "status": "running", "topic": topic, "agenda": agenda, "seats": seats,
                "request": request[:6000], "notes": {"settled": [], "open": [], "avoid": []}, "noted": 0,
                "window": 0, "next": 0, "count": 0, "passed": 0, "seconds": 0.0, "created": now()}

    def resume(self, request):
        """An earlier talk in this chat goes on. Stopped or cut off: from where it was, with the limits it had.
        Finished: another stretch, as long as a new talk. A new message is the host speaking."""
        s = self.state
        self.before = float(s.get("seconds") or 0)
        was_done = s.get("status") == "done"
        said = (request or "").strip()
        by_button = bool((self.turn.job.get("payload") or {}).get("resume_run"))
        spoke = said and not by_button and not GO_ON.match(said) and said != (s.get("last_request") or s["request"]).strip()
        if spoke:
            s["last_request"] = said
            self.commit(HOST, said[:1500], "host")
        if was_done or not s.get("limit"):
            turns, minutes = self.length(request)
            s["limit"] = {"turns": s["count"] + turns, "seconds": (self.before + minutes * 60) if minutes else 0,
                          "from": s["count"], "from_seconds": self.before}
        s["status"] = "running"

    def load_system(self):
        """The part of every prompt that never changes during a talk: the rules, how a turn is written, and every
        seat's card. Read once by each model and taken from its cache after that."""
        parts = [RULES]
        shared = [self.skill_body(n) for n in dict.fromkeys([SHARED_SKILL] + list(self.h.get("skills") or []))]
        parts += [b for b in shared if b]
        if (self.h.get("system_prompt") or "").strip():
            parts.append(self.h["system_prompt"].strip()[:2000])
        cards = []
        each = max(600, 6000 // len(self.state["seats"]))     # characters of instructions a seat's card may carry
        for seat in self.state["seats"]:
            lines = [f"## {seat['name']}", seat.get("about") or "A voice at the table."]
            hs = self.app.harnesses.get(seat["harness"]) if seat.get("harness") else None
            room = each
            if hs and (hs.get("system_prompt") or "").strip():
                lines.append(hs["system_prompt"].strip()[:room // 2])
                room -= len(lines[-1])
            for name in dict.fromkeys(list(seat.get("skills") or []) + list((hs or {}).get("skills") or [])):
                body = self.skill_body(name, min(1400, room)) if room >= 200 else ""
                if body:
                    lines.append(f"({name})\n{body}")
                    room -= len(body)
            cards.append("\n".join(lines))
        parts.append("The seats at this table, and how each one works:\n\n" + "\n\n".join(cards))
        self.system = "\n\n".join(parts)

    # ------------------------------------------------------------------ the prompt
    def about(self):
        """The subject of this talk in one text: the topic, the agenda and what it starts from."""
        s = self.state
        return " ".join([s.get("topic") or "", " ".join(s.get("agenda") or []),
                         subject_of(s.get("request") or "", self.agent)])

    def notes_text(self):
        n = self.state["notes"]
        rows = []
        if n.get("settled"):
            rows.append("Settled: " + "; ".join(n["settled"]))
        if n.get("open"):
            rows.append("Open: " + "; ".join(n["open"]))
        if n.get("avoid"):
            rows.append("Already said, do not repeat: " + "; ".join(n["avoid"]))
        return "\n".join(rows)

    def body(self):
        """What every call of this talk is given, in an order that keeps it the same from call to call for as
        long as possible: the fixed things first, the talk last (it only grows at its end between two notes)."""
        s = self.state
        parts = [f"Topic: {s['topic']}"]
        material = subject_of(s.get("request") or "", self.agent)
        if material and material != s["topic"]:
            parts.append("What the talk starts from (the request as it was given):\n" + material[:1800])
        if s["agenda"]:
            parts.append("Agenda:\n" + "\n".join(f"{i}. {q}" for i, q in enumerate(s["agenda"], 1)))
        notes = self.notes_text()
        if notes:
            parts.append(f"Notes on turns 1 to {s['noted']} (kept by the note-taker):\n" + notes)
        talk = [t for t in self.turns if t["n"] > s["window"]]
        # never more of the talk than the model's context holds: the oldest turns go first (the notes keep them)
        room = self.talk_room(sum(len(x) for x in parts))
        self.crowded = False
        while len(talk) > 2 and sum(len(t["text"]) + len(t["speaker"]) + 4 for t in talk) > room:
            talk.pop(0)
            self.crowded = True
        first = talk[0]["n"] if talk else s["window"] + 1
        parts.append("The talk" + (f" from turn {first}" if first > 1 else "") + " (latest last):\n"
                     + ("\n\n".join(f"{t['speaker']}: {t['text']}" for t in talk) or "(nobody has spoken yet)"))
        return "\n\n".join(parts)

    def context(self):
        """The smallest context among the models that speak at this table (tokens)."""
        turn = self.turn
        sizes = []
        if turn.server is not None and not is_cloud(turn.model_id):
            sizes.append(int((turn.server.plan or {}).get("ctx") or 0))
        for seat in self.state["seats"]:
            other = self.model_of(seat)
            if other:
                sizes.append(int(self.app.runtime.ceiling(other) or 0))
        return min([x for x in sizes if x > 0] or [32768])

    def talk_room(self, fixed_chars):
        """Characters of talk a prompt may carry: what the context leaves after the instructions, the fixed
        part of the request, the cue and the reply."""
        reply = int(self.setting("turn_words") * 1.7) + 40
        used = estimate_tokens(self.system) + int(fixed_chars / 3.2) + reply + 400
        return max(500, int((self.context() - used) * 3.0 * self.squeeze))

    async def fit(self):
        """Load the chat's model with room for this talk (its instructions, the notes, three rounds of turns and a
        reply) when its own setting is smaller and memory allows; whatever it ends up with, body() stays inside."""
        turn = self.turn
        if is_cloud(turn.model_id) or turn.server is None:
            return
        seats = len(self.state["seats"])
        words = self.setting("turn_words")
        need = int((estimate_tokens(self.system) + 900 + seats * 3 * words * 1.5 + words * 1.7 + 400) * 1.15)
        current = int((turn.server.plan or {}).get("ctx") or 0)
        if current >= need:
            return
        if turn.run_fit is not None:
            turn.run_fit.grow(turn.model_id, need)
        else:
            turn.ctx_need = max(turn.ctx_need, need)
        await turn.drop_model()
        await turn.hold_model()

    def progress(self):
        lim = self.state["limit"]
        span = max(1, lim["turns"] - lim["from"])
        p = (self.state["count"] - lim["from"]) / span
        if lim.get("seconds"):
            p = max(p, (self.elapsed() - lim["from_seconds"]) / max(1.0, lim["seconds"] - lim["from_seconds"]))
        return max(0.0, min(1.0, p))

    def pace(self):
        """Seconds a turn takes here (what was measured in this session, else a careful guess)."""
        return sum(self.durations[-6:]) / len(self.durations[-6:]) if self.durations else 0.0

    def left(self):
        """(turns left, seconds left or None without a clock)."""
        lim = self.state["limit"]
        seconds = (lim["seconds"] - self.elapsed()) if lim.get("seconds") else None
        return lim["turns"] - self.state["count"], seconds

    def over(self):
        turns, seconds = self.left()
        if turns <= 0:
            return True
        # the summary is written after the last turn: its time is kept free
        return seconds is not None and seconds <= self.pace() * 1.5

    def last_round(self):
        seats = len(self.state["seats"])
        turns, seconds = self.left()
        if self.state["count"] - self.state["limit"]["from"] < seats:
            return False                      # nobody has spoken in this stretch yet
        if turns <= seats:
            return True
        return seconds is not None and self.pace() > 0 and seconds <= self.pace() * (seats + 1.5)

    def cue(self, seat, phase):
        s = self.state
        prev = next((t["speaker"] for t in reversed(self.turns) if t["speaker"] != seat["name"]), "the others")
        item = agenda_item(s["agenda"], self.progress())
        lines = [f"Now it is {seat['name']}'s turn."]
        if item is not None and phase in ("opening", "exploring"):
            lines.append(f"On the table now: agenda item {item + 1}, “{s['agenda'][item]}”")
        if self.turns and self.turns[-1]["speaker"] == HOST:
            lines.append("The host has just spoken: answer the host first.")
        lines.append(PHASES[phase].format(prev=prev))
        lines.append(f"Write only {seat['name']}'s turn, from {seat['name']}'s stance: at most "
                     f"{int(self.setting('turn_words'))} words, plain sentences, no name in front, nothing in "
                     "anyone else's voice.")
        return "\n".join(lines)

    # ------------------------------------------------------------------ one call, on the seat's model
    def model_of(self, seat):
        turn = self.turn
        mid = (seat or {}).get("model")
        if not mid and (seat or {}).get("role"):
            picked, _ = self.app.router.pick(seat["role"], chat=turn.chat, project=turn.project, prefer_local=True)
            mid = picked if picked and not is_cloud(picked) else None
        return mid if mid and mid != turn.model_id else None

    async def call(self, seat, messages, **kw):
        """The chat's model, or the seat's own: then the chat's model is given back first (two models are held at
        the same time only if the runtime finds the memory for it)."""
        turn = self.turn
        other = self.model_of(seat)
        if not other:
            await turn.hold_model()
            return await turn.complete(messages, **kw)
        await turn.drop_model()
        async with self.app.runtime.lease(other, on_wait=turn.status) as server:
            out = await self.app.llm.complete(messages, server=server, on_status=turn.status, **kw)
        turn.stats["model_calls"] += 1
        turn._count(out)
        return out

    # ------------------------------------------------------------------ turns
    def commit(self, speaker, text, phase, model=None):
        s = self.state
        s["count"] += 1
        if speaker == HOST and s.get("limit"):
            s["limit"]["turns"] += 1          # the turns asked for are the seats' turns: the host's come on top
        row = {"n": s["count"], "speaker": speaker, "text": text, "phase": phase, "at": now()}
        if model:
            row["model"] = model
        with (self.dir / "transcript.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        page = self.dir / "transcript.md"
        if not page.exists():
            page.write_text(f"# Roundtable: {s['topic']}\n\nSeats: " + "; ".join(
                f"{x['name']} ({x['about']})" if x.get("about") else x["name"] for x in s["seats"]) + "\n",
                encoding="utf-8")
        with page.open("a", encoding="utf-8") as f:
            f.write(f"\n**{speaker}** (turn {row['n']}): {text}\n")
        self.turns.append(row)
        self.save()
        return row

    def take_host(self):
        """Messages sent while the talk runs are the host speaking: the next seat answers them first."""
        turn = self.turn
        rows = self.app.pending_messages(turn.chat["id"], "steer")
        for r in rows:
            self.app.mark_message(r, pending=None, steered=True)
            turn.steps.append({"type": "steer", "text": r["content"], "message_id": r["id"]})
            turn.emit("steer", text=r["content"], steer_id=r["id"])
            self.step = None                  # what comes after it is a new piece of text in the chat
            self.commit(HOST, str(r["content"])[:1500], "host")
        return bool(rows)

    async def one_turn(self, seat):
        """One seat's turn: written, cleaned, judged, and kept, or tried once more, or passed over."""
        turn, s = self.turn, self.state
        phase = phase_of(s["count"], len(s["seats"]), self.progress(), self.last_round(), fresh=self.fresh)
        names = self.names() + [HOST]
        stops = [x for n in names if n != seat["name"] for x in (f"\n{n}:", f"\n**{n}")]
        words = int(self.setting("turn_words"))
        base = self.body() + "\n\n" + self.cue(seat, phase)
        why, began = None, time.monotonic()
        for attempt in (1, 2):
            turn.status(f"{seat['name']} is speaking (turn {s['count'] + 1})…" if attempt == 1 else
                        f"{seat['name']} tries again: {why[:80]}…")
            content = base if attempt == 1 else (
                base + f"\n(From the app) Your last try was not kept: {why}. Write a different turn.")
            try:
                with usage_purpose("roundtable"):
                    out = await self.call(seat, [{"role": "system", "content": self.system},
                                                 {"role": "user", "content": content}],
                                          max_tokens=int(words * 1.7) + 40, temperature=self.heat(seat), stop=stops)
            except LLMContextFull:
                self.squeeze *= 0.6           # the prompt was larger than counted: carry less of the talk
                base = self.body() + "\n\n" + self.cue(seat, phase)
                why = "the prompt did not fit the model's context"
                continue
            except LLMError as exc:
                why = f"the model did not answer ({str(exc)[:120]})"
                continue
            text = clean_turn(out.get("content"), seat["name"], names, cut=out.get("finish_reason") == "length")
            why = judge(text, self.turns, phase, about=self.about())
            if not why:
                self.durations.append(time.monotonic() - began)
                self.commit(seat["name"], text, phase, model=self.model_of(seat) or turn.model_id)
                self.show(f"**{seat['name']}:** {text}\n\n")
                return True
            # a line that keeps coming back is written down, so the others are told not to use it either
            m = re.search(r"“(.+?)”", why)
            if m and m.group(1) not in s["notes"]["avoid"]:
                s["notes"]["avoid"] = (s["notes"]["avoid"] + [m.group(1)])[-6:]
        s["passed"] = int(s.get("passed") or 0) + 1
        turn.status(f"{seat['name']} was passed over: {why[:140]}")
        self.app.log(f"roundtable {turn.chat['id']}: {seat['name']} passed over at turn {s['count'] + 1}: {why}")
        return False

    def heat(self, seat):
        hs = self.app.harnesses.get(seat["harness"]) if seat.get("harness") else None
        if self.turn.limits.get("temperature") in (None, "") and hs and hs.get("temperature") is not None:
            return float(hs["temperature"])
        return self.turn.temperature

    async def take_notes(self):
        """What is settled, what is open, what not to say again. Then the older turns leave the prompt."""
        turn, s = self.turn, self.state
        how = self.skill_body(NOTES_SKILL, 1200)
        task = ("This call you are not a seat: you are the note-taker. Update the notes on the talk above, in JSON. "
                "Keep what still holds from the earlier notes and add what the latest turns showed.\n"
                "- settled: points the seats now agree on or that were shown (at most six, one sentence each).\n"
                "- open: the questions still in dispute or unanswered.\n"
                "- avoid: claims and phrases that were said more than once: nobody should say them again.\n"
                + (how + "\n" if how else "") + "JSON only.")
        try:
            turn.status("The note-taker writes down where the talk stands…")
            with usage_purpose("roundtable"):
                out = (await self.call(None, [{"role": "system", "content": self.system},
                                              {"role": "user", "content": self.body() + "\n\n" + task}],
                                       schema=NOTES_SCHEMA, max_tokens=700, temperature=0.2))["json"]
            s["notes"] = clean_notes(out, s["notes"])
        except asyncio.CancelledError:
            raise
        except Exception as exc:                 # the notes are a help, not a condition: the talk goes on
            self.app.log(f"roundtable {turn.chat['id']}: notes failed: {type(exc).__name__}: {exc}")
        s["noted"] = s["count"]
        s["window"] = max(0, s["count"] - len(s["seats"]))        # the last round stays word for word
        self.save()

    def notes_due(self):
        s = self.state
        every = int(self.h.get("notes_every") or 0) or len(s["seats"]) * 2
        if self.last_round() or self.over():
            return False
        return s["count"] - s["noted"] >= (2 if self.crowded else max(2, every))

    async def talk(self):
        turn, s = self.turn, self.state
        seats = s["seats"]
        while True:
            await turn.wait_if_paused()
            self.take_host()
            if self.over():
                break
            seat = seats[s["next"] % len(seats)]
            kept = await self.one_turn(seat)
            s["next"] += 1
            self.passed = 0 if kept else self.passed + 1
            if self.passed >= len(seats) * 2:
                # two rounds in which nobody had anything new: more turns would only repeat
                s["ended"] = "the seats had nothing new to add"
                turn.note("The talk ended early: two rounds passed in which no seat had anything new to say.")
                break
            self.save()
            if self.notes_due():
                await self.take_notes()

    # ------------------------------------------------------------------ the end
    def plain_summary(self):
        n = self.state["notes"]
        rows = [f"The roundtable on “{self.state['topic']}” took {self.state['count']} turns."]
        for key, label in (("settled", "Settled"), ("open", "Still open")):
            if n.get(key):
                rows.append(f"**{label}:**\n" + "\n".join(f"- {x}" for x in n[key]))
        return "\n\n".join(rows)

    async def close(self):
        turn, s = self.turn, self.state
        if s["count"] - s["noted"] >= 2:
            # the notes cover the whole talk before it is summed up: the summary is written from them and from the
            # last round, and a planner's handoff is built from them
            await self.take_notes()
        how = self.skill_body(CLOSING_SKILL, 1400)
        task = ("This call you are not a seat: you write the closing summary of the talk above for the person "
                "who asked for it. Say what the table settled, where the seats still disagree and why, what each "
                "seat would do next, and your verdict on the topic in one or two sentences. Use only what was "
                "said; add no new arguments.\n" + (how + "\n" if how else ""))
        summary = ""
        try:
            turn.status("Writing the closing summary…")
            with usage_purpose("roundtable"):
                out = await self.call(None, [{"role": "system", "content": self.system},
                                             {"role": "user", "content": self.body() + "\n\n" + task}],
                                      max_tokens=min(turn.max_reply, 900), temperature=0.3)
            summary = clean_turn(out.get("content"), "Summary", [], cut=out.get("finish_reason") == "length")
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self.app.log(f"roundtable {turn.chat['id']}: the summary failed: {type(exc).__name__}: {exc}")
        if len(_words(summary)) < 8:
            summary = self.plain_summary()        # the notes, as they stand: nothing is made up
        (self.dir / "summary.md").write_text(f"# Summary: {s['topic']}\n\n{summary}\n", encoding="utf-8")
        with (self.dir / "transcript.md").open("a", encoding="utf-8") as f:
            f.write(f"\n---\n\n## Summary after turn {s['count']}\n\n{summary}\n")
        s["status"] = "done"
        s["summary"] = summary[:4000]
        self.save()
        where = f"Transcript ({s['count']} turns): {self.dir / 'transcript.md'}"
        self.show(f"---\n\n**Summary**\n\n{summary}\n\n{where}")
        if self.agent:
            # the planner reads this reply, not the talk: the summary, then a handoff the app builds from the notes
            turn.text = [summary + "\n\n" + where + self.handoff()]

    def handoff(self):
        """A long-running task's planner reads a handoff. This one is built from the notes, not written by a
        model: what was settled is what was found, and the first open question is what comes next."""
        if "## Handoff" not in (self.state.get("request") or ""):
            return ""
        n = self.state["notes"]
        found = "; ".join(n.get("settled") or []) or "nothing new"
        nxt = ("Settle or test this open point: " + n["open"][0]) if n.get("open") else "nothing: the step is complete"
        return f"\n\n## Handoff\nFound: {found}\nFailed: nothing failed\nNext: {nxt}"

    def announce(self):
        s = self.state
        lim = s["limit"]
        seconds = (lim["seconds"] - lim["from_seconds"]) if lim.get("seconds") else 0
        turns = lim["turns"] - lim["from"]
        ends = []
        if turns < RANGE["turns"][1]:
            ends.append(f"{turns} turns")
        if seconds:
            ends.append(f"{seconds / 3600:.3g} hours" if seconds >= 5400 else f"{round(seconds / 60)} minutes")
        ends = ends or [f"{turns} turns"]
        if self.fresh:
            self.show(f"**Roundtable:** {s['topic']}\n\n**Seats:** " + "; ".join(
                f"{x['name']} ({x['about']})" if x.get("about") else x["name"] for x in s["seats"])
                + ("\n\n**Agenda:**\n" + "\n".join(f"{i}. {q}" for i, q in enumerate(s["agenda"], 1))
                   if s["agenda"] else "")
                + f"\n\nIt ends after {' or '.join(ends)}, whichever comes first. A message you send while it "
                "runs is put to the table.\n\n---\n\n")
        else:
            self.show(f"*The roundtable continues from turn {s['count'] + 1} (for {' or '.join(ends)}).*\n\n")

    async def run(self):
        turn = self.turn
        request = turn.last_user_text().strip()
        self.state = read_state(self.dir)
        if self.state:
            self.fresh = False
            self.turns = read_turns(self.dir)
            self.state["count"] = len(self.turns) and self.turns[-1]["n"]
            self.resume(request)
        else:
            if not request:
                from .runner import TurnStopped
                raise TurnStopped("Say what the roundtable should discuss.")
            self.state = await self.plan(request)
            turns, minutes = self.length(request)
            self.state["limit"] = {"turns": turns, "seconds": minutes * 60 if minutes else 0, "from": 0,
                                   "from_seconds": 0.0}
        self.load_system()
        await self.fit()
        self.save()
        self.announce()
        try:
            await self.talk()
            await self.close()
        finally:
            self.save()
