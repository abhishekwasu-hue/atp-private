"""AMW-READY (owner 17 Dec, READY-Q1 / READY-Q2): the area stays while price is inside it; the commitment candle is the
candle that itself leaves the area, once per visit; a short daily history is named in checklist C2."""
import os
import sys
import unittest
from types import SimpleNamespace as NS

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import ew_plan as EP  # noqa: E402
from ew_types import Policy  # noqa: E402

P = Policy()
LEG_DOWN = {"start": 200.0, "end": 100.0, "start_t": 1, "end_t": 10}      # a short plan: the area is above price


def bar(t, o, h, low, c):
    return {"t": t, "open": o, "high": h, "low": low, "close": c}


class AreaHoldsPrice(unittest.TestCase):
    def test_members_price_has_passed_stay(self):
        swings = [NS(t=5, price=150.0, kind="HIGH")]
        # price 155 is inside the 150 (swing) - 161.8 (retracement) band: both kinds still found
        basis = EP.members(-1, 155.0, LEG_DOWN, swings=swings, policy=P)
        kinds = {m["kind"] for m in basis if 150.0 <= m["price"] <= 162.0}
        self.assertEqual(kinds, {"swing", "retracement"})
        area = EP.area_of(-1, basis, None, 155.0)
        self.assertIsNotNone(area)
        self.assertTrue(area["low"] <= 155.0 <= area["high"], area)

    def test_an_area_price_went_through_is_not_kept(self):
        cands = [{"kind": "swing", "price": 150.0}, {"kind": "retracement", "price": 152.0}]
        self.assertIsNone(EP.area_of(-1, cands, None, 160.0))       # supply wholly below price
        self.assertIsNone(EP.area_of(1, cands, None, 140.0))        # demand wholly above price
        self.assertIsNotNone(EP.area_of(-1, cands, None, 151.0))    # inside: kept


BAND = {"low": 150.0, "high": 160.0}


class CommitmentLeavesTheArea(unittest.TestCase):
    def test_a_strong_candle_far_from_the_area_is_no_commitment(self):
        rows = [bar(11, 140, 155, 139, 152), bar(12, 130, 131, 120, 121)]       # reached once, then a red candle away
        c = EP.commitment(-1, BAND, rows, 10, P)
        self.assertTrue(c["reached"])
        self.assertFalse(c["seen"])

    def test_the_candle_that_leaves_the_area_is_the_commitment(self):
        rows = [bar(11, 140, 155, 139, 152), bar(12, 154, 156, 140, 141)]       # in the band, closes below it
        c = EP.commitment(-1, BAND, rows, 10, P)
        self.assertTrue(c["seen"])
        self.assertIsNone(c["earlier_t"])

    def test_once_per_visit(self):
        rows = [bar(11, 140, 155, 139, 152), bar(12, 154, 156, 140, 141), bar(13, 149, 151, 138, 139)]
        c = EP.commitment(-1, BAND, rows, 10, P)                                # bar 13 touches again in the same run
        self.assertFalse(c["seen"])
        self.assertEqual(c["earlier_t"], 12)
        q = EP.q4(-1, True, {"pattern": True, "divergence": None, "slower": True}, c, False)
        self.assertEqual(q["status"], "WAIT")
        self.assertIn("the commitment candle of this visit already closed", q["missing"])

    def test_a_new_visit_can_commit_again(self):
        rows = [bar(11, 140, 155, 139, 152), bar(12, 154, 156, 140, 141), bar(13, 141, 145, 135, 136),
                bar(14, 147, 152, 146, 151), bar(15, 155, 158, 144, 145)]      # 13 left the band; 14-15 a new visit
        c = EP.commitment(-1, BAND, rows, 10, P)
        self.assertTrue(c["seen"])

    def test_the_long_side_mirrors(self):
        rows = [bar(11, 165, 166, 158, 160), bar(12, 151, 165, 150, 164)]       # demand 150-160: low in it, closes above
        self.assertTrue(EP.commitment(1, BAND, rows, 10, P)["seen"])


class ShortHistoryNamed(unittest.TestCase):
    def test_the_daily_minimum_is_a_setting(self):
        self.assertEqual(P.min_daily_bars, 500)
        with self.assertRaises(ValueError):
            Policy(min_daily_bars=-1)


if __name__ == "__main__":
    unittest.main()
