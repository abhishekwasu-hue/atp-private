"""Prompt 7 (order 6) gap items: T0 APPROXIMATE / screenshot bar counts, T5 alternate time projection, T6 wave-2 divider,
T7 degree break -> relabel attempt (K-T6), T8 projections, T9 velocity ratio, T10 live wiring, H4 matrix numbers and
L1 / L2 output. Every number is made up (neutral); time = bar counts only, guide evidence only."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
sys.path.insert(0, os.path.dirname(__file__))

import ew_full as FULL  # noqa: E402
import ew_time as T  # noqa: E402
from ew_guides import degree_relabel, score  # noqa: E402
from ew_live import scenarios  # noqa: E402
from ew_matrix import span_readings  # noqa: E402
from ew_overlay import status_lines, time_items  # noqa: E402
from ew_types import FAIL, HIGH, LOW, PASS, WARN, Pivot, Policy, new_count  # noqa: E402

P = Policy()


def flat_bars(n, t_step=1):
    """n neutral bars (only their positions matter to the time guides)."""
    return [{"t": k * t_step, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0} for k in range(n)]


def counted(pattern, prices, at, bars, policy=P, complete=None):
    d = 1 if prices[1] > prices[0] else -1
    c = new_count(pattern, d, [(bars[i]["t"], float(p), bars[i]["t"]) for i, p in zip(at, prices)])
    if complete is not None:
        c["complete"] = complete
    g, _ = score(c, bars, policy)
    return c, g


class T0Approximate(unittest.TestCase):
    def test_span_flag(self):
        self.assertTrue(T.approximate_span(10, 20, [15]))
        self.assertFalse(T.approximate_span(10, 20, [10, 25]))          # the start bar itself is not inside the span
        self.assertFalse(T.approximate_span(10, 20, ()))

    def test_duration_over_an_estimated_bar_is_flagged(self):
        bars = flat_bars(60)
        pol = Policy(approximate_bars=(bars[12]["t"],))
        c, _ = counted("impulse", [100, 200, 150, 300, 250, 350], (0, 10, 16, 30, 40, 50), bars, pol)
        legs = {leg["leg"]: leg for leg in c["time"]["legs"]}
        self.assertTrue(legs[2].get("approximate"))
        self.assertFalse(legs[1].get("approximate"))
        self.assertTrue(c["time"]["wave2"].get("approximate"))
        self.assertFalse(c["time"]["wave4"].get("approximate"))
        self.assertEqual(legs[2]["bars"], 6)                              # the count itself is unchanged
        c0, _ = counted("impulse", [100, 200, 150, 300, 250, 350], (0, 10, 16, 30, 40, 50), bars)
        self.assertFalse(any(leg.get("approximate") for leg in c0["time"]["legs"]))

    def test_policy_reads_the_screenshot_bars(self):
        pol = Policy.from_data({"ew_screenshot": {"approximate_bars": [7, 9]}})
        self.assertEqual(pol.approximate_bars, (7, 9))


def draw_candles(path, groups, *, pitch=10, width=7, gap_px=120, touching=()):
    """A synthetic candle chart: `groups` = lists of (open, close, high, low) per session; sessions are separated by
    `gap_px` of empty x-space; candles listed in `touching` (global index) are drawn with no blank column before them."""
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (1200, 420), "white")
    dr = ImageDraw.Draw(img)
    y = lambda p: int(round(400 - (p - 50) * 3))                          # price 50 -> 400 px, 150 -> 100 px
    x, n = 40, 0
    for gi, group in enumerate(groups):
        if gi:
            x += gap_px
        for o, c, h, lo in group:
            if n in touching:
                x -= (pitch - width)                                      # no blank column before this candle
            col = (22, 160, 70) if c >= o else (200, 40, 40)
            mid = x + width // 2
            dr.line((mid, y(h), mid, y(lo)), fill=col, width=1)
            dr.rectangle((x, y(max(o, c)), x + width - 1, y(min(o, c))), fill=col)
            x += pitch
            n += 1
    img.save(path)
    return [[50, 400], [100, 250], [150, 100]]                            # (price, y) axis anchors


def session(prices):
    """Candles walking through made-up prices (one candle per step)."""
    out = []
    for a, b in zip(prices, prices[1:]):
        out.append((a, b, max(a, b) + .5, min(a, b) - .5))
    return out


class KT7Screenshot(unittest.TestCase):
    """K-T7 through the screenshot path: a blank x-gap between two sessions is not a bar; the digitized candle columns
    give the same bar counts as the OHLC series."""

    def test_blank_gap_is_not_a_bar(self):
        from digitize import digitize
        s1 = session([60 + k for k in range(0, 31, 2)])                   # 15 candles up
        s2 = session([90 - k for k in range(0, 41, 4)] + [50 + k for k in range(4, 41, 4)])   # 10 down, 10 up
        with tempfile.TemporaryDirectory() as tmp:
            png = Path(tmp) / "c.png"
            axis = draw_candles(png, [s1, s2])
            got = digitize(png, [10, 60, 1190, 410], axis)["candles"]
        ohlc = [{"t": k, "open": o, "high": h, "low": lo, "close": c} for k, (o, c, h, lo) in enumerate(s1 + s2)]
        self.assertEqual(len(got), len(ohlc))                             # the empty x-space added no bar
        shot = [{"t": k, **{f: c[f] for f in ("open", "high", "low", "close")}} for k, c in enumerate(got)]
        lows = lambda bars: min(range(len(bars)), key=lambda k: bars[k]["low"])
        highs = lambda bars: max(range(len(bars)), key=lambda k: bars[k]["high"])
        idx_o = (0, highs(ohlc[:20]), lows(ohlc), len(ohlc) - 1)
        idx_s = (0, highs(shot[:20]), lows(shot), len(shot) - 1)
        self.assertEqual(idx_o, idx_s)
        self.assertEqual([d for d in (T.duration(a, b) for a, b in zip(idx_s, idx_s[1:]))],
                         [T.duration(a, b) for a, b in zip(idx_o, idx_o[1:])])
        self.assertFalse(any(c["split"] for c in got))

    def test_touching_candles_are_split_and_flagged(self):
        from digitize import digitize
        s1 = session([60 + k for k in range(0, 41, 4)] + [100 - k for k in range(4, 41, 4)])    # 20 candles
        with tempfile.TemporaryDirectory() as tmp:
            png = Path(tmp) / "c.png"
            axis = draw_candles(png, [s1], touching=(8, 9))               # candles 7, 8, 9 drawn as one ink block
            got = digitize(png, [10, 60, 1190, 410], axis)["candles"]
        self.assertEqual(len(got), 20)
        self.assertEqual([k for k, c in enumerate(got) if c["split"]], [7, 8, 9])


class T5AlternateTimeProjection(unittest.TestCase):
    def test_series_compares_each_swing_with_the_previous_same_direction_swing(self):
        rows = T.atp_series([0, 100, 50, 250, 200, 300], [0, 10, 16, 30, 40, 50], P, corrective_legs=(2, 4))
        by = {r["leg"]: r for r in rows}
        self.assertEqual((by[3]["previous"], by[3]["time_ratio"], by[3]["price_ratio"]), (1, 1.4, 2.0))
        self.assertEqual([w["bar"] for w in by[3]["windows"]], [round(16 + r * 10, 1) for r in (.618, 1.0, 1.618)])
        self.assertEqual((by[4]["time_ratio"], by[4]["price_ratio"], by[4]["overbalanced"]), (1.67, 1.0, False))
        self.assertNotIn("overbalanced", by[3])                           # a motive leg: windows only

    def test_engine_sets_overbalanced_from_real_pivots_and_never_discards(self):
        bars = flat_bars(140)
        # wave 2: 500 points in 18 bars; wave 4: 800 points in 30 bars (K-T5 shape with made-up prices)
        c, g = counted("impulse", [1000, 3000, 2500, 5000, 4200, 6000], (0, 30, 48, 80, 110, 130), bars)
        self.assertTrue(c["time"]["overbalanced"])
        self.assertEqual(g["time_overbalance"]["status"], WARN)
        self.assertTrue(next(r for r in c["time"]["atp"] if r["leg"] == 4)["overbalanced"])
        self.assertNotEqual(c.get("status"), FAIL)
        c2, g2 = counted("impulse", [1000, 3000, 2500, 5000, 4700, 6000], (0, 30, 48, 80, 90, 130), bars)
        self.assertFalse(c2["time"]["overbalanced"])
        self.assertEqual(g2["time_overbalance"]["status"], PASS)


class T6Divider(unittest.TestCase):
    def test_wave4_or_wave2_divides_the_impulse(self):
        self.assertEqual(T.divider_guide(0, 62, 100, P, i_div2=20)["by"], "wave 4")       # .62
        got = T.divider_guide(0, 80, 100, P, i_div2=38)                                  # wave 4 .80, wave 2 .38
        self.assertEqual((got["status"], got["by"], got["ratio"], got["ratio_2"]), (PASS, "wave 2", .8, .38))
        self.assertEqual(T.divider_guide(0, 80, 100, P, i_div2=10)["status"], WARN)

    def test_engine_reports_both_ratios(self):
        bars = flat_bars(120)
        _, g = counted("impulse", [100, 200, 150, 300, 250, 350], (0, 20, 38, 70, 80, 100), bars)
        self.assertEqual((g["time_divider"]["status"], g["time_divider"]["by"], g["time_divider"]["ratio_2"]),
                         (PASS, "wave 2", .38))


class KT6DegreeBreakRelabel(unittest.TestCase):
    """K-T6: 100 points / 4 bars next to 900 points / 40 bars -> degree break flag AND a relabel attempt."""

    def test_flag_and_relabel_attempt(self):
        br = T.degree_breaks([0, 100, -800], [0, 4, 44], P)
        self.assertEqual(br[0]["legs"], (1, 2))
        rec = T.recompose([0, 100, -800], [0, 4, 44], br[0]["legs"])
        self.assertEqual((rec["small_leg"], rec["dropped"], rec["prices"]), (1, [0], [100, -800]))
        bars = flat_bars(60)
        c, g = counted("zigzag", [0, 100, -800], (0, 4, 44), bars)
        self.assertEqual(g["time_degree"]["status"], WARN)
        rl = c["time"]["degree_relabel"][0]
        self.assertEqual((rl["legs"], rl["action"], rl["small_leg"]), ((1, 2), "recompose and relabel", 1))
        self.assertIn("no book form has 2 pivots", rl["note"])
        self.assertNotEqual(c.get("status"), FAIL)                         # never a discard on its own

    def test_internal_small_leg_is_merged_and_relabelled(self):
        # an "impulse" whose wave 3 is a tiny blip between two large legs: recomposed, the span reads as a zigzag
        bars = flat_bars(140)
        prices, at = [100, 300, 180, 190, 60, 260], (0, 40, 70, 72, 100, 130)
        c, g = counted("impulse", prices, at, bars)
        self.assertEqual(g["time_degree"]["status"], WARN)
        rl = c["time"]["degree_relabel"][0]
        self.assertEqual((rl["small_leg"], rl["dropped"], rl["prices"]), (3, [2, 3], [100, 300, 60, 260]))
        patterns = [r["pattern"] for r in rl["readings"]]
        self.assertTrue(set(patterns) <= {"zigzag", "flat"})
        self.assertEqual(c["anchors"][3][1], 190.0)                       # the count itself is unchanged

    def test_a_forming_last_leg_is_not_judged_yet(self):
        c, g = counted("flat", [0, 100, -800, -700], (0, 40, 80, 84), flat_bars(90), complete=False)
        self.assertEqual((g["time_degree"]["status"], g["time_degree"]["forming_breaks"]), ("NOT_YET", 1))
        self.assertEqual(c["time"]["degree_breaks"][0]["legs"], (2, 3))           # still reported
        _, g2 = counted("flat", [0, 100, -800, -700], (0, 40, 80, 84), flat_bars(90))
        self.assertEqual(g2["time_degree"]["status"], WARN)                       # a finished leg is judged

    def test_no_break_passes(self):
        _, g = counted("impulse", [100, 200, 150, 300, 250, 350], (0, 10, 16, 30, 40, 50), flat_bars(60))
        self.assertEqual(g["time_degree"]["status"], PASS)


class T8Projections(unittest.TestCase):
    def test_wave5_bar_projection(self):
        got = T.wave5_projection([0, 10, 16, 40, 50])
        self.assertEqual([(w["ratio"], w["bars"], w["bar"]) for w in got],
                         [(.382, 15.3, 65.3), (.5, 20.0, 70.0), (.618, 24.7, 74.7)])
        self.assertEqual(T.wave5_projection([0, 10, None, 40, 50]), [])

    def test_diagonal_reversal_only_after_an_ending_diagonal(self):
        self.assertEqual(T.diagonal_reversal(10, 40), {"bars_low": 10.0, "bars_high": 15.0, "bar_low": 50.0,
                                                       "bar_high": 55.0})
        bars = flat_bars(60)
        args = ([100, 200, 150, 230, 200, 250], (0, 10, 16, 30, 40, 50), bars)
        end, _ = counted("ending", *args)
        lead, _ = counted("leading", *args)
        self.assertEqual(end["time"]["diagonal_reversal"]["bar_low"], round(50 + 50 / 3, 1))
        self.assertNotIn("diagonal_reversal", lead["time"])


class T9Velocity(unittest.TestCase):
    def test_ratio(self):
        self.assertEqual(T.velocity_ratio(50, 10, 200, 20), {"correction": 5.0, "wave": 10.0, "ratio": .5})
        self.assertIsNone(T.velocity_ratio(50, 0, 200, 20)["ratio"])

    def test_engine_reports_correction_vs_corrected_wave(self):
        c, _ = counted("impulse", [100, 200, 150, 300, 250, 350], (0, 10, 16, 30, 40, 50), flat_bars(60))
        self.assertEqual(c["time"]["wave2"]["velocity"]["ratio"], round((50 / 6) / (100 / 10), 3))
        self.assertEqual(c["time"]["wave4"]["velocity"]["ratio"], round((50 / 10) / (150 / 14), 3))


class T10Live(unittest.TestCase):
    def test_price_branch_favours_the_sharp_scenario(self):
        live = T.forming(0, 1000, 400, 0, 40, 48, P)                        # PR .60 after 8 of 40 bars
        self.assertEqual((live["character"], live["scenario_note"]),
                         (T.PRICE, "sharp scenario favoured (deep price reached quickly)"))
        sc = {s["character"].split(" (")[0]: s for s in scenarios(0, 1000, None, time=live, policy=P)}
        self.assertGreater(sc["deep / sharp"]["weight"], sc["shallow / sideways"]["weight"])

    def test_analyze_carries_time_live_to_the_report_and_panel(self):
        from test_ew_prompt6_gaps import _count, end_t, path
        bars = path([100, 200, 160, 300, 270, 280])                        # 0-1-2-3 then a forming wave 4
        lead = _count("impulse", [100, 200, 160, 300], times=[bars[0]["t"], end_t(0), end_t(1), end_t(2)])
        lead["anchors"][0] = (bars[0]["t"], bars[0]["low"], 0)
        lead["status"], lead["complete"] = "PENDING", False
        verified = {"status": "VERIFIED", "bars_from_edge": 9}
        rd = {"primary": lead, "alternate": None, "origin": verified, "readings": [], "agreement": "AGREED",
              "primaries": [], "passes": [], "not_nested": [],
              "pooled": [{"count": lead, "weight": 100.0, "readings": ["w2"]}]}
        forming = {"position": "4", "leg": 3, "forming": True, "prior": (160.0, 300.0), "readings": [],
                   "prior_lower_fourth": None, "context": {"rank": 1, "pattern": "impulse"}, "position_label": "wave 4",
                   "span_prices": (300.0, 270.0), "rows": [], "primary": None}
        with mock.patch.object(FULL, "run_readings", lambda *a, **k: rd), \
                mock.patch.object(FULL, "origin_check", lambda *a, **k: verified), \
                mock.patch.object(FULL, "matrices", lambda *a, **k: [forming]):
            rep = FULL.analyze(bars)
        tl = rep["time_live"]
        self.assertEqual((tl["position"], tl["forming"], tl["bars_elapsed"], tl["last_bar"]), ("4", True, 16, 39))
        self.assertEqual(tl["tr"], round(16 / 8, 3))
        self.assertIsNotNone(rep["scenarios"])
        text = FULL.marathi_tables(rep)
        self.assertIn("चालू correction (live)", text)
        self.assertIn("| Bars elapsed | 16 |", text)
        self.assertIn("वेळ windows (bar)", text)                         # R: windows next to the price levels
        lines = status_lines({"primary": None, "full": {"time_live": tl}}, None)
        self.assertTrue(any(x.startswith("TIME live wave 4: 16 bars") for x in lines))


class H4MatrixNumbers(unittest.TestCase):
    """H4: T4-T7 (and T9) numbers on every reading-matrix row when the context gives the previous correction."""

    def _sw(self, prices, bars, first=HIGH):
        other = LOW if first == HIGH else HIGH
        return [Pivot(idx=b, t=b, known=b, price=float(p), kind=first if k % 2 == 0 else other, degree="middle")
                for k, (p, b) in enumerate(zip(prices, bars))]

    def test_rows_carry_t4_to_t7(self):
        sw = self._sw([200, 175, 212, 175, 208, 175], [20, 26, 30, 35, 39, 44])
        ctx = {"prev": {"character": T.PRICE, "bars": 6, "points": 30.0}, "impulse_idx": (0, 70)}
        m = span_readings(sw, 0, 5, "4", P, prior=(100, 200), prior_idx=(0, 20), context=ctx)
        row = m["primary"]
        t = row["time"]
        self.assertEqual(t["character"], T.TIME)
        self.assertEqual(row["guides"]["time_alternation"]["status"], PASS)              # PRICE then TIME
        self.assertEqual((t["overbalance"]["time_ratio"], t["overbalance"]["price_ratio"]), (4.0, .83))
        self.assertEqual(row["guides"]["time_overbalance"]["status"], PASS)
        self.assertEqual(t["divider"]["ratio"], round(44 / 70, 3))
        self.assertEqual(row["guides"]["time_degree"]["status"], PASS)
        self.assertEqual(t["velocity"]["ratio"], round((25 / 24) / (100 / 20), 3))
        plain = span_readings(sw, 0, 5, "2", P, prior=(100, 200), prior_idx=(0, 20))["primary"]
        self.assertNotIn("time_alternation", plain["guides"])               # no previous correction: not evaluated
        self.assertEqual(plain["form"], row["form"])


    def test_engine_context_for_a_wave4_span(self):
        rows = [SimpleNamespace(t=k * 10) for k in range(80)]
        imp = new_count("impulse", 1, [(t * 10, p, t * 10) for t, p in ((0, 100), (20, 200), (32, 160), (60, 300),
                                                                         (70, 260), (79, 330))])
        ctx = FULL.time_context(imp, 3, rows, P)
        self.assertEqual(ctx["prev"], {"character": T.PRICE, "bars": 12, "points": 40.0})   # PR .40, TR .60
        self.assertEqual(ctx["impulse_idx"], (0, 79))
        self.assertIsNone(FULL.time_context(new_count("zigzag", -1, imp["anchors"][:4]), 3, rows, P))
        diag = new_count("ending", 1, imp["anchors"])
        self.assertEqual(FULL.time_context(diag, 3, rows, P)["impulse_idx"], (0, 79))


class L1L2Output(unittest.TestCase):
    def _forming_count(self):
        bars = flat_bars(40, t_step=10)
        c, _ = counted("impulse", [100, 200, 150, 300, 260], (0, 10, 16, 30, 34), bars, complete=False)
        return c, bars

    def test_time_table_and_panel(self):
        c, _ = self._forming_count()
        rep = {"primary": c, "time_live": None}
        text = "\n".join(FULL.time_table(rep))
        self.assertIn("| wave 2 | 0.50 | 0.60 | 6 / 10 |", text)
        self.assertIn("Wave 5 bar-count", text)
        self.assertIn("ATP: leg vs leg", text)
        lines = status_lines({"primary": c}, None)
        self.assertTrue(any(x.startswith("TIME wave 4: PR") for x in lines))
        self.assertTrue(any(x.startswith("  wave-5 bars (book):") for x in lines))

    def test_windows_ahead_are_full_height_bands(self):
        from PIL import Image
        from overlay import render
        c, bars = self._forming_count()
        seen = [b["t"] for b in bars[:36]]                                  # the chart shows bars 0..35
        items = time_items(c, seen)
        bands = [i for i in items if i["shape"] == "vband"]
        self.assertTrue(any(b["ahead"] for b in bands))                     # a window right of the last drawn bar
        self.assertTrue(all("ratio" not in b["label"] and ":" not in b["label"] for b in bands))   # ratio only
        ahead = next(b for b in bands if b["ahead"] and b["bars"][0] < 40)
        with tempfile.TemporaryDirectory() as tmp:
            src, dst = Path(tmp) / "s.png", Path(tmp) / "d.png"
            Image.new("RGB", (900, 400), "white").save(src)
            axis = [(t, 20 + 15 * k) for k, t in enumerate(seen)]          # 36 bars, 15 px apart, room to the right
            spec = {"plot": [10, 10, 880, 390], "time_axis": axis, "price_axis": [(100, 380), (200, 200), (300, 20)],
                    "layer": "Elliott Wave", "items": [ahead]}
            render(src, dst, spec)
            with Image.open(dst) as im:
                x = 20 + 15 * ((ahead["bars"][0] + ahead["bars"][1]) // 2)
                top, bottom = im.getpixel((x, 12))[:3], im.getpixel((x, 388))[:3]
        self.assertNotEqual(top, (255, 255, 255))                           # the band spans the full plot height
        self.assertNotEqual(bottom, (255, 255, 255))


if __name__ == "__main__":
    unittest.main()
