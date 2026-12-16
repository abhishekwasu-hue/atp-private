"""AMW-MAP (owner 16 Dec): classic support / resistance and trend lines (prompt v2.9 8f / 8c, ew_classic) and the
trade map (ew_chart_reading.trade_map). Made-up bars only."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import ew_chart_reading as CR  # noqa: E402
from ew_classic import classic, levels, trend_lines  # noqa: E402
from ew_types import HIGH, LOW, Pivot, Policy  # noqa: E402

P = Policy()
RNG = {"low": 0.0, "high": 1e9}


def piv(idx, price, kind):
    return Pivot(idx=idx, t=1000 + idx * 60, known=1000 + idx * 60, price=price, kind=kind, degree="middle")


def bars(lows_highs):
    return [{"t": 1000 + i * 60, "open": (lo + hi) / 2, "high": hi, "low": lo, "close": (lo + hi) / 2}
            for i, (lo, hi) in enumerate(lows_highs)]


def test_levels_group_swings_within_the_tolerance_and_count_touches():
    sw = [piv(1, 1000.0, LOW), piv(5, 1000.5, LOW), piv(9, 1000.2, LOW), piv(3, 1100.0, HIGH), piv(7, 1100.8, HIGH),
          piv(11, 1200.0, HIGH)]
    got = levels(sw, 1050.0, RNG, P)                              # tolerance 0.1 % of 1,050 = 1.05 points
    assert {"kind": "support", "price": 1000.23, "touches": 3} in got
    assert {"kind": "resistance", "price": 1100.4, "touches": 2} in got
    assert all(x["price"] != 1200.0 for x in got)                 # one swing is not a level (sr_min_touches 2)


def test_levels_keep_the_nearest_each_side_and_respect_the_range_and_the_cap():
    sw = [piv(i, p, LOW) for i, p in enumerate((900, 900.3, 950, 950.2, 980, 980.1))] + \
         [piv(10 + i, p, HIGH) for i, p in enumerate((1020, 1020.4, 1300, 1300.1))]
    got = levels(sw, 1000.0, {"low": 940.0, "high": 1100.0}, P)
    assert [x["price"] for x in got] == [1020.2, 980.05, 950.1]   # 900 and 1,300 are outside the range
    assert len(levels(sw, 1000.0, RNG, Policy(sr_max_levels=2))) == 2


def test_an_up_trend_line_through_rising_lows_with_a_third_touch_is_valid_and_extends_right():
    rows = bars([(100 + i + (0 if i in (0, 10, 20) else 2), 110 + i) for i in range(30)])   # lows on / above 100 + i
    for r in rows:
        r["close"] = r["low"] + 4
    sw = [piv(0, 100.0, LOW), piv(10, 110.0, LOW), piv(20, 120.0, LOW), piv(5, 115.0, HIGH), piv(15, 125.0, HIGH)]
    got = trend_lines(sw, rows, RNG, P)
    lower = [x for x in got if x["kind"] in ("up", "channel_lower")]
    assert lower and lower[0]["touches"] == 3 and lower[0]["valid"] is True
    assert lower[0]["value_last"] == 129.0                       # extended to the last bar (100 + 29)


def test_a_line_a_close_has_crossed_after_its_last_touch_is_not_drawn():
    rows = bars([(100 + i, 110 + i) for i in range(20)])
    for r in rows:
        r["close"] = r["low"] + 4
    rows[-1].update(low=90.0, close=95.0)                         # the newest close is far below the up line
    sw = [piv(0, 100.0, LOW), piv(10, 110.0, LOW), piv(5, 112.0, HIGH)]
    assert all(x["kind"] not in ("up", "channel_lower") for x in trend_lines(sw, rows, RNG, P))


def test_classic_uses_only_swings_confirmed_by_the_last_closed_bar():
    rows = bars([(100, 110)] * 10)
    late = Pivot(idx=8, t=1000 + 8 * 60, known=1000 + 60 * 60, price=100.0, kind=LOW, degree="middle")
    assert classic([piv(2, 100.0, LOW), late], rows, RNG, P)["sr_levels"] == []   # one confirmed touch only


def test_the_trade_map_follows_the_method_order_from_the_plan():
    r = {"wave": {"label": "4", "state": "forming", "pattern": "impulse"},
         "plan": {"side": "down", "area": {"low": 25571.0, "high": 25606.0}, "rez": None, "in_area": True,
                  "weakening": {"pattern": True, "divergence": None, "slower": False}, "commitment": {"seen": False},
                  "q4": {"status": "WAIT", "text": "WAIT: correction not slower than the leg it corrects"}}}
    m = CR.trade_map(r)
    assert [x["step"] for x in m] == ["Trend", "Wave", "Side", "Area", "Weakening", "Commitment", "Decision"]
    assert m[1]["text"] == "Wave 4 forming: then wave 5"
    assert m[3] == {"step": "Area", "ok": True, "text": "Area 25,571-25,606: price reached it"}
    assert m[4]["ok"] is False and m[5]["ok"] is False and m[6]["ok"] is False
    words = " ".join(x["text"].lower() for x in m)
    assert not any(w in words.split() for w in ("buy", "sell", "target", "stop", "stop-loss"))


def test_the_trade_map_says_complete_or_extending_with_the_deciding_level_and_no_plan():
    m = CR.trade_map({"trend": "up", "wave": {"label": "Y", "state": "complete_or_extending"}, "deciding_level": 26151.0})
    assert m[1]["text"] == "Wave Y complete or extending (decides 26,151)"
    assert m[-1] == {"step": "Decision", "ok": False, "text": "No plan: no trend side read"}
