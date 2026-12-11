"""What an agent hands back to its planner (2.47.0): put together by code, not left to the agent's last words.

Why. A planner read one thing of a step: the text of the agent's last reply. That text is often not the result:

  - a model that ends on a tool call and then writes nothing leaves its last words from before the call
    ("I will write the file now") as its whole result;
  - told to keep the reply short and put long material in a file, an agent answers "saved to report.md": the
    check then looked for the facts in that one line, did not find them, and sent the step round again;
  - a model that thinks until it stops can end without a word of answer.

Each of these looked the same from the planner's side: the agent did the work, the planner could not find it,
and the work was done again. So the app now builds a packet for every finished step:

  result    the agent's closing text; when that is missing or only points elsewhere, the longest thing it wrote
            in the turn, and after that a plain account of what its tools did (never invented, only what the
            steps record);
  evidence  the files the step left, each with its size and the beginning of its text as the app read it from
            the disk: the expected files first, then the newest. The check reads this next to the reply, a
            long-running task's planner gets it in the handoff, and the final answer gets it when a reply
            was thin;
  handed    one line for the run's log and the board: what came back, in numbers.

Nothing here calls a model."""
import re
from pathlib import Path

TEXT_TYPES = {".txt", ".md", ".markdown", ".csv", ".tsv", ".json", ".jsonl", ".yaml", ".yml", ".xml", ".html",
              ".htm", ".css", ".js", ".mjs", ".ts", ".tsx", ".jsx", ".py", ".r", ".rmd", ".sql", ".sh", ".ps1",
              ".bat", ".ini", ".toml", ".cfg", ".log", ".tex", ".rst", ".c", ".h", ".cpp", ".rs", ".go", ".java",
              ".kt", ".swift", ".rb", ".php", ".svg", ".srt", ".vtt", ".env", ""}
# a closing text this short that names a file, or says little more than that it is done, points at the result
# instead of being it
POINTER = re.compile(r"\b(saved|written|wrote|created|stored|exported|see|find|in the file|attached|is in|are in|"
                     r"done|finished|completed|complete)\b", re.I)
THIN_CHARS = 280
SKIP_FOLDERS = ("results", "tool-results")       # the app's own copies: accepted results, and raw tool answers
NOT_RESULTS = ("report_failure", "team_board", "ask_lead", "load_skill", "read_skill_file")


def pretty_size(n):
    n = int(n or 0)
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f} KB"
    return f"{n / 1048576:.1f} MB"


def read_start(path, limit):
    """The beginning of a text file (up to `limit` characters), or None for a file that is not text."""
    p = Path(path)
    if p.suffix.lower() not in TEXT_TYPES:
        return None
    try:
        with p.open("rb") as f:
            raw = f.read(max(64, int(limit)) * 4)
    except OSError:
        return None
    if b"\x00" in raw:
        return None
    text = raw.decode("utf-8", errors="replace")
    return text[:int(limit)].rstrip()


def written_paths(steps):
    """Files the agent's tools say they wrote in this turn (write_file, edit_file, save_to), in order."""
    out = []
    for s in steps or []:
        if s.get("type") != "tool" or not s.get("ok"):
            continue
        if s.get("saved"):
            out.append(str(s["saved"]))
        if s.get("name") in ("write_file", "edit_file", "append_file"):
            path = (s.get("arguments") or {}).get("path")
            if path:
                out.append(str(path))
    return list(dict.fromkeys(out))


def gather(files, expected=(), steps=None, bases=(), most=6):
    """The files a step left, as rows {path, size, expected}: the expected ones first, then the ones its tools
    wrote, then the rest of what changed in the shared folder; the app's own copies are left out."""
    rows, seen = [], set()

    def add(path, is_expected=False):
        p = Path(str(path))
        if not p.is_absolute():
            p = next((Path(b) / p for b in bases if (Path(b) / p).is_file()), p)
        key = str(p)
        if key in seen:
            return
        try:
            if not p.is_file():
                return
            size = p.stat().st_size
        except OSError:
            return
        if not is_expected and any(part in SKIP_FOLDERS for part in p.parts[-3:-1]):
            return
        seen.add(key)
        rows.append({"path": key, "size": size, "expected": bool(is_expected)})
    for path in expected or ():
        add(path, True)
    for path in written_paths(steps):
        add(path)
    for path in files or ():
        add(path)
    return rows[:most]


