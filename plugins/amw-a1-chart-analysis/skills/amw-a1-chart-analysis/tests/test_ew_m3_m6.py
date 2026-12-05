"""M3 (ew_rules) and M6 (ew_counts): RULE fails, GUIDE only scores, missing evidence = INSUFFICIENT_DATA,
automatic invalidation, live limits, mirrored (bear) cases, ranking and agreement."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from ew_rules import evaluate, validate_count
from ew_types import FAIL, INSUFFICIENT, PASS, PENDING, WARN, Policy, new_count
from ew_counts import breached, build, implied_direction, rank
from test_ew_m1_m2 import bars_from, path


def mirror(prices):
    return [-v for v in prices]


class ImpulseRules(unittest.TestCase):
    def both(self, pattern, prices, **kw):
        return evaluate(pattern, prices, **kw), evaluate(pattern, mirror(prices), **kw)

    def test_valid_impulse_passes_with_subdivisions_in_both_directions(self):
        for out in self.both("impulse", [0, 10, 4, 14, 11, 18], complete=True, subdivisions=(5, 3, 5, 3, 5)):
            self.assertEqual(out["status"], PASS)
            self.assertEqual(abs(out["invalidation"]["price"]), 10)        # wave-1 territory after wave 4

    def test_missing_subdivisions_is_insufficient_not_pass(self):
        out = evaluate("impulse", [0, 10, 4, 14, 11, 18], complete=True)
        self.assertEqual(out["rules"]["subdivisions"], INSUFFICIENT)
        self.assertEqual(out["status"], INSUFFICIENT)

    def test_wave2_beyond_origin_fails_strictly(self):
        for out in self.both("impulse", [0, 10, -1]):                      # I-R1: d*(P2-P0) > 0
            self.assertEqual(out["rules"]["wave_2_origin"], FAIL)
        for out in self.both("impulse", [0, 10, 0]):                       # prompt 6 N2 / K-K: equal = EQUAL-AT-LIMIT
            self.assertEqual(out["rules"]["wave_2_origin"], "EQUAL_AT_LIMIT")
            self.assertEqual(out["at_limit"], ["I-R1"])

    def test_wave4_into_wave1_territory_fails(self):
        for out in self.both("impulse", [0, 10, 4, 14, 9]):
            self.assertEqual(out["rules"]["wave_4_territory"], FAIL)

    def test_wave3_shortest_fails_complete_and_live(self):
        for out in self.both("impulse", [0, 10, 4, 12, 11, 15], complete=True):
            self.assertEqual(out["rules"]["wave_3_not_shortest"], PASS)    # w3 8 > w1? no; > w5 4: yes
        for out in self.both("impulse", [0, 10, 4, 12, 11, 20], complete=True):
            self.assertEqual(out["rules"]["wave_3_not_shortest"], FAIL)    # w3 8 < w1 10 and < w5 9
        for out in self.both("impulse", [0, 10, 4, 12, 11, 19]):           # live: w5 8 = w3 8, strict
            self.assertEqual(out["rules"]["wave_3_not_shortest"], FAIL)

    def test_live_limit_when_wave3_shorter_than_wave1(self):
        out = evaluate("impulse", [0, 10, 4, 12, 11])
        self.assertEqual(out["live_limits"][0]["price"], 19)               # P4 + len(w3)
        out = evaluate("impulse", mirror([0, 10, 4, 12, 11]))
        self.assertEqual(out["live_limits"][0]["price"], -19)

    def test_extension_uses_labelled_fallback(self):
        out = evaluate("extended_3", [0, 10, 5, 25, 20, 28], complete=True)
        self.assertEqual(out["rules"]["extension_threshold"], PASS)
        self.assertEqual(out["guides"]["extension_basis"], "FALLBACK")

    def test_truncated_fifth(self):
        out = evaluate("truncated", [0, 10, 4, 20, 15, 19], complete=True)
        self.assertEqual(out["rules"]["wave_5_progress"], PASS)


class DiagonalRules(unittest.TestCase):
    def test_ending_contracting_with_invalidation_where_w5_equals_w3(self):
        prices, times = [0, 10, 4, 12, 8, 13], [0, 10, 16, 24, 28, 33]
        out = evaluate("ending", prices, times=times, position="5")
        self.assertEqual(out["subtype"], "ending_contracting")
        self.assertEqual(out["guides"]["wave_4_overlaps_wave_1"], PASS)    # D-R2 is a guide, never a rule
        self.assertEqual(out["live_limits"][-1]["price"], 16)              # P4 + len(w3)
        out = evaluate("ending", mirror(prices), times=times, position="5")
        self.assertEqual(out["subtype"], "ending_contracting")
        self.assertEqual(out["live_limits"][-1]["price"], -16)

    def test_diagonal_position_rule(self):
        out = evaluate("ending", [0, 10, 4, 12, 8, 13], times=[0, 10, 16, 24, 28, 33], position="3")
        self.assertEqual(out["rules"]["wave_position"], FAIL)

    def test_no_overlap_is_only_a_guide_warning(self):
        out = evaluate("ending", [0, 10, 4, 12, 11, 13], times=[0, 10, 16, 24, 28, 33], position="5")
        self.assertEqual(out["guides"]["wave_4_overlaps_wave_1"], WARN)
        self.assertNotIn("wave_4_territory", out["rules"])


class CorrectiveRules(unittest.TestCase):
    def test_zigzag_b_beyond_a_start_fails(self):
        for prices in ([100, 90, 101], mirror([100, 90, 101])):
            self.assertEqual(evaluate("zigzag", prices)["rules"]["B_retracement"], FAIL)

    def test_zigzag_invalidation_is_a_start(self):
        out = evaluate("zigzag", [100, 90, 96])
        self.assertEqual(out["invalidation"]["price"], 100)

    def test_flat_b_threshold_is_a_guide(self):
        out = evaluate("flat", [100, 90, 95, 85], complete=True, subdivisions=(3, 3, 5))
        self.assertEqual(out["guides"]["flat_B_at_least_flat_min"], WARN)
        self.assertNotEqual(out["status"], FAIL)

    def test_flat_subtypes(self):
        sub = dict(complete=True, subdivisions=(3, 3, 5))
        self.assertEqual(evaluate("flat", [100, 90, 99.5, 89], **sub)["subtype"], "regular_flat")
        self.assertEqual(evaluate("flat", [100, 90, 101.5, 86], **sub)["subtype"], "expanded_flat")
        self.assertEqual(evaluate("flat", [100, 90, 101.5, 93], **sub)["subtype"], "running_flat")
        self.assertEqual(evaluate("flat", mirror([100, 90, 101.5, 86]), **sub)["subtype"], "expanded_flat")

    def test_flat_a_or_b_triangle_fails(self):
        out = evaluate("flat", [100, 90, 99], forms=["zigzag", "contracting_triangle"])
        self.assertEqual(out["rules"]["A_B_not_triangles"], FAIL)

    def test_every_correction_retraces(self):
        self.assertEqual(evaluate("flat", [100, 90, 89.5])["rules"]["alternating_legs"], FAIL)


class TriangleRules(unittest.TestCase):
    def test_contracting_live_and_limits(self):
        out = evaluate("triangle", [0, 10, 3, 8, 5], position="4")
        self.assertEqual(out["subtype"], "contracting_triangle")
        self.assertEqual(out["invalidation"]["price"], 10)                 # beyond A's end
        self.assertEqual(out["live_limits"][0]["price"], 8)                # beyond C's end: E label invalid

    def test_c_beyond_a_with_d_not_beyond_b_fails(self):
        out = evaluate("triangle", [0, 10, 3, 12, 5], position="4")
        self.assertEqual(out["rules"]["triangle_boundaries"], FAIL)

    def test_never_wave_2(self):
        self.assertEqual(evaluate("triangle", [0, 10, 3, 8], position="2")["rules"]["wave_position"], FAIL)

    def test_barrier_and_running(self):
        self.assertEqual(evaluate("triangle", [0, 10, 3, 8, 3.1, 6])["subtype"], "barrier_triangle")
        self.assertEqual(evaluate("triangle", [0, 10, -1, 8, 2, 6])["subtype"], "running_triangle")


class CombinationRules(unittest.TestCase):
    def test_double_zigzag_x_beyond_w_start_fails(self):
        self.assertEqual(evaluate("double_zigzag", [0, 10, -1])["rules"]["X_not_beyond_W_start"], FAIL)

    def test_x_never_triangle_and_one_triangle_last(self):
        kids = ["zigzag", "contracting_triangle", "flat"]
        self.assertEqual(evaluate("double_three", [0, 10, 6, 12], children=kids)["rules"]["X_never_triangle"], FAIL)
        kids = ["contracting_triangle", "zigzag", "flat"]
        self.assertEqual(evaluate("double_three", [0, 10, 6, 12], children=kids)["rules"]["triangle_placement"], FAIL)
        kids = ["zigzag", "zigzag", "flat", "zigzag", "contracting_triangle"]
        out = evaluate("triple_three", [0, 10, 6, 12, 9, 13], children=kids)
        self.assertEqual(out["rules"]["triangle_placement"], PASS)


class ReviewProbes(unittest.TestCase):
    """The build prompt's review probes (TESTS 2): each must give the corrected result."""
    def test_incomplete_impulse_w3_shortest_fails(self):
        for prices in ([0, 10, 4, 11, 10.5, 22], mirror([0, 10, 4, 11, 10.5, 22])):
            self.assertEqual(evaluate("impulse", prices)["status"], FAIL)

    def test_double_zigzag_x_beyond_w_and_double_three_triangle_x(self):
        self.assertEqual(evaluate("double_zigzag", [0, 10, -0.5, 15])["status"], FAIL)
        out = evaluate("double_three", [0, 10, 6, 12], children=["zigzag", "barrier_triangle", "flat"])
        self.assertEqual(out["status"], FAIL)

    def test_contracting_diagonal_len4_above_len2_fails(self):
        # len1 10, len2 4, len3 8, len4 5 (> len2), len5 6
        out = evaluate("ending", [0, 10, 6, 14, 9, 15], times=[0, 10, 14, 22, 26, 32], position="5")
        self.assertEqual(out["rules"]["diagonal_geometry"], FAIL)

    def test_expanding_diagonal_not_failed_on_wave4_territory(self):
        """Not failed on wave-4 territory (the diagonal's own rule), but prompt 9 E1 (EWP-M2, ordered for impulses AND
        diagonals) now discards it: wave 4 (9 -> 1) retraces more than all of wave 3 (2 -> 9). The old third assertion
        (status not FAIL) was the pre-order-8 outcome; it is replaced by the new rule's exact outcome (OPEN_QUESTIONS
        Q58), the first two assertions are unchanged."""
        out = evaluate("ending", [0, 4, 2, 9, 1, 13], times=[0, 4, 6, 12, 18, 26], position="5")
        self.assertNotIn("wave_4_territory", out["rules"])
        self.assertEqual(out["subtype"], "ending_expanding")
        self.assertEqual((out["status"], out["failed_ids"], out["rules"]["wave_4_vs_wave_3"]), (FAIL, ["EWP-M2"], FAIL))

    def test_flat_b_85_percent_is_warn_not_fail(self):
        out = evaluate("flat", [100, 90, 98.5, 88], complete=True, subdivisions=(3, 3, 5))
        self.assertEqual(out["guides"]["flat_B_at_least_flat_min"], WARN)
        self.assertNotEqual(out["status"], FAIL)

    def test_triangle_equal_legs_d_inside_b_is_not_barrier(self):
        for prices in ([0, 10, 2, 12, 4, 14], [0, 10, 3, 10, 4.5, 10]):
            self.assertNotEqual(evaluate("triangle", prices, position="4")["subtype"], "barrier_triangle")

    def test_clean_impulse_incomplete_gets_alternate(self):
        series = path([3, 0, 10, 4, 14, 11, 18, 15])
        out = build(bars_from(series))
        self.assertIsNotNone(out["alternate"])


