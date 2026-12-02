"""eod_digest.py — the ONE end-of-day message (owner order N8, 30 Oct): one English Telegram message at 15:45 IST for the indices
(dashboard `signal_symbols`, default NIFTY / BANKNIFTY), sent once with kind="eod" (N1 policy: silent by default).

  Day P&L (signed ₹, net after charges) + trades (closed / won / lost / still open), per index
  Signals: taken / skipped / expired (the Vision store's approval decisions of the day, dry-run rows left out)
  WATCH: the engine's WATCH alerts of the day (a model fired without the full set — no card, no position)
  Engine: ok / problem (one line)
  Charts: the dashboard Chart Reading page link (setting `chart_reading_page_url`; empty ⇒ the line says where to look)

It replaces four separate end-of-day Telegram messages, which keep their computations / files / logs but no longer send:
eod_trade_summary.py --market nse, scripts/paper_daily_summary.py (it now sends this digest on its 15:45 cron line),
scripts/chart_reading_report.py --mode close (stores charts + reading; the digest links them), eod_market_report.py (PDF only).
Read only: no order, setting or engine decision is touched. Every part is best-effort: a part that cannot be read says "not available".

    python3 eod_digest.py [--day YYYY-MM-DD] [--print]
"""
import argparse
import datetime
import html
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

TG_MAX = 4096                                                              # Telegram: the most characters in one message


def signed_rs(x):
    """+₹3,250 / −₹9,750 / ₹0 (Indian grouping) — the card's helper (vision/card_summary.signed_rs)."""
    from atp_private.trade_engine.vision.card_summary import signed_rs as f
    return "₹0" if round(float(x or 0)) == 0 else f(x)


# ------------------------------------------------------------------------------------------------------------------ parts
def pnl_part(day, symbols, mode="PAPER"):
    """{symbol: eod_trade_summary.summarize_mode(...) or None} + {"_open": n} — the same numbers as the old NSE summary."""
    import atp_private.trade_engine.eod_trade_summary as ETS
    from atp_private.trade_engine.database import count_open_trades
    out = {s: ETS.summarize_mode([s], day, mode) for s in symbols}
    out["_open"] = int(count_open_trades(list(symbols)) or 0)
    return out


def signals_part(day, vpath=None):
    """{"taken", "skipped", "expired"} from the day's Vision store rows (approve / reject / no answer or expired); dry-run rows left out."""
    from atp_private.trade_engine.vision import approval as AP
    rows = AP.VS.real_signals(AP.VS.list_signals(str(day), vpath))     # M54 V-8: smoke / TEST card / dry-run rows left out
    taken = sum(1 for r in rows if r.get("human_decision") == "approve")
    skipped = sum(1 for r in rows if r.get("human_decision") == "reject")
    expired = sum(1 for r in rows if r.get("human_decision") not in ("approve", "reject")
                  and (r.get("status") == "EXPIRED" or r.get("decided_by") in ("timeout", "stale")))
    missed = sum(1 for r in rows if str(r.get("exec_note") or "").startswith("missed:"))   # N18: too old for a card
    return {"taken": taken, "skipped": skipped, "expired": expired - missed, "missed": missed, "timing": card_timing(rows)}


def card_timing(rows):
    """N21 (30 Oct): trigger close → card sent for the day's cards (`card_sent_at`) — {"n", "median_s", "max_s", "late"} (late > 2 min)."""
    import statistics
    import pandas as pd
    from atp_private.trade_engine.vision import card_summary as CS
    from atp_private.trade_engine.vision import approval as AP
    secs = []
    for r in rows:
        st = CS.signal_time(r, AP._tags(r))
        if r.get("card_sent_at") and st is not None:
            secs.append(max(0.0, (pd.Timestamp(r["card_sent_at"]) - st).total_seconds()))
    if not secs:
        return {"n": 0}
    return {"n": len(secs), "median_s": statistics.median(secs), "max_s": max(secs), "late": sum(1 for x in secs if x > 120)}


def _mmss(s):
    s = int(round(s))
    return f"{s // 60}:{s % 60:02d}"


def watch_part(day, state_path=None):
    """{symbol: [model, ...]} from the engine's WATCH alerts of the day (engine_signal.alert_watch state: "SYM|visit|model")."""
    import atp_private.trade_engine.engine_signal as ES
    seen = (ES._alert_state(ES._alert_path(state_path)).get("_watch") or {})
    out = {}
    if seen.get("_day") != str(day):
        return out
    for k in seen:
        if k.startswith("_") or k.count("|") < 2:
            continue
        sym, _visit, model = k.split("|", 2)
        out.setdefault(sym, []).append(model)
    return out


def engine_part(day, symbols, path=None, state_path=None):
    """(ok?, words): problem ⇒ a symbol still failing (engine_signal alert state) or no engine decision stored for it today."""
    import atp_private.trade_engine.engine_signal as ES
    st = ES._alert_state(ES._alert_path(state_path))
    problems, have = [], os.path.exists(ES.db_path(path))                  # no store file ⇒ no decision (never creates one here)
    c = ES.connect(path) if have else None
    try:
        for s in symbols:
            n = c.execute("SELECT COUNT(*) FROM engine_signals WHERE symbol=? AND substr(bar_ts,1,10)=?",
                          (s.upper(), str(day))).fetchone()[0] if c is not None else 0
            if (st.get(s.upper()) or {}).get("failing"):
                problems.append(f"{s} is failing (no new entries for it)")
            elif not n:
                problems.append(f"{s} has no engine decision today")
    finally:
        if c is not None:
            c.close()
    return (not problems), "; ".join(problems)


