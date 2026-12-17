"""AMW-PARITY in the provider bridge (owner decisions PAR-D1 / D3 / D4):

- PAR-D1: the plan-only drawing (`_child.plan_items`) holds only the reading's count labels, the plan area, the
  invalidation and the deciding level (owner: no structure marks - no HH / HL / LH / LL or swing marks, no fresh zones,
  REZ box or next levels; no price in a level's text, nothing outside the relevance range; a level's tag never starts on
  a count label); the provider uses it only with the user's setting {"drawables": "plan"};
- PAR-D3 / D4: the plan READY on the newest closed trigger bar is a signal of its own model only with the user's setting
  {"plan_signals": true}; the user's RSI period / timeframe and relevance settings reach the reading.
Synthetic values only."""
from types import SimpleNamespace as NS

import pytest

from atp_private import amw_a1 as A
from atp_private.amw_a1 import _child
from atp_private.amw_a1 import drawables as D
from test_amw_a1_provider import _payload, frames5  # noqa: F401  (fixture)

PLAN = {"side": "up", "timeframe": "15m", "trigger_timeframe": "5m", "trigger_t": 1000, "invalid": 90.0,
        "area": {"side": "demand", "low": 100.0, "high": 110.0}, "weakening": {"divergence": True},
        "rez": {"side": 1, "low": 101.0, "high": 104.0, "formed": 500, "tf": "5m"},
        "zones": {"15m": [{"side": 1, "low": 101.0, "high": 104.0, "formed": 500},
                          {"side": -1, "low": 130.0, "high": 133.0, "formed": 600}]},
        "relevance": {"low": 80.0, "high": 140.0}, "q4": {"status": "READY", "text": "READY: ..."}}


def _bars(ts):
    return lambda rows, cutoff: [NS(t=t) for t in ts]


def test_plan_items_draw_only_the_plan():
    readings = {"15m": {"labels": [{"t": 600, "price": 120.0, "label": "B", "degree": 0},
                                   {"t": 800, "price": 100.5, "label": "C?", "degree": 0}],
                        "area": PLAN["area"], "invalidation": 90.0, "deciding_level": 120.0, "next": [125.0, 128.0, 131.0]}}
    items = _child.plan_items(readings, PLAN, {"15m": [1]}, 1000, _bars([300, 600, 800, 900, 1000]))
    labels = [i for i in items if i["shape"] == "label"]
    zones = [i for i in items if i["shape"] == "zone"]
    lines = [i for i in items if i["shape"] == "line"]
    assert [i["label"] for i in labels] == ["B", "C?"]
    assert [i["label"] for i in zones] == ["Demand area"]                     # no REZ box, no fresh zones
    assert [i["label"] for i in lines] == ["Invalid", "Decides"]               # no next levels
    assert all(i["points"][0][0] == 900 for i in lines)                         # tags start after the newest label (t 800)
    assert all(not any(ch.isdigit() for ch in i["label"] or "") for i in zones + lines)
    same = dict(readings["15m"], deciding_level=90.0)                                         # = the invalidation
    lines = [i for i in _child.plan_items({"15m": same}, PLAN, {"15m": [1]}, 1000, _bars([300, 1000]))
             if i["shape"] == "line"]
    assert [i["label"] for i in lines] == ["Invalid"]
    far = dict(readings["15m"], deciding_level=200.0)                                         # out of the relevance range
    assert [i["label"] for i in _child.plan_items({"15m": far}, PLAN, {"15m": [1]}, 1000, _bars([300, 1000]))
            if i["shape"] == "line"] == ["Invalid"]
    concepts = {D.concept_of(i) for i in items}
    assert concepts <= {"wave", "zone_demand", "zone_supply"}
    assert all(i["tf"] == "15m" and all(t <= 1000 for t, _ in i["points"]) for i in items)


STRUCTURE = {"HH", "HL", "LH", "LL", "EQH", "EQL", "SH", "SL", "BOS", "CHOCH", "MSS"}


def _no_structure_tags(items):
    for i in items:
        word = str(i.get("label") or "").strip("()?[] ").upper()
        assert word not in STRUCTURE and not word.startswith("SWING"), i
        assert i.get("layer") != "Market Structure", i
        assert i.get("shape") in {"label", "zone", "line"}, i


