"""TG-READ (0.34.0): the forming wave's start on a smaller chart's own extreme (TG-Q2); a support and a resistance
whenever a confirmed swing lies on that side (TG-Q3). Synthetic bars only."""
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import ew_chart_reading as CR  # noqa: E402
import ew_classic as EC  # noqa: E402
from ew_types import Policy  # noqa: E402


def _rows(highs):
    return [{"t": i, "open": h - 1, "high": h, "low": h - 2, "close": h - 1} for i, h in enumerate(highs, start=1)]


def test_own_start_keeps_a_bar_that_holds_the_price():
    rows = _rows([10, 12, 15, 13, 11])
    r = {"move_points": [{"t": 1, "price": 8.0}, {"t": 2, "price": 9.0}, {"t": 3, "price": 15.0}, {"t": 5, "price": 9.0}]}
    assert CR.own_start(rows, r, 3, 15.0, -1) == (3, 15.0)


def test_own_start_moves_to_this_charts_own_extreme_inside_the_move():
    rows = _rows([10, 12, 13, 14, 16, 12, 11])          # the larger chart said 15 at t3; this chart's top is 16 at t5
    r = {"move_points": [{"t": 1, "price": 8.0}, {"t": 2, "price": 9.0}, {"t": 3, "price": 15.0}, {"t": 7, "price": 9.0}]}
    assert CR.own_start(rows, r, 3, 15.0, -1) == (5, 16.0)


def test_own_start_never_looks_before_the_moves_previous_point_or_without_one():
    rows = _rows([20, 12, 13, 14, 12, 11])               # 20 at t1 lies before the previous point (t2): never chosen
    r = {"move_points": [{"t": 1, "price": 8.0}, {"t": 2, "price": 9.0}, {"t": 3, "price": 15.0}, {"t": 6, "price": 9.0}]}
    assert CR.own_start(rows, r, 3, 15.0, -1) == (4, 14.0)
    assert CR.own_start(rows, {"move_points": []}, 3, 15.0, -1) == (3, 15.0)


def test_a_side_with_no_level_in_range_shows_its_nearest_level_beyond():
    pol = Policy(sr_min_touches=1)
    sw = [SimpleNamespace(price=p) for p in (90.0, 95.0, 101.0, 103.0)]
    got = EC.levels(sw, 100.0, {"low": 98.0, "high": 104.0}, pol)
    kinds = {x["kind"] for x in got}
    assert kinds == {"support", "resistance"} and 95.0 in [x["price"] for x in got] and 90.0 not in [x["price"] for x in got]
    assert len(got) <= int(pol.sr_max_levels)


def test_levels_inside_the_range_are_unchanged():
    pol = Policy(sr_min_touches=1)
    sw = [SimpleNamespace(price=p) for p in (99.0, 101.0, 102.0)]
    got = EC.levels(sw, 100.0, {"low": 98.0, "high": 104.0}, pol)
    assert [x["price"] for x in got] == [102.0, 101.0, 99.0]
