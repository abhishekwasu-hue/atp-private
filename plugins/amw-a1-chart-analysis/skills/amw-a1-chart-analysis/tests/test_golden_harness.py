"""Prompt 10/11 S1 golden harness on made-up neutral data (CI): GT1 selection, GT2 loader, GT3 extraction (synthetic
printed charts), GT4 scoring, GT5 scoreboard, RP replay, CP2 deciding level, RG gate, NX nearest example.
No book image, expected file, price or text is used here; the private answer keys are in test_golden_keys.py."""
import json
import math
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import ew_decide as CD  # noqa: E402
import golden_board as GB  # noqa: E402
import golden_cases as GC  # noqa: E402
import golden_extract as GX  # noqa: E402
import golden_gate as RG  # noqa: E402
import golden_replay as RP  # noqa: E402
import golden_score as GS  # noqa: E402
from ew_types import Policy  # noqa: E402

try:
    import yaml  # noqa: F401
    HAVE_YAML = True
except ImportError:                                           # pragma: no cover
    HAVE_YAML = False

FONT = next((p for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                         "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf") if os.path.isfile(p)), None)


# ---- synthetic printed charts -------------------------------------------------------------------------------------

def made_up_series(n=30):
    """A neutral zig-zag price path (made-up numbers): bars as (open, high, low, close)."""
    pts = [10, 16, 13, 22, 19, 27, 21, 24, 15]
    path = []
    for a, b in zip(pts, pts[1:]):
        for k in range(4):
            path.append(a + (b - a) * (k + 1) / 4)
    bars, prev = [], pts[0]
    for c in path[:n]:
        o = prev
        bars.append((o, max(o, c) + .6, min(o, c) - .6, c))
        prev = c
    return bars


def draw_bar_chart(path, bars, *, lo=5.0, hi=30.0, size=(420, 300), pitch=12, log=False, annotate=False,
                   projected=False, grid=True, ticks_text=False):
    """Black OHLC bars on white, a dotted grid, optional coloured label, black trend line and a projected stroke.
    Returns (pixel(price) function, axis ticks [(price, y)])."""
    from PIL import Image, ImageDraw, ImageFont

    w, h = size
    top, bottom = 20, h - 30
    t = math.log if log else float

    def y(p):
        return bottom - (t(p) - t(lo)) * (bottom - top) / (t(hi) - t(lo))

    im = Image.new("RGB", size, (255, 255, 255))
    d = ImageDraw.Draw(im)
    tick_values = [10, 15, 20, 25] if not log else [6, 10, 15, 25]
    if grid:
        for v in tick_values:
            for x in range(0, w - 60, 4):
                d.point((x, round(y(v))), fill=(150, 150, 150))
    for i, (o, hh, ll, c) in enumerate(bars):
        x = 15 + i * pitch
        d.line([(x, y(hh)), (x, y(ll))], fill=(0, 0, 0), width=2)
        d.line([(x - 4, y(o)), (x - 1, y(o))], fill=(0, 0, 0), width=2)
        d.line([(x + 1, y(c)), (x + 4, y(c))], fill=(0, 0, 0), width=2)
    if annotate:
        d.text((15 + 5 * pitch, y(25)), "(W)", fill=(0, 90, 200))
        d.line([(15 + 2 * pitch, y(8)), (15 + 20 * pitch, y(12))], fill=(0, 0, 0), width=1)
    if projected:
        x = 15 + len(bars) * pitch + 20
        d.line([(x, y(20)), (x, y(9))], fill=(0, 0, 0), width=2)
    if ticks_text and FONT:
        f = ImageFont.truetype(FONT, 14)
        for v in tick_values:
            d.text((w - 50, y(v) - 8), f"{v:.2f}", fill=(0, 0, 0), font=f)
    im.save(path)
    return y, [(float(v), y(v)) for v in tick_values]


