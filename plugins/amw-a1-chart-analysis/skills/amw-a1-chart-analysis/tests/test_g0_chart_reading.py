"""Owner G0 round 1 (5 Dec): the chart reading (ew_chart_reading) - top-down degrees drive the drawn count, the
consistency check, the highest-weight primary, the flat B %, complete or extending, the higher-timeframe context.

Generic tests on made-up neutral numbers (no market data): hand-built counts for the exact branches, and the nested
fixture (tests/fixtures/nested_bars.py) for the whole top-down path."""
import os
import sys
import unittest
from types import SimpleNamespace as NS

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
sys.path.insert(0, os.path.dirname(__file__))

import ew_chart_reading as CR  # noqa: E402
import ew_topdown as TD  # noqa: E402
from ew_likelihood import raw_weight, why_text  # noqa: E402
from ew_types import PASS, WARN, Policy, new_count  # noqa: E402
from fixtures import nested_bars as NB  # noqa: E402

P = Policy()


def bars(points):
    """[(t, high, low, close)] -> closed bars."""
    return [NS(t=t, open=c, high=h, low=lo, close=c) for t, h, lo, c in points]


def count(pattern, d, anchors, *, complete, inval=None, weight=50.0, status=PASS, subs="book"):
    """subs="book": every leg read with the form's book subdivision (fix 3 passes); a list: those per-leg wave counts
    (None = the leg never resolved)."""
    c = new_count(pattern, d, [(t, p, t) for t, p in anchors])
    c.update(complete=complete, weight=weight, status=status)
    form = TD.SUBDIVISION.get(pattern) or ((3,),) * (len(anchors) - 1)
    waves = [form[k][0] if k < len(form) else 3 for k in range(len(anchors) - 1)] if subs == "book" else subs
    c["subdivisions"] = [{"waves": w} if w else "UNVERIFIED" for w in waves]
    if inval is not None:
        c["invalidation"] = {"price": inval}
    return c


LARGEST = count("zigzag", -1, [(1, 1200), (2, 1100), (3, 1150), (4, 1000)], complete=True)


def td(current, *, forming=None, pool=None):
    return {"_largest": LARGEST, "_pool": pool if pool is not None else [current], "_following": current,
            "_forming": forming, "_key_swings": [], "largest": {"pattern": "zigzag", "direction": -1}}


class Checks(unittest.TestCase):
    def test_consistent_answer_has_no_reason(self):
        self.assertEqual(CR.checks(1, 950.0, [1100.0, 1150.0], 1000.0, 1050.0), [])

    def test_invalidation_on_the_side_of_a_next_level(self):
        self.assertIn("inval_side", CR.checks(1, 1200.0, [1100.0], 1000.0, 1050.0))

    def test_trend_word_against_the_invalidation(self):
        self.assertIn("trend_mismatch", CR.checks(-1, 950.0, [], 1000.0, None))

    def test_next_level_already_passed(self):
        self.assertIn("target_passed", CR.checks(1, 950.0, [1040.0], 1000.0, 1050.0))

    def test_no_invalidation(self):
        self.assertIn("no_invalidation", CR.checks(1, None, [], 1000.0, None))


