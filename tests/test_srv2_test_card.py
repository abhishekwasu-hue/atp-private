"""The 🧪 TEST card (Trade scripts/paper_test_card.py, ported AS IS): the bot's real Vision gate, tagged test_only + dry_run, never an
order; only when the market is closed. Trade's own tests (tests/test_paper_active_open.py L171-264), with the import paths of ATP."""
import datetime as dt
import inspect
import json
from types import SimpleNamespace as NS

import pandas as pd
import pytest

from atp_private.srv2 import host
from atp_private.srv2 import test_card as TC

CAL = NS(holidays=[dt.date(2026, 12, 25)], early_closes=[], regular_open=dt.time(9, 15))   # ATP's MarketCalendar shape


@pytest.fixture(autouse=True)
def installed():
    host.reset()
    host.install()
    yield
    host.reset()


def test_test_card_goes_through_the_real_gate_and_never_orders():
    calls, sent, st = [], [], iter(["PENDING_HUMAN", "APPROVED"])

    def gate(*a, **k):
        calls.append((a, k))
        return NS(action="HOLD", signal_id="sig1", note="queued")
    out = TC.run("tok", "NIFTY", 1, sent.append, gate_fn=gate, status_fn=lambda sid: next(st), sleep=lambda s: None,
                 levels_fn=lambda tok, sym: ("2026-10-19", 24000.0, 24300.0, 24200.0, None),
                 settings_fn=lambda k, s: {"lots": 1, "naked_lots": 1})
    assert out == "APPROVED" and len(calls) == 1
    a, k = calls[0]
    assert a[0] == "srv2_momentum_reversal" and a[2] == "PAPER" and k["tags"]["test_only"] is True and k["tags"]["dry_run"] is True
    assert all(m.startswith("🧪 TEST — not a trade") for m in sent) and "NO position" in sent[-1]
    src = inspect.getsource(TC)
    assert "open_paper" not in src and "open_multi_leg_trade" not in src and "close_trade" not in src
    from atp_private.trade_engine.vision import telegram_bot as TB
    row = {"bot": "srv2_momentum_reversal", "symbol": "NIFTY", "setup_json": json.dumps({"tags": {"test_only": True, "dry_run": True,
                                                                                                   "engine": True}})}
    assert TB._engine_enter_now(row, enter_fn=lambda *a, **k: pytest.fail("a TEST card must never enter")) is None


def test_test_card_label_on_the_vision_card():
    from atp_private.trade_engine.vision import worker as W
    with open(W.__file__, encoding="utf-8") as f:
        src = f.read()
    assert '"🧪 TEST — not a trade · "' in src and 'tags.get("test_only")' in src


@pytest.mark.parametrize("hhmm,trading,blocked", [((8, 29), True, False), ((8, 30), True, True), ((12, 0), True, True),
                                                  ((15, 35), True, True), ((15, 36), True, False), ((12, 0), False, False)])
def test_test_card_refuses_in_market_hours(hhmm, trading, blocked, monkeypatch):
    from atp_private.trade_engine import config
    monkeypatch.setattr(config, "is_trading_day", lambda now: trading)
    monkeypatch.setattr(config, "special_session", lambda now: None, raising=False)
    assert TC.market_window(dt.datetime(2026, 1, 7, *hhmm)) is blocked   # noqa: DTZ001 - Trade's naive IST clock


def test_test_card_main_stops_before_any_card_in_market_hours(monkeypatch, capsys):
    host.register(token=lambda: "tok")
    monkeypatch.setattr(TC, "in_window", lambda wait_min, now=None: True)
    monkeypatch.setattr(TC, "run", lambda *a, **k: pytest.fail("no TEST card in market hours"))
    assert TC.main([], calendar=CAL) == 3 and "market hours" in capsys.readouterr().out
    monkeypatch.setattr(TC, "in_window", lambda wait_min, now=None: False)
    assert TC.main(["--wait-min", "90"], calendar=CAL) == 4                           # a long wait could span the window => refused
    assert TC.main(["--wait-min", "0.5"], calendar=CAL) == 4


def test_test_card_without_an_upstox_login_sends_nothing(monkeypatch, capsys):
    host.register(token=lambda: None)
    monkeypatch.setattr(TC, "vision_seen", lambda now=None: 2.0)
    monkeypatch.setattr(TC, "in_window", lambda wait_min, now=None: False)
    monkeypatch.setattr(TC, "run", lambda *a, **k: pytest.fail("no card without data"))
    assert TC.main([], calendar=CAL) == 2 and "Upstox token missing" in capsys.readouterr().out


def test_test_card_unanswered_is_expired_at_the_end_of_the_wait():
    sent, expired, t = [], [], iter(range(0, 10**6, 30))
    out = TC.run("tok", "NIFTY", 1, sent.append, gate_fn=lambda *a, **k: NS(action="HOLD", signal_id="s9", note=""),
                 status_fn=lambda sid: "PENDING_HUMAN", sleep=lambda s: None, clock=lambda: next(t),
                 levels_fn=lambda tok, sym: ("2026-10-19", 1.0, 2.0, 1.5, None), settings_fn=lambda k, s: {}, expire_fn=expired.append)
    assert out == "EXPIRED" and expired == ["s9"] and "EXPIRED" in sent[-1]


