"""Opens links in the browser and account you choose (not whatever Windows defaults to).

Finds the browsers installed on this laptop and the accounts (profiles) inside
each one, so Settings can offer "Chrome, school account" and every link Jarvis
opens goes there.
"""

import configparser
import json
import os
import re
import subprocess
import sys
import webbrowser
from pathlib import Path

LOCAL = Path(os.environ.get("LOCALAPPDATA", ""))
ROAMING = Path(os.environ.get("APPDATA", ""))
PF = [Path(p) for p in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"),
                        os.environ.get("LOCALAPPDATA")) if p]

# id: label, where the program can be, where its accounts live, how accounts are chosen
KNOWN = {
    "chrome": ("Google Chrome", [r"Google\Chrome\Application\chrome.exe"], LOCAL / r"Google\Chrome\User Data", "chromium"),
    "brave": ("Brave", [r"BraveSoftware\Brave-Browser\Application\brave.exe"],
              LOCAL / r"BraveSoftware\Brave-Browser\User Data", "chromium"),
    "firefox": ("Firefox", [r"Mozilla Firefox\firefox.exe"], ROAMING / r"Mozilla\Firefox", "firefox"),
    "opera_gx": ("Opera GX", [r"Programs\Opera GX\opera.exe", r"Programs\Opera GX\launcher.exe"], None, "plain"),
    "opera": ("Opera", [r"Programs\Opera\opera.exe", r"Programs\Opera\launcher.exe"], None, "plain"),
    "vivaldi": ("Vivaldi", [r"Vivaldi\Application\vivaldi.exe"], LOCAL / r"Vivaldi\User Data", "chromium"),
    "arc": ("Arc", [r"Microsoft\WindowsApps\Arc.exe"], None, "plain"),
    "edge": ("Microsoft Edge", [r"Microsoft\Edge\Application\msedge.exe"], LOCAL / r"Microsoft\Edge\User Data", "chromium"),
}
# Windows' name for the default browser -> our id
PROGIDS = {"chromehtml": "chrome", "bravehtml": "brave", "firefoxurl": "firefox", "operagxstable": "opera_gx",
           "operastable": "opera", "vivaldihtm": "vivaldi", "msedgehtm": "edge", "arc": "arc"}
PREFER = ["chrome", "brave", "firefox", "opera_gx", "opera", "vivaldi", "arc", "edge"]


def _exe(paths):
    for rel in paths:
        for root in PF:
            p = root / rel
            if p.is_file():
                return str(p)
    return None


def _chromium_profiles(data_dir):
    out = []
    try:
        state = json.loads((Path(data_dir) / "Local State").read_text(encoding="utf-8"))
        cache = state.get("profile", {}).get("info_cache", {})
        for folder, info in cache.items():
            name = (info.get("name") or folder).strip()
            email = (info.get("user_name") or "").strip()
            out.append({"id": folder, "name": name, "email": email})
    except Exception:
        pass
    out.sort(key=lambda p: (p["id"] != "Default", p["id"]))
    return out


def _firefox_profiles(data_dir):
    out = []
    try:
        ini = configparser.ConfigParser()
        ini.read(Path(data_dir) / "profiles.ini", encoding="utf-8")
        for sec in ini.sections():
            if sec.startswith("Profile") and ini.has_option(sec, "Name"):
                name = ini.get(sec, "Name")
                out.append({"id": name, "name": name, "email": ""})
    except Exception:
        pass
    return out


def installed():
    """[{id, label, exe, kind, profiles:[{id,name,email}]}] for browsers on this laptop."""
    found = []
    if sys.platform != "win32":
        return found
    for bid, (label, paths, data, kind) in KNOWN.items():
        exe = _exe(paths)
        if not exe:
            continue
        profiles = []
        if kind == "chromium" and data:
            profiles = _chromium_profiles(data)
        elif kind == "firefox" and data:
            profiles = _firefox_profiles(data)
        found.append({"id": bid, "label": label, "exe": exe, "kind": kind, "profiles": profiles})
    found.sort(key=lambda b: PREFER.index(b["id"]))
    return found


def windows_default():
    if sys.platform != "win32":
        return None
    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                             r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice")
        progid = winreg.QueryValueEx(key, "ProgId")[0].lower()
        for k, v in PROGIDS.items():
            if progid.startswith(k):
                return v
    except Exception:
        pass
    return None


def pick(choice):
    """The browser to use for a setting of 'auto' or a browser id. Auto = Windows' default, unless that's Edge."""
    all_ = installed()
    by_id = {b["id"]: b for b in all_}
    if choice in by_id:
        return by_id[choice]
    default = windows_default()
    if default in by_id and default != "edge":
        return by_id[default]
    for b in all_:
        if b["id"] != "edge":
            return b
    return by_id.get("edge")


def match_profile(browser, wanted):
    """Find an account by folder, name or email ('school', 'me@gmail.com', 'Profile 2')."""
    if not browser or not wanted:
        return None
    w = wanted.strip().lower()
    w = re.sub(r"\b(my|the|account|profile)\b", "", w).strip() or w
    for p in browser["profiles"]:
        if w in (p["id"].lower(), p["name"].lower(), p["email"].lower()):
            return p
    for p in browser["profiles"]:
        hay = f"{p['name']} {p['email']}".lower()
        if w and (w in hay or (p["email"] and w in p["email"].split("@")[-1].lower())):
            return p
    return None


def open_url(url, choice="auto", profile="", account=""):
    """Open a link in the chosen browser + account. Returns a short note about where it went."""
    b = pick(choice)
    if not b:
        webbrowser.open(url)
        return ""
    prof = match_profile(b, account) if account else None
    if not prof and profile:
        prof = next((p for p in b["profiles"] if p["id"] == profile), None)
    args = [b["exe"]]
    if prof and b["kind"] == "chromium":
        args.append(f"--profile-directory={prof['id']}")
    elif prof and b["kind"] == "firefox":
        args += ["-P", prof["id"]]
    args.append(url)
    try:
        subprocess.Popen(args, close_fds=True)
    except Exception:
        webbrowser.open(url)
        return ""
    return prof["name"] if prof else ""
