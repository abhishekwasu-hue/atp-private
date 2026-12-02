"""N14 (owner order 30 Oct, "an alert must also come while price trades in an S/D zone") — ONE Telegram message per area visit.

The visits are the engine's own (one reader): the stored engine row's `armed` list = the trade-side areas price is visiting now, each
with its visit id (`<area uid>@<visit start>`) and every entry model's status. Nothing is re-read here and nothing is decided here.
  new visit id  ⇒ one message with sound ("📍 NIFTY in supply 22,716–22,758 (1H) · trade side: bear call …")
  later bars    ⇒ the SAME message is edited (silent): models fired (card sent) / waiting / disarmed (left / broken)
  visit gone    ⇒ the last edit says the visit closed
Settings (cloud_db strategy settings of the engine bot, dashboard): `area_alerts` (default on), `area_alert_daily_cap` (default 10).
State: data/area_visits.json (per day). Never raises; never places / blocks an order."""
import html
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(ROOT, "data", "area_visits.json")
DEFAULT_CAP = 10                                                         # messages a day (operational setting default, not a rule)
STATUS_WORDS = {"fired": "card sent", "fired_earlier": "card sent earlier", "waiting": "waiting", "passed": "passed", "off": "off",
                "disarmed": "disarmed"}


def _load(path):
    try:
        return json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(st, path):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        json.dump(st, open(tmp, "w", encoding="utf-8"))
        os.replace(tmp, path)
    except OSError:
        pass


def _pt(x):
    try:
        return f"{float(x):,.0f}"
    except (TypeError, ValueError):
        return "?"


def text(symbol, a, spot=None, closed=False):
    """≤ 3 lines, English. a = one compact `armed` item."""
    sell = int(a.get("direction") or 0) < 0
    word = "supply" if sell else "demand"
    if str(a.get("object") or "").startswith("broken"):
        word = f"broken {a.get('tf') or ''} {'support' if sell else 'resistance'}".replace("  ", " ")
    lo, hi = a.get("lo"), a.get("hi")
    band = _pt(lo) if lo == hi else f"{_pt(min(lo, hi))}–{_pt(max(lo, hi))}" if lo is not None and hi is not None else "?"
    tf = a.get("tf") or ""
    l1 = f"📍 <b>{html.escape(str(symbol))}</b> in {word} {band}" + (f" ({html.escape(str(tf))})" if tf and "broken" not in word else "") \
        + f" · trade side: {'bear call' if sell else 'bull put'}"
    l2 = (f"Spot {_pt(spot)} · " if spot is not None else "") + f"visit since {str(a.get('visit_start') or '')[11:16]}"
    ms = a.get("models") if isinstance(a.get("models"), dict) else {}
    st = [f"{m} {STATUS_WORDS.get(str((v or {}).get('status')), str((v or {}).get('status') or '—'))}" for m, v in sorted(ms.items())]
    if closed:
        l3 = "⚪ visit closed" + (f" · {'; '.join(st)}" if st else "")
    elif a.get("disarmed"):
        l3 = f"⚪ no entry: {html.escape(str(a['disarmed'])[:120])}"
    else:
        l3 = "Next: " + ("; ".join(st) if st else "watching the entry models")
    return "\n".join([l1, l2, l3])


def on_bar(symbol, armed, spot=None, now=None, settings=None, send=None, edit=None, path=None):
    """One stored engine bar ⇒ new visit messages / edits / closes. Returns {"sent", "edited", "closed"} counts. Never raises."""
    out = {"sent": 0, "edited": 0, "closed": 0}
    try:
        s = settings or {}
        if str(s.get("area_alerts", True)).lower() in ("false", "0", "off"):
            return out
        cap = int(s.get("area_alert_daily_cap") or DEFAULT_CAP)
        if now is None:                                                  # M56 O3 (D5): the one IST clock helper
            from atp_private.trade_engine.config import get_ist_now
            now = get_ist_now()
        day = now.strftime("%Y-%m-%d")
        path = path or STATE
        st = _load(path)
        if st.get("day") != day:
            st = {"day": day, "visits": {}, "sent": 0}
        if send is None or edit is None:
            from atp_private.trade_engine.vision import tg as TG
            send = send or (lambda t: TG.send_photo(None, t, kind="area_visit"))
            edit = edit or (lambda mid, t: TG.edit_caption(mid, t, has_photo=False))
        sym = str(symbol).upper()
        live = {}
        for a in armed or []:
            vid = a.get("visit_id") if isinstance(a, dict) else None
            if vid:
                live[f"{sym}|{vid}"] = a
        for key, a in live.items():
            t = text(sym, a, spot)
            v = st["visits"].get(key)
            if v is None:
                if st["sent"] >= cap:
                    continue
                mid = send(t)
                st["visits"][key] = {"mid": mid, "text": t, "symbol": sym, "fired": False}
                st["sent"] += 1
                out["sent"] += 1
            elif t != v["text"] and v.get("mid"):
                edit(v["mid"], t)                                         # an edit makes no sound
                v["text"] = t
                out["edited"] += 1
            if key in st["visits"]:
                ms = a.get("models") if isinstance(a.get("models"), dict) else {}
                st["visits"][key]["fired"] = st["visits"][key]["fired"] or any(
                    str((m or {}).get("status", "")).startswith("fired") for m in ms.values())
                st["visits"][key]["last"] = a
        for key, v in st["visits"].items():
            if v.get("symbol") == sym and key not in live and not v.get("closed"):
                if v.get("mid") and v.get("last"):
                    edit(v["mid"], text(sym, v["last"], closed=True))
                v["closed"] = True
                out["closed"] += 1
        _save(st, path)
    except Exception as exc:                                             # noqa: BLE001 — an alert never breaks the engine run
        print(f"⚠️ area alert {symbol}: {type(exc).__name__}: {str(exc)[:120]}")
    return out


def day_counts(path=None, day=None):
    """EOD digest: {"visits", "cards", "no_entry"} of the day (state file); {} when none."""
    st = _load(path or STATE)
    if not st or (day and st.get("day") != str(day)):
        return {}
    vs = list(st.get("visits", {}).values())
    cards = sum(1 for v in vs if v.get("fired"))
    return {"visits": len(vs), "cards": cards, "no_entry": len(vs) - cards}
