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
        last = rows[-1].close
        if r["invalidation"] is not None:
            for x in r["next"]:
                self.assertLess((r["invalidation"] - last) * (x - last), 0, r)
            self.assertEqual(r["trend"], "up" if r["invalidation"] < last else "down", r)
        self.assertEqual(r["status"], "AMBIGUOUS" if r["reasons"] else "PRIMARY")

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
        self.assertEqual(r["trend"], "up")
        self.assertEqual(r["labels"][-1]["price"], 1120)              # the C label moves to the new extreme
        self.assertEqual(r["wave"]["state"], "complete_or_extending")

    def test_after_a_complete_count_the_reaction_is_read_and_no_child_label_stands(self):
        cur = count("zigzag", 1, [(4, 1000), (5, 1080), (6, 1040), (7, 1100)], complete=True)
        sub = count("zigzag", -1, [(7, 1100), (8, 1080), (9, 1090), (10, 1070)], complete=False)
        rows = bars([(t, 1210 - 10 * t, 1190 - 10 * t, 1200 - 10 * t) for t in (1, 2, 3)] +
                    [(4, 1010, 1000, 1005), (5, 1080, 1070, 1075), (6, 1050, 1040, 1045), (7, 1100, 1090, 1095),
                     (8, 1085, 1080, 1082), (9, 1090, 1085, 1088), (10, 1075, 1070, 1072)])
        r = CR.build(td(cur, forming=sub), rows, P)
        self.assertEqual((r["wave"]["state"], r["trend"], r["invalidation"]), ("complete", "down", 1100.0))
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
        self.assertEqual([x["label"] for x in one], ["(i)", "(ii)"])     # the shared end keeps the parent's label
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
    """Owner G0 round 2b fix 4."""
    ROWS = bars([(t, 1000 + t + 10, 1000 + t - 10, 1000 + t) for t in range(1, 30)])     # typical range 20

    def test_two_measurements_that_agree_make_the_area_spanning_them(self):
        """Order 16 (C12): no minimum width - the area is the two agreeing measurements (the pair nearest the price)."""
        sw = [NS(price=1052.0, kind="HIGH", t=5)]
        a = CR.action_area(1, 1000.0, 1100.0, (1000.0, 1100.0), sw, self.ROWS, P)
        self.assertEqual(a["side"], "demand")
        self.assertEqual(a["measures"], ["retracement", "swing"])
        fibs = [1100.0 - 100.0 * float(r) for r in P.prior_retracements]
        f = min((x for x in fibs if abs(x - 1052.0) <= 20.0), key=lambda x: abs((x + 1052.0) / 2 - 1100.0))
        self.assertEqual((a["low"], a["high"]), (round(min(f, 1052.0), 2), round(max(f, 1052.0), 2)))

    def test_one_measurement_alone_or_the_wrong_side_gives_no_area(self):
        far = [NS(price=1090.0, kind="HIGH", t=5)]                                      # no retracement within 20
        self.assertIsNone(CR.action_area(1, 1000.0, 1100.0, (1000.0, 1100.0), far, self.ROWS, P))
        above = [NS(price=1150.0, kind="HIGH", t=5)]                                    # beyond the price: not trend side
        self.assertIsNone(CR.action_area(1, 1000.0, 1100.0, (1000.0, 1100.0), above, self.ROWS, P))
        self.assertIsNone(CR.action_area(None, 1000.0, 1100.0, (1000.0, 1100.0), far, self.ROWS, P))

    def test_a_smaller_timeframe_keeps_its_area_only_on_the_one_counts_trend_side(self):
        top = {"labels": [], "trend": "up", "wave": None}
        own = {"labels": [], "area": {"side": "supply", "low": 1.0, "high": 2.0}, "key_highs": [], "key_lows": []}
        self.assertIsNone(CR.one_count(top, "big", own, 0)["area"])
        own["area"]["side"] = "demand"
        self.assertEqual(CR.one_count(top, "big", own, 0)["area"]["side"], "demand")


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
        one = [x for x in r["labels"] if x["degree"] == 1]
        if one:
            self.assertGreaterEqual(min(x["t"] for x in one), sorted(x["t"] for x in zero)[-2])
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
        start = CR._leg_start(big)
        self.assertTrue(all(x["t"] > start for x in small["labels"] if x["degree"] == 1))

    def test_a_label_before_the_first_bar_is_not_on_the_smaller_chart(self):
        top = {"labels": [{"t": 10, "price": 1.0, "label": "A", "degree": 0},
                          {"t": 50, "price": 2.0, "label": "B", "degree": 0},
                          {"t": 90, "price": 1.5, "label": "C?", "degree": 0}],
               "wave": {"label": "C", "state": "forming", "pattern": "zigzag"}, "trend": "down"}
        own = {"labels": [{"t": 60, "price": 1.9, "label": "W", "degree": 0},
                          {"t": 70, "price": 1.95, "label": "X", "degree": 0},
                          {"t": 40, "price": 1.2, "label": "Y", "degree": 0}], "key_highs": [], "key_lows": []}
        r = CR.one_count(top, "big", own, first_t=30)
        self.assertEqual([x["label"] for x in r["labels"] if x["degree"] == 0], ["B", "C?"])
        self.assertEqual([x["label"] for x in r["labels"] if x["degree"] == 1], ["(w)", "(x)"])   # inside leg C only
        self.assertEqual(r["trend"], "down")


if __name__ == "__main__":
    unittest.main()
