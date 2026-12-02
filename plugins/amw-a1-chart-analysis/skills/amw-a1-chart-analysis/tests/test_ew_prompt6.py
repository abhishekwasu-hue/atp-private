"""Prompt 6 (full engine): answer keys. Slice 1 - N2 tolerance band (K-K), N4 likelihood weights and calibration (K-N),
book rule IDs on FAIL (N1 / H3)."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

from ew_likelihood import Calibration, assign  # noqa: E402
from ew_rules import evaluate  # noqa: E402
from ew_types import EQUAL_AT_LIMIT, FAIL, PASS, WARN, Policy  # noqa: E402


class KK(unittest.TestCase):
    """K-K: a wave-2 end equal to the start of wave 1 within Policy.rule_tolerance -> EQUAL-AT-LIMIT (kept, lower
    weight); beyond the tolerance -> FAIL."""

    def test_band(self):
        policy = Policy(rule_tolerance=0.25)
        kept = evaluate("impulse", [100, 110, 99.8, 120], policy=policy)
        self.assertEqual(kept["rules"]["wave_2_origin"], EQUAL_AT_LIMIT)
        self.assertNotEqual(kept["status"], FAIL)
        self.assertEqual(kept["at_limit"], ["I-R1"])
        gone = evaluate("impulse", [100, 110, 99.7, 120], policy=policy)
        self.assertEqual(gone["rules"]["wave_2_origin"], FAIL)
        self.assertEqual(gone["failed_ids"], ["I-R1"])
        self.assertEqual(evaluate("impulse", [100, 110, 99.8, 120])["rules"]["wave_2_origin"], FAIL)   # default band 0

    def test_at_limit_lowers_the_weight(self):
        policy = Policy()
        a = {"anchors": [(0, 1, 0), (5, 2, 5)], "guides": {"alternation": PASS}, "at_limit": []}
        b = {"anchors": [(0, 1, 0), (5, 2, 5)], "guides": {"alternation": PASS}, "at_limit": ["I-R1"]}
        assign([a, b], policy)
        self.assertGreater(a["weight"], b["weight"])
        self.assertAlmostEqual(a["weight"] + b["weight"], 100.0, places=1)
        self.assertIn("at limit: I-R1", b["why_text"])

    def test_book_ids_on_fail(self):
        zz = evaluate("zigzag", [100, 90, 101, 85], complete=True)        # B 101 beyond the start of A (100)
        self.assertIn("Z-R2", zz["failed_ids"])
        tri = evaluate("triangle", [100, 90, 98, 92, 96, 94], position="2")
        self.assertIn("T-R1", tri["failed_ids"])                           # never wave 2


class Weights(unittest.TestCase):
    def test_share_per_span_and_why(self):
        policy = Policy(guide_weights={"b_band": 2.0})
        x = {"anchors": [(0, 1, 0), (9, 2, 9)], "guides": {"b_band": PASS, "slope_c_vs_a": WARN}, "at_limit": []}
        y = {"anchors": [(0, 1, 0), (9, 2, 9)], "guides": {"b_band": WARN, "slope_c_vs_a": PASS}, "at_limit": []}
        z = {"anchors": [(3, 1, 3), (9, 2, 9)], "guides": {}, "at_limit": []}             # another span: its own 100 %
        assign([x, y, z], policy)
        self.assertGreater(x["weight"], y["weight"])
        self.assertEqual(z["weight"], 100.0)
        self.assertEqual(x["why"]["raised"], [("b_band", 2.0)])
        self.assertEqual(x["why"]["lowered"], [("slope_c_vs_a", 1.0)])


class KN(unittest.TestCase):
    """K-N: after resolved cases are recorded the report shows the measured hit-rate per pattern / position;
    calibration re-weights guides only - rules are unaffected."""

    def test_calibration(self):
        policy = Policy(min_calibration_cases=4)
        with tempfile.TemporaryDirectory() as tmp:
            store = Calibration(os.path.join(tmp, "cal.jsonl"))
            good = {"pattern": "zigzag", "position": "2", "guides": {"b_band": PASS}}
            plain = {"pattern": "zigzag", "position": "2", "guides": {}}
            for ok in (True, True, True, True):
                store.record(good, ok)
            for ok in (False, False, False, True):
                store.record(plain, ok)
            report = Calibration(os.path.join(tmp, "cal.jsonl")).report(policy)          # read back from disk
            self.assertEqual(report, [{"pattern": "zigzag", "position": "2", "cases": 8, "hit_rate": 0.625}])
            weights = store.weights(policy)
            self.assertGreater(weights["b_band"], 1.0)                                    # its met cases confirm more
            few = Calibration()
            few.record(good, True)
            self.assertIsNone(few.report(policy)[0]["hit_rate"])                         # below the minimum: not shown
        before = evaluate("impulse", [0, 10, 4, 14, 9])
        after = evaluate("impulse", [0, 10, 4, 14, 9], policy=Policy(guide_weights=weights))
        self.assertEqual(before["rules"], after["rules"])                                 # rules untouched


if __name__ == "__main__":
    unittest.main()