def test_plan_items_never_carry_structure_tags():
    marks = [{"t": 300 + k, "price": 100.0 + k, "label": w, "degree": 0}
             for k, w in enumerate(["HH", "HL", "LH", "LL", "(HH)", "Swing high", "swing low", "SL"])]
    readings = {"15m": {"labels": marks + [{"t": 800, "price": 100.5, "label": "C", "degree": 0}],
                        "area": PLAN["area"], "invalidation": 90.0, "deciding_level": 120.0}}
    items = _child.plan_items(readings, PLAN, {"15m": [1]}, 1000, _bars([300, 1000]))
    _no_structure_tags(items)
    assert [i["label"] for i in items if i["shape"] == "label"] == ["C"]


def test_reading_data_carries_only_the_users_own_settings():
    got = _child.reading_data({"ew_policy": {"x": 1}}, {"rsi_period": 9, "rsi_tf": "5m", "relevance_pct": 1.5,
                                                         "relevance_multiplier": None})
    assert got["ew_policy"] == {"x": 1, "plan_rsi_period": 9, "plan_rsi_timeframe": "5m", "relevance_pct": 1.5}
    assert "plan_rsi_period" not in _child.reading_data({}, {"rsi_period": None})["ew_policy"]


class _C:
    Signal = staticmethod(lambda **k: NS(**k))
    PriceRange = staticmethod(lambda lo, hi: (lo, hi))


def _structure(**k):
    return NS(**k)


def test_the_plan_signal_needs_the_users_setting_and_a_ready_plan_on_the_newest_trigger_bar():
    req = NS(settings={"plan_signals": True}, as_of="AS_OF")
    out = {"plan": PLAN}
    got = A.plan_signals(out, {"as_of": 1000}, req, _C, _structure, "5m")
    assert len(got) == 1
    s = got[0]
    assert (s.model_id, s.side, s.entry_zone, s.invalidation, s.timeframe) == (A.PLAN_MODEL_ID, "buyer", (101.0, 104.0),
                                                                                90.0, "5m")
    assert s.card.setup == "trend_continuation" and s.card.evidence == ("bullish_divergence",)
    assert A.plan_signals(out, {"as_of": 1000}, NS(settings={}, as_of="x"), _C, _structure, "5m") == ()
    assert A.plan_signals(out, {"as_of": 999}, req, _C, _structure, "5m") == ()                  # an older bar
    wait = {"plan": dict(PLAN, q4={"status": "WAIT"})}
    assert A.plan_signals(wait, {"as_of": 1000}, req, _C, _structure, "5m") == ()
    no_rez = {"plan": dict(PLAN, rez=None)}
    assert A.plan_signals(no_rez, {"as_of": 1000}, req, _C, _structure, "5m")[0].entry_zone == (100.0, 110.0)


def test_the_relevance_settings_reach_the_child():
    req = NS(settings={"relevance_pct": 1.0}, frames={}, symbol="SYN", as_of=NS(timestamp=lambda: 1.0))
    got = A.child_request(req)
    assert got["relevance_pct"] == 1.0 and got["relevance_multiplier"] is None


def test_the_child_returns_the_plan_and_its_plan_only_items(frames5):  # noqa: F811
    cutoff = frames5["5m"][-1]["t"]
    out = A.run_child(_payload(frames5, cutoff))
    assert "plan" in out and "plan_items" in out
    _no_structure_tags(out["plan_items"])
    for i in out["plan_items"]:
        assert D.concept_of(i) in ("wave", "zone_demand", "zone_supply"), i
        assert all(t <= cutoff for t, _ in i["points"])
    for r in (out.get("readings") or {}).values():
        assert r.get("trend") != "range"



def test_reading_data_carries_the_owners_horizon_only_when_set():
    """AMW-CHECK C21: the owner's horizon in bars reaches the engine policy (information only); unset or invalid -> none."""
    assert _child.reading_data({}, {"horizon_bars": 12})["ew_policy"] == {"horizon_bars": 12}
    for bad in (None, 0, -3, True, "12"):
        assert "horizon_bars" not in _child.reading_data({}, {"horizon_bars": bad})["ew_policy"]
