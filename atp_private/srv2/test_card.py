"""atp_private.srv2.test_card - Trade's 🧪 TEST card (`scripts/paper_test_card.py`, owner order) for the 15M SRv2 bot in ATP, AS IS apart
from the import paths and the entry point (owner 25 Nov: "tyachi atach test ghe, mla telegram war vision through chart yayla pahije").

Trade's docstring: one Telegram message through the REAL path - the 15M SRv2 bot's Vision gate => vision_worker (chart + Vision
verdict + ✅ Approve / ✏️ change the entry only / ❌ Reject with a reason) => vision_telegram handles the buttons - labelled
"🧪 TEST — not a trade". It NEVER creates a position: this module never calls an order function, the card is tagged `test_only` +
`dry_run` (the ✅ path skips it; summaries skip it), and it checks the real trades DB and journal are unchanged at the end (any change
=> ❌ and exit 1). The level is the last closed day's high (a bear call at resistance, as the dry-run replay). Market closed only: it
refuses when the start or the end of the wait falls on a trading day from 08:30 to 15:35 IST (`in_window`; the wait is capped at 30
minutes).

In ATP: the card's chart, the Vision call and the buttons are done by the bot's Vision and Telegram services in the worker process (they
read the same `<SRV2_DATA_DIR>/vision.db`). ATP calls `main(argv)` after it registered the host adapters (settings, token, candles,
send) in the calling process - `python -m app.srv2bot.test_card` in the worker container.
`last_day_levels` is Trade's `scripts/paper_dry_run.last_day_levels`, verbatim apart from the import.
"""
import argparse
import datetime
import os
import sqlite3

import pandas as pd

from atp_private.srv2 import host

TAG = "🧪 TEST — not a trade · "
BOT = "srv2_momentum_reversal"
FINAL = ("APPROVED", "REJECTED", "EXPIRED", "FAILED")
MAX_WAIT_MIN = 30


def _install():
    """The snapshot's adapters (`config` and the rest, as trade_engine/provider.py installs them) and the host's IO stand-ins. Owner VPS
    25 Nov: in a fresh process (`docker exec ... python -m app.srv2bot.test_card`) nothing had installed the adapters yet, so
    `from atp_private.trade_engine import config` raised ImportError; the worker's own process had them through the engine."""
    from atp_private import adapters
    adapters.install()
    host.install()


def _config():
    _install()
    from atp_private.trade_engine import config
    return config


def market_window(now=None):
    """True on a trading day from 08:30 to 15:35 IST: the bots' cron (warm-up 08:50, entries 09:31–15:00) plus a margin. Abhi: a TEST
    card only when the market is closed, never in market hours."""
    config = _config()
    return config.is_market_open(now, open_time=datetime.time(8, 30), close_time=datetime.time(15, 35))


def in_window(wait_min, now=None):
    """The card stays answerable for the whole wait => refuse if its start OR its end falls in the market window (the wait is capped,
    so it can never span the window)."""
    config = _config()
    now = now or config.get_ist_now()
    return market_window(now) or market_window(now + datetime.timedelta(minutes=wait_min))


def count_rows(db, table):
    if not db or not os.path.exists(db):
        return 0
    try:
        with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as c:
            return int(c.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])  # nosec B608 - fixed table names only
    except sqlite3.Error:
        return 0


def snapshot():
    """(real trades rows, real journal rows) - read only."""
    config = _config()
    from atp_private.trade_engine.paper import journal as PJ
    db = config.DB_PATH if os.path.isabs(config.DB_PATH) else os.path.abspath(config.DB_PATH)
    jp = PJ.db_path(None)
    return count_rows(db, "live_trades"), count_rows(jp, "paper_journal")


VISION_STALE_S = 60                     # the service stamps every round (2 s); a minute without a stamp = not running


def vision_seen(now=None):
    """Seconds since the worker's Vision service last stamped the shared vision.db (runner.SEEN_KEY), or None (never)."""
    _install()
    import pandas as _pd

    from atp_private.srv2 import runner
    from atp_private.trade_engine.vision import store as VS
    raw = VS.kv_get(runner.SEEN_KEY)
    if not raw:
        return None
    return float((_pd.Timestamp(now or VS.now_ist()) - _pd.Timestamp(raw)).total_seconds())


