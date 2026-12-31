"""Nothing goes round in circles (2.64.0). One place for the ways work gets stuck, each found by code, never by asking
the model that is stuck:

  Babble   a reply that writes the same thing again and again. On a laptop that writes two tokens a second, a reply of
           2,048 tokens that says one sentence sixty times is a quarter of an hour in which everything looks alive. It is
           cut where the repetition began (llm.py, while it is being written).
  Circle   actions that come back in the same order: edit, run, undo, run, edit … Each one succeeds and each one changes
           something, so the guard for useless calls (runner.LoopGuard) sees nothing wrong; the order of the calls shows it.
  News     steps of a long task that are accepted and bring nothing: the same findings in other words, no new file.
  distinct a plan that lists the same step twice.

What happens then is the caller's, and always the same three: once, a way out is tried (another approach, a stronger
model: Turn.unstick); if that turns in circles too, the work stops with what it has; and the answer says what was tried,
and asks the one thing that would help."""
import hashlib
import re


class Babble:
    """Fed a text as it is written; `add` is True once the end of it only repeats. `strict`: text that may rightly hold
    rows that look alike (code, data, a file's content): only exact repetition counts, and more of it."""
    EVERY, MOST = 48, 1600      # MOST 520 until 2.69.0: a model wrote one 800-letter call twenty-five times over

    def __init__(self, strict=False):
        self.text, self.at, self.strict, self.cut = "", 0, strict, None

    def add(self, piece):
        self.text += piece
        if len(self.text) - self.at < self.EVERY:
            return False
        self.at = len(self.text)
        return self.look()

    def look(self):
        t, n = self.text, len(self.text)
        if n < 240:
            return False
        tail = t[-4000:]
        for p in range(1, self.MOST + 1):
            unit = tail[-p:]
            need = max(600 if p < 8 else 420 if self.strict else 260, (8 if self.strict else 5 if p < 160 else 4 if p <= 520 else 3) * p)
            if need > len(tail) or tail[-2 * p:-p] != unit:
                continue
            if tail[-need:-p] == tail[-need + p:]:
                start = n - need                          # … and back to where it began
                while start > 0 and t[start - 1] == t[start - 1 + p]:
                    start -= 1
                self.cut = start + p                      # it is said once
                return True
        return not self.strict and self.lines()

    def lines(self):
        """"Step 41: check the file again." "Step 42: check the file again." …"""
        if self.text.count("```") % 2:
            return False
        rows = [(m.start(), re.sub(r"\d+", "#", m.group()).strip().lower()) for m in re.finditer(r"[^\n]+", self.text)][-16:-1]
        rows = [r for r in rows if len(r[1].split()) >= 4 and not r[1].startswith("|")]
        if len(rows) < 12 or len({r[1] for r in rows[-12:]}) > 2:
            return False
        self.cut = rows[-12][0] + len(self.text[rows[-12][0]:].split("\n", 1)[0])
        return True

    def kept(self):
        """The text with the repeated part said once, to the end of its sentence."""
        if self.cut is None:
            return self.text
        end = None if re.search(r"[.!?\n]\s*$", self.text[: self.cut]) else re.match(r"[^\n.!?]{0,12}[.!?]", self.text[self.cut:])
        return self.text[: self.cut + (end.end() if end else 0)].rstrip()


class Circle:
    """The order of the calls of one reply. `add` returns the tools that go round, or None."""
    def __init__(self):
        self.calls = []

    def add(self, name, args, result):
        said = re.sub(r"\d+(?:[.,:]\d+)*", "#", str(result or "")[:600])
        self.calls.append((name, hashlib.sha1(f"{name}{args}|{said}".encode("utf-8", "ignore")).hexdigest()))
        keys = [k for _, k in self.calls]
        for size in (1, 2, 3, 4, 5, 6):
            times = 4 if size == 1 else 3
            if len(keys) >= size * times and all(keys[-size * (i + 1): len(keys) - size * i] == keys[-size:] for i in range(times)):
                return list(dict.fromkeys(n for n, _ in self.calls[-size:]))
        return None


def _words(text):
    return {w for w in re.findall(r"[a-z0-9]{4,}", str(text or "").lower())}


class News:
    """Did a step bring anything? Kept over a long task: the words of everything found so far, and the files."""
    def __init__(self, handoffs=()):
        self.words, self.files, self.quiet = set(), set(), 0
        for h in handoffs:
            self.add(h)
        self.quiet = 0

    def add(self, h):
        said = _words(f"{h.get('done')} {h.get('found')} {h.get('evidence')}")
        files = set(h.get("files") or []) - self.files
        fresh = said - self.words
        new = bool(files) or len(fresh) >= 12 or (len(said) >= 4 and len(fresh) / len(said) >= 0.3)
        self.words |= said
        self.files |= files
        self.quiet = 0 if new else self.quiet + 1
        return new


def distinct(items, text):
    """The items without those that say the same as an earlier one, word for word (numbers and names count: "read a.csv"
    and "read b.csv" are two steps)."""
    seen, out = set(), []
    for item in items:
        key = " ".join(sorted(set(re.findall(r"[\w./-]+", str(text(item)).lower()))))
        if key and key in seen:
            continue
        seen.add(key)
        out.append(item)
    return out
