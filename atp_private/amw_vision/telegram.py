"""Telegram output (order 14 V5): one album with the annotated chart of each timeframe (highest first), then the model's
Marathi report with the status in the first line, HTML <pre> for tables, split cleanly at 4096 characters.
Information only. Vision live: send_read / send_check / send_note carry the label, the cost line and the caller's keyboard
(ATP's buttons and callback data) on the last text message; albums cannot carry buttons."""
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


def _v(x) -> str:
    if isinstance(x, float):
        return f"{x:,.2f}"
    if isinstance(x, (list, tuple)):
        return ", ".join(_v(i) for i in x)
    if isinstance(x, dict):
        return "; ".join(f"{k} {_v(v)}" for k, v in x.items() if v not in (None, "", []))
    return "-" if x in (None, "") else str(x)


def head_html(instrument: str, obj: dict, *, track_line: str | None, margins: dict | None = None,
              mismatch: dict | None = None) -> str:
    """Order 15 / 16: line 1 = the decision; line 2 = "Track record (last 20): <w> W / <l> L / <o> open"; then each plan
    (compact line) and its option trade per trade instrument (legs, the model's numbers, broker margin = data, calc mismatch
    lines). The model's values are shown as given. margins: {plan index: text} for the read instrument and
    {"<plan index>:<INSTRUMENT>": text} for a trade instrument."""
    from .draw import decision_line, plan_line
    out = [f"<b>{html.escape(instrument)} | {html.escape(decision_line(obj))}</b>"]
    if track_line is not None:
        out.append(f"Track record (last 20): {html.escape(track_line)}")
    for i, p in enumerate((obj.get("q") or {}).get("plans") or []):
        out.append("")
        if isinstance(p, dict) and p.get("none"):   # order AMW-SCN: a case the method cannot support
            out.append(html.escape(f"{p.get('scenario') or '?'}: none - {p['none']}"))
            continue
        out.append(f"<b>{html.escape(plan_line(p))}</b>")
        trades = [(instrument.upper(), p.get("option") or {}, (margins or {}).get(i))]
        others = p.get("options") if isinstance(p.get("options"), dict) else {}
        trades += [(str(n).upper(), o or {}, (margins or {}).get(f"{i}:{str(n).upper()}")) for n, o in others.items()]
        trades = [t for t in trades if isinstance(t[1], dict) and t[1].get("legs")]   # no chain: no option trade shown
        for name, o, m in trades:
            out += _option_lines(name, o, m, label=len(trades) > 1)
        for line in (mismatch or {}).get(i, []):
            out.append(f"<b>{html.escape(line)}</b>")
    return "\n".join(out)


def _option_lines(name: str, o: dict, margin: str | None, *, label: bool) -> list[str]:
    head = f"{name} {_v(o.get('structure'))}: " if label else f"{_v(o.get('structure'))}: "
    legs = "; ".join(f"{_v(g.get('action'))} {_v(g.get('type'))} {_v(g.get('strike'))} @ {_v(g.get('price'))}"
                     for g in o.get("legs") or [])
    out = [html.escape(head + legs),
           html.escape(" | ".join(f"{k.replace('_', ' ')} {_v(o.get(k))}" for k in
                                  ("lots", "net_per_lot", "net_total", "max_profit", "max_loss", "breakeven", "rr", "n_d2",
                                   "expected_move", "theta_day", "gamma", "sold_distance") if o.get(k) not in (None, "")))]
    for k in ("stop", "chart_invalidation", "expiry_fit"):
        if o.get(k) not in (None, ""):
            out.append(html.escape(f"{k.replace('_', ' ')}: {_v(o.get(k))}"))
    out.append(html.escape(f"Broker margin: {margin if margin else 'not available'}"))
    return out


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


def send(http, token: str, chat_id: str, charts: list[tuple[str, bytes]], status: str, report_mr: str,
         head: str | None = None) -> list[dict]:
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
    body = report_html(status, report_mr)
    for part in split(f"{head}\n\n{body}" if head else body):
        r = http.post(API.format(token=token, method="sendMessage"),
                      data={"chat_id": chat_id, "text": part, "parse_mode": "HTML", "disable_web_page_preview": "true"})
        replies.append(r.json())
    return replies


