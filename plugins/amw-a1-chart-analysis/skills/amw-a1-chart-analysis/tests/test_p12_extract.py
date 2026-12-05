"""Prompt 12, PART X1: candle extraction (digitize.extract_candles, bar_pitch, read_chart_tags, extraction_proof).

Synthetic charts (scripts/synth_render.py, made-up prices) cover every rule in CI: bar pitch and splitting of touching
candles, header / legend / tag / button / line rejection, the sanity checks that FAIL an extraction, the proof image and
the T2 accuracy by style. The private K-X1 / K-X3 checks on the owner's raw screenshots read their inputs and expected
values from trade-data (fixtures/amw_keys/K-P12.json via private_keys.py) and skip without AMW_TRADE_DATA."""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
sys.path.insert(0, os.path.dirname(__file__))

import digitize as D  # noqa: E402
import synth_render as SR  # noqa: E402
from ew_types import Policy  # noqa: E402
from private_keys import REASON, load, root  # noqa: E402

FULL = dict(header=True, legend=True, tags=True, last_label=True, lines=True, buttons=True)
_TMP = tempfile.mkdtemp(prefix="p12x1_")
_CACHE = {}


def chart(name, n, style, seed=3, start=740.0):
    """Render (cached) and return (path, truth)."""
    key = (name, n, tuple(sorted(style.items())), seed)
    if key not in _CACHE:
        image, truth = SR.render(SR.random_walk(n, seed=seed, start=start), {**style, "seed": seed})
        path = os.path.join(_TMP, f"{name}_{len(_CACHE)}.png")
        image.save(path)
        _CACHE[key] = (path, truth)
    return _CACHE[key]


def run(path, truth, **kw):
    tags = {"high": truth["high_tag"], "low": truth["low_tag"]} if truth["high_tag"] is not None else None
    args = dict(axis_box=truth["axis_box"], latest_shown=True, ocr=False, tags=tags)
    args.update(kw)
    return D.extract_candles(path, truth["plot"], truth["price_axis"], **args)


def status(result, cid):
    return next(c["status"] for c in result["checks"] if c["id"] == cid)


class PitchAndSplit(unittest.TestCase):
    def test_pitch_read_from_touching_candles(self):
        path, truth = chart("touch", 420, {"theme": "dark", "width": 1300})
        r = run(path, truth)
        self.assertAlmostEqual(r["pitch"]["pitch"], truth["pitch"], delta=.02*truth["pitch"])
        s = SR.score_extraction(r["candles"], truth)
        self.assertLessEqual(s["count_error"], .02)
        self.assertEqual(s["false_candles"], 0)
        # Never merged: no candle wider than max_candle_width_pitch x pitch.
        self.assertLessEqual(r["bars"]["max_width_pitch"], Policy().max_candle_width_pitch)

    def test_wide_blob_split_at_wick_columns(self):
        # Three touching 3-px candles with their wicks at the centre columns: one blob of 9 columns, pitch 3.
        comp = [(x, y) for x in range(9) for y in range(10, 20)]
        comp += [(x, y) for x in (1, 4, 7) for y in range(4, 10)]
        pieces = D._split_component(comp, 3.0, Policy())
        self.assertEqual([[c[0] for c in cols] for cols, _ in pieces], [[0, 1, 2], [3, 4, 5], [6, 7, 8]])
        self.assertTrue(all(split for _, split in pieces))

    def test_harmonic_pitch_resolved(self):
        # An edge train every 6 px also has power at 3 and 2 px: the pitch is 6.
        ink = {(x, y): 0 for k in range(60) for x in (6*k, 6*k+1, 6*k+2) for y in range(10, 10+(k % 5)+3)}
        est = D.bar_pitch(ink, (0, 0, 400, 40))
        self.assertAlmostEqual(est["pitch"], 6.0, delta=.1)

    def test_deterministic(self):
        path, truth = chart("det", 200, {"theme": "light", "width": 900, **FULL})
        a, b = run(path, truth), run(path, truth)
        self.assertEqual([c["pixels"] for c in a["candles"]], [c["pixels"] for c in b["candles"]])
        self.assertEqual(a["checks"], b["checks"])


