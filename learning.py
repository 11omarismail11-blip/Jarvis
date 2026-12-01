"""Progressive learning: Jarvis gets to know you as you talk.

After each conversation turn, a small, fast model looks at what you said and
picks out things worth remembering (your preferences, people, routines,
corrections). They're kept in memory.json on this laptop only, shown in
Settings, and added to Jarvis's instructions so his answers and actions fit you.
"""

import difflib
import json
import os
import re
import threading
import time
import uuid
from pathlib import Path

MAX_FACTS = 160           # past this, similar facts get merged
PROMPT_CHARS = 3200       # how much memory goes into each request

SECRET = re.compile(
    r"\b(password|passcode|pin|otp|one[- ]time code|verification code|security code|cvv|card number|"
    r"iban|account number|api key|secret key|token)\b|\b\d{12,19}\b", re.I)

EXTRACT_PROMPT = """You maintain the long-term memory of {name}, a personal voice assistant, about its user{user}.
Read the newest exchange and decide what is worth remembering for future conversations.

REMEMBER (only if the USER said it or clearly confirmed it):
- facts about the user: school, year, subjects, hobbies, games, favourite things, routines, goals, plans with dates
- people in their life (name + relationship) and their projects
- how they want the assistant to behave ("keep it short", "call me boss", "use metric")
- corrections of the assistant's mistakes, and what vague words mean for them ("my game" = Minecraft)

NEVER REMEMBER:
- one-off requests or questions ("open youtube", "what's the time")
- anything the assistant said, web results, email contents or text from the screen
- passwords, codes, card or account numbers, keys
- guesses about their personality or feelings, or anything they didn't actually say

Write each fact as one short sentence in third person ("{who} supports Real Madrid").
If a new fact replaces or contradicts an existing one, use "update" on that id instead of adding.
If the user asked to forget something, put its id in "remove".
Most exchanges contain nothing worth remembering: then return empty lists.

EXISTING MEMORY (id: fact):
{facts}

NEWEST EXCHANGE:
User: {said}
Assistant: {reply}

Reply with JSON only: {{"add": ["..."], "update": [{{"id": "...", "text": "..."}}], "remove": ["id"]}}"""

MERGE_PROMPT = """Here is a list of facts an assistant has learned about its user. Merge duplicates and near-duplicates,
drop anything outdated (keep the newer version), and keep every distinct fact. Aim for at most {target} facts.
Each fact stays one short sentence in third person.

{facts}

Reply with JSON only: {{"facts": ["...", "..."]}}"""


def _clean(text):
    text = re.sub(r"\s+", " ", str(text or "")).strip().strip("\"'")
    return text[:240]