@pytest.mark.parametrize("hhmm,wait,blocked", [((8, 15), 10, False), ((8, 25), 10, True), ((15, 30), 10, True), ((15, 36), 30, False)])
def test_test_card_wait_must_end_outside_the_window(hhmm, wait, blocked, monkeypatch):
    from atp_private.trade_engine import config
    monkeypatch.setattr(config, "is_trading_day", lambda now: True)
    monkeypatch.setattr(config, "special_session", lambda now: None, raising=False)
    assert TC.in_window(wait, dt.datetime(2026, 1, 7, *hhmm)) is blocked   # noqa: DTZ001 - Trade's naive IST clock


def test_last_day_levels_reads_the_last_full_day_through_the_candles_adapter():
    seen = {}
    idx = pd.date_range("2026-11-24 09:15", periods=4, freq="min").append(pd.date_range("2026-11-25 09:15", periods=4, freq="min"))
    frame = pd.DataFrame({"timestamp": idx, "low": [1, 2, 3, 4, 10, 11, 9, 12], "high": [5, 6, 7, 8, 20, 21, 22, 19],
                          "close": [1, 1, 1, 1, 15, 16, 17, 18]})

    def candles(token, symbol, *a, **k):
        seen["args"] = (token, symbol, a, k)
        return frame
    host.register(candles=candles)
    day, lo, hi, close, _ts = TC.last_day_levels("tok", "NIFTY")
    assert seen["args"][3] == {"interval": "1minute", "lookback_days": 7}
    assert (pd.Timestamp(day).date().isoformat(), lo, hi, close) == ("2026-11-25", 9.0, 22.0, 18.0)


def test_without_atps_calendar_nothing_is_sent(monkeypatch, capsys):
    monkeypatch.setattr(TC, "run", lambda *a, **k: pytest.fail("no card without a calendar"))
    assert TC.main([]) == 7 and "no market calendar" in capsys.readouterr().out


def test_a_fresh_process_reads_market_hours_with_atps_calendar(tmp_path):
    """Owner VPS 25 Nov: `docker exec ... python -m app.srv2bot.test_card` is a fresh process - nothing had installed the snapshot's
    adapters (`config`), and outside an engine read there is no calendar. Both now come from the module itself / ATP."""
    import os
    import subprocess
    import sys
    code = ("import datetime as dt, sys; from types import SimpleNamespace as NS\n"
            "from atp_private.srv2 import test_card as T\n"
            "from atp_private.adapters import trade_config as C\n"
            "cal = NS(holidays=[dt.date(2026, 12, 25)], early_closes=[], regular_open=dt.time(9, 15))\n"
            "with C.use_calendar(cal):\n"
            "    print(T.in_window(10, dt.datetime(2026, 11, 25, 12, 0)), T.in_window(10, dt.datetime(2026, 11, 25, 20, 0)),"
            " T.in_window(10, dt.datetime(2026, 12, 25, 12, 0)))\n"
            "    print(T.snapshot())\n"
            "    from atp_private.trade_engine.vision import gate, store\n"
            "    print(store.db_path().endswith('vision.db'))\n")
    env = {**os.environ, "SRV2_DATA_DIR": str(tmp_path), "PAPER_DATA_DIR": str(tmp_path / "paper"),
           "PYTHONPATH": os.path.dirname(os.path.dirname(os.path.abspath(__file__)))}
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, timeout=120, check=False)
    assert out.returncode == 0, out.stderr[-2000:]
    assert out.stdout.splitlines() == ["True False False", "(0, 0)", "True"]   # market day noon: refused; evening and holiday: allowed