class WavesWrapper(unittest.TestCase):
    def test_validate_keeps_legacy_names_and_result_enum(self):
        from waves import Result, validate
        out = validate("ending", [0, 10, 4, 12, 8, 13], times=[0, 10, 16, 24, 28, 33], position="5")
        self.assertIn("wedge_geometry", out.rules)
        self.assertIs(out.rules["wedge_geometry"], Result.PASS)
        self.assertEqual(out.pattern, "ending_contracting")
        self.assertEqual(out.guidelines["wave_4_overlaps_wave_1"], "MET")


class CountManager(unittest.TestCase):
    def test_validate_count_reads_m2_subdivisions(self):
        c = new_count("impulse", 1, [(t, p, t) for t, p in enumerate([0, 10, 4, 14, 11, 18])])
        c["subdivisions"] = [{"waves": w} for w in (5, 3, 5, 3, 5)]
        out = validate_count(c, complete=True)
        self.assertEqual(out["rules"]["subdivisions"], PASS)
        c["subdivisions"] = "UNVERIFIED"
        self.assertEqual(validate_count(c, complete=True)["rules"]["subdivisions"], INSUFFICIENT)

    def test_breach_demotes_and_promotes_alternate(self):
        a = validate_count(new_count("impulse", 1, [(t, p, t) for t, p in enumerate([0, 10, 4, 14, 11])]))
        b = validate_count(new_count("zigzag", 1, [(t + 2, p, t + 2) for t, p in enumerate([4, 14, 11])]))
        a["score"], b["score"] = 1.0, 0.5
        self.assertTrue(breached(a, 9.5))                                  # wave 4 into wave-1 territory
        out = rank([a, b], last_price=9.5)
        self.assertEqual(out["primary"]["pattern"], "zigzag")
        self.assertEqual(out["demoted"][0]["pattern"], "impulse")
        self.assertIn("invalidation breached: demoted", out["demoted"][0]["warnings"])

    def test_triangle_breach_is_beyond_a_end(self):
        t = validate_count(new_count("triangle", 1, [(i, p, i) for i, p in enumerate([0, 10, 3, 8, 5])],
                                     position="4"))
        self.assertFalse(breached(t, 9.9))
        self.assertTrue(breached(t, 10.1))

    def test_implied_direction_next_leg(self):
        self.assertEqual(implied_direction(new_count("impulse", 1, [(i, 0, i) for i in range(6)])), -1)
        self.assertEqual(implied_direction(new_count("impulse", 1, [(i, 0, i) for i in range(5)])), 1)
        self.assertEqual(implied_direction(new_count("zigzag", -1, [(i, 0, i) for i in range(4)])), 1)

    def test_build_mirrored_and_no_look_ahead(self):
        series = path([3, 0, 10, 4, 14, 11, 18, 15])
        for sign in (1, -1):
            out = build(bars_from(series, sign))
            self.assertIsNotNone(out["primary"])
            self.assertNotEqual(out["primary"]["status"], FAIL)
            self.assertEqual(out["primary"]["direction"], sign)
            if out["alternate"]:
                self.assertIn(out["agreement"], ("AGREE", "OPPOSE"))
        bars = bars_from(series)
        cut = bars[20].t
        early = build(bars[:21])
        late = build(bars, cutoff=cut)
        key = lambda r: r["primary"] and (r["primary"]["pattern"], r["primary"]["anchors"])
        self.assertEqual(key(early), key(late))                            # C1: later bars change nothing


if __name__ == "__main__":
    unittest.main()