class TmpDir(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


# ---- GT3 ----------------------------------------------------------------------------------------------------------

class AxisFit(unittest.TestCase):
    def test_linear_axis(self):
        got = GX.fit_axis([(10, 200), (20, 150), (30, 100), (40, 50)], Policy())
        self.assertTrue(got["ok"])
        self.assertEqual(got["scale"], "linear")
        self.assertAlmostEqual(got["price"](125), 25.0, places=6)

    def test_semilog_axis_is_detected(self):
        ticks = [(v, 300 - 80 * math.log(v / 50)) for v in (50, 75, 100, 125, 150, 200)]
        got = GX.fit_axis(ticks, Policy())
        self.assertEqual(got["scale"], "log")
        self.assertTrue(got["ok"])
        self.assertAlmostEqual(got["price"](300 - 80 * math.log(2)), 100.0, places=4)

    def test_a_misread_tick_is_dropped_not_fitted(self):
        got = GX.fit_axis([(10, 200), (20, 150), (80, 125), (30, 100), (40, 50)], Policy())
        self.assertTrue(got["ok"])
        self.assertEqual(got["dropped"], 1)
        self.assertNotIn((80.0, 125.0), got["ticks"])

    def test_too_few_ticks_fail(self):
        got = GX.fit_axis([(10, 200), (20, 150)], Policy())
        self.assertFalse(got["ok"])

    def test_decimal_comma(self):
        self.assertEqual(GX._value("89,00"), 89.0)
        self.assertEqual(GX._value("1,250"), 1250.0)
        self.assertIsNone(GX._value("Mar"))


class Extraction(TmpDir):
    def test_ohlc_bars_with_caller_ticks(self):
        bars = made_up_series()
        pix, ticks = draw_bar_chart(self.tmp / "c.png", bars)
        got = GX.extract(self.tmp / "c.png", axis_ticks=ticks, words=[])
        self.assertEqual(got["status"], GX.OK, got["reasons"])
        self.assertEqual(got["kind"], "OHLC")
        self.assertEqual(len(got["bars"]), len(bars))
        res = 25 / 250 * 2.5                                   # a couple of pixels of price
        for b, (o, hh, ll, c) in zip(got["bars"], bars):
            self.assertAlmostEqual(b["high"], hh, delta=res)
            self.assertAlmostEqual(b["low"], ll, delta=res)
            self.assertAlmostEqual(b["close"], c, delta=res)
        self.assertEqual([b["t"] for b in got["bars"]], list(range(len(bars))))

    def test_annotations_and_projected_path_are_not_bars(self):
        bars = made_up_series()
        _, ticks = draw_bar_chart(self.tmp / "c.png", bars, annotate=True, projected=True)
        got = GX.extract(self.tmp / "c.png", axis_ticks=ticks, words=[])
        self.assertEqual(got["status"], GX.OK, got["reasons"])
        self.assertEqual(len(got["bars"]), len(bars))         # the stroke without ticks is not a bar
        self.assertGreaterEqual(got["quality"]["printed_lines"], 1)

    def test_semilog_bar_chart(self):
        bars = made_up_series()
        _, ticks = draw_bar_chart(self.tmp / "c.png", bars, lo=5, hi=30, log=True)
        got = GX.extract(self.tmp / "c.png", axis_ticks=ticks, words=[])
        self.assertEqual(got["scale"], "log")
        self.assertAlmostEqual(max(b["high"] for b in got["bars"]), max(b[1] for b in bars), delta=.4)

    def test_line_chart_with_grid(self):
        from PIL import Image, ImageDraw

        im = Image.new("RGB", (400, 260), (255, 255, 255))
        d = ImageDraw.Draw(im)
        for x in range(0, 400, 20):
            d.line([(x, 0), (x, 259)], fill=(170, 170, 170))
        for y in range(0, 260, 20):
            d.line([(0, y), (399, y)], fill=(170, 170, 170))
        pts = [(10, 200), (90, 60), (150, 140), (260, 30), (330, 170), (390, 120)]
        d.line(pts, fill=(0, 0, 0), width=2)
        im.save(self.tmp / "l.png")
        got = GX.extract(self.tmp / "l.png", axis_ticks=[(0, 250), (50, 150), (100, 50)], words=[])
        self.assertEqual(got["kind"], "LINE")
        self.assertEqual(got["status"], GX.OK, got["reasons"])
        price = lambda y: (250 - y) / 2  # noqa: E731
        self.assertAlmostEqual(max(b["high"] for b in got["bars"]), price(30), delta=2)
        self.assertAlmostEqual(min(b["low"] for b in got["bars"]), price(200), delta=2)

    def test_blank_or_sparse_chart_fails_without_inventing_bars(self):
        from PIL import Image, ImageDraw

        Image.new("RGB", (300, 200), (255, 255, 255)).save(self.tmp / "b.png")
        got = GX.extract(self.tmp / "b.png", axis_ticks=[(0, 190), (10, 100), (20, 10)], words=[])
        self.assertEqual(got["status"], GX.FAILED)
        self.assertEqual(got["bars"], [])
        im = Image.new("RGB", (300, 200), (255, 255, 255))
        d = ImageDraw.Draw(im)
        for i in range(4):
            d.line([(20 + 30 * i, 50), (20 + 30 * i, 120)], fill=(0, 0, 0), width=2)
            d.line([(23 + 30 * i, 80), (26 + 30 * i, 80)], fill=(0, 0, 0), width=2)
        im.save(self.tmp / "s.png")
        got = GX.extract(self.tmp / "s.png", axis_ticks=[(0, 190), (10, 100), (20, 10)], words=[])
        self.assertEqual(got["status"], GX.FAILED)
        self.assertTrue(any(r.startswith("BARS") for r in got["reasons"]))
        self.assertLessEqual(len(got["bars"]), 4)

    def test_no_ocr_means_failure_not_a_guess(self):
        draw_bar_chart(self.tmp / "c.png", made_up_series())
        with mock.patch.object(GX, "ocr_available", return_value=False):
            got = GX.extract(self.tmp / "c.png")
        self.assertEqual(got["status"], GX.FAILED)
        self.assertTrue(got["reasons"][0].startswith("OCR_UNAVAILABLE"))

    def test_shape_mode_normalised(self):
        from PIL import Image, ImageDraw

        im = Image.new("RGB", (300, 200), (255, 255, 255))
        ImageDraw.Draw(im).line([(10, 190), (80, 60), (130, 120), (220, 10), (290, 100)], fill=(0, 0, 0), width=2)
        im.save(self.tmp / "d.png")
        got = GX.extract(self.tmp / "d.png", shape=True, words=[])
        self.assertEqual(got["scale"], "normalised")
        self.assertTrue(all(0 <= b["low"] <= b["high"] <= 1 for b in got["bars"]))

    def test_transparent_and_negative_prints_load_on_white(self):
        from PIL import Image, ImageDraw

        im = Image.new("RGBA", (60, 40), (0, 0, 0, 0))
        ImageDraw.Draw(im).line([(5, 30), (50, 10)], fill=(0, 0, 0, 255), width=2)
        im.save(self.tmp / "t.png")
        rgb = GX.load(self.tmp / "t.png")
        self.assertEqual(rgb.getpixel((2, 2)), (255, 255, 255))
        Image.new("RGB", (60, 40), (0, 0, 0)).save(self.tmp / "n.png")
        self.assertEqual(GX.load(self.tmp / "n.png").getpixel((2, 2)), (255, 255, 255))

    def test_masks_drop_specks_and_grid(self):
        ink = {(5, 5), (40, 40), (40, 41), (40, 42), (40, 43), (40, 44), (41, 44)}
        kept, dropped = GX.drop_specks(ink, 4)
        self.assertNotIn((5, 5), kept)
        self.assertIn((40, 42), kept)
        self.assertEqual(dropped, 1)
        line = {(x, 10) for x in range(0, 30)}
        stem = {(15, y) for y in range(0, 25)}
        out, n = GX.strip_thin_lines(line | stem, 7)
        self.assertEqual(n, 2)                                # the line, cut at the stem into two pieces
        self.assertTrue(stem <= out)

    @unittest.skipUnless(GX.ocr_available() and FONT, "tesseract / a TrueType font not installed")
    def test_axis_read_by_ocr(self):
        bars = made_up_series()
        _, ticks = draw_bar_chart(self.tmp / "c.png", bars, ticks_text=True)
        got = GX.extract(self.tmp / "c.png")
        self.assertEqual(got["status"], GX.OK, got["reasons"])
        self.assertGreaterEqual(len(got["axis"]["ticks"]), 3)
        self.assertAlmostEqual(max(b["high"] for b in got["bars"]), max(b[1] for b in bars), delta=.4)


# ---- GT1 / GT2 ----------------------------------------------------------------------------------------------------

MADE_UP_INDEX = """# made-up index
## A. Book one
| class | figure | file | what it shows | concepts |
|---|---|---|---|---|
| G | 1-1 | A/G_a.png | made-up | zigzag |
| D | 1-2 | A/D_b.png | made-up | impulse |
| H | 1-3 | A/H_c.png | made-up | history |
| X | 1-4 | A/X_d.png | made-up | cycles |
## B. Book two
### Case one
| figure | file | page | what it shows | tags |
|---|---|---|---|---|
| 1.1 | B/F1.jpg | p1 | made-up | double-zigzag,wave-labeling |
| 1.2 | B/F2.jpg | p2 | made-up | long-entry,stop-placement |
| 1.3 | B/F3.jpg | p3 | made-up | trade-management,wave-labeling |
| 1.4 | B/F4.jpg | p4 | made-up | exit-mark,trade-result |
### Pages without a detectable caption (full page crop)
| figure | file | page | what it shows | tags |
|---|---|---|---|---|
| page | B/P9.jpg | p9 | made-up | advert |
"""


class Selection(unittest.TestCase):
    def test_gt1_selection(self):
        sel = GC.select(GC.parse_index(MADE_UP_INDEX))
        self.assertEqual([c["figure"] for c in sel["scored"]], ["1-1", "1.1", "1.3"])
        self.assertEqual([c["figure"] for c in sel["shape"]], ["1-2"])
        self.assertEqual([c["figure"] for c in sel["excluded"]], ["1-3", "1-4"])
        self.assertEqual([c["figure"] for c in sel["kept"]], ["1.2", "1.4", "page"])

    def test_trade_sequences_in_book_order(self):
        seqs = GC.trade_sequences(GC.parse_index(MADE_UP_INDEX))
        self.assertEqual(len(seqs), 1)
        self.assertEqual([s["figure"] for s in seqs[0]["steps"]], ["1.1", "1.2", "1.3", "1.4"])

    def test_no_data_dir_means_empty(self):
        with mock.patch.dict(os.environ, {"AMW_GOLDEN_DIR": "", "AMW_TRADE_DATA": ""}):
            self.assertIsNone(GC.golden_dir())
            self.assertEqual(GC.load_cases(), [])


class ExpectedSchema(unittest.TestCase):
    RAW = {"unreviewed": True, "case_type": "golden",
           "source": {"book": "BookOne", "figure": "9-9", "file": "A/G_a.png", "index_class": "G"},
           "instrument": "made-up copper", "scale": "arithmetic",
           "labels": [{"label": "(W)", "degree": "paren", "approx_x_fraction": .2, "price": 50, "price_tol": 1},
                      {"label": "[iii]", "degree": "lower", "approx_x_fraction": .5, "price": None},
                      {"label": "B or 2", "degree": "plain", "approx_x_fraction": .7, "price": 40, "price_tol": 0}],
           "patterns": [{"pattern": "double zigzag", "position": "(W)-(X)-(Y)"}],
           "alternates": ["A or 1", {"pattern": "expanded flat", "note": "made-up"}],
           "key_levels": [{"level": 50, "what": "start"}], "ratios": [], "open_points": ["made-up"]}

    def test_normalise(self):
        e = GC.normalise(self.RAW)
        self.assertEqual([lb["base"] for lb in e["labels"]], ["W", "3", "B"])
        self.assertEqual(e["patterns"][0]["key"], "double_zigzag")
        self.assertEqual(e["alternates"][1]["key"], "flat")
        self.assertEqual(e["key_levels"][0]["level"], 50.0)
        self.assertTrue(e["unreviewed"])
        self.assertIsNone(e["labels"][1]["price"])

    def test_pattern_keys(self):
        for name, key in (("expanded flat", "flat"), ("contracting triangle", "triangle"), ("ending diagonal", "ending"),
                          ("leading diagonal", "leading"), ("impulse", "impulse"), ("zigzag", "zigzag"),
                          ("double three", "double_three"), ("truncated fifth", "impulse"), ("note", None)):
            self.assertEqual(GC.pattern_key(name), key, name)

    @unittest.skipUnless(HAVE_YAML, "PyYAML not installed")
    def test_load_expected_from_a_folder(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            (tmp / "expected").mkdir()
            (tmp / "INDEX.md").write_text(MADE_UP_INDEX)
            (tmp / "expected" / "G_a.yaml").write_text(yaml.safe_dump(self.RAW))
            self.assertEqual(GC.load_expected("G_a", tmp)["figure"], "9-9")
            self.assertIsNone(GC.load_expected("missing", tmp))
        finally:
            shutil.rmtree(tmp)


# ---- GT4 ----------------------------------------------------------------------------------------------------------

def fake_extraction(n=20, width=200):
    bars = [{"t": i, "x": 10 + 9 * i, "open": 10 + i, "high": 11 + i, "low": 9 + i, "close": 10 + i}
            for i in range(n)]
    return {"status": GX.OK, "bars": bars, "image_size": [width, 100], "quality": {"bars": n}, "reasons": [],
            "axis": {"a": 100, "b": -2}, "scale": "linear", "box": [0, 0, width - 1, 99]}


def count(pattern, anchors, **kw):
    return dict({"pattern": pattern, "anchors": [(t, p, t) for t, p in anchors], "weight": 50, "direction": 1}, **kw)


def expected(labels, patterns, alternates=(), case_type="golden"):
    return GC.normalise({"case_type": case_type, "labels": labels, "patterns": [{"pattern": p} for p in patterns],
                         "alternates": list(alternates), "key_levels": [{"level": 21.0, "what": "a"}]})


class Scoring(unittest.TestCase):
    LABELS = [{"label": "A", "degree": "d1", "approx_x_fraction": (10 + 9 * 5) / 200, "price": 16, "price_tol": .5},
              {"label": "B", "degree": "d1", "approx_x_fraction": (10 + 9 * 8) / 200, "price": 18, "price_tol": .5},
              {"label": "C", "degree": "d1", "approx_x_fraction": (10 + 9 * 12) / 200, "price": 22, "price_tol": .5}]
    ZZ = count("zigzag", [(1, 11), (5, 16), (8, 18), (12, 22)])

    def test_primary_match_full_labels(self):
        rep = {"primary": self.ZZ, "alternate": None, "ranked": [self.ZZ], "levels": [{"price": 21.0}]}
        s = GS.score_case(expected(self.LABELS, ["zigzag"]), fake_extraction(), rep)
        self.assertEqual(s["form"], GS.PRIMARY_MATCH)
        self.assertEqual(s["label_pct"], 100.0)
        self.assertIsNone(s["reason"])
        self.assertEqual(s["key_levels"]["reproduced"], 1)

    def test_label_outside_x_tolerance_is_missed(self):
        far = count("zigzag", [(1, 11), (5, 16), (8, 18), (19, 22)])
        rep = {"primary": far, "ranked": [far]}
        s = GS.score_case(expected(self.LABELS, ["zigzag"]), fake_extraction(), rep)
        self.assertAlmostEqual(s["label_pct"], 66.7)
        self.assertEqual(s["reason"], "ENGINE")
        self.assertEqual([m["base"] for m in s["missed"]], ["C"])

    def test_alt_match(self):
        imp = count("impulse", [(0, 10), (2, 12), (3, 11), (6, 16), (7, 15), (12, 22)])
        rep = {"primary": imp, "alternate": self.ZZ, "ranked": [imp, self.ZZ]}
        s = GS.score_case(expected(self.LABELS, ["zigzag"]), fake_extraction(), rep)
        self.assertEqual((s["form"], s["reason"]), (GS.ALT_MATCH, "ALTERNATE"))

    def test_miss_reasons(self):
        tri = count("triangle", [(0, 10), (2, 14), (4, 11), (6, 13), (8, 12), (10, 12.5)])
        rep = {"primary": tri, "ranked": [tri]}
        s = GS.score_case(expected(self.LABELS, ["zigzag"]), fake_extraction(), rep)
        self.assertEqual((s["form"], s["reason"]), (GS.MISS, "ENGINE"))
        s = GS.score_case(expected([dict(self.LABELS[0], label="A or 1")] + self.LABELS[1:], ["zigzag"]),
                          fake_extraction(), rep)
        self.assertEqual(s["reason"], "BOOK-AMBIGUOUS")
        s = GS.score_case(expected(self.LABELS, ["zigzag"]), {"status": GX.FAILED, "reasons": ["AXIS"]}, None)
        self.assertEqual(s["reason"], "EXTRACTION")

    def test_degree_reason(self):
        labels = self.LABELS + [{"label": "(A)", "degree": "d2", "approx_x_fraction": (10 + 9 * 2) / 200, "price": 13},
                                {"label": "(B)", "degree": "d2", "approx_x_fraction": (10 + 9 * 3) / 200, "price": 12},
                                {"label": "(C)", "degree": "d2", "approx_x_fraction": (10 + 9 * 4) / 200, "price": 14}]
        small = count("zigzag", [(1, 11), (2, 13), (3, 12), (4, 14)])
        rep = {"primary": small, "ranked": [small]}
        s = GS.score_case(expected(labels, ["zigzag"]), fake_extraction(), rep)
        self.assertEqual(s["reason"], "DEGREE")

    def test_discard_of_a_book_count_is_reported(self):
        tri = count("triangle", [(0, 10), (2, 14), (4, 11), (6, 13), (8, 12), (10, 12.5)])
        rep = {"primary": tri, "ranked": [tri],
               "rejected_counts": [{"pattern": "zigzag", "anchors": [11, 16, 18, 22], "failed_ids": ["Z-R9"]}]}
        s = GS.score_case(expected(self.LABELS, ["zigzag"]), fake_extraction(), rep)
        self.assertEqual(s["discards"][0]["rule_ids"], ["Z-R9"])

    def test_unit_factor(self):
        e = expected([dict(lb, price=lb["price"] / 100, price_tol=.005) for lb in self.LABELS], ["zigzag"])
        e["key_levels"] = []
        self.assertEqual(GS.unit_factor(e, fake_extraction()["bars"]), 100.0)
        rep = {"primary": self.ZZ, "ranked": [self.ZZ]}
        self.assertEqual(GS.score_case(e, fake_extraction(), rep)["label_pct"], 100.0)

    def test_shape_label_order(self):
        e = expected(self.LABELS, ["zigzag"], case_type="shape")
        self.assertTrue(GS.label_order_ok(e, self.ZZ))
        self.assertFalse(GS.label_order_ok(e, count("impulse", [(0, 1), (1, 2), (2, 1.5)])))


# ---- GT5 ----------------------------------------------------------------------------------------------------------

class Scoreboard(TmpDir):
    def results(self):
        rows = []
        for i, (form, reason) in enumerate([(GS.PRIMARY_MATCH, None), (GS.ALT_MATCH, "ALTERNATE"), (GS.MISS, "ENGINE")]):
            case = {"stem": f"s{i}", "book": "BookOne", "figure": str(i), "class": "G", "selection": "scored",
                    "group": None, "file": "x.png"}
            score = {"form": form, "reason": reason, "label_pct": 50.0 * i, "expected_patterns": ["zigzag"],
                     "key_levels": None, "discards": [], "engine_primary": "zigzag", "engine_alternate": None}
            rows.append({"case": case, "expected": {"unreviewed": True}, "score": score,
                         "extraction": {"status": GX.OK, "quality": {"bars": 30}, "reasons": []}, "report": None})
        return rows

    def test_totals_markdown_marathi_json(self):
        board = GB.build(self.results(), "0.0.0")
        o = board["totals"]["overall"]
        self.assertEqual((o["cases"], o["PRIMARY_MATCH"], o["ALT_MATCH"], o["MISS"]), (3, 1, 1, 1))
        self.assertEqual(board["totals"]["pattern"]["zigzag"]["cases"], 3)
        self.assertEqual(board["totals"]["reason"], {"ALTERNATE": 1, "ENGINE": 1})
        GB.write(board, self.tmp, pngs=False)
        self.assertIn("PRIMARY_MATCH", (self.tmp / "SCOREBOARD.md").read_text())
        self.assertEqual(json.loads((self.tmp / "scoreboard.json").read_text())["version"], "0.0.0")
        mr = (self.tmp / "REPORT_mr.md").read_text()
        self.assertIn("| PRIMARY_MATCH | 1 |", mr)
        self.assertTrue(all(ln.startswith(("|", "#")) or not ln.strip() for ln in mr.splitlines()))  # tables only


# ---- RP -----------------------------------------------------------------------------------------------------------

def step_result(engine, book_labels=None, book_pattern=None, inv=None, closes=(), deciding=None):
    exp = None
    if book_labels is not None:
        exp = expected([{"label": lb, "degree": "d", "approx_x_fraction": .1 * (k + 1)} for k, lb in
                        enumerate(book_labels)], [book_pattern])
    primary = {"pattern": engine, "anchors": [(0, 1.0, 0)], "direction": 1,
               "invalidation": {"price": inv} if inv is not None else None} if engine else None
    return {"expected": exp, "report": {"primary": primary, "deciding": deciding},
            "extraction": {"status": GX.OK, "bars": [{"close": c} for c in closes]}}


class Replay(unittest.TestCase):
    def run_seq(self, results):
        seq = {"case": "made-up", "steps": [{"figure": str(i), "stem": f"s{i}"} for i in range(len(results))]}
        it = {f"s{i}": r for i, r in enumerate(results)}
        return RP.replay_sequence(seq, runner=lambda c: it[c["stem"]])

    def test_same_step_relabel_and_match(self):
        out = self.run_seq([step_result("double_zigzag", ["W", "X", "Y"], "double zigzag"),
                            step_result("double_zigzag", ["W", "X", "Y", "1"], "double zigzag"),   # extension only
                            step_result("zigzag", ["A", "B", "C"], "zigzag",
                                        deciding={"deciding_level": {"price": 5.0}})])
        s = out["summary"]
        self.assertEqual((s["book_relabels"], s["relabels_agree"], s["match_pct"]), (1, 1, 100.0))
        self.assertEqual(s["relabels"][0]["engine"], "SAME_STEP")
        self.assertEqual(s["deciding_shown"], 1)
        self.assertTrue(s["reproduced"])

    def test_early_late_and_crossed_invalidation(self):
        out = self.run_seq([step_result("double_zigzag", ["W", "X", "Y"], "double zigzag", inv=10),
                            step_result("zigzag", None, closes=[11, 9.5], inv=8),
                            step_result("double_zigzag", ["A", "B", "C"], "zigzag")])
        r = out["summary"]["relabels"][0]
        self.assertEqual(r["engine"], "EARLY")
        self.assertTrue(r["invalidation_crossed_before"])
        out = self.run_seq([step_result("double_zigzag", ["W", "X", "Y"], "double zigzag"),
                            step_result("double_zigzag", ["A", "B", "C"], "zigzag"),
                            step_result("zigzag", None)])
        self.assertEqual(out["summary"]["late"], 1)

    def test_closed_bars_only_replay_reproduces_earlier_decisions(self):
        """The engine at a cutoff decides on the bars up to it only: the decision at bar k is the same whether the
        later bars exist or not, and a second run gives the same decision."""
        from ew_engine import run

        bars = [{"t": i, "open": o, "high": h, "low": lo, "close": c} for i, (o, h, lo, c) in
                enumerate(made_up_series(32))]
        for k in (16, 24, 31):
            a = run(bars, {"full_engine": False}, cutoff=k)
            b = run(bars[:k + 1], {"full_engine": False})
            self.assertEqual(RP._decision(a), RP._decision(b))
            self.assertEqual(RP._decision(a), RP._decision(run(bars, {"full_engine": False}, cutoff=k)))


# ---- CP2 ----------------------------------------------------------------------------------------------------------

class DecidingLevel(unittest.TestCase):
    def test_pending_levels_decide(self):
        p = count("zigzag", [(0, 10), (3, 15), (5, 12)], weight=40,
                  invalidation={"price": 12.0}, confirmation={"price": 15.0})
        a = count("flat", [(0, 10), (3, 15), (5, 12)], weight=35, invalidation={"price": 9.0},
                  confirmation={"price": 16.0})
        v = CD.deciding(p, a, 13.0, Policy())
        self.assertEqual(v["feature"], CD.FEATURES[("flat", "zigzag")])
        d = v["deciding_level"]
        self.assertEqual((d["price"], d["selects"], d["break"]), (12.0, "alternate", "close below"))
        self.assertEqual(v["break_semantics"], "CLOSED_BAR")
        self.assertTrue(any(ln.startswith("| DECIDING LEVEL") for ln in CD.marathi_lines(v)))

    def test_passed_levels_and_margin(self):
        p = count("zigzag", [(0, 10)], weight=40, invalidation={"price": 12.0}, confirmation={"price": 11.0})
        a = count("flat", [(0, 10)], weight=35, invalidation={"price": 12.0})
        self.assertIsNone(CD.deciding(p, a, 13.0, Policy())["deciding_level"])     # both fall at 12; 11 passed
        self.assertIsNone(CD.deciding(p, dict(a, weight=10), 13.0, Policy()))     # beyond alternate_margin

    def test_feature_fallbacks_and_book_prior(self):
        self.assertIn("motive", CD.feature("impulse", "flat"))
        self.assertIn("origin", CD.feature("zigzag", "zigzag"))
        lib = [{"form_a": "zigzag", "form_b": "flat", "confirmed": "flat"},
               {"form_a": "flat", "form_b": "zigzag", "confirmed": "zigzag"}, {"form_a": "impulse", "form_b": "flat"}]
        bp = CD.book_prior("zigzag", "expanded_flat", lib)
        self.assertEqual((bp["cases"], bp["confirmed"]), (2, {"flat": 1, "zigzag": 1}))
        lib2 = [{"id": "P1", "form_1": {"form": "zigzag"}, "form_2": {"form": "expanded flat"},
                 "market_confirmed": {"form": "not decided"}}]
        bp = CD.book_prior("flat", "zigzag", lib2)
        self.assertEqual((bp["cases"], bp["confirmed"], bp["ids"]), (1, {}, ["P1"]))
        lib3 = [{"id": "B1", "form_a": "impulse", "form_b": "flat", "count": 22, "market_confirmed": {"form": "impulse"}},
                {"id": "B2", "form_a": "flat", "form_b": "impulse", "count": "x"}]
        bp = CD.book_prior("impulse", "flat", lib3)
        self.assertEqual((bp["cases"], bp["confirmed"], bp["ids"]), (23, {"impulse": 22}, ["B1", "B2"]))

    def test_engine_report_carries_the_pair_view(self):
        from ew_engine import run

        bars = [{"t": i, "open": o, "high": h, "low": lo, "close": c} for i, (o, h, lo, c) in
                enumerate(made_up_series(32))]
        out = run(bars, {"full_engine": False})
        self.assertIn("deciding", out)
        self.assertEqual(out["nearest_examples"], []) if GC.golden_dir() is None else None


# ---- RG -----------------------------------------------------------------------------------------------------------

class Gate(TmpDir):
    def board(self, p, a, m, pat=None):
        b = {"cases": p + a + m, "PRIMARY_MATCH": p, "ALT_MATCH": a, "MISS": m}
        return {"version": "x", "totals": {"overall": b, "pattern": {"zigzag": pat or b}}}

    def test_block_and_pass(self):
        pol = Policy()
        self.assertEqual(RG.delta(self.board(5, 2, 3), self.board(5, 2, 3), pol)["blocked"], [])
        d = RG.delta(self.board(3, 2, 5), self.board(5, 2, 3), pol)
        self.assertEqual(d["blocked"], ["overall", "pattern zigzag"])
        self.assertIn("BLOCK", RG.delta_markdown(d, pol))
        self.assertEqual(RG.delta(self.board(1, 1, 1), None, pol)["blocked"], [])

    def test_history_appends(self):
        board = {"version": "0.0.0", "totals": {"overall": {"cases": 1, "extraction_ok": 1, "extraction_failed": 0,
                                                           "PRIMARY_MATCH": 1, "ALT_MATCH": 0, "MISS": 0,
                                                           "label_pct_mean": 100.0}}}
        d = {"blocked": [], "baseline": None}
        RG.append_history(self.tmp / "HISTORY.md", RG.history_row(board, None, d, "run-1"))
        RG.append_history(self.tmp / "HISTORY.md", RG.history_row(board, None, d, "run-2"))
        text = (self.tmp / "HISTORY.md").read_text()
        self.assertEqual(text.count("| 0.0.0 |"), 2)
        self.assertEqual(text.count("# AMW A1 golden-set history"), 1)

    def test_part_b_candidates(self):
        board = {"cases": [{"scored": True, "reason": "ENGINE", "engine_primary": "flat", "stem": "s", "pattern": "zigzag",
                            "engine_alternate": None, "deciding_level": None},
                           {"scored": True, "reason": None, "engine_primary": "zigzag", "stem": "t", "pattern": "zigzag",
                            "engine_alternate": None, "deciding_level": None}]}
        replay = {"cases": [{"case": "c", "steps": [{"match": False, "figure": "1", "book": "zigzag",
                                                     "engine": "impulse", "deciding_level": {"price": 1.0}}]}]}
        got = RG.part_b(board, replay)
        self.assertEqual([(g["source"], g["form_a"], g["form_b"]) for g in got],
                         [("GT4", "zigzag", "flat"), ("RP", "zigzag", "impulse")])

    def test_gate_without_data_stops(self):
        with mock.patch.dict(os.environ, {"AMW_GOLDEN_DIR": "", "AMW_TRADE_DATA": ""}):
            self.assertEqual(RG.main(["--no-png"]), 2)


# ---- NX -----------------------------------------------------------------------------------------------------------

@unittest.skipUnless(HAVE_YAML, "PyYAML not installed")
class Nearest(TmpDir):
    def test_same_pattern_position_first_then_class(self):
        import golden_nearest as NX

        (self.tmp / "expected").mkdir()
        (self.tmp / "INDEX.md").write_text(MADE_UP_INDEX)
        files = {"a": ("triangle", "wave (4)", "made-up copper"), "b": ("triangle", "wave B", "made-up copper"),
                 "c": ("triangle", "wave (4)", "made-up index"), "d": ("zigzag", "wave (4)", "made-up copper"),
                 "e": ("triangle", "wave 4", "made-up index")}
        for stem, (pat, pos, inst) in files.items():
            (self.tmp / "expected" / f"{stem}.yaml").write_text(yaml.safe_dump(
                {"case_type": "golden", "source": {"book": "BookOne", "figure": stem, "file": f"A/{stem}.png"},
                 "instrument": inst, "patterns": [{"pattern": pat, "position": pos}]}))
        got = NX.nearest("contracting_triangle", "4", "commodity", base=self.tmp)
        self.assertEqual([g["stem"] for g in got], ["a", "c"])
        self.assertTrue(got[0]["position_match"] and got[0]["instrument_class_match"])
        self.assertIsNone(got[0]["image"])                    # no image file -> nothing attached
        self.assertEqual(NX.nearest("zigzag", None, None, base=self.tmp, exclude="d"), [])
        self.assertTrue(NX.marathi_lines(got)[1].startswith("## "))


class PolicyParams(unittest.TestCase):
    def test_new_parameters_validate(self):
        for bad in ({"alternate_margin": -1}, {"golden_x_tol": 0}, {"regression_tol": 1.5}, {"golden_min_bars": 1},
                    {"golden_ocr_conf": 101}, {"golden_tick_max_px": 0}):
            with self.assertRaises(ValueError, msg=bad):
                Policy(**bad)

    def test_version_constant_matches_the_release_string(self):
        import re

        import signals

        src = Path(signals.__file__).read_text()
        self.assertIn(f'"strategy_version":"{signals.STRATEGY_VERSION}"', src)
        self.assertTrue(re.match(r"^\d+\.\d+\.\d+$", signals.STRATEGY_VERSION))


if __name__ == "__main__":
    unittest.main()
