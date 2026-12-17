"""AMW-CHECK (owner order 17 Dec, CHK-Q1..Q3): the engine checklist C1-C28 and the items built for it - C17 never at a
breakout, C2 cannot read, C18 plan B through the book setups, C21 horizon, C24 role reversal and confluence notes, C20
projection clusters, the per-read checklist. Made-up neutral numbers only (no market data, no book or prompt text)."""
import os
import sys
import unittest
from types import SimpleNamespace as NS
from typing import ClassVar

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
sys.path.insert(0, os.path.dirname(__file__))

import ew_chart_reading as CR
import ew_check as CK
import ew_plan as EP
from ew_types import Policy

P = Policy()


def bar(t, o, h, lo, c):
    return NS(t=t, open=o, high=h, low=lo, close=c)


class C17NeverAtABreakout(unittest.TestCase):
    """Plan A is READY only after the correction came INTO the area: a decisive candle beyond a level without that
    correction is never a commitment candle (P6 needs the band reached after the corrected leg's end, P7 needs price in
    the area), and a close beyond the corrected leg's end is a new extreme of that leg, not a correction."""
    BAND: ClassVar[dict] = {"low": 100.0, "high": 110.0}
    WEAK: ClassVar[dict] = {"pattern": True, "divergence": None, "slower": True}

    def test_a_breakout_candle_without_the_correction_into_the_area_is_not_ready(self):
        rows = [bar(5, 118, 121, 116, 120), bar(6, 120, 124, 119, 123), bar(7, 123, 140, 122.5, 139.5)]
        commit = EP.commitment(1, self.BAND, rows, 4, P)
        self.assertFalse(commit["reached"])
        self.assertFalse(commit["seen"])                        # decisive, out of the band - but no correction into it
        got = EP.q4(1, False, self.WEAK, commit, False)
        self.assertEqual(got["status"], "WAIT")
        self.assertEqual(got["missing"][0], "price has not reached the area")

    def test_a_touch_before_the_corrected_leg_ended_does_not_count(self):
        rows = [bar(3, 106, 107, 104, 105), bar(5, 118, 121, 116, 120), bar(7, 123, 140, 122.5, 139.5)]
        self.assertFalse(EP.commitment(1, self.BAND, rows, 4, P)["seen"])       # bar 3 is before the leg's end (4)
        self.assertTrue(EP.commitment(1, self.BAND, rows, 2, P)["reached"])

    def test_the_down_side_mirrors(self):
        rows = [bar(5, 92, 94, 89, 90), bar(6, 90, 91, 70, 70.5)]
        commit = EP.commitment(-1, self.BAND, rows, 4, P)
        self.assertFalse(commit["seen"])
        self.assertEqual(EP.q4(-1, False, self.WEAK, commit, False)["status"], "WAIT")

    def test_a_close_beyond_the_legs_end_moves_the_leg_and_leaves_no_correction(self):
        anchors = [(1, 100.0), (4, 150.0)]
        rows = [bar(t, 100 + 10 * t, 102 + 10 * t, 99 + 10 * t, 101 + 10 * t) for t in range(1, 5)] + \
            [bar(5, 140, 141, 128, 130), bar(6, 130, 175, 129, 174)]            # a correction, then a breakout bar
        leg = EP.leg_times(1, CR.trend_leg(1, anchors, rows), anchors, rows)
        self.assertEqual((leg["end"], leg["end_t"]), (175.0, 6))               # the leg runs to the breakout's high
        self.assertIsNone(EP.correction(1, leg, rows))                         # nothing has come back into an area


def _read(reasons=(), *, top="1H", q4=None):
    plan = {"side": "up", "q4": q4 or {"status": "READY", "missing": [], "text": "READY: x"}, "commitment": {}}
    r = {"_anchors": [(1, 1.0), (2, 2.0)], "labels": [{"t": 1}], "reasons": list(reasons), "plan": plan}
    read = {"1H": dict(r) if top == "1H" else {"labels": [], "plan": plan}, "15m": dict(r, _anchors=None)}
    rows = [{"t": t * 3600, "open": 1, "high": 1, "low": 1, "close": 1} for t in range(5)]
    small = [{"t": t * 900, "open": 1, "high": 1, "low": 1, "close": 1} for t in range(5)]
    return read, {"order": ["1H", "15m"], "rows_of": {"1H": rows, "15m": small}}