class Readings(unittest.TestCase):
    def assert_consistent(self, r, rows):
        """R3 on the count (the next levels away from its invalidation); the trend word is Q1 (R7, round 4 fix 1)."""
        last = rows[-1].close
        if r["invalidation"] is not None:
            for x in r["next"]:
                self.assertLess((r["invalidation"] - last) * (x - last), 0, r)
        self.assertEqual(r["status"], "AMBIGUOUS" if set(r["reasons"]) - {"largest_unresolved"} else "PRIMARY")

    def test_last_wave_beyond_the_previous_wave_is_complete_or_extending(self):
        cur = count("zigzag", 1, [(4, 1000), (5, 1080), (6, 1040), (7, 1100)], complete=False, inval=1040)
        rows = bars([(t, 1210 - 10 * t, 1190 - 10 * t, 1200 - 10 * t) for t in (1, 2, 3)] +
                    [(4, 1010, 1000, 1005), (5, 1080, 1070, 1075), (6, 1050, 1040, 1045), (7, 1100, 1090, 1095),
                     (8, 1095, 1085, 1090)])
        r = CR.build(td(cur), rows, P)
        self.assertEqual(r["wave"]["label"], "C")
        self.assertEqual(r["wave"]["state"], "complete_or_extending")
        self.assertIn("complete_or_extending", r["reasons"])
        self.assertEqual(r["deciding_level"], 1100.0)                 # beyond it: extending
        self.assertTrue(all(x > 1100 for x in r["next"]), r["next"])  # nothing already passed
        self.assert_consistent(r, rows)
        # owner G0 round 2b fix 5: next levels or the reason - never neither
        self.assertEqual(r["next_note"], None if r["next"] else r["next_note"])
        self.assertTrue(r["next"] or r["next_note"] in ("passed", "none"))

    def test_a_correction_points_to_the_next_leg_and_the_trend_beyond_it(self):
        cur = count("impulse", 1, [(4, 1000), (5, 1080), (6, 1030)], complete=False, inval=1000)
        rows = bars([(t, 1210 - 10 * t, 1190 - 10 * t, 1200 - 10 * t) for t in (1, 2, 3)] +
                    [(4, 1010, 1000, 1005), (5, 1080, 1070, 1075), (6, 1040, 1030, 1035), (7, 1045, 1035, 1040)])
        r = CR.build(td(cur), rows, P)
        self.assertEqual((r["wave"]["label"], r["trend"]), ("2", "up"))   # wave 2 down, the count expects up
        self.assertNotIn("trend_mismatch", r["reasons"])
        self.assertTrue(r["next"] and all(x > 1080 for x in r["next"]), r["next"])   # wave 3 levels
        self.assert_consistent(r, rows)

    def test_a_finished_correction_moves_the_count_to_the_next_wave(self):
        cur = count("impulse", 1, [(4, 1000), (5, 1080), (6, 1030)], complete=False, inval=1000)
        rows = bars([(t, 1210 - 10 * t, 1190 - 10 * t, 1200 - 10 * t) for t in (1, 2, 3)] +
                    [(4, 1010, 1000, 1005), (5, 1080, 1070, 1075), (6, 1040, 1030, 1035), (7, 1100, 1090, 1095)])
        r = CR.build(td(cur), rows, P)
        self.assertEqual(r["wave"]["label"], "3")
        self.assertEqual([x["label"] for x in r["labels"] if x["degree"] == 0][-3:], ["1", "2", "3?"])

    def test_price_beyond_a_completed_count_extends_its_last_wave(self):
        cur = count("zigzag", 1, [(4, 1000), (5, 1080), (6, 1040), (7, 1100)], complete=True)
        rows = bars([(t, 1210 - 10 * t, 1190 - 10 * t, 1200 - 10 * t) for t in (1, 2, 3)] +
                    [(4, 1010, 1000, 1005), (5, 1080, 1070, 1075), (6, 1050, 1040, 1045), (7, 1100, 1090, 1095),
                     (8, 1120, 1105, 1115)])
        r = CR.build(td(cur), rows, P)
        self.assertEqual(r["trend"], "range")          # round 4 fix 1: a zigzag inside a larger zigzag - both corrective
        self.assertEqual(r["labels"][-1]["price"], 1120)              # the C label moves to the new extreme
        self.assertEqual(r["wave"]["state"], "complete_or_extending")

    def test_after_a_complete_count_the_reaction_is_read_and_no_child_label_stands(self):
        cur = count("zigzag", 1, [(4, 1000), (5, 1080), (6, 1040), (7, 1100)], complete=True)
        sub = count("zigzag", -1, [(7, 1100), (8, 1080), (9, 1090), (10, 1070)], complete=False)
        rows = bars([(t, 1210 - 10 * t, 1190 - 10 * t, 1200 - 10 * t) for t in (1, 2, 3)] +
                    [(4, 1010, 1000, 1005), (5, 1080, 1070, 1075), (6, 1050, 1040, 1045), (7, 1100, 1090, 1095),
                     (8, 1085, 1080, 1082), (9, 1090, 1085, 1088), (10, 1075, 1070, 1072)])
        r = CR.build(td(cur, forming=sub), rows, P)
        self.assertEqual((r["wave"]["state"], r["trend"], r["invalidation"]), ("complete", "range", 1100.0))
        self.assertFalse([x for x in r["labels"] if x["degree"] == 1])   # its parent leg has no label yet
        self.assertTrue(all(x < 1070 for x in r["next"]))                # retracement levels not yet reached
        self.assert_consistent(r, rows)

    def test_child_labels_only_inside_the_forming_parent_leg(self):
        cur = count("zigzag", 1, [(4, 1000), (5, 1080), (6, 1040), (9, 1070)], complete=False, inval=1040)
        sub = count("impulse", 1, [(6, 1040), (7, 1060), (8, 1050), (9, 1070)], complete=False)
        rows = bars([(t, 1210 - 10 * t, 1190 - 10 * t, 1200 - 10 * t) for t in (1, 2, 3)] +
                    [(4, 1010, 1000, 1005), (5, 1080, 1070, 1075), (6, 1050, 1040, 1045), (7, 1060, 1055, 1058),
                     (8, 1055, 1050, 1052), (9, 1070, 1062, 1068)])
        r = CR.build(td(cur, forming=sub), rows, P)
        zero = [x for x in r["labels"] if x["degree"] == 0]
        one = [x for x in r["labels"] if x["degree"] == 1]
        self.assertTrue(one and zero)
        self.assertEqual([x["label"] for x in one], ["(i)", "(ii)", "(iii)?"])   # round 4 fix 3: every leg labelled
        self.assertTrue(all(6 < x["t"] <= 9 for x in one))                # inside the parent leg B..C
        self.assertLessEqual(len(r["labels"]), CR.MAX_LABELS)


class Combination(unittest.TestCase):
    def test_a_y_short_of_w_is_ambiguous(self):
        self.assertEqual(CR._combination(["0", "W", "X", "Y"], [100.0, 130.0, 110.0, 125.0]), ["y_not_beyond_w"])
        self.assertEqual(CR._combination(["0", "W", "X", "Y"], [100.0, 130.0, 110.0, 140.0]), [])
        self.assertEqual(CR._combination(["0", "W", "X", "Y", "X", "Z"], [200.0, 170.0, 190.0, 160.0, 175.0, 165.0]),
                         ["y_not_beyond_w"])                     # Z short of Y (down)
        self.assertEqual(CR._combination(["0", "A", "B", "C"], [100.0, 130.0, 110.0, 125.0]), [])

    def test_the_reading_lists_the_reason(self):
        cur = count("double_three", 1, [(4, 1000), (5, 1080), (6, 1040), (7, 1070)], complete=True)
        rows = bars([(t, 1210 - 10 * t, 1190 - 10 * t, 1200 - 10 * t) for t in (1, 2, 3)] +
                    [(4, 1010, 1000, 1005), (5, 1080, 1070, 1075), (6, 1050, 1040, 1045), (7, 1070, 1060, 1065),
                     (8, 1062, 1055, 1058)])
        r = CR.build(td(cur), rows, P)
        self.assertIn("y_not_beyond_w", r["reasons"])
        self.assertEqual(r["status"], "AMBIGUOUS")


