"""Telegram output (order 14 V5): one album with the annotated chart of each timeframe (highest first), then the model's
Marathi report with the status in the first line, HTML <pre> for tables, split cleanly at 4096 characters.
Information only: no buttons. Sending stays OFF until the owner's APPROVED (setting `amw_vision_telegram`)."""
from __future__ import annotations

import html
import json

LIMIT = 4096
API = "https://api.telegram.org/bot{token}/{method}"


def _is_table(line: str) -> bool:
    s = line.strip()
    return s.startswith("|") or (len(s) > 2 and set(s) <= set("|-: "))


def report_html(status: str, report_mr: str) -> str:
    """Escape the model's text; runs of table lines go into <pre>. The text itself is not changed."""
    out = [f"<b>{html.escape(status)}</b>"]
    block: list[str] = []
    for line in report_mr.replace("\r\n", "\n").split("\n"):
        if _is_table(line):
            block.append(html.escape(line))
            continue
        if block:
            out.append("<pre>" + "\n".join(block) + "</pre>")
            block = []
        out.append(html.escape(line))
    if block:
        out.append("<pre>" + "\n".join(block) + "</pre>")
    return "\n".join(out)


def split(text: str, limit: int = LIMIT) -> list[str]:
    """Split at line ends; a <pre> block cut in two is closed and reopened, so every part is valid HTML."""
    parts: list[str] = []
    cur = ""
    in_pre = False
    for line in text.split("\n"):
        opens, closes = line.count("<pre>"), line.count("</pre>")
        piece = line
        while len(piece) > limit - 20:                           # a single over-long line: hard cut
            head, piece = piece[:limit - 20], piece[limit - 20:]
            if cur:
                parts.append(cur + ("</pre>" if in_pre else ""))
                cur = "<pre>" if in_pre else ""
            parts.append(cur + head + ("</pre>" if in_pre else ""))
            cur = "<pre>" if in_pre else ""
        add = (("\n" if cur and cur != "<pre>" else "") + piece)
        if len(cur) + len(add) + (6 if in_pre or opens > closes else 0) > limit:
            parts.append(cur + ("</pre>" if in_pre else ""))
            cur = ("<pre>" if in_pre else "") + piece
        else:
            cur += add
        in_pre = in_pre if opens == closes else opens > closes
    if cur.strip() and cur != "<pre>":
        parts.append(cur + ("</pre>" if in_pre else ""))
    return parts


def send(http, token: str, chat_id: str, charts: list[tuple[str, bytes]], status: str, report_mr: str) -> list[dict]:
    """Album then report. `http` is the caller's httpx-like client (post(url, data=, files=)). Returns the API replies."""
    replies = []
    media = [{"type": "photo", "media": f"attach://c{i}"} for i in range(len(charts))]
    files = {f"c{i}": (f"{tf}.png", png, "image/png") for i, (tf, png) in enumerate(charts)}
    if len(charts) == 1:
        r = http.post(API.format(token=token, method="sendPhoto"), data={"chat_id": chat_id},
                      files={"photo": files["c0"]})
    else:
        r = http.post(API.format(token=token, method="sendMediaGroup"),
                      data={"chat_id": chat_id, "media": json.dumps(media)}, files=files)
    replies.append(r.json())
    for part in split(report_html(status, report_mr)):
        r = http.post(API.format(token=token, method="sendMessage"),
                      data={"chat_id": chat_id, "text": part, "parse_mode": "HTML", "disable_web_page_preview": "true"})
        replies.append(r.json())
    return replies


def note(http, token: str, chat_id: str, text: str) -> dict:
    """The one-line note when the vision read could not be made."""
    r = http.post(API.format(token=token, method="sendMessage"), data={"chat_id": chat_id, "text": text[:LIMIT]})
    return r.json()
