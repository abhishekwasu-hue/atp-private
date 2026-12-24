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
    got = levels(sw, 1050.0, RNG, Policy(sr_min_touches=2))      # tolerance 0.1 % of 1,050 = 1.05 points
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
    got = classic([piv(2, 100.0, LOW), late], rows, RNG, Policy(sr_min_touches=1))["sr_levels"]   # one swing per level here: the confirmation is tested
    assert [x["touches"] for x in got] == [1]                     # the swing confirmed after the last bar is not counted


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


def _zero(*pts):
    return [{"t": t, "price": p, "label": n, "degree": 0} for t, p, n in pts]


def test_inner_labels_complete_legs_only_exact_ends():
    a = [(0, 100.0), (10, 110.0), (20, 104.0), (30, 120.0)]
    count = {"anchors": a, "complete": False, "subdivisions": [
        {"pattern": "impulse", "anchors": [(0, 100.0), (2, 104.0), (4, 102.0), (6, 107.0), (8, 105.0), (10, 110.0)]},
        {"pattern": "zigzag", "anchors": [(10, 110.0), (12, 106.0), (14, 108.0), (19, 104.0)]},   # ends off the anchor
        {"pattern": "impulse", "anchors": [(20, 104.0), (22, 108.0), (24, 106.0), (30, 120.0)]}]}  # forming leg
    r = {"labels": _zero((10, 110.0, "1"), (20, 104.0, "2"), (30, 120.0, "3"))}
    out = CR.inner_labels(count, r)
    assert [x["label"] for x in out] == ["(i)", "(ii)", "(iii)", "(iv)", "(v)"]
    assert {x["g"] for x in out} == {100} and all(x["degree"] == 1 and x["kind"] == "inner" for x in out)
    assert out[-1]["beside"] == "1" and "beside" not in out[0]
    assert CR.inner_labels({"anchors": a, "subdivisions": "UNVERIFIED"}, r) == []


def test_provisional_labels_only_after_a_question_wave(monkeypatch):
    import ew_topdown as TD
    rows = [{"t": 1000 + i * 60, "open": 100, "high": 101 + (i == 5) * 9, "low": 99 - (i == 3) * 9, "close": 100}
            for i in range(10)]
    labels = _zero((1060, 95.0, "A"), (1180, 90.0, "B"), (1300, 110.0, "C?"))
    r = {"wave": {"state": "complete_or_extending"}, "labels": labels}
    ctx = {"rows_of": {"1H": rows}, "live_of": {}, "policy": P}
    seen = {}
    monkeypatch.setattr(TD, "after_count", lambda rows, policy, t0, d: seen.update(t0=t0, d=d) or {"x": 1})
    monkeypatch.setattr(CR, "new_move", lambda after, rows, q1: {
        "_anchors": [(1300, 110.0), (1420, 101.0), (1600, 106.0)], "_names": ["0", "A", "B"]})
    out = CR.provisional_labels(r, "1H", ctx)
    assert seen == {"t0": 1300, "d": -1}
    assert [x["label"] for x in out] == ["A?", "B?"] and all(x["kind"] == "provisional" for x in out)
    assert out[-1]["t"] == 1540 and out[-1]["t_live"] == 1600           # capped at the last bar
    assert CR.provisional_labels({**r, "new_move": {"w": 1}}, "1H", ctx) == []   # R11 already counts it
    assert CR.provisional_labels({**r, "wave": {"state": "complete"}}, "1H", ctx) == []


def test_fit_drops_inner_legs_earliest_first():
    base = [{"g": 0}] * 16
    extra = [{"g": 100, "kind": "inner"}] * 3 + [{"g": 101, "kind": "inner"}] * 3 + [{"g": 200, "kind": "provisional"}]
    out = CR._fit(base, extra, 20)
    assert [x["g"] for x in out] == [101, 101, 101, 200]
    assert CR._fit(base * 2, extra, 20) == []