class Primary(unittest.TestCase):
    def test_the_highest_weight_reading_is_primary(self):
        light = count("zigzag", 1, [(1, 10), (2, 20), (3, 15), (4, 30)], complete=False, weight=30.0)
        heavy = count("double_three", 1, [(1, 10), (2, 20), (3, 15), (4, 30)], complete=False, weight=70.0,
                      status="INSUFFICIENT_DATA")
        out = TD.discrimination([light, heavy], 25.0, P)
        self.assertEqual(out["primary"]["pattern"], "double_three")
        self.assertIs(TD._best([light, heavy]), heavy)


class Origin(unittest.TestCase):
    def test_an_origin_not_confirmed_starts_the_count_unverified(self):
        """Owner G0 round 2b fix 2 (prompt 6 N5)."""
        cur = count("zigzag", 1, [(4, 1000), (5, 1080), (6, 1040), (7, 1100)], complete=False, inval=1040)
        rows = bars([(t, 1210 - 10 * t, 1190 - 10 * t, 1200 - 10 * t) for t in (1, 2, 3)] +
                    [(4, 1010, 1000, 1005), (5, 1080, 1070, 1075), (6, 1050, 1040, 1045), (7, 1100, 1090, 1095),
                     (8, 1095, 1085, 1090)])
        seen = CR.build(dict(td(cur), origin={"status": "VERIFIED"}), rows, P)
        self.assertNotEqual(seen["status"], "UNVERIFIED")
        cut = CR.build(dict(td(cur), origin={"status": "UNVERIFIED", "bars_from_edge": 0}), rows, P)
        self.assertEqual(cut["status"], "UNVERIFIED")
        self.assertEqual(cut["reasons"][0], "origin_not_visible")


class Subdivision(unittest.TestCase):
    """Owner G0 round 2b fix 3."""
    ANCH = [(4, 1000), (5, 1080), (6, 1040), (7, 1100)]

    def test_a_leg_never_resolved_or_with_the_wrong_waves_is_named(self):
        self.assertEqual(CR.leg_problems(count("zigzag", 1, self.ANCH, complete=True), forming=False), [])
        self.assertEqual(CR.leg_problems(count("zigzag", 1, self.ANCH, complete=True, subs=[5, None, 5]), forming=False),
                         [("unchecked", 1)])
        self.assertEqual(CR.leg_problems(count("zigzag", 1, self.ANCH, complete=True, subs=[3, 3, 5]), forming=False),
                         [("subdivision", 0)])
        self.assertEqual(CR.leg_problems(count("zigzag", 1, self.ANCH, complete=False, subs=[5, 3, None]), forming=True),
                         [])                                            # the forming leg is still building

    def test_w_and_y_of_a_double_three_must_be_corrective(self):
        single = count("double_three", 1, self.ANCH, complete=True, subs=[None, 3, 3])     # W a single swing
        five = count("double_three", 1, self.ANCH, complete=True, subs=[3, 3, 5])          # Y an impulse
        self.assertEqual(CR.leg_problems(single, forming=False), [("unchecked", 0)])
        self.assertEqual(CR.leg_problems(five, forming=False), [("subdivision", 2)])

    def test_the_count_whose_legs_pass_is_drawn_first(self):
        heavy = count("double_three", 1, self.ANCH, complete=True, weight=80.0, subs=[3, 3, 5])
        light = count("zigzag", 1, self.ANCH, complete=True, weight=40.0)
        self.assertIs(CR.clean_first([heavy, light])[0], light)
        rows = bars([(t, 1210 - 10 * t, 1190 - 10 * t, 1200 - 10 * t) for t in (1, 2, 3)] +
                    [(4, 1010, 1000, 1005), (5, 1080, 1070, 1075), (6, 1050, 1040, 1045), (7, 1100, 1090, 1095),
                     (8, 1095, 1085, 1090)])
        r = CR.build(td(heavy), rows, P)
        self.assertIn("leg_subdivision", r["reasons"])
        self.assertNotEqual(r["status"], "PRIMARY")
        u = CR.build(td(count("zigzag", 1, self.ANCH, complete=False, subs=[None, 3, None])), rows, P)
        self.assertEqual(u["status"], "UNVERIFIED")
        self.assertIn("leg_unchecked", u["reasons"])