def evidence_text(rows, budget=2400):
    """What the files hold, for a reader that cannot open them (the check, a planner): each file's path and size
    and the beginning of its text, inside `budget` characters in all."""
    if not rows:
        return ""
    each = max(240, int(budget) // len(rows))
    out = []
    for row in rows:
        head = f"### {row['path']} ({pretty_size(row['size'])})"
        if row["size"] == 0:
            out.append(head + "\n(empty)")
            continue
        start = read_start(row["path"], each)
        if start is None:
            out.append(head + "\n(not a text file: its content is not shown)")
        else:
            more = row["size"] > len(start.encode("utf-8", errors="replace")) + 8
            out.append(head + "\n" + start + ("\n…(the file goes on)" if more else ""))
    return "\n\n".join(out)


def closing_text(steps):
    """(the text the agent wrote after its last tool call, the longest text it wrote in the turn)."""
    closing, longest = "", ""
    for s in steps or []:
        kind = s.get("type")
        if kind == "tool":
            closing = ""
        elif kind == "text":
            text = (s.get("text") or "").strip()
            closing = text
            if len(text) > len(longest):
                longest = text
    return closing, longest


def tools_account(steps, most=6):
    """What the agent's tools did, in the steps' own words: for a turn that ended without a written result."""
    done = [s for s in steps or [] if s.get("type") == "tool" and s.get("ok") and s.get("name") not in NOT_RESULTS]
    if not done:
        return ""
    lines = []
    for s in done[-most:]:
        result = " ".join(str(s.get("result") or "").split())[:300]
        lines.append(f"- {s.get('label') or s.get('name')}: {result or 'done'}")
    return "\n".join(lines)


def is_thin(text, rows):
    """A reply that points at the result instead of holding it: short, and either it names a file the step left
    or it says little more than that the work is done."""
    text = (text or "").strip()
    if not text:
        return True
    if len(text) > THIN_CHARS:
        return False
    low = text.lower()
    if any(Path(r["path"]).name.lower() in low for r in rows):
        return True
    return bool(rows) and bool(POINTER.search(text))


def packet(content, steps=None, files=(), expected=(), bases=(), budget=2400):
    """The packet for one finished attempt at a step. `content` is the reply as it was stored; `steps` the turn's
    steps (text, tool calls and their results); `files` what changed in the shared folder; `expected` the paths
    the step had to leave.

    Returns {"result", "evidence", "files", "thin", "source", "handed"}:
      source  reply (the agent's closing text) | earlier (it wrote its result before its last tool call and then
              stopped) | tools (it wrote no result: what its tools did) | none
      thin    the result points at files more than it says anything: readers should look at the evidence"""
    content = (content or "").strip()
    closing, longest = closing_text(steps) if steps else (content, content)
    rows = gather(files, expected, steps, bases)
    result, source = content, "reply"
    stale = bool(steps) and not closing and bool(content)     # the stored reply is from before its last tool call
    if stale or not content:
        if longest and (len(longest) > THIN_CHARS or not rows):
            result, source = longest, "earlier" if stale or not closing else "reply"
        else:
            account = tools_account(steps)
            if account:
                lead = (longest + "\n\n") if longest else ""
                result = (lead + "(The agent ended without writing a result. What its tools did, as the app "
                          "recorded it:)\n" + account)
                source = "tools"
            elif longest:
                result, source = longest, "earlier"
            else:
                result, source = "", "none"
    elif content == closing and len(content) <= THIN_CHARS and len(longest) > max(THIN_CHARS, len(content) * 3):
        # a full result written first, then a tool call, then "Done.": the result is what it wrote first
        result, source = longest + "\n\n" + content, "earlier"
    thin = is_thin(result, rows) or source == "tools"
    evidence = evidence_text(rows, budget) if rows else ""
    bits = [f"{len(result):,} characters" if result else "no text"]
    if rows:
        shown = ", ".join(f"{Path(r['path']).name} {pretty_size(r['size'])}" for r in rows[:3])
        bits.append(f"{len(rows)} file{'s' if len(rows) != 1 else ''} ({shown}" + ("…" if len(rows) > 3 else "") + ")")
    note = {"earlier": "its result was written before its last tool call",
            "tools": "it wrote no result: put together from what its tools did",
            "none": "nothing to read"}.get(source)
    handed = "handed back " + " and ".join(bits) + (f"; {note}" if note else "")
    return {"result": result, "evidence": evidence, "files": [r["path"] for r in rows], "thin": thin,
            "source": source, "handed": handed}


def with_evidence(result, evidence, room):
    """The result and the files' content in one text of at most `room` characters, for the check: the reply gets
    most of the room unless it is thin, in which case the files do."""
    result, evidence = (result or "").strip(), (evidence or "").strip()
    if not evidence:
        return result[:room] + ("\n…(cut)" if len(result) > room else "")
    share = int(room * (0.3 if len(result) < room * 0.3 else 0.6))
    head = result[:share] + ("\n…(cut)" if len(result) > share else "")
    left = max(300, room - len(head))
    return (head + "\n\nFiles the step left (their content as the app read it from the disk; it counts as part "
            "of the result):\n\n" + evidence[:left] + ("\n…(cut)" if len(evidence) > left else ""))
