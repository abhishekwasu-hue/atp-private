"""Unit tests for M1 (ew_pivots) and M2 (ew_patterns) with deterministic synthetic bars."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from market import Bar
from ew_types import FAIL, HIGH, LOW, PASS, Pivot, Policy
from ew_pivots import alternate, multi_degree, pivots
from ew_patterns import UNVERIFIED, MOTIVE, candidates, subdivision_evidence

STEP = 60


def bars_from(values, sign=1):
    """One bar per price; high = low = close = price (sign -1 mirrors the series)."""
    return [Bar(t=(i + 1) * STEP, open=sign * v, high=sign * v, low=sign * v, close=sign * v)
            for i, v in enumerate(values)]


def path(points):
    """Unit-step price path through the given swing points (inclusive)."""
    out = [points[0]]
    for a, b in zip(points, points[1:]):
        step = 1 if b > a else -1
        out.extend(range(a + step, b + step, step))
    return out


SWINGS = [0, 10, 4, 14, 11, 18]
SERIES = path([3] + SWINGS + [15])        # lead-in and tail so P0 and P5 are confirmed


def pv(t, price, kind, degree="lower"):
    return Pivot(idx=t // STEP - 1, t=t, known=t + STEP, price=price, kind=kind, degree=degree)


class PivotTests(unittest.TestCase):
    def test_equal_highs_one_pivot_at_later_bar(self):
        bars = bars_from([1, 2, 5, 5, 2, 1, 0])
        highs = [p for p in pivots(bars, 2) if p.kind == HIGH]
        self.assertEqual(len(highs), 1)
        self.assertEqual(highs[0].idx, 3)
        self.assertEqual(highs[0].price, 5)

    def test_equal_lows_one_pivot_at_later_bar(self):
        bars = bars_from([5, 4, 1, 1, 4, 5, 6])
        lows = [p for p in pivots(bars, 2) if p.kind == LOW]
        self.assertEqual([p.idx for p in lows], [3])

    def test_confirmation_time_is_idx_plus_width(self):
        bars = bars_from(SERIES)
        for width in (1, 2, 3):
            for p in pivots(bars, width):
                self.assertEqual(p.known, bars[p.idx + width].t)
                self.assertEqual(p.t, bars[p.idx].t)

    def test_no_bar_after_cutoff_is_used(self):
        bars = bars_from(SERIES)
        for k in range(len(bars)):
            cutoff = bars[k].t
            got = pivots(bars, 2, cutoff=cutoff)
            self.assertTrue(all(p.known <= cutoff and p.t <= cutoff for p in got))
            self.assertEqual(got, pivots(bars[:k + 1], 2))
            # replay: pivots known at an earlier cutoff are unchanged once more bars exist
            later = [p for p in pivots(bars, 2) if p.known <= cutoff]
            self.assertEqual(got, later)

    def test_outside_bar_ambiguous_is_dropped(self):
        b = bars_from([5, 5, 5, 5, 5])
        b[2] = Bar(t=b[2].t, open=5, high=9, low=1, close=5)
        self.assertEqual(pivots(b, 2), [])

    def test_outside_bar_strict_side_kept(self):
        # bar 2 high ties bar 0's high (earlier); its low is a strict minimum -> LOW kept
        b = [Bar(t=(i + 1) * STEP, open=5, high=h, low=lo, close=5)
             for i, (h, lo) in enumerate([(9, 4), (8, 4), (9, 1), (8, 4), (7, 4)])]
        got = pivots(b, 2)
        self.assertEqual([(p.idx, p.kind, p.price) for p in got], [(2, LOW, 1.0)])

    def test_alternate_keeps_more_extreme_and_later_on_tie(self):
        seq = [pv(60, 1, LOW), pv(120, 5, HIGH), pv(180, 7, HIGH), pv(240, 2, LOW), pv(300, 2, LOW),
               pv(360, 6, HIGH), pv(420, 4, HIGH)]
        got = alternate(seq)
        self.assertEqual([(p.t, p.price) for p in got], [(60, 1), (180, 7), (300, 2), (360, 6)])

    def test_multi_degree_uses_policy_widths(self):
        bars = bars_from(SERIES)
        policy = Policy(degree_widths={"higher": 3, "middle": 2, "lower": 1})
        got = multi_degree(bars, policy)
        self.assertEqual(set(got), {"higher", "middle", "lower"})
        self.assertEqual(got["middle"], alternate(pivots(bars, 2, "middle")))
        self.assertTrue(all(p.degree == "higher" for p in got["higher"]))
        self.assertEqual([p.price for p in got["middle"]], SWINGS)


class PatternTests(unittest.TestCase):
    def setUp(self):
        self.policy = Policy()

    def _middle(self, sign=1):
        return alternate(pivots(bars_from(SERIES, sign), 2, "middle"))

    def _check(self, sign):
        counts = candidates(self._middle(sign), self.policy)
        impulses = [c for c in counts if c["pattern"] == "impulse" and len(c["anchors"]) == 6]
        self.assertEqual(len(impulses), 1)
        live = [c for c in counts if len(c["anchors"]) == 5]     # v0.9.1 in-progress window (newest only)
        self.assertEqual({c["pattern"] for c in live}, {"impulse", "leading", "ending", "triangle"})
        self.assertEqual([a[1] for a in live[0]["anchors"]], [sign * v for v in SWINGS[1:]])
        imp = impulses[0]
        self.assertEqual(len(imp["anchors"]), 6)
        self.assertEqual([a[1] for a in imp["anchors"]], [sign * v for v in SWINGS])
        self.assertEqual(imp["direction"], sign)
        self.assertEqual(imp["status"], "PENDING")       # not judged in M2
        zigzags = [c for c in counts if c["pattern"] == "zigzag"]
        self.assertEqual(len(zigzags), 3)                 # candidate_windows = 3
        self.assertTrue(all(len(c["anchors"]) == 4 for c in zigzags))
        newest = [a[1] for a in zigzags[0]["anchors"]]
        self.assertEqual(newest, [sign * v for v in SWINGS[2:]])
        self.assertEqual(zigzags[0]["direction"], sign)   # window 4-14-11-18: first leg 4 -> 14
        self.assertEqual(zigzags[1]["direction"], -sign)  # window 10-4-14-11: first leg 10 -> 4
        names = {c["pattern"] for c in counts}
        for p in ("impulse", "extended_1", "extended_3", "extended_5", "truncated", "leading", "ending",
                  "zigzag", "flat", "triangle", "double_zigzag", "triple_zigzag", "double_three", "triple_three"):
            self.assertIn(p, names)
        for c in counts:
            self.assertEqual(c["direction"], 1 if c["anchors"][1][1] > c["anchors"][0][1] else -1)

    def test_impulse_and_zigzag_up(self):
        self._check(1)

    def test_impulse_and_zigzag_down_mirror(self):
        self._check(-1)

    def test_cutoff_excludes_unconfirmed_anchors(self):
        middle = self._middle()
        last = middle[-1]
        counts = candidates(middle, self.policy, cutoff=last.known - 1)
        self.assertTrue(counts)
        self.assertTrue(all(a[2] <= last.known - 1 for c in counts for a in c["anchors"]))
        self.assertFalse([c for c in counts if c["pattern"] == "impulse" and len(c["anchors"]) == 6])  # 5 confirmed
        live = [c for c in counts if c["pattern"] == "impulse"]
        self.assertEqual([len(c["anchors"]) for c in live], [5])    # v0.9.1: waves 1-4 as an in-progress window

    def test_validate_is_applied(self):
        def judge(count):
            count["status"] = PASS if count["pattern"] == "impulse" and len(count["anchors"]) == 6 else FAIL
            return count
        counts = candidates(self._middle(), self.policy, validate=judge)
        full = lambda c: c["pattern"] == "impulse" and len(c["anchors"]) == 6
        self.assertEqual({c["status"] for c in counts if full(c)}, {PASS})
        self.assertEqual({c["status"] for c in counts if not full(c)}, {FAIL})

    def test_subdivision_unverified_without_lower_pivots(self):
        imp = [c for c in candidates(self._middle(), self.policy) if c["pattern"] == "impulse"
               and len(c["anchors"]) == 6][0]
        self.assertEqual(subdivision_evidence(imp, [], lambda c: c)["subdivisions"], UNVERIFIED)
        self.assertEqual(subdivision_evidence(imp, None, lambda c: c)["subdivisions"], UNVERIFIED)
        self.assertEqual(subdivision_evidence(imp, [pv(120, 1, HIGH)], None)["subdivisions"], UNVERIFIED)
        counts = candidates(self._middle(), self.policy, validate=lambda c: c, lower_pivots=[])
        self.assertTrue(all(c["subdivisions"] == UNVERIFIED for c in counts))

    def test_subdivision_reports_best_non_fail_per_leg(self):
        imp = [c for c in candidates(self._middle(), self.policy) if c["pattern"] == "impulse"
               and len(c["anchors"]) == 6][0]
        (t0, _, _), (t1, _, _) = imp["anchors"][0], imp["anchors"][1]
        inner_t = [t0 + k * STEP for k in (2, 4, 6, 8)]      # leg 1 (0 -> 10) seen as 0-3-1-6-4-10
        lower = [pv(inner_t[0], 3, HIGH), pv(inner_t[1], 1, LOW), pv(inner_t[2], 6, HIGH), pv(inner_t[3], 4, LOW)]
        self.assertTrue(all(t0 < t < t1 for t in inner_t))

        def judge(count):
            count["status"] = PASS if count["pattern"] in MOTIVE else FAIL
            return count
        subdivision_evidence(imp, lower, judge)
        legs = imp["subdivisions"]
        self.assertEqual(len(legs), 5)
        self.assertEqual(legs[0]["leg"], 1)
        self.assertEqual(legs[0]["waves"], 5)
        self.assertEqual(legs[0]["status"], PASS)
        self.assertEqual([a[1] for a in legs[0]["anchors"]], [0, 3, 1, 6, 4, 10])
        self.assertEqual(legs[1:], [UNVERIFIED] * 4)

    def test_subdivision_tie_between_families_is_unverified(self):
        imp = [c for c in candidates(self._middle(), self.policy) if c["pattern"] == "impulse"
               and len(c["anchors"]) == 6][0]
        t0 = imp["anchors"][0][0]
        lower = [pv(t0 + 2 * STEP, 3, HIGH), pv(t0 + 4 * STEP, 1, LOW), pv(t0 + 6 * STEP, 6, HIGH),
                 pv(t0 + 8 * STEP, 4, LOW)]

        def all_pass(count):
            count["status"] = PASS
            return count
        self.assertEqual(subdivision_evidence(imp, lower, all_pass)["subdivisions"], UNVERIFIED)


if __name__ == "__main__":
    unittest.main()
