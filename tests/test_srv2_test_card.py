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
    assert TC.main([]) == 3 and "market hours" in capsys.readouterr().out
    monkeypatch.setattr(TC, "in_window", lambda wait_min, now=None: False)
    assert TC.main(["--wait-min", "90"]) == 4                           # a long wait could span the window => refused
    assert TC.main(["--wait-min", "0.5"]) == 4


def test_test_card_without_an_upstox_login_sends_nothing(monkeypatch, capsys):
    host.register(token=lambda: None)
    monkeypatch.setattr(TC, "in_window", lambda wait_min, now=None: False)
    monkeypatch.setattr(TC, "run", lambda *a, **k: pytest.fail("no card without data"))
    assert TC.main([]) == 2 and "Upstox token missing" in capsys.readouterr().out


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