def note(http, token: str, chat_id: str, text: str) -> dict:
    """The one-line note when the vision read could not be made."""
    r = http.post(API.format(token=token, method="sendMessage"), data={"chat_id": chat_id, "text": text[:LIMIT]})
    return r.json()


# ---- vision live (order: ATP_PRIORITY vision live first) ----
LABEL = "VISION LIVE TEST"
PLAN_WORDS = {"APPROVED": "plan: approved", "NOT_REVIEWED": "plan: not reviewed", "BROKEN": "plan: broken"}


def plan_word(status: str | None) -> str | None:
    if not status:
        return None
    return PLAN_WORDS.get(str(status).upper().replace(" ", "_"), f"plan: {str(status).lower()}")


def cost_text(cost_usd: float, day_total_usd: float, used: dict, caps: dict, review_usd: float | None = None) -> str:
    """'cost $1.84 · today $3.10 · FULL 1/1 REVISE 0/3 CHECK 1/4' (keys full / revise / check, any case). Prompt v2.9 (owner
    11 Dec): with `review_usd` (the read was reviewed) the first part is 'read $1.84 + review $0.62'."""
    def get(d, k):
        d = d or {}
        return d.get(k, d.get(k.upper()))

    def cap(k):
        c = get(caps, k)
        return "-" if c is None else f"{c:g}" if isinstance(c, (int, float)) else str(c)

    counts = " ".join(f"{k.upper()} {int(get(used, k) or 0)}/{cap(k)}" for k in ("full", "revise", "check"))
    if review_usd is not None:
        first = f"read ${float(cost_usd or 0) - float(review_usd):.2f} + review ${float(review_usd):.2f}"
    else:
        first = f"cost ${float(cost_usd or 0):.2f}"
    return f"{first} · today ${float(day_total_usd or 0):.2f} · {counts}"


def broken_text(kind: str, level, close, label: str = LABEL) -> str:
    """The plan-BROKEN note (watcher events b / d); plain text, the caller adds the [Re-read now] button."""
    lv, cl = _price(level), _price(close)
    what = {"invalidation": f"a closed 15m bar at {cl} is beyond the plan invalidation {lv}",
            "deciding": f"a closed 15m bar at {cl} is beyond the deciding level {lv}",
            "gap": f"the session opened at {cl}, beyond the plan level {lv}"}.get(
        str(kind).lower(), f"price {cl} is beyond the plan level {lv}")
    lines = [label] if label else []
    lines += [f"Plan BROKEN: {what}.", "The next FULL read runs after the close. Tap Re-read now for a FULL read now."]
    return "\n".join(lines)


def _price(x) -> str:
    return f"{x:,.2f}" if isinstance(x, (int, float)) and not isinstance(x, bool) else str(x)


def _reply(r) -> dict:
    try:
        j = r.json()
    except Exception:  # noqa: BLE001 - a broken reply is a failed send, never an exception to the caller
        return {"ok": False}
    return j if isinstance(j, dict) else {"ok": False}


def _ids(reply: dict) -> list[int]:
    res = reply.get("result")
    items = res if isinstance(res, list) else [res] if isinstance(res, dict) else []
    return [x["message_id"] for x in items if isinstance(x, dict) and isinstance(x.get("message_id"), int)]


def _album(http, token: str, chat_id: str, charts: list[tuple[str, bytes]], caption: str | None) -> list[dict]:
    if not charts:
        return []
    files = {f"c{i}": (f"{tf}.png", png, "image/png") for i, (tf, png) in enumerate(charts)}
    if len(charts) == 1:
        data = {"chat_id": chat_id, **({"caption": caption} if caption else {})}
        r = http.post(API.format(token=token, method="sendPhoto"), data=data, files={"photo": files["c0"]})
    else:
        media = [{"type": "photo", "media": f"attach://c{i}", **({"caption": caption} if caption and i == 0 else {})}
                 for i in range(len(charts))]
        r = http.post(API.format(token=token, method="sendMediaGroup"),
                      data={"chat_id": chat_id, "media": json.dumps(media)}, files=files)
    return [_reply(r)]


