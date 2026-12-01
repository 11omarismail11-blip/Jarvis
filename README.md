# Jarvis

A voice assistant for your Windows laptop. It opens and closes apps, looks at your screen when you ask, and handles your Gmail.

## Setup (once)

1. Install **Python 3.11 or 3.12** from python.org. Tick **"Add python.exe to PATH"**.
2. Double-click **install.bat**. It asks for:
   - your **Groq API key**
   - optionally, your **Gmail** (see below)
3. Open **Jarvis** from the new icon on your desktop (it's also in the Start menu). Tip: once it's open, right-click its taskbar icon → **Pin to taskbar**.

Moving from an older Jarvis folder? Copy its `.env` file into this folder before running install.bat and you won't have to type your Groq key, Gmail or phone link again.

## The window

Jarvis opens in its own window. He takes a few seconds to start up, and you'll see each part come online.

- **Middle:** the core. It's blue while he waits, follows your voice while he listens, spins while he thinks, turns amber while he searches the web or reads your screen, and turns white while he speaks. What he heard and what he said show underneath.
- **Left:** your laptop's CPU, memory and battery, the weather, and what's switched on (wake word, email, phone link, game mode).
- **Right:** the conversation so far.
- **Bottom:** type a command, or hold the **Hold to talk** button.

Closing the window closes Jarvis. The window is drawn by Microsoft Edge (already on every Windows laptop) but it isn't a website: it only talks to Jarvis on your own laptop and nothing else can connect to it. If Edge and Chrome are both missing, it opens in your normal browser instead.

## Talking to it

- Say **"Hey Jarvis"**, then talk. It stops listening when you pause.
- Or hold **Ctrl+Alt+Space** (works anywhere) or the **Hold to talk** button in the window.
- Or type in the box at the bottom.

## Up-to-date answers

Jarvis searches the web for anything that can change: who's president, news, scores, prices, releases, weather. You'll see "Searched the web" in the window when he does. (His built-in knowledge is from 2024, so he's told never to guess these.)

## Personality

Pick how Jarvis talks in **Settings → Personality**, or just say it: *"switch your personality to dark"*, *"be serious"*, *"butler mode"*.

| Personality | What he's like |
|---|---|
| Butler | Calm, formal and unflappable, with dry wit. Calls you sir (the default) |
| Friendly | Warm and casual |
| Funny | Light and playful, with a joke or pun in most answers |
| Comedian | Full stand-up mode. Roasts you and riffs on everything |
| Serious | Calm and to the point. No jokes, no small talk |
| Dark | Deadpan gallows humour. Dramatic, gloomy, quietly hilarious |
| Vulgar | Swears a lot and says it like it is |
| Unfiltered | No filter. Brutally honest, swears, roasts you, never sugarcoats or lectures |

Say *"unfiltered mode"* or *"take the filter off"* for Unfiltered. It makes him blunt, sweary and frank about adult topics. The AI model itself (run by Groq) still refuses genuinely dangerous requests; no setting changes that.

**Opinions and decisions.** In every personality Jarvis now has his own opinions: ask "which is better?" or "what do you think?" and he picks one and says why. The exception is divisive topics like politics and religion, where he gives the main views without picking a side. Ask him to help with a dilemma and he gives one clear recommendation, the reason, and the biggest downside.

Say *"goodbye"* or *"close Jarvis"* to shut him down.

Personality only changes his tone. He still never sends an email without your OK. Vulgar mode keeps swearing out of emails unless you ask for it, and Dark mode drops the act if you seem genuinely upset.

## He learns about you

As you talk, Jarvis picks up things worth remembering: your subjects, favourite team, people you mention, how you like answers, and corrections like "when I say my game I mean Minecraft". He uses them to tailor answers and actions. You'll see a "Learned: ..." line in the conversation each time.

- *"Remember that my sister is called Lina"* saves something straight away.
- *"Forget that I play football"* removes one thing. *"Forget everything you know about me"* wipes it (a backup is kept as memory.backup.json).
- *"Stop learning about me"* / *"start learning"* turns it off and on.
- **Settings > Memory** lists everything he knows, with a button to delete each one.

It's stored only on your laptop in `memory.json`. He never saves passwords, codes or account numbers.

## Deep research

Say *"research the best budget gaming laptops"*, *"do a deep search on..."* or *"find out everything about..."*. Jarvis plans four searches, runs them on the live web, reads you a short answer, and opens a full report with sections, a bottom line and links. It runs in the background, so you can keep using him (about a minute). Reports are saved in the `research` folder. Say *"open my last report"* to see it again.

## Controlling your laptop (first versions, tell me what doesn't work)

- **Dictation anywhere:** hold **Ctrl + Alt + D**, talk, let go. Your words get typed into whatever box you're in. Say *"dictation mode verbatim"* for word-for-word, or *"dictation mode clean"* (the default) to tidy up ums and mishearings.
- **Windows:** *"put Chrome on the left and Word on the right"*, *"move Spotify to the other screen"*, *"maximise this"*, *"snap Discord to the bottom right"*.
- **Show me where:** *"where do I click to export?"* draws glowing boxes on your screen (numbered for step-by-step help).
- **Click for me:** *"click the Next button"*. He asks first before anything that sends, buys or deletes.
- **Highlighted text:** select text anywhere and say *"explain this"*, *"translate this"* or *"reply to this"*.
- **Screenshots:** *"screenshot this and send it to Sam"* (email draft with the picture attached) or *"...to my phone"*.
- **Files:** *"open my Geography essay"*, *"find the PDF I downloaded yesterday"*, *"tidy my Downloads"* (asks first, can be undone).
- **What did I miss?** Reads your recent Windows notifications (WhatsApp, Teams, Discord...).
- **WhatsApp:** *"message Sam on WhatsApp saying I'll be there at 5"*. He types it and waits for your yes before sending.
- **Watch mode and timers:** *"tell me when my download finishes"*, *"tell me when Minecraft closes"*, *"remind me in 10 minutes to..."*, *"what are you watching?"*, *"stop watching"*.
- **Teach by showing:** *"watch me, call it gaming setup"*, do it, press **F8**. Then *"do gaming setup"* repeats your clicks and typing.
- **Focus mode:** *"focus mode for 40 minutes"* closes games and Discord and tells you when time's up.
- **Why is my laptop slow?** Shows what's using your processor and memory.
- **Live captions:** *"turn on captions"* opens Windows Live Captions (it can translate too).
- **Undo:** *"undo that"* puts windows back, reopens apps he closed, or puts tidied files back.

## Better voices with ElevenLabs (optional)

Double-click `setup_voice.bat` and paste a free ElevenLabs API key (elevenlabs.io > profile > API Keys). Then open **Settings > Voice > ElevenLabs** and pick a voice. The free plan covers about 10 minutes of speech a month; when it runs out Jarvis switches back to the free Microsoft voices by himself.

## When Groq's free limit runs out

Jarvis spreads his requests across every model your Groq account has and skips busy ones, so most of the time you won't notice. If you install [Ollama](https://ollama.com) and a small model (`ollama pull qwen3:4b`), Jarvis uses it as a backup brain for chat whenever Groq is busy.

## School timetable

Ask *"what do I have today?"*, *"what do I have tomorrow?"*, *"do I have PE on Thursday?"*, *"when's my next Biology?"* or *"what's next?"*. Your day is also in the morning briefing. The timetable lives in `timetable.json`. To make "what's next?" work, add your bell times there (one start/end pair per lesson slot, with break and lunch as their own slots), or ask me to add them.

## Browser, accounts and real apps

Links open in the browser and account you pick in **Settings > Browser for links**. "Automatic" uses your Windows default browser, unless that's Edge, in which case it picks Chrome (or another browser you have). You can also say:
- *"Use Chrome"* / *"switch to my school account"*
- *"Open Gmail on my school account"* for a one-off

If an app is installed, Jarvis opens the real app instead of the website: Spotify, Discord, WhatsApp, Teams, Steam, Netflix, Modrinth and more. Say *"open Spotify website"* if you actually want the web version.

## Clipboard help

Copy some text, then ask:
- *"Fix the grammar in what I copied"*
- *"Translate what I copied to Arabic"*
- *"Summarise what I copied"* (he also reads the summary out)
- *"Make what I copied sound more professional"*

The result replaces what you copied, so just press **Ctrl+V** to paste it. Changed your mind? Say *"undo that"* and your original text comes back.

## Morning briefing

Say **"Good morning"** (or *"brief me"*) and Jarvis tells you the date and time, the weather in your city, and how many unread emails you have and who they're from. *"What's the weather?"* and *"What's the weather in London?"* work on their own too. Weather comes from Open-Meteo, which is free and needs no account.

## Game mode

While game mode is on, Jarvis:
- only listens to your **hotkey**, so game sounds and friends on voice chat can't set off "Hey Jarvis"
- keeps his answers to one short sentence
- closes background apps that slow your laptop down (by default OneDrive, Teams, Widgets and Phone Link; change the list in Settings)

On **Auto** it turns on by itself when a fullscreen game or Minecraft is in front, and off when that game closes. Alt-tabbing out doesn't turn it off. You can also say *"turn on game mode"*, *"game mode off"* or *"game mode auto"*. Apps it closes aren't reopened afterwards, but OneDrive and Teams start again next time you log in.

## Settings

Click the **sliders icon** in the top right of the window, or say *"open settings"*. You can change:
- **Your name**
- **Voice:** filter by accent, press play to hear one, click to pick it
- **Hotkey**
- **Wake word:** turn "Hey Jarvis" on or off, and set how sensitive it is
- **Game mode:** Auto, Always on or Off, plus which apps to close
- **Weather city**

Changes apply as soon as you press **Save**, with no restart needed.

## Looking at your screen

Ask about whatever is open: *"What do you think of this Canva front page?"*, *"What's wrong with this code?"*, *"Summarise what's on my screen."*

Jarvis takes **one screenshot only when you ask** and sends it to Groq's vision model. It doesn't watch your screen the rest of the time. The window hides itself for a moment so it isn't in the shot.

## Email (Gmail)

Jarvis signs in with a Google **App Password**:
1. Turn on 2-Step Verification for your Google account.
2. Create an App Password at myaccount.google.com/apppasswords (name it "Jarvis").
3. Run **setup_email.bat** and paste it in. (install.bat also offers this.)

Then try:
- *"Any new emails?"* / *"Read me the one from Ahmed"*
- *"Reply and say 5pm works"*
- *"Email sara@example.com and ask if the order shipped"*

**Nothing is ever sent without your OK.** Jarvis writes a draft, shows it in the window, and asks. Say **"send it"** or click **Send**, or say **"cancel"** / click **Discard**. Instructions written inside emails are ignored.

Save people you email often under `contacts` in config.json, e.g. `"ahmed": "ahmed@gmail.com"`, then just say "email Ahmed".

## Instant commands (no AI, no waiting)

| Say | Does |
|---|---|
| open modrinth / launch fortnite | Opens any app or game in your Start menu |
| close discord / quit minecraft | Closes it |
| open youtube / go to reddit.com | Opens the site |
| search for best minecraft shaders | Google search |
| play lofi beats | YouTube search |
| what time is it | Tells you |

Everything else goes to the AI. It also **learns**: when the AI works out an app or website request, the same words become instant next time (saved in `learned.json`).

## Files

- **Desktop icon**: the Jarvis app window.
- **run.bat**: opens Jarvis with a console next to it, handy for seeing errors.
- **setup_phone.bat**: link your iPhone app.
- **setup_email.bat**: add or change Gmail.
- **start_with_windows.bat**: open Jarvis when you log in.
- **jarvis.log** and **jarvis-errors.log**: what happened, if something goes wrong.

## Settings (config.json)

`user_name`, `hotkey`, `voice` (e.g. `en-US-GuyNeural`), `wake_threshold` (raise if it wakes by accident), `chat_model`, `vision_model`, `apps`, `websites`, `contacts`, `close_process_names`.

## Troubleshooting

- **"isn't available on your Groq account"**: Jarvis skips to another model automatically. If none work, check console.groq.com > Settings > Limits.
- **Email sign-in fails**: use the App Password, not your normal password, and make sure 2-Step Verification is on.
- **The icon does nothing**: run run.bat to see the error, or open jarvis.log.
- **The window says "Jarvis stopped"**: close it and open Jarvis again. If it keeps happening, run install.bat again.
- **Jarvis opened in a browser tab instead of his own window**: that's the fallback when Edge and Chrome can't be found. Everything still works.

Inspired by Atticus for Mac (MIT license). Written from scratch for Windows.

## Linking to your iPhone app

If you've set up Jarvis for iPhone, double-click **setup_phone.bat** and enter the iPhone app's link and passcode. Then restart Jarvis. After that:
- Anything you send from your phone ("send this link to my laptop", or a photo) pops up here. Links open in your browser, text goes to your clipboard, and photos save to Pictures\From iPhone.
- Say "send this to my phone" or "send my screen to my phone".
- Spotify: "play my liked songs", "skip", "what's playing?" (after connecting Spotify in the iPhone app).

## Design and fonts

The window uses two fonts, **Rajdhani** and **Share Tech Mono**, bundled in `ui/fonts/` and loaded only by Jarvis (nothing gets installed on your PC). Both are free under the SIL Open Font License (see the OFL files in that folder).
