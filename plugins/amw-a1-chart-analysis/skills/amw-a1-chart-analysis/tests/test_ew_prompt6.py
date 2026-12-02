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


# --- slice 2: the reading matrix (H1 / H2 / H5), K-F and K-H --------------------------------------------------------
from ew_matrix import correction_matrix, label_test, span_readings  # noqa: E402
from ew_types import HIGH, LOW, Pivot  # noqa: E402


def _swings(prices, first=HIGH):
    other = LOW if first == HIGH else HIGH
    return [Pivot(idx=k, t=k * 10, known=k * 10, price=float(p), kind=first if k % 2 == 0 else other, degree="middle")
            for k, p in enumerate(prices)]


def _mirror(prices):
    return [200000 - p for p in prices]


class KF(unittest.TestCase):
    """K-F: wave 2 after wave 1 53620 -> 54971; pivots 54580, 55063, 54580, 55040, 54580."""
    P = [54971, 54580, 55063, 54580, 55040, 54580]

    def test_supplied_labels_are_hypotheses(self):
        sw = _swings(self.P)
        self.assertIn("T-R1", label_test(sw, 0, 5, "triangle", "2")["failed_ids"])          # A-B-C-D-E as a triangle
        flat = label_test(sw, 0, 5, "flat", "2", parts=(1, 1, 3))                           # one flat to the last 54580
        self.assertTrue(any(x.startswith("F-R1") for x in flat["failed_ids"]))              # its C has three legs
        self.assertIn("Z-R2", label_test(sw, 0, 5, "zigzag", "2", parts=(1, 1, 3))["failed_ids"])   # B beyond A start
        self.assertEqual(label_test(sw, 0, 5, "triangle", "2")["instead"]["form"], "double_three")

    def test_primary_alternate_and_levels(self):
        out = span_readings(_swings(self.P), 0, 5, "2", Policy(), prior=(53620, 54971))
        p, a = out["primary"], out["alternate"]
        self.assertEqual((p["form"], p["parts"], p["end"]), ("double_three", (3, 1, 1), 5))
        w = p["composition"][0]
        self.assertEqual(w["pattern"], "flat")
        self.assertAlmostEqual((55063 - 54580) / (54971 - 54580), 1.235, places=3)        # b / a: expanded-flat guide
        self.assertEqual((p["character"], p["depth"]), ("SIDEWAYS", 0.289))
        self.assertEqual((a["form"], a["end"]), ("flat", 3))                               # wave 2 ended at the first 54580
        self.assertEqual(a["forming"]["at_limit"], ["I-R1"])                                # then i 55040, ii 54580
        self.assertLess(a["weight"], p["weight"])
        self.assertEqual(out["levels"], {"rule_level": 53620, "void_beyond": 54580.0, "confirm_beyond": [55040.0, 55063.0]})

    def test_matrix_keeps_rejected_rows_with_ids(self):
        m = correction_matrix(_swings(self.P), 0, 5, "2", Policy())
        rejected = {(r["form"], r["parts"]): r["failed_ids"] for r in m["rows"] if r["result"] == "FAIL"}
        self.assertIn("T-R1", rejected[("triangle", (1, 1, 1, 1, 1))])
        self.assertIn("ZZ-R2", rejected[("double_zigzag", (1, 3, 1))])
        self.assertEqual(m["rejected"], len(rejected))


class KH(unittest.TestCase):
    """K-H: synthetic, both directions, one per form and position."""

    def both(self, prices, first=HIGH):
        return [_swings(prices, first), _swings(_mirror(prices), LOW if first == HIGH else HIGH)]

    def passes(self, prices, form, position, parts=None):
        for sw in self.both(prices):
            t = label_test(sw, 0, len(prices) - 1, form, position, parts=parts)
            self.assertNotEqual(t["result"], "FAIL", (form, position, t["failed_ids"]))

    def fails(self, prices, form, position, rule, parts=None):
        for sw in self.both(prices):
            t = label_test(sw, 0, len(prices) - 1, form, position, parts=parts)
            self.assertEqual(t["result"], "FAIL")
            self.assertTrue(any(x.startswith(rule) for x in t["failed_ids"]), (form, t["failed_ids"]))

    def test_wave_2(self):
        self.fails([100, 90, 98, 92, 96, 94], "triangle", "2", "T-R1")
        self.passes([100, 94, 101, 92], "flat", "2")                                       # expanded flat
        self.passes([100, 95, 98, 92, 96, 93, 95, 88], "double_zigzag", "2", parts=(3, 1, 3))
        self.passes([100, 96, 101, 95, 99, 95], "double_three", "2", parts=(3, 1, 1))

    def test_wave_4_triangles(self):
        self.passes([100, 90, 98, 92, 96, 94], "triangle", "4")                            # contracting
        self.passes([100, 90, 98, 92, 98, 95], "triangle", "4")                            # barrier (B = D)
        self.passes([100, 90, 101, 93, 99, 95], "triangle", "4")                           # running (B beyond A start)

    def test_rules(self):
        for forms in (["triangle", None, None], [None, "triangle", None]):                  # flat with a triangle A / B
            out = evaluate("flat", [100, 94, 99, 93], complete=True, forms=forms)
            self.assertIn("F-R2", out["failed_ids"])
        tri, zz = {"pattern": "triangle", "status": PASS}, {"pattern": "zigzag", "status": PASS}
        out = evaluate("double_three", [100, 94, 98, 92], complete=True, children=[tri, zz, zz])   # triangle not last
        self.assertIn("C-R2", out["failed_ids"])
        self.fails([100, 95, 101, 96], "double_zigzag", "2", "ZZ-R2")                       # X beyond the start of W
        self.fails([100, 90, 98, 89, 96, 94], "triangle", "4", "T-R2")                     # C beyond the end of A
        from ew_matrix import structures_rule
        self.assertEqual(structures_rule(4), ["C-R1"])                                      # four structures
        self.assertEqual(structures_rule(3), [])


