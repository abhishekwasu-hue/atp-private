"""Prompt 12 PART X4 / T5: one chart, panel below, label style and the Marathi report (synthetic image + synthetic report;
no real chart is used)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import one_chart as OC  # noqa: E402

STEP = 1700
T0 = 1_700_000_000


def t(i):
    return T0 + i * STEP


def synthetic_bars(pivots, n):
    """Closed OHLC bars along straight legs between (index, price) pivots, with a small deterministic wiggle; the pivot
    bars carry the pivot price as their high / low."""
    out, prev = [], None
    for i in range(n):
        k = max(j for j, (x, _) in enumerate(pivots) if x <= i) if i >= pivots[0][0] else 0
        (x0, p0), (x1, p1) = pivots[k], pivots[min(k + 1, len(pivots) - 1)]
        mid = p0 if x1 == x0 or i < x0 else p0 + (p1 - p0) * (min(i, x1) - x0) / (x1 - x0)
        span = abs(p1 - p0) / max(1, x1 - x0)
        wig = ((i * 7919) % 11 - 5) / 5 * span * .4
        o = prev if prev is not None else mid
        c = mid + wig
        hi, lo = max(o, c) + span * .3 + 2, min(o, c) - span * .3 - 2
        for x, p in pivots:
            if x == i:
                peak = all(p >= q for xx, q in pivots if abs(xx - x) <= 40 and xx != x)
                hi, lo = (p, min(lo, p - 4)) if peak else (max(hi, p + 4), p)
        out.append({"t": t(i), "open": round(o, 2), "high": round(hi, 2), "low": round(lo, 2), "close": round(c, 2)})
        prev = c
    return out


PIVOTS = [(0, 2000), (10, 2100), (30, 1930), (40, 1990), (80, 1650), (95, 1760), (120, 1580), (140, 1740),
          (160, 1660), (179, 1720)]
N = 180


def synthetic_engine(bars):
    lab = lambda name, i, p, d: {"label": name, "index": i, "price": p, "degree": d}   # noqa: E731
    return {
        "top_down": {
            "largest": {"pattern": "impulse", "direction": "down", "degree": 2, "complete": True,
                        "labels": [lab("0", 10, 2100, 2), lab("1", 30, 1930, 2), lab("2", 40, 1990, 2),
                                   lab("3", 80, 1650, 2), lab("4", 95, 1760, 2), lab("5", 120, 1580, 2)]},
            "following": {"pattern": "zigzag", "direction": "up", "degree": 1, "complete": False,
                          "labels": [lab("A", 140, 1740, 1), lab("B", 160, 1660, 1), lab("C", 175, 1715, 1)]},
            "forming": {"pattern": "impulse", "direction": "up", "degree": 0, "complete": False,
                        "labels": [lab("(i)", 166, 1700, 0), lab("(ii)", 170, 1685, 0)]},
            "rejected": [{"pattern": "flat", "failed_ids": ["NEST-1"]}], "context": None, "origin_verified": True},
        "discrimination": {"status": "AMBIGUOUS", "primary": {"pattern": "zigzag", "position": "wave 2", "weight": 52},
                           "alternate": {"pattern": "flat", "position": "wave 2", "weight": 48},
                           "deciding_level": {"price": 1810, "feature": "C beyond A start", "selects": "flat"},
                           "why": ["B retraced 0.47 of A"]},
        "primary": {"pattern": "zigzag", "complete": False,
                    "anchors": [(t(120), 1580), (t(140), 1740), (t(160), 1660), (t(179), 1720)],
                    "invalidation": {"price": 1580}, "confirmation": {"price": 1740},
                    "time": {"B": {"pr": .48, "tr": 1.0, "bars_wave": 20, "bars_correction": 20, "character": "price",
                                   "windows": [{"ratio": 1.618, "half": 2}, {"ratio": 2.618, "half": 2}]}}},
        "live": {"zone": {"low": 1790, "high": 1810, "members": ["C=A", ".618"]}},
        "channels": [{"name": "2-4 base", "points": [(t(40), 1990), (t(95), 1760), (t(179), 1409)],
                      "next_value": 1406, "value_last": 1409},
                     {"name": "Alt base", "points": [(t(40), 1990), (t(179), 1650)], "alternate": True}],
        "stale": [{"anchors": [(t(100), 1700), (t(110), 1730)]}],
        "last_close": bars[-1]["close"],
        "full": {"agreement": "AGREED", "status": "VERIFIED",
                 "pooled": [{"pattern": "zigzag", "weight": 52, "readings": [2, 5]},
                            {"pattern": "flat", "weight": 48, "readings": [8]}],
                 "matrix": {"rows": [{"form": "zigzag", "result": "PASS", "weight": 52, "character": "sharp"},
                                     {"form": "triangle", "result": "FAIL", "failed_ids": ["T-R1"]}]}},
    }


EXTRAS = {"last_price": 1720, "instrument": "SYN", "timeframe": "1H", "pixel_tolerance": 4.2, "rsi_pane": False,
          "status": {"status": "WAIT", "pending": ["zone visit", "closed break", "retest close"],
                     "sides": {"Sell": ["zone visit", "closed break", "retest close"],
                               "Buy": ["zone visit", "closed break", "retest close"]}},
          "zones": [{"side": -1, "low": 1860, "high": 1880, "state": "FRESH", "formed": t(40)},
                    {"side": 1, "low": 1640, "high": 1655, "state": "TESTED", "formed": t(160)},
                    {"side": 1, "low": 1690, "high": 1700, "state": "BROKEN_DEAD", "formed": t(60)},
                    {"side": -1, "low": 1900, "high": 1915, "state": "FRESH", "formed": t(30)}],
          "structure_event": {"label": "CHoCH", "price": 1760, "t0": t(95), "t1": t(130)}}


class OneChartLayout(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.bars = synthetic_bars(PIVOTS, N)
        cls.engine = synthetic_engine(cls.bars)
        cls.rec = {}
        for theme in ("dark", "light"):
            out = Path(cls.tmp.name) / f"one_{theme}.png"
            cls.rec[theme] = OC.render_series(cls.bars, out, cls.engine, EXTRAS, theme=theme, width=1600, height=820)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_exactly_one_png_and_no_violations(self):
        pngs = sorted(p.name for p in Path(self.tmp.name).glob("*.png"))
        self.assertEqual(pngs, ["one_dark.png", "one_light.png"])            # one PNG per render, no layer files
        for theme, rec in self.rec.items():
            self.assertEqual(rec["violations"], [], theme)
            self.assertEqual(rec["theme"], theme)

    def test_panel_below_chart_at_most_seven_lines(self):
        for rec in self.rec.values():
            self.assertGreaterEqual(rec["panel"]["box"][1], rec["plot"][3])
            self.assertEqual(rec["panel"]["box"][1], rec["chart_bottom"])
            self.assertLessEqual(len(rec["panel"]["lines"]), 7)
            self.assertTrue(any("AMBIGUOUS" in ln and "1,810" in ln for ln in rec["panel"]["lines"]))
            self.assertTrue(all(lab["box"][3] <= rec["chart_bottom"] for lab in rec["labels"]))

    def test_no_structure_labels_and_label_cap(self):
        rec = self.rec["dark"]
        texts = [lab["text"] for lab in rec["labels"]]
        self.assertFalse({"HH", "HL", "LH", "LL"} & {w for x in texts for w in x.split()})
        self.assertLessEqual(len(texts), 20)

    def test_two_degrees_coloured(self):
        rec = self.rec["dark"]
        waves = [lab for lab in rec["labels"] if lab["kind"] == "wave"]
        colours = {tuple(lab["colour"]) for lab in waves}
        self.assertEqual(colours, {OC.PALETTE["dark"]["larger"], OC.PALETTE["dark"]["forming"]})
        self.assertNotIn("(i)", [lab["text"] for lab in waves])           # the third degree is not drawn
        # prices only on key pivots: origin and extremes of the larger structure
        priced = [lab["text"] for lab in waves if any(ch.isdigit() for ch in lab["text"].split()[-1]) and
                  len(lab["text"].split()) > 1]
        self.assertEqual(sorted(x.split()[0] for x in priced), ["0", "5"])

    def test_forming_leg_at_current_extreme(self):
        rec = self.rec["dark"]
        c = next(lab for lab in rec["labels"] if lab["text"].startswith("C"))
        self.assertTrue(c["text"].startswith("C?"))
        top = max(self.bars[161:], key=lambda b: b["high"])
        geom = OC.Geometry({**OC.plot_series(self.bars, Path(self.tmp.name) / "probe.png", theme="dark", width=1600,
                                             height=820)})
        (Path(self.tmp.name) / "probe.png").unlink()
        x = geom.x(top["t"])
        self.assertLessEqual(abs((c["box"][0] + c["box"][2]) / 2 - x), (c["box"][2] - c["box"][0]) * 1.3 + 2)

    def test_levels_cap_and_right_of_last_bar(self):
        for rec in self.rec.values():
            kinds = [lv["kind"] for lv in rec["levels"]] + [b["kind"] for b in rec["boxes"]]
            n = sum(2 if k == "target_zone" else 1 for k in kinds if k in OC.LEVEL_KINDS)
            self.assertLessEqual(n, 6)
            self.assertLessEqual(kinds.count("zone"), 2)
            self.assertLessEqual(kinds.count("bos"), 1)
            self.assertEqual(sorted(k for k in kinds if k == "retracement"), ["retracement"] * 3)
            for lv in rec["levels"] + rec["boxes"]:
                if lv["kind"] in OC.RIGHT_ONLY:
                    self.assertGreater(lv["x0"], rec["last_x"])
            for w in rec["vbands"]:
                self.assertGreater(w["x0"], rec["last_x"])
            self.assertTrue(rec["vbands"])                                # the 2.618 window lies ahead

    def test_zones_nearest_valid_only(self):
        zs = OC.nearest_zones(EXTRAS["zones"], 1720)
        self.assertEqual([(z["low"], z["high"]) for z in zs], [(1860, 1880), (1640, 1655)])

    def test_channel_lines_stay_in_the_price_pane(self):
        seg = OC.clip_segment((0, 0), (100, 200), (10, 10, 90, 150))
        self.assertTrue(all(10 <= x <= 90 and 10 <= y <= 150 for x, y in seg))
        self.assertIsNone(OC.clip_segment((0, 0), (5, 5), (10, 10, 90, 150)))

    def test_no_label_over_pivot_candle_and_no_overlap(self):
        for rec in self.rec.values():
            boxes = [lab["box"] for lab in rec["labels"]]
            for i, a in enumerate(boxes):
                for b in boxes[i + 1:]:
                    self.assertFalse(OC._overlap(a, b, 0))
                for pb in rec["pivot_boxes"]:
                    self.assertFalse(OC._overlap(a, pb, 0))

    def test_label_background_pixels(self):
        from PIL import Image
        for theme, rec in self.rec.items():
            with Image.open(rec["file"]) as im:
                self.assertEqual(OC.label_pixel_check(rec, im), [], theme)
            for lab in rec["labels"]:
                self.assertIsNot(lab.get("backing"), None)

    def test_pixel_check_catches_white_and_bordered_boxes(self):
        from PIL import Image, ImageDraw
        rec = self.rec["dark"]
        with Image.open(rec["file"]) as im:
            bad = im.convert("RGB")
        bg = tuple(rec["background"])                                          # a label clear of the edge, on plain background
        lab = next(lb for lb in rec["labels"] if min(lb["box"][:2]) > 6
                   and all(abs(a - b) < 40 for a, b in zip((lb.get("under") or {}).get("ring") or bg, bg)))
        d = ImageDraw.Draw(bad)
        d.rectangle(lab["box"], fill=(255, 255, 255))
        d.text((lab["box"][0] + 2, lab["box"][1] + 2), lab["text"], fill=lab["colour"])
        self.assertTrue(any("white" in v or "non-background" in v for v in OC.label_pixel_check(rec, bad)))
        with Image.open(rec["file"]) as im:
            bad = im.convert("RGB")
        x0, y0, x1, y1 = lab["box"]
        ImageDraw.Draw(bad).rectangle((x0 - 2, y0 - 2, x1 + 2, y1 + 2), outline=(0, 120, 255), width=1)
        self.assertTrue(any("bordered" in v for v in OC.label_pixel_check(rec, bad)))

    def test_layout_check_flags_violations(self):
        rec = json.loads(json.dumps(self.rec["dark"], default=list))
        lab = dict(rec["labels"][0])
        rec["labels"] = rec["labels"] + [dict(lab, text="HH")] + [dict(lab, text=f"x{i}") for i in range(25)]
        rec["levels"] = rec["levels"] + [{"kind": "zone", "x0": 0, "x1": 10}] * 4 + \
            [{"kind": "retracement", "x0": 0, "x1": 5}]
        rec["vbands"] = [{"x0": 1, "x1": 2, "text": "1"}]
        rec["panel"] = {"box": [0, rec["plot"][3] - 50, 10, 10], "lines": ["a"] * 8}
        got = " | ".join(OC.layout_check(rec))
        for needle in ("labels", "structure label", "overlap", "horizontal levels", "more than two zones",
                       "retracement starts left", "time window left", "panel over", "panel longer"):
            self.assertIn(needle, got)

    def test_theme_detection(self):
        from PIL import Image
        for theme, bg in (("dark", (19, 23, 34)), ("light", (255, 255, 255))):
            th = OC.detect_theme(Image.new("RGB", (200, 100), bg))
            self.assertEqual((th["theme"], th["background"]), (theme, bg))

    def test_font_size_about_1_1_percent(self):
        from PIL import Image
        rec = self.rec["dark"]
        with Image.open(rec["file"]) as im:
            w = im.width
        wave = next(lab for lab in rec["labels"] if lab["kind"] == "wave")
        h = wave["text_box"][3] - wave["text_box"][1]
        self.assertTrue(.006 * w <= h <= .016 * w, (h, w))

    def test_fallback_without_top_down(self):
        eng = {k: v for k, v in self.engine.items() if k not in ("top_down", "discrimination")}
        eng["sub_count"] = {"labels": [(t(166), 1700, "1"), (t(170), 1685, "2")]}
        with tempfile.TemporaryDirectory() as tmp:
            rec = OC.render_series(self.bars, Path(tmp) / "fb.png", eng, EXTRAS, theme="dark")
            self.assertEqual(rec["violations"], [])
            texts = [lab["text"] for lab in rec["labels"] if lab["kind"] == "wave"]
            self.assertTrue(any(x.startswith("0") for x in texts) and any(x.startswith("C?") for x in texts))
            self.assertTrue(any(x == "1" for x in texts))
            self.assertTrue(any(ln.startswith("PRIMARY: zigzag") for ln in rec["panel"]["lines"]))

    def test_deterministic(self):
        from PIL import Image, ImageChops
        with tempfile.TemporaryDirectory() as tmp:
            a = OC.render_series(self.bars, Path(tmp) / "a.png", self.engine, EXTRAS, width=1600, height=820)
            with Image.open(a["file"]) as x, Image.open(self.rec["dark"]["file"]) as y:
                self.assertIsNone(ImageChops.difference(x.convert("RGB"), y.convert("RGB")).getbbox())

    def test_screenshot_strip_inserted_when_no_room(self):
        """A screenshot whose last candle touches the pane's right edge: a strip is inserted at the pane's right edge
        (the price axis keeps its pixel rows) so the levels still sit right of the last bar."""
        with tempfile.TemporaryDirectory() as tmp:
            chart = OC.plot_series(self.bars, Path(tmp) / "s.png", theme="dark", width=1200, height=700, right_space=0)
            rec = OC.render_one_chart(Path(tmp) / "s.png", Path(tmp) / "o.png", self.engine, chart, EXTRAS)
            self.assertGreater(rec["size"][0], 1200)
            self.assertEqual(rec["violations"], [])


class DefaultOutputIsOneChart(unittest.TestCase):
    """X4.0 / T5: auto_chart.run and screenshot_bundle.bundle give the user exactly one PNG by default; the old layer
    PNGs only with config "debug_layers"."""

    def test_auto_chart_default_one_png(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent / "fixtures"))
        import screenshot_15m
        from auto_chart import run
        with tempfile.TemporaryDirectory() as tmp:
            cfg = screenshot_15m.build(Path(tmp) / "in")
            report = run({"source": cfg["source"], "instrument": "fixture", "timeframe": "15m",
                          "plot": cfg["screenshot"]["plot"], "price_axis": cfg["screenshot"]["price_axis"],
                          "file_prefix": "T"}, Path(tmp) / "out")
            pngs = sorted(x.name for x in (Path(tmp) / "out").glob("*.png"))
            self.assertEqual(pngs, ["T_Chart.png"])
            self.assertEqual(report["views"], {"Chart": "T_Chart.png"})
            self.assertEqual(report["one_chart"]["violations"], [])
            self.assertLessEqual(len(report["one_chart"]["panel"]), 7)
            self.assertFalse({"HH", "HL", "LH", "LL", "H", "L"} & set(report["one_chart"]["labels"]))
            mr = (Path(tmp) / "out" / "T_MR.md").read_text(encoding="utf-8")
            self.assertIn("## 12.", mr)

    def test_bundle_default_one_png(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent / "fixtures"))
        import screenshot_15m
        from screenshot_bundle import bundle
        with tempfile.TemporaryDirectory() as tmp:
            config = screenshot_15m.build(Path(tmp) / "in")
            out = bundle(config, Path(tmp) / "out")
            pngs = sorted(x.name for x in (Path(tmp) / "out").glob("*.png"))
            self.assertEqual(pngs, [f'{config["file_prefix"]}_Chart.png'])
            self.assertEqual(list(out["views"]), ["Chart"])
            self.assertEqual(out["one_chart"]["violations"], [])


class MarathiReport(unittest.TestCase):
    def test_sections_in_order_tables_only(self):
        bars = synthetic_bars(PIVOTS, N)
        text = OC.marathi_report(synthetic_engine(bars), EXTRAS)
        heads = [ln for ln in text.splitlines() if ln.startswith("## ")]
        self.assertEqual([h.split(".")[0] for h in heads], [f"## {k}" for k in range(1, 13)])
        body = [ln for ln in text.splitlines() if ln and not ln.startswith("#")]
        self.assertTrue(all(ln.startswith("|") for ln in body))            # tables only
        self.assertIn("AMBIGUOUS", text)
        self.assertIn("1,810", text)
        self.assertIn("WAIT", text)
        self.assertIn("NEST-1", text)
        low = text.lower()
        for word in ("stop-loss", "stop loss", "target 1", "t1 "):
            self.assertNotIn(word, low)

    def test_unverified_origin_asks_for_the_wider_view(self):
        bars = synthetic_bars(PIVOTS, N)
        eng = synthetic_engine(bars)
        td = dict(eng.get("top_down") or {})
        if not td.get("largest"):
            self.skipTest("no largest structure in the synthetic engine")
        for verified, want in ((False, True), (True, False)):
            text = OC.marathi_report(dict(eng, top_down=dict(td, origin_verified=verified)), EXTRAS)
            self.assertEqual("wider" in text, want)

    def test_plans_wait_unless_confirmed(self):
        text = OC.marathi_report({}, {"status": {"status": "SETUP_CONFIRMED", "sides": {"Buy": [], "Sell": ["zone visit"]}}})
        sec = text.split("## 11.")[1].split("## 12.")[0]
        self.assertIn("| Buy | SETUP_CONFIRMED |", sec)
        self.assertIn("| Sell | WAIT |", sec)


class OneLabelPerPivot(unittest.TestCase):
    def test_the_forming_start_is_not_drawn_over_the_larger_label(self):
        structs = [{"role": "larger", "labels": [{"label": "0", "t": 1, "price": 10.0}, {"label": "C", "t": 5, "price": 20.0}]},
                   {"role": "forming", "labels": [{"label": "0", "t": 5, "price": 20.0}, {"label": "1", "t": 7, "price": 15.0}]}]
        got = OC._one_label_per_pivot(structs)
        self.assertEqual([lab["label"] for lab in got[1]["labels"]], ["1"])
        self.assertEqual(len(structs[1]["labels"]), 2)                     # the input (panel text) is unchanged

    def test_directions_are_words(self):
        self.assertEqual(OC._dir_word(-1), "down")
        self.assertEqual(OC._dir_word(1, mr=True), "वर")
        self.assertEqual(OC._dir_word(None), "")


if __name__ == "__main__":
    unittest.main()
