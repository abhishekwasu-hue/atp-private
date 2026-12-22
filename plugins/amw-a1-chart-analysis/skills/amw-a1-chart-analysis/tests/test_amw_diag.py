"""AMW-DIAG (engine fix: the missing ending diagonal). Fix 1: diagonals in the composed forms and G-10 (a failed impulse
adds the diagonal and "1-2, i-ii, extended 3"); fix 2: an open-ended largest structure is read "complete" AND "last
wave still forming" (X3.2, both weighed, deciding levels); fix 3: G-2 (running flat never primary) at every position;
fix 4: one reading list (weights, invalidation, limits) in the engine report, the chart reading and the screenshot
bundle; fix 5: the owner's case and its mirror as a private answer key (trade-data fixtures/amw_keys/K-AMW-DIAG.json).

The neutral twin uses made-up round numbers of the same shape (tests/fixtures/nested_bars.py); the private key test
skips without AMW_TRADE_DATA."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
sys.path.insert(0, os.path.dirname(__file__))

import ew_topdown as TD  # noqa: E402
import private_keys  # noqa: E402
from ew_types import Policy  # noqa: E402
from fixtures import nested_bars as NB  # noqa: E402

KEY = private_keys.load("K-AMW-DIAG")

# made-up: a rise, a deep pullback, then a contracting overlapping five (3 < 1, 4 < 2, 4 inside 1) whose end is the
# visible extreme, followed by a smaller reaction and its own inner swings
TWIN = [1000, 1600, 1300, 1650, 1360, 1680, 1420, 1610, 1500, 1540]
TWIN_BUILD = {"kinds": ["C"] * 9, "depths": [1] * 7 + [0, 0], "unit": 2}
TWIN_EXPECT = {"diagonal": [1300, 1650, 1360, 1680, 1420], "limit": 1740, "double_three": [1000, 1600, 1300, 1680],
               "end": 1680, "reaction": 1420}


def build_rows(swings, build, mirror=None):
    sw = [2 * mirror - p for p in swings] if mirror is not None else list(swings)
    segs = [sw[0]] + [(sw[i + 1], build["kinds"][i], build["depths"][i]) for i in range(len(sw) - 1)]
    return NB.bars(NB.path(segs), unit=build["unit"])


def close(a, b, tol):
    return abs(float(a) - float(b)) <= tol


def find(rows, pattern, anchors, tol, *, complete):
    for r in rows:
        if r["pattern"] == pattern and r["complete"] is complete and len(r["anchors"]) == len(anchors) and \
                all(close(x, y, tol) for x, y in zip(r["anchors"], anchors)):
            return r
    return None


class CaseChecks:
    """The order's checks on one reading (td = ew_topdown.analyze); `m` mirrors the expected prices about it."""

    def check(self, td, expect, tol, m=None):
        mir = (lambda p: 2 * m - p) if m is not None else (lambda p: p)
        oe = td.get("open_end")
        self.assertIsNotNone(oe, "open-ended largest structure")
        self.assertTrue(close(oe["end"], mir(expect["end"]), tol))
        self.assertTrue(close(oe["reaction_extreme"], mir(expect["reaction"]), tol))
        lr = td["largest_reading"]
        self.assertIn(lr["status"], ("AMBIGUOUS", "PRIMARY"))
        self.assertEqual({lr["primary"]["branch"], lr["alternate"]["branch"]}, {"complete", "forming"})
        self.assertGreater(lr["primary"]["weight"], 0)
        self.assertGreater(lr["alternate"]["weight"], 0)
        by = {lv["selects_branch"]: lv for lv in lr["levels"][:2]}
        self.assertTrue(close(by["forming"]["price"], mir(expect["end"]), tol))
        self.assertTrue(close(by["complete"]["price"], mir(expect["reaction"]), tol))
        if lr["status"] == "AMBIGUOUS":
            self.assertIn(lr["deciding_level"]["price"], [lv["price"] for lv in lr["levels"][:2]])
        rl = td["reading_list"]
        diag = find(rl, "ending", [mir(p) for p in expect["diagonal"]], tol, complete=False)
        self.assertIsNotNone(diag, "the forming ending diagonal is generated and listed")
        self.assertGreater(diag["weight"], 0)
        self.assertTrue(any(close(x["price"], mir(expect["limit"]), tol) for x in diag["limits"]),
                        "the contracting diagonal's wave-5 limit")
        dt = find(rl, "double_three", [mir(p) for p in expect["double_three"]], tol, complete=True)
        self.assertIsNotNone(dt, "the double three stays a weighed reading")
        self.assertGreater(dt["weight"], 0)


