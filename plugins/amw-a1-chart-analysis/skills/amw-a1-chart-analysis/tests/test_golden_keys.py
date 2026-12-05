"""Prompt 10/11 answer keys K-G1, K-G2, K-G3, K-R1, K-C1 on the real book figures through the harness
(golden_board.run_case / golden_replay). Everything private (figure names, prices, levels) is read from the local
trade-data checkout: fixtures/amw_keys/K-GOLDEN.json and fixtures/ew_book_golden/. Without them (CI) every test skips.
Extraction keys are hard checks of the harness. Engine keys check the engine's reading as it is: a key the engine does
not reproduce is kept as an expected failure with its OPEN_QUESTIONS entry, never forced (no rule is added to make a
chart pass)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
sys.path.insert(0, os.path.dirname(__file__))

import golden_board as GB  # noqa: E402
import golden_cases as GC  # noqa: E402
import golden_extract as GX  # noqa: E402
import golden_replay as RP  # noqa: E402
from ew_engine import base_pattern  # noqa: E402
from ew_types import Policy  # noqa: E402
from private_keys import load  # noqa: E402

KEY = load("K-GOLDEN")
K = (KEY or {}).get("keys", {})
READY = bool(KEY and GC.golden_dir() and GX.ocr_available())
WHY = "private answer keys + golden images (AMW_TRADE_DATA / AMW_GOLDEN_DIR) and tesseract"
_CACHE = {}


def case(stem):
    if stem not in _CACHE:
        found = next(c for c in GC.load_cases() if c["stem"] == stem)
        _CACHE[stem] = GB.run_case(found, Policy())
    return _CACHE[stem]


def families(report, n=2):
    counts = [report.get("primary"), report.get("alternate")][:n]
    return [base_pattern(c["pattern"]) for c in counts if c]


def sequence(prefix, first, last):
    seq = next(s for s in GC.trade_sequences(GC.load_cases()) if s["case"].startswith(prefix))
    figs = [s["figure"] for s in seq["steps"]]
    return dict(seq, steps=seq["steps"][figs.index(first):figs.index(last) + 1])


@unittest.skipUnless(READY, WHY)
class KG1(unittest.TestCase):
    def setUp(self):
        self.k = K["K-G1"]
        self.res = case(self.k["stem"])

    def test_extraction_reads_the_printed_extremes(self):
        x = self.res["extraction"]
        self.assertEqual(x["status"], GX.OK, x["reasons"])
        f = self.res["score"]["unit_factor"] if self.res["score"] else 1.0
        self.assertAlmostEqual(max(b["high"] for b in x["bars"]) / f, self.k["start_high"], delta=self.k["read_tol"])
        self.assertAlmostEqual(min(b["low"] for b in x["bars"]) / f, self.k["y_low"], delta=self.k["read_tol"])

    def test_engine_double_zigzag_primary_or_alternate(self):
        self.assertIn(self.k["expected"]["pattern"], families(self.res["report"]))


@unittest.skipUnless(READY, WHY)
class KG2(unittest.TestCase):
    def setUp(self):
        self.k = K["K-G2"]
        self.res = case(self.k["stem"])

    def test_extraction_reads_wave3_top_and_triangle_range(self):
        x = self.res["extraction"]
        self.assertEqual(x["status"], GX.OK, x["reasons"])
        tol = self.k["read_tol"]
        self.assertAlmostEqual(max(b["high"] for b in x["bars"]), self.k["wave3_top"], delta=tol)
        tri = self.k["triangle"]
        lows = min(b["low"] for b in x["bars"])
        self.assertLessEqual(lows, tri["A"] + tol)              # the triangle's A low is on the chart

    @unittest.expectedFailure
    def test_engine_triangle_in_position_4_with_thrust(self):
        """Not reproduced (v0.21.0): the engine reads the extracted bars as double zigzag / double three, no triangle
        and no thrust (OPEN_QUESTIONS Q84); kept, never forced."""
        rep = self.res["report"]
        self.assertIn(self.k["expected"]["pattern"], families(rep))
        self.assertIsNotNone(rep.get("thrust"))


@unittest.skipUnless(READY, WHY)
class KG3(unittest.TestCase):
    def setUp(self):
        self.k = K["K-G3"]
        self.res = case(self.k["stem"])

    def test_semilog_calibration(self):
        x = self.res["extraction"]
        self.assertEqual(x["status"], GX.OK, x["reasons"])
        self.assertEqual(x["scale"], self.k["scale"])

    def test_c_low_read(self):
        x = self.res["extraction"]
        span = max(b["high"] for b in x["bars"]) - min(b["low"] for b in x["bars"])
        self.assertAlmostEqual(min(b["low"] for b in x["bars"]), self.k["C_low"], delta=self.k["read_tol_frac"] * span)

    @unittest.expectedFailure
    def test_engine_impulse_and_expanded_flat(self):
        """Partly reproduced (v0.21.0): the flat is the engine primary, the impulse is neither primary nor alternate
        (the alternate is a double three) (OPEN_QUESTIONS Q84); kept, never forced."""
        got = set(families(self.res["report"]))
        self.assertTrue(set(self.k["expected"]["patterns"]) <= got, got)


@unittest.skipUnless(READY, WHY)
class KR1(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.k = K["K-R1"]
        seq = sequence(cls.k["case_prefix"], cls.k["first"], cls.k["last"])
        cls.out = RP.replay_sequence(seq, Policy(), runner=lambda c: case(c["stem"]), check_reproduce=False)

    def test_replay_runs_every_step_on_its_own_figure(self):
        self.assertEqual([s["figure"] for s in self.out["steps"]][0], self.k["first"])
        self.assertEqual(self.out["steps"][-1]["figure"], self.k["last"])
        self.assertTrue(all(s["extraction"] in (GX.OK, GX.FAILED) for s in self.out["steps"]))

    @unittest.expectedFailure
    def test_engine_relabels_at_or_before_the_book(self):
        """Partly reproduced (v0.21.0): the engine primary is a zigzag at the book's relabel step, but no deciding
        level is printed there (the two counts are not within Policy.alternate_margin or no pending level separates
        them) (OPEN_QUESTIONS Q84); kept, never forced."""
        step = next(s for s in self.out["steps"] if s["figure"] == self.k["relabel_step_figure"])["step"]
        hits = [s for s in self.out["steps"] if s["step"] <= step and s["engine_family"] == self.k["expected"]["relabel_to"]]
        self.assertTrue(hits)
        self.assertTrue(any(s["deciding_level"] for s in hits))


@unittest.skipUnless(READY, WHY)
class KC1(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.k = K["K-C1"]
        seq = sequence(cls.k["case_prefix"], cls.k["first"], cls.k["last"])
        cls.out = RP.replay_sequence(seq, Policy(), runner=lambda c: case(c["stem"]), check_reproduce=False)

    @unittest.expectedFailure
    def test_both_counts_and_deciding_level_on_every_step(self):
        """Not reproduced (v0.21.0): extraction fails on 4 of the 11 figures and the later steps show no deciding level
        (OPEN_QUESTIONS Q84); kept, never forced."""
        steps = [s for s in self.out["steps"] if s["extraction"] == GX.OK]
        self.assertTrue(steps)
        self.assertTrue(all(s["deciding_level"] and s["deciding_feature"] for s in steps))


if __name__ == "__main__":
    unittest.main()
