"""Windows desktop control for Jarvis: windows, mouse and keys, the clipboard selection, notifications,
files, slow-laptop checks and Live Captions. Everything here is plain ctypes / standard library, so it needs
no extra installs. On anything other than Windows the functions do nothing useful but never crash."""

import ctypes
import datetime
import difflib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

WIN = sys.platform == "win32"
HOME = Path.home()

if WIN:
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    dwmapi = ctypes.windll.dwmapi
    kernel32 = ctypes.windll.kernel32
    try:  # work in real pixels on high-DPI screens, so clicks and drawings land where they should
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            pass

    class RECT(ctypes.Structure):
        _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long), ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", RECT), ("rcWork", RECT), ("dwFlags", wintypes.DWORD)]

    class WINDOWPLACEMENT(ctypes.Structure):
        _fields_ = [("length", wintypes.UINT), ("flags", wintypes.UINT), ("showCmd", wintypes.UINT),
                    ("ptMinPosition", wintypes.POINT), ("ptMaxPosition", wintypes.POINT), ("rcNormalPosition", RECT)]

    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    MONITORENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(RECT), wintypes.LPARAM)

SW_MAXIMIZE, SW_MINIMIZE, SW_RESTORE = 3, 6, 9


# ---------------------------------------------------------------- windows

def _exe_of(pid):
    try:
        import psutil
        return psutil.Process(pid).name().lower()
    except Exception:
        return ""


def list_windows():
    """Visible top-level windows, front to back: [{hwnd, title, pid, exe}]."""
    if not WIN:
        return []
    out = []

    def cb(hwnd, _):
        try:
            if not user32.IsWindowVisible(hwnd) or user32.GetWindow(hwnd, 4):   # skip hidden and owned windows
                return True
            n = user32.GetWindowTextLengthW(hwnd)
            if not n:
                return True
            cloaked = ctypes.c_int(0)
            dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), 4)
            if cloaked.value:
                return True
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            title = buf.value
            if title in ("Program Manager", "Windows Input Experience", "Settings") and _exe_of(pid.value) in (
                    "explorer.exe", "textinputhost.exe", "applicationframehost.exe"):
                return True
            out.append({"hwnd": hwnd, "title": title, "pid": pid.value, "exe": _exe_of(pid.value)})
        except Exception:
            pass
        return True

    user32.EnumWindows(WNDENUMPROC(cb), 0)
    return out


def _is_jarvis(w):
    return w["title"].strip() == "Jarvis" and w["exe"] in ("msedge.exe", "chrome.exe", "brave.exe", "vivaldi.exe")


ALIASES = {"chrome": "chrome", "google chrome": "chrome", "edge": "msedge", "word": "winword", "excel": "excel",
           "powerpoint": "powerpnt", "file explorer": "explorer", "explorer": "explorer", "files": "explorer",
           "teams": "ms-teams", "vs code": "code", "vscode": "code", "minecraft": "javaw", "opera": "opera",
           "opera gx": "opera", "notepad": "notepad", "spotify": "spotify", "discord": "discord",
           "whatsapp": "whatsapp", "steam": "steamwebhelper", "settings": "systemsettings"}


def find_window(name):
    """Best window for a spoken name ('chrome', 'my word document', 'whatsapp'). None if nothing fits."""
    name = re.sub(r"\b(my|the|window|app|document|tab)\b", " ", (name or "").lower())
    name = re.sub(r"\s+", " ", name).strip()
    if not name:
        return None
    exe_want = ALIASES.get(name, name.replace(" ", ""))
    best, score = None, 0.0
    for i, w in enumerate(list_windows()):
        if _is_jarvis(w):
            continue
        stem = w["exe"][:-4] if w["exe"].endswith(".exe") else w["exe"]
        title = w["title"].lower()
        s = 0.0
        if stem == exe_want or stem.startswith(exe_want):
            s = 3.0
        elif exe_want in stem and len(exe_want) >= 4:
            s = 2.5
        elif name in title:
            s = 2.2
        else:
            s = max(difflib.SequenceMatcher(None, exe_want, stem).ratio(),
                    max((difflib.SequenceMatcher(None, name, part).ratio() for part in re.split(r"[-|—–]", title)), default=0))
            s = s * 2 if s >= 0.75 else 0
        s -= i * 0.01            # front-most wins ties
        if s > score:
            best, score = w, s
    return best if score > 1.0 else None