class ActionArea(unittest.TestCase):
    """Owner G0 round 4 fix 5 (round 2b fix 4; order 16 item 12): the trend side, two measurements, edges = lowest /
    highest member, no tolerance, no minimum width."""
    FIBS = [1100.0 - 100.0 * float(r) for r in P.prior_retracements]

    def test_nearest_retracement_and_nearest_swing_make_the_band(self):
        sw = [NS(price=1020.0, kind="LOW", t=5), NS(price=1090.0, kind="HIGH", t=6)]
        a = CR.action_area(1, 1095.0, (1000.0, 1100.0), sw, P)
        f = min((x for x in self.FIBS if 1000 < x < 1095), key=lambda x: abs(x - 1095.0))
        self.assertEqual((a["side"], a["low"], a["high"]), ("demand", round(min(f, 1090.0), 2), round(max(f, 1090.0), 2)))
        self.assertEqual(a["measures"], ["retracement", "swing"])
        wide = CR.action_area(1, 1095.0, (1000.0, 1100.0), [NS(price=1001.0, kind="LOW", t=5)], P)
        self.assertEqual((wide["low"], wide["high"]), (1001.0, round(f, 2)))     # far apart: no tolerance drops it

    def test_no_area_in_a_range_on_the_wrong_side_or_with_one_measurement(self):
        sw = [NS(price=1050.0, kind="LOW", t=5)]
        self.assertIsNone(CR.action_area(0, 1095.0, (1000.0, 1100.0), sw, P))                 # range
        self.assertIsNone(CR.action_area(1, 1095.0, (1000.0, 1100.0), [NS(price=1150.0, kind="HIGH", t=5)], P))
        self.assertIsNone(CR.action_area(1, 1095.0, (1000.0, 1100.0), [], P))                  # retracement alone
        down = CR.action_area(-1, 1005.0, (1100.0, 1000.0), [NS(price=1060.0, kind="HIGH", t=5)], P)
        self.assertEqual(down["side"], "supply")
        self.assertTrue(1005.0 < down["low"] < down["high"] < 1100.0)

    def test_the_latest_leg_in_the_trend_direction(self):
        rows = bars([(1, 1100, 1090, 1095), (2, 1060, 1000, 1005), (3, 1050, 1010, 1040)])
        anchors = [(0, 1200.0), (1, 1100.0), (2, 1000.0)]            # a correction down ...
        self.assertEqual(CR.trend_leg(1, anchors, rows), (1000.0, 1050.0))   # ... the up move since its end
        self.assertEqual(CR.trend_leg(-1, anchors, rows), (1100.0, 1000.0))
        self.assertIsNone(CR.trend_leg(0, anchors, rows))


class TrendFromLarger(unittest.TestCase):
    """Owner G0 round 4 fix 1: Q1 from the larger structure, never from the current wave."""
    def test_a_correction_gives_the_trend_it_corrects_or_range(self):
        down_wxy = count("double_three", -1, [(1, 300), (2, 200), (3, 260), (4, 190)], complete=False)
        imp_up = count("impulse", 1, [(0, 100), (1, 300)], complete=True)
        flat_up = count("flat", 1, [(0, 100), (1, 300)], complete=True)
        self.assertEqual(CR.q1_trend(down_wxy, None), 1)            # never "down" from the correction itself
        self.assertEqual(CR.q1_trend(down_wxy, imp_up), 1)
        self.assertEqual(CR.q1_trend(down_wxy, flat_up), 0)         # the larger is corrective too: range
        self.assertEqual(CR.q1_trend(count("impulse", -1, [(1, 300), (2, 200)], complete=False), flat_up), -1)

    def test_the_reading_says_range(self):
        cur = count("zigzag", 1, [(4, 1000), (5, 1080), (6, 1040), (7, 1100)], complete=False, inval=1040)
        rows = bars([(t, 1210 - 10 * t, 1190 - 10 * t, 1200 - 10 * t) for t in (1, 2, 3)] +
                    [(4, 1010, 1000, 1005), (5, 1080, 1070, 1075), (6, 1050, 1040, 1045), (7, 1100, 1090, 1095)])
        r = CR.build(td(cur), rows, P)
        self.assertEqual(r["trend"], "range")
        self.assertIsNone(r["area"])                                   # no trend side in a range


class LargestUnresolved(unittest.TestCase):
    """Owner G0 round 4 fix 2."""
    ROWS = bars([(t, 1210 - 10 * t, 1190 - 10 * t, 1200 - 10 * t) for t in (1, 2, 3)] +
                [(4, 1010, 1000, 1005), (5, 1080, 1070, 1075), (6, 1050, 1040, 1045), (7, 1100, 1090, 1095)])

    def test_named_in_details_not_drawn_and_the_working_count_carries_on(self):
        bad = count("flat", -1, [(1, 1200), (2, 1100), (3, 1150), (4, 1000)], complete=True, subs=[3, 5, None])
        cur = count("zigzag", 1, [(4, 1000), (5, 1080), (6, 1040), (7, 1100)], complete=False, inval=1040)
        r = CR.build(dict(td(cur), _largest=bad), self.ROWS, P)
        self.assertEqual(r["unresolved"], {"pattern": "flat", "direction": "down",
                                           "legs": ["Leg B: 5 waves, needs 3", "Leg C: inner waves not readable as 3 or 5"]})
        self.assertIn("largest_unresolved", r["reasons"])
        self.assertNotEqual(r["status"], "UNVERIFIED")                 # the working count's own legs pass
        self.assertEqual([x["label"] for x in r["labels"] if x["degree"] == 0], ["A", "B", "C?"])   # flat not drawn
        self.assertIsNone(r["larger"])
        self.assertEqual(r["trend"], "down")                           # the working zigzag up corrects a down trend

    def test_a_clean_count_of_the_same_span_is_preferred(self):
        self.assertTrue(TD.legs_clean(count("flat", 1, [(1, 10), (2, 20), (3, 15), (4, 30)], complete=True)))
        self.assertFalse(TD.legs_clean(count("flat", 1, [(1, 10), (2, 20), (3, 15), (4, 30)], complete=True,
                                             subs=[3, 5, 5])))


