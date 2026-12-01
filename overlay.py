"""Draws Jarvis's pointers over the screen: glowing boxes with numbered labels, click-through, then fades out.
Run as: pythonw overlay.py spec.json   (spec: {"monitor": {left, top, right, bottom}, "items": [...], "seconds": 7})"""

import ctypes
import json
import os
import sys
import time

try:
    ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
except Exception:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass

import tkinter as tk

KEY = "#010203"          # this colour becomes see-through
AMBER = "#ffb454"
CYAN = "#6fe6ff"
INK = "#03070c"


def main(path):
    with open(path, encoding="utf-8") as f:
        spec = json.load(f)
    try:
        os.remove(path)
    except Exception:
        pass
    mon = spec["monitor"]
    left, top = mon["left"], mon["top"]
    width, height = mon["right"] - left, mon["bottom"] - top
    items = spec.get("items", [])[:8]
    seconds = float(spec.get("seconds", 7))

    root = tk.Tk()
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    root.configure(bg=KEY)
    root.attributes("-transparentcolor", KEY)
    root.geometry(f"{width}x{height}+{left}+{top}")
    root.attributes("-alpha", 0.0)
    cv = tk.Canvas(root, width=width, height=height, bg=KEY, highlightthickness=0)
    cv.pack()

    root.update_idletasks()
    try:  # click-through, never takes focus, not in Alt+Tab
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        ex = ctypes.windll.user32.GetWindowLongW(hwnd, -20)
        ctypes.windll.user32.SetWindowLongW(hwnd, -20, ex | 0x80000 | 0x20 | 0x80 | 0x08000000)
    except Exception:
        pass

    font = ("Segoe UI Semibold", 15)
    small = ("Segoe UI Semibold", 13)
    for i, it in enumerate(items):
        l, t, r, b = it["box"]
        l, t, r, b = l - left, t - top, r - left, b - top
        pad = 6
        l, t, r, b = l - pad, t - pad, r + pad, b + pad
        color = AMBER if i == 0 else CYAN
        for w, shade in ((10, "#3a2a10" if i == 0 else "#0e3440"), (6, "#7a5320" if i == 0 else "#1f6b80"), (3, color)):
            cv.create_rectangle(l, t, r, b, outline=shade, width=w)
        n = it.get("n")
        label = it.get("label") or ""
        if n is not None:
            cx, cy = l, t
            cv.create_oval(cx - 16, cy - 16, cx + 16, cy + 16, fill=color, outline=INK, width=2)
            cv.create_text(cx, cy, text=str(n), fill=INK, font=small)
        if label:
            ty = t - 34 if t > 50 else b + 12
            tx = max(10, min(l, width - 12 - 9 * len(label)))
            tid = cv.create_text(tx + 12, ty + 13, text=label, fill=INK, font=font, anchor="w")
            x1, y1, x2, y2 = cv.bbox(tid)
            bg = cv.create_rectangle(x1 - 10, y1 - 5, x2 + 10, y2 + 5, fill=color, outline=color)
            cv.tag_raise(tid, bg)

    start = time.time()

    def tick():
        el = time.time() - start
        if el < 0.25:
            a = el / 0.25
        elif el > seconds - 0.6:
            a = max(0.0, (seconds - el) / 0.6)
        else:
            a = 1.0
        root.attributes("-alpha", 0.95 * a)
        if el >= seconds:
            root.destroy()
            return
        root.after(30, tick)

    tick()
    root.mainloop()


if __name__ == "__main__":
    if len(sys.argv) > 1:
        main(sys.argv[1])
