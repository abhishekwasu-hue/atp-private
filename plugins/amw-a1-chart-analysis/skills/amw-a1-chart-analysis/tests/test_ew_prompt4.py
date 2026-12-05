"""Prompt 4 answer keys: corrective-wave reading (Part A), automatic self-correction (Part B), layout (Part C).
Prices are pivot inputs; no dates, no clock logic (bar numbers only)."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent / "fixtures"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from ka_bars import NEUTRAL_PIVOTS, bars as ka_bars
from private_keys import REASON, load
import ew_engine
from ew_compose import CORR, Composer
from ew_rules import evaluate
from ew_track import ACTIVE, COMPLETED, INVALIDATED, STALE, post_anchor_state, track
from ew_types import FAIL, HIGH, LOW, Pivot, Policy

KA_KEY, KE_KEY = load("K-A"), load("K-E")
PRICES = lambda c: [round(a[1], 2) for a in c["anchors"]]          # noqa: E731


def swings(prices):
    """Alternating pivots on bar numbers 0, 10, 20 ... (known at their own bar)."""
    up = prices[1] > prices[0]
    out = []
    for i, p in enumerate(prices):
        high = (i % 2 == 1) == up
        out.append(Pivot(idx=i, t=i * 10, known=i * 10, price=float(p), kind=HIGH if high else LOW, degree="middle"))
    return out


def mirror(prices, sign):
    return list(prices) if sign == 1 else [300.0 - p for p in prices]


def _shape_expected(piv):
    """Expected values of the expanded-flat shape, by formula from its pivots (start, A, B-a, B-b, B-c, C)."""
    _, a0, a1, ba, bb, bc, c = piv
    la = abs(a0 - a1)
    return {"primary_anchors": [a0, a1, bc, c], "b_zigzag_anchors": [a1, ba, bb, bc], "invalidation": bc,
            "confirmation": a1, "levels": {"C = A": round(bc - la), "C = 1.618 x A": round(bc - 1.618 * la),
                                           "C = 0.618 x A beyond A end": round(a1 - .618 * la)},
            "stale_window": [a0, a1, ba, bb], "stale_level": ba, "rejected_anchors": [a1, ba, bb, bc, c],
            "panel_words": [f"invalidation {bc:,.0f}", f"close beyond {a1:,.0f}"]}


class _KAShape:
    """Checks of the expanded flat with a composed zigzag B and a gapped C. KA runs them on the private K-A key,
    KAShapeNeutral on made-up pivots (CI coverage of the same rules)."""
    pivots = extra_after = exp = None

    @classmethod
    def setUpClass(cls):
        cls.rows = ka_bars(cls.pivots, cls.extra_after)
        cls.eng = ew_engine.run(cls.rows, {})

    def test_primary_is_the_expanded_flat_with_a_composed_zigzag_b(self):
        p = self.eng["primary"]
        self.assertEqual((p["pattern"], PRICES(p)), ("flat", self.exp["primary_anchors"]))
        self.assertEqual(p["forming_reading"], "expanded_flat")
        self.assertFalse(p["complete"])                                  # C forming
        leg_b = next(c for c in p["composition"] if c["leg"] == 2)
        self.assertEqual((leg_b["pattern"], [a[1] for a in leg_b["anchors"]]), ("zigzag", self.exp["b_zigzag_anchors"]))
        self.assertEqual([lab for _, _, lab in leg_b["labels"]], ["a", "b"])
        self.assertEqual(self.eng["count_state"]["state"], ACTIVE)

    def test_invalidation_confirmation_and_c_levels(self):
        p = self.eng["primary"]
        self.assertEqual(p["invalidation"]["price"], self.exp["invalidation"])
        self.assertEqual(p["confirmation"]["price"], self.exp["confirmation"])
        levels = {lv["name"]: round(lv["price"]) for lv in self.eng["levels"] if not lv.get("alternate")}
        for name, price in self.exp["levels"].items():
            self.assertEqual(levels.get(name), price)

    def test_the_consecutive_window_is_stale_and_a_relabel_is_logged(self):
        window, level = self.exp["stale_window"], self.exp["stale_level"]
        old = next(c for c in self.eng["ranked"] if c["pattern"] == "zigzag" and PRICES(c) == window)
        self.assertEqual(old["count_state"]["state"], STALE)
        self.assertEqual(old["count_state"]["trigger"]["level"], level)
        event = self.eng["relabels"][0]
        self.assertEqual(event["old"]["anchors"], window)
        self.assertEqual((event["trigger"]["kind"], event["trigger"]["level"]), (STALE, level))
        self.assertGreater(event["trigger"]["price"], level)
        self.assertIsInstance(event["trigger"]["bar_index"], int)
        self.assertEqual(self.eng["relabels"][-1]["new"]["anchors"], self.exp["primary_anchors"])

    def test_rejected_bull_impulse_and_leading_diagonal(self):
        key = tuple(self.exp["rejected_anchors"])
        impulse = evaluate("impulse", list(key))
        self.assertEqual(impulse["rules"]["wave_4_territory"], FAIL)
        lead = evaluate("leading", list(key))
        self.assertEqual(lead["rules"]["diagonal_lengths"], FAIL)
        rejected = {(r["pattern"], tuple(r["anchors"])): r["failed"] for r in self.eng["rejected_counts"]}
        self.assertIn("wave_4_territory", rejected[("impulse", key)])
        self.assertIn("diagonal_lengths", rejected[("leading", key)])

    def test_gap_at_the_start_of_c_is_tagged(self):
        gap = self.eng["primary"]["guides"]["c_gap"]
        self.assertTrue(gap["c_started_on_gap"])
        self.assertEqual(gap["gaps"][0]["tag"], "BREAKAWAY")

    def test_old_count_setups_retired_and_panel_lines(self):
        from ew_overlay import status_lines
        for s in self.eng["retired_setups"]:
            self.assertEqual(s["state"], "INVALIDATED")
        text = "\n".join(status_lines(self.eng, {"status": "WAIT", "pending": ["zone visit"]}))
        for word in ["PRIMARY: expanded flat? (C forming)", *self.exp["panel_words"], "rejected: leading",
                     "diagonal_lengths", "STALE:", "RELABEL:", "STATUS: WAIT", "RSI divergence"]:
            self.assertIn(word, text)


@unittest.skipUnless(KA_KEY, REASON)
class KA(_KAShape, unittest.TestCase):
    """K-A answer key (prompt 4): pivots and expected values from the private key file."""
    if KA_KEY:
        pivots, extra_after, exp = KA_KEY["inputs"]["pivots"], KA_KEY["inputs"]["extra_after"], KA_KEY["expected"]


class KAShapeNeutral(_KAShape, unittest.TestCase):
    """The same rules on made-up pivots (no key values): expected values by formula from the pivots."""
    exp = _shape_expected(NEUTRAL_PIVOTS)


class KB(unittest.TestCase):
    """K-B: one form per position, both directions (synthetic pivots)."""

    def read(self, prices, position, only, depth=1, sign=1):
        sw = swings(mirror(prices, sign))
        return Composer(sw, Policy()).reading(0, len(sw) - 1, CORR, position, depth, only=only)

    def test_wave_2_expanded_flat(self):
        for sign in (1, -1):
            r = self.read([100, 90, 102, 85], "2", "flat", sign=sign)
            self.assertIsNotNone(r)
            self.assertIsNone(self.read([100, 90, 102, 85], "2", "zigzag", sign=sign))   # B beyond A's start

    def test_wave_2_double_zigzag(self):
        for sign in (1, -1):
            r = self.read([100, 94, 97, 90, 95, 89, 92, 84], "2", "double_zigzag", depth=2, sign=sign)
            self.assertIsNotNone(r)
            self.assertTrue(all(c["family"] == CORR for c in r["composition"]))
            # W of a double zigzag is a zigzag only (a flat W is not allowed there)
            self.assertIsNotNone(self.read([100, 94, 97, 90], "W_ZZ", "zigzag", sign=sign))
            self.assertIsNone(self.read([100, 94, 97, 90], "W_ZZ", "flat", sign=sign))

    def test_wave_2_triangle_rejected(self):
        tri = [120, 112, 118, 113, 116.5, 114]
        for sign in (1, -1):
            self.assertIsNone(self.read(tri, "2", "triangle", sign=sign))
            self.assertIsNotNone(self.read(tri, "4", "triangle", sign=sign))           # wave 4 = contracting triangle
        self.assertEqual(evaluate("triangle", tri, position="2")["rules"]["wave_position"], FAIL)
        self.assertEqual(evaluate("triangle", tri, position="4")["subtype"], "contracting_triangle")

    def test_wave_4_double_three(self):
        for sign in (1, -1):
            r = self.read([120, 114, 119.5, 113, 117, 112, 115, 110], "4", "double_three", depth=2, sign=sign)
            self.assertIsNotNone(r)

    def test_b_triangle_inside_zigzag_but_not_inside_flat(self):
        b = [80, 90, 84, 89, 85.5, 88]
        for sign in (1, -1):
            self.assertIsNotNone(self.read(b, "ZZ_B", "triangle", sign=sign))
            self.assertIsNone(self.read(b, "FLAT_B", "triangle", sign=sign))
        self.assertEqual(evaluate("triangle", b, position="FLAT_B")["rules"]["wave_position"], FAIL)

    def test_x_triangle_inside_double_three_rejected(self):
        b = [80, 90, 84, 89, 85.5, 88]
        for sign in (1, -1):
            self.assertIsNone(self.read(b, "X_DT", "triangle", sign=sign))
        flat, tri, zz = {"pattern": "flat", "status": "PASS"}, {"pattern": "contracting_triangle", "status": "PASS"}, \
            {"pattern": "zigzag", "status": "PASS"}
        out = evaluate("double_three", [0, -10, -6, -12], children=[flat, tri, zz])
        self.assertEqual(out["rules"]["X_never_triangle"], FAIL)


class KC(unittest.TestCase):
    """K-C: relabel on a crossed level; hysteresis around the relabel margin."""

    def test_complete_zigzag_then_price_beyond_b_is_stale(self):
        rows = [{"t": i, "open": 0, "high": c + .5, "low": c - .5, "close": c} for i, c in
                enumerate([100, 95, 90, 94, 97, 93, 88, 92, 99])]
        zz = {"pattern": "zigzag", "direction": -1, "complete": True,
              "anchors": [(0, 100, 0), (2, 90, 2), (4, 97, 4), (6, 88, 6)]}
        self.assertEqual(post_anchor_state(zz, rows[:8], Policy())["state"], COMPLETED)
        st = post_anchor_state(zz, rows, Policy())
        self.assertEqual((st["state"], st["trigger"]["level"], st["trigger"]["bar_index"]), (STALE, 97, 8))
        forming = dict(zz, complete=False, invalidation={"price": 97, "scope": "WAVE_RULE"})
        self.assertEqual(post_anchor_state(forming, rows, Policy())["state"], INVALIDATED)

    def _fake(self, scores):
        """A build whose two live counts trade places by the given (held, challenger) scores per evaluation."""
        calls = {"n": 0}

        def build_fn(part, policy, cutoff=None, last_price=None):
            k = calls["n"]
            calls["n"] += 1
            a, b = scores[min(k, len(scores) - 1)]
            base = {"direction": 1, "complete": False, "rules": {}, "status": "PENDING", "live_limits": [],
                    "invalidation": None}
            first = dict(base, pattern="zigzag", anchors=[(0, 90.0, 0), (1, 110.0, 1)], score=a)
            second = dict(base, pattern="flat", anchors=[(0, 90.0, 0), (1, 111.0, 1)], score=b)
            ranked = sorted([first, second], key=lambda c: -c["score"])
            return {"ranked": ranked, "demoted": [], "rejected": 0, "last_pivot_t": 1}
        return build_fn

    def rows(self):
        wave = [100, 102, 104, 102]                                # a pivot every two bars: many evaluations
        return [{"t": i, "open": wave[i % 4], "high": wave[i % 4] + .5, "low": wave[i % 4] - .5, "close": wave[i % 4]}
                for i in range(60)]

    def test_alternating_small_swings_around_the_margin_never_flip_flop(self):
        m = Policy().relabel_margin
        scores = [(1.0, 0.5)] + [(1.0, 1.0 + m + .01) if k % 2 else (1.0, 1.0 - .01) for k in range(1, 30)]
        out = track(self.rows(), Policy(), build_fn=self._fake(scores))
        self.assertEqual(out["relabels"], [])
        self.assertEqual(out["primary"]["pattern"], "zigzag")

    def test_a_lead_beyond_the_margin_on_consecutive_evaluations_relabels(self):
        m = Policy().relabel_margin
        scores = [(1.0, 0.5)] + [(1.0, 1.0 + m + .01)] * 29
        out = track(self.rows(), Policy(), build_fn=self._fake(scores))
        self.assertEqual(len(out["relabels"]), 1)
        self.assertEqual(out["relabels"][0]["trigger"]["kind"], "OUTRANKED")
        self.assertEqual(out["primary"]["pattern"], "flat")


class KD(unittest.TestCase):
    """K-D: decisions at an earlier cutoff are unchanged after more bars are appended."""

    def test_replay(self):
        rows = ka_bars()
        for k in (22, 30, len(rows) - 2):
            cutoff = rows[k - 1]["t"]
            earlier = ew_engine.run(rows[:k], {})
            replay = ew_engine.run(rows, {}, cutoff=cutoff)
            pick = lambda e: e["primary"] and PRICES(e["primary"])          # noqa: E731
            self.assertEqual(pick(earlier), pick(replay))
            self.assertEqual([e["old"] for e in earlier["relabels"]], [e["old"] for e in replay["relabels"]])
            self.assertEqual(earlier["count_state"], replay["count_state"])


class Coverage(unittest.TestCase):
    def test_range_extremes_are_pivots_and_screenshot_integrity(self):
        from types import SimpleNamespace
        from ew_pivots import multi_degree
        from auto_chart import screenshot_integrity
        rows = [SimpleNamespace(t=i, open=c, high=c + .2, low=c - .2, close=c)
                for i, c in enumerate([10, 11, 12, 11, 10, 11, 12, 13, 14, 15])]          # newest bar = the high
        middle = multi_degree(rows, Policy())["middle"]
        self.assertEqual((middle[-1].price, middle[-1].kind), (15.2, HIGH))
        self.assertIn(9.8, [p.price for p in middle if p.kind == LOW])
        dig = {"candles": [{"low": 100.0, "high": 104.0}], "price_resolution": .5}
        self.assertEqual(screenshot_integrity({"last_price_label": 103}, dig)["status"], "OK")
        self.assertEqual(screenshot_integrity({"last_price_label": 110}, dig)["status"], "LATEST_BARS_OFF_SCREEN")
        self.assertEqual(screenshot_integrity({"scroll_to_latest_visible": True}, dig)["status"],
                         "LATEST_BARS_OFF_SCREEN")


if __name__ == "__main__":
    unittest.main()


class PartE(unittest.TestCase):
    """Part E: screenshot mode runs the full engine on extracted candles (E1-E4). Parity: a clean K-A screenshot with a
    dashed price line and a label box gives the same primary count as OHLC mode, within the pixel resolution."""

    @classmethod
    def setUpClass(cls):
        import tempfile
        from types import SimpleNamespace
        from PIL import Image, ImageDraw
        from ohlc_pipeline import candle_chart
        cls.tmp = Path(tempfile.mkdtemp())
        rows = ka_bars()
        src = cls.tmp / "ka_screen.png"
        cls.spec = candle_chart([SimpleNamespace(**r) for r in rows], src, "K-A screenshot")
        with Image.open(src) as im:
            im = im.convert("RGB")
            d = ImageDraw.Draw(im)
            x0, y0, x1, y1 = cls.spec["plot"]
            y = (y0 + y1) // 2
            for x in range(x0, x1, 14):                                    # a dashed "live price" line, bull colour
                d.rectangle((x, y, x + 7, y + 4), fill=(45, 212, 160))
            d.rectangle((x0 + 330, y0 + 4, x0 + 520, y0 + 26), outline=(251, 113, 133), width=2)   # a red label box
            d.text((x0 + 338, y0 + 8), "Invalidation", fill=(251, 113, 133))
            im.save(src)
        cls.src = src
        cls.ohlc = ew_engine.run(rows, {})

    def test_refine_axis_finds_the_tick_text(self):
        from digitize import refine_axis
        x0, y0, x1, y1 = self.spec["plot"]
        ticks = refine_axis(self.src, [x1 + 8, y0 - 10, x1 + 100, y1 + 10],
                            [(p, y + 4) for p, y in self.spec["price_axis"]])
        for (p, y), (q, z) in zip(sorted(self.spec["price_axis"]), ticks):
            self.assertEqual(p, q)
            self.assertLessEqual(abs(y - z), 4)

    def test_full_engine_on_the_screenshot_matches_ohlc_mode(self):
        from auto_chart import run
        out = self.tmp / "out"
        cfg = {"source": str(self.src), "instrument": "K-A", "timeframe": "30m", "plot": self.spec["plot"],
               "price_axis": sorted(self.spec["price_axis"]), "last_candle_closed": True,
               "debug_layers": True}                                    # prompt 12 X4.0: the old layer PNGs
        report = run(cfg, out)
        tol = 3 * report["price_resolution"]
        got = report["engine_primary"]
        want = [a[1] for a in self.ohlc["primary"]["anchors"]]
        self.assertEqual(got["pattern"], self.ohlc["primary"]["pattern"])
        self.assertEqual(len(got["anchors"]), len(want))
        for a, b in zip(got["anchors"], want):
            self.assertLessEqual(abs(a - b), tol)
        self.assertEqual([c["pattern"] for c in got["composition"]], ["zigzag"])
        self.assertEqual(got["values"], "APPROXIMATE")
        self.assertEqual(report["integrity"]["status"], "OK")
        self.assertTrue((out / "Chart_Waves.png").exists())

    def test_degree_labels(self):
        from ew_overlay import degree_labels
        self.assertEqual(degree_labels("zigzag", 1)[:3], ["a", "b", "c"])
        self.assertEqual(degree_labels("flat", 2)[:3], ["a'", "b'", "c'"])
        self.assertEqual(degree_labels("impulse", 1)[0], "(i)")
        self.assertEqual(degree_labels("impulse", 2)[4], "5")


@unittest.skipUnless(KE_KEY, REASON)
class KE(unittest.TestCase):
    """K-E (owner 2 Dec): the NIFTY 15m book annotation, read by the engine from real bars instead of the screenshot. The
    bars and the expected values live in the private trade-data repo (key file K-E); without AMW_TRADE_DATA this test
    is skipped. AMW_KE_CSV overrides the path of the bars."""

    def setUp(self):
        import os
        from private_keys import root
        self.path = os.environ.get("AMW_KE_CSV") or str(root() / KE_KEY["inputs"]["csv"])
        if not Path(self.path).exists():
            self.skipTest("K-E bars not found in the trade-data checkout")

    def test_ke_expanded_flat_with_b_in_three_and_b_prime_expanded(self):
        import csv
        from datetime import datetime
        x = KE_KEY["expected"]
        with open(self.path, encoding="utf-8") as fh:
            rows = [{"t": int(datetime.fromisoformat(r["t"]).timestamp()), **{k: float(r[k]) for k in ("open", "high", "low", "close")}}
                    for r in csv.DictReader(fh)]
        e = ew_engine.run(rows, {})
        p = e["primary"]
        self.assertEqual(e["degree_width"], x["degree_width"])              # the largest width with >= 9 swings
        self.assertEqual(p["pattern"], "flat")
        self.assertEqual(p["forming_reading"], "expanded_flat")
        got = [round(a[1]) for a in p["anchors"]]
        for a, b in zip(got, x["primary_anchors"]):
            self.assertLessEqual(abs(a - b), x["anchor_tolerance"])
        leg_b = next(c for c in p["composition"] if c["leg"] == 2)
        self.assertEqual(leg_b["pattern"], "zigzag")
        self.assertEqual([round(a[1]) for a in leg_b["anchors"]][1:3], x["b_inner"])
        b_small = leg_b["composition"][0]
        self.assertEqual((b_small["pattern"], [round(a[1]) for a in b_small["anchors"]][1:3]), ("flat", x["b_small_flat"]))
        self.assertEqual(round(p["invalidation"]["price"]), x["invalidation"])
        levels = {lv["name"]: round(lv["price"]) for lv in e["levels"] if not lv.get("alternate")}
        self.assertEqual({n: levels[n] for n in x["levels"]}, x["levels"])
