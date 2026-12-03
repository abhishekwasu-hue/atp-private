"""v0.9.2 (owner follow-up 2): guide score formula, flat B-size guide, impulse-vs-flat regression, advance_plans
wave-5 book set, market.pivots equal extremes."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from ew_counts import score_guides
from ew_engine import run
from ew_types import PASS, WARN, INSUFFICIENT
from market import Bar


def demo_bars(swings, step=5):
    """The synthetic generator of research/amw_a1/2026-12-01_v091_ew_followup/synthetic_demo.py."""
    closes = [swings[0]]
    for a, b in zip(swings, swings[1:]):
        n = max(1, round(abs(b - a) / step))
        closes += [a + (b - a) * k / n for k in range(1, n + 1)]
    bars, prev = [], closes[0]
    for i, c in enumerate(closes):
        o = prev + (c - prev) * .25
        bars.append(Bar(t=1_760_000_000 + (i + 1) * 900, open=o, high=max(o, c) + .4, low=min(o, c) - .4, close=c))
        prev = c
    return bars


IMPULSE = [118, 100, 130, 116, 170, 150, 165]


class Score(unittest.TestCase):
    def test_formula(self):
        g = {"a": {"status": PASS}, "b": {"status": PASS}, "c": {"status": WARN}, "d": {"status": INSUFFICIENT}}
        score, detail = score_guides(g)
        self.assertAlmostEqual(score, (2 - 1) / 3, places=4)
        self.assertEqual(detail["text"], "2/3, 1 deviation")
        self.assertEqual(score_guides({"d": {"status": INSUFFICIENT}})[0], 0.0)
        self.assertEqual(score_guides({"x": "PASS"})[0], 0.0)              # M3 copies of M4 guides not counted
        self.assertEqual(score_guides({"wave_4_overlaps_wave_1": WARN})[0], -1.0)


class FlatBSize(unittest.TestCase):
    def test_guide_only(self):
        from ew_guides import score
        from ew_types import Policy, new_count
        big = new_count("flat", -1, [(0, 130.4, 0), (1, 115.6, 1), (2, 170.4, 2), (3, 149.6, 3)])
        ok = new_count("flat", -1, [(0, 130.0, 0), (1, 120.0, 1), (2, 133.0, 2), (3, 115.0, 3)])
        self.assertEqual(score(big, None, Policy())[0]["flat_b_size"]["status"], WARN)     # B/A 3.7
        self.assertEqual(score(ok, None, Policy())[0]["flat_b_size"]["status"], PASS)      # B/A 1.3
        self.assertEqual(score(ok, None, Policy(fib_fit_tolerance=.1))[0]["flat_b_size"]["limit"], 1.382 * 1.1)
        mirror = new_count("flat", 1, [(t, -p, k) for t, p, k in big["anchors"]])
        self.assertEqual(score(mirror, None, Policy())[0]["flat_b_size"]["status"], WARN)


class ImpulseOverFlat(unittest.TestCase):
    def test_synthetic_impulse_is_primary_when_fib_fit_tolerance_is_set(self):
        for sign in (1, -1):
            bars = demo_bars([sign * v for v in IMPULSE])
            out = run(bars, {"ew_policy": {"fib_fit_tolerance": .05}})
            self.assertEqual(out["primary"]["pattern"], "impulse")
            # Prompt 7 T5: here wave 4 (20 points, 4 bars) exceeds wave 2 (14 points, 3 bars) in BOTH price and bars -
            # OVERBALANCED - so the waves 1-4 count is weighted down and the reading "waves 1-3 done, wave 4 still
            # forming" leads; either way the primary is the impulse.
            self.assertIn(len(out["primary"]["anchors"]), (4, 5))
            if len(out["primary"]["anchors"]) == 4:
                self.assertTrue(out["primary"].get("forming_tail"))
            self.assertEqual(out["alternate"]["pattern"], "flat")
            self.assertEqual(out["alternate"]["guides"]["flat_b_size"]["status"], WARN)


class AdvancePlansWaveFive(unittest.TestCase):
    def test_book_set_only(self):
        from advance_plans import projections
        c = {"pattern": "impulse", "anchors": [[1, 0, 1], [2, 3, 2], [3, 1.15, 3], [4, 7.9, 4], [5, 5.3, 5]],
             "status": "PENDING", "hypothesis": "PRIMARY", "count_id": "x"}
        five = [l for l in projections(c, "15m") if l["wave_role"] == "5"]
        vg = sorted(l["ratio"] for l in five if l["measurement"] == "EXTENSION_VG_NET_1_3")
        san = sorted(l["ratio"] for l in five if l["measurement"] == "EXTENSION_SAN_WAVE_1")
        self.assertEqual(vg, [.382, .618, 1.618])
        self.assertEqual(san, [.618, 1])


class MarketPivots(unittest.TestCase):
    def test_equal_extremes_one_pivot(self):
        from market import pivots
        rows = [0, 1, 2, 5, 3, 5, 2, 1, 0]
        bars = [Bar(t=(i + 1) * 60, open=v, high=v, low=v, close=v) for i, v in enumerate(rows)]
        highs = [p for p in pivots(bars, 2) if p.side == 1]
        self.assertEqual([(p.t, p.price) for p in highs], [(bars[5].t, 5)])
        self.assertEqual(highs[0].known, bars[7].t)
        lows = [p for p in pivots([Bar(t=b.t, open=-b.open, high=-b.low, low=-b.high, close=-b.close)
                                   for b in bars], 2) if p.side == -1]
        self.assertEqual([(p.t, p.price) for p in lows], [(bars[5].t, -5)])


if __name__ == "__main__":
    unittest.main()