def _texts(http, token: str, chat_id: str, body: str, *, label: str | None, keyboard: dict | None,
           html_mode: bool = True) -> list[dict]:
    """Each part starts with the label; the keyboard goes on the last part only."""
    top = (f"<b>{html.escape(label)}</b>" if html_mode else label) if label else ""
    parts = split(body, LIMIT - len(top) - 1) if html_mode else \
        [body[i:i + LIMIT - len(top) - 1] for i in range(0, max(len(body), 1), LIMIT - len(top) - 1)]
    replies = []
    for n, part in enumerate(parts):
        data = {"chat_id": chat_id, "text": f"{top}\n{part}" if top else part, "disable_web_page_preview": "true"}
        if html_mode:
            data["parse_mode"] = "HTML"
        if keyboard is not None and n == len(parts) - 1:
            data["reply_markup"] = json.dumps(keyboard)
        replies.append(_reply(http.post(API.format(token=token, method="sendMessage"), data=data)))
    return replies


def _result(replies: list[dict]) -> dict:
    return {"ok": bool(replies) and all(r.get("ok") for r in replies),
            "message_ids": [i for r in replies for i in _ids(r)]}


def send_note(http, token: str, chat_id: str, text: str, keyboard: dict | None = None) -> dict:
    """A plain-text note (a failed read, plan BROKEN, voice not set up yet); the keyboard on its last part."""
    return _result(_texts(http, token, chat_id, str(text), label=None, keyboard=keyboard, html_mode=False))


def _failed(http, token, chat_id, res: dict, cost_line: str | None, label: str | None, keyboard) -> dict:
    lines = [label] if label else []
    lines += [res.get("note") or "AMW vision: the read could not be made."] + ([cost_line] if cost_line else [])
    return send_note(http, token, chat_id, "\n".join(lines), keyboard)


def _instrument(res: dict) -> str:
    return str(res.get("instrument") or "NIFTY")


def card_text(obj: dict) -> str:
    """Prompt v1.8: the model's card (card_mr); an answer of an older prompt falls back to its report_mr."""
    return str(obj.get("card_mr") or obj.get("report_mr") or "")


def card_html(card: str) -> str:
    """The card as given: escaped, table runs in <pre> (no status line - the card's first line is the decision)."""
    return report_html("", card).split("\n", 1)[-1] if card else ""


_UNSET = object()
NO_ACTIVE = "No active plan - re-read running"
WHEN_WORDS = {"close_below": "{tf} close below {p}", "close_above": "{tf} close above {p}", "open_below": "open below {p}",
              "open_above": "open above {p}", "now": "now"}


def activation_words(act) -> str | None:
    """A scenario's activation in words: "15m close below 25,056", "open below 25,100", "now"; None when not given."""
    if not isinstance(act, dict) or act.get("when") not in WHEN_WORDS:
        return None
    from .draw import tag_price
    p = act.get("price")
    return WHEN_WORDS[act["when"]].format(tf=act.get("tf") or "15m", p=tag_price(p) if isinstance(p, (int, float)) else "-")


def scenario_short(s: dict) -> str:
    """One compact line of a scenario row (live.plan_levels "scenarios"): "Buy 25,056-25,082 · SL 25,027 · T1 25,200 ·
    T2 25,320"; "none - <reason>" for a scenario the method cannot support."""
    from .draw import tag_price
    if s.get("none"):
        return f"none - {s['none']}"
    word = {"buy": "Buy", "sell": "Sell"}.get(str(s.get("side")), "Area")
    parts = [f"{word} {tag_price(s['low'])}-{tag_price(s['high'])}" if s.get("low") is not None and s.get("high") is not None
             else f"{word} area not given"]
    parts += [f"{k.upper()} {tag_price(s[k])}" for k in ("sl", "t1", "t2") if s.get(k) is not None]
    return " \u00b7 ".join(parts)


