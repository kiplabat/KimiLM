"""Sizing a step before its agent starts (2.47.0): how much it may write, how many tool steps, how long, and
whether it thinks first.

Why. Every agent got the same room whatever its step was: 2,048 tokens per reply, the harness's number of tool
steps, 30 minutes, thinking on. A step that had to write a report (or a whole program in one write_file call) was
cut off in the middle; a step that had to answer with one line could still think for 2,048 tokens and wander for
half an hour before anybody noticed. On a laptop that writes five tokens a second both are minutes lost, and the
first one is a failed round.

A planner states two things about each step, as words from a short list (a small model picks a word far more
reliably than it estimates a number):

  writes   how much the agent writes in one go: its answer, or the largest file it writes with one tool call.
           line | short | page | long | huge
  work     how much doing there is.  light | normal | heavy

When the planner says nothing, the app reads them off the step's own words (guess). From the two come the step's
limits (limits_for): the room for one reply, the tool steps, the minutes, and for light work no thinking first.
Limits somebody set on purpose (a chat's, a team member's, a longer time given after a timeout) always win.

Sizes are a first estimate, not a wall. A reply that reaches its room is continued (runner.stream_text), a tool
call cut off in the middle is written again with three times the room, and what a step really used is learned
for the next forecast (forecast.py). A size that is too small therefore costs one more call, not the step."""
import math
import re

WRITES = ("line", "short", "page", "long", "huge")
WORK = ("light", "normal", "heavy")
# tokens one reply may take: the answer, or the arguments of one tool call (a file's whole content)
TOKENS = {"line": 384, "short": 768, "page": 2048, "long": 6144, "huge": 12288}
# words the written reply should stay under; for long and huge the text goes to a file and the reply sums it up
WORDS = {"line": 40, "short": 120, "page": 350, "long": 160, "huge": 160}
TOOL_FLOOR = 1024          # a tool call (code to run, a file to write) needs this much room whatever the answer
LIGHT_STEPS = 4
HEAVY_FACTOR = 2.5
WHAT = {"line": "a fact, a number, a path, yes or no", "short": "a paragraph or a short list",
        "page": "about a page: a summary with its numbers, a table, a small script",
        "long": "several pages: a report, a full program file",
        "huge": "longer than that: it writes files in pieces"}
HOW = {"light": "it answers from what it is given, or with one or two tool calls", "normal": "a few tool calls",
       "heavy": "many rounds: research across sources, code that is run and fixed, many files"}

COUNT = re.compile(r"(\d[\d,.]*)\s*(?:-\s*)?(k\s+)?(words?|pages?|paragraphs?|lines?|sentences?)\b", re.I)
LONG = re.compile(r"\b(reports?|essays?|articles?|chapters?|documentation|white ?papers?|proposals?|manuals?|guides?|"
                  r"readme|thesis|specifications?|full (?:program|script|app|page|text|code)|whole (?:file|program)|"
                  r"complete (?:code|program|implementation|draft)|html page|web ?pages?|web ?sites?|games?|"
                  r"in (?:full )?detail|comprehensive|thorough(?:ly)?|every section|all sections)\b", re.I)
LINE = re.compile(r"^\W*(?:is|are|was|were|does|do|did|can|could|has|have|which|who|when|where|how many|how much)\b"
                  r"|\byes or no\b|\btrue or false\b|\bcheck (?:whether|if|that)\b|\bconfirm (?:that|whether)\b"
                  r"|\bcount (?:the|how)\b|\bthe (?:path|name|number|date|url|version|size|total) of\b"
                  r"|\bin one (?:line|sentence|word)\b|\bone[- ]line\b", re.I)
SHORT = re.compile(r"\b(list|name|find|look up|identify|pick|choose|select|locate|extract|title|label|classify|"
                   r"in (?:a|one) paragraph|briefly|in short)\b", re.I)
HEAVY = re.compile(r"\b(research|investigat\w*|across|several (?:sources|sites|files|pages)|every (?:file|page|source)|"
                   r"all (?:the )?(?:files|pages|sources)|scrape|crawl|browse|debug|fix(?:es|ing)?|tests?|implement\w*|"
                   r"build|refactor|train|benchmark|collect|gather|download|compare|analy[sz]e|until (?:it|they|all)|"
                   r"run (?:it|them|the))\b", re.I)
EASY = re.compile(r"\b(summari[sz]e|rewrite|rephrase|translate|explain|outline|decide|answer|classify|title|"
                  r"shorten|proofread|edit the text|combine the results|write up|put together)\b", re.I)
CODE_FILES = (".py", ".js", ".ts", ".html", ".htm", ".css", ".r", ".sql", ".sh", ".ps1", ".java", ".c", ".cpp",
              ".rs", ".go", ".md", ".txt", ".tex", ".docx", ".json", ".csv")


def clean(raw):
    """{"writes", "work"} out of what a planner gave for a step; None where it gave nothing usable."""
    raw = raw if isinstance(raw, dict) else {}
    writes = str(raw.get("writes") or "").strip().lower()
    work = str(raw.get("work") or "").strip().lower()
    out = {}
    if writes in WRITES:
        out["writes"] = writes
    if work in WORK:
        out["work"] = work
    return out or None


def _by_count(text):
    """The size a request states in so many words ("800 words", "two pages" is not read: digits only)."""
    best = None
    for m in COUNT.finditer(text or ""):
        try:
            n = float(m.group(1).replace(",", ""))
        except ValueError:
            continue
        if m.group(2):
            n *= 1000
        unit = m.group(3).lower()
        words = n * (500 if unit.startswith("page") else 90 if unit.startswith("paragraph") else
                     12 if unit.startswith("line") else 20 if unit.startswith("sentence") else 1)
        best = max(best or 0, words)
    if best is None:
        return None
    return "line" if best <= 60 else "short" if best <= 180 else "page" if best <= 600 else \
        "long" if best <= 2500 else "huge"


