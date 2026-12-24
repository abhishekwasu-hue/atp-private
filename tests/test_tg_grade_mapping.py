"""TG-GRADE (order 14): the chart reading's grade -> ATP's contract (GradePlan / GradeZone / tree_line / pivot_id) only
where ATP's contract has the fields; an older contract gets the reading as before. ATP_BACKEND gives the contract."""
import os
import sys

import pytest

from atp_private.amw_a1 import readings as R

READING = {
    "status": "PRIMARY", "labels": [{"t": 1_900_000_000, "price": 100.0, "label": "c?", "degree": 2, "pivot_id": "p7"}],
    "grade": {"tree_line": "D: 4? of a leading diagonal · 1h: (y)? of 4",
              "zones": {"15m": [{"kind": "demand", "low": 101.0, "high": 103.0, "strength": "strong"}]},
              "confluence": "Area 100.00-104.00 = Y = 1 W",
              "review": {"result": "PASS", "fixed": [], "unverified": []},
              "settings_used": {"typical_move_points": {"value": 150.0, "provisional": True}},
              "plan": {"timeframe": "15m", "side": "long", "state": "WATCH",
                       "area": {"low": 100.0, "high": 104.0, "line": "Y = 1 W"},
                       "context_area": {"low": 80.0, "high": 84.0, "timeframe": "1D"},
                       "trigger": {"price": 104.0, "rule": "a 15m candle closes beyond the previous high", "planned": True},
                       "entry": {"price": 104.0, "rule": "the next bar's open", "planned": True},
                       "sl": {"price": 100.0, "points": 4.0}, "invalid": 90.0,
                       "t1": {"formula": "5 = 1", "price": 130.0, "points_from_entry": 26.0},
                       "horizon_verdict": {"verdict": "context, not a trade", "reason": "T1 beyond the typical move"},
                       "option": {"structure": "bull put spread", "sold_strike": 95, "bought_strike": None,
                                  "credit": "chain not given"},
                       "missing": ["price has not reached the area"],
                       "cases": [{"case": "complete at its extreme so far", "at": 106.0, "formula": "0.236 of 3",
                                  "t1": {"formula": "5 = 1", "price": 132.0}}]}}}


@pytest.fixture(scope="module")
def contract():
    root = os.environ.get("ATP_BACKEND")
    if not root:
        pytest.skip("ATP_BACKEND not set: ATP's backend (the provider contract) is needed")
    sys.path.insert(0, root)
    from app.engine_provider import contract
    if not hasattr(contract, "GradePlan"):
        pytest.skip("this ATP contract has no TG-GRADE fields")
    return contract


def test_the_grade_reaches_atps_contract(contract):
    got = R.to_readings({"15m": READING}, contract, {"15m": "15m", "1D": "1d"})
    r = got[0]
    assert r.tree_line.startswith("D: 4?") and r.labels[0].degree == 2 and r.labels[0].pivot_id == "p7"
    g = r.grade
    assert (g.side, g.state, g.area_low, g.context_timeframe, g.entry_price) == ("up", "WATCH", 100.0, "1d", None)
    assert [(t.name, t.formula, t.points) for t in g.targets] == [("T1", "5 = 1", 26.0)]
    assert g.option_sold_strike == 95.0 and g.settings[0].provisional
    assert g.cases[0].endswith("T1 132.00 - 5 = 1")
    assert [(z.kind, z.low) for z in r.zones] == [("demand", 101.0)]


def test_another_timeframe_gets_the_tree_and_its_zones_but_no_plan(contract):
    r = R.to_readings({"1H": READING}, contract, {"1H": "1h"})[0]
    assert r.grade is None and r.tree_line and r.zones == ()


def test_an_older_contract_gets_no_grade_fields():
    class Old:
        class ChartReading:
            __dataclass_fields__ = {"status": None}
    assert R.grade_extra(READING, Old, {"status": None}, "15m", {}) == {}