class NextOrReason(unittest.TestCase):
    def test_every_reading_has_next_levels_or_the_reason(self):
        cur = count("zigzag", 1, [(4, 1000), (5, 1080), (6, 1040), (7, 1100)], complete=True)
        rows = bars([(t, 1210 - 10 * t, 1190 - 10 * t, 1200 - 10 * t) for t in (1, 2, 3)] +
                    [(4, 1010, 1000, 1005), (5, 1080, 1070, 1075), (6, 1050, 1040, 1045), (7, 1100, 1090, 1095),
                     (8, 1000, 900, 905)])                              # the reaction runs past every retracement level
        r = CR.build(td(cur), rows, P)
        self.assertEqual(r["next"], [])
        self.assertEqual(r["next_note"], "passed")


class AlternateDiffers(unittest.TestCase):
    def test_the_same_pattern_is_never_the_alternate(self):
        """Owner G0 round 2b fix 5: "triple_three or triple_three" is one reading - the alternate is another pattern."""
        a = count("double_three", 1, [(1, 10), (2, 20), (3, 15), (4, 30)], complete=False, weight=50.0)
        b = count("double_three", 1, [(1, 10), (2, 22), (3, 14), (4, 30)], complete=False, weight=49.0)
        c = count("zigzag", 1, [(1, 10), (2, 20), (3, 15), (4, 30)], complete=False, weight=48.0)
        out = TD.discrimination([a, b, c], 25.0, P)
        self.assertEqual(out["primary"]["pattern"], "double_three")
        self.assertEqual(out["alternate"]["pattern"], "zigzag")
        alone = TD.discrimination([a, b], 25.0, P)
        self.assertIsNone(alone["alternate"])
        self.assertEqual(alone["status"], "PRIMARY")


    def test_the_alternate_differs_from_the_count_drawn(self):
        """Owner G0 round 2b fix 5: the drawn count need not be the weighed primary - when the weighed alternate names the
        drawn form, the alternate shown is the weighed primary; when both name it, there is no alternate."""
        rows = bars([(t, 1210 - 10 * t, 1190 - 10 * t, 1200 - 10 * t) for t in (1, 2, 3)] +
                    [(4, 1010, 1000, 1005), (5, 1080, 1070, 1075), (6, 1050, 1040, 1045), (7, 1070, 1060, 1065)])
        cur = count("zigzag", 1, [(4, 1000), (5, 1080), (6, 1040), (7, 1070)], complete=False, inval=1000)
        view = lambda pattern: {"pattern": pattern, "anchors": [], "weight": 1.0}
        disc = {"status": "AMBIGUOUS", "primary": view("flat"), "alternate": view("zigzag"), "deciding_level": None}
        r = CR.build(td(cur), rows, P, disc=disc)
        self.assertEqual(r["alternate"]["pattern"], "flat")
        self.assertIn("margin", r["reasons"])
        one = CR.build(td(cur), rows, P, disc=dict(disc, primary=view("zigzag")))
        self.assertIsNone(one["alternate"])
        self.assertNotIn("margin", one["reasons"])

    def test_primary_and_alternate_are_weighed_among_counts_whose_legs_pass(self):
        """Owner G0 round 2b fix 3: a heavier count with an unresolved leg is not the weighed primary when a clean one
        exists (discrimination re-orders by weight)."""
        heavy = count("zigzag", 1, [(1, 10), (2, 20), (3, 15), (4, 30)], complete=False, weight=60.0, subs=[None, 3, 5])
        clean = count("double_three", 1, [(1, 10), (2, 22), (3, 14), (4, 30)], complete=False, weight=50.0)
        pool = CR.clean_first([heavy, clean])
        ok = [c for c in pool if not CR.leg_problems(c, forming=not c.get("complete"))]
        self.assertEqual(TD.discrimination(ok or pool, 25.0, P)["primary"]["pattern"], "double_three")
        self.assertEqual(TD.discrimination(pool, 25.0, P)["primary"]["pattern"], "zigzag")     # without the filter


class FlatB(unittest.TestCase):
    def test_a_short_b_lowers_the_flat_weight_and_reports_its_percent(self):
        def flat(status):
            c = count("flat", 1, [(1, 10), (2, 20), (3, 15), (4, 30)], complete=True)
            c["guides"] = {"flat_b_min": {"status": status, "retracement": .49}, "other": {"status": PASS}}
            return c
        short, _ = raw_weight(flat(WARN), P)
        same, why = raw_weight(flat(WARN), Policy(flat_short_b_factor=1.0))
        self.assertAlmostEqual(short, same * P.flat_short_b_factor)
        self.assertIn("flat B 49% of A", why_text(raw_weight(flat(WARN), P)[1]))
        self.assertIsNone(raw_weight(flat(PASS), P)[1]["short_b"])

    def test_the_reading_reports_b_percent(self):
        cur = count("flat", -1, [(4, 1000), (5, 900), (6, 950), (7, 880)], complete=False, inval=1000)
        self.assertEqual(CR._b_pct(cur), 50.0)


