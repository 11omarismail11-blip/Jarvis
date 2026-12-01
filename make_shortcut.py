"""Makes the Jarvis icon and puts a Jarvis shortcut on the desktop and Start menu
(or in Startup with --startup)."""

import math
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ICON = HERE / "jarvis.ico"
HOLO = (111, 230, 255)


def draw_icon(size=256):
    from PIL import Image, ImageDraw, ImageFilter

    S = size * 4                                   # draw big, shrink for smooth edges
    c = S / 2

    def ring(d, r, width, start=0, end=360, alpha=255):
        d.arc((c - r, c - r, c + r, c + r), start, end, fill=HOLO + (alpha,), width=int(width))

    art = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(art)
    R = S * 0.44
    for i in range(48):                            # tick ring
        a = i / 48 * math.tau
        inner = R - S * (0.045 if i % 4 == 0 else 0.022)
        d.line((c + math.cos(a) * R, c + math.sin(a) * R, c + math.cos(a) * inner, c + math.sin(a) * inner),
               fill=HOLO + (230 if i % 4 == 0 else 120,), width=int(S * 0.008))
    for start, length in ((200, 110), (340, 70), (70, 100)):
        ring(d, S * 0.36, S * 0.03, start, start + length)
    ring(d, S * 0.36, S * 0.006, alpha=90)
    for i in range(24):                            # segmented band
        ring(d, S * 0.27, S * 0.04, i * 15 + 2, i * 15 + 11, alpha=235 if i % 3 else 90)
    ring(d, S * 0.17, S * 0.014)
    d.ellipse((c - S * 0.085, c - S * 0.085, c + S * 0.085, c + S * 0.085), fill=(217, 247, 255, 255))

    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(img).ellipse((S * 0.02, S * 0.02, S * 0.98, S * 0.98), fill=(3, 7, 12, 255))
    img.alpha_composite(art.filter(ImageFilter.GaussianBlur(S * 0.02)))
    img.alpha_composite(art)
    return img.resize((size, size), Image.LANCZOS)


def make_icon():
    img = draw_icon()
    img.save(ICON, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    img.resize((64, 64)).save(HERE / "ui" / "icon.png")


def make_shortcut(startup=False, start_menu=False):
    pythonw = HERE / ".venv" / "Scripts" / "pythonw.exe"
    if startup:
        folder = Path(os.environ["APPDATA"]) / r"Microsoft\Windows\Start Menu\Programs\Startup"
    elif start_menu:
        folder = Path(os.environ["APPDATA"]) / r"Microsoft\Windows\Start Menu\Programs"
    else:
        folder = None  # resolved by PowerShell so OneDrive desktops work
    ps = (
        "$d = if ($env:J_FOLDER) { $env:J_FOLDER } else { [Environment]::GetFolderPath('Desktop') }; "
        "$s = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d 'Jarvis.lnk')); "
        "$s.TargetPath = $env:J_TARGET; $s.Arguments = [char]34 + $env:J_APP + [char]34; "
        "$s.WorkingDirectory = $env:J_DIR; $s.IconLocation = $env:J_ICON; "
        "$s.Description = 'Jarvis voice assistant'; $s.Save(); Write-Output $d"
    )
    env = dict(os.environ, J_TARGET=str(pythonw), J_APP=str(HERE / "app.py"), J_DIR=str(HERE),
               J_ICON=str(ICON), J_FOLDER=str(folder) if folder else "")
    out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], env=env, capture_output=True, text=True)
    if out.returncode == 0:
        where = ("Startup (Jarvis will open when you log in)" if startup
                 else "the Start menu" if start_menu else "your desktop")
        print(f"Jarvis shortcut added to {where}.")
    else:
        print("Couldn't create the shortcut:", out.stderr.strip())


if __name__ == "__main__":
    try:
        make_icon()
    except Exception as e:
        print("Icon skipped:", e)
    if "--icon-only" in sys.argv:
        sys.exit(0)
    if "--startup" in sys.argv:
        make_shortcut(startup=True)
    else:
        make_shortcut()            # desktop
        make_shortcut(start_menu=True)