class ObjectRejection(unittest.TestCase):
    def test_header_legend_buttons_lines_give_no_candle(self):
        for theme in ("dark", "light"):
            with self.subTest(theme=theme):
                path, truth = chart(f"full_{theme}", 260, {"theme": theme, "width": 1100, **FULL})
                r = run(path, truth)
                s = SR.score_extraction(r["candles"], truth)
                self.assertEqual(s["false_candles"], 0)
                self.assertEqual(s["count_error"], 0)
                tol = 2*truth["price_resolution"]
                self.assertAlmostEqual(max(c["high"] for c in r["candles"]), truth["high_tag"], delta=tol)
                self.assertAlmostEqual(min(c["low"] for c in r["candles"]), truth["low_tag"], delta=tol)
                kinds = {x["kind"] for x in r["rejected"]}
                self.assertTrue(kinds & {"glyph", "header", "isolated", "off_series"}, kinds)
                self.assertEqual(r["status"], "OK", r["reasons"])

    def test_header_text_above_series_rejected(self):
        # Header text in the candle colours above the series' highest high (header_gap) is never a candle.
        path, truth = chart("hdr", 150, {"theme": "dark", "width": 800, "header": True, "legend": True})
        r = run(path, truth)
        top = min(b["y_high"] for b in truth["bars"])
        self.assertTrue(all(c["pixels"]["high"] >= top-1 for c in r["candles"]))
        header = [o["box"] for o in truth["objects"] if o["kind"] in ("header", "legend")]
        for c in r["candles"]:
            for hx0, hy0, hx1, hy1 in header:
                inside = hx0 <= c["x"] <= hx1 and hy0 <= c["pixels"]["high"] <= hy1
                self.assertFalse(inside, (c["x_range"], c["pixels"]))

    def test_candle_coloured_tag_touching_the_pane_side(self):
        from PIL import ImageDraw
        path, truth = chart("tagbox", 150, {"theme": "dark", "width": 800})
        from PIL import Image
        with Image.open(path) as im:
            im = im.convert("RGB")
        draw = ImageDraw.Draw(im)
        x1 = truth["plot"][2]
        y = (truth["plot"][1]+truth["plot"][3])//2
        draw.rectangle((x1-45, y-9, x1, y+9), fill=tuple(truth["colours"][0]))     # a filled label inside the pane
        draw.text((x1-40, y-6), "88.8", fill=(255, 255, 255))
        tagged = os.path.join(_TMP, "tagbox_drawn.png")
        im.save(tagged)
        r = run(tagged, truth)
        self.assertIn("tag", {x["kind"] for x in r["rejected"]})
        s = SR.score_extraction(r["candles"], truth)
        self.assertEqual(s["false_candles"], 0)

    def test_glyph_stroke_pattern(self):
        ring = [(x, y) for x in range(10) for y in range(16)                                             # an "0"
                if (x in (0, 1, 8, 9) and 2 <= y <= 13) or (y in (0, 1, 14, 15) and 2 <= x <= 7)]
        why = D._classify_component(ring, (0, 0, 200, 100), 3.0, Policy())
        self.assertEqual(why[0], "glyph")
        candle = [(x, y) for x in range(3) for y in range(5, 15)]+[(1, y) for y in range(0, 20)]
        self.assertIsNone(D._classify_component(candle, (0, 0, 200, 100), 3.0, Policy()))

    def test_line_crossing_a_candle_is_joined(self):
        path, truth = chart("lines", 300, {"theme": "dark", "width": 1200, "lines": True, "last_label": True})
        r = run(path, truth)
        s = SR.score_extraction(r["candles"], truth)
        # A wick tip wholly under a drawn line cannot be seen; every other bar keeps its exact high / low.
        self.assertGreaterEqual(s["price_ok"], .99*s["truth"], s["price_misses"])
        self.assertEqual(s["count_error"], 0)