def foreground():
    if not WIN:
        return None
    hwnd = user32.GetForegroundWindow()
    for w in list_windows():
        if w["hwnd"] == hwnd:
            return w
    return None


def monitors():
    """[{left, top, right, bottom, work: (l,t,r,b), primary}] for every screen."""
    if not WIN:
        return []
    out = []

    def cb(hmon, hdc, lprc, _):
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        user32.GetMonitorInfoW(hmon, ctypes.byref(mi))
        r, w = mi.rcMonitor, mi.rcWork
        out.append({"left": r.left, "top": r.top, "right": r.right, "bottom": r.bottom,
                    "work": (w.left, w.top, w.right, w.bottom), "primary": bool(mi.dwFlags & 1)})
        return True

    user32.EnumDisplayMonitors(None, None, MONITORENUMPROC(cb), 0)
    return out


def monitor_of(hwnd):
    r = window_rect(hwnd)
    if not r:
        return None
    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    mons = monitors()
    for m in mons:
        if m["left"] <= cx < m["right"] and m["top"] <= cy < m["bottom"]:
            return m
    return mons[0] if mons else None


def window_rect(hwnd):
    if not WIN:
        return None
    r = RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(r)):
        return None
    return (r.left, r.top, r.right, r.bottom)


def _borders(hwnd):
    """Windows 10/11 windows have invisible resize borders; work out how big they are so snaps line up."""
    outer = window_rect(hwnd)
    vis = RECT()
    if not outer or dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(vis), ctypes.sizeof(vis)) != 0:
        return (0, 0, 0, 0)
    return (vis.left - outer[0], vis.top - outer[1], outer[2] - vis.right, outer[3] - vis.bottom)


def snapshot(hwnd):
    """Where a window is now, so it can be put back (undo)."""
    if not WIN:
        return None
    wp = WINDOWPLACEMENT()
    wp.length = ctypes.sizeof(WINDOWPLACEMENT)
    user32.GetWindowPlacement(hwnd, ctypes.byref(wp))
    return {"hwnd": hwnd, "show": wp.showCmd, "rect": window_rect(hwnd)}


def restore_snapshot(snap):
    if not WIN or not snap or not user32.IsWindow(snap["hwnd"]):
        return False
    hwnd = snap["hwnd"]
    user32.ShowWindow(hwnd, SW_RESTORE)
    if snap["rect"]:
        l, t, r, b = snap["rect"]
        user32.SetWindowPos(hwnd, 0, l, t, r - l, b - t, 0x0004 | 0x0010)
    if snap["show"] == SW_MAXIMIZE:
        user32.ShowWindow(hwnd, SW_MAXIMIZE)
    elif snap["show"] in (2, SW_MINIMIZE):
        user32.ShowWindow(hwnd, SW_MINIMIZE)
    return True


def focus_window(hwnd):
    if not WIN:
        return False
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    user32.keybd_event(0x12, 0, 0, 0)          # tap Alt: Windows only lets the active app change focus
    user32.keybd_event(0x12, 0, 2, 0)
    user32.SetForegroundWindow(hwnd)
    return True


def place(hwnd, where, mon=None):
    """Snap a window: left, right, top, bottom, top-left..., center, maximize, minimize, restore."""
    if not WIN:
        return False
    if where == "minimize":
        user32.ShowWindow(hwnd, SW_MINIMIZE)
        return True
    mon = mon or monitor_of(hwnd)
    if not mon:
        return False
    if where == "maximize":
        user32.ShowWindow(hwnd, SW_RESTORE)
        _move_into(hwnd, mon, "center")
        user32.ShowWindow(hwnd, SW_MAXIMIZE)
        return True
    user32.ShowWindow(hwnd, SW_RESTORE)
    _move_into(hwnd, mon, where)
    return True


