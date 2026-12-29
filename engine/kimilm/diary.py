"""KimiLM's own calendar (2.63.0), so that "schedule a meeting with Sence tomorrow at three" works with no account and
no network. Events are kept in the database (setting `diary`) and written to <data>/calendar.ics after every change, a
file any calendar program can open or subscribe to. A connected calendar (a plugin or connector) goes first: these
tools step back when one is there (runner.spoken_tools).

`moment` reads the time in a sentence the way people say it: "tomorrow at 3 pm", "on Friday at half past two",
"the 5th of January at 10", "in 20 minutes". It returns None rather than guess a day."""
import asyncio
import re
from datetime import datetime, timedelta

from .db import new_id

DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december")
NUMBER = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())}
NUMBER |= {"a": 1, "an": 1, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "forty five": 45, "fifty": 50, "sixty": 60, "ninety": 90}
N = r"(\d{1,3}|" + "|".join(sorted(NUMBER, key=len, reverse=True)) + r")"
PART = r"(?:in the (?P<part>morning|afternoon|evening)|(?P<night>tonight|at night))"
CLOCK = re.compile(rf"\b(?:at|from|by|for|to)?\s*(?:(?P<half>half past|quarter past|quarter to)\s+)?\b(?P<h>\d{{1,2}}|{'|'.join(list(NUMBER)[1:13])})"
                   r"(?:[:. ](?P<m>[0-5]\d|oh \d|fifteen|thirty|forty five))?\s*(?P<o>o'?clock)?\s*(?P<ap>[ap]\.?\s?m\b\.?)?", re.I)


def number(text):
    t = str(text).lower()
    return int(t) if t.isdigit() else NUMBER.get(t)