class SanityChecks(unittest.TestCase):
    def setUp(self):
        self.path, self.truth = chart("sane", 220, {"theme": "dark", "width": 1000, **FULL})

    def test_ok_when_everything_agrees(self):
        r = run(self.path, self.truth)
        self.assertEqual(r["status"], "OK", r["reasons"])
        for cid in ("X1-PITCH", "X1-MIN-CANDLES", "X1-BARS", "X1-HIGH-TAG", "X1-LOW-TAG", "X1-LAST-IN-RANGE",
                    "X1-LAST-CANDLE"):
            self.assertEqual(status(r, cid), "PASS", cid)
        self.assertEqual(r["tags"]["last"]["source"], "PIXELS")     # the label read from the axis strip

    def test_high_tag_disagrees_fails(self):
        res = self.truth["price_resolution"]
        r = run(self.path, self.truth, tags={"high": self.truth["high_tag"]+5*res, "low": self.truth["low_tag"]})
        self.assertEqual(r["status"], "FAILED")
        self.assertEqual(status(r, "X1-HIGH-TAG"), "FAIL")
        self.assertTrue(any(x.startswith("X1-HIGH-TAG") for x in r["reasons"]))

    def test_last_price_off_the_last_candle_fails(self):
        far = self.truth["high_tag"]+40*self.truth["price_resolution"]
        r = run(self.path, self.truth, last_price=far)
        self.assertEqual(status(r, "X1-LAST-IN-RANGE"), "FAIL")
        self.assertEqual(status(r, "X1-LAST-CANDLE"), "FAIL")
        self.assertEqual(r["status"], "FAILED")
        # The latest bar not known to be on screen: that check is not made (never guessed).
        r = run(self.path, self.truth, latest_shown=None)
        self.assertEqual(status(r, "X1-LAST-CANDLE"), "NOT_CHECKED")

    def test_bar_count_against_pitch_fails_when_bars_are_missing(self):
        from PIL import Image, ImageDraw
        with Image.open(self.path) as im:
            im = im.convert("RGB")
        bars = self.truth["bars"]
        a, b = bars[60]["x"]-1, bars[90]["x"]+1         # bars hidden (a panel over the chart): 14 % of the bars
        ImageDraw.Draw(im).rectangle((a, self.truth["plot"][1], b, self.truth["plot"][3]), fill=SR.THEMES["dark"]["bg"])
        holed = os.path.join(_TMP, "holed.png")
        im.save(holed)
        r = run(holed, self.truth)
        self.assertEqual(status(r, "X1-BARS"), "FAIL")
        self.assertEqual(r["status"], "FAILED")

    def test_no_tesseract_reports_not_checked(self):
        with mock.patch("golden_extract.ocr_available", return_value=False):
            r = run(self.path, self.truth, tags=None, ocr=True)
        self.assertEqual(status(r, "X1-HIGH-TAG"), "NOT_CHECKED")
        self.assertIn("tesseract is not installed", next(c["detail"] for c in r["checks"] if c["id"] == "X1-HIGH-TAG"))
        self.assertEqual(r["status"], "OK")

    def test_ocr_words_give_the_tags(self):
        res = self.truth["price_resolution"]
        hi = self.truth["high_tag"]
        y = self.truth["price_axis"][0][1]+(self.truth["price_axis"][0][0]-hi)/res
        words = [{"text": "High", "conf": 95, "box": (900, y-6, 930, y+6)},
                 {"text": f"{hi:,.2f}", "conf": 95, "box": (935, y-6, 990, y+6)}]
        r = run(self.path, self.truth, tags=None, ocr=True, words=words)
        self.assertEqual(r["tags"]["high"]["source"], "OCR")
        self.assertEqual(status(r, "X1-HIGH-TAG"), "PASS")
        self.assertEqual(status(r, "X1-LOW-TAG"), "NOT_CHECKED")
        # A misread value drawn far from its own row is not used.
        words[1]["text"] = f"{hi*1.5:,.2f}"
        r = run(self.path, self.truth, tags=None, ocr=True, words=words)
        self.assertIsNone(r["tags"]["high"])

    def test_empty_pane_is_a_failed_result_not_an_exception(self):
        from PIL import Image
        blank = os.path.join(_TMP, "blank.png")
        Image.new("RGB", (400, 300), (19, 23, 34)).save(blank)
        r = D.extract_candles(blank, [10, 10, 380, 280], [[10, 270], [20, 140], [30, 10]],
                              colours=[[8, 153, 129], [242, 54, 69]], ocr=False)
        self.assertEqual(r["status"], "FAILED")
        self.assertEqual(r["candles"], [])

    def test_edges_flag_a_cut_off_series(self):
        bars = SR.random_walk(160, seed=5, start=500.0)
        image, truth = SR.render(bars, {"theme": "dark", "width": 900, "seed": 5})
        cut = os.path.join(_TMP, "cut.png")
        image.save(cut)
        plot = list(truth["plot"])
        plot[1] = min(b["y_high"] for b in truth["bars"])+6          # the pane top cuts the highest candles
        r = D.extract_candles(cut, plot, truth["price_axis"], ocr=False)
        self.assertTrue(r["edges"]["top_clipped"])
        self.assertFalse(run(cut, truth)["edges"]["top_clipped"])


