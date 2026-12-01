"""Asks for the Groq key and (optionally) Gmail details, tests them, and saves them to .env."""

import sys
from pathlib import Path

ENV = Path(__file__).resolve().parent / ".env"


def read_env():
    values = {}
    if ENV.exists():
        for line in ENV.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                values[k.strip()] = v.strip()
    return values


def write_env(values):
    ENV.write_text("".join(f"{k}={v}\n" for k, v in values.items()), encoding="utf-8")


def setup_groq(values):
    if values.get("GROQ_API_KEY"):
        print("Groq key already saved.")
        return
    while True:
        key = input("\nPaste your Groq API key (from https://console.groq.com/keys): ").strip()
        if not key:
            continue
        try:
            from groq import Groq
            Groq(api_key=key).models.list()
            print("Groq key works.")
        except Exception as e:
            print(f"That key didn't work ({e}).")
            if input("Save it anyway? (y/n): ").strip().lower() != "y":
                continue
        values["GROQ_API_KEY"] = key
        write_env(values)
        return


def setup_email(values):
    print("""
--- Gmail for Jarvis ---
Jarvis signs in with a Google "App Password" (not your normal password).
 1. Turn on 2-Step Verification: https://myaccount.google.com/signinoptions/twosv
 2. Make an App Password:        https://myaccount.google.com/apppasswords
    Name it "Jarvis" and copy the 16-letter code it shows.
Press Enter on the address to skip email for now.
""")
    while True:
        address = input("Gmail address: ").strip()
        if not address:
            print("Skipped. Run setup_email.bat any time to add it.")
            return
        password = input("App Password (16 letters): ").replace(" ", "").strip()
        try:
            from mail import Mail
            Mail(address, password).test()
            print("Signed in. Jarvis can read and send your email now.")
        except Exception as e:
            print(f"Couldn't sign in ({e}). Check the address and App Password.")
            if input("Try again? (y/n): ").strip().lower() == "y":
                continue
            return
        values["GMAIL_ADDRESS"] = address
        values["GMAIL_APP_PASSWORD"] = password
        write_env(values)
        return


def setup_voice(values):
    print("\nHigher-quality voices with ElevenLabs (optional, free plan is about 10 minutes of speech a month).")
    print("1. Sign up free at https://elevenlabs.io")
    print("2. Click your profile (bottom left) > API Keys > Create API Key")
    print("   (turn on 'Text to Speech' and 'Voices: Read' permissions), then copy it.")
    key = input("Paste your ElevenLabs API key (or press Enter to skip): ").strip()
    if not key:
        print("Skipped. Jarvis keeps using the free Microsoft voices.")
        return
    try:
        import urllib.request, urllib.error, json
        req = urllib.request.Request("https://api.elevenlabs.io/v1/user/subscription", headers={"xi-api-key": key})
        with urllib.request.urlopen(req, timeout=10) as r:
            sub = json.loads(r.read().decode())
        left = int(sub.get("character_limit", 0)) - int(sub.get("character_count", 0))
        print(f"Key works. About {left:,} credits left this month.")
    except urllib.error.HTTPError as e:
        if e.code == 401:
            body = e.read().decode("utf-8", "ignore")
            if "missing_permissions" not in body:
                print("ElevenLabs didn't accept that key. Check you copied all of it, then run setup_voice.bat again.")
                return
        print("Saved (couldn't check your credits, that's fine).")
    except Exception:
        print("Saved (couldn't reach ElevenLabs to check it right now).")
    values["ELEVENLABS_API_KEY"] = key
    write_env(values)
    print("Done. Open Jarvis > Settings > Voice > ElevenLabs and pick a voice.")


def setup_phone(values):
    print("""
--- Link laptop Jarvis to your iPhone app ---
This lets you send links, text, photos and screenshots between the two,
and control Spotify from the laptop. You need your Jarvis iPhone app link
(like wondrous-kitten-8bc919.netlify.app) and the passcode you made up for it.
""")
    default = values.get("JARVIS_PHONE_URL", "https://wondrous-kitten-8bc919.netlify.app")
    while True:
        url = input(f"iPhone app link [{default}]: ").strip() or default
        if not url.startswith("http"):
            url = "https://" + url
        url = url.rstrip("/")
        passcode = input("Passcode: ").strip()
        try:
            import json
            import urllib.request
            req = urllib.request.Request(url + "/api/check", data=b"{}", method="POST",
                                         headers={"content-type": "application/json", "x-jarvis-passcode": passcode, "user-agent": "Jarvis-laptop"})
            with urllib.request.urlopen(req, timeout=20) as r:
                ok = json.loads(r.read().decode()).get("ok")
            if not ok:
                raise RuntimeError("unexpected answer")
            print("Linked! Laptop Jarvis can now talk to your iPhone app.")
        except Exception as e:
            print(f"That didn't work ({e}). Check the link and passcode.")
            if input("Try again? (y/n): ").strip().lower() == "y":
                continue
            return
        values["JARVIS_PHONE_URL"] = url
        values["JARVIS_PHONE_PASSCODE"] = passcode
        write_env(values)
        return


def setup_profile():
    import json
    cfg_path = Path(__file__).resolve().parent / "config.json"
    try:
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    except Exception:
        return
    if cfg.get("user_name"):
        return
    name = input("\nWhat should Jarvis call you? ").strip()[:40]
    city = input(f"Which city for the weather? [{cfg.get('city') or 'Dubai'}]: ").strip()
    cfg["user_name"] = name
    if city:
        cfg["city"] = city
    cfg_path.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Saved. You can change these later in Jarvis's Settings.")


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    env = read_env()
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    if what == "all":
        setup_profile()
    if what in ("all", "groq"):
        setup_groq(env)
    if what == "email" or (what == "all" and input("\nSet up Gmail now? (y/n): ").strip().lower() == "y"):
        setup_email(env)
    if what == "phone":
        setup_phone(env)
    if what == "voice":
        setup_voice(env)
