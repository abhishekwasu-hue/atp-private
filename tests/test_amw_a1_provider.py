"""AMW-BOT A1/A2/A5 (owner 2 Dec): atp_private.amw_a1 runs the AMW A1 plugin in place behind ATP's provider interface.

- the bridge's profiles are the plugin's own (signals.PROFILES); ATP bars become the plugin's rows keyed by bar CLOSE time,
  and a bar ending after as_of is never handed in (no look-ahead);
- the child process runs the plugin in isolation (its flat module names never enter this process);
- parity (A5): on a synthetic 1m series, a read on every closed 5m bar gives a signal exactly on the bars where the plugin's own
  walk-forward replay (backtest/a1_replay.py) confirms a setup, with the same side - needs ATP's backend (ATP_BACKEND) for the
  contract objects, else skipped with that reason (as tests/test_trade_engine_shim.py).
Synthetic bars only (no market data in this repository)."""
import math
import os
import random
import subprocess
import sys
from datetime import UTC, datetime, timedelta, timezone
from types import SimpleNamespace as NS

import pytest

from atp_private import amw_a1 as A

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN = os.path.join(ROOT, "plugins", "amw-a1-chart-analysis")
SCRIPTS = os.path.join(PLUGIN, "skills", "amw-a1-chart-analysis", "scripts")
IST = timezone(timedelta(hours=5, minutes=30))


def synthetic(days=12, seed=13):
    """NSE-shaped 1m rows (09:15-15:30 IST, 375 a day), t = bar close; a seeded drift + noise walk."""
    rnd = random.Random(seed)
    p, out, n, d = 24000.0, [], 0, datetime(2026, 6, 1, tzinfo=IST)
    while n < days:
        if d.weekday() < 5:
            start = d.replace(hour=9, minute=15)
            for i in range(375):
                t = int((start + timedelta(minutes=i)).timestamp()) + 60
                o = p
                c = o + 6 * math.sin((n * 375 + i) / 90.0) + rnd.gauss(0, 9)
                out.append({"t": t, "open": o, "high": max(o, c) + abs(rnd.gauss(0, 4)), "low": min(o, c) - abs(rnd.gauss(0, 4)),
                            "close": c, "volume": None})
                p = c
            n += 1
        d += timedelta(days=1)
    return out


def test_profiles_are_the_plugins_own():
    code = f"import sys; sys.path.insert(0, {SCRIPTS!r}); from signals import PROFILES; print(repr(PROFILES))"
    out = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, check=True).stdout
    assert eval(out) == A.PROFILES
    assert A.profile_of({}) == "INTRADAY" and A.profile_of({"profile": "swing"}) == "SWING" and A.profile_of({"profile": "x"}) == "INTRADAY"


def test_rows_are_keyed_by_close_time_and_nothing_after_as_of_is_handed_in():
    t0 = datetime(2026, 6, 1, 4, 0, tzinfo=UTC)
    bars = tuple(NS(start=t0 + timedelta(minutes=5 * i), end=t0 + timedelta(minutes=5 * (i + 1)), open=1.0, high=2.0, low=0.5,
                    close=1.5, volume=None) for i in range(4))
    out = A.rows(NS(bars=bars), t0 + timedelta(minutes=10))
    assert [r["t"] for r in out] == [int((t0 + timedelta(minutes=5)).timestamp()), int((t0 + timedelta(minutes=10)).timestamp())]


def test_the_child_runs_the_plugin_in_isolation_and_answers_json():
    sys.path.insert(0, os.path.join(PLUGIN, "backtest"))
    try:
        import a1_replay as R
    finally:
        sys.path.pop(0)
    rows = synthetic(3, 13)
    sessions = R.sessions_from(rows)
    frames = R.frames_for(rows, sessions, A.PROFILES["INTRADAY"])
    cutoff = frames["5m"][-1]["t"]
    payload = {"instrument": "SYN", "as_of": cutoff, "profile": "INTRADAY", "timeframes": list(A.PROFILES["INTRADAY"]),
               "ohlc": {tf: [b for b in frames[tf] if b["t"] <= cutoff] for tf in A.PROFILES["INTRADAY"]}}
    out = A.run_child(payload)
    assert set(out) >= {"status", "signal_at", "zones", "setup"}


@pytest.fixture
def atp():
    backend = os.environ.get("ATP_BACKEND")
    if not backend:
        pytest.skip("ATP_BACKEND not set: ATP's backend (the provider contract) is needed")
    sys.path.insert(0, backend)
    from app.engine_provider import contract
    yield contract
    sys.path.remove(backend)


def test_parity_with_the_plugins_own_walk_forward_replay(atp, monkeypatch):
    monkeypatch.syspath_prepend(SCRIPTS)                     # the plugin's lazy imports during the replay (its own path)
    monkeypatch.syspath_prepend(os.path.join(PLUGIN, "backtest"))
    import a1_replay as R
    rows = synthetic(12, 13)
    setups, frames, _sessions = R.replay(rows, instrument="SYN", profile_name="INTRADAY", start_index=700, lookback=400, stride=1)
    expected = sorted((s["confirmed"]["signal_at"], "buyer" if k[0] > 0 else "seller") for k, s in setups.items() if "confirmed" in s)
    assert expected, "the synthetic series must confirm at least one setup"

    def frame(tf, bars, cutoff):
        span = {"1H": 60, "15m": 15, "5m": 5}[tf] * 60
        kept = [b for b in bars if b["t"] <= cutoff][-400:]
        return atp.Frame(timeframe=A.TO_ATP[tf], bars=tuple(atp.Bar(
            start=datetime.fromtimestamp(b["t"] - span, UTC), end=datetime.fromtimestamp(b["t"], UTC), open=b["open"],
            high=max(b["high"], b["open"], b["close"]), low=min(b["low"], b["open"], b["close"]), close=b["close"]) for b in kept))
    from datetime import time as dtime
    cal = atp.MarketCalendar(timezone="Asia/Kolkata", regular_open=dtime(9, 15), regular_close=dtime(15, 30))
    provider = A.get_provider()
    got = []
    for b in frames["5m"][700:]:
        cutoff = b["t"]
        req = atp.EngineRequest(symbol="SYN", as_of=datetime.fromtimestamp(cutoff, UTC), calendar=cal,
                                frames={A.TO_ATP[tf]: frame(tf, frames[tf], cutoff) for tf in A.PROFILES["INTRADAY"]})
        got += [(cutoff, s.side) for s in provider.read(req).signals]
    assert got == expected
    # No look-ahead: ATP's contract itself refuses a request holding a bar after as_of, and the bridge drops any such bar too
    # (test_rows_are_keyed_by_close_time_and_nothing_after_as_of_is_handed_in).
    later = {A.TO_ATP[tf]: frame(tf, frames[tf], frames["5m"][-1]["t"]) for tf in A.PROFILES["INTRADAY"]}
    with pytest.raises(atp.ContractViolation):
        atp.EngineRequest(symbol="SYN", as_of=datetime.fromtimestamp(expected[0][0], UTC), calendar=cal, frames=later)
