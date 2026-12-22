"""ENG-COUNT (owner order: rule gate on the drawn count, a count on every timeframe).

R1 the drawn count's rule check and the counts a rule removed (count_check, removed_words, count_line); R2 every label
on its leg's extreme (off_extreme / orthodox_only: the count is re-ranked, never only a label moved); R3 an overlap
tests the diagonal and names the result (leading / ending, contracting / expanding, kept / rejected); R-D1 / R-I6 a
read leg that already fits no allowed subdivision fails the rule (ew_rules._partial_misfit); R4 the forming parent
wave's sub-count (forming_start); R5 degree placement (degree_place); the area holds an Elliott measurement
(ew_plan.area_of). Made-up round numbers here; the owner's NIFTY daily is a private key (trade-data
fixtures/amw_keys/K-ENG-COUNT.json) that skips without AMW_TRADE_DATA."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
sys.path.insert(0, os.path.dirname(__file__))

import ew_chart_reading as CR  # noqa: E402
import ew_plan as EP  # noqa: E402
import ew_rules as RU  # noqa: E402
import private_keys  # noqa: E402
from ew_types import Policy  # noqa: E402

KEY = private_keys.load("K-ENG-COUNT")
P = Policy()


def bars(prices, step=10):
    """One bar per price: high = low = close = the price (a line chart of made-up round numbers)."""
    return [{"t": (k + 1) * step, "open": p, "high": p, "low": p, "close": p} for k, p in enumerate(prices)]


class OffExtreme(unittest.TestCase):
    # 1000 up to 1200 (bar 3), down to 1100, up to 1300 (bar 7), a lower low 1050 at bar 9, back to 1150
    ROWS = bars([1000, 1100, 1200, 1150, 1100, 1200, 1300, 1150, 1050, 1150])

    def test_a_label_off_its_leg_extreme_is_named(self):
        # "3" put on 1250 is not on the bar holding the leg's high (1300 at t=70)
        c = {"pattern": "impulse", "anchors": [(10, 1000.0), (30, 1200.0), (50, 1100.0), (60, 1200.0), (90, 1050.0)],
             "complete": False}
        self.assertEqual(CR.off_extreme(c, self.ROWS), 3)

    def test_labels_on_their_extremes_pass(self):
        c = {"pattern": "zigzag", "anchors": [(10, 1000.0), (30, 1200.0), (50, 1100.0), (70, 1300.0)], "complete": True}
        self.assertIsNone(CR.off_extreme(c, self.ROWS))

    def test_a_forming_last_wave_is_checked_to_the_last_bar(self):
        # the forming "4?" on 1150 while 1050 is lower after 3: off; once it is on 1050 it passes
        c = {"pattern": "impulse", "anchors": [(10, 1000.0), (30, 1200.0), (50, 1100.0), (70, 1300.0), (80, 1150.0)],
             "complete": False}
        self.assertEqual(CR.off_extreme(c, self.ROWS), 4)
        c["anchors"][-1] = (90, 1050.0)
        self.assertIsNone(CR.off_extreme(c, self.ROWS))

    def test_the_pool_is_re_ranked_without_the_off_count(self):
        good = {"pattern": "zigzag", "anchors": [(10, 1000.0), (30, 1200.0), (50, 1100.0), (70, 1300.0)], "complete": True}
        # A on 1100 (bar 2) while bar 3 holds 1200 before B: off its leg's extreme
        bad = {"pattern": "flat", "anchors": [(10, 1000.0), (20, 1100.0), (50, 1100.0), (70, 1300.0)], "complete": True}
        td = CR.orthodox_only({"_pool": [bad, good], "_following": bad, "_largest": bad}, self.ROWS)
        self.assertEqual(td["_pool"], [good])
        self.assertIsNone(td["_following"])
        self.assertIs(td["_largest"], bad)                      # the frame of reference stays (named, not drawn)
        self.assertIs(CR.current_of(td), good)
        self.assertEqual([g["pattern"] for g in td["_off_extreme"]], ["flat", "flat", "flat"])
        self.assertIn("flat with A not on its leg's extreme (R2)", CR.removed_words(td["_off_extreme"], [], "1D"))


class CountCheck(unittest.TestCase):
    def count(self, pattern, prices, complete=False):
        return {"pattern": pattern, "anchors": [((k + 1) * 10, float(p), (k + 1) * 10) for k, p in enumerate(prices)],
                "complete": complete}

    def test_an_impulse_with_an_overlap_is_rejected_r_i3(self):
        got = CR.count_check(self.count("impulse", [1000, 1200, 1100, 1400, 1150]), P)
        self.assertTrue(got["overlap"])
        self.assertEqual(got["result"], "rejected")
        self.assertIn("R-I3", got["failed"])
        self.assertTrue(got["text"].startswith("impulse: rejected (R-I3 wave 4 in wave-1 territory"))

    def test_a_contracting_diagonal_is_named_and_kept(self):
        got = CR.count_check(self.count("ending", [1000, 1300, 1100, 1350, 1200]), P)    # 3 < 1, 4 < 2, overlap
        self.assertEqual((got["kind"], got["result"]), ("contracting", "kept"))
        self.assertIn("R-D2 overlap allowed", got["text"])
        self.assertIn("R-D3 3 < 1, 4 < 2", got["text"])

    def test_a_contracting_diagonal_with_wave_4_longer_than_2_is_rejected_r_d3(self):
        # the owner's case shape: 3 < 1 but wave 4 longer than wave 2 - neither contracting nor expanding
        got = CR.count_check(self.count("ending", [1000, 1300, 1200, 1400, 1150]), P)
        self.assertEqual(got["result"], "rejected")
        self.assertIn("R-D3", got["failed"])

    def test_an_expanding_diagonal_is_named(self):
        got = CR.count_check(self.count("leading", [1000, 1100, 1050, 1250, 1080]), P)   # 3 > 1, 4 > 2
        self.assertEqual(got["kind"], "expanding")

    def test_a_corrective_count_has_no_overlap_question(self):
        self.assertIsNone(CR.count_check(self.count("zigzag", [1000, 1200, 1100, 1300]), P))

    def test_the_count_line_says_unverified_without_a_count(self):
        line = CR.count_line({"labels": []}, None, ["impulse (R-I3 broken)"], "1D")
        self.assertEqual(line, "Count: UNVERIFIED - impulse (R-I3 broken)")
        self.assertEqual(CR.count_line({"labels": []}, None, [], "1D"),
                         "Count: UNVERIFIED - no count could be verified on these bars")

    def test_a_rule_failure_names_its_rule_ids(self):
        off = [{"pattern": "leading", "rules": ["subdivisions", "diagonal_lengths"], "anchors": [(10, 1.0), (50, 2.0)],
                "failed": True}]
        self.assertEqual(CR.removed_words(off, [], "1D"), ["leading diagonal (R-D1, R-D3 broken)"])


class PartialMisfit(unittest.TestCase):
    def test_a_read_leg_that_fits_no_form_fails(self):
        # a diagonal's wave 2 read as five waves fits neither 5-3-5-3-5 nor 3-3-3-3-3
        self.assertTrue(RU._partial_misfit((5, 5, None, None, None), RU_WANTED_DIAG, 5, False))
        self.assertFalse(RU._partial_misfit((5, 3, None, None, None), RU_WANTED_DIAG, 5, False))
        self.assertFalse(RU._partial_misfit((None, None, None, None), RU_WANTED_DIAG, 5, False))

    def test_the_forming_leg_is_not_judged(self):
        # a forming count: its last (forming) leg read as anything does not fail it
        self.assertFalse(RU._partial_misfit((5, 3, 5, 5), RU_WANTED_DIAG, 5, False))
        self.assertTrue(RU._partial_misfit((5, 3, 5, 5, 5), RU_WANTED_DIAG, 5, True))

    def test_validate_count_fails_r_d1_on_a_misfit_leg(self):
        c = {"pattern": "leading", "direction": 1,
             "anchors": [(10, 1000.0, 10), (20, 1100.0, 20), (30, 1050.0, 30), (40, 1250.0, 40), (50, 1080.0, 50)],
             "subdivisions": [{"waves": 5}, {"waves": 5}, "UNVERIFIED", "UNVERIFIED"]}
        self.assertEqual(RU.validate_count(c, P)["rules"]["subdivisions"], RU.FAIL)
        c["subdivisions"] = [{"waves": 5}, {"waves": 3}, "UNVERIFIED", "UNVERIFIED"]
        self.assertNotEqual(RU.validate_count(c, P)["rules"]["subdivisions"], RU.FAIL)


RU_WANTED_DIAG = {(5, 3, 5, 3, 5), (3, 3, 3, 3, 3)}


class DegreePlace(unittest.TestCase):
    def test_the_daily_chart_keeps_only_its_own_degree(self):
        read = {"1D": {"labels": [{"t": 30, "price": 1.0, "label": "W", "degree": 0},
                                  {"t": 20, "price": 2.0, "label": "(a)", "degree": 1, "kind": "inner", "g": 100}]}}
        CR.degree_place(read, {"policy": P, "rows_of": {"1D": bars([1, 2, 3])}})
        self.assertEqual([x["label"] for x in read["1D"]["labels"]], ["W"])

    def test_an_inner_group_with_too_few_bars_moves_to_the_lower_charts(self):
        zero = {"t": 10, "price": 1000.0, "label": "1", "degree": 0}
        inner = [{"t": 20, "price": 1100.0, "label": "(a)", "degree": 1, "kind": "inner", "g": 100},
                 {"t": 30, "price": 1050.0, "label": "(b)", "degree": 1, "kind": "inner", "g": 100}]
        few = {"1H": {"labels": [zero] + [dict(x) for x in inner]}}
        CR.degree_place(few, {"policy": P, "rows_of": {"1H": bars([1] * 3)}})
        self.assertEqual([x["label"] for x in few["1H"]["labels"]], ["1"])
        wide = [dict(x, t=x["t"] * 10) for x in inner]
        many = {"1H": {"labels": [zero] + wide}}
        CR.degree_place(many, {"policy": P, "rows_of": {"1H": bars([1] * 40)}})
        self.assertEqual([x["label"] for x in many["1H"]["labels"]], ["1", "(a)", "(b)"])


class Forming(unittest.TestCase):
    def test_a_question_mark_wave_starts_at_the_label_before_it(self):
        r = {"labels": [{"t": 10, "price": 1200.0, "label": "3", "degree": 0},
                        {"t": 20, "price": 1100.0, "label": "4?", "degree": 0}], "wave": {"state": "forming"}}
        self.assertEqual(CR.forming_start(r), (10, 1200.0, -1))

    def test_a_complete_wave_is_followed_by_a_move_against_it(self):
        r = {"labels": [{"t": 10, "price": 1200.0, "label": "X", "degree": 0},
                        {"t": 20, "price": 1000.0, "label": "Y", "degree": 0}], "wave": {"state": "complete"}}
        self.assertEqual(CR.forming_start(r), (20, 1000.0, 1))

    def test_the_new_move_comes_first(self):
        r = {"labels": [{"t": 20, "price": 1000.0, "label": "Y", "degree": 0}], "wave": {"state": "complete"},
             "move_points": [{"t": 30, "price": 1300.0, "label": "a"}, {"t": 40, "price": 1150.0, "label": "b"}]}
        self.assertEqual(CR.forming_start(r), (30, 1300.0, -1))


class AreaMeasure(unittest.TestCase):
    def test_two_chart_prices_alone_are_no_area(self):
        self.assertIsNone(EP.area_of(1, [{"kind": "swing", "price": 110.0}, {"kind": "zone", "price": 112.0}], None, 200.0))


@unittest.skipUnless(KEY, private_keys.REASON)
class PrivateKey(unittest.TestCase):
    def test_nifty_daily_count_passes_r1_r2_r3(self):
        exp = KEY["expected"]
        rows = KEY["inputs"]["daily"]
        read = CR.readings({"1D": rows}, {})["1D"]
        zero = [x for x in read["labels"] if x["degree"] == 0]
        # R1 / R3: no motive label set with its wave 4 above the wave-1 end is drawn
        wave = read.get("wave") or {}
        if wave.get("pattern") in ("impulse", "leading", "ending") and len(zero) >= 4:
            self.assertLessEqual(zero[3]["price"], exp["wave1_end"])
        self.assertNotEqual([x["label"] for x in zero], exp["before_drawn"]["labels"])
        # R2: every drawn label on its leg's extreme
        anchors = [(int(rows[0]["t"]), 0.0)] + [(int(x["t"]), float(x["price"])) for x in zero]
        count = {"anchors": anchors[1:], "complete": wave.get("state") == "complete"}
        self.assertIsNone(CR.off_extreme(count, rows))
        # R1: the panel names which rule removed which count
        for word in exp["removed_names"]:
            self.assertIn(word, read["count_note"])


if __name__ == "__main__":
    unittest.main()
