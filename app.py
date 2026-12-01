"""Jarvis desktop app.

Runs the assistant (jarvis.py) and shows its HUD in a chromeless window.
The HUD is a small web page served only to this computer (127.0.0.1) and
protected by a one-time token, so other programs and websites can't talk to it.
"""

import json
import os
import queue
import re
import secrets
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.chdir(HERE)

# Opened from the desktop icon there's no console, so send stray output to a log file.
if sys.stdout is None or sys.stderr is None:
    _out = open(HERE / "jarvis-errors.log", "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stdout or _out
    sys.stderr = sys.stderr or _out

NO_WINDOW = "--no-window" in sys.argv          # used by tests
UI_DIR = HERE / "ui"
RUNTIME = HERE / ".runtime.json"
BASE_PORT = 47800
TOKEN = secrets.token_urlsafe(18)
STARTED = time.time()


def popup(msg):
    try:
        if sys.platform == "win32":
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, msg, "Jarvis", 0x10)
        else:
            print(msg)
    except Exception:
        pass


# ---------------------------------------------------------------- the window

def find_browser():
    """A Chromium browser that can show Jarvis as an app window: your chosen one if it can, else Chrome, Brave, Edge."""
    try:
        import browsers
        found = {b["id"]: b for b in browsers.installed()}
        chosen = (J.CFG.get("browser") if J else None) or "auto"
        first = browsers.pick(chosen)
        order = ([first["id"]] if first else []) + ["chrome", "brave", "vivaldi", "edge"]
        for bid in order:
            if bid in found and found[bid]["kind"] == "chromium":
                return found[bid]["exe"]
    except Exception as e:
        print("browser lookup failed:", e)
    return None


def open_window(url):
    """Open the HUD as its own app window (no tabs or address bar). Falls back to the normal browser."""
    if NO_WINDOW:
        return
    exe = find_browser() if sys.platform == "win32" else None
    if exe:
        try:
            global WINDOW_PROC
            WINDOW_PROC = subprocess.Popen([
                exe, f"--app={url}", f"--user-data-dir={HERE / '.window'}", "--window-size=1100,720",
                "--no-first-run", "--no-default-browser-check", "--disable-extensions",
                "--disable-features=Translate,msEdgeTranslate,msEdgeSidebarV2,CalculateNativeWinOcclusion",
                # keep the window awake when it's minimised or behind other windows, so the live link never drops
                "--disable-background-timer-throttling", "--disable-renderer-backgrounding",
                "--disable-backgrounding-occluded-windows",
            ])
            return
        except Exception as e:
            print("Couldn't open the app window:", e)
    webbrowser.open(url)


WINDOW_PROC = None


def close_window():
    """Close the HUD window we opened (used when you tell Jarvis to quit)."""
    try:
        import psutil
        kids = psutil.Process(os.getpid()).children(recursive=True)
        for k in kids:
            try:
                k.terminate()
            except Exception:
                pass
    except Exception:
        pass


