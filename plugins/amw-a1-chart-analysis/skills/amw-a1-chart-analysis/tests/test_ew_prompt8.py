"""Prompt 8 (Part CH, the book's channel / trendline engine): answer keys K-L1 .. K-L8. x = bar index, no dates."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import ew_lines as L  # noqa: E402
from ew_types import Policy  # noqa: E402

P = Policy()
STEEP = Policy(steep_wave3_ratio=1.0)
IMPULSE = [(0, 100), (10, 120), (15, 110), (30, 150), (40, 140)]


def bars(n, close=lambda i: 100.0, high=None, low=None):
    out = []
    for i in range(n):
        c = float(close(i))
        out.append({"t": i, "open": c, "close": c, "high": float(high(i)) if high else c + .5,
                    "low": float(low(i)) if low else c - .5})
    return out


def by_name(rep):
    return {ln["name"]: ln for ln in rep["lines"]}


def events(rep, name):
    return [e for e in rep["events"] if e["event"] == name]


class KL1(unittest.TestCase):
    def test_impulse_channel(self):
        rep = L.book_lines("impulse", 1, IMPULSE, bars(51), P)
        ln = by_name(rep)
        self.assertEqual(ln["2-4"]["value_last"], 152.0)
        self.assertEqual(ln["P3 parallel"]["value_last"], 174.0)
        self.assertEqual(ln["2-4"]["style"], "solid")
        self.assertEqual(ln["P3 parallel"]["style"], "dashed")
        self.assertEqual(rep["targets"][0]["price"], 174.0)                          # wave-5 target at bar 50
        steep = L.book_lines("impulse", 1, IMPULSE, bars(51), STEEP)                 # wave 3 flagged very steep
        self.assertEqual(by_name(steep)["P1 parallel"]["value_last"], 168.0)


def _kl2_bars(n=60, after=None):
    def close(i):
        if i < 50:
            return 120.0
        if i == 50:
            return 178.0
        if i < 55:
            return 175.0 - i % 50                                                    # above the base line
        if i == 55:
            return 157.0                                                             # base 158.0 at bar 55
        return after(i) if after else 150.0
    return bars(n, close, high=lambda i: 180.0 if i == 50 else close(i) + .5)


class KL2(unittest.TestCase):
    def test_throw_over_and_base_line_break(self):
        rep = L.book_lines("impulse", 1, IMPULSE + [(50, 180)], _kl2_bars(), P)
        over = events(rep, "throw-over")
        self.assertEqual((over[0]["bar"], over[0]["size"]), (50, 6.0))              # 180 > 174
        brk = events(rep, "base-line break")
        self.assertEqual((brk[0]["bar"], brk[0]["price"]), (55, 157.0))
        self.assertEqual(rep["targets"], [])                                         # wave 5 done: no target

    def test_redraw_through_p3_when_wave5_is_well_beyond_the_p1_parallel(self):
        rep = L.book_lines("impulse", 1, IMPULSE + [(50, 180)], _kl2_bars(), STEEP)
        self.assertTrue(events(rep, "parallel redrawn through P3"))                  # 180 - 168 = 12 > .25 x 16
        self.assertIn("P3 parallel", by_name(rep))


class KL3(unittest.TestCase):
    def test_zigzag_channel(self):
        zz = [(0, 200), (10, 170), (16, 185)]
        close = lambda i: 171.0 if i == 32 else 160.0
        rep = L.book_lines("zigzag", -1, zz, bars(31, close), P)
        self.assertEqual(by_name(rep)["end-A parallel"]["value_last"], 151.25)       # C target at bar 30
        self.assertEqual(rep["targets"][0]["price"], 151.25)
        rep = L.book_lines("zigzag", -1, zz, bars(40, close), P)
        brk = events(rep, "opposite-line break")
        self.assertEqual(brk[0]["bar"], 32)                                          # base 170.0 at bar 32


class KL4(unittest.TestCase):
    def test_no_book_channel_for_flats_and_combinations(self):
        for form in ("flat", "double_three", "triple_three", "double_zigzag"):
            rep = L.book_lines(form, -1, [(0, 200), (10, 170), (16, 205), (30, 150)], bars(40), P)
            self.assertEqual((rep["lines"], rep["targets"], rep["note"]), ([], [], L.NO_LINE_NOTE))
            self.assertIn("channel नाही", L.marathi_table(rep)[0])


class KL5(unittest.TestCase):
    DIAG = [(0, 100), (10, 130), (15, 115), (25, 140), (30, 130), (38, 150)]

    def test_contracting_diagonal(self):
        close = lambda i: 139.0 if i == 40 else 145.0
        rep = L.book_lines("ending", 1, self.DIAG, bars(45, close), P)
        self.assertEqual(rep["checks"]["contracting"], "PASS")
        self.assertEqual(events(rep, "throw-over")[0]["size"], 1.33)                # 150 vs the 1-3 line 148.67
        self.assertEqual(events(rep, "S3 trigger")[0]["bar"], 40)                    # 2-4 line 140.0 at bar 40

    def test_diverging_lines_fail_the_contracting_check(self):
        diverging = [(0, 100), (10, 130), (12, 115), (25, 140), (40, 130), (48, 150)]   # same lengths, other bars
        rep = L.book_lines("ending", 1, diverging, bars(50), P)
        self.assertFalse(rep["checks"]["lines_converge"])
        self.assertTrue(rep["checks"]["lengths_contract"])
        self.assertEqual(rep["checks"]["contracting"], "FAIL")


class KL6(unittest.TestCase):
    def test_barrier_triangle_and_s11(self):
        tri = [(0, 200), (5, 170), (10, 190), (15, 175), (20, 190), (25, 180)]
        close = lambda i: 191.0 if i == 28 else 183.0
        rep = L.book_lines("triangle", -1, tri, bars(30, close), P)
        self.assertEqual(rep["checks"]["type"], "barrier")
        self.assertEqual(events(rep, "B-D break")[0]["bar"], 28)
        self.assertIn(rep["checks"]["e_vs_ac"], ("at", "short", "beyond"))


class KL7(unittest.TestCase):
    def test_role_reversal_touch(self):
        def after(i):
            return 150.0 if i < 60 else 160.0
        b = _kl2_bars(70, after)
        b[62]["high"] = 166.5                                                        # base 166.4 at bar 62
        rep = L.book_lines("impulse", 1, IMPULSE + [(50, 180)], b, P)
        touch = events(rep, "resistance touch")
        self.assertEqual(touch[0]["bar"], 62)
        self.assertEqual(touch[0]["line"], "2-4")


class KL8(unittest.TestCase):
    def test_relabel_rebuilds_the_lines_and_replay_is_unchanged(self):
        early = bars(51)
        imp = L.book_lines("impulse", 1, IMPULSE, early, P)
        zz = L.book_lines("zigzag", 1, [(30, 150), (40, 140), (45, 148)], bars(60), P)
        change = L.relabel_change(imp, zz)
        self.assertEqual((change["removed"], change["built"]), (["2-4", "P3 parallel"], ["A-B base", "end-A parallel"]))
        self.assertEqual(L.book_lines("impulse", 1, IMPULSE, bars(60)[:51], P)["lines"][0]["value_last"],
                         imp["lines"][0]["value_last"])                              # replay at the earlier cutoff

    def test_engine_carries_lines_and_the_log(self):
        from fixtures.ka_bars import bars as ka_bars
        from ew_engine import run
        out = run(ka_bars(), {"full_engine": False})
        self.assertIn("lines", out)
        self.assertIsInstance(out["lines_log"], list)
        for e in out["lines_log"]:
            self.assertIn("removed", e)
            self.assertIn("built", e)


class CompletionGuides(unittest.TestCase):
    def test_zigzag_base_break_is_completion_evidence(self):
        from ew_guides import zigzag_channel_break
        zz_p, zz_x = [200, 170, 185, 160], [0, 10, 16, 25]
        close = lambda i: 171.0 if i == 32 else 160.0                                # base 170.0 at bar 32
        g = zigzag_channel_break(zz_p, zz_x, -1, bars(40, close), P)
        self.assertEqual((g["status"], g["bar"]), ("PASS", 32))
        self.assertEqual(zigzag_channel_break(zz_p, zz_x, -1, bars(31, close), P)["status"], "NOT_YET")

    def test_impulse_base_break_raises_the_correction_after_it(self):
        from ew_counts import _prior_fourth
        anchors = [(t, p) for t, p in IMPULSE + [(50, 180)]]
        motive = {"status": "PASS", "pattern": "impulse", "anchors": anchors,
                  "guides": {"channel_break": {"status": "PASS", "bar": 55}}}
        corr = {"status": "PASS", "pattern": "zigzag", "direction": -1, "guides": {},
                "anchors": [(50, 180), (55, 157), (58, 166), (65, 150)]}
        _prior_fourth([motive, corr], _kl2_bars(70), P)
        self.assertEqual(corr["guides"]["prior_channel_break"]["status"], "PASS")

    def test_projection_beyond_the_last_pivot_is_lighter(self):
        from ew_engine import channels
        rep = L.book_lines("impulse", 1, IMPULSE, bars(51), P)
        segs = channels(None, bars(51), P, rep)
        base = [c for c in segs if c["name"] == "2-4"][0]
        self.assertEqual([t for t, _ in base["points"]], [15, 40, 50])                # P2 -> P4 observed, P4 -> last lighter
        self.assertEqual(base["light_from"], 1)


class Clusters(unittest.TestCase):
    def test_channel_target_is_a_cluster_level(self):
        rep = L.book_lines("impulse", 1, IMPULSE, bars(51), P)
        lv = L.channel_levels(rep, "impulse")
        self.assertEqual((lv[0]["price"], lv[0]["source"]), (174.0, "channel"))


if __name__ == "__main__":
    unittest.main()