class C2CannotRead(unittest.TestCase):
    def test_a_readable_larger_degree_changes_nothing(self):
        read, ctx = _read()
        self.assertIsNone(CK.apply_cannot_read(read, ctx))
        self.assertEqual(read["1H"]["plan"]["q4"]["status"], "READY")
        self.assertIsNone(read["15m"]["cannot_read"])

    def test_an_origin_not_visible_says_cannot_read_and_waits_naming_it(self):
        read, ctx = _read(["origin_not_visible"], q4={"status": "WAIT", "missing": ["no area"], "text": "WAIT: no area"})
        self.assertEqual(CK.apply_cannot_read(read, ctx), "cannot read: the count's origin is not visible on the bars")
        q = read["15m"]["plan"]["q4"]
        self.assertEqual(q["status"], "WAIT")
        self.assertEqual(q["missing"], ["no area",
                                        "larger degree not decided: the count's origin is not visible on the bars"])
        self.assertEqual(read["15m"]["commitment"], q["text"])
        self.assertTrue(all(r["cannot_read"].startswith("cannot read: ") for r in read.values()))

    def test_a_ready_plan_becomes_wait(self):
        read, ctx = _read(["origin_not_visible"])
        CK.apply_cannot_read(read, ctx)
        self.assertEqual(read["1H"]["plan"]["q4"]["status"], "WAIT")

    def test_no_structure_on_the_highest_timeframe(self):
        read, ctx = _read(top="15m")
        read["15m"]["_anchors"] = [(1, 1.0), (2, 2.0)]
        self.assertEqual(CK.apply_cannot_read(read, ctx), "cannot read: no complete structure on the 1H bars")
        read, ctx = _read(top="15m")
        self.assertEqual(CK.cannot_read(read, ctx), "no complete structure on any timeframe")

    def test_a_plan_that_already_ended_stays_ended(self):
        read, ctx = _read(["origin_not_visible"], q4={"status": "NO_TRADE", "missing": ["x"], "text": "NO TRADE"})
        CK.apply_cannot_read(read, ctx)
        self.assertEqual(read["1H"]["plan"]["q4"]["status"], "NO_TRADE")


def _setup(sid, side, state, trig, inval, targets):
    return {"id": sid, "side": side, "state": state, "trigger_level": trig, "invalidation_level": inval,
            "targets": targets, "plan": "PRIMARY"}


