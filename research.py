"""Deep research: plan several searches, run them, and write up a report.

Jarvis breaks a question into focused searches, runs each one on the live web
(Groq's browser search), then writes a short spoken answer plus a full report
that opens on your laptop and is saved in the research folder.
"""

import datetime
import html
import json
import re
import time
from pathlib import Path

from learning import parse_json

PLAN_PROMPT = """Today is {today}. You are planning web research to answer this request thoroughly:

"{question}"

{about}Break it into {n} focused web searches that together cover it: the core facts, the latest developments,
numbers and comparisons, different viewpoints or options, and practical details. Each search must be a complete,
specific question that makes sense on its own. Also give the report a short title (max 8 words).

Reply with JSON only: {{"title": "...", "searches": ["...", "..."]}}"""

WRITE_PROMPT = """Today is {today}. Write up research for this request:

"{question}"

{about}Here are the findings from {k} separate live web searches (current information; trust it over your own memory):

{findings}

Write two things, using exactly these markers:

===SPOKEN===
A 3 to 5 sentence spoken answer for a voice assistant: lead with the direct answer or recommendation, then the
most important supporting points. Plain sentences, no lists, no URLs, no markdown.

===REPORT===
A thorough, well-organised report in markdown: a one-paragraph summary at the top, then sections with ## headings,
bullet points with concrete facts, figures and dates, a "Bottom line" section with a clear conclusion or
recommendation, and finally a "Sources" section naming the publications or sites the findings came from.
Only use facts from the findings. Where findings disagree or are uncertain, say so."""


def _today():
    return datetime.datetime.now().strftime("%A %d %B %Y")


def _urls(resp):
    """Best effort: pull source links out of a search response, whatever shape it has."""
    found = []
    try:
        msg = resp.choices[0].message
        data = msg.model_dump() if hasattr(msg, "model_dump") else msg.__dict__
    except Exception:
        return found

    def walk(x):
        if isinstance(x, dict):
            url = x.get("url")
            if isinstance(url, str) and url.startswith("http"):
                found.append((str(x.get("title") or "").strip(), url))
            for v in x.values():
                walk(v)
        elif isinstance(x, (list, tuple)):
            for v in x:
                walk(v)

    walk(data)
    seen, out = set(), []
    for title, url in found:
        if url not in seen:
            seen.add(url)
            out.append((title or url, url))
    return out[:6]


def search_detailed(chat, models, query):
    """One live search, asking for detail rather than a soundbite."""
    msgs = [
        {"role": "system", "content": (
            f"Today is {_today()}. Search the web and report what you find in 5 to 8 plain sentences: key facts, "
            "numbers, dates and named sources (\"according to Reuters...\"). Prefer the most recent information. "
            "No markdown, no URLs, no citation markers.")},
        {"role": "user", "content": query},
    ]
    resp = chat(pool=list(models), messages=msgs, tools=[{"type": "browser_search"}], tool_choice="required",
                reasoning_effort="low", temperature=1, max_completion_tokens=2048)
    text = re.sub(r"(?is)<think>.*?</think>", "", resp.choices[0].message.content or "")
    text = re.sub(r"【[^】]*】", "", text)
    text = re.sub(r"\[\d+(?:[,\s]\d+)*\]", "", text).strip()
    return text, _urls(resp)


def deep_research(question, chat, plan_models, search_models, write_models, progress=print, about="", n=4):
    """Returns (spoken_answer, title, report_markdown, sources). Raises if nothing could be found."""
    about_txt = f"About the person asking (use it to tailor the research): {about}\n\n" if about else ""
    progress("Planning the research...")
    plan = {}
    try:
        resp = chat(pool=list(plan_models), messages=[{"role": "user", "content": PLAN_PROMPT.format(
            today=_today(), question=question, about=about_txt, n=n)}],
            temperature=0.3, max_tokens=700, response_format={"type": "json_object"})
        plan = parse_json(resp.choices[0].message.content) or {}
    except Exception as e:
        progress(f"Planning hiccup ({str(e)[:80]}); searching the question directly.")
    searches = [s.strip() for s in plan.get("searches", []) if isinstance(s, str) and s.strip()][:n] or [question]
    title = re.sub(r"\s+", " ", str(plan.get("title") or question)).strip()[:80]

    findings, sources = [], []
    for i, q in enumerate(searches, 1):
        progress(f"Searching {i} of {len(searches)}: {q}")
        try:
            text, urls = search_detailed(chat, search_models, q)
            if text:
                findings.append((q, text))
                sources.extend(u for u in urls if u[1] not in {s[1] for s in sources})
        except Exception as e:
            progress(f"Search {i} failed ({str(e)[:80]}); carrying on.")
    if not findings:
        raise RuntimeError("None of the searches came back, so I couldn't research that.")

    progress("Writing it up...")
    block = "\n\n".join(f"SEARCH {i}: {q}\n{t}" for i, (q, t) in enumerate(findings, 1))
    resp = chat(pool=list(write_models), messages=[{"role": "user", "content": WRITE_PROMPT.format(
        today=_today(), question=question, about=about_txt, k=len(findings), findings=block[:14000])}],
        temperature=0.4, max_tokens=3500)
    raw = re.sub(r"(?is)<think>.*?</think>", "", resp.choices[0].message.content or "").strip()
    spoken, report = raw, raw
    m = re.search(r"===\s*SPOKEN\s*===(.*?)===\s*REPORT\s*===(.*)", raw, re.S | re.I)
    if m:
        spoken, report = m.group(1).strip(), m.group(2).strip()
    else:
        spoken = " ".join(re.split(r"(?<=[.!?])\s+", re.sub(r"[#*_`>-]", "", raw))[:4])
    spoken = re.sub(r"[*_#`]", "", spoken).strip()
    return spoken, title, report, sources


