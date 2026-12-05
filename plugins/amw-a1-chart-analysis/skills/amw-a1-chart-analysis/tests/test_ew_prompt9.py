"""Prompt 9 (Frost & Prechter additions, EWP notes): synthetic tests on made-up neutral numbers for every rule E1-E6,
guide F1-F14, OUT-1 / OUT-2 and the new Policy parameters. The order's own answer keys K-E1 .. K-E17 are private
(trade-data fixtures/amw_keys/K-EWP.json) and run in test_ew_prompt9_keys.py."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
sys.path.insert(0, os.path.dirname(__file__))

import ew_ewp as E  # noqa: E402
from ew_likelihood import assign, raw_weight  # noqa: E402
from ew_rules import evaluate, validate_count  # noqa: E402
from ew_types import FAIL, INSUFFICIENT, PASS, SPLIT, WARN, Policy, new_count  # noqa: E402

P = Policy()


class E1WaveFourVsThree(unittest.TestCase):
    def test_diagonal_and_impulse_wave4_beyond_wave3_start_fail(self):
        out = evaluate("leading", [50, 70, 60, 85, 58])                  # w4 27 > w3 25
        self.assertEqual(out["status"], FAIL)
        self.assertIn("EWP-M2", out["failed_ids"])
        self.assertIn("EWP-M2", evaluate("impulse", [50, 70, 60, 85, 58])["failed_ids"])

    def test_wave4_inside_wave3_passes(self):
        out = evaluate("leading", [50, 70, 60, 85, 68])
        self.assertEqual(out["rules"]["wave_4_vs_wave_3"], PASS)

    def test_equal_at_limit_band(self):
        out = evaluate("leading", [50, 70, 60, 85, 59.5], policy=Policy(rule_tolerance=1.0))
        self.assertEqual(out["rules"]["wave_4_vs_wave_3"], "EQUAL_AT_LIMIT")
        self.assertIn("EWP-M2", out["at_limit"])


class E2WaveThreeBeyondOne(unittest.TestCase):
    def test_wave3_short_of_wave1_end_fails_with_id(self):
        out = evaluate("impulse", [50, 80, 60, 75])
        self.assertEqual(out["failed_ids"], ["EWP-M3"])
        self.assertIn("EWP-M3", evaluate("ending", [50, 80, 60, 75])["failed_ids"])
        self.assertEqual(evaluate("impulse", [50, 80, 60, 95])["rules"]["wave_3_progress"], PASS)


class E3PointsAndPercent(unittest.TestCase):
    SPLIT_CASE = [2000, 2600, 2400, 3100, 2900, 3900]                    # points w3 700 > w1 600; percent 29.2 < 30.0

    def test_split_is_kept_flagged_and_weight_reduced(self):
        out = evaluate("impulse", self.SPLIT_CASE, complete=True)
        self.assertEqual(out["rules"]["wave_3_not_shortest"], PASS)
        self.assertEqual(out["rules"]["wave_3_not_shortest_pct"], SPLIT)
        self.assertEqual(out["split"], ["EWP-M4"])
        self.assertNotEqual(out["status"], FAIL)
        count = {"guides": {}, "split": out["split"]}
        raw_split, why = raw_weight(count, P)
        raw_plain, _ = raw_weight({"guides": {}}, P)
        self.assertAlmostEqual(raw_split, raw_plain * P.split_penalty)
        self.assertEqual(why["split"], ["EWP-M4"])

    def test_both_fail_and_both_pass(self):
        out = evaluate("impulse", [10, 20, 15, 22, 20, 32], complete=True)   # w3 shortest in points and percent
        self.assertEqual(out["status"], FAIL)
        self.assertTrue({"I-R2", "EWP-M4"} <= set(out["failed_ids"]))
        out = evaluate("impulse", [100, 120, 110, 150, 140, 160], complete=True)
        self.assertEqual((out["rules"]["wave_3_not_shortest"], out["rules"]["wave_3_not_shortest_pct"]), (PASS, PASS))

    def test_outcome_table_and_no_percent_without_positive_prices(self):
        self.assertEqual(E.shortest_outcome(PASS, FAIL), "SPLIT")
        self.assertEqual(E.shortest_outcome(FAIL, PASS), "SPLIT")
        self.assertEqual(E.shortest_outcome(FAIL, FAIL), FAIL)
        self.assertNotIn("wave_3_not_shortest_pct", evaluate("impulse", [0, 10, 4, 12, 11, 20], complete=True)["rules"])


class E4NoFiveEndsACorrection(unittest.TestCase):
    def test_five_in_a_corrective_position_fails(self):
        for pos in ("2", "4", "B", "X"):
            out = evaluate("impulse", [60, 40, 45, 30, 34, 25], position=pos, complete=True)
            self.assertIn("EWP-C0", out["failed_ids"])
        self.assertNotIn("correction_not_a_five", evaluate("impulse", [60, 40, 45, 30, 34, 25], position="C")["rules"])

    def test_labels_after_a_motive(self):
        self.assertEqual(E.labels_after_motive([5]), {"labels": ["A or 1"], "correction_complete": "NO", "id": "EWP-C0",
                                                      "reason": E.labels_after_motive([5])["reason"]})
        self.assertEqual(E.labels_after_motive([5, 3])["labels"], ["A or 1", "B"])
        self.assertEqual(E.labels_after_motive([5, 3])["correction_complete"], "NO")
        self.assertEqual(E.labels_after_motive([5, 3, 5])["correction_complete"], "YES")
        self.assertEqual(E.labels_after_motive([3])["correction_complete"], "POSSIBLE")

    def test_trend_call_needs_the_larger_reading(self):
        five = {"pattern": "impulse", "anchors": [(10, 90), (12, 80), (13, 84), (16, 70), (17, 74), (20, 65)]}
        self.assertEqual(E.five_position(five, [])["trend_call"], "NOT_UNTIL_NESTED")
        larger = [{"pattern": "zigzag", "status": PASS, "anchors": [(0, 110), (5, 85), (10, 90), (20, 65)]}]
        got = E.five_position(five, larger)
        self.assertEqual(got["trend_call"], "LARGER_READING_DECIDES")
        self.assertTrue(got["correction_complete"].startswith("YES"))
        larger = [{"pattern": "impulse", "status": PASS, "anchors": [(0, 120), (10, 90), (20, 65), (30, 75)]}]
        self.assertEqual(E.five_position(five, larger)["trend_call"], "ALLOWED")
        self.assertIsNone(E.five_position({"pattern": "zigzag", "anchors": five["anchors"][:4]}, larger))


class E5OneZigzag(unittest.TestCase):
    def test_two_zigzags_fail_as_double_three_not_as_double_zigzag(self):
        kids = ["zigzag", "flat", "zigzag"]
        self.assertIn("EWP-K2", evaluate("double_three", [40, 50, 47, 56], children=kids)["failed_ids"])
        self.assertNotIn("EWP-K2", evaluate("double_zigzag", [40, 50, 47, 56], children=kids)["failed_ids"])
        self.assertNotEqual(evaluate("double_zigzag", [40, 50, 47, 56], children=kids)["status"], FAIL)

    def test_triple_three_with_two_zigzags_now_fails(self):
        out = evaluate("triple_three", [0, 10, 6, 12, 9, 14], children=["zigzag", "zigzag", "flat", "zigzag", "zigzag"])
        self.assertEqual(out["rules"]["not_all_zigzags"], PASS)
        self.assertIn("EWP-K2", out["failed_ids"])
        out = evaluate("triple_three", [0, 10, 6, 12, 9, 14], children=["zigzag", "zigzag", "flat", "zigzag", "flat"])
        self.assertEqual(out["rules"]["one_zigzag_at_most"], PASS)


class E6Orthodox(unittest.TestCase):
    def test_truncated_fifth_and_expanded_flat_extremes(self):
        trunc = {"anchors": [(0, 10), (2, 20), (3, 15), (6, 30), (7, 25), (9, 29)]}
        piv = E.orthodox_pivots(trunc)
        self.assertEqual([p["non_orthodox_extreme"] for p in piv], [False, False, False, True, False, False])
        self.assertEqual(E.orthodox_end(trunc), (9, 29.0))
        flat = {"anchors": [(0, 300), (3, 260), (6, 310), (9, 240)]}
        piv = E.orthodox_pivots(flat)
        self.assertTrue(piv[2]["non_orthodox_extreme"] and piv[2]["price_extreme"])
        self.assertTrue(piv[0]["orthodox"])
        self.assertAlmostEqual(E.depth_from_orthodox(150, 300, 240), 0.4)      # from 300, not from 310

    def test_forming_count_judges_the_start_side_only(self):
        piv = E.orthodox_pivots({"complete": False, "anchors": [(0, 300), (3, 240), (6, 310), (9, 270)]})
        self.assertEqual([p["non_orthodox_extreme"] for p in piv], [False, False, True, False])

    def test_combination_w_end_beyond_y_end(self):
        piv = E.orthodox_pivots({"anchors": [(0, 100), (4, 70), (6, 85), (9, 75)]})
        self.assertTrue(piv[1]["non_orthodox_extreme"])


class F1Relabel(unittest.TestCase):
    def test_1_2_i_ii(self):
        self.assertEqual(E.relabel_1_2_i_ii([50, 60, 55, 62, 58])["status"], PASS)
        self.assertEqual(E.relabel_1_2_i_ii([50, 60, 55, 62, 54])["status"], FAIL)      # ii beyond i's start

    def test_candidate_added_for_overlap_failure(self):
        c = new_count("impulse", 1, [(0, 50, 1), (4, 60, 5), (6, 55, 7), (10, 62, 11), (12, 58, 13)])
        failed = validate_count(c, P)
        self.assertEqual(failed["status"], FAIL)
        got = E.relabel_candidates([failed], lambda x, complete=None: validate_count(x, P, complete=False))
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["ewp_relabel"]["labels"], ["1", "2", "i", "ii"])
        self.assertEqual(len(got[0]["anchors"]), 3)
        self.assertNotEqual(got[0]["status"], FAIL)
        other = validate_count(new_count("impulse", 1, [(0, 50, 1), (4, 60, 5), (6, 45, 7)]), P)  # I-R1: no relabel
        self.assertEqual(E.relabel_candidates([other], lambda x, complete=None: x), [])


class F2Extension(unittest.TestCase):
    def test_equal_one_and_three_expects_extended_five(self):
        p = [0, 40, 30, 72, 60, 130]                                         # w1 40, w3 42
        self.assertEqual(E.extension_expect(p, "extended_5", None, P)["status"], PASS)
        self.assertEqual(E.extension_expect(p, "extended_3", None, P)["status"], WARN)
        self.assertIn("w3/w1", E.extension_expect(p, "extended_5", None, P)["num"])

    def test_extended_three_wave5_targets(self):
        lv = E.wave5_after_extended_3([0, 40, 20, 120, 100], 1)
        self.assertEqual(sorted(round(x["price"], 2) for x in lv), [124.72, 140.0])
        g = E.extension_expect([0, 40, 20, 120, 100, 140], "extended_3", 3, P)
        self.assertEqual(g["status"], PASS)

    def test_third_of_third(self):
        subs = {3: [(0, 20), (1, 30), (2, 25), (3, 70), (4, 60), (5, 80)]}
        self.assertEqual(E.third_of_third(subs, 3)["status"], PASS)
        self.assertEqual(E.third_of_third(subs, 5)["status"], INSUFFICIENT)


class F3Frequencies(unittest.TestCase):
    def test_position_and_type_priors(self):
        self.assertEqual(E.correction_prior("zigzag", None, "2")["F3 EWP-Z3/F4"]["status"], PASS)
        self.assertEqual(E.correction_prior("flat", "regular_flat", "2")["F3 EWP-Z3/F4"]["status"], WARN)
        self.assertEqual(E.correction_prior("triangle", None, "4")["F3 EWP-Z3/F4"]["status"], PASS)
        self.assertEqual(E.correction_prior("flat", "expanded_flat", None)["F3 EWP-F2/F3"]["status"], PASS)
        self.assertEqual(E.correction_prior("flat", "running_flat", None)["F3 EWP-F2/F3"]["status"], WARN)
        self.assertEqual(E.correction_prior("triangle", "running_triangle", None)["F3 EWP-T2"]["status"], PASS)

    def test_impulse_leg_forms_and_flat_next_to_extension(self):
        legs = {2: {"pattern": "zigzag"}, 4: {"pattern": "flat"}}
        g = E.position_form("impulse", None, legs, 3)
        self.assertEqual(g["F3 EWP-Z3/F4"]["status"], PASS)
        self.assertEqual(g["F3 EWP-F4"]["status"], PASS)
        self.assertEqual(E.position_form("impulse", None, {2: {"pattern": "flat"}}, None)["F3 EWP-Z3/F4"]["status"], WARN)

    def test_running_flat_never_primary_while_another_passes(self):
        from ew_counts import rank

        def mk(pattern, subtype, prices, guides):
            c = new_count(pattern, -1, [(i * 3, p, i * 3 + 1) for i, p in enumerate(prices)])
            c.update(status=PASS, subtype=subtype, rules={"x": PASS}, guides=guides)
            return c
        run_flat = mk("flat", "running_flat", [100, 90, 102, 95], {"a": PASS, "b": PASS})
        zz = mk("zigzag", None, [100, 90, 96, 88], {"a": PASS, "b": WARN})
        out = rank([run_flat, zz], policy=P)
        self.assertEqual(out["primary"]["pattern"], "zigzag")
        self.assertEqual(out["alternate"]["subtype"], "running_flat")
        alone = rank([mk("flat", "running_flat", [100, 90, 102, 95], {})], policy=P)
        self.assertEqual(alone["primary"]["subtype"], "running_flat")


class F4DiagonalVsSeries(unittest.TestCase):
    def test_slowdown(self):
        p = [0, 30, 20, 40, 35, 45]
        slow = E.diagonal_vs_series(p, [0, 5, 8, 12, 14, 24], P)          # v3 5 / bar, v5 1 / bar
        self.assertEqual((slow["status"], slow["favours"]), (PASS, "leading diagonal"))
        fast = E.diagonal_vs_series([0, 30, 20, 40, 35, 75], [0, 5, 8, 12, 14, 18], P)
        self.assertEqual((fast["status"], fast["favours"]), (WARN, "series of 1-2s"))


class F5Alternation(unittest.TestCase):
    def test_forms(self):
        self.assertEqual(E.corrective_alternation("flat", "zigzag")["status"], PASS)
        self.assertEqual(E.corrective_alternation("zigzag", "expanded_flat")["status"], PASS)
        self.assertEqual(E.corrective_alternation("zigzag", "double_zigzag")["status"], PASS)
        self.assertEqual(E.corrective_alternation("zigzag", "zigzag", 3, 5)["status"], PASS)
        self.assertEqual(E.corrective_alternation("zigzag", "zigzag", 3, 3)["status"], WARN)
        self.assertEqual(E.corrective_alternation("zigzag", "zigzag")["status"], INSUFFICIENT)
        self.assertEqual(E.corrective_alternation("flat", "flat")["status"], WARN)
        self.assertEqual(E.corrective_alternation(None, "flat")["status"], INSUFFICIENT)

    def test_complexity_and_leg_numbers(self):
        b = {"anchors": [1, 2, 3, 4], "composition": [{"anchors": [1, 2, 3, 4]}]}
        self.assertEqual(E.complexity(b), 5)
        c = {"anchors": [(0, 1), (1, 2), (2, 3), (3, 4)], "subdivisions": ["UNVERIFIED", {"leg": 2, "pattern": "zigzag"},
                                                                         {"leg": 1, "pattern": "impulse"}]}
        legs = E.leg_forms(c)
        self.assertEqual((sorted(legs), legs[3]["pattern"]), ([2, 3], "impulse"))   # position, not the probe's "leg"


class F6Depth(unittest.TestCase):
    def test_extended_one_targets_wave_two(self):
        t = E.depth_targets([10, 30, 24, 36, 33, 40], 1)
        self.assertEqual(t[0]["price"], 24)
        g = E.depth_refinement("zigzag", 24.5, [10, 30, 24, 36, 33, 40], 1, None, P)
        self.assertEqual(g["status"], PASS)
        self.assertEqual(E.depth_refinement("zigzag", 31, [10, 30, 24, 36, 33, 40], 1, None, P)["status"], WARN)

    def test_flat_after_extension_short_of_prior_fourth(self):
        imp = [10, 16, 14, 34, 30, 38]
        self.assertEqual(E.depth_refinement("flat", 31, imp, 3, "4", P)["status"], PASS)
        self.assertEqual(E.depth_refinement("flat", 25, imp, 3, "4", P)["status"], WARN)


class F7DoubleZigzagVsCombination(unittest.TestCase):
    def test_shallow_w_and_sideways_y(self):
        prior = (0.0, 100.0)
        dz = E.dz_vs_combination("double_zigzag", [100, 80, 90, 65], prior, P)        # W 20 of 100: shallow
        self.assertEqual((dz["status"], "double_zigzag" in dz["num"]), (PASS, True))
        self.assertEqual(E.dz_vs_combination("double_three", [100, 80, 90, 65], prior, P)["status"], WARN)
        comb = E.dz_vs_combination("double_three", [100, 50, 70, 45], prior, P)       # W 50: adequate, Y 5 beyond
        self.assertEqual(comb["status"], PASS)


class F8Time(unittest.TestCase):
    def test_equal_bars_of_the_non_extended_waves(self):
        p = [0, 10, 6, 40, 32, 43]
        self.assertEqual(E.time_equality(p, [0, 5, 8, 30, 36, 41], 3, P)["status"], PASS)
        self.assertEqual(E.time_equality(p, [0, 5, 8, 30, 36, 50], 3, P)["status"], WARN)

    def test_triangle_apex_window(self):
        pts = [(0, 100), (10, 80), (20, 95), (30, 85), (40, 92)]
        apex = E.triangle_apex(pts, P)
        self.assertGreater(apex["bar"], 40)
        self.assertGreaterEqual(apex["half"], P.time_window_min_bars)
        self.assertIsNone(E.triangle_apex([(0, 100), (10, 80), (20, 95), (30, 75), (40, 100)], P))     # expanding


class F9WaveCount(unittest.TestCase):
    def test_leg_and_overlap_evidence(self):
        motive = [0, 10, 6, 30, 26, 40, 36, 50, 45, 60]                     # 9 legs, no overlap
        self.assertEqual((len(motive) - 1, E.leg_overlaps(motive)), (9, 0))
        self.assertEqual(E.wave_count_evidence(9, 0, P), "MOTIVE")
        corr = [50, 40, 46, 38, 45, 36, 44, 35]                             # 7 legs, overlapping
        self.assertEqual(E.wave_count_evidence(7, E.leg_overlaps(corr), P), "CORRECTIVE")
        self.assertIsNone(E.wave_count_evidence(5, 0, P))
        self.assertEqual(E.wave_count_guide({"anchors": [(0, 1), (1, 2)]}, "diagonal", P)["status"], INSUFFICIENT)


class F10Ratios(unittest.TestCase):
    def test_golden_division(self):
        lv = E.golden_division(50, 150, 130, 1, False)
        self.assertEqual(sorted(round(x["price"], 2) for x in lv), [179.45, 211.81])
        ext = E.golden_division(50, 150, 130, 1, True)
        self.assertEqual(round(ext[1]["price"], 2), round(50 + 80 / .382, 2))
        self.assertEqual(len(E.golden_division(50, 150, 130, 1, False, p4_extreme=125)), 3)

    def test_other_anchors(self):
        self.assertEqual([round(x["price"], 1) for x in E.sharp_retracements(0, 40, 1, "B")], [20.0, 15.3])
        self.assertEqual([round(x["price"], 1) for x in E.combination_y(100, 80, 90, -1)], [70.0, 77.6])
        self.assertEqual(round(E.wave1_extended_division(0, 61.8, 1)[0]["price"], 1), 100.0)
        self.assertEqual(E.w4_vs_w2([0, 10, 6, 30, 26], P)["status"], PASS)
        self.assertEqual(E.w4_vs_w2([0, 10, 6, 30, 24.6], P)["status"], WARN)

    def test_levels_join_the_clusters_not_the_drawn_levels(self):
        from ew_engine import count_levels
        c = new_count("impulse", 1, [(0, 50, 1), (2, 70, 3), (3, 60, 4), (6, 150, 7), (8, 130, 9)])
        plain = count_levels(c)
        both = count_levels(c, P, ewp=True)
        self.assertFalse(any(lv.get("item") for lv in plain))
        self.assertTrue(any(lv.get("item") == "F10" for lv in both))


class F11Thrust(unittest.TestCase):
    def test_a_leg_width(self):
        lv = E.thrust_a_leg(300, 260, 280)
        self.assertEqual((lv["width"], lv["price"]), (40, 320))
        self.assertEqual(E.thrust_a_leg(260, 300, 280)["price"], 240)

    def test_prolonged_fifth(self):
        legs = {4: {"pattern": "triangle", "anchors": [(0, 60), (1, 50), (2, 58), (3, 52), (4, 56), (5, 54)]}}
        p = [0, 30, 20, 60, 54, 80]                                          # thrust 54 + 10 = 64; w5 ends 80
        self.assertEqual(E.prolonged_fifth("extended_5", p, legs)["status"], PASS)
        self.assertEqual(E.prolonged_fifth("impulse", p, legs)["status"], WARN)


class F12Monitor(unittest.TestCase):
    LV = [{"name": "t1", "price": 110.0, "base": 20.0}, {"name": "t2", "price": 120.0, "base": 20.0}]

    def bar(self, o, h, low, c):
        return {"open": o, "high": h, "low": low, "close": c}

    def test_gap_and_overshoot(self):
        gap = E.target_monitor(self.LV, 100, [self.bar(101, 108, 100, 107), self.bar(112, 114, 111, 113)], P)
        self.assertEqual((gap["state"], gap["gapped"], gap["next"]["name"]), ("GAPPED", ["t1"], "t2"))
        over = E.target_monitor(self.LV, 100, [self.bar(101, 128, 100, 127)], P)       # 7 beyond t2 > .25 x 20
        self.assertEqual(over["state"], "RECHECK")
        self.assertEqual(E.target_monitor(self.LV, 100, [self.bar(101, 104, 100, 103)], P)["state"], "WAITING")


class F13AForm(unittest.TestCase):
    def test_a_decides(self):
        self.assertEqual(E.a_decides_form("zigzag", 5)["status"], PASS)
        self.assertEqual(E.a_decides_form("flat", 5)["status"], WARN)
        self.assertEqual(E.a_decides_form("triangle", 3)["status"], PASS)
        self.assertEqual(E.a_decides_form("zigzag", 3)["status"], WARN)
        self.assertEqual(E.a_decides_form("zigzag", None)["status"], INSUFFICIENT)


class F14Commodity(unittest.TestCase):
    def test_targets_and_weight(self):
        lv = E.commodity_wave5(50, 140, 120, 1)
        self.assertEqual(sorted(round(x["price"], 2) for x in lv), [175.62, 195.62, 265.62, 285.62])
        com = Policy(instrument_class="commodity")
        self.assertEqual(E.commodity_guide("extended_5", None, {}, com)["status"], PASS)
        self.assertEqual(E.commodity_guide("impulse", 3, {}, com)["status"], WARN)
        self.assertIsNone(E.commodity_guide("impulse", 3, {}, P))
        c = new_count("impulse", 1, [(0, 50, 1), (2, 70, 3), (3, 60, 4), (6, 140, 7), (8, 120, 9)])
        from ew_engine import count_levels
        self.assertTrue(any(lv["item"] == "F14" for lv in count_levels(c, com, ewp=True) if lv.get("item")))
        self.assertFalse(any(lv.get("item") == "F14" for lv in count_levels(c, P, ewp=True)))

    def test_policy_values(self):
        with self.assertRaises(ValueError):
            Policy(instrument_class="crypto")
        self.assertEqual((P.split_penalty, P.equal_band, P.slowdown_ratio, P.target_overshoot, P.instrument_class,
                          P.few_overlaps, P.combination_sideways), (.5, .10, 1.0, .25, "index", 1, .382))


class Out1WhyColumn(unittest.TestCase):
    def test_ids_and_numbers_in_why(self):
        c = {"anchors": [(0, 1), (1, 2)], "guides": {"F2 EWP-M8": E._g(PASS, "F2", "EWP-M8", "w3/w1 1.05"),
                                                    "F5 alternation in corrections": E._g(WARN, "F5", None, "A flat, B flat")},
             "split": ["EWP-M4"]}
        assign([c], P)
        self.assertIn("F2 EWP-M8 (w3/w1 1.05)", c["why_text"])
        self.assertIn("- F5 alternation in corrections (A flat, B flat)", c["why_text"])
        self.assertIn("split: EWP-M4", c["why_text"])

    def test_matrix_row_guides(self):
        g = E.row_guides("zigzag", "2", None, ["impulse", "flat", "impulse"],
                         [{"family": "MOTIVE", "anchors": [1, 2, 3, 4, 5, 6]}, None, None])
        self.assertEqual(g["F3 EWP-Z3/F4"]["status"], PASS)
        self.assertEqual(g["F13 A decides the form"]["status"], PASS)


class Out2HollowMarker(unittest.TestCase):
    def test_non_orthodox_extreme_is_hollow(self):
        from ew_overlay import wave_items
        anchors = [(0, 10.0, 0), (2, 20.0, 0), (3, 15.0, 0), (6, 30.0, 0), (7, 25.0, 0), (9, 29.0, 0)]
        count = {"pattern": "truncated", "direction": 1, "anchors": anchors, "complete": True}
        count["pivots"] = E.orthodox_pivots(count)
        items = wave_items({"primary": count}, seen_times=range(12), price_lo=0, price_hi=40, right=11)
        marks = {i["points"][0][0]: i for i in items if i.get("label") and len(i.get("points") or []) == 1}
        self.assertTrue(marks[6]["hollow"])
        self.assertIn("extreme, not orthodox", marks[6]["label"])
        self.assertFalse(marks[9]["hollow"])


class LegacyReport(unittest.TestCase):
    def test_kept_statuses_read_as_pass_in_the_legacy_report(self):
        from analyze import _legacy_result
        from waves import Result
        self.assertEqual(_legacy_result("EQUAL_AT_LIMIT"), Result.PASS)
        self.assertEqual(_legacy_result(SPLIT), Result.PASS)
        self.assertEqual(_legacy_result(FAIL), Result.FAIL)


class EnginePath(unittest.TestCase):
    def test_engine_and_full_outputs(self):
        from test_ew_prompt8_gaps import through
        import ew_engine
        rows = through([(0, 100), (8, 130), (12, 118), (26, 170), (31, 158), (40, 185), (46, 165)], tail=[(50, 172)])
        e = ew_engine.run(rows, {})
        self.assertIn("ewp_levels", e)
        self.assertIn("thrust_a_leg", e)
        full = e["full"]
        self.assertIn("target_monitor", full)
        self.assertIn("five_position", full)
        for c in e["ranked"]:
            self.assertEqual(len(c["pivots"]), len(c["anchors"]))


if __name__ == "__main__":
    unittest.main()