class C18PlanB(unittest.TestCase):
    """Q1 up: the daily correction runs down; the plan-A (buyer) area sits below price at 900-920."""
    PLAN: ClassVar[dict] = {"side": "up", "area": {"low": 900.0, "high": 920.0}, "in_area": False}
    CTX: ClassVar[dict] = {"live_of": {"1H": [{"t": 1, "open": 1000, "high": 1001, "low": 999, "close": 1000.0}]}}

    def test_a_book_setup_on_the_correction_side_is_plan_b_with_projections_inside_the_area(self):
        found = [_setup("S6", "SHORT", "TRIGGERED", 990.0, 1040.0, [960.0, 915.0, 905.0, 880.0, 1100.0])]
        got = CK.plan_b("1H", self.PLAN, self.CTX, found=found)
        self.assertEqual(got, {"setup": "S6", "side": "down", "state": "READY", "trigger": 990.0,
                               "invalidation": 1040.0, "projections": [960.0, 915.0, 905.0], "missing": []})

    def test_armed_is_wait_naming_the_trigger(self):
        got = CK.plan_b("1H", self.PLAN, self.CTX, found=[_setup("S9", "SHORT", "ARMED", 980.0, 1020.0, [950.0])])
        self.assertEqual((got["state"], got["missing"]), ("WAIT", ["no closed bar beyond the setup level yet"]))

    def test_only_book_setups_on_the_correction_side_alive(self):
        found = [_setup("S6", "LONG", "TRIGGERED", 1010.0, 990.0, [1100.0]),      # with Q1: plan A's side
                 _setup("S4", "SHORT", "ARMED", None, 1050.0, [950.0]),           # not in the book table
                 _setup("S1", "SHORT", "INVALIDATED", 990.0, 1040.0, [950.0]),
                 _setup("S5", "SHORT", "INSUFFICIENT_DATA", None, 1040.0, [])]
        self.assertIsNone(CK.plan_b("1H", self.PLAN, self.CTX, found=found))

    def test_ready_first_then_the_nearest_trigger(self):
        found = [_setup("S9", "SHORT", "ARMED", 995.0, 1020.0, [950.0]),
                 _setup("S11", "SHORT", "ARMED", 970.0, 1020.0, [950.0]),
                 _setup("S2", "SHORT", "TRIGGERED", 960.0, 1030.0, [930.0])]
        self.assertEqual(CK.plan_b("1H", self.PLAN, self.CTX, found=found)["setup"], "S2")
        self.assertEqual(CK.plan_b("1H", self.PLAN, self.CTX, found=found[:2])["setup"], "S9")

    def test_it_ends_when_price_reached_the_area_and_never_triggers_beyond_it(self):
        found = [_setup("S6", "SHORT", "TRIGGERED", 990.0, 1040.0, [950.0])]
        self.assertIsNone(CK.plan_b("1H", dict(self.PLAN, in_area=True), self.CTX, found=found))
        beyond = [_setup("S6", "SHORT", "ARMED", 910.0, 1040.0, [890.0])]        # trigger inside the area already
        self.assertIsNone(CK.plan_b("1H", self.PLAN, self.CTX, found=beyond))

    def test_without_a_plan_a_area_it_waits(self):
        got = CK.plan_b("1H", dict(self.PLAN, area=None), self.CTX,
                        found=[_setup("S6", "SHORT", "TRIGGERED", 990.0, 1040.0, [950.0])])
        self.assertEqual((got["state"], got["projections"], got["missing"]),
                         ("WAIT", [], ["no plan-A area to hold the projections"]))

    def test_the_down_trend_mirrors(self):
        plan = {"side": "down", "area": {"low": 1080.0, "high": 1100.0}, "in_area": False}
        got = CK.plan_b("1H", plan, self.CTX, found=[_setup("S6", "LONG", "TRIGGERED", 1010.0, 960.0,
                                                            [1050.0, 1095.0, 1120.0])])
        self.assertEqual((got["side"], got["projections"]), ("up", [1050.0, 1095.0]))

    def test_no_plan_no_plan_b(self):
        self.assertIsNone(CK.plan_b("1H", None, self.CTX, found=[]))

    def test_setups_come_from_ew_setups_on_the_timeframes_own_count(self):
        from ew_types import new_count
        zz = new_count("zigzag", 1, [(1, 900.0, 1), (2, 960.0, 2), (3, 930.0, 3), (4, 1000.0, 4)])
        rows = [{"t": t, "open": p, "high": p + 1, "low": p - 1, "close": p}
                for t, p in ((1, 900), (2, 960), (3, 930), (4, 1000), (5, 950), (6, 925.0))]
        ctx = {"own_of": {"1H": zz}, "live_of": {"1H": rows}, "order": ["1H"], "policy": P}
        got = CK.plan_b("1H", self.PLAN, ctx)
        self.assertEqual((got["setup"], got["side"], got["state"], got["invalidation"]), ("S6", "down", "READY",
                                                                                          1000.0))
        self.assertEqual(got["trigger"], 930.0)                 # beyond the B extreme, a closed bar below it

    def test_the_reading_carries_plan_b_on_every_timeframe(self):
        from test_g0_round7 import owner_reading
        for r in owner_reading().values():
            self.assertIn("plan_b", r)