class WholePath(unittest.TestCase):
    # A higher high first, a five down from it (two degrees), then a zigzag up whose C is still forming.
    PATH = NB.path([1000, (1200, "C", 1), (900, "M", 2), (1000, "M", 1), (950, "C", 1), (1030, "M", 0)])

    def test_largest_first_and_every_child_has_a_parent(self):
        rows = NB.bars(self.PATH)
        r = CR.readings({"x": rows})["x"]
        zero = [x for x in r["labels"] if x["degree"] == 0]
        self.assertTrue(zero, "the largest structure is labelled")
        # the forming leg's own sub-count (R1); AMW-MAP inner waves (kind "inner", MAP-Q1) cover every completed leg
        one = [x for x in r["labels"] if x["degree"] == 1 and x.get("kind") is None]
        if one:
            self.assertGreaterEqual(min(x["t"] for x in one), sorted(x["t"] for x in zero)[-2])
        inner = [x for x in r["labels"] if x.get("kind") == "inner"]
        self.assertTrue(all(any(z["label"] == x["beside"] for z in zero) for x in inner if x.get("beside")))
        self.assertEqual(r["status"], "AMBIGUOUS" if r["reasons"] else "PRIMARY")

    def test_no_look_ahead(self):
        rows = NB.bars(self.PATH)
        cut = rows[len(rows) * 3 // 4]["t"]
        a = CR.readings({"x": rows}, cutoff=cut)
        b = CR.readings({"x": [r for r in rows if r["t"] <= cut]})
        self.assertEqual(a, b)

    def test_the_larger_timeframe_is_the_smaller_ones_context(self):
        rows = NB.bars(self.PATH)
        slow = NB.bars(self.PATH, step=4 * NB.STEP)
        out = CR.readings({"small": rows, "big": slow})
        self.assertEqual((out["small"]["context"] or {}).get("timeframe"), "big")
        self.assertIsNone(out["big"]["context"])


    def test_one_instrument_one_count_per_degree(self):
        """Owner G0 round 2b fix 1: every smaller timeframe shows the highest timeframe's count and trend word."""
        rows = NB.bars(self.PATH)
        slow = NB.bars(self.PATH, step=4 * NB.STEP)
        out = CR.readings({"small": rows, "big": slow})
        big, small = out["big"], out["small"]
        for k in CR.SHARED:
            self.assertEqual(small.get(k), big.get(k), k)
        first = rows[0]["t"]
        self.assertEqual([x for x in small["labels"] if x["degree"] == 0],
                         [x for x in big["labels"] if x["degree"] == 0 and x["t"] >= first])
        window = CR._leg_window(big, 4 * NB.STEP)
        one = [x for x in small["labels"] if x["degree"] == 1]
        self.assertTrue(not one or (window and all(window[0] < x["t"] <= window[1] for x in one)))

    def test_a_label_before_the_first_bar_is_not_on_the_smaller_chart(self):
        top = {"labels": [{"t": 10, "price": 1.0, "label": "A", "degree": 0},
                          {"t": 50, "price": 2.0, "label": "B", "degree": 0},
                          {"t": 90, "price": 1.5, "label": "C?", "degree": 0}],
               "wave": {"label": "C", "state": "forming", "pattern": "zigzag"}, "trend": "down"}
        # round 7 F1: C of a zigzag holds a five - its subdivision is (i)-(v) (a W-X-Y inside it would mix degrees)
        own = {"labels": [{"t": 60, "price": 1.9, "label": "1", "degree": 0},
                          {"t": 70, "price": 1.95, "label": "2", "degree": 0},
                          {"t": 40, "price": 1.2, "label": "3", "degree": 0}], "key_highs": [], "key_lows": []}
        r = CR.one_count(top, "big", own, first_t=30)
        self.assertEqual([x["label"] for x in r["labels"] if x["degree"] == 0], ["B", "C?"])
        # round 4 fix 3: Y lies before the wave - the pattern is not whole inside it, so it is not drawn at all
        self.assertEqual([x["label"] for x in r["labels"] if x["degree"] == 1], [])
        self.assertEqual(r["trend"], "down")
        own["labels"][2] = {"t": 85, "price": 1.5, "label": "3", "degree": 0}
        r = CR.one_count(top, "big", own, first_t=30)
        self.assertEqual([x["label"] for x in r["labels"] if x["degree"] == 1], ["(i)", "(ii)", "(iii)"])

    def test_every_leg_or_none_and_nothing_after_the_wave(self):
        """Owner G0 round 4 fix 3: (a) ... (c) without (b) is never drawn; a label after the wave's end is not its
        subdivision; a larger chart's degree-1 count is shown at the same prices on a smaller chart."""
        self.assertTrue(CR._whole(["(a)", "(b)", "(c)"]) and CR._whole(["(i)", "(ii)", "(iii)?"]))
        self.assertFalse(CR._whole(["(a)", "(c)"]) or CR._whole(["(c)", "(c)"]) or CR._whole(["(a)?", "(b)"]))
        top = {"labels": [{"t": 50, "price": 2.0, "label": "X", "degree": 0}, {"t": 90, "price": 1.0, "label": "Y?", "degree": 0}],
               "wave": {"label": "Y", "state": "complete_or_extending"}, "trend": "up"}
        own = {"labels": [{"t": 60, "price": 1.6, "label": "A", "degree": 0, "g": 1},
                          {"t": 70, "price": 1.8, "label": "B", "degree": 0, "g": 1},
                          {"t": 90, "price": 1.0, "label": "C", "degree": 0, "g": 1},
                          {"t": 95, "price": 1.3, "label": "A", "degree": 0, "g": 2},
                          {"t": 99, "price": 1.1, "label": "B", "degree": 0, "g": 2}]}
        r = CR.one_count(top, "big", own, first_t=0, span=1)
        self.assertEqual([(x["t"], x["label"]) for x in r["labels"] if x["degree"] == 1], [(60, "(a)"), (70, "(b)"), (90, "(c)")])
        # a bar's t is its close time (as ATP sends it): the larger bar closing at t holds the smaller bars of (t - 5, t]
        rows = [NS(t=t, high=h, low=lo) for t, h, lo in ((58, 1.65, 1.6), (61, 1.7, 1.62), (71, 1.8, 1.7), (88, 1.2, 1.0))]
        shared = ([{"t": 60, "price": 1.6, "label": "(a)", "degree": 1}, {"t": 70, "price": 1.8, "label": "(b)", "degree": 1},
                   {"t": 90, "price": 1.0, "label": "(c)", "degree": 1}], 5)
        self.assertEqual(CR._mapped(shared[0], 5, rows), None)            # 1.8 is only in the NEXT larger bar (71)
        rows.append(NS(t=68, high=1.8, low=1.75))
        self.assertEqual([x["t"] for x in CR._mapped(shared[0], 5, rows)], [58, 68, 88])



class TradeSide(unittest.TestCase):
    """Owner G0 round 5 fixes 1-3 (R10-R12): the Q1-side plan after a correction."""

    ROWS = [NS(t=t, open=c, high=h, low=lo, close=c) for t, h, lo, c in
            ((1, 20, 19, 19.5), (2, 19.6, 12, 12.5), (3, 16, 12.4, 15.5), (4, 15.8, 10, 10.2), (5, 13, 10.1, 12.8),
             (6, 12.9, 11.2, 11.4), (7, 14.2, 11.3, 14.0), (8, 14.1, 12.6, 12.9))]

    def test_the_correction_end_only_when_q1_is_against_the_corrective_wave(self):
        zz = {"pattern": "zigzag"}
        a = [(1, 20.0), (2, 12.0), (3, 16.0), (4, 10.0)]
        self.assertEqual(CR.correction_end(zz, a, self.ROWS, 1), (4, 10.0))
        self.assertIsNone(CR.correction_end(zz, a, self.ROWS, -1))          # Q1 with the wave: the count's own plan
        self.assertIsNone(CR.correction_end({"pattern": "impulse"}, a, self.ROWS, 1))
        self.assertIsNone(CR.correction_end(zz, a, self.ROWS, 0))

    def test_the_new_move_states_its_wave_with_pr_and_tr(self):
        got = CR.new_move({"pattern": "impulse", "anchors": [(4, 10.0), (5, 13.0), (6, 11.2), (7, 14.2)]}, self.ROWS, 1)
        # the pullback to 12.6 (bar 8) is not beyond wave 2's end 11.2: wave 3 is still the forming wave (R5)
        self.assertEqual((got["wave"], got["direction"]), ("3", "up"))
        self.assertEqual([x.split(" (")[0] for x in got["legs"]], ["1 at 13.00", "2 at 11.20", "3 at 14.20"])
        self.assertIn("PR 0.60 of 1", got["legs"][1])                          # wave 2 against wave 1
        self.assertIn("PR 1.00 of 1", got["legs"][2])                          # wave 3 against wave 1 (3.0 / 3.0)
        four = CR.new_move({"pattern": "impulse", "anchors": [(4, 10.0), (5, 13.0), (6, 11.2), (7, 14.2), (8, 12.6)]},
                           self.ROWS, 1)
        self.assertEqual(four["wave"], "4")
        self.assertIn("PR 0.53 of 3", four["legs"][3])                         # wave 4 against wave 3
        bare = CR.new_move({"pattern": None, "anchors": [(4, 10.0), (7, 14.2)]}, self.ROWS, 1)
        self.assertEqual(bare["wave"], "1 (or A)")                             # no judged count: the bare leg
        self.assertIsNone(CR.new_move(None, self.ROWS, 1))

    def test_plan_levels_lie_beyond_the_extreme_reached_or_say_why_not(self):
        pol = Policy()
        count = [(1, 20.0), (2, 12.0), (3, 16.0), (4, 10.0)]
        nxt, note = CR.plan_levels(None, count, (4, 10.0), 14.2, 1, [NS(kind="HIGH", price=19.0), NS(kind="LOW", price=9.0)], pol)
        self.assertEqual((nxt, note), ([15.0, 16.0], None))                  # 50 % of the correction, then B's end
        self.assertTrue(all(x > 14.2 for x in nxt))
        nxt, note = CR.plan_levels(None, count, (4, 10.0), 25.0, 1, [], pol)
        self.assertEqual((nxt, note), ([], "passed"))
        self.assertEqual(CR.plan_levels(None, [(4, 10.0)], (4, 10.0), 10.0, 1, [], pol), ([], "none"))

    def test_the_panel_shows_the_plan_and_checks_its_own_values(self):
        rows = [{"t": r.t, "open": r.open, "high": r.high, "low": r.low, "close": r.close} for r in self.ROWS]
        top = {"status": "AMBIGUOUS", "trend": "up", "invalidation": 20.0, "next": [8.0], "reasons": ["inval_side", "margin"],
               "_count_checks": ["inval_side"], "_anchors": [(1, 20.0), (2, 12.0), (3, 16.0), (4, 10.0)], "_end": (4, 10.0)}
        real = TD.after_count
        TD.after_count = lambda *a, **k: {"pattern": "impulse", "anchors": [(4, 10.0), (5, 13.0), (6, 11.2), (7, 14.2)]}
        try:
            CR.trade_side(top, "big", ["big"], {"big": rows}, {"big": []}, Policy(), 1)
        finally:
            TD.after_count = real
        self.assertEqual((top["invalidation"], top["count_invalidation"]), (10.0, 20.0))
        self.assertEqual(top["new_move"]["wave"], "3")
        self.assertTrue(top["next"] and all(x > 14.2 for x in top["next"]))
        self.assertNotIn("inval_side", top["reasons"])                          # the count's own check no longer applies
        self.assertEqual(top["reasons"], ["margin"])
        self.assertEqual(CR.checks(1, 10.0, [9.0], 12.9, 14.2)[:1], ["inval_side"])  # a failure would be AMBIGUOUS

class Round6(unittest.TestCase):
    """Owner G0 round 6 fixes 1-3 (R13, R14): every rule on the new move (R-D3), its form checks Q1, it is drawn."""

    def test_r_d3_a_mixed_diagonal_fails_and_both_proper_ones_pass(self):
        from ew_rules import evaluate
        from ew_types import FAIL, PASS
        mixed = [0.0, 471.0, 108.0, 995.0, 665.0]               # 3 > 1 but 4 < 2, no 4-1 overlap
        self.assertEqual(evaluate("leading", mixed)["rules"]["diagonal_lengths"], FAIL)
        self.assertEqual(evaluate("impulse", mixed)["rules"]["wave_4_territory"], PASS)
        self.assertEqual(evaluate("leading", [0.0, 100.0, 20.0, 170.0, 80.0])["rules"]["diagonal_lengths"], PASS)  # expanding
        self.assertEqual(evaluate("leading", [0.0, 200.0, 50.0, 200.0, 120.0])["rules"]["diagonal_lengths"], PASS)  # contracting
        self.assertEqual(evaluate("leading", [0.0, 100.0, 20.0, 170.0, 110.0])["rules"]["diagonal_lengths"], FAIL)  # 3 > 1, 4 < 2

    def _side(self, after):
        rows = [{"t": r.t, "open": r.open, "high": r.high, "low": r.low, "close": r.close} for r in TradeSide.ROWS]
        top = {"status": "PRIMARY", "trend": "up", "invalidation": 20.0, "reasons": [], "_count_checks": [],
               "deciding_level": None, "_anchors": [(1, 20.0), (2, 12.0), (3, 16.0), (4, 10.0)], "_end": (4, 10.0)}
        real = TD.after_count
        TD.after_count = lambda *a, **k: after
        try:
            CR.trade_side(top, "big", ["big"], {"big": rows}, {"big": []}, Policy(), 1)
        finally:
            TD.after_count = real
        return top

    def test_a_corrective_new_move_is_counter_trend_evidence(self):
        top = self._side({"pattern": "double_three", "anchors": [(4, 10.0), (5, 13.0), (6, 11.2), (7, 14.2)]})
        self.assertIn("new_move_corrective", top["reasons"])
        self.assertEqual((top["status"], top["deciding_level"], top["invalidation"]), ("AMBIGUOUS", 10.0, 10.0))
        motive_a = [(4, 10.0), (5, 13.0), (6, 11.2), (7, 14.2)]
        motive = self._side({"pattern": "impulse", "anchors": motive_a})
        self.assertNotIn("new_move_corrective", motive["reasons"])
        for form in ("leading", "extended_3"):
            self.assertNotIn("new_move_corrective", self._side({"pattern": form, "anchors": motive_a})["reasons"])
        self.assertIn("new_move_corrective", self._side({"pattern": "ending", "anchors": motive_a})["reasons"])
        short = self._side({"pattern": None, "anchors": [(4, 10.0), (7, 14.2)]})
        self.assertIn("new_move_unreadable", short["reasons"])
        self.assertNotIn("new_move_corrective", short["reasons"])
        self.assertEqual(short["status"], "PRIMARY" if set(short["reasons"]) == {"new_move_unreadable"} else "AMBIGUOUS")
        self.assertIsNone(short["_move"])                          # bare legs are stated, not drawn

    def test_the_new_move_goes_onto_every_chart_that_holds_it_whole(self):
        small = [{"t": t, "open": 0, "high": h, "low": lo, "close": 0} for t, h, lo in
                 ((10, 5, 4), (20, 9, 5), (30, 8, 6), (40, 12, 7), (50, 11, 8))]          # 10-unit bars
        big = [{"t": t, "open": 0, "high": 0, "low": 0, "close": 0} for t in (20, 40, 60)]   # 20-unit bars
        a = [(10, 4.0), (20, 9.0), (30, 6.0), (40, 12.0)]
        names = ["0", "1", "2", "3", "4", "5"]
        self.assertEqual(CR.move_points(a, small, small, names),
                         [{"t": 20, "price": 9.0, "label": "1"}, {"t": 30, "price": 6.0, "label": "2"},
                          {"t": 40, "price": 12.0, "label": "3"}])
        # a larger chart: 2 and 3 close in one bar -> the pattern cannot be drawn whole there
        self.assertEqual(CR.move_points(a, small, big, names), [])
        fine = [{"t": t, "open": 0, "high": h, "low": lo, "close": 0} for t, h, lo in
                ((15, 5, 4), (20, 9, 5), (25, 8, 6.5), (30, 7, 6), (35, 10, 7), (40, 12, 9))]  # 5-unit bars
        self.assertEqual([p["t"] for p in CR.move_points(a, small, fine, names)], [20, 30, 40])
        self.assertEqual(CR.move_points(a, small, fine[3:], names), [])               # pivot 1 not on this chart


if __name__ == "__main__":
    unittest.main()
