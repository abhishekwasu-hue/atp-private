"""Owner G0 round 7 (8 Dec complaint: a W-X-Y on a fall of three single legs, "3 (y)" on one pivot, "4?" kept after
price went above the 3 top, no plan): F1 corrective labels, F2 stale count, F3 plan after a completed correction,
F4 Q1 from the EW structure AND the price structure. Generic tests on made-up neutral numbers (no market data)."""
import os
import re
import sys
import unittest
from types import SimpleNamespace as NS

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
sys.path.insert(0, os.path.dirname(__file__))

import ew_chart_reading as CR  # noqa: E402
from ew_rules import validate_count  # noqa: E402
from ew_types import FAIL, HIGH, LOW, Pivot, Policy, new_count  # noqa: E402
from fixtures import owner_shape as OS  # noqa: E402

P = Policy()
FORBIDDEN = re.compile(r"\b(buy|sell|target|stop|stop-loss|sl)\b", re.I)


def owner_reading(**kw):
    f = OS.frames(**kw)
    return CR.readings(f, {}, None)


class F1CorrectiveLabels(unittest.TestCase):
    ANCHORS = [(1, 1500.0, 1), (2, 1400.0, 2), (3, 1450.0, 3), (4, 1360.0, 4)]

    def judged(self, pattern, subs):
        c = new_count(pattern, -1, self.ANCHORS)
        c.update(subdivisions=subs, evidence_read=True)
        return validate_count(c, P, complete=True)

    def test_three_single_legs_are_no_double_three(self):
        single = ["UNVERIFIED"] * 3
        for name in ("double_three", "double_zigzag"):
            got = self.judged(name, single)
            self.assertEqual(got["status"], FAIL, name)
            self.assertIn(got["rules"].get("components_subdivide"), (FAIL,), name)
        # the same three legs stay open as an A-B-C (its own rules decide)
        self.assertNotEqual(self.judged("zigzag", single)["status"], FAIL)

    def test_w_and_y_must_each_be_a_corrective_three(self):
        three, five = {"waves": 3, "family": "CORRECTIVE"}, {"waves": 5, "family": "MOTIVE"}
        self.assertEqual(self.judged("double_three", [five, three, five])["rules"]["components_subdivide"], FAIL)
        self.assertEqual(self.judged("double_three", [three, "UNVERIFIED", three])["rules"]["components_subdivide"], "PASS")

    def test_legs_not_read_yet_are_not_judged_by_this_rule(self):
        c = new_count("double_three", -1, self.ANCHORS)          # before the smaller readings: evidence not read
        self.assertNotIn("components_subdivide", validate_count(c, P, complete=True)["rules"])

    def test_the_owner_shape_never_draws_a_w_x_y_on_legs_that_do_not_subdivide(self):
        for kw in ({}, {"with_fall": False}):
            for tf, r in owner_reading(**kw).items():
                names = {x["label"].rstrip("?").strip("()").upper() for x in r["labels"]}
                if {"W", "Y"} <= names:
                    self.fail(f"{kw} {tf}: W-X-Y drawn {r['labels']}")

    def test_no_correction_label_on_the_end_of_a_motive_wave(self):
        top = {"labels": [{"t": 10, "price": 1100.0, "label": "2", "degree": 0},
                          {"t": 50, "price": 1500.0, "label": "3", "degree": 0},
                          {"t": 90, "price": 1360.0, "label": "4?", "degree": 0}],
               "wave": {"label": "4", "state": "forming", "pattern": "impulse"}, "trend": "up"}
        # a w-x-y whose y sits on the "3" pivot (outside the wave, mixed degree) and one wholly inside wave 4
        mixed = {"labels": [{"t": 60, "price": 1400.0, "label": "W", "degree": 0, "g": 0},
                            {"t": 70, "price": 1450.0, "label": "X", "degree": 0, "g": 0},
                            {"t": 80, "price": 1500.0, "label": "Y", "degree": 0, "g": 0}]}
        r = CR.one_count(top, "big", mixed, first_t=0, span=1)
        self.assertEqual([x for x in r["labels"] if x["degree"] == 1], [])
        inside = {"labels": [{"t": 60, "price": 1400.0, "label": "A", "degree": 0, "g": 0},
                             {"t": 70, "price": 1450.0, "label": "B", "degree": 0, "g": 0},
                             {"t": 90, "price": 1360.0, "label": "C", "degree": 0, "g": 0}]}
        r = CR.one_count(top, "big", inside, first_t=0, span=1)
        self.assertEqual([x["label"] for x in r["labels"] if x["degree"] == 1], ["(a)", "(b)", "(c)"])
        # wave 3 holds a five: a corrective inner count is not its subdivision
        top3 = dict(top, wave={"label": "3", "state": "forming", "pattern": "impulse"},
                    labels=[top["labels"][0], dict(top["labels"][1], label="3?")])
        abc = {"labels": [{"t": 20, "price": 1300.0, "label": "A", "degree": 0, "g": 0},
                          {"t": 30, "price": 1250.0, "label": "B", "degree": 0, "g": 0},
                          {"t": 50, "price": 1500.0, "label": "C", "degree": 0, "g": 0}]}
        self.assertFalse(CR.nests([{"label": "(a)", "price": 1300.0}, {"label": "(b)", "price": 1250.0},
                                   {"label": "(c)", "price": 1500.0}], top3["wave"], top3["labels"]))
        r = CR.one_count(top3, "big", abc, first_t=0, span=1)
        self.assertEqual([x for x in r["labels"] if x["degree"] == 1], [])