class C21Horizon(unittest.TestCase):
    ROWS: ClassVar[list] = [{"t": 100 + k, "open": 1, "high": 1, "low": 1, "close": 1} for k in range(41)]   # bar index = t - 100
    PLAN: ClassVar[dict] = {"timeframe": "15m", "leg": {"start_t": 100, "end_t": 120}}                     # a 20-bar corrected leg

    def ctx(self, hb=None, rows=None):
        return {"policy": Policy(horizon_bars=hb), "live_of": {"15m": rows or self.ROWS}}

    def test_the_next_t6_window_in_bars_from_now(self):
        got = CK.horizon(self.PLAN, self.ctx())                  # now = bar 40; windows at 27.6, 32.4, 40, 52.4 (+/- 2)
        self.assertEqual(got["window"], {"ratio": 1.0, "from": 0.0, "to": 2.0})
        self.assertEqual((got["fit"], got["horizon_bars"], got["timeframe"]), ("UNKNOWN", None, "15m"))

    def test_fits_or_beyond_the_owners_horizon(self):
        self.assertEqual(CK.horizon(self.PLAN, self.ctx(hb=2))["fit"], "FITS")
        rows = self.ROWS[:36]                                      # now = bar 35: the 1.0 window 38-42
        got = CK.horizon(self.PLAN, self.ctx(hb=5, rows=rows))
        self.assertEqual((got["window"], got["fit"]), ({"ratio": 1.0, "from": 3.0, "to": 7.0}, "BEYOND"))
        self.assertEqual(CK.horizon(self.PLAN, self.ctx(hb=7, rows=rows))["fit"], "FITS")

    def test_unknown_without_a_leg_or_after_every_window(self):
        self.assertIsNone(CK.horizon(self.PLAN, self.ctx(hb=5, rows=self.ROWS + [
            {"t": 141 + k, "open": 1, "high": 1, "low": 1, "close": 1} for k in range(20)]))["window"])
        self.assertEqual(CK.horizon({"timeframe": "15m", "leg": None}, self.ctx(hb=5))["fit"], "UNKNOWN")
        self.assertIsNone(CK.horizon(None, self.ctx()))

    def test_the_setting_is_checked(self):
        with self.assertRaises(ValueError):
            Policy(horizon_bars=0)


def piv(t, price, kind):
    from ew_types import Pivot
    return Pivot(idx=t, t=t, known=t, price=price, kind=kind, degree="middle")


def rows_at(closes):
    return [{"t": t, "open": c, "high": c + 1, "low": c - 1, "close": c} for t, c in enumerate(closes)]


class C24RoleReversalAndConfluence(unittest.TestCase):
    def test_a_broken_support_retested_from_below_was_support(self):
        from ew_types import HIGH, LOW
        rows = rows_at([1010, 1001, 1010, 980, 975, 999, 985])             # lows at 1000, a close below, a retest
        sw = [piv(1, 1000.0, LOW), piv(5, 1000.5, HIGH)]
        self.assertEqual(CK.role_reversal(1000.2, "resistance", sw, rows, 1.0), "was support")
        self.assertIsNone(CK.role_reversal(1000.2, "resistance", sw[:1], rows, 1.0))      # no retest yet
        self.assertIsNone(CK.role_reversal(1000.2, "resistance", sw, rows_at([1010, 1001, 1010, 1000.5, 1005,
                                                                             999, 985]), 1.0))  # never closed below
        self.assertIsNone(CK.role_reversal(1000.2, "resistance", [piv(5, 1000.5, HIGH)], rows, 1.0))   # never support

    def test_the_mirror_was_resistance(self):
        from ew_types import HIGH, LOW
        rows = rows_at([990, 999, 990, 1020, 1025, 1001, 1015])
        sw = [piv(1, 1000.0, HIGH), piv(5, 1000.4, LOW)]
        self.assertEqual(CK.role_reversal(1000.2, "support", sw, rows, 1.0), "was resistance")

    def test_confluence_with_the_area_and_the_rez(self):
        plan = {"area": {"low": 900.0, "high": 920.0}, "rez": {"low": 905.0, "high": 910.0}}
        self.assertEqual(CK.confluence(907.0, plan, 1.0), ["with the area", "with the REZ"])
        self.assertEqual(CK.confluence(920.8, plan, 1.0), ["with the area"])
        self.assertEqual(CK.confluence(930.0, plan, 1.0), [])
        self.assertEqual(CK.confluence(907.0, None, 1.0), [])

    def test_every_level_of_the_reading_carries_a_note_key(self):
        from test_g0_round7 import owner_reading
        for r in owner_reading().values():
            self.assertTrue(all("note" in x for x in r.get("sr_levels") or []))
            words = " ".join(x["note"] or "" for x in r.get("sr_levels") or []).lower()
            self.assertNotRegex(words, r"\b(buy|sell|target|stop)")