def last_day_levels(token, symbol, fetch=None):
    """The last full day: (day, low, high, close, signal_ts). Trade scripts/paper_dry_run.py L51-63."""
    if fetch is None:
        _install()
        from atp_private.trade_engine.upstox_api import fetch_candles as fetch
    m1 = fetch(token, symbol, 0, interval="1minute", lookback_days=7)
    m1 = m1.copy()
    m1["timestamp"] = pd.to_datetime(m1["timestamp"])
    if getattr(m1["timestamp"].dt, "tz", None) is not None:
        m1["timestamp"] = m1["timestamp"].dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
    day = m1["timestamp"].dt.normalize().max()
    d = m1[m1["timestamp"].dt.normalize() == day]
    ts = d["timestamp"].iloc[len(d) * 3 // 4]
    return day, float(d["low"].min()), float(d["high"].max()), float(d["close"].iloc[-1]), ts


def run(token, symbol, wait_min, send, gate_fn=None, status_fn=None, levels_fn=None, settings_fn=None, sleep=None,
        clock=None, expire_fn=None):
    """Submit the TEST signal to the bot's real Vision gate, wait for Abhi's button, report. Never an order. Returns the final status."""
    import time
    sleep = sleep or time.sleep
    clock = clock or time.time
    _install()
    from atp_private.trade_engine.vision import store as VS
    if gate_fn is None:
        from atp_private.trade_engine.vision.gate import entry_gate as gate_fn
    status_fn = status_fn or (lambda sid: (VS.get_signal(sid) or {}).get("status"))
    expire_fn = expire_fn or (lambda sid: VS.transition(sid, ("QUEUED", "RUNNING", "PENDING_HUMAN"), "EXPIRED",
                                                        decided_at=VS._iso(VS.now_ist()), decided_by="test_card_timeout"))
    if settings_fn is None:
        from atp_private.trade_engine import cloud_db
        settings_fn = cloud_db.get_strategy_settings
    levels_fn = levels_fn or last_day_levels
    st = settings_fn("15m_dynamic_sr", symbol)
    day, _lo, hi, close, _ts = levels_fn(token, symbol)
    lots = int(st.get("lots") or 1)
    naked = int(st.get("naked_lots", lots) or 0)
    ts = pd.Timestamp(VS.now_ist())
    tags = {"test_only": True, "dry_run": True}
    g = gate_fn(BOT, symbol, "PAPER", "BEARISH", float(hi), "Resistance", "15M", ts, float(close), lots, naked, tags=tags)
    send(f"{TAG}{symbol}: a TEST card is on its way (Vision verdict + chart + ✅ / ✏️ / ❌). Press any button — no position is ever "
         f"created. Level: the {pd.Timestamp(day):%d %b} high {float(hi):,.0f} (bear call at resistance, replay only).")
    if g.action != "HOLD" or not g.signal_id:
        send(f"{TAG}gate answered {g.action} ({g.note}) — no card (check: Vision approval_required ON, the symbol in the Vision list)")
        return None
    end = clock() + wait_min * 60
    stt = None
    while clock() < end:
        stt = status_fn(g.signal_id)
        if stt in FINAL:
            break
        sleep(5)
    if stt not in FINAL:                                                  # unanswered => closed now, so its buttons never act later
        expire_fn(g.signal_id)
        stt = "EXPIRED"
    send(f"{TAG}{symbol}: your button ⇒ {stt} — recorded; NO position (TEST).")
    return stt


def main(argv=None, calendar=None):
    """ATP passes its market calendar (the one the worker's loop hands the engine): the market-hours refusal reads its holidays and
    early closes, as runner.engine_close does (`trade_config.use_calendar`). Without one: refused, nothing sent (owner VPS 25 Nov)."""
    if calendar is None:
        print("❌ no market calendar from ATP - the TEST card cannot tell market hours; nothing sent")
        return 7
    from atp_private.adapters import trade_config
    _install()
    with trade_config.use_calendar(calendar):
        return _main(argv)


def _main(argv=None):
    ap = argparse.ArgumentParser(prog="srv2 test card")
    ap.add_argument("--symbol", default="NIFTY")
    ap.add_argument("--wait-min", type=float, default=10)
    a = ap.parse_args(argv)
    if not 1 <= a.wait_min <= MAX_WAIT_MIN:
        print(f"❌ --wait-min must be 1–{MAX_WAIT_MIN} minutes")
        return 4
    if in_window(a.wait_min):
        print("❌ market hours — the TEST card runs only when the market is closed: start after 15:35 IST, or finish the whole wait "
              "before 08:30 IST, or a holiday (during the session it could share a ✅ with a real card)")
        return 3
    _install()
    from atp_private.trade_engine import cloud_db
    from atp_private.trade_engine.notifications import send_telegram_message as send
    token = cloud_db.get_effective_upstox_token(None)
    if not token:
        print("❌ Upstox token missing — the chart needs data; log in first")
        return 2
    seen = vision_seen()
    if seen is None or seen > VISION_STALE_S:
        print("❌ the bot's Vision service is not running in the worker (" + ("never seen" if seen is None else f"last seen {seen:.0f} s ago")
              + ") - no chart card can be made; nothing sent")
        return 8
    print(f"Vision service: running (seen {seen:.0f} s ago)", flush=True)
    before = snapshot()
    stt = run(token, a.symbol.upper(), a.wait_min, send)
    after = snapshot()
    clean = before == after
    line = f"TEST card: {stt or 'no card / no answer'} · real trades {before[0]} ⇒ {after[0]} · journal {before[1]} ⇒ {after[1]}"
    print(("✅ " if clean else "❌ ") + line + (" · no position created" if clean else " · CHANGED — report this"))
    if not clean:
        send(f"{TAG}❌ the real trades / journal changed during the TEST — check")
    return 0 if clean and stt is not None else 1