def moment(text, now=None):
    """(datetime, minutes or None, what is left of the text) or None. A day without a time is that day at 9:00 with
    minutes 0 (a whole day)."""
    now = now or datetime.now()
    iso = re.search(r"\b(\d{4})-(\d\d)-(\d\d)(?:[T ](\d\d):(\d\d)(?::\d\d)?)?", text)
    t = " " + text.lower().rstrip(" .?!") + " "
    minutes = None

    def take(m):
        nonlocal t
        t = t[: m.start()] + " " + t[m.end():]
    m = re.search(rf"\bfor (?:about )?{N}(?: and a (half))?[ -](minute|min|hour|hr)s?\b", t) or re.search(r"\bfor (half) an (hour)\b", t)
    if m:
        if m.group(1) == "half":
            minutes = 30
        else:
            minutes = number(m.group(1)) * (60 if m.group(3).startswith("h") else 1) + (30 if m.group(2) else 0)
        take(m)
    if iso:
        try:
            at = datetime(*[int(x) for x in iso.groups()[:3]], int(iso.group(4) or 9), int(iso.group(5) or 0))
        except ValueError:
            return None
        rest = text[: iso.start()] + text[iso.end():]
        return at, minutes if minutes is not None else (None if iso.group(4) else 0), " ".join(rest.split())
    m = re.search(rf"\bin (?:about )?(?:{N}|half an) ?(minute|min|hour|hr|day|week)s?\b", t)
    if m:
        n = number(m.group(1)) if m.group(1) else 0.5
        unit = m.group(2)
        take(m)
        at = now + (timedelta(minutes=n) if unit.startswith("m") else timedelta(hours=n) if unit.startswith("h") else timedelta(days=n * (7 if unit == "week" else 1)))
        if not unit.startswith(("d", "w")):
            return at.replace(second=0, microsecond=0), minutes, " ".join(t.split())
        day = at.date()
    else:
        day = None
    for pattern, days in ((r"\b(?:the )?day after tomorrow\b", 2), (r"\btomorrow\b", 1), (r"\btoday\b|\bthis (?=morning|afternoon|evening)|\btonight\b", 0)):
        m = None if day else re.search(pattern, t)
        if m:
            day = (now + timedelta(days=days)).date()
            if m.group().strip() != "tonight":
                take(m)
                t = re.sub(r"\s(morning|afternoon|evening)\b", r" in the \1", t.replace("in the ", " "), count=1)
    if not day:
        m = re.search(rf"\b(?:on )?(next |this )?({'|'.join(DAYS)})\b", t)
        if m:
            ahead = (DAYS.index(m.group(2)) - now.weekday()) % 7 or 7
            if (m.group(1) or "").strip() == "next" and ahead < 7 - now.weekday():
                ahead += 7                               # "next Friday", said on a Tuesday, is not this week's
            day = (now + timedelta(days=ahead)).date()
            take(m)
    if not day:
        month = "|".join(f"{x[:3]}(?:{x[3:]})?" if len(x) > 3 else x for x in MONTHS)
        m = re.search(rf"\b(?:on )?(?:the )?(\d{{1,2}})(?:st|nd|rd|th)?(?: of)? ({month})\b(?:,? (\d{{4}}))?", t)
        n = None if m else re.search(rf"\b(?:on )?({month}) (?:the )?(\d{{1,2}})(?:st|nd|rd|th)?\b(?:,? (\d{{4}}))?", t)
        hit = (m.group(1), m.group(2), m.group(3)) if m else (n.group(2), n.group(1), n.group(3)) if n else None
        if hit:
            mon = next(i for i, x in enumerate(MONTHS, 1) if x.startswith(hit[1][:3]))
            try:
                day = datetime(int(hit[2] or now.year), mon, int(hit[0])).date()
                if not hit[2] and day < now.date():
                    day = day.replace(year=now.year + 1)
            except ValueError:
                return None
            take(m or n)
    part = re.search(PART, t)
    if part:
        take(part)
    hour = minute = None
    noon = re.search(r"\b(?:at )?(noon|midday|midnight)\b", t)
    if noon:
        hour, minute = (0 if noon.group(1) == "midnight" else 12), 0
        take(noon)
    else:
        for c in CLOCK.finditer(t):                      # a number is a time when something says so
            if not (c["ap"] or c["o"] or c["half"] or c["m"] and c["m"].isdigit() or re.match(r"\s*(?:at|from|by)\b", c.group()) or (day and re.match(r"\s*for\b", c.group()))):
                continue
            hour, minute = number(c["h"]), {"fifteen": 15, "thirty": 30, "forty five": 45}.get(c["m"] or "", int(re.sub(r"\D", "", c["m"] or "") or 0))
            if hour is None or hour > 23:
                hour = None
                continue
            if c["half"]:
                hour, minute = (hour, 30) if c["half"].startswith("half") else (hour, 15) if c["half"].endswith("past") else (hour - 1, 45)
            ap = (c["ap"] or "")[:1]
            late = part and (part["part"] in ("afternoon", "evening") or part["night"])
            if hour < 12 and (ap == "p" or late or (not ap and not part and 1 <= hour <= 6)):       # "at three": the afternoon
                hour += 12
            elif hour == 12 and ap == "a":
                hour = 0
            take(c)
            till = re.search(rf"\b(?:to|until|till) {N}(?::([0-5]\d))?\s*(?:[ap]\.?m\b\.?)?\s*$", t)
            if till and number(till.group(1)) and minutes is None:                                   # "from ten to eleven"
                span = (number(till.group(1)) % 12 * 60 + int(till.group(2) or 0) - (hour % 12 * 60 + minute)) % 720
                minutes = span or None
                take(till)
            break
    if hour is None and part:
        hour, minute = {"morning": 9, "afternoon": 14, "evening": 18}.get(part["part"], 20), 0
    if day is None and hour is None:
        return None
    whole = hour is None
    at = datetime.combine(day or now.date(), datetime.min.time()).replace(hour=9 if whole else hour, minute=0 if whole else minute)
    if day is None and at <= now:
        at += timedelta(days=1)
    return at, 0 if whole and minutes is None else minutes, " ".join(t.split())


def spoken_day(at, now=None):
    days = (at.date() - (now or datetime.now()).date()).days
    return "today" if days == 0 else "tomorrow" if days == 1 else at.strftime("%A") if 1 < days < 7 else f"{at.strftime('%A')}, {at.strftime('%B')} {at.day}"


def spoken_time(at):
    return f"{int(at.strftime('%I'))}{at.strftime(':%M') if at.minute else ''} {at.strftime('%p')}"


def recase(rest, original):
    """The words of `rest` as they were written in `original` (a name keeps its capital)."""
    was = {w.lower(): w for w in re.findall(r"[\w'’.@-]+", original)}
    return " ".join(was.get(w, w) for w in rest.split())