def m(kind, price):
    return {"kind": kind, "price": price}


class C20ProjectionClusters(unittest.TestCase):
    def test_two_kinds_within_the_band_nearest_first_at_most_two(self):
        mem = [m("wave", 1100.0), m("retracement", 1104.0), m("wave", 1150.0), m("channel", 1152.0),
               m("fourth_wave", 1200.0), m("wave", 1201.0), m("wave", 1060.0)]
        got = CK.clusters(1, mem, 1050.0, 10.0)
        self.assertEqual([(c["low"], c["high"], c["kinds"]) for c in got],
                         [(1100.0, 1104.0, ["wave", "retracement"]), (1150.0, 1152.0, ["wave", "channel"])])

    def test_one_kind_alone_or_far_apart_is_no_cluster(self):
        self.assertEqual(CK.clusters(1, [m("wave", 1100.0), m("wave", 1101.0)], 1050.0, 10.0), [])
        self.assertEqual(CK.clusters(1, [m("wave", 1100.0), m("channel", 1130.0)], 1050.0, 10.0), [])
        self.assertEqual(CK.clusters(1, [m("wave", 1100.0), m("channel", 1101.0)], 1050.0, None), [])

    def test_never_a_level_already_passed(self):
        mem = [m("wave", 1100.0), m("channel", 1102.0), m("wave", 1150.0), m("retracement", 1151.0)]
        self.assertEqual([c["low"] for c in CK.clusters(1, mem, 1101.0, 10.0)], [1150.0])   # 1,100 reached already

    def test_the_down_side_mirrors(self):
        mem = [m("wave", 900.0), m("channel", 903.0), m("wave", 950.0), m("retracement", 951.0)]
        self.assertEqual([c["kinds"] for c in CK.clusters(-1, mem, 1000.0, 5.0)],
                         [["wave", "retracement"], ["wave", "channel"]])          # 950 first (nearest below)

    def test_the_plan_carries_its_projections(self):
        from test_g0_round7 import owner_reading
        for r in owner_reading().values():
            self.assertIsInstance(r["plan"].get("projections"), list)


FORBIDDEN = r"\b(buy|sell|target|targets|stop|stop-loss|sl)\b"
SINGLE_PRICE = r"(?<![\d,.-])\d{1,3}(,\d{3})+(\.\d+)?(?![\d,.]*-\d)"      # a price not part of a range