def _jarvis_windows():
    """Handles of the HUD window(s), found by title."""
    import ctypes
    from ctypes import wintypes as wt
    user32 = ctypes.windll.user32
    found = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
    def each(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            title = ctypes.create_unicode_buffer(64)
            user32.GetWindowTextW(hwnd, title, 64)
            cls = ctypes.create_unicode_buffer(64)
            user32.GetClassNameW(hwnd, cls, 64)
            if title.value == "Jarvis" and cls.value.startswith("Chrome_WidgetWin"):
                found.append(hwnd)
        return True

    user32.EnumWindows(each, 0)
    return found


_hidden = []


def window_visible(show):
    """Minimise the HUD while a screenshot is taken, then bring it back."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        user32 = ctypes.windll.user32
        if not show:
            _hidden.clear()
            for h in _jarvis_windows():
                if not user32.IsIconic(h):
                    _hidden.append(h)
                    user32.ShowWindow(h, 6)       # SW_MINIMIZE
        else:
            for h in _hidden:
                user32.ShowWindow(h, 4)           # SW_SHOWNOACTIVATE
            _hidden.clear()
    except Exception as e:
        print("window hide/show failed:", e)


# ---------------------------------------------------------------- voices (for Settings)

ACCENTS = {"en-GB": "British", "en-US": "American", "en-AU": "Australian", "en-CA": "Canadian", "en-IE": "Irish",
           "en-IN": "Indian", "en-NZ": "New Zealand", "en-ZA": "South African", "en-SG": "Singaporean",
           "en-PH": "Filipino", "en-KE": "Kenyan", "en-NG": "Nigerian", "en-TZ": "Tanzanian", "en-HK": "Hong Kong"}
FALLBACK_VOICES = [
    ("en-GB-RyanNeural", "Male"), ("en-GB-ThomasNeural", "Male"), ("en-GB-SoniaNeural", "Female"),
    ("en-GB-LibbyNeural", "Female"), ("en-GB-MaisieNeural", "Female"),
    ("en-US-GuyNeural", "Male"), ("en-US-AndrewNeural", "Male"), ("en-US-BrianNeural", "Male"),
    ("en-US-ChristopherNeural", "Male"), ("en-US-EricNeural", "Male"), ("en-US-RogerNeural", "Male"),
    ("en-US-SteffanNeural", "Male"), ("en-US-AriaNeural", "Female"), ("en-US-JennyNeural", "Female"),
    ("en-US-EmmaNeural", "Female"), ("en-US-AvaNeural", "Female"), ("en-US-MichelleNeural", "Female"),
    ("en-AU-WilliamNeural", "Male"), ("en-AU-NatashaNeural", "Female"),
    ("en-IE-ConnorNeural", "Male"), ("en-IE-EmilyNeural", "Female"),
    ("en-CA-LiamNeural", "Male"), ("en-CA-ClaraNeural", "Female"),
    ("en-IN-PrabhatNeural", "Male"), ("en-IN-NeerjaNeural", "Female"),
    ("en-NZ-MitchellNeural", "Male"), ("en-NZ-MollyNeural", "Female"),
    ("en-ZA-LukeNeural", "Male"), ("en-ZA-LeahNeural", "Female"),
]
HOTKEYS = [["ctrl+alt+space", "Ctrl + Alt + Space"], ["ctrl+shift+space", "Ctrl + Shift + Space"],
           ["ctrl+alt+j", "Ctrl + Alt + J"], ["alt+j", "Alt + J"], ["f9", "F9"]]


def voice_info(short, gender=""):
    parts = short.split("-")
    raw = "-".join(parts[2:]).replace("Neural", "")
    name = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", raw).strip() or short
    return {"short": short, "name": name, "accent": ACCENTS.get("-".join(parts[:2]), "-".join(parts[:2])), "gender": gender}


def load_voices():
    try:
        data = json.loads((HERE / "voices.json").read_text(encoding="utf-8"))
        if data and all("short" in v for v in data):
            return data
    except Exception:
        pass
    return [voice_info(s, g) for s, g in FALLBACK_VOICES]


VOICES = load_voices()


def fetch_voices():
    """Get the full, current list of English voices; keep a copy for next time."""
    global VOICES
    try:
        import asyncio
        import edge_tts
        raw = asyncio.run(edge_tts.list_voices())
        found = [voice_info(v["ShortName"], v.get("Gender", "")) for v in raw if v.get("Locale", "").startswith("en-")]
        if found:
            found.sort(key=lambda x: (x["accent"], x["name"]))
            VOICES = found
            (HERE / "voices.json").write_text(json.dumps(found), encoding="utf-8")
    except Exception:
        pass


# ---------------------------------------------------------------- bridge: Jarvis -> HUD

TOOL_NOTES = {
    "search_internet": "Searched the web", "look_at_screen": "Looked at your screen", "check_email": "Checked your inbox",
    "read_email": "Read an email", "send_to_phone": "Sent to your phone", "send_screen_to_phone": "Sent a screenshot to your phone",
    "work_on_clipboard": "Worked on your clipboard", "get_weather": "Checked the weather", "spotify": "Spotify",
    "deep_research": "Started deep research",
}
BOOT_TAGS = {"apps", "voice", "wake", "mail", "phone", "learn"}
NOTE_TAGS = {"mail", "error", "wake", "game", "settings", "weather", "phone", "research", "memory"}


class Bridge:
    """Receives events from jarvis.py (on its threads) and streams them to the HUD."""

    def __init__(self):
        self.clients = []
        self.lock = threading.Lock()
        self.had_client = False
        self.last_client = time.time()
        self.snap = {"state": "starting", "ready": False, "game": False, "draft": None, "chat": [], "boot": [],
                     "stats": None, "weather": None, "fatal": None}

    # ---- plumbing
    def send(self, kind, **data):
        msg = json.dumps({"type": kind, **data})
        with self.lock:
            for q in self.clients:
                q.put(msg)

    def attach(self):
        q = queue.Queue()
        with self.lock:
            self.clients.append(q)
            self.had_client = True
        q.put(json.dumps({"type": "hello", **self.snap, "config": config_summary()}))
        return q

    def detach(self, q):
        with self.lock:
            if q in self.clients:
                self.clients.remove(q)
            self.last_client = time.time()

    def chat(self, who, text, kind="", **extra):
        item = {"who": who, "text": text, "kind": kind, "at": time.time(), **extra}
        self.snap["chat"] = (self.snap["chat"] + [item])[-150:]
        self.send("chat", item=item)

    # ---- called by jarvis.py as ui.event(kind, *args)
    def event(self, kind, *args):
        try:
            self._event(kind, *args)
        except Exception as e:  # the HUD must never take the assistant down
            print("ui event failed:", kind, e)

    def _event(self, kind, *args):
        if kind == "level":
            self.send("level", v=round(float(args[0]), 3))
        elif kind == "status":
            self.snap["state"] = args[0]
            self.send("state", state=args[0])
        elif kind == "log":
            self.on_log(*args)
        elif kind == "draft":
            self.snap["draft"] = args[0]
            self.send("draft", draft=args[0])
        elif kind == "hide":
            window_visible(False)
        elif kind == "show":
            window_visible(True)
        elif kind == "game":
            self.snap["game"] = bool(args[0])
            self.send("game", on=bool(args[0]))
            self.send("config", config=config_summary())
        elif kind == "settings":
            self.send("open_settings")
        elif kind == "report":
            self.chat("note", f"Report ready: {args[0]}", "report", file=str(args[1]))
        elif kind == "quit":
            self.send("bye")
            time.sleep(0.6)
            close_window()
            os._exit(0)
        elif kind == "fatal":
            self.snap["fatal"] = str(args[0])
            self.send("fatal", text=str(args[0]))

    def on_log(self, tag, msg):
        if tag == J.NAME.lower()[:6]:
            self.chat("jarvis", msg)
        elif tag == "you":
            self.chat("you", msg)
        elif tag == "tool":
            name = msg.split(" ", 1)[0]
            if name in TOOL_NOTES and "->" in msg:
                self.chat("note", TOOL_NOTES[name])
        elif tag == "ready":
            self.snap["ready"] = True
            self.send("ready", config=config_summary())
        elif not self.snap["ready"] and tag in BOOT_TAGS:
            self.snap["boot"].append(msg)
            self.send("boot", text=msg)
        elif tag in NOTE_TAGS or (tag == "ai" and "None of the" in msg):
            self.chat("note", msg, "error" if tag == "error" else "")
        if tag == "settings":
            self.send("config", config=config_summary())


def config_summary():
    """Small facts the HUD shows around the edges."""
    try:
        mail_ok = bool(J.mail is not None and J.mail.ready)
    except Exception:
        mail_ok = False
    return {
        "name": J.USER, "assistant": J.NAME, "hotkey": J.HOTKEY, "personality": J.PERSONALITIES[J.PERSONALITY]["label"],
        "wake": bool(J.WAKE_ON), "mail": mail_ok, "phone": all(J.phone_cfg()), "game": bool(J.game_active),
        "apps": len(J.APPS), "city": J.CITY,
    }


def telemetry():
    """CPU, memory, battery every 2 s; weather every 20 min."""
    import psutil
    psutil.cpu_percent(interval=None)
    weather_at, weather_city = 0, None
    while True:
        try:
            batt = psutil.sensors_battery() if hasattr(psutil, "sensors_battery") else None
            stats = {"cpu": round(psutil.cpu_percent(interval=None)), "mem": round(psutil.virtual_memory().percent),
                     "battery": None if batt is None else {"percent": round(batt.percent), "plugged": bool(batt.power_plugged)}}
            bridge.snap["stats"] = stats
            bridge.send("stats", **stats)
            if time.time() - weather_at > 1200 or weather_city != J.CITY:
                weather_at, weather_city = time.time(), J.CITY
                w = J.weather_data()
                bridge.snap["weather"] = w
                bridge.send("weather", weather=w)
        except Exception as e:
            print("telemetry:", e)
        time.sleep(2)


# ---------------------------------------------------------------- web server (this computer only)

TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".woff": "font/woff", ".png": "image/png", ".ico": "image/x-icon", ".svg": "image/svg+xml", ".txt": "text/plain; charset=utf-8"}


class Server(ThreadingHTTPServer):
    allow_reuse_address = False      # on Windows, reuse would let two Jarvises share one port
    daemon_threads = True


_talk_timer = None


def set_talk(down):
    """Hold-to-talk button. Lets go by itself after 35 s in case the 'released' message never arrives."""
    global _talk_timer
    if _talk_timer:
        _talk_timer.cancel()
        _talk_timer = None
    if down:
        J.gui_talk.set()
        _talk_timer = threading.Timer(35, J.gui_talk.clear)
        _talk_timer.daemon = True
        _talk_timer.start()
    else:
        J.gui_talk.clear()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    # ---- helpers
    def host_ok(self):
        host = (self.headers.get("Host") or "").split(":")[0]
        return host in ("127.0.0.1", "localhost")

    def token_ok(self, query=""):
        given = self.headers.get("X-Jarvis-Token") or ""
        if not given and query:
            m = re.search(r"(?:^|&)t=([^&]+)", query)
            given = m.group(1) if m else ""
        return secrets.compare_digest(given, TOKEN)

    def reply(self, code, body=b"", ctype="application/json"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    # ---- GET: the page, its files, and the live event stream
    def do_GET(self):
        if not self.host_ok():
            return self.reply(403, {"error": "forbidden"})
        path, _, query = self.path.partition("?")
        if path == "/events":
            if not self.token_ok(query):
                return self.reply(403, {"error": "forbidden"})
            return self.stream()
        if path == "/api/settings":
            if not self.token_ok():
                return self.reply(403, {"error": "forbidden"})
            return self.reply(200, settings_payload())
        if path == "/api/memory":
            if not self.token_ok():
                return self.reply(403, {"error": "forbidden"})
            return self.reply(200, memory_payload())
        if path in ("/", "/index.html"):
            path = "/ui/index.html"
        if path == "/favicon.ico":
            path = "/ui/icon.png"
        if path.startswith("/ui/"):
            target = (UI_DIR / path[4:]).resolve()
            if UI_DIR.resolve() in target.parents and target.is_file():
                return self.reply(200, target.read_bytes(), TYPES.get(target.suffix, "application/octet-stream"))
        self.reply(404, {"error": "not found"})

    def stream(self):
        q = bridge.attach()
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            while True:
                try:
                    msg = q.get(timeout=3)
                    self.wfile.write(f"data: {msg}\n\n".encode("utf-8"))
                except queue.Empty:
                    self.wfile.write(b": ping\n\n")
                self.wfile.flush()
        except Exception:
            pass
        finally:
            bridge.detach(q)
            self.close_connection = True

    # ---- POST: things you do in the HUD
    def do_POST(self):
        if not self.host_ok() or not self.token_ok():
            return self.reply(403, {"error": "forbidden"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n) or b"{}") if n else {}
        except Exception:
            return self.reply(400, {"error": "bad request"})
        if not isinstance(body, dict):
            return self.reply(400, {"error": "bad request"})
        try:
            self.route(self.path.partition("?")[0], body)
        except Exception as e:
            print("request failed:", self.path, e)
            self.reply(200, {"ok": False, "error": f"That didn't work: {e}"})

    def route(self, route, body):
        if J is None:
            return self.reply(200, {"ok": route == "/api/ping", "app": "jarvis", "error": "Still starting up."})
        if route == "/api/say":
            text = str(body.get("text") or "").strip()
            if text:
                J.text_q.put(text[:2000])
            return self.reply(200, {"ok": True})
        if route == "/api/talk":
            set_talk(bool(body.get("down")))
            return self.reply(200, {"ok": True})
        if route == "/api/draft":
            if body.get("action") in ("send", "discard"):
                J.text_q.put(("action", body["action"]))
            return self.reply(200, {"ok": True})
        if route == "/api/preview":
            voice = str(body.get("voice") or "")
            if any(v["short"] == voice for v in VOICES):
                J.text_q.put(("preview", voice))
            return self.reply(200, {"ok": True})
        if route == "/api/settings":
            err = J.apply_settings(body)
            if not err:
                bridge.send("config", config=config_summary())
            return self.reply(200, {"ok": not err, "error": err or ""})
        if route == "/api/memory":
            action, mem = body.get("action"), J.MEM
            if action == "remove":
                mem.remove(str(body.get("id") or ""))
            elif action == "clear":
                mem.clear()
            elif action == "add":
                text = str(body.get("text") or "").strip()
                if text and not mem.add(text, source="told"):
                    return self.reply(200, {"ok": False, "error": "That looks like a password or number I won't store."})
            return self.reply(200, {"ok": True, **memory_payload()})
        if route == "/api/open":
            name = Path(str(body.get("file") or "")).name
            target = (J.RESEARCH_DIR / name).resolve()
            if name.endswith(".html") and target.parent == J.RESEARCH_DIR.resolve() and target.is_file():
                J._open_file(target)
                return self.reply(200, {"ok": True})
            return self.reply(200, {"ok": False, "error": "That report isn't there any more."})
        if route == "/api/ping":
            return self.reply(200, {"ok": True, "app": "jarvis"})
        self.reply(404, {"error": "not found"})


def memory_payload():
    facts = sorted(J.MEM.facts, key=lambda f: f.get("updated", 0), reverse=True)
    return {"learn": bool(J.LEARN), "facts": [{"id": f["id"], "text": f["text"]} for f in facts]}


def browsers_payload():
    try:
        import browsers
        found = browsers.installed()
        auto = browsers.pick("auto")
        return {"list": [{"id": b["id"], "label": b["label"], "profiles": b["profiles"]} for b in found],
                "auto": auto["id"] if auto else ""}
    except Exception:
        return {"list": [], "auto": ""}


ELEVEN_DEFAULTS = [   # ElevenLabs' built-in voices (used if the list can't be fetched)
    ("JBFqnCBsd6RMkjVDRZzb", "George", "British", "Male"), ("onwK4e9ZLuTAKqWW03F9", "Daniel", "British", "Male"),
    ("nPczCjzI2devNBz1zQrb", "Brian", "American", "Male"), ("pNInz6obpgDQGcFmaJgB", "Adam", "American", "Male"),
    ("Xb7hH8MSUJpSbSDYk0k2", "Alice", "British", "Female"), ("pFZP5JQG7iQjIQuC4Bku", "Lily", "British", "Female"),
    ("XrExE9yKIg1WjnnlVkGX", "Matilda", "American", "Female"), ("EXAVITQu4vr4xnSDxMaL", "Sarah", "American", "Female"),
]
_eleven_cache = {"at": 0.0, "list": None}


def eleven_voices():
    """ElevenLabs voices for Settings, only when a key is saved."""
    if not J or not J.eleven_key():
        return []
    if _eleven_cache["list"] is not None and time.time() - _eleven_cache["at"] < 3600:
        return _eleven_cache["list"]
    found = []
    try:
        import urllib.request
        req = urllib.request.Request("https://api.elevenlabs.io/v1/voices", headers={"xi-api-key": J.eleven_key()})
        with urllib.request.urlopen(req, timeout=3) as r:
            data = json.loads(r.read().decode())
        for v in data.get("voices", [])[:40]:
            labels = v.get("labels") or {}
            found.append({"short": "eleven:" + v["voice_id"], "name": v.get("name", "Voice"),
                          "accent": "ElevenLabs " + (labels.get("accent") or "").title(),
                          "gender": (labels.get("gender") or "").title()})
    except Exception:
        found = []
    if not found:
        found = [{"short": "eleven:" + i, "name": n, "accent": "ElevenLabs " + a, "gender": g}
                 for i, n, a, g in ELEVEN_DEFAULTS]
    _eleven_cache.update(at=time.time(), list=found)
    return found


def settings_payload():
    return {
        "browsers": browsers_payload(),
        "settings": J.current_settings(),
        "personalities": [{"id": k, "label": p["label"], "about": p["about"]} for k, p in J.PERSONALITIES.items()],
        "voices": eleven_voices() + VOICES, "hotkeys": HOTKEYS, "config": config_summary(),
    }


# ---------------------------------------------------------------- start-up

def already_running():
    """If Jarvis is already open, just bring up another window for it."""
    try:
        info = json.loads(RUNTIME.read_text(encoding="utf-8"))
        import urllib.request
        req = urllib.request.Request(f"http://127.0.0.1:{info['port']}/api/ping", data=b"{}", method="POST",
                                     headers={"Content-Type": "application/json", "X-Jarvis-Token": info["token"]})
        with urllib.request.urlopen(req, timeout=2) as r:
            if json.loads(r.read().decode()).get("app") == "jarvis":
                open_window(f"http://127.0.0.1:{info['port']}/?t={info['token']}")
                return True
    except Exception:
        pass
    return False


_mutex = None


def first_instance():
    """True if no other Jarvis is running or starting (Windows named mutex)."""
    global _mutex
    if sys.platform != "win32":
        return True
    try:
        import ctypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateMutexW.restype = ctypes.c_void_p
        _mutex = k32.CreateMutexW(None, False, "Local\\JarvisAssistantHUD")
        return ctypes.get_last_error() != 183          # ERROR_ALREADY_EXISTS
    except Exception:
        return True


def run_core():
    try:
        J.main(gui=True)
    except Exception as e:
        J.log("error", str(e))
        bridge.event("fatal", str(e))


def watchdog(url):
    """Quit when the window is closed; fall back to the normal browser if no window ever appears."""
    tried_browser = False
    while True:
        time.sleep(1)
        with bridge.lock:
            n, had, last = len(bridge.clients), bridge.had_client, bridge.last_client
        window_open = WINDOW_PROC is not None and WINDOW_PROC.poll() is None
        # Only quit when the window was really closed. If the window is still open but its link dropped
        # (Windows asleep, window frozen), stay running: the window reconnects by itself.
        if had and n == 0 and not window_open and time.time() - last > 8:
            os._exit(0)
        if not had and not tried_browser and time.time() - STARTED > 25:
            tried_browser = True
            webbrowser.open(url)
        if not had and time.time() - STARTED > 240:
            os._exit(0)


def main():
    global J, bridge
    if not NO_WINDOW:
        if already_running():
            return
        if not first_instance():        # another Jarvis is still starting: wait for it, then show its window
            for _ in range(20):
                time.sleep(1.5)
                if already_running():
                    break
            return
    try:
        import jarvis
    except Exception as e:
        popup(f"Jarvis couldn't start:\n\n{e}\n\nTry running install.bat again.")
        sys.exit(1)
    J = jarvis
    bridge = Bridge()
    J.ui = bridge
    J.MEM.on_change = lambda: bridge.send("memory", **memory_payload())

    server = None
    for port in range(BASE_PORT, BASE_PORT + 20):
        try:
            server = Server(("127.0.0.1", port), Handler)
            break
        except OSError:
            continue
    if server is None:
        popup("Jarvis couldn't open its window (no free port). Restart your laptop and try again.")
        sys.exit(1)
    url = f"http://127.0.0.1:{port}/?t={TOKEN}"
    try:
        RUNTIME.write_text(json.dumps({"port": port, "token": TOKEN, "pid": os.getpid()}), encoding="utf-8")
    except Exception:
        pass
    if NO_WINDOW:
        print(f"JARVIS_URL {url}", flush=True)

    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Jarvis.Assistant")
        except Exception:
            pass

    threading.Thread(target=server.serve_forever, daemon=True).start()
    threading.Thread(target=run_core, daemon=True).start()
    threading.Thread(target=telemetry, daemon=True).start()
    threading.Thread(target=fetch_voices, daemon=True).start()
    open_window(url)
    if NO_WINDOW:
        while True:
            time.sleep(3600)
    watchdog(url)


J = None
bridge = None

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