class ProofAndContract(unittest.TestCase):
    def test_proof_image_outlines_every_candle(self):
        from PIL import Image
        path, truth = chart("proof", 150, {"theme": "dark", "width": 1700, **FULL})
        r = run(path, truth)
        out = os.path.join(_TMP, "proof.png")
        info = D.extraction_proof(path, r, out)
        with Image.open(out) as im:
            im = im.convert("RGB")
            self.assertEqual(info["scale"], 1)
            self.assertGreater(im.height, truth["style"]["height"])          # the caption strip below
            for c in r["candles"][:20]:
                self.assertEqual(im.getpixel((c["x_range"][0], c["pixels"]["high"])), (255, 215, 0))
        # Small images are scaled up by a whole factor.
        small, st = chart("proof_small", 100, {"theme": "light", "width": 700})
        info = D.extraction_proof(small, run(small, st), os.path.join(_TMP, "proof_small.png"))
        self.assertEqual(info["scale"], 3)

    def test_digitize_contract_kept(self):
        path, truth = chart("contract", 150, {"theme": "dark", "width": 900})
        old = D.digitize(path, truth["plot"], truth["price_axis"])
        new = run(path, truth)
        for key in ("candles", "colours", "bull_colour", "median_width", "price_resolution", "note"):
            self.assertIn(key, old)
            self.assertIn(key, new)
        for key in ("x", "x_range", "pixels", "open", "high", "low", "close", "rising", "approximate", "split"):
            self.assertIn(key, new["candles"][0])
        self.assertFalse(any(k.startswith("_") for c in new["candles"] for k in c))

    def test_teal_candles_found_by_hue(self):
        from collections import Counter
        bins = Counter({(24, 88, 88): 50, (24, 40, 104): 80, (216, 56, 72): 40})      # teal, navy tag, red
        self.assertEqual(D._hue_colour(bins, *D._GREEN_HUES), (24, 88, 88))
        self.assertEqual(D._hue_colour(bins, *D._RED_HUES), (216, 56, 72))

    def test_policy_validation(self):
        for bad in ({"max_candle_width_pitch": .9}, {"extract_min_pitch_px": 1}, {"header_gap": -1},
                    {"extract_bar_count_tolerance": 0}, {"extract_price_tolerance_px": 0}, {"extract_glyph_share": 0},
                    {"extract_link_bars": .5}, {"extract_hue_diff": 0}, {"extract_min_candles": 1}):
            with self.subTest(**bad), self.assertRaises(ValueError):
                Policy(**bad)


