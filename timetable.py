"""Your school timetable: what's on today, tomorrow, next, and when your next X is.

The week lives in timetable.json. Each day is a list of lessons in order; a lesson
can be a double. Bell times are optional: without them Jarvis can still tell you
what's on any day, and with them he can also say what's next right now.
"""

import datetime
import json
import re
from pathlib import Path

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
ALIASES = {
    "pe": "PE", "p.e": "PE", "phe": "PE", "gym": "PE", "sport": "PE", "sports": "PE",
    "maths": "Maths", "math": "Maths", "geo": "Geography", "geography": "Geography",
    "chem": "Chemistry", "chemistry": "Chemistry", "bio": "Biology", "biology": "Biology",
    "physics": "Physics", "phys": "Physics", "science": "science", "french": "French",
    "islamic": "Islamic", "islam": "Islamic", "islamiat": "Islamic", "english": "English",
    "moral education": "Moral Education", "moral": "Moral Education", "me": "Moral Education",
    "assembly": "Assembly", "form": "Form time", "form time": "Form time", "registration": "Form time",
}
SCIENCES = {"Physics", "Chemistry", "Biology"}


def subject_from(text):
    t = (text or "").lower().strip(" ?.")
    t = re.sub(r"\b(lesson|class|period)s?\b", "", t).strip()
    return ALIASES.get(t) or next((v for k, v in ALIASES.items() if re.search(rf"\b{re.escape(k)}\b", t)), None)


def low(label):
    """'Today' -> 'today', 'On Monday' -> 'on Monday'."""
    return label[0].lower() + label[1:] if label else label


def join(items):
    items = list(items)
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