class Checklist(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from test_g0_round7 import owner_reading
        cls.read = owner_reading()

    def test_every_reading_has_c1_to_c28_once_with_a_known_state(self):
        for r in self.read.values():
            items = r["checklist"]
            self.assertEqual([x["id"] for x in items], [f"C{k}" for k in range(1, 29)])
            self.assertTrue(all(x["state"] in ("pass", "fail", "na") and x["text"] for x in items))

    def test_structure_words_only(self):
        import re
        for r in self.read.values():
            for x in r["checklist"]:
                self.assertNotRegex(x["text"].lower(), FORBIDDEN, x)
                self.assertIsNone(re.search(SINGLE_PRICE, x["text"]), x)

    def test_items_follow_what_the_read_did(self):
        by = {x["id"]: x for x in self.read["small"]["checklist"]}
        self.assertEqual(by["C2"]["state"], "fail")                   # the owner shape's origin is not visible
        self.assertTrue(by["C2"]["text"].startswith("cannot read: "))
        self.assertEqual(by["C12"]["state"], "pass")                  # AREA-Q1: two kinds give the area
        self.assertTrue(by["C12"]["text"].startswith("area "))
        self.assertEqual(by["C15"]["state"], "fail")
        self.assertTrue(by["C15"]["text"].startswith("no commitment candle yet"))
        self.assertEqual(by["C16"]["state"], "pass")                  # WAIT with the missing steps named
        self.assertEqual(by["C28"]["state"], "pass")

    def test_c12_names_the_measurements_and_why_there_is_no_area(self):
        plan = {"area": None, "leg": {"start": 1.0}, "cluster_band": 40.0,
                "evidence": {"members": [m("retracement", 25540.0), m("retracement", 25560.0), m("swing", 25740.0)]}}
        got = CK.c12(plan)
        self.assertEqual(got["state"], "fail")
        self.assertEqual(got["text"], "no area (2 kinds found, removed by the self-review); found: retracement 2 "
                                      "(25,540-25,560), swing 1")
        one = dict(plan, evidence={"members": [m("retracement", 25540.0), m("retracement", 25560.0)]})
        self.assertTrue(CK.c12(one)["text"].startswith("no area (only one kind of measurement found)"))
        area = {"low": 25540.0, "high": 25560.0, "measures": ["retracement", "swing"]}
        got = CK.c12(dict(plan, area=area))
        self.assertEqual(got["state"], "pass")
        self.assertTrue(got["text"].startswith("area 25,540-25,560 from 2 measurements"))
        self.assertEqual(CK.c12(dict(plan, evidence={"members": []}))["text"],
                         "no area: no measurement between the corrected leg's start and price")
        self.assertEqual(CK.c12(None)["state"], "na")

    def test_c13_c14_c15_say_what_held(self):
        plan = {"zones": {}, "rez": None, "evidence": {"zones": {"15m": {"found": 5, "not_fresh": 3, "not_strong": 1,
                                                                         "outside": 1}},
                                                       "trigger_bar": {"reached": True}},
                "weakening": {"pattern": True, "divergence": None, "slower": False, "ratio": 1.4}, "in_area": True,
                "area": {"low": 1.0, "high": 2.0}, "side": "up", "trigger_timeframe": "5m",
                "commitment": {"seen": False}}
        self.assertEqual(CK.c13(plan)["text"],
                         "no REZ; shown 0; zones found: 15m 5 (not fresh 3, not strong 1, outside the range 1)")
        self.assertEqual(CK.c14(plan, P)["text"], "into the area: yes; pattern near completion: yes; RSI divergence: "
                                                  "not evaluated (RSI period not set); slower: no (speed ratio 1.40, "
                                                  "below 1.00 needed)")
        self.assertEqual(CK.c14(plan, P)["state"], "fail")
        got = CK.c15(plan)
        self.assertEqual(got["state"], "fail")
        self.assertIn("newest closed 5m bar: area reached since the corrected leg yes", got["text"])

    def test_the_cli_prints_the_checklist_of_a_bars_dump(self):
        import io
        import json
        import tempfile
        from contextlib import redirect_stdout

        import ew_checklist
        from fixtures import owner_shape as OS
        frames = {tf: [{k: (r[k] if isinstance(r, dict) else getattr(r, k)) for k in ("t", "open", "high", "low",
                                                                                     "close")} for r in rows]
                  for tf, rows in OS.frames().items()}
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "bars.json")
            with open(path, "w") as fh:
                json.dump(frames, fh)
            buf = io.StringIO()
            with redirect_stdout(buf):
                ew_checklist.main([path, "--json"])
        got = json.loads(buf.getvalue())
        self.assertTrue(got and all([x["id"] for x in v] == [f"C{k}" for k in range(1, 29)] for v in got.values()))


if __name__ == "__main__":
    unittest.main()