# --- slice 3: readings (G1-G3), the cross-check loop (Q1-Q2), origin (N5); K-I, K-J -----------------------------------
import ew_readings as RD  # noqa: E402
from fixtures.ka_bars import bars as ka_bars  # noqa: E402


def _count(pattern, prices, t0=0, status=PASS, weight_raw=0.5, direction=-1):
    return {"pattern": pattern, "direction": direction, "status": status, "weight_raw": weight_raw,
            "anchors": [(t0 + 10 * k, float(p), t0 + 10 * k) for k, p in enumerate(prices)]}


class KI(unittest.TestCase):
    """K-I: a small reading gives a zigzag, a larger one a flat for the same span -> AMBIGUOUS with both and weights;
    a replay at an earlier cutoff is unchanged after bars are appended."""

    def test_ambiguous_with_both(self):
        zz = _count("zigzag", [100, 90, 96, 85])
        fl = _count("flat", [100, 90, 99, 89])
        readings = [{"width": 2, "merge_equal": True, "primary": zz, "ranked": [zz, fl], "rejected_counts": []},
                    {"width": 8, "merge_equal": True, "primary": fl, "ranked": [fl], "rejected_counts": []}]
        out = RD.combine(readings, Policy())
        self.assertEqual(out["agreement"], "AMBIGUOUS")
        self.assertEqual({p["pattern"] for p in out["primaries"]}, {"zigzag", "flat"})
        self.assertTrue(all(p["weight"] > 0 for p in out["primaries"]))
        self.assertGreaterEqual(len(out["passes"]), Policy().stable_passes)

    def test_falsified_leader_is_demoted_and_logged(self):
        zz = _count("zigzag", [100, 90, 96, 85], weight_raw=0.9)
        fl = _count("flat", [100, 90, 99, 89], weight_raw=0.1)
        fails = [{"pattern": "zigzag", "anchors": [100, 90, 96, 85]}]
        readings = [{"width": 2, "merge_equal": True, "primary": zz, "ranked": [zz, fl], "rejected_counts": []},
                    {"width": 5, "merge_equal": True, "primary": zz, "ranked": [zz, fl], "rejected_counts": []},
                    {"width": 8, "merge_equal": True, "primary": fl, "ranked": [fl], "rejected_counts": fails}]
        out = RD.combine(readings, Policy())
        self.assertIn("zigzag fails a rule in reading w8", out["passes"][0]["changed"])   # led on two readings ...
        self.assertEqual(out["primary"]["pattern"], "flat")                       # ... but fails a rule in the third
        self.assertIn("fails a rule in reading", " ".join(" ".join(p["changed"]) for p in out["passes"]))

    def test_replay_unchanged_after_bars_are_appended(self):
        full = ka_bars()
        cutoff = full[-3]["t"]
        a = RD.run(full[:-2], Policy(), cutoff=cutoff)
        b = RD.run(full, Policy(), cutoff=cutoff)
        self.assertEqual(RD._primary_key(a["primary"]), RD._primary_key(b["primary"]))
        self.assertEqual(a["agreement"], b["agreement"])
        self.assertEqual(len(a["readings"]), 6)                                   # 3 widths x merge on / off


class KJ(unittest.TestCase):
    """K-J: the first visible bar is never an origin unless it is a confirmed swing of the larger reading."""

    def test_origin(self):
        rows = [{"t": 10 * k} for k in range(60)]
        at_edge = _count("impulse", [100, 110, 105, 120], t0=0)
        inside = _count("impulse", [100, 110, 105, 120], t0=200)
        self.assertEqual(RD.origin_check(at_edge, rows, Policy())["status"], "UNVERIFIED")
        self.assertEqual(RD.origin_check(inside, rows, Policy())["status"], "VERIFIED")

    def test_wider_view_moves_the_origin(self):
        full = ka_bars()
        cut = RD.run(full[10:], Policy())                                         # starts in the middle of the rise
        wide = RD.run(full, Policy())
        self.assertLessEqual(RD._primary_key(wide["primary"])[2], RD._primary_key(cut["primary"])[2])
        if cut["origin"]["status"] == "UNVERIFIED":
            self.assertIn("wider view", cut["origin"]["ask"])