class Timetable:
    def __init__(self, path):
        self.path = Path(path)
        self.data = {}
        self.load()

    def load(self):
        try:
            self.data = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            self.data = {}

    @property
    def ready(self):
        return bool(self.data.get("week"))

    def lessons(self, day):
        """[(subject, length)] for a weekday name, with break/lunch markers left out."""
        out = []
        for item in self.data.get("week", {}).get(day, []):
            if isinstance(item, str):
                out.append((item, 1))
            elif isinstance(item, dict) and item.get("subject"):
                out.append((item["subject"], int(item.get("length", 1))))
        return out

    def teaching(self, day):
        return [(s, n) for s, n in self.lessons(day) if s not in ("Break", "Lunch")]

    # ---- spoken answers
    def describe_day(self, day, label=None):
        label = label or day.capitalize()
        items = [s + (" (double)" if n > 1 else "") for s, n in self.teaching(day) if s not in ("Form time", "Assembly")]
        if not items:
            return f"No school {low(label)}."
        return f"{label} you've got {join(items)}."

    def has(self, day, subject):
        return any(s == subject for s, _ in self.teaching(day))

    def next_day_with(self, subject, start):
        """Next date (from start, inclusive) that has this subject."""
        for i in range(0, 8):
            d = start + datetime.timedelta(days=i)
            if self.has(DAYS[d.weekday()], subject):
                return d
        return None

    def slots(self, day):
        """[(subject, start, end)] using the bell times, if they're set."""
        bells = self.data.get("bells") or []
        if not bells:
            return []
        out, i = [], 0
        for subject, n in self.lessons(day):
            if i + n - 1 >= len(bells):
                break
            try:
                start = datetime.datetime.strptime(bells[i][0], "%H:%M").time()
                end = datetime.datetime.strptime(bells[i + n - 1][1], "%H:%M").time()
            except Exception:
                return []
            out.append((subject, start, end))
            i += n
        return out

    def now_and_next(self, now=None):
        now = now or datetime.datetime.now()
        day = DAYS[now.weekday()]
        slots = [x for x in self.slots(day) if x[0] not in ("Break", "Lunch")]
        if not slots:
            return None
        t = now.time()
        current = next((s for s in slots if s[1] <= t < s[2]), None)
        upcoming = next((s for s in slots if s[1] > t), None)
        return current, upcoming

    def answer(self, question, now=None):
        """Handles timetable questions. Returns a spoken reply, or None if it isn't one."""
        if not self.ready:
            return None
        now = now or datetime.datetime.now()
        t = question.lower().strip(" ?.!")
        t = re.sub(r"[^\w\s']", " ", t)
        t = re.sub(r"\s+", " ", t).strip()
        today = DAYS[now.weekday()]
        tomorrow = DAYS[(now.weekday() + 1) % 7]

        def which_day(text):
            if "tomorrow" in text:
                return tomorrow, "Tomorrow"
            for d in DAYS:
                if re.search(rf"\b{d}\b", text):
                    return d, f"On {d.capitalize()}"
            return today, "Today"

        # what's next / what's now
        if re.fullmatch(r"(what'?s|what is|whats) (next|my next (lesson|class|period))|what (lesson|class|period) is next|"
                        r"what do i have next|what'?s (now|on now)|what (lesson|class) am i in|what do i have now", t):
            nn = self.now_and_next(now)
            if nn is None:
                if not self.data.get("bells"):
                    return ("I don't have your bell times yet, so I can't tell what's next. " +
                            self.describe_day(today, "Today"))
                return self.describe_day(today, "Today") if self.teaching(today) else "No school today."
            current, upcoming = nn
            bits = []
            if current:
                bits.append(f"You're in {current[0]} until {current[2].strftime('%I:%M').lstrip('0')}")
            if upcoming:
                bits.append(f"next is {upcoming[0]} at {upcoming[1].strftime('%I:%M').lstrip('0')}")
            if not bits:
                return "You're done for the day."
            s = ", and ".join(bits) if current else bits[0][0].upper() + bits[0][1:]
            return s + "."

        # what's my first / third / last lesson (on Monday)
        m = re.fullmatch(r"(what'?s|whats|what is|which is) (my |the )?(?P<n>first|1st|second|2nd|third|3rd|fourth|4th|fifth|5th|"
                         r"sixth|6th|seventh|7th|last|final) (lesson|class|period|subject)( on| for)?( today| tomorrow| \w+day)?", t)
        if m:
            day, label = which_day(t)
            items = [s for s, _ in self.teaching(day) if s not in ("Form time", "Assembly")]
            if not items:
                return f"No school {low(label)}."
            order = {"first": 1, "1st": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3, "fourth": 4, "4th": 4,
                     "fifth": 5, "5th": 5, "sixth": 6, "6th": 6, "seventh": 7, "7th": 7}
            word = m.group("n")
            if word in ("last", "final"):
                return f"Your last lesson {low(label)} is {items[-1]}."
            k = order[word]
            if k > len(items):
                return f"You only have {len(items)} lessons {low(label)}."
            nice = {1: "first", 2: "second", 3: "third"}.get(k, f"{k}th")
            return f"Your {nice} lesson {low(label)} is {items[k - 1]}."

        # do I have X (today / tomorrow / on Monday)
        m = re.fullmatch(r"(do|have) i (got |have )?(a |an )?(?P<x>.+?)( lesson| class)?( today| tomorrow| (on |for )?\w+day)?", t)
        if m and t.startswith(("do i", "have i")):
            subject = subject_from(m.group("x"))
            if subject:
                day, label = which_day(t)
                if subject == "science":
                    sci = [s for s, _ in self.teaching(day) if s in SCIENCES]
                    return f"Yes, {low(label)} you've got {join(sci)}." if sci else f"No science {low(label)}."
                if self.has(day, subject):
                    n = next(n for s, n in self.teaching(day) if s == subject)
                    return f"Yes, {low(label)} you've got {subject}{' (a double)' if n > 1 else ''}."
                nxt = self.next_day_with(subject, now + datetime.timedelta(days=1 if label == "Today" else 0))
                after = f" Your next one is on {DAYS[nxt.weekday()].capitalize()}." if nxt else ""
                return f"No {subject} {low(label)}.{after}"

        # when is my next X
        m = re.fullmatch(r"when('?s| is| do i have)( my)? (next )?(?P<x>.+?)( lesson| class)?", t)
        if m:
            subject = subject_from(m.group("x"))
            if subject and subject != "science":
                nxt = self.next_day_with(subject, now)
                if not nxt:
                    return f"I can't see {subject} on your timetable."
                if nxt.date() == now.date():
                    slot = next((x for x in self.slots(today) if x[0] == subject and x[1] > now.time()), None)
                    if slot:
                        return f"Today at {slot[1].strftime('%I:%M').lstrip('0')}."
                    if self.data.get("bells"):
                        nxt = self.next_day_with(subject, now + datetime.timedelta(days=1))
                        return f"On {DAYS[nxt.weekday()].capitalize()}." if nxt else "Not this week."
                    return "You've got it today."
                if (nxt.date() - now.date()).days == 1:
                    return "Tomorrow."
                return f"On {DAYS[nxt.weekday()].capitalize()}."

        # what do I have today / tomorrow / on Monday
        if re.fullmatch(r"(what|which) (lessons |classes |subjects )?(do i have|have i got|is on|am i doing)"
                        r"( at school)?( today| tomorrow| (on |for )?\w+day)?( at school)?|"
                        r"(what'?s|whats|what is) (on )?my (timetable|schedule)( for)?( today| tomorrow| (on |for )?\w+day)?|"
                        r"(my )?(timetable|schedule|lessons|classes)( for)?( today| tomorrow| (on |for )?\w+day)", t):
            day, label = which_day(t)
            return self.describe_day(day, label)
        return None

    def briefing_line(self, now=None):
        now = now or datetime.datetime.now()
        day = DAYS[now.weekday()]
        if not self.teaching(day):
            return ""
        first = next((s for s, _ in self.teaching(day) if s not in ("Form time", "Assembly")), None)
        line = self.describe_day(day, "Today")
        slots = self.slots(day)
        if slots and first:
            start = next((x[1] for x in slots if x[0] == first), None)
            if start and now.time() < start:
                line += f" First up is {first} at {start.strftime('%I:%M').lstrip('0')}."
        return line

    def prompt_block(self):
        if not self.ready:
            return ""
        rows = []
        for d in DAYS:
            items = self.teaching(d)
            if items:
                rows.append(f"{d.capitalize()}: " + ", ".join(s + (" (double)" if n > 1 else "") for s, n in items))
        bells = self.data.get("bells")
        rows.append("Bell times: " + (", ".join(f"{a}-{b}" for a, b in bells) if bells else "not set yet"))
        return "\n".join(rows)
