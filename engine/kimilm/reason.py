"""Thought, reason, logic (2.71.0): work that looks at itself before it goes round again.

What went wrong before. A planner sent a result back with an objection; the agent answered with the same result; the
planner read it and objected again, in other words. The rule against a second identical objection compared the words,
so another wording got past it, and nobody ever asked the two questions a person asks at that point: did anything
change since I last said this, and could it be me who is wrong?

  Thought  what is really there. Found by code: is this the same objection in other words (`alike`), is this the same
           result as last time (`unchanged`), does the reply say that all is well while the last run failed
           (`contradiction`), do the words quoted from a result stand in it (`grounded`).
  Reason   when that shows no movement, the model is asked once to look again (`QUESTION`, `SCHEMA`), with everything
           said so far in front of it, and with its own check named as one of the things that may be wrong.
  Logic    its answer is not simply believed (`conclude`): "the result was right" needs a quotation that is in the
           result, an answer that contradicts itself is not followed, and nothing is ever said twice.

The same three steps, in a few sentences, are in the instructions of every harness (`RULES`)."""
import re
from collections import Counter

RULES = (
    "Before each move, think briefly, for yourself only. Thought: what do I know for certain, and what do I only assume? Reason: "
    "what follows from it; if my last step changed nothing, why? Logic: does the next step lead to the goal, and does anything I "
    "saw contradict it? When something fails twice or is sent back, I may be the one who is wrong: check my assumption before "
    "trying again.")

STOP = set("a an and any are as at be been but by can could did do does for from had has have if in into is it its of on or so "
           "than that the their then there these they this those to was were what when which while who will with would you your "
           "not no nor only also still yet all each every some more most very just".split())
# words an objection is made of whatever it is about: two objections that share only these are not the same
TALK = set("result results answer reply output task step test check done when missing miss lack lacks lacking absent incomplete "
           "contain contains contained include includes included provide provides provided give gives given show shows shown state "
           "states stated mention mentions mentioned need needs needed must should require requires required ask asks asked say "
           "says said present actual actually explicit explicitly clear clearly meet meets satisfy found find".split())


def _stem(word):
    for end in ("ations", "ation", "ingly", "ings", "ing", "edly", "ies", "ed", "es", "s", "ly"):
        if word.endswith(end) and len(word) - len(end) >= 4:
            return word[: -len(end)]
    return word


def _marks(text):
    """What makes two sentences be about different things whatever their words: numbers, file names, step ids."""
    return set(re.findall(r"\d+(?:[.,]\d+)*|[\w-]+\.[a-z]{1,5}\b", str(text or "").lower()))


def _content(text):
    words = re.findall(r"[^\W\d_]{2,}", str(text or "").lower())
    return {_stem(w) for w in words if w not in STOP and w not in TALK}


def alike(a, b):
    """Do these two say the same in other words? Objections, questions, instructions. A different number or file name
    makes them different ("row 3 is missing", "row 7 is missing")."""
    if not str(a or "").strip() or not str(b or "").strip():
        return False
    ma, mb = _marks(a), _marks(b)
    if ma and mb and not ma & mb:
        return False
    wa, wb = _content(a), _content(b)
    if not wa or not wb:
        return " ".join(str(a).lower().split()) == " ".join(str(b).lower().split())
    shared = len(wa & wb)
    small = min(len(wa), len(wb))
    return shared / len(wa | wb) >= 0.6 or (small >= 3 and shared / small >= 0.75)


def _grams(text, n=3):
    words = re.findall(r"\w+", str(text or "").lower())
    return {tuple(words[i:i + n]) for i in range(max(1, len(words) - n + 1))} if words else set()


def unchanged(before, after):
    """Is this the same text again? One word that was put in, taken out or corrected is a change, however long the text
    is; other spaces, punctuation, capitals and small words are not."""
    count = lambda t: Counter(w for w in re.findall(r"\w+", str(t or "").lower()) if w not in STOP)     # noqa: E731
    if not str(before or "").strip() or not str(after or "").strip() or count(before) != count(after):
        return False
    ga, gb = _grams(before), _grams(after)
    return ga == gb or len(ga & gb) / max(1, len(ga | gb)) >= 0.85       # the same words in the same order


def grounded(quote, text):
    """Do these words stand in the text? Case, spaces and punctuation do not count; nothing else is forgiven."""
    q, t = (" ".join(re.findall(r"\w+", str(x or "").lower())) for x in (quote, text))
    return bool(q) and (len(q.split()) >= 2 or len(q) >= 6) and f" {q} " in f" {t} "


# ---------------------------------------------------------------------- an agent that says the objection is wrong
DISPUTE = re.compile(r"^\W*already (?:there|done|in (?:it|the result))\b[\s:*.,–—-]*", re.I)
DISPUTE_RULE = ("If what it asks for is already in your result, do not do the work again: begin your reply with \"Already there:\" "
                "and copy the exact words of your result that show it.")


