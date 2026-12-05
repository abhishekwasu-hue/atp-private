"""v0.9.1 follow-up: one wave-count source for A1, count conflict from implied directions, all-zigzag
combinations, wave-1-based wave-5 set, answer keys K16 / K18 (private key files through AMW_TRADE_DATA; CI runs the
same formulas on made-up numbers)."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import ew_fib as fib
from ew_rules import evaluate
from ew_types import FAIL
from test_ew_m1_m2 import bars_from, path
from private_keys import REASON, load

K16, K18 = load("K16"), load("K18")

SERIES = path([3, 0, 10, 4, 14, 11, 18, 15, 17, 12, 16, 13])


def analysis(sign=1, **extra):
    from analyze import analyze
    rows = [{"t": b.t, "open": b.open, "high": b.high, "low": b.low, "close": b.close} for b in bars_from(SERIES, sign)]
    return analyze({"as_of": rows[-1]["t"], "timeframes": ["15m"], "ohlc": {"15m": rows}, **extra}), rows


class OneSource(unittest.TestCase):
    def test_primary_and_alternate_come_from_the_engine_ranking(self):
        for sign in (1, -1):
            result, _ = analysis(sign)
            eng = result["elliott"]
            self.assertEqual([tuple(a) for a in result["primary"]["anchors"]],
                             [tuple(a) for a in eng["primary"]["anchors"]])
            self.assertEqual([tuple(a) for a in result["alternate"]["anchors"]],
                             [tuple(a) for a in eng["alternate"]["anchors"]])
            self.assertEqual(result["evidence"]["mtf"]["count_conflict"], eng["dual_plan"])

    def test_equal_highs_one_pivot_on_the_wave_path(self):
        from analyze import wave_pivot_sets
        bars = bars_from([0, 1, 2, 5, 3, 5, 2, 1, 0])          # equal highs at bars 3 and 5
        highs = [p for p in wave_pivot_sets(bars, {"pivot_width": 2}, None)["pivot_width"] if p.kind == "HIGH"]
        self.assertEqual(len(highs), 1)
        self.assertEqual(highs[0].t, bars[5].t)                # the later bar

    def test_hypotheses_ranked_by_ew_counts_and_conflict_from_directions(self):
        _, rows = analysis()
        # swing pivots of SERIES in order: 0 10 4 14 11 18 15 17 12 16 13 (each found after the previous one)
        times, i = {}, 0
        for price in (0, 10, 4, 14, 11, 18, 15, 17):
            i = next(k for k in range(i, len(rows)) if rows[k]["close"] == price)
            times[price] = rows[i]["t"]
        anchor = lambda price: [times[price], float(price), times[price] + 120]
        up = {"pattern": "zigzag", "anchors": [anchor(4), anchor(14), anchor(11)], "next_bias": "BULLISH"}
        down = {"pattern": "zigzag", "anchors": [anchor(18), anchor(15), anchor(17)], "next_bias": "BEARISH"}
        result, _ = analysis(hypotheses=[up, down])
        self.assertIsNotNone(result["alternate"])               # a PENDING alternate is kept (non-FAIL)
        self.assertTrue(result["evidence"]["mtf"]["count_conflict"])
        result, _ = analysis(hypotheses=[up, dict(down, next_bias="BULLISH")])
        self.assertFalse(result["evidence"]["mtf"]["count_conflict"])


class Combinations(unittest.TestCase):
    def test_all_zigzag_components_are_a_double_zigzag(self):
        kids = ["zigzag", "flat", "zigzag"]
        self.assertEqual(evaluate("double_three", [0, 10, -2, 15], children=kids)["status"], FAIL)
        self.assertEqual(evaluate("double_zigzag", [0, 10, -2, 15], children=kids)["status"], FAIL)
        out = evaluate("double_three", [0, 10, 6, 15], children=["zigzag", "zigzag", "flat"])
        self.assertNotEqual(out["rules"]["not_all_zigzags"], FAIL)
        out = evaluate("triple_three", [0, 10, 6, 12, 9, 14], children=["zigzag"] * 5)
        self.assertEqual(out["rules"]["not_all_zigzags"], FAIL)


class WaveFiveSet(unittest.TestCase):
    def test_wave1_based_set_is_one_and_618_only(self):
        from advance_plans import projections
        c = {"pattern": "impulse", "anchors": [[1, 0, 1], [2, 3, 2], [3, 1.15, 3], [4, 7.9, 4], [5, 5.3, 5]],
             "status": "PENDING", "hypothesis": "PRIMARY", "count_id": "x"}
        san = sorted(l["ratio"] for l in projections(c, "15m") if l["measurement"] == "EXTENSION_SAN_WAVE_1")
        self.assertEqual(san, [.618, 1])
        self.assertFalse(any(abs(l["price"] - 6.446) < .01 for l in projections(c, "15m")))
        m5 = sorted(l["ratio"] for l in fib.wave5_levels([0, 3, 1.15, 7.9, 5.3], 1) if l["name"].startswith("w5 =") and "x w1" in l["name"])
        self.assertEqual(m5, [.618, 1.0])


class AnswerKeys(unittest.TestCase):
    @unittest.skipUnless(K16, REASON)
    def test_k16_wave2_618(self):
        w1, want = K16["inputs"]["wave1"], K16["expected"]["retrace_618"]
        self._wave2_618(w1, want)

    def test_wave2_618_formula(self):
        """Made-up wave 1 100 -> 200: 200 - .618 x 100 = 138.2, mirrored for a bear wave."""
        self._wave2_618([100.0, 200.0], 138.2)

    def _wave2_618(self, w1, want):
        lv = next(l for l in fib.retracements(w1, 1) if l["ratio"] == .618)
        self.assertEqual(round(lv["price"], 1), want)
        lv = next(l for l in fib.retracements([-p for p in w1], -1) if l["ratio"] == .618)
        self.assertEqual(round(lv["price"], 1), -want)

    @unittest.skipUnless(K18, REASON)
    def test_k18_c_1618_a(self):
        i = K18["inputs"]
        self._c_1618_a(*i["a"], i["b_end"], i["direction"], K18["expected"]["c_1618"])

    def test_c_1618_a_formula(self):
        """Made-up zigzag: A 200 -> 180, B ends 190: C = 190 - 1.618 x 20 = 157.6."""
        self._c_1618_a(200.0, 180.0, 190.0, -1, 157.6)

    def _c_1618_a(self, a0, a1, b_end, d, want):
        lv = next(l for l in fib.zigzag_levels(a0, a1, b_end, d) if l["ratio"] == 1.618 and l["role"] == "MULTIPLE")
        self.assertEqual(round(lv["price"], 1), want)


if __name__ == "__main__":
    unittest.main()


class InProgressAndChart(unittest.TestCase):
    def test_wave4_window_gives_wave5_levels_and_key_prices(self):
        from ew_engine import count_levels, run
        from ew_overlay import key_prices
        bars = bars_from(path([3, 0, 10, 4, 14, 11, 13]))       # waves 1-4 confirmed, wave 5 forming
        out = run(bars)
        live = [c for c in out["ranked"] if c["pattern"] == "impulse" and len(c["anchors"]) == 5]
        self.assertTrue(live)
        names = [lv["name"] for lv in count_levels(live[0])]
        self.assertIn("w5 = 0.618 x net(1..3)", names)
        prices = key_prices(out, bars)
        lo, hi = min(b.low for b in bars), max(b.high for b in bars)
        self.assertTrue(all(lo - (hi - lo) <= p <= hi + (hi - lo) for p in prices))

    def test_missing_evidence_ranks_lower(self):
        from ew_counts import rank
        from ew_types import new_count
        a = dict(new_count("zigzag", 1, [(0, 0, 0), (1, 1, 1), (2, .5, 2), (3, 2, 3)]), status="PENDING",
                 rules={"subdivisions": "INSUFFICIENT_DATA"}, score=0)
        b = dict(new_count("leading", 1, [(0, 0, 0), (1, 1, 1), (2, .5, 2), (3, 2, 3), (4, 1.5, 4)]),
                 status="PENDING", rules={"subdivisions": "INSUFFICIENT_DATA", "wave_position": "INSUFFICIENT_DATA"},
                 score=1)
        self.assertEqual(rank([b, a])["primary"]["pattern"], "zigzag")


class ClusterBand(unittest.TestCase):
    def test_band_is_a_fraction_of_the_reference_swing_and_needs_three_levels(self):
        from ew_engine import cluster_band, price_clusters
        from ew_types import Policy, new_count
        count = new_count("impulse", 1, [(0, 100.0, 0), (5, 200.0, 5)])
        self.assertIsNone(cluster_band(count, Policy(cluster_tolerance=None)))   # unset: no clusters
        self.assertEqual(cluster_band(count, Policy(cluster_tolerance=.03)), 3.0)
        lv = lambda price, a: fib.level("x", "MULTIPLE", 1.0, price, "f", [("P", a)], 1.0, "VG")
        two = [lv(150.0, 1), lv(151.0, 2)]
        self.assertEqual(price_clusters(two, count, Policy(cluster_tolerance=.03)), [])
        three = two + [lv(152.0, 3)]
        out = price_clusters(three, count, Policy(cluster_tolerance=.03))
        self.assertEqual(out[0]["count"], 3)
        self.assertEqual(price_clusters(three, count, Policy(cluster_tolerance=.005)), [])   # band 0.5
