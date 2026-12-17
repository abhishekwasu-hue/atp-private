"""AMW-BOT A1/A2/A5 (owner 2 Dec): atp_private.amw_a1 runs the AMW A1 plugin in place behind ATP's provider interface.

- the bridge's profiles are the plugin's own (signals.PROFILES); ATP bars become the plugin's rows keyed by bar CLOSE time,
  and a bar ending after as_of is never handed in (no look-ahead);
- the child process runs the plugin in isolation (its flat module names never enter this process);
- A3: the child's chart items are the plugin's own builders' items; each maps to one ATP concept; no item point lies after
  as_of and bars after as_of change nothing drawn; with ATP's contract v2 (ATP_BACKEND) the drawables validate;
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
from atp_private.amw_a1 import drawables as D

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


# --- AMW-BOT A3: drawables (the plugin's own chart items -> ATP's optional EngineResult.drawables) ---------------------

CONCEPTS = ("wave", "wave_alt", "fib", "channel", "triangle", "setup", "zone_demand", "zone_supply", "structure",
            "trade_entry", "trade_stop", "trade_target", "divergence")


def _payload(frames, cutoff, extra_after=False):
    """The child request at `cutoff`; extra_after also hands in every later bar (the child must ignore them)."""
    keep = (lambda b: True) if extra_after else (lambda b: b["t"] <= cutoff)
    return {"instrument": "SYN", "as_of": cutoff, "profile": "INTRADAY", "timeframes": list(A.PROFILES["INTRADAY"]),
            "ohlc": {tf: [b for b in frames[tf] if keep(b)] for tf in A.PROFILES["INTRADAY"]}}


@pytest.fixture(scope="module")
def frames5():
    sys.path.insert(0, os.path.join(PLUGIN, "backtest"))
    try:
        import a1_replay as R
    finally:
        sys.path.pop(0)
    rows = synthetic(6, 13)
    return R.frames_for(rows, R.sessions_from(rows), A.PROFILES["INTRADAY"])


def test_the_mapping_uses_only_the_plugin_items_own_layer_style_and_label():
    c = D.concept_of
    assert c({"layer": "Elliott Wave", "style": "Elliott Wave"}) == "wave"
    assert c({"layer": "Elliott Wave", "style": "Subwave"}) == "wave"
    assert c({"layer": "Elliott Wave", "style": "Alternate Wave Count"}) == "wave_alt"
    assert c({"layer": "Elliott Wave", "style": "Invalidation", "label": "alt invalidation 1"}) == "wave_alt"
    assert c({"layer": "Elliott Wave", "style": "Invalidation", "label": "invalidation 1"}) == "wave"
    assert c({"layer": "Fibonacci", "style": "Projection C"}) == "fib"
    assert c({"layer": "Channels", "style": "Channel"}) == "channel"
    assert c({"layer": "Triangle Thrust", "style": "Thrust"}) == "triangle"
    assert c({"layer": "Setups", "style": "Trigger"}) == "setup"
    assert c({"layer": "Market Structure", "style": "BOS"}) == "structure"
    assert c({"layer": "Demand–Supply", "style": "Demand"}) == "zone_demand"
    assert c({"layer": "Demand–Supply", "style": "Broken", "label": "Supply dead"}) == "zone_supply"
    assert c({"layer": "Demand–Supply", "style": "Swap", "label": "Swap level (was Demand)"}) == "zone_supply"
    assert c({"layer": "Demand–Supply", "style": "Spring", "label": "spring"}, "zone_demand") == "zone_demand"
    assert [c({"layer": "Trade Setup", "style": s}) for s in ("Trigger", "Entry", "Stop", "Target")] == [
        "trade_entry", "trade_entry", "trade_stop", "trade_target"]
    assert c({"layer": "Status", "style": "x"}) is None
    line = {"shape": "line", "points": [[1, 5.0], [2, 5.0]]}
    assert D.kind_of(line) == "level" and D.kind_of({**line, "points": [[1, 5.0], [2, 6.0]]}) == "line"
    assert D.kind_of({**line, "light_from": 0}) == "polyline" and D.kind_of({**line, "points": [[1, 1.0]] * 3}) == "polyline"
    assert D.kind_of({"shape": "zone"}) == "box" and D.kind_of({"style": "Sweep"}) == "marker" and D.kind_of({"style": "HH"}) == "label"
    assert D.style_of({"projected": True}) == "dashed" and D.style_of({"style": "Stale", "projected": True}) == "light"
    assert D.style_of({}) == "solid" and D.style_of({"style": "Broken"}) == "light"
    assert D.label_of({"label": "C", "provisional": True}) == "C?" and D.label_of({"label": "C?", "provisional": True}) == "C?"
    assert D.label_of({"label": "C"}) == "C" and D.label_of({}) is None


def test_the_child_draws_with_the_plugins_own_builders_and_every_item_has_a_concept(frames5):
    cutoff = frames5["5m"][-1]["t"]
    items = A.run_child(_payload(frames5, cutoff))["items"]
    assert items, "the plugin's builders draw on the synthetic series"
    assert {i["layer"] for i in items} >= {"Elliott Wave", "Fibonacci", "Demand–Supply", "Market Structure"}
    zone = None
    for i in items:
        concept = D.concept_of(i, zone)
        if i["layer"] == D.ZONE_LAYER and i["style"] != "Spring":
            zone = concept
        assert concept in CONCEPTS, i
        assert i["tf"] in A.PROFILES["INTRADAY"] and i["points"]
        assert all(t <= cutoff for t, _ in i["points"]), i                        # nothing after as_of
    channels = [i for i in items if i["layer"] == "Channels"]
    assert all(i["light_from"] is None or 0 <= i["light_from"] < len(i["points"]) - 1 for i in channels)


def test_no_look_ahead_bars_after_as_of_change_no_drawn_item(frames5):
    """Truncating the input at bar k changes nothing drawn at k: the read at k with every later bar handed in draws
    exactly what the read on the bars up to k draws, and no point lies after k."""
    for k in (-40, -1):
        cutoff = frames5["5m"][k]["t"]
        cut = A.run_child(_payload(frames5, cutoff))["items"]
        full = A.run_child(_payload(frames5, cutoff, extra_after=True))["items"]
        assert cut == full
        assert all(t <= cutoff for i in cut for t, _ in i["points"])


def _request(atp, frames, cutoff):
    from datetime import time as dtime

    def frame(tf):
        span = {"1H": 60, "15m": 15, "5m": 5}[tf] * 60
        kept = [b for b in frames[tf] if b["t"] <= cutoff]
        return atp.Frame(timeframe=A.TO_ATP[tf], bars=tuple(atp.Bar(
            start=datetime.fromtimestamp(b["t"] - span, UTC), end=datetime.fromtimestamp(b["t"], UTC), open=b["open"],
            high=max(b["high"], b["open"], b["close"]), low=min(b["low"], b["open"], b["close"]), close=b["close"]) for b in kept))
    cal = atp.MarketCalendar(timezone="Asia/Kolkata", regular_open=dtime(9, 15), regular_close=dtime(15, 30))
    return atp.EngineRequest(symbol="SYN", as_of=datetime.fromtimestamp(cutoff, UTC), calendar=cal,
                             frames={A.TO_ATP[tf]: frame(tf) for tf in A.PROFILES["INTRADAY"]})


def test_drawables_validate_against_the_contract_and_end_at_or_before_as_of(atp, frames5):
    if not hasattr(atp, "Drawable"):
        pytest.skip("ATP_BACKEND has no contract v2 (EngineResult.drawables, ATP PR #1211)")
    assert tuple(atp.DRAW_CONCEPTS) == CONCEPTS
    provider = A.get_provider()
    cutoff = frames5["5m"][-1]["t"]
    req = _request(atp, frames5, cutoff)
    result = provider.read(req)
    assert result.drawables and all(isinstance(d, atp.Drawable) for d in result.drawables)
    for d in result.drawables:
        assert d.concept in atp.DRAW_CONCEPTS and d.kind in atp.DRAW_KINDS and d.style in atp.DRAW_STYLES
        assert d.timeframe in req.frames and d.timeframe in provider.timeframes   # ATP's keys (TO_ATP), never "1H" / "4H"
        assert all(p.at <= req.as_of for p in d.points)
    # A read is deterministic, and the items of the child become exactly these drawables.
    assert provider.read(req).drawables == result.drawables
    assert {d.timeframe for d in result.drawables} <= set(provider.timeframes) == {"1h", "15m", "5m"}
    # An earlier read draws only up to its own as_of.
    early = _request(atp, frames5, frames5["5m"][-40]["t"])
    assert all(p.at <= early.as_of for d in provider.read(early).drawables for p in d.points)


def test_channels_with_light_from_and_the_trade_setup_are_drawn_when_the_plugin_draws_them():
    sys.path.insert(0, os.path.join(PLUGIN, "backtest"))
    try:
        import a1_replay as R
    finally:
        sys.path.pop(0)
    rows = synthetic(12, 13)
    frames = R.frames_for(rows, R.sessions_from(rows), A.PROFILES["INTRADAY"])
    got = set()
    # bars where the synthetic series has a book channel / an A1 setup. REV-DRAW (owner 16 Dec, REV-Q1): the channel and
    # the Fibonacci levels now come from the REVIEWED reading's count, so the channel bar is one where that count has one.
    for k in (330, 855, 870):
        cutoff = frames["5m"][k]["t"]
        payload = _payload({tf: [b for b in frames[tf] if b["t"] <= cutoff][-400:] for tf in frames}, cutoff)
        zone = None
        for i in A.run_child(payload)["items"]:
            concept = D.concept_of(i, zone)
            if i["layer"] == D.ZONE_LAYER and i["style"] != "Spring":
                zone = concept
            got.add((concept, D.kind_of(i), D.style_of(i)))
            if i["layer"] == "Channels" and i["light_from"] is not None:
                got.add(("channel", "light_from"))
    assert {("channel", "light_from"), ("trade_entry", "marker", "solid"), ("trade_stop", "level", "solid"),
            ("trade_target", "level", "dashed"), ("fib", "level", "dashed"), ("wave", "polyline", "solid")} <= got


def test_a_failing_drawing_never_costs_the_read(frames5):
    """The drawing is optional: when the plugin's chart builders fail, the child still answers the read (zones, setup)
    with no items."""
    import json
    cutoff = frames5["5m"][-1]["t"]
    child = os.path.join(ROOT, "atp_private", "amw_a1", "_child.py")
    code = ("import json, runpy, sys\n"
            f"m = runpy.run_path({child!r}, run_name='amw_child')\n"
            "def boom(*a, **k):\n    raise RuntimeError('drawing failed')\n"
            "m['run'].__globals__['chart_items'] = boom\n"
            "print(json.dumps(m['run'](json.load(sys.stdin))))")
    done = subprocess.run([sys.executable, "-I", "-c", code], input=json.dumps(_payload(frames5, cutoff)), capture_output=True,
                          text=True, check=True)
    out = json.loads(done.stdout)
    assert out["items"] == [] and "zones" in out


def test_the_middle_timeframe_is_drawn_from_its_own_bars(frames5):
    """Owner 5 Dec ("15 minute var pan chartavar drawing vhayla pahije"): the 15 min chart of the INTRADAY profile is drawn
    too - its own zones / market structure and its own Elliott reading (nested in the 1 hour structure), every point on a
    closed 15 min bar up to as_of. The 1 hour and 5 min drawings and the read itself stay as they were."""
    import time as clock
    cutoff = frames5["5m"][-1]["t"]
    began = clock.monotonic()
    out = A.run_child(_payload(frames5, cutoff))
    took = clock.monotonic() - began
    mid = [i for i in out["items"] if i["tf"] == "15m"]
    assert mid, "the 15 min chart gets a drawing"
    assert {i["layer"] for i in mid} >= {"Elliott Wave", "Demand–Supply", "Market Structure"}
    closes = sorted(b["t"] for b in frames5["15m"] if b["t"] <= cutoff)
    assert all(closes[0] <= t <= closes[-1] for i in mid for t, _ in i["points"]), "on its own closed bars, up to as_of"
    for layer in ("Elliott Wave", "Fibonacci"):                            # the 1 hour drawing is unchanged by the new one
        assert [i for i in out["items"] if i["tf"] == "1H" and i["layer"] == layer]
    assert took < A.TIMEOUT_S / 2, took
    drawn = D.to_drawables(out["items"], NS(Drawable=lambda **k: NS(**k), DrawPoint=lambda **k: NS(**k)), A.TO_ATP)
    assert {d.timeframe for d in drawn} >= {"1h", "15m", "5m"}


def _daily(frames):
    """Daily bars made from the 5 min bars of each session (t = the session's last close)."""
    days = {}
    for b in frames["5m"]:
        days.setdefault(datetime.fromtimestamp(b["t"], IST).date(), []).append(b)
    return [{"t": v[-1]["t"], "open": v[0]["open"], "high": max(x["high"] for x in v), "low": min(x["low"] for x in v),
             "close": v[-1]["close"], "volume": None} for _, v in sorted(days.items())]


def test_the_daily_is_context_only_for_the_intraday_profile():
    """Owner G0 round 1, D2: the daily is read for the chart reading (drawn, and the context of 1 hour / 15 min / 5 min);
    the A1 read and its signals keep the profile's own timeframes."""
    p = A.Provider(runner=lambda payload: {})
    assert p.timeframes_for({}) == ("1h", "15m", "5m", "1d")
    assert p.timeframes_for({"profile": "swing"}) == ("1w", "4h", "1h")
    t = datetime(2026, 6, 2, 10, 0, tzinfo=UTC)
    bar = NS(start=t - timedelta(minutes=5), end=t, open=1.0, high=2.0, low=0.5, close=1.5, volume=None)
    frames = {tf: NS(bars=(bar,)) for tf in ("1h", "15m", "5m", "1d")}
    req = A.child_request(NS(symbol="SYN", as_of=t, frames=frames, settings={}))
    assert req["timeframes"] == ["1H", "15m", "5m"] and "1D" not in req["ohlc"]
    assert list(req["context"]) == ["1D"]


def test_every_timeframe_gets_a_chart_reading_from_its_own_bars(frames5):
    """Owner G0 round 1: one chart reading per timeframe (the daily included), larger first; every label on a closed bar
    of that timeframe up to as_of; the A1 read is the same with or without the daily."""
    cutoff = frames5["5m"][-1]["t"]
    daily = _daily(frames5)[:-1]                              # the running session's daily bar is not closed
    with_ctx = A.run_child({**_payload(frames5, cutoff), "context": {"1D": daily}})
    plain = A.run_child(_payload(frames5, cutoff))
    assert {k: with_ctx[k] for k in ("status", "signal_at", "setup", "zones")} == \
        {k: plain[k] for k in ("status", "signal_at", "setup", "zones")}
    got = with_ctx["readings"]
    assert set(got) >= {"1H", "15m", "5m"}
    for tf, r in got.items():
        closes = {b["t"] for b in (daily if tf == "1D" else frames5[tf]) if b["t"] <= cutoff}
        assert all(x["t"] in closes for x in r["labels"]), tf
        # owner G0 round 2b fixes 2-3: an origin not visible or a leg without its inner count makes it UNVERIFIED
        unverified = {"origin_not_visible", "leg_unchecked"} & set(r["reasons"])
        # round 4 fix 2: an unresolved largest structure is a note in Details, not a doubt about the working count
        assert r["status"] == ("UNVERIFIED" if unverified else "AMBIGUOUS" if set(r["reasons"]) - {"largest_unresolved"}
                               else "PRIMARY") \
            or r["status"] == "NONE"
        # round 7: the reading's own commitment condition (F3) or the two Q1 sources (F4) go first
        assert r["pending"] in (None, "zone visit", "closed break", "retest close") \
            or str(r["pending"]).startswith(("commitment", "Trend: EW"))
    if "1D" in got and got["1H"]["context"]:
        assert got["1H"]["context"]["timeframe"] == "1D"


def test_readings_map_to_the_contract():
    from atp_private.amw_a1.readings import to_readings
    C = NS(ChartReading=lambda **k: NS(**k), CountLabel=lambda **k: NS(**k), KeyPoint=lambda **k: NS(**k))
    r = {"status": "AMBIGUOUS", "trend": "up", "larger": {"pattern": "zigzag", "direction": "down"},
         "wave": {"label": "C", "state": "complete_or_extending", "pattern": "zigzag", "b_pct": None},
         "labels": [{"t": 1_700_000_000, "price": 10.0, "label": "A", "degree": 0}], "invalidation": 9.0,
         "next": [11.0, 12.0, 13.0], "deciding_level": 10.5, "alternate": {"pattern": "flat", "b_pct": 80.0},
         "reasons": ["complete_or_extending"], "key_highs": [], "key_lows": [{"t": 1_700_000_000, "price": 9.5}],
         "context": {"timeframe": "1D", "pattern": "flat", "leg": "B"}, "pending": "zone visit"}
    (got,) = to_readings({"1H": r, "9X": r}, C, A.TO_ATP)
    assert (got.timeframe, got.status, got.trend, got.next_levels, got.context_timeframe) == \
        ("1h", "AMBIGUOUS", "up", (11.0, 12.0), "1d")
    assert got.labels[0].at == datetime.fromtimestamp(1_700_000_000, UTC) and got.alternate_b_pct == 80.0


def test_readings_map_range_and_the_unresolved_largest_where_atp_knows_them():
    """Owner G0 round 4 fixes 1-2: "range" and the unresolved legs reach an ATP contract that has them; an older
    contract gets neither (and no reason id it does not know), so the reading itself is never refused."""
    from atp_private.amw_a1.readings import to_readings
    r = {"status": "AMBIGUOUS", "trend": "range", "wave": {}, "labels": [], "next": [], "key_highs": [], "key_lows": [],
         "reasons": ["margin", "largest_unresolved"],
         "unresolved": {"pattern": "flat", "direction": "up", "legs": ["Leg B: 5 waves, needs 3"]}}

    class New:
        READING_TRENDS = ("up", "down", "range")
        READING_REASONS = ("margin", "largest_unresolved")

        class ChartReading(NS):
            __dataclass_fields__ = {"unresolved_pattern": None}
        CountLabel = KeyPoint = NS

    class Old:
        READING_TRENDS = ("up", "down")
        READING_REASONS = ("margin",)
        ChartReading = CountLabel = KeyPoint = NS
    (got,) = to_readings({"1H": r}, New, A.TO_ATP)
    assert (got.trend, got.unresolved_pattern, got.unresolved_direction, got.unresolved_legs, got.reasons) == \
        ("range", "flat", "up", ("Leg B: 5 waves, needs 3",), ("margin", "largest_unresolved"))
    (old,) = to_readings({"1H": r}, Old, A.TO_ATP)
    assert (old.trend, old.reasons, hasattr(old, "unresolved_pattern")) == (None, ("margin",), False)


def test_readings_map_the_trade_side_plan_where_atp_knows_it():
    """Owner G0 round 5 fixes 1-2: the count's own invalidation and the new move reach an ATP contract with the fields;
    an older contract gets neither."""
    from atp_private.amw_a1.readings import to_readings
    r = {"status": "AMBIGUOUS", "trend": "up", "wave": {}, "labels": [], "next": [], "key_highs": [], "key_lows": [],
         "reasons": [], "invalidation": 1.0, "count_invalidation": 2.0,
         "new_move": {"direction": "up", "wave": "4", "pattern": "impulse", "timeframe": "1H",
                      "legs": ["1 at 1.50", "2 at 1.20 (PR 0.60 of 1, TR 0.50)"]}}

    class New:
        class ChartReading(NS):
            __dataclass_fields__ = {"count_invalidation": None, "move_wave": None}
        CountLabel = KeyPoint = NS

    class Old:
        ChartReading = CountLabel = KeyPoint = NS
    (got,) = to_readings({"1H": r}, New, A.TO_ATP)
    assert (got.invalidation, got.count_invalidation, got.move_direction, got.move_wave, got.move_pattern,
            got.move_timeframe, len(got.move_legs)) == (1.0, 2.0, "up", "4", "impulse", A.TO_ATP["1H"], 2)
    (old,) = to_readings({"1H": r}, Old, A.TO_ATP)
    assert not hasattr(old, "count_invalidation") and not hasattr(old, "move_wave")


def test_readings_map_the_new_move_points_where_atp_draws_them():
    """Owner G0 round 6 fix 2: the new move's pivots go to an ATP contract with `move_points` as degree-1 labels."""
    from atp_private.amw_a1.readings import to_readings
    r = {"status": "PRIMARY", "trend": "up", "wave": {}, "labels": [], "next": [], "key_highs": [], "key_lows": [],
         "reasons": [], "new_move": {"direction": "up", "wave": "3", "pattern": "impulse", "timeframe": "1H", "legs": []},
         "move_points": [{"t": 1_800_000_000, "price": 1.5, "label": "1"}, {"t": 1_800_003_600, "price": 1.2, "label": "2"}]}

    class New:
        class ChartReading(NS):
            __dataclass_fields__ = {"move_wave": None, "move_points": None}
        CountLabel = KeyPoint = NS

    (got,) = to_readings({"1H": r}, New, A.TO_ATP)
    assert [(p.label, p.price, p.degree) for p in got.move_points] == [("1", 1.5, 1), ("2", 1.2, 1)]


def test_readings_map_the_engine_review_line_where_atp_knows_it():
    """AMW-SELFREVIEW: the reading's own review line reaches an ATP contract with `review_note`, cut to its size; an
    older contract gets none, and a note that is not a review line is never passed."""
    from atp_private.amw_a1.readings import to_readings
    r = {"status": "PRIMARY", "trend": "up", "wave": {}, "labels": [], "next": [], "key_highs": [], "key_lows": [],
         "reasons": [], "note": "Review: FIX - R4 pending; R9 Decides 15m"}

    class New:
        MAX_REVIEW_NOTE_CHARS = 30

        class ChartReading(NS):
            __dataclass_fields__ = {"review_note": None}
        CountLabel = KeyPoint = NS

    class Old:
        ChartReading = CountLabel = KeyPoint = NS
    (got,) = to_readings({"1H": r}, New, A.TO_ATP)
    assert got.review_note == "Review: FIX - R4 pending; R..." and len(got.review_note) == 30
    (short,) = to_readings({"1H": {**r, "note": "Review: PASS"}}, New, A.TO_ATP)
    assert short.review_note == "Review: PASS"
    (other,) = to_readings({"1H": {**r, "note": "some other note"}}, New, A.TO_ATP)
    assert not hasattr(other, "review_note")
    (old,) = to_readings({"1H": r}, Old, A.TO_ATP)
    assert not hasattr(old, "review_note")


def test_rev_draw_the_count_drawings_are_the_reviewed_readings_count():
    """REV-DRAW (owner 16 Dec, REV-Q1): the wave count drawn on a timeframe is the one its REVIEWED chart reading draws -
    the drawn wave line runs through the reading's degree-0 labels (after the count's origin), on that timeframe's own
    bars - never a second, unreviewed count."""
    sys.path.insert(0, os.path.join(PLUGIN, "backtest"))
    try:
        import a1_replay as R
    finally:
        sys.path.pop(0)
    rows = synthetic(12, 13)
    frames = R.frames_for(rows, R.sessions_from(rows), A.PROFILES["INTRADAY"])
    checked = 0
    for k in (330, 525, 690):
        cutoff = frames["5m"][k]["t"]
        out = A.run_child(_payload({tf: [b for b in frames[tf] if b["t"] <= cutoff][-400:] for tf in frames}, cutoff))
        for tf, r in out["readings"].items():
            waves = [i for i in out["items"] if i["tf"] == tf and i["layer"] == "Elliott Wave" and i["shape"] == "line"
                     and i.get("style") == "Elliott Wave" and i.get("label") is None]
            if not waves:
                continue
            labels = [[x["t"], round(x["price"], 6)] for x in r.get("labels") or [] if x["degree"] == 0]
            drawn = []                                   # the confirmed waves and the forming last wave (its own line)
            for w in waves:
                for t, p in w["points"]:
                    if not drawn or drawn[-1] != [int(t), round(p, 6)]:
                        drawn.append([int(t), round(p, 6)])
            assert drawn[1:] == labels, (k, tf)
            checked += 1
    assert checked >= 3


def test_rev_draw_a_point_from_a_larger_bar_goes_on_this_timeframes_bar():
    """REV-DRAW: a count point on a daily bar time is placed on the hourly bar inside that day whose high / low is
    nearest its price; a point already on a bar stays; a point with no bar inside its larger bar stays as it is."""
    from atp_private.amw_a1._child import SNAP_SECONDS, on_bars
    day = 1_000_000
    rows = [{"t": day - 7200, "high": 105.0, "low": 99.0}, {"t": day - 3600, "high": 103.0, "low": 90.0},
            {"t": day, "high": 101.0, "low": 95.0}]
    count = {"pattern": "zigzag", "anchors": [(day + 100, 90.2, 0), (day - 7200, 105.0, 1),
                                               (day - SNAP_SECONDS - 5, 50.0, 2)]}
    got = on_bars(count, rows)["anchors"]
    assert got[0] == (day - 3600, 90.2, 0)
    assert got[1] == (day - 7200, 105.0, 1)
    assert got[2] == (day - SNAP_SECONDS - 5, 50.0, 2)
    assert on_bars(None, rows) is None and on_bars(count, []) is count


def test_readings_map_the_checklist_plan_b_and_sr_notes_where_atp_knows_them():
    """AMW-CHECK: the checklist (each id once, text cut to the contract's size), plan B and the S/R notes reach an ATP
    contract with the fields; an older contract gets none of them and the reading itself stays."""
    from dataclasses import dataclass

    from atp_private.amw_a1.readings import to_readings
    items = [{"id": f"C{k}", "state": "pass", "text": "x" * (200 if k == 13 else 10)} for k in range(1, 29)]
    r = {"status": "PRIMARY", "trend": "up", "wave": {}, "labels": [], "next": [], "key_highs": [], "key_lows": [],
         "reasons": [], "checklist": items + [{"id": "C1", "state": "fail", "text": "again"}],
         "plan_b": {"setup": "S6", "side": "down", "state": "WAIT", "trigger": 990.0, "invalidation": 1040.0,
                    "projections": [960.0, 950.0, 940.0, 930.0], "missing": ["no closed bar beyond the setup level yet"],
                    "horizon": {"fit": "UNKNOWN"}},
         "sr_levels": [{"kind": "resistance", "price": 1000.0, "touches": 2,
                        "note": "was resistance; with the area; with the REZ"},
                       {"kind": "support", "price": 900.0, "touches": 1, "note": None}]}

    @dataclass(frozen=True)
    class SRLevel:
        kind: str
        price: float
        touches: int
        note: str | None = None

    class New:
        MAX_CHECK_TEXT_CHARS = 160
        MAX_PLAN_B_PROJECTIONS = 3
        MAX_SR_NOTE_CHARS = 40
        ChecklistItem = PlanB = NS

        class ChartReading(NS):
            __dataclass_fields__ = {"checklist": None, "plan_b": None, "sr_levels": None}
        CountLabel = KeyPoint = NS
    New.SRLevel = SRLevel

    class Old:
        ChartReading = CountLabel = KeyPoint = NS
    (got,) = to_readings({"1H": r}, New, A.TO_ATP)
    assert [x.id for x in got.checklist] == [f"C{k}" for k in range(1, 29)] and got.checklist[0].state == "pass"
    assert len(got.checklist[12].text) == 160 and got.checklist[12].text.endswith("...")
    pb = got.plan_b
    assert (pb.setup, pb.side, pb.state, pb.trigger, pb.invalidation, pb.projections, pb.missing) == \
        ("S6", "down", "WAIT", 990.0, 1040.0, (960.0, 950.0, 940.0), ("no closed bar beyond the setup level yet",))
    assert [x.note for x in got.sr_levels] == ["was resistance; with the area", None]
    (old,) = to_readings({"1H": r}, Old, A.TO_ATP)
    assert not hasattr(old, "checklist") and not hasattr(old, "plan_b")
