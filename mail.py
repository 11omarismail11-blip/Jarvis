"""Gmail access for Jarvis over IMAP (reading) and SMTP (sending), using a Google App Password."""

import email
import html
import imaplib
import re
import smtplib
from email.header import decode_header, make_header
from email.message import EmailMessage
from email.utils import formatdate, make_msgid, parseaddr, parsedate_to_datetime

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _dec(value):
    if not value:
        return ""
    try:
        return str(make_header(decode_header(value))).strip()
    except Exception:
        return str(value).strip()


def _html_to_text(s):
    s = re.sub(r"(?is)<(script|style|head)[^>]*>.*?</\1>", " ", s)
    s = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>", "\n", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t\r\f\v]+", " ", s)
    return re.sub(r"\n\s*\n+", "\n\n", s).strip()


def _body(msg):
    plain = rich = None
    for part in msg.walk():
        if part.get_content_maintype() == "multipart" or part.get_filename():
            continue
        try:
            payload = part.get_payload(decode=True)
            if payload is None:
                continue
            text = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
        except Exception:
            continue
        ctype = part.get_content_type()
        if ctype == "text/plain" and plain is None:
            plain = text
        elif ctype == "text/html" and rich is None:
            rich = text
    if plain and plain.strip():
        return re.sub(r"\n{3,}", "\n\n", plain).strip()
    return _html_to_text(rich) if rich else ""


def _when(raw_date):
    try:
        return parsedate_to_datetime(raw_date).strftime("%a %d %b, %I:%M %p")
    except Exception:
        return raw_date or ""


class Mail:
    def __init__(self, address, app_password):
        self.address = (address or "").strip()
        self.password = (app_password or "").replace(" ", "").strip()
        self.cache = {}  # id -> parsed email

    @property
    def ready(self):
        return bool(self.address and self.password)

    def _imap(self):
        m = imaplib.IMAP4_SSL("imap.gmail.com", timeout=20)
        m.login(self.address, self.password)
        return m

    def test(self):
        m = self._imap()
        m.logout()

    def _parse(self, uid, raw, flags=b""):
        msg = email.message_from_bytes(raw)
        sender = _dec(msg.get("From"))
        info = {
            "id": uid,
            "from": sender,
            "reply_to": parseaddr(msg.get("Reply-To") or msg.get("From") or "")[1],
            "subject": _dec(msg.get("Subject")) or "(no subject)",
            "date": _when(msg.get("Date")),
            "unread": b"\\Seen" not in flags,
            "message_id": (msg.get("Message-ID") or "").strip(),
            "references": (msg.get("References") or "").strip(),
            "body": _body(msg),
        }
        self.cache[uid] = info
        return info

    def list(self, count=5, unread_only=False, search=""):
        count = max(1, min(int(count or 5), 10))
        m = self._imap()
        try:
            m.select("INBOX", readonly=True)
            criteria = []
            if unread_only:
                criteria.append("UNSEEN")
            search = (search or "").replace('"', "").strip()
            if search and search.isascii():
                criteria += ["X-GM-RAW", f'"{search}"']
            if not criteria:
                criteria = ["ALL"]
            typ, data = m.uid("SEARCH", None, *criteria)
            uids = (data[0] or b"").split()[-count:][::-1]
            out = []
            for uid in uids:
                typ, parts = m.uid("FETCH", uid, "(FLAGS BODY.PEEK[])")
                for item in parts:
                    if isinstance(item, tuple):
                        out.append(self._parse(uid.decode(), item[1], item[0]))
                        break
            return out
        finally:
            try:
                m.logout()
            except Exception:
                pass

    def unread_count(self):
        m = self._imap()
        try:
            m.select("INBOX", readonly=True)
            typ, data = m.uid("SEARCH", None, "UNSEEN")
            return len((data[0] or b"").split())
        finally:
            try:
                m.logout()
            except Exception:
                pass

    def get(self, uid):
        uid = str(uid).strip()
        if uid in self.cache:
            return self.cache[uid]
        m = self._imap()
        try:
            m.select("INBOX", readonly=True)
            typ, parts = m.uid("FETCH", uid, "(FLAGS BODY.PEEK[])")
            for item in parts or []:
                if isinstance(item, tuple):
                    return self._parse(uid, item[1], item[0])
        finally:
            try:
                m.logout()
            except Exception:
                pass
        return None

    def send(self, to, subject, body, in_reply_to="", references="", attachments=None):
        to = to.strip()
        if not EMAIL_RE.match(to):
            raise ValueError(f"'{to}' isn't a valid email address")
        msg = EmailMessage()
        msg["From"] = self.address
        msg["To"] = to
        msg["Subject"] = subject.replace("\n", " ").strip()
        msg["Date"] = formatdate(localtime=True)
        msg["Message-ID"] = make_msgid()
        if in_reply_to:
            msg["In-Reply-To"] = in_reply_to
            msg["References"] = f"{references} {in_reply_to}".strip()
        msg.set_content(body)
        for path in attachments or []:
            import mimetypes
            from pathlib import Path as _P
            p = _P(path)
            if not p.is_file():
                continue
            ctype = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
            maintype, subtype = ctype.split("/", 1)
            msg.add_attachment(p.read_bytes(), maintype=maintype, subtype=subtype, filename=p.name)
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as s:
            s.login(self.address, self.password)
            s.send_message(msg)