def guess(goal, done_when="", expects=(), loop=False, kit=None):
    """The size of a step from its own words, for a planner that did not say: {"writes", "work"}.
    kit: the tool groups its goal calls for (orchestrator.lean_kit), when the caller has them."""
    text = f"{goal or ''} {done_when or ''}"
    files = [str(x).lower() for x in (expects or [])]
    writes = _by_count(text)
    if writes is None:
        # a long piece is asked for in the goal; a test that merely names one ("a report exists") does not make
        # the step long
        if LONG.search(goal or ""):
            writes = "long"
        elif any(f.endswith(CODE_FILES) for f in files):
            writes = "page"
        elif LINE.search(goal or ""):
            writes = "line"
        elif SHORT.search(goal or "") and len(goal or "") < 240:
            writes = "short"
        else:
            writes = "page"
    hits = len({m.group(0).lower() for m in HEAVY.finditer(text)})
    plain = kit is not None and set(kit) <= {"files"}
    if loop or hits >= 2:
        work = "heavy"
    elif not hits and not files and (plain or kit is None) and (EASY.search(goal or "") or writes in ("line", "short")):
        work = "light"
    else:
        work = "normal"
    return {"writes": writes, "work": work}


def grow(size, what):
    """One size up for a step that ran out: `what` names what it ran out of ("work": its tool steps, "writes":
    its room to write). Returns the new size, or None when nothing changes (it is at the top already)."""
    if not size or not what:
        return None
    out = dict(size)
    for key, scale in (("writes", WRITES), ("work", WORK)):
        if key in what:
            now = out.get(key) or ("page" if key == "writes" else "normal")
            out[key] = scale[min(len(scale) - 1, scale.index(now) + 1)]
    return out if out != size else None


def reply_tokens(size, has_tools=True):
    """Room for one reply of a step of this size."""
    tokens = TOKENS.get((size or {}).get("writes") or "page", TOKENS["page"])
    return max(tokens, TOOL_FLOOR) if has_tools else tokens


def reserve(size):
    """Tokens of context to keep free for the reply when a step writes a lot at once (None: the usual way,
    from what steps like it wrote before)."""
    writes = (size or {}).get("writes")
    return TOKENS[writes] if writes in ("long", "huge") else None


def thinks(size, light_thinks=False):
    """False when this step's agent should not think before it answers (light work); None: as the chat is set."""
    if (size or {}).get("work") == "light" and not light_thinks:
        return False
    return None


def limits_for(size, harness_steps=10, base_minutes=30.0, forecast_seconds=0, has_tools=True):
    """The limits a step of this size starts with: max_reply_tokens, max_steps, time_limit_minutes.
    harness_steps and base_minutes are what it would have had without sizing; forecast_seconds what the forecast
    says the step takes on this computer (a step is never given less than three times that)."""
    size = size or {}
    work = size.get("work") or "normal"
    steps = int(harness_steps or 10)
    base = float(base_minutes or 30)
    if work == "light":
        steps, minutes = min(steps, LIGHT_STEPS), max(5.0, base / 3)
    elif work == "heavy":
        steps, minutes = min(60, max(steps, int(steps * HEAVY_FACTOR))), base * 2
    else:
        minutes = base
    if size.get("writes") in ("long", "huge"):
        minutes = max(minutes, base)              # writing a lot takes time whatever the doing is
    minutes = min(480.0, max(minutes, math.ceil(float(forecast_seconds or 0) * 3 / 60)))
    return {"max_reply_tokens": int(reply_tokens(size, has_tools)), "max_steps": int(steps),
            "time_limit_minutes": int(math.ceil(minutes))}


def length_text(size, spoken_words=None):
    """What the agent is told about the length of its reply. spoken_words: the most words this computer writes
    in the time a reply should take (None: no such limit, an online model)."""
    writes = (size or {}).get("writes") or "page"
    words = WORDS[writes]
    if writes in ("long", "huge"):
        return (f" This step's result is long: put it in a file in the shared folder (a long one in parts, one "
                f"section per tool call), and keep your reply to about {words} words: what the file holds, its "
                "path, and whether 'done when' is met.")
    if spoken_words:
        words = max(30, min(words, int(spoken_words)))
    if writes == "line":
        return f" Reply in a line or two (under about {words} words): the answer itself, nothing around it."
    return (f" Keep the reply under about {words} words; put anything longer (full texts, tables, code) in a "
            "file in the shared team folder and give its path.")


def budget_text(limits):
    """One line for the brief: the step's room, so its agent paces itself."""
    steps, minutes = limits.get("max_steps"), limits.get("time_limit_minutes")
    if not steps and not minutes:
        return ""
    bits = ([f"up to {int(steps)} tool steps"] if steps else []) + ([f"{float(minutes):g} minutes"] if minutes else [])
    return "Budget for this step: " + " and ".join(bits) + "."


def planner_text():
    """What a planner reads about sizing its steps."""
    return ("- writes: how much the step's agent writes in one go (its answer, or the largest file it writes): "
            + "; ".join(f"{k} = {WHAT[k]}" for k in WRITES) + ".\n"
            "- work: how much doing the step is: " + "; ".join(f"{k} = {HOW[k]}" for k in WORK) + ". The two set "
            "the step's room to write, its tool steps, its time and whether its agent thinks first: too small "
            "cuts the work off, too large wastes minutes.\n")


def describe(size, by=None):
    """A size as the board shows it: "page, normal work (planner)"."""
    if not size:
        return ""
    return f"{size.get('writes') or 'page'}, {size.get('work') or 'normal'} work" + (f" ({by})" if by else "")