def test_a_test_card_skips_the_bar_close_wait_and_a_real_signal_keeps_it(monkeypatch):
    """Owner 26 Nov ("candle close chi at bajula thev"): a 🧪 TEST row is taken by Vision at once (it never makes a position); a real
    signal still waits for its bar's close (vision_wait_for_bar_close) - Trade's rule for real signals is unchanged.
    The clock is fixed inside a market session (owner 1 Dec): with the real clock, "now + 20 min" after 15:30 IST falls past the
    session close, where `context.signal_bar` caps the bar at 15:30, so the bar already counted as closed and the test failed."""
    import datetime as dt
    import threading

    from atp_private.adapters import trade_config as C
    from atp_private.srv2 import runner as R
    from atp_private.trade_engine.vision import gate as G
    from atp_private.trade_engine.vision import store as VS
    # A past Wednesday inside the session (CAL). Past, because the tests share vision.db and the heartbeat stamped here
    # must never lie in the future for a later test that reads it with the real clock.
    monkeypatch.setattr(VS, "now_ist", lambda: dt.datetime(2026, 11, 25, 11, 0))
    host.register(token=lambda: "tok", settings=lambda k, s: {}, send=lambda *a, **k: True)
    with C.use_calendar(CAL):
        noon = pd.Timestamp(VS.now_ist()) + pd.Timedelta(minutes=20)  # 11:20: its 15M bar (11:15-11:30) is still open
        test = G.entry_gate("srv2_momentum_reversal", "NIFTY", "PAPER", "BEARISH", 26200.0, "Resistance", "15M", noon, 26100.0, 1, 1,
                            tags={"test_only": True, "dry_run": True})
        real = G.entry_gate("srv2_momentum_reversal", "NIFTY", "PAPER", "BEARISH", 26300.0, "Resistance", "15M", noon, 26100.0, 1, 1,
                            tags={})
        R.vision_service(threading.Event(), once=True)
    assert VS.get_signal(test.signal_id)["status"] != "QUEUED"
    assert VS.get_signal(real.signal_id)["status"] == "QUEUED"


def test_the_vision_service_stamps_its_heartbeat_and_the_card_reads_it(monkeypatch):
    """ATP owner 26 Nov: a TEST card stayed QUEUED on the server with no line to say why. The service stamps every round; the card
    reads the stamp."""
    import threading

    from atp_private.srv2 import runner as R
    assert TC.vision_seen() is None or TC.vision_seen() >= 0
    R.vision_service(threading.Event(), once=True)
    assert TC.vision_seen() < 5


def test_with_the_vision_service_not_running_nothing_is_sent(monkeypatch, capsys):
    host.register(token=lambda: "tok")
    monkeypatch.setattr(TC, "in_window", lambda wait_min, now=None: False)
    monkeypatch.setattr(TC, "run", lambda *a, **k: pytest.fail("no card while Vision is not running"))
    for seen in (None, 3600.0):
        monkeypatch.setattr(TC, "vision_seen", lambda now=None, s=seen: s)
        assert TC.main([], calendar=CAL) == 8
    assert "Vision service is not running" in capsys.readouterr().out


def test_a_press_from_atps_webhook_reaches_the_bots_telegram_service(monkeypatch):
    """ATP owner 26 Nov: the ✅ on a card read "This button is not valid for this organisation" - ATP's webhook gets the bot's updates.
    ATP hands them to enqueue_update; the Telegram service drains the inbox and handles each with Trade's handle_callback."""
    import threading

    from atp_private.adapters import trade_config as C
    from atp_private.srv2 import runner as R
    from atp_private.trade_engine.vision import decide as VD
    from atp_private.trade_engine.vision import gate as G
    from atp_private.trade_engine.vision import store as VS
    monkeypatch.setenv("TELEGRAM_APPROVER_IDS", "42")
    monkeypatch.setenv("VISION_CALLBACK_SECRET", "s3cret")
    host.register(token=lambda: "tok", settings=lambda k, s: {}, send=lambda *a, **k: True)
    with C.use_calendar(CAL):
        g = G.entry_gate("srv2_momentum_reversal", "NIFTY", "PAPER", "BEARISH", 26200.0, "Resistance", "15M", pd.Timestamp(VS.now_ist()),
                         26100.0, 1, 1, tags={"test_only": True, "dry_run": True})
        VS.transition(g.signal_id, ("QUEUED",), "PENDING_HUMAN", deadline=VS._iso(VS.now_ist() + dt.timedelta(minutes=10)))
        cq = {"id": "cb1", "from": {"id": 42}, "data": VD.callback_data(g.signal_id, "A"), "message": {"chat": {"id": 42}, "message_id": 7}}
        assert R.enqueue_update({"update_id": 1, "callback_query": cq}) is True
        R.telegram_service(threading.Event(), once=True, poll_timeout=0)
    assert VS.get_signal(g.signal_id)["status"] != "PENDING_HUMAN"            # the press was handled
    assert R.drain_inbox() == []                                              # and taken out of the inbox once


def test_audit_the_oi_reversal_exit_never_stops_the_exit_check():
    """ATP owner 26 Nov audit: oi_analysis.get_latest_oi_signal calls cloud_db.get_latest_oi_signal_cloud, which the stand-in lacked -
    with `oi_reversal_exit_enabled` on, manage_open_trades raised before any exit check of that symbol. Now: no signal (None)."""
    from atp_private.trade_engine import oi_analysis as OA
    assert OA.get_latest_oi_signal("NIFTY") is None


def test_audit_the_bot_asks_for_typed_replies_only_while_it_waits_for_one():
    from atp_private.srv2 import runner as R
    from atp_private.trade_engine.vision import approval as AP
    assert R.wants_text(42) is False
    AP.state_set("42", "modify", "sid1")
    assert R.wants_text(42) is True and R.wants_text(43) is False
    AP.state_clear("42")
    assert R.wants_text(42) is False