def _scenario_head(s: dict, broken: set) -> str:
    if s.get("none"):
        return s["id"]
    if s["id"] in broken:
        return f"{s['id']} (broken)"
    w = activation_words(s.get("activation"))
    return f"{s['id']} (if {w})" if w and w != "now" else f"{s['id']} (now)" if w else f"{s['id']} (no activation given)"


def _plan_for(obj: dict, sid: str | None) -> dict | None:
    """The plan dict of scenario `sid` (the id assignment of live.scenarios_of)."""
    from .live import scenario_plans
    return next((p for x, p, _ in scenario_plans((obj.get("q") or {}).get("plans")) if x == sid), None)


def action_html(obj: dict, active=_UNSET, broken=()) -> str:
    """Owner 1 Jan ("entry, stop loss, target should be clearly visible"): a fixed block above the model's card, values as
    the model gave them: entry area, the area's members line (order AMW-SCN S6), trigger, SL, T1-T3 and the plan void when it
    differs from the SL. Order AMW-SCN S1 / S5: the block is the ACTIVE scenario (`active`: ATP's stored plan["active"];
    not given -> live.plan_levels "active"), then one compact line per other scenario ("B (if 15m close below 25,056): Buy
    ... · SL .. · T1 ..", "C: none - <reason>"; a scenario in `broken` says "(broken)"). `active` None (every scenario
    broken) -> "No active plan - re-read running". Empty when there is no plan or no area."""
    from .draw import _num_of, _plan_of, _side_word, tag_price
    from .live import plan_levels
    lv = plan_levels(obj)
    scen, broken = lv["scenarios"], set(broken or ())
    if active is None:
        return f"<b>{html.escape(NO_ACTIVE)}</b>\n\n"
    sid = lv["active"] if active is _UNSET else active
    explicit = any(isinstance(x, dict) and x.get("scenario") for x in (obj.get("q") or {}).get("plans") or [])
    p = _plan_for(obj, sid) if explicit else _plan_of(obj)   # an older answer keeps its decision.plan_ref plan
    if not explicit:
        scen = []
    a = (p or {}).get("area")
    if not p or not isinstance(a, dict) or _num_of(a.get("low")) is None or _num_of(a.get("high")) is None:
        return ""
    lo, hi = sorted((float(a["low"]), float(a["high"])))
    word = _side_word(p.get("side") or a.get("side")) or "Area"
    tag = f" ({sid})" if len(scen) > 1 and sid else ""
    out = [f"<b>\U0001F3AF Entry{html.escape(tag)}: {html.escape(word)} {tag_price(lo)}\u2013{tag_price(hi)}</b>"]
    members = a.get("members") or a.get("basis")
    if isinstance(members, str) and members.strip():
        out.append(f"Area basis: {html.escape(members.strip())}")
    trig = p.get("trigger")
    if trig not in (None, "", [], {}):
        out.append(f"\u23F1 When: {html.escape(_v(trig))}")
    sl = next((x for x in (_num_of(p.get(k)) for k in ("stop", "sl", "stop_loss")) if x is not None), None)
    void = _num_of(p.get("invalidation"))
    if sl is None:
        sl, void = void, None
    if sl is not None:
        out.append(f"<b>\U0001F6D1 SL: {tag_price(sl)}</b>")
    projs = [x for x in (_num_of(v) for v in p.get("projections") or []) if x is not None][:3]
    if projs:
        out.append("<b>\u2705 " + " \u00b7 ".join(f"T{i + 1} {tag_price(x)}" for i, x in enumerate(projs)) + "</b>")
    if void is not None and (sl is None or tag_price(void) != tag_price(sl)):
        out.append(f"\u274C Plan void: {tag_price(void)}")
    others = [s for s in scen if s["id"] != sid]
    if others:
        out.append("")
        out += [html.escape(f"{_scenario_head(s, broken)}: {scenario_short(s)}") for s in others]
    zl = zones_line(obj)
    if zl:
        out.append(html.escape(zl))
    return "\n".join(out) + "\n\n"