# ---------------------------------------------------------------- the report page

def _inline(s):
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", s)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r'<a href="\2">\1</a>', s)
    return s


def markdown_to_html(md):
    out, para, lists = [], [], []

    def flush_para():
        if para:
            out.append("<p>" + _inline(" ".join(para)) + "</p>")
            para.clear()

    def close_lists(depth=0):
        while len(lists) > depth:
            out.append(f"</{lists.pop()}>")

    for line in html.escape(md).splitlines():
        s = line.rstrip()
        m_h = re.match(r"^(#{1,4})\s+(.*)", s)
        m_li = re.match(r"^(\s*)([-*•]|\d+[.)])\s+(.*)", s)
        if not s.strip():
            flush_para()
            close_lists()
        elif m_h:
            flush_para()
            close_lists()
            level = 2 if len(m_h.group(1)) <= 2 else min(4, len(m_h.group(1)))
            out.append(f"<h{level}>{_inline(m_h.group(2))}</h{level}>")
        elif m_li:
            flush_para()
            depth = 1 + len(m_li.group(1).replace("\t", "  ")) // 2
            tag = "ol" if m_li.group(2)[0].isdigit() else "ul"
            if len(lists) > depth:
                close_lists(depth)
            while len(lists) < depth:
                out.append(f"<{tag}>")
                lists.append(tag)
            out.append(f"<li>{_inline(m_li.group(3))}</li>")
        elif re.match(r"^-{3,}$", s.strip()):
            flush_para()
            close_lists()
            out.append("<hr>")
        else:
            close_lists()
            para.append(s.strip())
    flush_para()
    close_lists()
    return "\n".join(out)


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
:root {{ --void:#03070c; --deep:#07121c; --line:#123041; --holo:#6fe6ff; --ice:#d9f7ff; --dim:#8db3c2; }}
* {{ box-sizing: border-box; }}
body {{ margin: 0; background: var(--void); color: var(--ice); font: 17px/1.6 "Segoe UI", system-ui, sans-serif; }}
main {{ max-width: 760px; margin: 0 auto; padding: 48px 24px 80px; }}
.kicker {{ color: var(--holo); font: 13px/1 Consolas, monospace; letter-spacing: .12em; }}
h1 {{ font-size: 34px; line-height: 1.15; margin: 10px 0 6px; font-weight: 600; }}
.ask {{ color: var(--dim); margin: 0 0 28px; padding-bottom: 20px; border-bottom: 1px solid var(--line); }}
h2 {{ color: var(--holo); font-size: 21px; margin: 34px 0 8px; font-weight: 600; }}
h3, h4, h5 {{ font-size: 18px; margin: 24px 0 6px; }}
p, li {{ color: #c7e9f3; }}
ul, ol {{ padding-left: 22px; }}
li {{ margin: 4px 0; }}
strong {{ color: var(--ice); }}
a {{ color: var(--holo); }}
code {{ background: var(--deep); padding: 1px 5px; border-radius: 3px; }}
hr {{ border: 0; border-top: 1px solid var(--line); margin: 28px 0; }}
.links {{ margin-top: 36px; padding-top: 18px; border-top: 1px solid var(--line); font-size: 15px; }}
.links a {{ display: block; margin: 4px 0; overflow-wrap: anywhere; }}
footer {{ margin-top: 40px; color: var(--dim); font-size: 14px; }}
</style></head>
<body><main>
<div class="kicker">JARVIS RESEARCH</div>
<h1>{title}</h1>
<p class="ask">You asked: {question}<br>{when}</p>
{body}
{links}
<footer>Researched live on the web. Check anything important before you rely on it.</footer>
</main></body></html>"""


def save_report(folder, question, title, report_md, sources):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^\w\- ]+", "", title).strip()[:60] or "Research"
    path = folder / f"{time.strftime('%Y-%m-%d %H%M')} {safe}.html"
    n = 2
    while path.exists():
        path = folder / f"{time.strftime('%Y-%m-%d %H%M')} {safe} ({n}).html"
        n += 1
    links = ""
    if sources:
        links = '<div class="links"><h2>Links</h2>' + "".join(
            f'<a href="{html.escape(u, quote=True)}">{html.escape(t)}</a>' for t, u in sources) + "</div>"
    path.write_text(PAGE.format(
        title=html.escape(title), question=html.escape(question),
        when=datetime.datetime.now().strftime("%d %B %Y, %I:%M %p").lstrip("0"),
        body=markdown_to_html(report_md), links=links), encoding="utf-8")
    return path
