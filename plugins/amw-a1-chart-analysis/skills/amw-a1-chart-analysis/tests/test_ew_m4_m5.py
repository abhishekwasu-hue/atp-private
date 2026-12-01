"""M4 guideline scorer and M5 Fibonacci / channel engine (Visual Guide to Elliott Wave Trading = VG).

Answer keys are from notes_VisualGuideEW_IMPLEMENTATION.md section 13. The spec prints only outputs for most keys;
where it does, the INPUTS used here are derived from the book's own numbers as given in the build order
(K1 width 3.03 / E 20.81; K2 P4 20.81 / w1 5.31; K6 P4 284.91 / net 176.86; K7 anchor 284.88 / P0 145.30;
K8 P2 797.1 / w1 23.3; K17 X 992.45 / W 65.05; K14 (iii) 70.80 / (v) 70.78). K4, K5, K16, K18, K20: the inputs are
not in the spec, so those tests check the formula identity only.
"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import ew_channels as ch
import ew_fib as fib
import ew_guides as gd
from ew_types import INSUFFICIENT, PASS, WARN, Policy, new_count, project


def bars_through(points):
    """Closed bars along straight segments through (idx, price) points; consecutive ranges overlap (no gaps)."""
    out, prev = [], points[0][1]
    for (i0, p0), (i1, p1) in zip(points, points[1:]):
        for i in range(i0 + (0 if not out else 1), i1 + 1):
            v = p0 if i == i0 else p0 + (p1 - p0) * (i - i0) / (i1 - i0)
            o = prev
            out.append({"t": i, "open": o, "high": max(o, v), "low": min(o, v), "close": v})
            prev = v
    return out


def mirror_bars(bars):
    return [{"t": b["t"], "open": -b["open"], "high": -b["low"], "low": -b["high"], "close": -b["close"]} for b in bars]


def count_of(pattern, d, points, **extra):
    c = new_count(pattern, d, [(i, p, i) for i, p in points])
    c.update(extra)
    return c


def mirror_points(points):
    return [(i, -p) for i, p in points]


def both(pattern, points, bars=None, **extra):
    """Yield (bull count, bars) and the mirrored (bear count, bars)."""
    bars = bars if bars is not None else bars_through(points)
    d = 1 if points[1][1] > points[0][1] else -1
    yield count_of(pattern, d, points, **extra), bars
    yield count_of(pattern, -d, mirror_points(points), **extra), mirror_bars(bars)


IMPULSE = [(0, 0.0), (5, 10.0), (10, 4.0), (16, 21.0), (20, 15.0), (26, 25.0)]


# ---------------------------------------------------------------- M5 Fibonacci ---------------------------------
class Probe(unittest.TestCase):
    def test_review_probe_wave5_levels(self):
        """Review probe: P0=0,P1=3,P2=1.15,P3=7.9,P4=5.3 -> 8.32 (.382 net), 10.18 (.618 net), 8.30 (w5 = w1)."""
        p = [0, 3, 1.15, 7.9, 5.3]
        lv = {(x["name"], x.get("condition")): round(x["price"], 2) for x in fib.wave5_levels(p, 1)}
        self.assertEqual(lv[("w5 = 0.382 x net(1..3)", None)], 8.32)
        self.assertEqual(lv[("w5 = 0.618 x net(1..3)", None)], 10.18)
        self.assertEqual(lv[("w5 = 1.0 x w1", "wave 3 extended")], 8.30)
        w3 = abs(p[3] - p[2])
        for x in fib.wave5_levels(p, 1):
            for r in (.236, .382, .5, .618, .786, 1.0, 1.272, 1.618, 2.0, 2.618):
                self.assertNotAlmostEqual(x["price"], p[4] + r * w3, places=6)
            self.assertNotIn("len(w3)", x["formula"])

    def test_no_wave5_level_from_wave3_length_anywhere(self):
        """Move P2 only (changes len(w3), keeps w1, net(1..3), P4): no wave-5 level from P4 may change."""
        a, b = [0, 3, 1.15, 7.9, 5.3], [0, 3, 2.0, 7.9, 5.3]
        for ext in (None, 1, 3, 5):
            la = [x for x in fib.wave5_levels(a, 1, ext) if "P2" not in dict(x["anchors"])]
            lb = [x for x in fib.wave5_levels(b, 1, ext) if "P2" not in dict(x["anchors"])]
            self.assertEqual([x["price"] for x in la], [x["price"] for x in lb])
        for x in fib.impulse_levels([0, 3, 1.15, 7.9, 5.3, 9.0], 1):
            if x["name"].startswith("w5"):
                self.assertNotIn("len(w3)", x["formula"])


class AnswerKeys(unittest.TestCase):
    def test_k1_triangle_thrust(self):
        """K1: width 3.03, E 20.81, down -> 17.78 (formula and geometry at the start of A)."""
        self.assertEqual(round(fib.thrust_from_width(20.81, 3.03, -1), 2), 17.78)
        pts = [(0, 18.0), (2, 21.5), (4, 19.12), (6, 21.0), (8, 19.52), (10, 20.81)]
        t = fib.triangle_thrust(pts, -1)
        self.assertAlmostEqual(t["width"], 3.03, places=9)
        self.assertEqual(round(t["price"], 2), 17.78)
        self.assertEqual(t["measured_at"], "start of A")
        self.assertEqual(fib.triangle_thrust(pts, -1, "expanding")["measured_at"], "end of E")

    def _k2(self, p4):
        p = [30.0, 30.0 - 5.31, 27.0, 18.0, p4]
        return {x["ratio"]: x["price"] for x in fib.wave5_levels(p, -1, extended=3) if x.get("condition")}

    def test_k2_wave5_of_wave1(self):
        """K2: P4 20.81, w1 5.31, down, wave 3 extended -> 15.50 / 17.53; zone 17.53-17.78 midpoint 17.66."""
        lv = self._k2(20.81)
        self.assertEqual(round(lv[1.0], 2), 15.50)
        self.assertEqual(round(lv[.618], 2), 17.53)
        self.assertAlmostEqual(fib.zone_midpoint(17.53, 17.78), 17.66, delta=.0051)

    def test_k3_retarget_when_e_moves(self):
        """K3: E 20.81 -> 20.30 (-0.51): both zone levels are linear in E, so the 17.66 target moves to 17.15."""
        def mid(e):
            return fib.zone_midpoint(self._k2(e)[.618], fib.thrust_from_width(e, 3.03, -1))
        self.assertAlmostEqual(mid(20.30) - mid(20.81), -0.51, places=9)
        self.assertAlmostEqual(fib.zone_midpoint(17.53 - .51, 17.78 - .51), 17.15, delta=.0051)
        self.assertAlmostEqual(mid(20.30), 17.15, delta=.006)

    def test_k6_wave5_of_net13(self):
        """K6: P4 284.91, net(1..3) 176.86, up -> 352.47 / 394.21."""
        p = [145.30, 200.0, 170.0, 145.30 + 176.86, 284.91]
        lv = {x["ratio"]: x["price"] for x in fib.wave5_levels(p, 1, extended=None) if "condition" not in x}
        self.assertEqual(round(lv[.382], 2), 352.47)
        self.assertEqual(round(lv[.618], 2), 394.21)

    def test_k7_dividers(self):
        """K7: wave-4 anchor 284.88, P0 145.30, up -> golden 371.16 / half 424.48 (formula gives 424.46; 0.02)."""
        lv = {x["name"]: x["price"] for x in fib.dividers(145.30, 322.16, 284.88, 1)}
        self.assertAlmostEqual(lv["P4 at 0.618 of 0->5"], 371.16, delta=.005)
        self.assertAlmostEqual(lv["P4 at 0.5 of 0->5"], 424.48, delta=.02 + 1e-9)
        self.assertEqual(len(fib.dividers(145.30, 322.16, 284.88, 1)), 6)
        bear = {x["name"]: x["price"] for x in fib.dividers(-145.30, -322.16, -284.88, -1)}
        self.assertAlmostEqual(bear["P4 at 0.618 of 0->5"], -lv["P4 at 0.618 of 0->5"], places=9)

    def test_k8_wave3(self):
        """K8: P2 797.1, w1 23.3, up -> 834.8 / 858.1."""
        lv = {x["ratio"]: x["price"] for x in fib.wave3_levels([780.0, 803.3, 797.1], 1)}
        self.assertEqual(round(lv[1.618], 1), 834.8)
        self.assertEqual(round(lv[2.618], 1), 858.1)

    def test_k17_double_zigzag(self):
        """K17: X 992.45, W 65.05, down -> Y = W 927.4, Y = 1.618 W 887.2."""
        lv = {x["name"]: x["price"] for x in fib.double_zigzag_levels(1040.0, 1040.0 - 65.05, 992.45, -1)}
        self.assertAlmostEqual(lv["Y = 1.0 x W"], 927.4, delta=.05)
        self.assertAlmostEqual(lv["Y = 1.618 x W"], 887.2, delta=.05)

    def test_k14_truncation(self):
        """K14: (iii) 70.80, (v) 70.78, up -> truncated; mirrored bear the same."""
        self.assertTrue(gd.is_truncated(70.80, 70.78, 1))
        self.assertTrue(gd.is_truncated(-70.80, -70.78, -1))
        self.assertFalse(gd.is_truncated(70.80, 70.85, 1))

    def test_k20_equality_formula(self):
        """K20 (inputs not in the spec): wave 5 = wave 1 from P4 is P4 + d*len(w1)."""
        p = [40.0, 35.0, 38.0, 30.0, 34.55]
        lv = [x for x in fib.wave5_levels(p, -1, 3) if x["name"] == "w5 = 1.0 x w1"][0]
        self.assertAlmostEqual(lv["price"], 34.55 - 5.0, places=9)

    def test_k4_k5_k16_k18_identities(self):
        """K4/K5/K16/K18: formula identities only (inputs not in the spec)."""
        p = [100.0, 140.0, 120.0, 200.0, 180.0]
        k4 = [x for x in fib.wave5_levels(p, 1) if x["ratio"] == .618 and "condition" not in x][0]
        self.assertAlmostEqual(k4["price"], 180.0 + .618 * 100.0, places=9)
        k5 = [x for x in fib.expanded_flat_levels(100.0, 90.0, 102.0, -1) if x["name"] == "C = 1.618 x A"][0]
        self.assertAlmostEqual(k5["price"], 102.0 - 1.618 * 10.0, places=9)
        k16 = [x for x in fib.retracements([100.0, 140.0], 1) if x["ratio"] == .618][0]
        self.assertAlmostEqual(k16["price"], 140.0 - .618 * 40.0, places=9)
        k18 = [x for x in fib.zigzag_levels(100.0, 90.0, 95.0, -1) if x["name"] == "C = 1.618 x A"][0]
        self.assertAlmostEqual(k18["price"], 95.0 - 16.18, places=9)


class FibEngine(unittest.TestCase):
    def test_level_shape(self):
        for x in fib.impulse_levels([0, 3, 1.15, 7.9, 5.3, 9.0], 1):
            self.assertTrue({"name", "role", "ratio", "price", "formula", "anchors", "base", "source"} <= set(x))
            self.assertTrue(x["source"].startswith("VG"))

    def test_retracement_ratio_sets(self):
        lv = fib.retracements([0, 10, 4, 20, 15, 25], 1)
        self.assertEqual(sorted(x["ratio"] for x in lv if x["name"].startswith("w2")), [.5, .618, .786])
        self.assertEqual(sorted(x["ratio"] for x in lv if x["name"].startswith("w4")), [.236, .382, .5])
        whole = [x for x in lv if x["name"] == "impulse .382 retrace"][0]
        self.assertAlmostEqual(whole["price"], 25 - .382 * 25, places=9)
        bear = fib.retracements([0, -10, -4, -20, -15, -25], -1)
        self.assertEqual([round(-x["price"], 9) for x in bear], [round(x["price"], 9) for x in lv])
        area = fib.retracements([0, 10, 4, 20, 15, 30], 1, ext5_wave2=(19.0, 18.0))
        self.assertEqual(len([x for x in area if x.get("condition") == "wave 5 extended"]), 2)

    def test_extension_sets(self):
        p = [0, 10, 4, 20, 15]
        self.assertEqual(len(fib.wave5_levels(p, 1, extended=None)), 2 + 1 + 2 + 1)
        ext1 = [x for x in fib.wave5_levels(p, 1, extended=1) if x.get("condition")]
        self.assertEqual([round(x["price"], 6) for x in ext1], [round(4 + .618 * 10, 6)])
        ext5 = [x for x in fib.wave5_levels(p, 1, extended=5) if x.get("condition")]
        self.assertEqual([round(x["price"], 6) for x in ext5], [round(15 + 1.618 * 20, 6)])

    def test_corrections(self):
        zz = {x["name"]: x["price"] for x in fib.zigzag_levels(0, -10, -4, -1)}
        self.assertAlmostEqual(zz["C = 1.0 x A"], -14)
        self.assertAlmostEqual(zz["C = 0.618 x A beyond A end"], -16.18)
        tz = {x["name"]: x["price"] for x in fib.triple_zigzag_levels(0, -10, -5, -13, -9, -1)}
        self.assertAlmostEqual(tz["Z = W"], -19)
        self.assertAlmostEqual(tz["Z = Y"], -17)
        self.assertAlmostEqual(tz["Z = .618 x Y"], -9 - .618 * 8)
        rf = {x["name"]: x["price"] for x in fib.regular_flat_levels(0, -10, -0.2, -1)}
        self.assertAlmostEqual(rf["B = A"], 0)
        self.assertAlmostEqual(rf["C = A"], -10.2)
        ef = {x["name"]: x["price"] for x in fib.expanded_flat_levels(0, -10, 2, -1)}
        self.assertAlmostEqual(ef["B = 1.236 x A"], 2.36)
        self.assertAlmostEqual(ef["B = 1.382 x A"], 3.82)
        self.assertAlmostEqual(ef["C = 1.618 x A"], 2 - 16.18)
        tri = fib.triangle_leg_levels([0, 10, 4, 9])
        self.assertAlmostEqual(tri[0]["price"], 9 - .618 * 6)
        exp = fib.triangle_leg_levels([0, 4, 1, 6], "expanding")
        self.assertAlmostEqual(exp[0]["price"], 6 - 1.618 * 3)

    def test_depth_of_correction(self):
        z = fib.depth_of_correction(18.0, 16.5)
        self.assertEqual((z["low"], z["high"], z["focus"]), (16.5, 18.0, 16.5))
        self.assertTrue(fib.in_zone(17.0, z))
        self.assertFalse(fib.in_zone(15.0, z))

    def test_clusters_independent_anchors(self):
        p = [145.30, 200.0, 170.0, 322.16, 284.91]
        levels = fib.wave5_levels(p, 1) + fib.dividers(145.30, 322.16, 284.91, 1)
        self.assertEqual(fib.clusters(levels, None), [])
        found = fib.clusters(levels, 10.0)
        top = found[0]
        self.assertEqual(top["members"], ["P4 at 0.5 of 0->5", "P3 at 0.618 of 0->5"])
        keys = [frozenset(round(v, 10) for _, v in x["anchors"]) for x in top["levels"]]
        self.assertEqual(len(keys), len(set(keys)))
        # the same measurement from a primary and an alternate count is counted once
        dup = fib.wave5_levels(p, 1) + fib.wave5_levels(p, 1)
        self.assertEqual(fib.clusters(dup, 1.0), [])
        # .382 and .618 of the same net never confirm each other
        self.assertEqual(fib.clusters(fib.wave5_levels(p, 1)[:2], 1000.0), [])

    def test_bar_count_informational(self):
        rows = fib.bar_count(20, p4_idx=40, diagonal_bars=30)
        self.assertEqual([round(r["bars"], 3) for r in rows], [7.64, 10.0, 12.36, 10.0, 15.0])
        self.assertTrue(all(r["informational"] for r in rows))
        self.assertAlmostEqual(rows[0]["idx"], 47.64)
        self.assertEqual(fib.bar_count(None), [])


# ---------------------------------------------------------------- M5 channels -----------------------------------
class Channels(unittest.TestCase):
    PTS = [(0, 0.0), (5, 10.0), (10, 4.0), (16, 21.0), (20, 15.0)]

    def test_impulse_channel_default_p3(self):
        c = ch.impulse_channel(self.PTS, 1, Policy())
        self.assertEqual(c["through"], "P3")
        self.assertEqual(c["steep"], INSUFFICIENT)
        self.assertAlmostEqual(ch.value_at(c["base"], 20), 15.0)
        self.assertAlmostEqual(ch.value_at(c["parallel"], 16), 21.0)
        self.assertAlmostEqual(ch.value_at(c["parallel"], 26), 32.0)
        bear = ch.impulse_channel(mirror_points(self.PTS), -1, Policy())
        self.assertAlmostEqual(ch.value_at(bear["parallel"], 26), -32.0)

    def test_steep_wave3_through_p1_and_redraw(self):
        c = ch.impulse_channel(self.PTS, 1, Policy(steep_wave3_ratio=1.2))   # w3 slope 2.83 > 1.2 x 2.0
        self.assertEqual(c["through"], "P1")
        self.assertEqual(ch.impulse_channel(self.PTS, 1, Policy(steep_wave3_ratio=2.0))["through"], "P3")
        same, status = ch.redraw_after_break(c, self.PTS, (24, 40.0), None)
        self.assertEqual((same["through"], status), ("P1", INSUFFICIENT))
        red, status = ch.redraw_after_break(c, self.PTS, (24, 40.0), 1.0)
        self.assertEqual((red["through"], status, red["redrawn"]), ("P3", PASS, True))

    def test_throw_over_and_completion_break(self):
        c = ch.impulse_channel(self.PTS, 1, Policy())
        self.assertTrue(ch.throw_over(c["parallel"], (26, 33.0), 1))
        self.assertFalse(ch.throw_over(c["parallel"], (26, 30.0), 1))
        bars = bars_through(self.PTS + [(26, 30.0), (32, 18.0)])
        hit = ch.completion_break(c, bars, 26)
        self.assertIsNotNone(hit)
        self.assertLess(bars[hit]["close"], ch.value_at(c["base"], hit))
        cb = ch.impulse_channel(mirror_points(self.PTS), -1, Policy())
        self.assertEqual(ch.completion_break(cb, mirror_bars(bars), 26), hit)
        self.assertTrue(ch.throw_over(ch.diagonal_13_line((1, 10), (3, 14)), (5, 19), 1))

    def test_zigzag_channel(self):
        z = ch.zigzag_channel((0, 0.0), (5, -10.0), (9, -4.0), -1)
        self.assertAlmostEqual(ch.value_at(z["parallel"], 5), -10.0)
        self.assertAlmostEqual(ch.value_at(z["base"], 9), -4.0)
        bars = bars_through([(0, 0.0), (5, -10.0), (9, -4.0), (18, -15.0), (24, -2.0)])
        hit = ch.completion_break(z, bars, 18)
        self.assertGreater(bars[hit]["close"], ch.value_at(z["base"], hit))


# ---------------------------------------------------------------- M4 guides -------------------------------------
class Guides(unittest.TestCase):
    TOL = Policy(fib_fit_tolerance=.02)

    def _bump(self, bars, idx, beyond_price):
        b = dict(bars[idx])
        b["high"] = max(b["high"], beyond_price)
        out = list(bars)
        out[idx] = b
        return out

    def test_impulse_bull_bear(self):
        sideways_w4 = self._bump(bars_through(IMPULSE), 18, 21.5)
        for c, bars in both("impulse", IMPULSE, sideways_w4):
            g, s = gd.score(c, bars, self.TOL)
            self.assertEqual(g["alternation"]["status"], PASS, g["alternation"])
            self.assertEqual((g["alternation"]["wave2"], g["alternation"]["wave4"]), ("SHARP", "SIDEWAYS"))
            self.assertEqual(g["slope_w2_vs_w1"]["status"], PASS)
            self.assertEqual(g["extension"]["extended"], 3)
            self.assertEqual(g["extension"]["method"][3], "FALLBACK")
            self.assertEqual(g["extension_consequence"]["status"], PASS)
            self.assertEqual(g["truncation"]["status"], PASS)
            self.assertEqual(g["fibonacci_fit"]["status"], PASS)
            self.assertEqual(g["fibonacci_fit"]["nearest"], "w5 = 1.0 x w1")
            self.assertEqual(s, float(sum(v["status"] == PASS for v in g.values())))
            self.assertNotIn("FAIL", [v["status"] for v in g.values()])

    def test_impulse_guides_broken_warn_only(self):
        for c, bars in both("impulse", IMPULSE):
            g, _ = gd.score(c, bars, self.TOL)
            self.assertEqual(g["alternation"]["status"], WARN)          # both sharp
        steep_w2 = [(0, 0.0), (5, 10.0), (6, 4.0), (16, 21.0), (20, 15.0), (26, 25.0)]
        for c, bars in both("impulse", steep_w2):
            self.assertEqual(gd.score(c, bars, self.TOL)[0]["slope_w2_vs_w1"]["status"], WARN)
        trunc = [(0, 0.0), (5, 10.0), (10, 4.0), (16, 21.0), (20, 15.0), (26, 20.5)]
        for c, bars in both("impulse", trunc):
            g, _ = gd.score(c, bars, self.TOL)
            self.assertEqual(g["truncation"]["status"], WARN)
            self.assertTrue(g["truncation"]["truncated"])
            self.assertEqual(g["truncation"]["subwaves"], "UNVERIFIED")
            self.assertEqual(g["fibonacci_fit"]["status"], WARN)

    def test_unset_tolerance_is_insufficient(self):
        for c, bars in both("impulse", IMPULSE):
            g, _ = gd.score(c, bars, Policy(fib_fit_tolerance=None))      # explicitly unset (default is 0.05)
            self.assertEqual(g["fibonacci_fit"]["status"], INSUFFICIENT)
            self.assertEqual(g["channel_fit"]["status"], INSUFFICIENT)
        g, _ = gd.score(count_of("impulse", 1, IMPULSE), None, self.TOL)
        for key in ("alternation", "slope_w2_vs_w1", "channel_fit", "gap_position"):
            self.assertEqual(g[key]["status"], INSUFFICIENT, key)

    def test_extension_book_definition_with_subwaves(self):
        sub3 = [(10, 4.0), (11, 9.0), (12, 7.0), (14, 18.0), (15, 16.0), (16, 21.0)]   # sub 3 = 11 >= max(w1, w5)
        for c, bars in both("impulse", IMPULSE):
            m = 1 if c["direction"] == 1 else -1
            lower = {"subwaves": {3: [(t, m * p) for t, p in sub3]}}
            g, _ = gd.score(c, bars, self.TOL, lower)
            self.assertEqual(g["extension"]["method"][3], "BOOK")
            self.assertEqual(g["extension"]["extended"], 3)
        short = [(10, 4.0), (11, 7.0), (12, 6.0), (14, 14.0), (15, 12.0), (16, 21.0)]   # max sub 9 < 10
        g, _ = gd.score(count_of("impulse", 1, IMPULSE), bars_through(IMPULSE), self.TOL,
                        {"subwaves": {3: short}})
        self.assertEqual(g["extension"]["status"], WARN)

    def test_channel_fit(self):
        near = [(0, 0.0), (5, 10.0), (10, 4.0), (16, 21.0), (20, 15.0), (26, 31.9)]
        short = [(0, 0.0), (5, 10.0), (10, 4.0), (16, 21.0), (20, 15.0), (26, 25.0)]
        for pts, want in ((near, PASS), (short, WARN)):
            for c, bars in both("impulse", pts):
                self.assertEqual(gd.score(c, bars, Policy(fib_fit_tolerance=.05))[0]["channel_fit"]["status"], want)
        zz = [(0, 0.0), (5, -10.0), (9, -4.0), (18, -15.0 - 7 / 9)]
        for c, bars in both("zigzag", zz):
            self.assertEqual(gd.score(c, bars, Policy(fib_fit_tolerance=.05))[0]["channel_fit"]["status"], PASS)
        diag = [(0, 0.0), (3, 10.0), (5, 5.0), (8, 13.0), (10, 9.0), (12, 16.5)]
        for c, bars in both("ending_diagonal", diag):
            self.assertEqual(gd.score(c, bars, self.TOL)[0]["channel_fit"]["status"], PASS)   # throw-over
        diag_in = diag[:-1] + [(12, 14.0)]
        for c, bars in both("ending_diagonal", diag_in):
            self.assertEqual(gd.score(c, bars, self.TOL)[0]["channel_fit"]["status"], WARN)

    def test_depth_of_correction(self):
        for zone, want in (((16.0, 14.5), PASS), ((18.0, 16.0), WARN)):
            for c, bars in both("impulse", IMPULSE):
                m = c["direction"]
                g, _ = gd.score(c, bars, self.TOL, {"wave4_of_3": (m * zone[0], m * zone[1])})
                self.assertEqual(g["depth_of_correction"]["status"], want)
        self.assertEqual(gd.score(count_of("impulse", 1, IMPULSE), bars_through(IMPULSE),
                                  self.TOL)[0]["depth_of_correction"]["status"], INSUFFICIENT)

    def test_gap_position(self):
        bars = bars_through(IMPULSE)
        g13 = []
        for i in range(13, len(bars)):                 # shift everything from bar 13 up by 2: gap at bar 13
            b = {k: (v + 2 if k != "t" else v) for k, v in bars[i].items()}
            g13.append(b)
        gapped = bars[:13] + g13
        pts = IMPULSE[:3] + [(16, 23.0), (20, 17.0), (26, 27.0)]
        sub3 = [(10, 4.0), (11, 9.0), (12, 7.0), (14, 18.0), (15, 16.0), (16, 23.0)]
        for c, bb in both("impulse", pts, gapped):
            m = c["direction"]
            lower = {"subwaves": {3: [(t, m * p) for t, p in sub3]}}
            g, _ = gd.score(c, bb, self.TOL, lower)
            self.assertEqual(g["gap_position"]["status"], PASS)
            self.assertEqual([t["tag"] for t in g["gap_position"]["gaps"]], ["ACCELERATION"])
            g2, _ = gd.score(c, bb, self.TOL)
            self.assertEqual(g2["gap_position"]["status"], INSUFFICIENT)
            self.assertEqual([t["tag"] for t in g2["gap_position"]["gaps"]], ["PROVISIONAL"])

    def test_third_of_third(self):
        pts = IMPULSE[:3]
        for good, want in (([(10, 4.0), (11, 7.0), (12, 5.5)], PASS), ([(10, 4.0), (11, 7.0), (12, 3.5)], WARN)):
            for c, bars in both("impulse", pts):
                m = c["direction"]
                g, _ = gd.score(c, bars, self.TOL, {"subwaves": {3: [(t, m * p) for t, p in good]}})
                self.assertEqual(g["third_of_third"]["status"], want)
        g, _ = gd.score(count_of("impulse", 1, pts), bars_through(pts), self.TOL)
        self.assertEqual(g["third_of_third"]["status"], INSUFFICIENT)
        g, _ = gd.score(count_of("impulse", 1, IMPULSE), bars_through(IMPULSE), self.TOL)
        self.assertNotIn("third_of_third", g)

    def test_zigzag(self):
        zz = [(0, 0.0), (5, -10.0), (9, -4.0), (18, -14.0)]
        for c, bars in both("zigzag", zz, b_form="zigzag"):
            g, _ = gd.score(c, bars, self.TOL)
            self.assertEqual(g["c_beyond_a"]["status"], PASS)
            self.assertEqual(g["slope_c_vs_a"]["status"], PASS)
            self.assertEqual(g["b_band"]["status"], PASS)
            self.assertEqual(g["fibonacci_fit"]["status"], PASS)
        for c, bars in both("zigzag", zz, b_form="contracting_triangle"):
            self.assertEqual(gd.score(c, bars, self.TOL)[0]["b_band"]["status"], WARN)
        for c, bars in both("zigzag", zz):
            self.assertEqual(gd.score(c, bars, self.TOL)[0]["b_band"]["status"], INSUFFICIENT)
        trunc = [(0, 0.0), (5, -10.0), (9, -4.0), (12, -9.0)]
        for c, bars in both("zigzag", trunc):
            g, _ = gd.score(c, bars, self.TOL)
            self.assertEqual(g["c_beyond_a"]["status"], WARN)
            self.assertTrue(g["c_beyond_a"]["truncated_C"])
        steep_c = [(0, 0.0), (5, -10.0), (9, -4.0), (11, -14.0)]
        for c, bars in both("zigzag", steep_c):
            self.assertEqual(gd.score(c, bars, self.TOL)[0]["slope_c_vs_a"]["status"], WARN)

    def test_flat(self):
        good = [(0, 0.0), (5, -10.0), (10, -0.5), (11, -11.0)]
        for c, bars in both("flat", good, subtype="regular"):
            g, _ = gd.score(c, bars, self.TOL)
            self.assertEqual(g["flat_b_min"]["status"], PASS)
            self.assertEqual(g["slope_c_vs_a"]["status"], PASS)
        low_b = [(0, 0.0), (5, -10.0), (10, -1.5), (20, -11.0)]
        for c, bars in both("flat", low_b, subtype="regular"):
            g, _ = gd.score(c, bars, self.TOL)
            self.assertEqual(g["flat_b_min"]["status"], WARN)
            self.assertEqual(g["slope_c_vs_a"]["status"], WARN)
            self.assertNotIn("FAIL", [v["status"] for v in g.values()])
        expanded = [(0, 0.0), (5, -10.0), (10, 2.36), (12, 2.36 - 16.18)]
        for c, bars in both("flat", expanded, subtype="expanded"):
            self.assertEqual(gd.score(c, bars, self.TOL)[0]["fibonacci_fit"]["status"], PASS)

    def test_triangle_and_double_zigzag_fit(self):
        tri = [(0, 0.0), (3, 10.0), (6, 4.0), (9, 9.0), (12, 9.0 - .618 * 6)]
        for c, bars in both("contracting_triangle", tri):
            self.assertEqual(gd.score(c, bars, self.TOL)[0]["fibonacci_fit"]["status"], PASS)
        dz = [(0, 1040.0), (5, 974.95), (8, 992.45), (14, 927.4)]
        for c, bars in both("double_zigzag", dz):
            self.assertEqual(gd.score(c, bars, self.TOL)[0]["fibonacci_fit"]["status"], PASS)
        for c, bars in both("double_zigzag", dz):
            m = c["direction"]
            g, _ = gd.score(c, bars, self.TOL, {"prev_wave4": (m * -930.0, m * -925.0)})
            self.assertEqual(g["depth_of_correction"]["status"], PASS)


if __name__ == "__main__":
    unittest.main()