def zones_line(obj: dict, most: int = 4) -> str:
    """Prompt v2.11 (order AMW-SCN addendum): ONE line of the model's zone list, nearest first, as given:
    "Zones: Demand 15m 25,055-25,105 fresh · Supply 1h ... tested". Empty without a list."""
    from .draw import _num_of, tag_price
    parts = []
    for z in [z for z in obj.get("zones") or [] if isinstance(z, dict)][:most]:
        p, d = _num_of(z.get("proximal")), _num_of(z.get("distal"))
        if p is None or d is None:
            continue
        lo, hi = sorted((p, d))
        side = str(z.get("side") or "").capitalize() or "Zone"
        bits = [side, str(z.get("tf") or "").strip(), f"{tag_price(lo)}-{tag_price(hi)}", str(z.get("status") or "").strip()]
        parts.append(" ".join(b for b in bits if b))
    return ("Zones: " + " \u00b7 ".join(parts)) if parts else ""


def switch_html(old_id: str, new_id: str | None, price, why: str | None, levels: dict) -> str:
    """Order AMW-SCN S3 (c): the ONE Telegram card text of an instant switch (code, no AI). "Scenario A broken at 25,210
    (15m close below the SL) -> scenario B active: Buy 25,056-25,082 · When: ... · SL .. · T1 .. · T2 ..", with the area's
    members line; new_id None -> "Scenario A broken at 25,210 -> No active plan - re-read running". `levels` =
    live.plan_levels of the read (its "scenarios")."""
    from .draw import tag_price
    at = tag_price(price) if isinstance(price, (int, float)) and not isinstance(price, bool) else str(price)
    head = f"Scenario {old_id} broken at {at}"
    if new_id is None:
        return f"<b>{html.escape(f'{head} -> {NO_ACTIVE}')}</b>"
    if why:
        head += f" ({why})"
    s = next((x for x in (levels or {}).get("scenarios") or [] if x.get("id") == new_id), None)
    if s is None:
        return f"<b>{html.escape(f'{head} -> scenario {new_id} active')}</b>"
    parts = scenario_short(s).split(" \u00b7 ")
    if s.get("trigger") and not s.get("none"):
        parts.insert(1, f"When: {s['trigger']}")
    out = [f"<b>{html.escape(f'{head} -> scenario {new_id} active:')}</b> {html.escape(' · '.join(parts))}"]
    if s.get("members"):
        out.append(html.escape(f"Area basis: {s['members']}"))
    return "\n".join(out)


def review_head(obj: dict) -> str:
    """Prompt v2.9 (owner 11 Dec): the card's first line, "Review: PASS" | "Review: 3 fixed" | ...; "" when not reviewed."""
    line = ((obj or {}).get("review") or {}).get("line") if isinstance((obj or {}).get("review"), dict) else None
    return f"<b>{html.escape(str(line))}</b>\n" if line else ""


def findings_html(obj: dict) -> str:
    """[Details] (owner 11 Dec): the reviewer's findings - item, wrong -> correct, rule (and kept / fixed)."""
    rv = (obj or {}).get("review") if isinstance((obj or {}).get("review"), dict) else {}
    found = [f for f in rv.get("findings") or [] if isinstance(f, dict)]
    if not rv.get("line"):
        return ""
    if not found:
        return f"<b>{html.escape(str(rv['line']))}</b>"
    said = {str(x.get("id")): x for x in rv.get("response") or [] if isinstance(x, dict)}
    rows = []
    for f in found:
        r = said.get(str(f.get("id"))) or {}
        kept = "kept" in {str(v).strip().lower() for v in r.values() if isinstance(v, str)} or \
            r.get("kept") not in (None, False, "")
        mark = " (kept)" if kept else ""
        rows.append(f"• {html.escape(str(f.get('item') or f.get('id') or '-'))}: {html.escape(str(f.get('wrong') or '-'))}"
                    f" -> {html.escape(str(f.get('correct') or '-'))} ({html.escape(str(f.get('rule') or '-'))}){mark}")
    return f"<b>{html.escape(str(rv['line']))}</b>\n" + "\n".join(rows)