class F2StaleCount(unittest.TestCase):
    def test_beyond_the_wave_3_end_wave_4_is_complete_and_5_runs(self):
        L = OS.LEVELS
        for tf, r in owner_reading().items():
            got = [(x["label"], x["price"]) for x in r["labels"] if x["degree"] == 0]
            self.assertNotIn("4?", [g[0] for g in got], tf)
            self.assertIn(("4", L["abc_low"]), got, tf)
            self.assertIn(("5?", L["new_high"]), got, tf)
            self.assertEqual(r["wave"]["label"], "5", tf)
            # the running wave fails beyond its start (the end of 4): the Invalid level
            self.assertEqual(r["invalidation"], L["abc_low"], tf)
            self.assertTrue(all(x > L["last"] for x in r["next"]), (tf, r["next"]))

    def test_labels_stay_on_closed_bars_of_their_own_chart(self):
        f = OS.frames()
        out = CR.readings(f, {}, None)
        big = {b["t"] for b in f["big"]}
        self.assertTrue(all(x["t"] in big for x in out["big"]["labels"]))
        self.assertEqual(max(x["t"] for x in out["big"]["labels"]), f["big"][-1]["t"])

    def test_a_close_beyond_the_start_of_a_correction_ends_it(self):
        """A zigzag down (C forming) and a close back above its start: the correction ended at C's low."""
        cur = new_count("zigzag", -1, [(t, p, t) for t, p in ((4, 1200.0), (5, 1100.0), (6, 1150.0), (7, 1040.0))])
        cur.update(complete=False, weight=50.0, status="PASS", invalidation={"price": 1200.0},
                   subdivisions=[{"waves": 5}, {"waves": 3}, {"waves": 5}])
        largest = new_count("impulse", 1, [(t, p, t) for t, p in ((1, 900.0), (2, 1000.0), (3, 960.0), (4, 1200.0))])
        largest.update(complete=True, subdivisions=[{"waves": 5}] * 3)
        rows = [NS(t=t, open=c, high=h, low=lo, close=c) for t, h, lo, c in
                [(1, 905, 900, 902), (2, 1000, 990, 995), (3, 970, 960, 965), (4, 1200, 1190, 1195), (5, 1110, 1100, 1105),
                 (6, 1150, 1140, 1145), (7, 1050, 1040, 1045), (8, 1150, 1100, 1140), (9, 1215, 1140, 1210)]]
        td = {"_largest": largest, "_pool": [cur], "_following": cur, "_forming": None, "_key_swings": [],
              "largest": {"pattern": "impulse", "direction": 1}}
        r = CR.build(td, rows, P)
        self.assertEqual(r["wave"]["state"], "complete")
        self.assertEqual(r["invalidation"], 1040.0)
        self.assertNotIn("C?", [x["label"] for x in r["labels"]])