class NeutralTwin(CaseChecks, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.up = TD.analyze(build_rows(TWIN, TWIN_BUILD), Policy())
        cls.down = TD.analyze(build_rows(TWIN, TWIN_BUILD, mirror=1300), Policy())

    def test_diagonal_both_branches_and_levels(self):
        self.check(self.up, TWIN_EXPECT, 1.0)

    def test_mirror(self):
        self.check(self.down, TWIN_EXPECT, 1.0, m=1300)

    def test_drawn_largest_alternate_is_the_other_family(self):
        import ew_chart_reading as CR
        for m in (None, 1300):
            cr = CR.readings({"1h": build_rows(TWIN, TWIN_BUILD, mirror=m)}, {})["1h"]
            self.assertEqual(cr["wave"]["pattern"], "ending")
            # ENG-COUNT R2 (owner 22 Dec): the 1000-1600-1300-1650 diagonal put wave 3 on 1650 while 1680 came before
            # wave 4 - off its leg's extreme, so it is no longer drawn; the orthodox diagonal (3 on 1680) is, and the
            # largest structure (with its other-family alternate) is not the drawn count here
            self.assertIn("contracting: kept", cr["count_note"])
            self.assertIsNotNone(cr["alternate"])
            self.assertIn("complete_or_forming", cr["reasons"])
            self.assertIsNotNone(cr["deciding_level"])

    def test_no_internal_rows_in_the_list(self):
        for r in self.up["reading_list"]:
            self.assertEqual(set(r), {"role", "pattern", "weight", "complete", "anchors", "invalidation", "status",
                                      "running_flat", "g10", "limits"})


@unittest.skipUnless(KEY, private_keys.REASON)
class PrivateKey(CaseChecks, unittest.TestCase):
    def test_case_and_mirror(self):
        inp, exp = KEY["inputs"], KEY["expected"]
        own = exp["owner_reading"]
        expect = {"diagonal": own["anchors"], "limit": own["wave5_limit"], "end": own["anchors"][3],
                  "reaction": own["anchors"][4], "double_three": None}
        for m in (None, inp["mirror_about"]):
            td = TD.analyze(build_rows(inp["swings"], inp["build"], mirror=m), Policy())
            tol = exp["price_tol_share"] * float(inp["swings"][0])
            lg = next(r for r in td["reading_list"] if r["role"] == "largest complete")
            dt = [r for r in td["reading_list"] if r["pattern"] == "double_three" and r["complete"]
                  and len(r["anchors"]) == 4 and close(r["anchors"][0], lg["anchors"][0], tol)
                  and close(r["anchors"][-1], lg["anchors"][-1], tol)]
            self.assertTrue(dt, "the double three over the largest span is listed")
            self.check(td, dict(expect, double_three=dt[0]["anchors"] if m is None else
                                [2 * m - p for p in dt[0]["anchors"]]), tol, m=m)


def leg(n, pattern, prices, composition=None, forming=False):
    return {"leg": n, "pattern": pattern, "anchors": [(i, p) for i, p in enumerate(prices)],
            "composition": composition or [], "forming": forming}


class G2EveryPosition(unittest.TestCase):
    RUNNING_UP = [100, 120, 95, 115]                 # A up, B below A's start, C short of A's end

    def test_running_flat_at_inner_positions(self):
        c = {"pattern": "double_three", "complete": True, "anchors": [(0, 100), (1, 130), (2, 110), (3, 150)],
             "composition": [leg(1, "zigzag", [100, 120, 110, 130]), leg(2, "flat", [130, 105, 135, 110]),
                             leg(3, "zigzag", [110, 140, 125, 150])]}
        self.assertEqual(TD.running_flats(c), ["leg2"])
        self.assertTrue(TD.never_primary(c))
        g = TD.g2_guides(c)
        self.assertEqual(len(g), 1)
        self.assertTrue(next(iter(g.values()))["never_primary"])

    def test_nested_position_reports_the_outer_leg(self):
        inner = leg(4, "flat", [150, 140, 155, 145])  # down A, B beyond A's start, C short of A's end
        c = {"pattern": "impulse", "complete": True, "anchors": [(i, 0) for i in range(6)],
             "composition": [leg(3, "impulse", [0, 1, 2, 3, 4, 5], composition=[inner])]}
        self.assertEqual(TD.running_flats(c), ["leg3"])

    def test_own_shape_only_when_done(self):
        own = {"pattern": "flat", "complete": True, "anchors": [(i, p) for i, p in enumerate(self.RUNNING_UP)]}
        self.assertEqual(TD.running_flats(own), ["self"])
        self.assertEqual(TD.running_flats(dict(own, complete=False)), [])   # C forming: reads as expanded (A4)

    def test_order_never_puts_a_running_flat_first(self):
        rf = {"pattern": "flat", "complete": True, "weight": 70, "status": "PASS",
              "anchors": [(i, p) for i, p in enumerate(self.RUNNING_UP)]}
        zz = {"pattern": "zigzag", "complete": True, "weight": 30, "status": "PASS",
              "anchors": [(0, 100), (1, 120), (2, 110), (3, 130)]}
        self.assertIs(TD._order([rf, zz])[0], zz)


class G10Trigger(unittest.TestCase):
    def test_wave_4_in_wave_1_territory(self):
        self.assertTrue(TD._r_i3_fails({"anchors": [(i, p) for i, p in enumerate([0, 10, 5, 14, 8])]}))
        self.assertFalse(TD._r_i3_fails({"anchors": [(i, p) for i, p in enumerate([0, 10, 5, 20, 12])]}))

    def test_wave_3_shortest(self):
        self.assertTrue(TD._r_i3_fails({"anchors": [(i, p) for i, p in enumerate([0, 10, 6, 14, 11, 22])]}))


class OpenEnd(unittest.TestCase):
    def rows(self, prices):
        from types import SimpleNamespace
        return [SimpleNamespace(t=i, high=p, low=p) for i, p in enumerate(prices)]

    def test_smaller_reaction_after_the_extreme(self):
        lg = {"anchors": [(0, 100), (2, 150), (4, 120), (6, 170)]}
        oe = TD._open_end(lg, self.rows([100, 120, 150, 140, 120, 150, 170, 160, 150]))
        self.assertEqual((oe["end"], oe["reaction_extreme"], oe["direction"]), (170, 150, 1))

    def test_not_open(self):
        lg = {"anchors": [(0, 100), (2, 150), (4, 120), (6, 170)]}
        self.assertIsNone(TD._open_end(lg, self.rows([100, 120, 150, 140, 120, 150, 170, 140, 110])))  # larger
        self.assertIsNone(TD._open_end(lg, self.rows([100, 120, 150, 140, 120, 150, 170, 160, 175])))  # beyond
        self.assertIsNone(TD._open_end(lg, self.rows([100, 120, 150, 140, 120, 150, 170])))            # nothing after


class SharedList(unittest.TestCase):
    def test_screenshot_bundle_carries_the_same_rows(self):
        from screenshot_bundle import engine_context

        def shot(pattern, prices, cid):
            return {"count_id": cid, "pattern": pattern, "anchors": list(zip((10, 20, 30, 40), prices)),
                    "status": "PENDING", "rules": {}, "guidelines": {}, "invalidation": None,
                    "invalidation_price": prices[0] if pattern == "zigzag" else None}
        ctx = engine_context([shot("zigzag", [150., 130., 140., 125.], "P-zigzag"),
                              shot("flat", [150., 130., 149., 128.], "ALT-flat")])
        rl = ctx["reading_list"]
        self.assertEqual(len(rl), 2)
        self.assertEqual(sorted(r["role"] for r in rl), ["alternate", "primary"])
        self.assertEqual(set(rl[0]), {"role", "pattern", "weight", "complete", "anchors", "invalidation", "status",
                                      "running_flat", "g10", "limits"})
        self.assertEqual(rl[0]["pattern"], ctx["primary"]["pattern"])

if __name__ == "__main__":
    unittest.main()