class Diary:
    def __init__(self, app):
        self.app, self.db = app, app.db

    def all(self):
        return sorted(self.db.setting("diary", []) or [], key=lambda e: e["start"])

    def save(self, rows):
        self.db.set_setting("diary", rows)
        (self.app.paths.data / "calendar.ics").write_text(self.ics(rows), encoding="utf-8", newline="")
        self.app.bus.publish("diary_changed")

    def between(self, start, end):
        return [e for e in self.all() if e["start"] < end.isoformat() and self.end(e) > start.isoformat()]

    @staticmethod
    def end(e):
        at = datetime.fromisoformat(e["start"])
        return (at + timedelta(minutes=e["minutes"] or 1440) if e["minutes"] else at.replace(hour=23, minute=59)).isoformat()

    def add(self, title, at, minutes=None, people="", place="", remind=10):
        title = " ".join(str(title or "").split())[:200] or "Event"
        row = {"id": new_id("ev_"), "title": title[0].upper() + title[1:], "start": at.replace(second=0, microsecond=0, tzinfo=None).isoformat(),
               "minutes": 60 if minutes is None else max(0, int(minutes)), "people": str(people or "")[:300], "place": str(place or "")[:200],
               "remind": max(0, int(remind)), "told": False}
        clash = [e for e in self.between(at, at + timedelta(minutes=row["minutes"] or 1)) if e["minutes"]] if row["minutes"] else []
        self.save([*self.all(), row])
        return row, clash

    def find(self, words):
        rows = [e for e in self.all() if self.end(e) >= datetime.now().isoformat()]
        want = set(re.findall(r"\w+", str(words or "").lower())) - {"the", "a", "my", "with", "meeting", "event", "on", "at"}
        hit = next((e for e in rows if e["id"] == words), None)
        if hit:
            return [hit]
        found = [(len(want & set(re.findall(r"\w+", f"{e['title']} {e['people']}".lower()))), e) for e in rows]
        top = max((n for n, _ in found), default=0)
        return [e for n, e in found if n == top and n] or (rows if len(rows) == 1 and not want else [])

    def change(self, eid, **new):
        rows = self.all()
        row = next(e for e in rows if e["id"] == eid)
        row.update({k: v for k, v in new.items() if v is not None})
        if "start" in new:
            row["told"] = False
        self.save(rows)
        return row

    def remove(self, eid):
        self.save([e for e in self.all() if e["id"] != eid])

    @staticmethod
    def ics(rows):
        def esc(t):
            return re.sub(r"([\\;,])", r"\\\1", str(t)).replace("\n", "\\n")

        def fold(line):                                 # RFC 5545: at most 75 bytes on a line
            out, part = [], ""
            for ch in line:
                if len((part + ch).encode()) > 73:
                    out.append(part)
                    part = " "
                part += ch
            return "\r\n".join([*out, part])
        lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//KimiLM//Calendar//EN"]
        for e in rows:
            at = datetime.fromisoformat(e["start"])
            lines += ["BEGIN:VEVENT", f"UID:{e['id']}@kimilm", f"DTSTAMP:{at.strftime('%Y%m%dT%H%M%S')}"]
            lines += [f"DTSTART:{at.strftime('%Y%m%dT%H%M%S')}", f"DURATION:PT{e['minutes']}M"] if e["minutes"] else [f"DTSTART;VALUE=DATE:{at.strftime('%Y%m%d')}"]
            lines += [f"SUMMARY:{esc(e['title'])}"]
            lines += [f"DESCRIPTION:With {esc(e['people'])}"] if e["people"] else []
            lines += [f"LOCATION:{esc(e['place'])}"] if e["place"] else []
            lines += ["BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{esc(e['title'])}", f"TRIGGER:-PT{e['remind']}M", "END:VALARM"] if e["remind"] and e["minutes"] else []
            lines += ["END:VEVENT"]
        return "\r\n".join([*(fold(x) for x in lines), "END:VCALENDAR", ""])

    def due(self, now=None):
        """What the user is to be reminded of now; each once."""
        now = now or datetime.now()
        out, rows = [], self.all()
        for e in rows:
            at = datetime.fromisoformat(e["start"])
            if e["told"] or not e["minutes"] or not at - timedelta(minutes=e["remind"]) <= now:
                continue
            e["told"] = True
            if now <= at + timedelta(minutes=5):
                out.append(e)
        if any(e["told"] for e in rows) and rows != self.all():
            self.save(rows)
        return out

    async def loop(self):
        while True:
            await asyncio.sleep(15)
            try:
                for e in self.due():
                    at = datetime.fromisoformat(e["start"])
                    self.app.bus.publish("notify", title=e["title"], level="action", body=f"{spoken_time(at)}" + (f", {e['place']}" if e["place"] else ""))
            except Exception as exc:                     # noqa: BLE001 — one bad entry must not end the reminders
                self.app.log(f"calendar: {type(exc).__name__}: {exc}")