def dispute(reply):
    """The words an agent quotes when it answers an objection with "Already there: …"; None when it does not."""
    text = str(reply or "").strip()
    m = DISPUTE.match(text)
    if not m or len(text) > 2500:
        return None
    rest = text[m.end():].strip()
    quoted = re.findall(r"[\"“'`]([^\"”`]{6,600})[\"”'`]", rest)
    return (quoted[0] if quoted else rest).strip()[:600]


# ---------------------------------------------------------------------- the second look
WRONG = ("result", "check", "test", "step")
NEXT = ("correct", "accept", "new_test", "other_way", "stop")
SCHEMA = {"type": "object", "required": ["thought", "quote", "reason", "wrong", "next", "say"], "properties": {
    "thought": {"type": "string", "maxLength": 300}, "quote": {"type": "string", "maxLength": 240},
    "reason": {"type": "string", "maxLength": 300}, "wrong": {"enum": list(WRONG)}, "next": {"enum": list(NEXT)},
    "say": {"type": "string", "maxLength": 600}}}
QUESTION = (
    "A result was sent back and the disagreement is going in circles. Look at it as if for the first time, and do not defend what "
    "was said before: the result may be wrong, and so may the check, the acceptance test or the step itself. Answer in JSON, in "
    "this order:\n"
    "- thought: what the result really contains about the point in dispute. Only what you can see.\n"
    "- quote: the words of the result that settle it, copied exactly; empty when there are none.\n"
    "- reason: what follows from that about the objection.\n"
    "- wrong: result (the objection is right), check (the result has what was asked for and the objection overlooked it), test (the "
    "acceptance test asks for something the task does not need or that cannot be had), step (the task as it was given cannot lead "
    "there).\n"
    "- next: accept (only when the check was wrong; the quotation must show it), new_test (say = the corrected acceptance test, as "
    "strict as the task needs), correct (say = one instruction that was not given before: what to change, where, how), other_way "
    "(say = a different way to do the task), stop (nothing here can change it; say = what is missing).\n"
    "- say: what 'next' needs.")


def ask(goal, test, result, said, note=""):
    """The user message of the second look."""
    return (f"Task: {goal}\n\nAcceptance test: {test or '(none)'}\n\nResult:\n{result}\n\nObjections so far, in order:\n"
            + "\n".join(f"{i}. {x}" for i, x in enumerate(said, 1)) + (f"\n\n{note}" if note else ""))


def conclude(out, result, said, *, hard=False, retested=False):
    """The logic of the second look, by code: what may really be done with the model's answer. Returns
    {"next", "say", "why"}; `next` is one of NEXT. `hard`: code found the fault (a file that is not there), so no
    opinion can accept the result. `said`: every objection and instruction given so far."""
    out = out if isinstance(out, dict) else {}
    want, wrong = out.get("next"), out.get("wrong")
    say, quote = " ".join(str(out.get("say") or "").split()), str(out.get("quote") or "")
    reason = " ".join(str(out.get("reason") or "").split())[:300]
    new = bool(say) and not any(alike(say, x) for x in said)

    def way(why):
        return {"next": "other_way", "say": say if new else "", "why": why}
    if want == "accept":
        if hard:
            return way("it wanted to accept a result whose files are not there")
        if wrong not in ("check", "test"):
            return way("it called the result wrong and wanted to accept it: that contradicts itself")
        if not grounded(quote, result):
            return way("it wanted to accept the result on words that are not in it")
        return {"next": "accept", "say": quote, "why": reason}
    if want == "new_test":
        if hard or retested or not say or wrong == "result":
            return way("the test was already corrected once" if retested else "it gave no reason to change the test")
        return {"next": "new_test", "say": say[:240], "why": reason}
    if want == "correct":
        return {"next": "correct", "say": say, "why": reason} if new else way("it had nothing to say that was not said before")
    if want == "stop":
        return {"next": "stop", "say": say, "why": reason}
    return way(reason)


# ---------------------------------------------------------------------- one agent on its own
ADMITS = re.compile(r"fail|error|could ?n[o']t|couldn|did ?n[o']t|cannot|can't|unable|not (?:work|run|finish|complete|possible|able)|"
                    r"problem|unfortunately|traceback|exit code|still open|incomplete|without success", re.I)


def contradiction(steps, text):
    """The last program of this reply failed and was not run again with success, and the reply does not say so. The
    error, or None."""
    from .recovery import CODE_TOOLS, code_error
    last = next((s for s in reversed(steps or []) if s.get("type") == "tool" and s.get("name") in CODE_TOOLS and not s.get("blocked")), None)
    if not last or not str(text or "").strip():
        return None
    error = code_error(last.get("result")) or (None if last.get("ok", True) else (str(last.get("result") or "").strip().splitlines() or [""])[0][:200])
    return None if not error or ADMITS.search(text) else error


AGAIN = re.compile(r"\b(again|repeat|resend|same|once more|copy|as before|go on|continue)\b", re.I)


def said_before(reply, earlier, request):
    """The answer the user already got, word for word, to a message that did not ask for it again."""
    return len(str(reply or "").split()) >= 25 and unchanged(earlier, reply) and not AGAIN.search(str(request or ""))
