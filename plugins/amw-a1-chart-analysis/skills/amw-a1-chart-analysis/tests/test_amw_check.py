"""AMW-CHECK (owner order 17 Dec, CHK-Q1..Q3): the engine checklist C1-C28 and the items built for it - C17 never at a
breakout, C2 cannot read, C18 plan B through the book setups, C21 horizon, C24 role reversal and confluence notes, C20
projection clusters, the per-read checklist. Made-up neutral numbers only (no market data, no book or prompt text)."""
import os
import sys
import unittest
from types import SimpleNamespace as NS

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
sys.path.insert(0, os.path.dirname(__file__))

import ew_chart_reading as CR  # noqa: E402
import ew_check as CK  # noqa: E402
import ew_plan as EP  # noqa: E402
from ew_types import Policy  # noqa: E402

P = Policy()


def bar(t, o, h, lo, c):
    return NS(t=t, open=o, high=h, low=lo, close=c)


class C17NeverAtABreakout(unittest.TestCase):
    """Plan A is READY only after the correction came INTO the area: a decisive candle beyond a level without that
    correction is never a commitment candle (P6 needs the band reached after the corrected leg's end, P7 needs price in
    the area), and a close beyond the corrected leg's end is a new extreme of that leg, not a correction."""
    BAND = {"low": 100.0, "high": 110.0}
    WEAK = {"pattern": True, "divergence": None, "slower": True}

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


if __name__ == "__main__":
    unittest.main()