class F3Plan(unittest.TestCase):
    def test_after_the_completed_correction_the_plan_is_shown(self):
        L = OS.LEVELS
        for tf, r in owner_reading().items():
            plan = r.get("plan")
            self.assertIsNotNone(plan, tf)
            self.assertEqual(plan["side"], "up")
            # AREA-Q1 (owner 17 Dec, prompt v2.9 section 8): the area = the tightest pair of two kinds plus the kinds
            # inside it, edges = its own members; without two kinds the plan waits naming "no area"
            area = plan["area"]
            if area is None:
                self.assertEqual(plan["q4"]["missing"][0], "no area", plan)
            else:
                prices = [m["price"] for m in area["basis"]]
                self.assertTrue(area["low"] <= L["last"] and area["low"] <= area["high"], plan)   # READY-Q1: may hold price
                self.assertEqual((area["low"], area["high"]), (min(prices), max(prices)), plan)
            self.assertEqual(plan["commitment"]["condition"], "a candle closing back up from the area")
            self.assertEqual(plan["invalid"], L["abc_low"])
            self.assertTrue(plan["next"] and all(x > L["last"] for x in plan["next"]))
            self.assertIsNone(FORBIDDEN.search(r["commitment"] or ""), r["commitment"])

    def test_commitment_seen_on_a_candle_closing_back_from_the_area(self):
        area = {"low": 100.0, "high": 110.0}
        up = [NS(t=1, open=104.0, high=112.0, low=101.0, close=109.0)]
        down = [NS(t=1, open=109.0, high=112.0, low=101.0, close=104.0)]
        self.assertTrue(CR.commitment(1, area, up)["seen"])
        self.assertFalse(CR.commitment(1, area, down)["seen"])
        self.assertTrue(CR.commitment(-1, area, down)["seen"])
        self.assertIsNone(CR.commitment(0, area, up))


def piv(t, price, kind):
    return Pivot(idx=t, t=t, known=t, price=price, kind=kind, degree="middle")


class F4TrendFromBoth(unittest.TestCase):
    UP = [piv(1, 100, LOW), piv(2, 150, HIGH), piv(3, 120, LOW), piv(4, 180, HIGH)]
    DOWN = [piv(1, 200, HIGH), piv(2, 150, LOW), piv(3, 180, HIGH), piv(4, 120, LOW)]

    def test_agreeing_sources_give_the_trend(self):
        self.assertEqual(CR.combined_q1(1, self.UP)[0], 1)
        self.assertEqual(CR.combined_q1(-1, self.DOWN)[0], -1)

    def test_differing_sources_are_ambiguous_with_the_deciding_level(self):
        q1, info = CR.combined_q1(1, self.DOWN)
        self.assertIsNone(q1)
        self.assertEqual((info["ew"], info["structure"], info["deciding"]), ("up", "down", 180.0))
        q1, info = CR.combined_q1(0, self.UP)                    # EW range, structure up: the latest low decides
        self.assertIsNone(q1)
        self.assertEqual(info["deciding"], 120.0)

    def test_price_beyond_the_latest_high_is_a_new_high(self):
        mixed = [piv(1, 100, LOW), piv(2, 180, HIGH), piv(3, 120, LOW), piv(4, 150, HIGH)]
        self.assertEqual(CR.price_structure(mixed)[0], 0)
        rows = [NS(t=5, open=150, high=190, low=140, close=185)]
        self.assertEqual(CR.price_structure(mixed, rows)[0], 1)

    def test_the_owner_shape_reads_up_from_both(self):
        for tf, r in owner_reading().items():
            self.assertEqual((r["trend"], r["q1"]["ew"], r["q1"]["structure"]), ("up", "up", "up"), tf)

    def _differ(self, ew_word, st_word):
        real = CR.combined_q1

        def fake(ew, swings, rows=None):
            return None, {"ew": ew_word, "structure": st_word, "deciding": 1234.5, "result": "ambiguous"}
        CR.combined_q1 = fake
        try:
            return owner_reading()
        finally:
            CR.combined_q1 = real

    def test_owner_q112_differing_sources_still_show_the_plan_with_both_stated(self):
        # owner Q112 answer: "show it - else how will I know what the problem is; vision can be the wrong one"
        for tf, r in self._differ("up", "down").items():
            self.assertIn(r["status"], ("AMBIGUOUS", "UNVERIFIED"), tf)   # never PRIMARY (UNVERIFIED stays the stronger)
            self.assertIn("trend_disagree", r["reasons"])
            self.assertEqual(r["trend"], "up", tf)
            plan = r.get("plan")
            self.assertIsNotNone(plan, tf)
            self.assertEqual(plan["side"], "up")
            # AMW-SELFREVIEW R9: the note names the deciding level of record (the one the chart draws)
            self.assertEqual(plan["q1_note"], f"Trend: EW up, price structure down, decides {r['deciding_level']:.2f}")
            self.assertEqual(r["q1_note"], plan["q1_note"])
            self.assertIsNone(FORBIDDEN.search(plan["q1_note"]))


if __name__ == "__main__":
    unittest.main()