def details_html(obj: dict) -> str:
    """[Details] (fix 1): the model's details_mr as given (tables in <pre>); none -> one line saying so. Prompt v2.9: the
    reviewer's findings follow."""
    d = str((obj or {}).get("details_mr") or "").strip()
    body = card_html(d) if d else "No details in this read."
    f = findings_html(obj)
    return f"{body}\n\n{f}" if f else body


def send_read(http, token: str, chat_id: str, res: dict, *, mode: str, plan_status: str | None, cost_line: str | None,
              label: str = LABEL, keyboard: dict | None = None, margins: dict | None = None,
              track_line: str | None = None) -> dict:
    """FULL / REVISE (owner fix 1): message 1 = the album of annotated charts (label as the caption); message 2 = the card
    (card_mr) only, then ONE short line (mode, plan status, cost), the keyboard ([Details] [Approve plan] [Correct], the
    caller's) on it. A failed read (res["ok"] False) sends its one-line note with the cost line instead. A LOCAL read that
    kept the earlier marking (res["changes"], owner 10 Dec): the 5m chart, then only the change lines and the short line.
    Returns {"ok", "message_ids"}. (margins / track_line: kept for callers; FULL / REVISE carry no option numbers.)"""
    if not res.get("ok") or not isinstance(res.get("json"), dict):
        return _failed(http, token, chat_id, res, cost_line, label, keyboard)
    obj = res["json"]
    meta = " · ".join(x for x in (f"{str(mode).upper()}", plan_word(plan_status), cost_line) if x)
    if str(mode).upper() == "LOCAL" and res.get("changes") is not None:   # owner 10 Dec: only the changes + the 5m chart
        lines = [f"• {html.escape(x)}" for x in res["changes"]] or ["• no change to the marking"]
        replies = _album(http, token, chat_id, [c for c in res.get("charts") or [] if c[0] == "5m"], label or None)
        replies += _texts(http, token, chat_id, review_head(obj) + "<b>Plan updated - changes:</b>\n" + "\n".join(lines)
                          + f"\n\n<i>{html.escape(meta)}</i>", label=label or None, keyboard=keyboard)
        return _result(replies)
    replies = _album(http, token, chat_id, list(res.get("charts") or []), label or None)
    replies += _texts(http, token, chat_id, f"{review_head(obj)}{action_html(obj)}{card_html(card_text(obj))}\n\n<i>{html.escape(meta)}</i>",
                      label=label or None, keyboard=keyboard)
    return _result(replies)


def send_check(http, token: str, chat_id: str, res: dict, *, plan_status: str | None, trigger: str | None,
               cost_line: str | None, label: str = LABEL, keyboard: dict | None = None, margins: dict | None = None) -> dict:
    """CHECK (owner 10 Dec: "itke jast explanation chi aavashyakta nahi", "5 minute cha asta tar theek aahe"): the decision
    line, "trigger: <event>", the plan status, the cost line, then the short Marathi card - the option trade details, broker
    margin and calc lines are not repeated here (the card names the trade); the keyboard on the text; then the 5m chart
    only (the 15m chart is still read by the model, not sent)."""
    if not res.get("ok") or not isinstance(res.get("json"), dict):
        return _failed(http, token, chat_id, res, cost_line, label, keyboard)
    obj = res["json"]
    head = head_html(_instrument(res), obj, track_line=None, margins=margins, mismatch=res.get("mismatch")).split("\n")
    meta = [html.escape(f"trigger: {trigger or '-'}")] + [html.escape(x) for x in (plan_word(plan_status), cost_line) if x]
    text = review_head(obj) + "\n".join(head[:1] + meta)
    if card_text(obj).strip():                                            # v1.8 card_mr (older answers: report_mr)
        text += "\n\n" + card_html(card_text(obj))
    replies = _texts(http, token, chat_id, text, label=label or None, keyboard=keyboard)
    charts = [c for c in res.get("charts") or [] if c[0] == "5m"] or list(res.get("charts") or [])[-1:]
    replies += _album(http, token, chat_id, charts, label or None)
    return _result(replies)