def _move_into(hwnd, mon, where):
    l, t, r, b = mon["work"]
    w, h = r - l, b - t
    boxes = {
        "left": (l, t, w // 2, h), "right": (l + w // 2, t, w - w // 2, h),
        "top": (l, t, w, h // 2), "bottom": (l, t + h // 2, w, h - h // 2),
        "top-left": (l, t, w // 2, h // 2), "top-right": (l + w // 2, t, w - w // 2, h // 2),
        "bottom-left": (l, t + h // 2, w // 2, h - h // 2), "bottom-right": (l + w // 2, t + h // 2, w - w // 2, h - h // 2),
        "left-third": (l, t, w // 3, h), "middle-third": (l + w // 3, t, w // 3, h), "right-third": (l + 2 * w // 3, t, w - 2 * w // 3, h),
    }
    if where == "center":
        cur = window_rect(hwnd) or (0, 0, w * 2 // 3, h * 2 // 3)
        cw, ch = min(cur[2] - cur[0], w), min(cur[3] - cur[1], h)
        box = (l + (w - cw) // 2, t + (h - ch) // 2, cw, ch)
    else:
        box = boxes.get(where, boxes["left"])
    bl, bt, br, bb = _borders(hwnd)
    x, y, cw, ch = box
    user32.SetWindowPos(hwnd, 0, x - bl, y - bt, cw + bl + br, ch + bt + bb, 0x0004 | 0x0010)


def move_to_screen(hwnd, which="other"):
    """Move a window to the other / main / next screen, keeping its size and whether it was maximised."""
    mons = monitors()
    if len(mons) < 2:
        return False, "You've only got one screen connected."
    cur = monitor_of(hwnd)
    if which == "main":
        target = next((m for m in mons if m["primary"]), mons[0])
    else:
        idx = next((i for i, m in enumerate(mons) if m == cur), 0)
        target = mons[(idx + 1) % len(mons)]
    if target == cur:
        return True, "It's already on that screen."
    snap = snapshot(hwnd)
    was_max = snap and snap["show"] == SW_MAXIMIZE
    user32.ShowWindow(hwnd, SW_RESTORE)
    _move_into(hwnd, target, "center")
    if was_max:
        user32.ShowWindow(hwnd, SW_MAXIMIZE)
    return True, ""


# ---------------------------------------------------------------- mouse and keys

def click(x, y, button="left", double=False):
    if not WIN:
        return False
    user32.SetCursorPos(int(x), int(y))
    time.sleep(0.05)
    down, up = (0x0002, 0x0004) if button == "left" else (0x0008, 0x0010)
    for _ in range(2 if double else 1):
        user32.mouse_event(down, 0, 0, 0, 0)
        time.sleep(0.03)
        user32.mouse_event(up, 0, 0, 0, 0)
        time.sleep(0.08)
    return True


def scroll(direction="down", amount=5):
    if not WIN:
        return False
    delta = -120 if direction == "down" else 120
    for _ in range(max(1, min(int(amount), 30))):
        user32.mouse_event(0x0800, 0, 0, delta, 0)
        time.sleep(0.01)
    return True


def cursor_pos():
    if not WIN:
        return (0, 0)
    p = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(p))
    return (p.x, p.y)


def wait_keys_up(timeout=3.0):
    """Wait until Ctrl, Alt, Shift and Win are all let go, so typed text doesn't turn into shortcuts."""
    if not WIN:
        return
    t0 = time.time()
    while time.time() - t0 < timeout:
        if not any(user32.GetAsyncKeyState(vk) & 0x8000 for vk in (0x10, 0x11, 0x12, 0x5B, 0x5C)):
            return
        time.sleep(0.03)


def paste_text(text, keyboard, clip_get, clip_set):
    """Type text into whatever has focus, fast and with any characters: via the clipboard, which is then put back."""
    old = None
    try:
        old = clip_get()
    except Exception:
        pass
    wait_keys_up()
    clip_set(text)
    time.sleep(0.05)
    keyboard.send("ctrl+v")
    time.sleep(0.35)
    if old is not None:
        threading.Timer(0.6, lambda: _safe(clip_set, old)).start()
    return True


def grab_selection(keyboard, clip_get, clip_set):
    """Copy whatever text is highlighted in the active app, without losing what was on the clipboard."""
    try:
        old = clip_get()
    except Exception:
        old = ""
    marker = f"\u2063jarvis{time.time()}"
    wait_keys_up()
    try:
        clip_set(marker)
        keyboard.send("ctrl+c")
        got = ""
        for _ in range(20):
            time.sleep(0.04)
            got = clip_get()
            if got != marker:
                break
        if got == marker:
            got = ""
    finally:
        _safe(clip_set, old)
    return got or ""


def _safe(fn, *a):
    try:
        fn(*a)
    except Exception:
        pass


# ---------------------------------------------------------------- notifications ("what did I miss?")

def _app_from_handler(primary):
    p = primary or ""
    if "!" in p:
        p = p.split("!")[0]
    p = p.split("_")[0]
    p = p.split(".")[-1] if "." in p else p
    p = re.sub(r"(Desktop|Beta|App)$", "", p) or p
    p = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", p)
    known = {"whats app": "WhatsApp", "ms teams": "Teams", "msteams": "Teams", "teams": "Teams", "discord": "Discord", "outlook": "Outlook",
             "chrome": "Chrome", "msedge": "Edge", "spotify": "Spotify", "instagram": "Instagram", "telegram": "Telegram"}
    return known.get(p.lower().strip(), p.strip() or "An app")


def notifications(since_ts=None, limit=60):
    """Recent Windows notifications [{app, title, body, when}], newest first, read from Windows' own list."""
    if not WIN:
        return []
    src = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Notifications" / "wpndatabase.db"
    if not src.exists():
        return []
    tmp = Path(tempfile.mkdtemp(prefix="jarvis-notes-"))
    try:
        for suffix in ("", "-wal", "-shm"):
            f = Path(str(src) + suffix)
            if f.exists():
                try:
                    shutil.copy2(f, tmp / ("n.db" + suffix))
                except Exception:
                    pass
        con = sqlite3.connect(str(tmp / "n.db"))
        rows = con.execute(
            "SELECT n.Payload, n.ArrivalTime, h.PrimaryId FROM Notification n "
            "LEFT JOIN NotificationHandler h ON n.HandlerId = h.RecordId "
            "WHERE n.Type = 'toast' ORDER BY n.ArrivalTime DESC LIMIT ?", (limit,)).fetchall()
        con.close()
    except Exception:
        return []
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    out = []
    for payload, arrival, handler in rows:
        try:
            when = (int(arrival) - 116444736000000000) / 1e7          # Windows FILETIME -> Unix time
        except Exception:
            continue
        if since_ts and when < since_ts:
            continue
        xml = payload.decode("utf-8", "ignore") if isinstance(payload, (bytes, bytearray)) else str(payload or "")
        texts = [re.sub(r"<[^>]+>", "", t).strip() for t in re.findall(r"<text[^>]*>(.*?)</text>", xml, re.S)]
        texts = [_unescape(t) for t in texts if t]
        if not texts:
            continue
        out.append({"app": _app_from_handler(handler), "title": texts[0], "body": " ".join(texts[1:])[:200], "when": when})
    return out


def _unescape(s):
    return (s.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
             .replace("&quot;", '"').replace("&apos;", "'").replace("&#39;", "'"))


# ---------------------------------------------------------------- files

SKIP_DIRS = {"node_modules", ".venv", "venv", "__pycache__", ".git", "AppData", "$RECYCLE.BIN", ".cache", "site-packages"}
KINDS = {
    "pdf": {".pdf"}, "word": {".docx", ".doc", ".rtf", ".odt"}, "slides": {".pptx", ".ppt", ".key", ".odp"},
    "excel": {".xlsx", ".xls", ".csv", ".ods"}, "image": {".png", ".jpg", ".jpeg", ".heic", ".webp", ".gif", ".bmp"},
    "video": {".mp4", ".mov", ".mkv", ".avi", ".webm"}, "audio": {".mp3", ".wav", ".m4a", ".flac", ".ogg"},
    "zip": {".zip", ".rar", ".7z"}, "text": {".txt", ".md"},
}
KIND_WORDS = {"pdf": "pdf", "essay": "word", "word": "word", "doc": "word", "document": "word", "report": "word",
              "presentation": "slides", "powerpoint": "slides", "slides": "slides", "slideshow": "slides",
              "spreadsheet": "excel", "excel": "excel", "sheet": "excel", "photo": "image", "picture": "image",
              "image": "image", "screenshot": "image", "pic": "image", "video": "video", "recording": "video",
              "song": "audio", "audio": "audio", "zip": "zip", "notes": "text"}
STOP = {"my", "the", "a", "an", "file", "files", "open", "find", "show", "me", "that", "this", "i", "from", "on",
        "in", "of", "for", "called", "named", "last", "latest", "recent", "newest", "downloaded", "saved", "made", "folder"}


def search_roots():
    roots = [HOME / "Desktop", HOME / "Documents", HOME / "Downloads", HOME / "Pictures", HOME / "Videos", HOME / "Music"]
    od = os.environ.get("OneDrive")
    if od:
        roots += [Path(od) / "Desktop", Path(od) / "Documents", Path(od)]
    seen, out = set(), []
    for r in roots:
        try:
            rr = r.resolve()
        except Exception:
            continue
        if rr.exists() and rr not in seen:
            seen.add(rr)
            out.append(rr)
    return out


_index = {"at": 0.0, "files": [], "lock": threading.Lock()}


def file_index(max_files=60000, max_age=600):
    with _index["lock"]:
        if _index["files"] and time.time() - _index["at"] < max_age:
            return _index["files"]
        files = []
        for root in search_roots():
            for dirpath, dirnames, filenames in os.walk(root):
                depth = len(Path(dirpath).relative_to(root).parts)
                dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".") and depth < 7]
                for f in filenames:
                    if f.startswith(("~$", ".")) or f.lower() == "desktop.ini":
                        continue
                    p = os.path.join(dirpath, f)
                    try:
                        st = os.stat(p)
                    except OSError:
                        continue
                    files.append((p, st.st_mtime, st.st_size))
                    if len(files) >= max_files:
                        break
                if len(files) >= max_files:
                    break
        uniq = {}
        for p, m, s in files:
            uniq.setdefault(os.path.normcase(os.path.realpath(p)), (p, m, s))
        _index.update(at=time.time(), files=list(uniq.values()))
        return _index["files"]


def _time_window(q, now=None):
    now = now or datetime.datetime.now()
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if "today" in q:
        return day.timestamp(), None
    if "yesterday" in q:
        return (day - datetime.timedelta(days=1)).timestamp(), day.timestamp()
    if "this week" in q:
        return (day - datetime.timedelta(days=day.weekday())).timestamp(), None
    if "last week" in q:
        start = day - datetime.timedelta(days=day.weekday() + 7)
        return start.timestamp(), (start + datetime.timedelta(days=7)).timestamp()
    return None, None


def find_files(query, limit=5):
    """Best matching files for a spoken description. [(path, mtime)]"""
    q = (query or "").lower()
    kind = next((KIND_WORDS[w] for w in re.findall(r"[a-z]+", q) if w in KIND_WORDS), None)
    exts = KINDS.get(kind, set())
    lo, hi = _time_window(q)
    words = [w for w in re.findall(r"[a-z0-9]+", q) if w not in STOP and w not in KIND_WORDS
             and w not in ("today", "yesterday", "week", "this")]
    newest = bool(re.search(r"\b(last|latest|recent|newest|just)\b", q))
    now = time.time()
    scored = []
    for p, mtime, size in file_index():
        name = os.path.basename(p)
        stem, ext = os.path.splitext(name.lower())
        if exts and ext not in exts:
            continue
        if lo and mtime < lo or hi and mtime >= hi:
            continue
        parts = re.findall(r"[a-z0-9]+", stem)
        s = 0.0
        for w in words:
            if w in parts:
                s += 2.0
            elif any(x.startswith(w) or w.startswith(x) for x in parts if len(x) >= 3):
                s += 1.3
            elif any(difflib.SequenceMatcher(None, w, x).ratio() > 0.8 for x in parts):
                s += 1.0
            elif w in p.lower():
                s += 0.5
        if words and s == 0:
            continue
        age_days = max(0.0, (now - mtime) / 86400)
        s += (1.5 if newest else 0.6) / (1 + age_days / 7)
        scored.append((s, mtime, p))
    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return [(p, m) for _, m, p in scored[:limit]]


TIDY = {"Images": KINDS["image"], "Documents": KINDS["pdf"] | KINDS["word"] | KINDS["slides"] | KINDS["excel"] | KINDS["text"],
        "Videos": KINDS["video"], "Audio": KINDS["audio"], "Archives": KINDS["zip"],
        "Installers": {".exe", ".msi", ".msix", ".appx", ".appinstaller"}, "Code": {".py", ".js", ".html", ".css", ".json", ".bat", ".ps1"}}
PARTIAL = {".crdownload", ".part", ".tmp", ".download", ".opdownload", ".partial"}


def tidy_plan(folder=None):
    folder = Path(folder or HOME / "Downloads")
    moves = []
    if not folder.exists():
        return folder, moves
    now = time.time()
    for f in folder.iterdir():
        if not f.is_file() or f.suffix.lower() in PARTIAL or f.name.lower() == "desktop.ini":
            continue
        try:
            if now - f.stat().st_mtime < 120:       # still downloading or just arrived
                continue
        except OSError:
            continue
        dest = next((k for k, exts in TIDY.items() if f.suffix.lower() in exts), "Other")
        moves.append((f, folder / dest / f.name))
    return folder, moves


def apply_moves(moves):
    done = []
    for src, dst in moves:
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            final, n = dst, 2
            while final.exists():
                final = dst.with_name(f"{dst.stem} ({n}){dst.suffix}")
                n += 1
            shutil.move(str(src), str(final))
            done.append((src, final))
        except Exception:
            pass
    return done


def undo_moves(done):
    back = 0
    for src, dst in reversed(done):
        try:
            if dst.exists() and not src.exists():
                shutil.move(str(dst), str(src))
                back += 1
        except Exception:
            pass
    return back


# ---------------------------------------------------------------- "why is my laptop slow?"

def heavy_processes(top=4):
    import psutil
    procs = list(psutil.process_iter(["name"]))
    for p in procs:
        try:
            p.cpu_percent(None)
        except Exception:
            pass
    time.sleep(0.7)
    cpu, mem = {}, {}
    cores = psutil.cpu_count() or 1
    for p in procs:
        try:
            name = (p.info["name"] or "").lower()
            if not name or name in ("system idle process", "idle", "system", "registry", "memory compression"):
                continue
            cpu[name] = cpu.get(name, 0) + p.cpu_percent(None) / cores
            mem[name] = mem.get(name, 0) + p.memory_info().rss
        except Exception:
            continue
    vm = psutil.virtual_memory()
    return {
        "cpu_total": psutil.cpu_percent(None), "mem_total": vm.percent,
        "cpu": sorted(cpu.items(), key=lambda x: -x[1])[:top],
        "mem": sorted(mem.items(), key=lambda x: -x[1])[:top],
    }


# ---------------------------------------------------------------- Live Captions (built into Windows 11)

def captions(on=True):
    if not WIN:
        return False, "Live captions need Windows 11."
    exe = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "LiveCaptions.exe"
    if on:
        if not exe.exists():
            return False, "This version of Windows doesn't have Live Captions. It needs Windows 11 22H2 or newer."
        subprocess.Popen([str(exe)])
        return True, ("Live captions are on. To translate, click the gear on the captions bar and pick a language.")
    import psutil
    n = 0
    for p in psutil.process_iter(["name"]):
        if (p.info["name"] or "").lower() == "livecaptions.exe":
            try:
                p.terminate()
                n += 1
            except Exception:
                pass
    return True, "Live captions are off." if n else "Live captions weren't on."


# ---------------------------------------------------------------- on-screen drawing

def draw(items, mon, seconds=7, python=None):
    """Show boxes/labels over the screen (click-through) via overlay.py. items: [{box:[l,t,r,b], label, n}]."""
    if not WIN or not items:
        return False
    spec = {"monitor": mon, "items": items, "seconds": seconds}
    f = Path(tempfile.gettempdir()) / f"jarvis_overlay_{os.getpid()}_{int(time.time() * 1000)}.json"
    f.write_text(json.dumps(spec), encoding="utf-8")
    exe = python or sys.executable
    if exe.lower().endswith("python.exe"):
        alt = exe[:-10] + "pythonw.exe"
        if os.path.exists(alt):
            exe = alt
    try:
        subprocess.Popen([exe, str(Path(__file__).with_name("overlay.py")), str(f)],
                         creationflags=0x08000000 if WIN else 0)
        return True
    except Exception:
        return False


# ---------------------------------------------------------------- teach by showing (record and replay)

VK_LBUTTON, VK_RBUTTON = 0x01, 0x02


class Recorder:
    """Records mouse clicks (with position) and keys, with timing, until stopped."""

    def __init__(self, keyboard, ignore_keys=()):
        self.keyboard = keyboard
        self.ignore = {k.lower() for k in ignore_keys}
        self.events = []
        self.running = False
        self.t0 = 0.0
        self.app = ""
        self._hook = None

    def start(self):
        self.events, self.running, self.t0 = [], True, time.time()
        fg = foreground()
        self.app = fg["exe"] if fg else ""
        if self.keyboard is not None:
            self._hook = self.keyboard.hook(self._on_key)
        threading.Thread(target=self._mouse_loop, daemon=True).start()

    def _on_key(self, e):
        if not self.running:
            return
        name = (e.name or "").lower()
        if name in self.ignore or name == "f8":
            return
        self.events.append({"t": round(time.time() - self.t0, 3), "k": name, "d": e.event_type == "down"})

    def _mouse_loop(self):
        if not WIN:
            return
        state = {VK_LBUTTON: False, VK_RBUTTON: False}
        while self.running:
            for vk in state:
                down = bool(user32.GetAsyncKeyState(vk) & 0x8000)
                if down != state[vk]:
                    state[vk] = down
                    x, y = cursor_pos()
                    self.events.append({"t": round(time.time() - self.t0, 3), "m": "left" if vk == VK_LBUTTON else "right",
                                        "d": down, "x": x, "y": y})
            if user32.GetAsyncKeyState(0x77) & 0x8000:      # F8 stops recording
                self.running = False
            time.sleep(0.012)

    def stop(self, trim_last=1.5):
        self.running = False
        if self._hook is not None:
            try:
                self.keyboard.unhook(self._hook)
            except Exception:
                pass
        end = time.time() - self.t0
        ev = [e for e in self.events if e["t"] < end - trim_last] if trim_last else list(self.events)
        return {"app": self.app, "events": ev, "length": round(end, 1)}


def replay(macro, keyboard, speed=1.0):
    if not WIN:
        return False
    app = macro.get("app")
    if app:
        w = next((w for w in list_windows() if w["exe"] == app), None)
        if w:
            focus_window(w["hwnd"])
            time.sleep(0.4)
    last = 0.0
    for e in macro.get("events", []):
        time.sleep(min(1.5, max(0.0, (e["t"] - last) / speed)))
        last = e["t"]
        if "m" in e:
            user32.SetCursorPos(int(e["x"]), int(e["y"]))
            flag = {("left", True): 0x2, ("left", False): 0x4, ("right", True): 0x8, ("right", False): 0x10}[(e["m"], e["d"])]
            user32.mouse_event(flag, 0, 0, 0, 0)
        elif "k" in e and keyboard is not None:
            try:
                (keyboard.press if e["d"] else keyboard.release)(e["k"])
            except Exception:
                pass
    for k in ("ctrl", "alt", "shift", "windows"):       # never leave a key stuck down
        try:
            keyboard.release(k)
        except Exception:
            pass
    return True