def link_part():
    import atp_private.trade_engine.cloud_db as cloud_db
    return (cloud_db.get_chart_reading_settings().get("chart_reading_page_url") or "").strip()


def _try(fn, *a):
    try:
        return fn(*a), None
    except Exception as exc:                                               # noqa: BLE001 — one part never stops the message
        print(f"⚠️ eod_digest {getattr(fn, '__name__', 'part')}: {type(exc).__name__}: {exc}")
        return None, type(exc).__name__


# ---------------------------------------------------------------------------------------------------------------- message
def build_message(day, symbols, pnl, signals, watch, engine, link):
    """The one message (HTML-escaped plain English, ≤ TG_MAX). Any part None ⇒ "not available" for that part."""
    e = lambda s: html.escape(str(s), quote=False)   # noqa: E731
    lines = [f"📊 <b>Day summary {e(day)}</b> (PAPER) — information, no action needed"]
    if pnl is None:
        lines.append("Day P&L: not available")
    else:
        done = [s for s in symbols if pnl.get(s)]
        net = sum(pnl[s]["net"] for s in done)
        n = sum(pnl[s]["trades"] for s in done)
        won, lost = sum(pnl[s]["wins"] for s in done), sum(pnl[s]["losses"] for s in done)
        charges = sum(pnl[s]["charges"] for s in done)
        head = f"Day P&L: <b>{signed_rs(net)}</b> after charges" + (f" (charges {signed_rs(charges).lstrip('+')})" if charges else "")
        lines.append(f"{head} · trades closed {n} (won {won} / lost {lost}) · still open {pnl.get('_open', 0)}")
        for s in symbols:
            p = pnl.get(s)
            lines.append(f"  {e(s)}: " + (f"{signed_rs(p['net'])} · {p['trades']} trade" + ("s" if p["trades"] != 1 else "")
                                           if p else "no trade"))
    lines.append("Signals: not available" if signals is None else
                 f"Signals: taken {signals['taken']} · skipped {signals['skipped']} · expired (no answer) {signals['expired']}"
                 + (f" · missed (too old for a card) {signals['missed']}" if signals.get("missed") else ""))
    try:                                                                 # N14: the day's area visits
        from atp_private.trade_engine.bots_common import area_alert as AA
        vc = AA.day_counts(day=day)
    except Exception:                                                    # noqa: BLE001
        vc = {}
    if vc:
        lines.append(f"Area visits: {vc['visits']} · cards {vc['cards']} · no entry {vc['no_entry']}")
    tm = (signals or {}).get("timing") or {}
    if tm.get("n"):                                                      # N21: the day's card timing, one line
        lines.append(f"Cards: {tm['n']} · median trigger→card {_mmss(tm['median_s'])} · max {_mmss(tm['max_s'])} · late > 2 min: {tm['late']}")
    if watch is None:
        lines.append("WATCH: not available")
    else:
        parts = [f"{e(s)} " + (", ".join(e(m) for m in sorted(set(watch[s]))) if watch.get(s) else "none") for s in symbols]
        parts += [f"{e(s)} " + ", ".join(e(m) for m in sorted(set(v))) for s, v in watch.items() if s not in symbols]
        lines.append("WATCH (setup seen, no entry): " + " · ".join(parts))
    if engine is None:
        lines.append("Engine: not available")
    else:
        ok, why = engine
        lines.append("Engine: ok" if ok else f"Engine: problem — {e(why)}")
    lines.append(f"Charts: {e(link)}" if link else "Charts: dashboard → Chart Reading")
    text = "\n".join(lines)
    return text if len(text) <= TG_MAX else text[:TG_MAX - 1] + "…"


def build(day=None, symbols=None, pnl_fn=None, signals_fn=None, watch_fn=None, engine_fn=None, link_fn=None):
    """Collects every part (each injectable for tests; none needs the network) ⇒ the message text."""
    if day is None:
        from atp_private.trade_engine.vision import approval as AP
        day = AP.VS.now_ist().strftime("%Y-%m-%d")
    day = str(day)
    if symbols is None:
        import atp_private.trade_engine.cloud_db as cloud_db
        symbols = cloud_db.get_signal_symbols()
    symbols = [str(s).upper() for s in symbols]
    d = datetime.datetime.strptime(day, "%Y-%m-%d").date()
    pnl, _ = _try(pnl_fn or pnl_part, d, symbols)
    signals, _ = _try(signals_fn or signals_part, day)
    watch, _ = _try(watch_fn or watch_part, day)
    engine, _ = _try(engine_fn or engine_part, day, symbols)
    link, _ = _try(link_fn or link_part)
    return build_message(day, symbols, pnl, signals, watch, engine, link)


def send_digest(day=None, send=None, **kw):
    """Builds and sends the ONE message (kind="eod"). Returns (sent ok?, text); never raises."""
    text = build(day, **kw)
    if send is None:
        from atp_private.trade_engine.notifications import send_telegram_message
        send = lambda m: send_telegram_message(m, kind="eod")   # noqa: E731
    try:
        ok = send(text) is not False
    except Exception as exc:                                               # noqa: BLE001
        print(f"⚠️ the day summary was not sent: {type(exc).__name__}: {exc}")
        ok = False
    return ok, text


def main(argv=None, send=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--day", default=None, help="YYYY-MM-DD (default: today, IST)")
    ap.add_argument("--print", dest="print_only", action="store_true", help="print only, no Telegram")
    a = ap.parse_args(argv)
    if a.print_only:
        print(build(a.day))
        return 0
    ok, text = send_digest(a.day, send=send)
    print(text)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