class T2AccuracyByStyle(unittest.TestCase):
    """T2 on seeded synthetic charts: count within 2 %, every high / low within 2 x price resolution, zero candles from
    text / tags / buttons, last candle = last-price label. JPEG blurs 1-px wicks and OHLC ticks touch at small pitch:
    those styles have the looser bounds listed (OPEN_QUESTIONS default; measured, not tuned)."""
    STYLES = {"dark": ({"theme": "dark"}, .02, .98), "light": ({"theme": "light"}, .02, .98),
              "dark_full": ({"theme": "dark", **FULL}, .02, .98), "light_full": ({"theme": "light", **FULL}, .02, .98),
              "ohlc_full": ({"theme": "dark", "kind": "ohlc", **FULL}, .05, .9),
              "jpeg_full": ({"theme": "dark", "jpeg": True, **FULL}, .02, .6)}

    def test_accuracy(self):
        for name, (style, count_tol, price_share) in self.STYLES.items():
            for width, n in ((900, 200), (1600, 450)):
                with self.subTest(style=name, width=width):
                    path, truth = chart(f"t2_{name}", n, {**style, "width": width}, seed=width % 97)
                    s = SR.score_extraction(run(path, truth)["candles"], truth)
                    self.assertLessEqual(s["count_error"], count_tol, s)
                    self.assertGreaterEqual(s["price_ok"], price_share*s["matched"], s)
                    # OHLC ticks and JPEG-widened bodies can make one bar look like two touching ones (a duplicate,
                    # never a text / tag / button object: those are checked in ObjectRejection): at most 1 %.
                    spare = 0 if name in ("dark", "light", "dark_full", "light_full") else n // 100
                    self.assertLessEqual(s["false_candles"], spare, s)
                    if "jpeg" not in name:  # a JPEG-widened last bar can be cut in two (open question, default: as is)
                        self.assertTrue(s["last_ok"], s)


KEY = load("K-P12")


@unittest.skipUnless(KEY, REASON)
class PrivateScreenshots(unittest.TestCase):
    """K-X1 (extraction part) and the K-X3 edge on the owner's raw screenshots; inputs and expected values from the
    private key file only. Every image is also reported (candles, pitch, checks) and its proof image written to the
    key's proof_dir when AMW_P12_PROOFS is set."""

    @classmethod
    def setUpClass(cls):
        cls.results = {}
        base = root()
        for name, cfg in KEY["images"].items():
            src = base/KEY["raw_dir"]/name
            if not src.is_file():
                continue
            cls.results[name] = (src, D.extract_candles(src, cfg["plot"], cfg["price_axis"], axis_box=cfg.get("axis_box"),
                                                         last_price=cfg.get("last_price"),
                                                         latest_shown=cfg.get("latest_shown")))
        if os.environ.get("AMW_P12_PROOFS"):
            out = base/KEY["proof_dir"]
            out.mkdir(parents=True, exist_ok=True)
            for name, (src, r) in cls.results.items():
                D.extraction_proof(src, r, out/f"{os.path.splitext(name)[0]}_extract.png")

    def test_kx1_extraction(self):
        for name, exp in KEY["expected"].items():
            if "max" not in exp:
                continue
            with self.subTest(image=name):
                src, r = self.results[name]
                cs = r["candles"]
                self.assertEqual(r["status"], exp["status"], r["reasons"])
                self.assertAlmostEqual(max(c["high"] for c in cs), exp["max"], delta=exp["level_tolerance"])
                self.assertAlmostEqual(min(c["low"] for c in cs), exp["min"], delta=exp["level_tolerance"])
                hx0, hy0, hx1, hy1 = exp["header_box"]
                for c in cs:
                    self.assertFalse(c["x_range"][1] >= hx0 and c["x_range"][0] <= hx1 and c["pixels"]["high"] <= hy1,
                                     ("candle in the header", c["x_range"], c["pixels"]))
                dev = abs(len(cs)-r["bars"]["expected_from_span"])/r["bars"]["expected_from_span"]
                self.assertLessEqual(dev, exp["bar_count_tolerance"])

    def test_kx3_edge(self):
        for name, exp in KEY["expected"].items():
            if "top_clipped" in exp:
                with self.subTest(image=name):
                    self.assertEqual(self.results[name][1]["edges"]["top_clipped"], exp["top_clipped"])

    def test_report_every_image(self):
        for name, (_, r) in self.results.items():
            with self.subTest(image=name):
                self.assertIsNotNone(r["pitch"])
                self.assertGreaterEqual(len(r["candles"]), Policy().extract_min_candles)
                fails = [c["id"] for c in r["checks"] if c["status"] == "FAIL"]
                print(f"\n  {name}: {r['status']} candles {len(r['candles'])} pitch {r['pitch']['pitch']} FAIL {fails}")


if __name__ == "__main__":
    unittest.main()