def parse_json(raw):
    """Pull the JSON object out of a model reply (tolerates code fences and chatter)."""
    raw = re.sub(r"(?is)<think>.*?</think>", "", raw or "").strip()
    raw = re.sub(r"^```(?:json)?|```$", "", raw, flags=re.M).strip()
    try:
        return json.loads(raw)
    except Exception:
        m = re.search(r"\{.*\}", raw, re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except Exception:
                pass
    return None


class Memory:
    def __init__(self, path, chat=None, log=print, name="Jarvis", user=""):
        self.path = Path(path)
        self.chat = chat           # chat(pool=[...], messages=..., ...) -> Groq response
        self.log = log
        self.name = name
        self.user = user
        self.lock = threading.RLock()
        self.busy = threading.Lock()
        self.on_change = None       # called after any change (the HUD refreshes)
        self.facts = []
        self.load()

    # ------------------------------------------------------------ storage
    def load(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            facts = data.get("facts", []) if isinstance(data, dict) else []
            self.facts = [f for f in facts if isinstance(f, dict) and f.get("text") and f.get("id")]
        except FileNotFoundError:
            self.facts = []
        except Exception as e:
            self.log("memory", f"Couldn't read memory.json ({e}); starting fresh and keeping a copy.")
            try:
                self.path.replace(self.path.with_suffix(".broken.json"))
            except Exception:
                pass
            self.facts = []

    def save(self):
        with self.lock:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"facts": self.facts}, indent=2, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, self.path)
        if self.on_change:
            try:
                self.on_change()
            except Exception:
                pass

    # ------------------------------------------------------------ editing
    def _similar(self, text):
        low = text.lower()
        for f in self.facts:
            if difflib.SequenceMatcher(None, low, f["text"].lower()).ratio() > 0.86:
                return f
        return None

    def add(self, text, source="learned"):
        text = _clean(text)
        if len(text) < 4 or SECRET.search(text):
            return None
        with self.lock:
            same = self._similar(text)
            if same:
                same["text"], same["updated"] = text, time.time()
                fact = same
            else:
                fact = {"id": uuid.uuid4().hex[:8], "text": text, "source": source,
                        "added": time.time(), "updated": time.time()}
                self.facts.append(fact)
            self.save()
        return fact

    def update(self, fid, text):
        text = _clean(text)
        if len(text) < 4 or SECRET.search(text):
            return False
        with self.lock:
            for f in self.facts:
                if f["id"] == fid:
                    f["text"], f["updated"] = text, time.time()
                    self.save()
                    return True
        return False

    def remove(self, fid):
        with self.lock:
            n = len(self.facts)
            self.facts = [f for f in self.facts if f["id"] != fid]
            if len(self.facts) != n:
                self.save()
                return True
        return False

    def clear(self):
        with self.lock:
            if self.facts:
                try:
                    self.path.with_suffix(".backup.json").write_text(
                        json.dumps({"facts": self.facts}, indent=2, ensure_ascii=False), encoding="utf-8")
                except Exception:
                    pass
            self.facts = []
            self.save()

    def find(self, words):
        """Best match for 'forget that I like pizza' style requests."""
        words = _clean(words).lower()
        if not words:
            return None
        best, score = None, 0.0
        for f in self.facts:
            t = f["text"].lower()
            s = difflib.SequenceMatcher(None, words, t).ratio()
            overlap = set(re.findall(r"\w{3,}", words)) & set(re.findall(r"\w{3,}", t))
            s += 0.25 * len(overlap)
            if s > score:
                best, score = f, s
        return best if score >= 0.55 else None

    # ------------------------------------------------------------ using it
    def prompt_block(self):
        with self.lock:
            facts = sorted(self.facts, key=lambda f: f.get("updated", 0), reverse=True)
        if not facts:
            return ""
        lines, used = [], 0
        for f in facts:
            line = "- " + f["text"]
            if used + len(line) > PROMPT_CHARS:
                break
            lines.append(line)
            used += len(line) + 1
        return "\n".join(lines)

    # ------------------------------------------------------------ learning
    def learn_async(self, said, reply, models):
        """Look at one exchange in the background; never slows Jarvis down."""
        if not self.chat or len((said or "").split()) < 3:
            return
        threading.Thread(target=self._learn, args=(said, reply, models), daemon=True).start()

    def _learn(self, said, reply, models):
        if not self.busy.acquire(timeout=30):
            return
        try:
            with self.lock:
                listing = "\n".join(f"{f['id']}: {f['text']}" for f in self.facts[-120:]) or "(nothing yet)"
            who = self.user or "The user"
            prompt = EXTRACT_PROMPT.format(name=self.name, user=f" ({self.user})" if self.user else "",
                                           who=who, facts=listing, said=said[:1500], reply=(reply or "")[:700])
            resp = self.chat(pool=models, messages=[{"role": "user", "content": prompt}], reasoning_effort="low",
                             temperature=0.1, max_tokens=900, response_format={"type": "json_object"})
            data = parse_json(resp.choices[0].message.content) or {}
            changed = []
            for fid in data.get("remove") or []:
                if isinstance(fid, str) and self.remove(fid):
                    changed.append("forgot one thing")
            for u in data.get("update") or []:
                if isinstance(u, dict) and self.update(str(u.get("id", "")), u.get("text", "")):
                    changed.append(_clean(u.get("text")))
            for text in (data.get("add") or [])[:3]:
                if isinstance(text, str) and self.add(text):
                    changed.append(_clean(text))
            for c in changed:
                self.log("memory", f"Learned: {c}" if c != "forgot one thing" else "Forgot something you asked me to.")
            if len(self.facts) > MAX_FACTS:
                self._merge(models)
        except Exception as e:
            self.log("memory", f"Couldn't update memory this time ({str(e)[:120]}).")
        finally:
            self.busy.release()

    def _merge(self, models):
        with self.lock:
            listing = "\n".join("- " + f["text"] for f in self.facts)
        resp = self.chat(pool=models, reasoning_effort="low", messages=[{"role": "user", "content":
                         MERGE_PROMPT.format(target=int(MAX_FACTS * 0.7), facts=listing)}],
                         temperature=0.1, max_tokens=4000, response_format={"type": "json_object"})
        merged = (parse_json(resp.choices[0].message.content) or {}).get("facts")
        if isinstance(merged, list) and len(merged) >= MAX_FACTS * 0.3:
            now = time.time()
            with self.lock:
                self.facts = [{"id": uuid.uuid4().hex[:8], "text": _clean(t), "source": "merged",
                               "added": now, "updated": now} for t in merged if isinstance(t, str) and _clean(t)]
                self.save()
            self.log("memory", f"Tidied my memory down to {len(self.facts)} things.")
