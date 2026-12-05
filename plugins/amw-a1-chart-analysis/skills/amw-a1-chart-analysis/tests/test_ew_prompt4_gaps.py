"""Prompt 4 gap items (audit of order 4): A1.4, A1.5, A3.6, B4-B7, C1, C3/F4, E3, E4, E5, F1-F3, F5.
Synthetic bars with made-up numbers (the expanded-flat shape of tests/fixtures/ka_bars.py, neutral pivots); private
data only through AMW_TRADE_DATA / AMW_KE_CSV (skipped when unset). Bar numbers only, no clock logic."""
from pathlib import Path
from types import SimpleNamespace
import os
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent / "fixtures"))

from ka_bars import bars as ka_bars
import ew_engine
from ew_types import HIGH, INSUFFICIENT, LOW, PASS, WARN, Policy

BULL = (45, 212, 160)                                       # ohlc_pipeline.candle_chart's rising-candle colour


def _ka_engine():
    if not hasattr(_ka_engine, "cache"):
        _ka_engine.cache = (ka_bars(), ew_engine.run(ka_bars(), {}))
    return _ka_engine.cache


def _wave_items(engine, rows, status=None):
    from ew_overlay import wave_items
    lo, hi = min(r["low"] for r in rows), max(r["high"] for r in rows)
    pad = (hi - lo) * .2
    return wave_items(engine, seen_times=[r["t"] for r in rows], price_lo=lo - pad, price_hi=hi + pad,
                      right=rows[-1]["t"], status=status)


class A1Forms(unittest.TestCase):
    """A1.4 flat B (and A) rarely a flat; A1.5 X usually a zigzag. Guides only (never a rule)."""

    def test_flat_a_or_b_that_is_a_flat_is_a_guide_warning(self):
        from ew_rules import evaluate
        prices = [100, 90, 99.5, 89]
        g = evaluate("flat", prices, forms=[None, "flat", None])["guides"]
        self.assertEqual(g["flat_B_not_flat"], WARN)
        self.assertEqual(g["flat_A_not_flat"], INSUFFICIENT)               # an unread leg is not evidence
        g = evaluate("flat", prices, forms=["expanded_flat", "zigzag", None])["guides"]
        self.assertEqual((g["flat_A_not_flat"], g["flat_B_not_flat"]), (WARN, PASS))
        out = evaluate("flat", prices, forms=["zigzag", "flat", None])
        self.assertNotIn("flat_B_not_flat", out["rules"])                  # a guide, never a rule
        self.assertNotEqual(out["status"], "FAIL")

    def test_x_usually_a_zigzag_is_a_guide_that_weights_the_ranking(self):
        from ew_likelihood import raw_weight
        from ew_rules import evaluate
        zz, flat = {"pattern": "zigzag", "status": "PASS"}, {"pattern": "flat", "status": "PASS"}
        tri = {"pattern": "contracting_triangle", "status": "PASS"}
        with_zz = evaluate("double_three", [0, -10, -6, -12], children=[flat, zz, tri])
        with_flat = evaluate("double_three", [0, -10, -6, -12], children=[flat, flat, tri])
        self.assertEqual(with_zz["guides"]["X_usually_zigzag"], PASS)
        self.assertEqual(with_flat["guides"]["X_usually_zigzag"], WARN)
        self.assertNotIn("X_usually_zigzag", with_flat["rules"])
        self.assertEqual(with_zz["rules"], with_flat["rules"])             # same rule verdicts: the guide only weights
        self.assertGreater(raw_weight(with_zz, Policy())[0], raw_weight(with_flat, Policy())[0])
        unread = evaluate("double_zigzag", [0, -10, -6, -12], forms=["zigzag", None, "zigzag"])
        self.assertEqual(unread["guides"]["X_usually_zigzag"], INSUFFICIENT)
        read = evaluate("double_zigzag", [0, -10, -6, -12], forms=["zigzag", "zigzag", "zigzag"])
        self.assertEqual(read["guides"]["X_usually_zigzag"], PASS)


class A3FlatC(unittest.TestCase):
    """A3.6: C relative to A by flat subtype (regular / expanded / running), both directions."""

    def g(self, c_end, subtype, sign=1, policy=None):
        from ew_guides import c_leg_guides
        p = [100 + sign * v for v in (0, 10, 1, 10 - c_end)]                 # c_end < 0: C beyond A's end
        return c_leg_guides(p, [None] * 4, None, sign, "flat", subtype, {}, policy)["flat_c_position"]["status"]

    def test_flat_c_position_per_subtype(self):
        for sign in (1, -1):
            self.assertEqual(self.g(-1, "regular_flat", sign), PASS)          # slightly beyond A's end
            self.assertEqual(self.g(.5, "regular_flat", sign), PASS)          # within .1 x A of it
            self.assertEqual(self.g(2, "regular_flat", sign), WARN)           # short of A's end by .2 x A
            self.assertEqual(self.g(-3, "expanded_flat", sign), PASS)
            self.assertEqual(self.g(2, "expanded_flat", sign), WARN)
            self.assertEqual(self.g(2, "running_flat", sign), PASS)
            self.assertEqual(self.g(-3, "running_flat", sign), WARN)
            self.assertEqual(self.g(-3, "flat_family_subtype_provisional", sign), INSUFFICIENT)
        self.assertEqual(self.g(2, "regular_flat", policy=Policy(flat_c_regular_tolerance=.3)), PASS)


class B4Relabel(unittest.TestCase):
    def test_relabel_in_the_marathi_report_chart_note_and_stale_grey(self):
        from advance_plans import engine_lines
        rows, e = _ka_engine()
        text = "\n".join(engine_lines("primary", e))
        last = e["relabels"][-1]
        self.assertIn("Wave count बदलला (relabel)", text)
        self.assertIn(f'{last["old"]["label"]} → {last["new"]["label"]}', text)
        self.assertIn("stale", text)
        self.assertIn(f'bar {last["trigger"]["bar_index"]}', text)
        self.assertIn("Stale count", text)
        items = _wave_items(e, rows)
        note = [i for i in items if str(i.get("label", "")).startswith("relabel: beyond")]
        self.assertEqual(len(note), 1)
        self.assertEqual(note[0]["style"], "Stale")
        stale_lines = [i for i in items if i.get("style") == "Stale" and i.get("shape") == "line"]
        self.assertTrue(stale_lines)
        self.assertTrue(all(i["projected"] and i["thin"] for i in stale_lines))   # grey, dashed, never a live line
        self.assertTrue(any(i.get("label") == "stale" for i in items))
        # a stale count's projections are never live targets: no drawn level comes from a stale count
        stale_prices = {round(lv["price"], 2) for st in e["stale"] for lv in st["levels"]}
        live_prices = {round(lv["price"], 2) for lv in e["levels"]}
        drawn = {round(i["points"][0][1], 2) for i in items if i.get("style") in ("Fib level",)}
        self.assertFalse(drawn & (stale_prices - live_prices))


class B5Setups(unittest.TestCase):
    def test_old_setups_frozen_and_invalidated_new_setups_fresh(self):
        _, e = _ka_engine()
        last = e["relabels"][-1]
        self.assertTrue(e["retired_setups"])                                 # never an empty pass
        for s in e["retired_setups"]:
            self.assertEqual(s["state"], "INVALIDATED")
            self.assertEqual(s["count"], last["old"]["label"])
            self.assertIn("invalidation_level", s)                           # frozen levels are kept
            self.assertEqual(s["frozen_at"]["bar_index"], last["bar_index"])
        self.assertTrue(e["setups"])
        for s in e["setups"]:
            self.assertEqual(s["count"], last["new"]["label"])               # built from the new count, not re-anchored
            self.assertEqual(s["armed_after_relabel"]["bar_index"], last["bar_index"])
            self.assertNotEqual(s["state"], "INVALIDATED")
        self.assertTrue(all(m["phase"] == "ARMED" for m in e["management"]))


class B6Coverage(unittest.TestCase):
    def rows(self, closes):
        return [{"t": i, "open": c, "high": c + .2, "low": c - .2, "close": c} for i, c in enumerate(closes)]

    def test_every_swing_after_the_last_anchor_is_a_pivot(self):
        from ew_pivots import after_anchor
        closes = [10, 12, 14, 16, 18, 20, 17, 15, 16, 14, 13, 13.5, 12.8]
        bars = [SimpleNamespace(**r) for r in self.rows(closes)]
        got = after_anchor(bars, 5, Policy(), anchor_kind=HIGH)
        self.assertEqual([(p.kind, round(p.price, 1)) for p in got],
                         [(LOW, 14.8), (HIGH, 16.2), (LOW, 12.8), (HIGH, 13.7), (LOW, 12.6)])
        self.assertEqual(got[-1].known, 12)                                  # the newest extreme: provisional, last bar
        self.assertTrue(all(p.known <= 12 for p in got))                      # closed bars only
        self.assertEqual(after_anchor(bars[:12], 5, Policy(), anchor_kind=HIGH)[-1].kind, HIGH)   # no look-ahead

    def test_engine_pivot_set_holds_range_extremes_and_post_anchor_swings(self):
        rows, e = _ka_engine()
        cov = e["pivot_coverage"]
        self.assertTrue(cov["holds_range"])
        self.assertTrue(cov["after_last_anchor"])
        keys = {(p["t"], p["kind"]) for p in cov["pivots"]}
        for p in cov["after_last_anchor"]:
            self.assertIn((p["t"], p["kind"]), keys)
            self.assertGreater(p["t"], e["primary"]["anchors"][-1][0])


def _ka_screenshot(tmp: Path, *, label_price=None):
    """The expanded-flat test bars drawn as a screenshot; optionally a filled last-price label box in the axis strip."""
    from PIL import Image, ImageDraw
    from ohlc_pipeline import candle_chart
    from overlay import price_mapping
    rows = ka_bars()
    src = tmp / "ka.png"
    spec = candle_chart([SimpleNamespace(**r) for r in rows], src, "K-A")
    x0, y0, x1, y1 = spec["plot"]
    axis_box = [x1 + 8, y0 - 10, x1 + 100, y1 + 10]
    if label_price is not None:
        px, _ = price_mapping(sorted(spec["price_axis"]))
        y = px(label_price)
        with Image.open(src) as im:
            im = im.convert("RGB")
            ImageDraw.Draw(im).rectangle((axis_box[0], y - 8, axis_box[2], y + 8), fill=BULL)
            im.save(src)
    cfg = {"source": str(src), "instrument": "K-A", "timeframe": "30m", "plot": spec["plot"],
           "price_axis": sorted(spec["price_axis"]), "axis_box": axis_box, "last_candle_closed": True,
           "debug_layers": True}                                        # prompt 12 X4.0: the old layer PNGs
    return cfg, rows, spec


class B7Integrity(unittest.TestCase):
    def test_last_price_label_box_read_from_pixels(self):
        from digitize import last_price_label
        from PIL import Image, ImageDraw
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "axis.png"
            im = Image.new("RGB", (200, 300), (20, 24, 32))
            d = ImageDraw.Draw(im)
            d.rectangle((100, 140, 199, 155), fill=BULL)
            d.text((110, 60), "123.45", fill=(200, 200, 200))
            im.save(path)
            got = last_price_label(path, [100, 0, 199, 299], [BULL, (251, 113, 133)])
            self.assertEqual(got["y"], 147.5)
            d.rectangle((100, 220, 199, 235), fill=BULL)                      # two boxes: ambiguous -> None
            im.save(path)
            self.assertIsNone(last_price_label(path, [100, 0, 199, 299], [BULL, (251, 113, 133)]))

    def test_label_off_the_last_candle_keeps_every_plan_wait(self):
        from auto_chart import run
        with tempfile.TemporaryDirectory() as tmp:
            cfg, rows, _ = _ka_screenshot(Path(tmp), label_price=1420)        # far above the last candle
            report = run(cfg, Path(tmp) / "out")
            mr = (Path(tmp) / "out" / "Chart_MR.md").read_text(encoding="utf-8")
        self.assertEqual(report["integrity"]["status"], "LATEST_BARS_OFF_SCREEN")
        self.assertEqual(report["integrity"]["last_price_label_source"], "PIXELS")
        self.assertEqual((report["status"], report["status_reason"]), ("WAIT", "latest bars off-screen"))
        self.assertIsNone(report["setup"])
        self.assertIsNone(report["trade_plan"])
        self.assertIn("latest bars off-screen", mr)
        panel = report["annotation"]["drawn_labels"]
        self.assertTrue(any(p.startswith("STATUS: WAIT") and "latest bars off-screen" in p for p in panel))
        for side in ("Sell", "Buy"):
            self.assertTrue(any(p.strip().startswith(f"{side}: pending latest bars off-screen") for p in panel))

    def test_label_on_the_last_candle_is_ok(self):
        from auto_chart import run
        with tempfile.TemporaryDirectory() as tmp:
            cfg, rows, _ = _ka_screenshot(Path(tmp), label_price=(ka_bars()[-1]["high"] + ka_bars()[-1]["low"]) / 2)
            report = run(cfg, Path(tmp) / "out")
        self.assertEqual(report["integrity"]["status"], "OK")
        self.assertEqual(report["integrity"]["last_price_label_source"], "PIXELS")


class C1Layout(unittest.TestCase):
    def test_count_layout_styles(self):
        rows, e = _ka_engine()
        items = _wave_items(e, rows)
        prim = [i for i in items if i.get("style") == "Elliott Wave"]
        solid = [i for i in prim if i.get("shape") == "line" and not i.get("projected")]
        self.assertTrue(solid and all(i.get("thick") for i in solid))      # primary thick solid
        forming = [i for i in prim if i.get("shape") == "line" and i.get("projected")]
        self.assertEqual(len(forming), 1)                                    # the forming leg dashed ...
        self.assertTrue(any(str(i.get("label", "")).startswith("C? ") and i["provisional"] for i in prim))   # ... "?"
        self.assertTrue(any(str(i.get("label", "")).startswith("A ") and i.get("boxed") for i in prim))
        subs = [i for i in items if i.get("style") == "Subwave a-b-c"]
        self.assertTrue(any(i.get("shape") == "line" and i.get("thin") for i in subs))
        self.assertEqual(sorted(i["label"] for i in subs if i.get("label")), ["a", "b"])
        self.assertTrue(all(i.get("small") for i in subs if i.get("label")))
        inv = [i for i in items if i.get("style") == "Invalidation"]
        from ew_overlay import _px
        p = e["primary"]
        self.assertTrue(any(i["label"] == f'invalidation {_px(p["invalidation"]["price"])}' for i in inv))
        conf = [i for i in items if i.get("style") == "Confirmation"]
        self.assertTrue(any(i["label"] == f'confirmation: close beyond {_px(p["confirmation"]["price"])}' for i in conf))

    def test_projections_conditional_and_alternate_only_when_it_passes(self):
        from ew_overlay import items as chart_items
        rows, e = _ka_engine()
        lo, hi = min(r["low"] for r in rows) - 2000, max(r["high"] for r in rows) + 500
        spec = {"time_axis": [(r["t"], i) for i, r in enumerate(rows)], "price_axis": [(lo, 0), (hi, 1)]}
        fib = [i for i in chart_items(e, spec) if i["layer"] == "Fibonacci" and i.get("style") == "Fib level"]
        self.assertTrue(fib)
        self.assertTrue(all(i["label"].startswith("conditional ") and i["projected"] for i in fib))
        no_alt = dict(e, alternate=None)
        got = _wave_items(no_alt, rows)
        self.assertFalse(any(i.get("style") == "Alternate Wave Count" for i in got))
        panel = next(i for i in got if i.get("shape") == "panel")["lines"]
        self.assertIn("ALTERNATE: none passes the rules", panel)
        self.assertTrue(any(line.strip().startswith("rejected:") and "FAIL" in line for line in panel))
        with_alt = _wave_items(e, rows)
        self.assertEqual(e["alternate"]["status"] != "FAIL",
                         any(i.get("style") == "Alternate Wave Count" for i in with_alt))


class C3F4Labels(unittest.TestCase):
    def test_labels_clear_of_each_other_the_last_bars_and_the_price_axis(self):
        from PIL import Image
        from overlay import render
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "blank.png"
            Image.new("RGB", (900, 500), (0, 0, 0)).save(src)
            plot = [20, 20, 760, 480]                                         # the price axis is right of x = 760
            times = list(range(40))
            xs = [(t, 30 + t * 18) for t in times]
            ys = [(100.0, 470), (110.0, 250), (120.0, 30)]
            items = [{"layer": "Elliott Wave", "points": [(t, 100 + (t * 7) % 20)], "label": f"label number {t}"}
                     for t in times]
            boxes = []
            render(src, Path(tmp) / "out.png", {"layer": "Elliott Wave", "plot": plot, "time_axis": xs,
                                                 "price_axis": ys, "items": items, "omit_crowded_labels": True,
                                                 "reserve_last_bars": 3, "collect_boxes": boxes})
        self.assertGreater(len(boxes), 5)
        reserved_left = xs[-3][1] - 6
        for k, (_, b) in enumerate(boxes):
            self.assertLessEqual(b[2], plot[2])                               # never on the price axis
            self.assertLessEqual(b[2], reserved_left)                         # never over the last three bars
            for _, c in boxes[k + 1:]:
                self.assertFalse(b[0] < c[2] and b[2] > c[0] and b[1] < c[3] and b[3] > c[1])


class E3E4(unittest.TestCase):
    def test_a_failed_wick_check_draws_the_anchor_unverified(self):
        from PIL import Image
        from auto_chart import _rows, verify_anchors
        from digitize import digitize
        with tempfile.TemporaryDirectory() as tmp:
            cfg, _, spec = _ka_screenshot(Path(tmp))
            dig = digitize(cfg["source"], cfg["plot"], cfg["price_axis"])
            rows = _rows(dig["candles"], 1800)
            hi_k = max(range(len(rows)), key=lambda k: rows[k]["high"])
            lo_k = min(range(len(rows)), key=lambda k: rows[k]["low"])
            engine = {"primary": {"pattern": "zigzag", "complete": False, "anchors": [
                (rows[lo_k]["t"], rows[lo_k]["low"], 0), (rows[hi_k]["t"], rows[hi_k]["high"], 0)]}}
            self.assertEqual(verify_anchors(engine, rows, dig["candles"], cfg["source"], dig["colours"], cfg["plot"]), [])
            c = dig["candles"][hi_k]
            with Image.open(cfg["source"]) as im:                             # the wick tip no longer where it was read
                im = im.convert("RGB")
                bg = im.getpixel((cfg["plot"][0] + 2, cfg["plot"][1] + 2))
                for x in range(c["x_range"][0], c["x_range"][1] + 1):
                    for y in range(c["pixels"]["high"], c["pixels"]["high"] + 3):
                        im.putpixel((x, y), bg)
                im.save(cfg["source"])
            failed = verify_anchors(engine, rows, dig["candles"], cfg["source"], dig["colours"], cfg["plot"])
        self.assertEqual(failed, [rows[hi_k]["t"]])
        rows_e, e = _ka_engine()
        t = e["primary"]["anchors"][1][0]
        got = _wave_items(dict(e, unverified_anchors=[t]), rows_e)
        lab = next(i for i in got if i.get("points") == [tuple(e["primary"]["anchors"][1][:2])] and i.get("label"))
        self.assertTrue(lab["label"].endswith("(unverified)") and lab["provisional"])

    def test_both_lower_degrees_and_unreadable_legs(self):
        rows = [{"t": i, "open": 0, "high": 0, "low": 0, "close": 0} for i in range(40)]
        small = {"leg": 1, "pattern": "flat", "anchors": [(4, 105, 0), (6, 102, 0), (8, 106, 0), (10, 101, 0)]}
        leg_b = {"leg": 2, "pattern": "zigzag", "anchors": [(2, 100, 0), (4, 105, 0), (10, 101, 0), (14, 108, 0)],
                 "composition": [small]}
        engine = {"primary": {"pattern": "flat", "complete": False, "anchors": [(0, 107, 0), (2, 100, 0), (14, 108, 0),
                                                                               (30, 98, 0)],
                              "composition": [leg_b], "subdivisions": ["UNVERIFIED", {"leg": 2}, "UNVERIFIED"]}}
        from ew_overlay import wave_items
        got = wave_items(engine, seen_times=list(range(40)), price_lo=90, price_hi=120, right=39)
        one = {i["label"] for i in got if i.get("style") == "Subwave a-b-c" and i.get("label")}
        two = {i["label"] for i in got if i.get("style") == "Subwave a'-b'-c'" and i.get("label")}
        self.assertEqual((one, two), ({"a", "b"}, {"a'", "b'"}))
        unread = [i for i in got if i.get("label") == "unverified"]
        self.assertEqual(len(unread), 2)                                      # legs A and C: inner swings not read
        self.assertTrue(all(i["provisional"] and i["style"] == "Stale" for i in unread))


class F1F3Output(unittest.TestCase):
    def test_scaled_image_with_the_panel_below_and_the_panel_lines(self):
        from PIL import Image
        from auto_chart import run
        with tempfile.TemporaryDirectory() as tmp:
            cfg, _, _ = _ka_screenshot(Path(tmp))
            report = run(cfg, Path(tmp) / "out")
            with Image.open(cfg["source"]) as src:
                w, h = src.size
            ann = report["annotation"]
            with Image.open(Path(tmp) / "out" / ann["file"]) as im:
                size = im.size
                below = im.convert("RGB").crop((0, h * ann["scale"], size[0], size[1]))
        self.assertEqual(ann["scale"], 2)                                     # 1100 px -> at least 1800 px wide
        self.assertEqual(size[0], w * 2)
        self.assertGreater(size[1], h * 2)                                    # the panel is under the plot
        self.assertLess(below.convert("L").getextrema()[0], 100)              # dark panel text on white
        panel = ann["drawn_labels"]
        text = "\n".join(panel)
        for want in ("PRIMARY: expanded flat? (C forming)", "B/A ", "C forming", "close beyond", "rejected:",
                     "STATUS: WAIT", "Sell: pending", "Buy: pending", "RSI divergence: RSI pane not on chart",
                     "prices are pixel readings (about +/-", "analysis only"):
            self.assertIn(want, text)

    def test_f2_layers_from_engine_output(self):
        from ew_overlay import off_chart_note
        rows, e = _ka_engine()
        e2 = dict(e, sub_count={"pattern": "impulse", "anchors": [(30, 1420.0), (32, 1300.0), (33, 1380.0),
                                                                    (36, 1050.0)],
                                "labels": [(32, 1300.0, "(i)"), (33, 1380.0, "(ii)"), (36, 1050.0, "(iii)")],
                                "invalidation": {"price": 1300.0, "text": "(iv) must stay below (i) end"},
                                "watch": {"low": 1120.0, "high": 1170.0, "from_t": 36, "label": "x"}},
                  retracements=[{"ratio": .382, "price": 1170.0}])
        sub_t = [r["t"] for r in rows]
        e2["sub_count"]["anchors"] = [(sub_t[k], p) for k, p in ((30, 1420.0), (32, 1300.0), (33, 1380.0), (36, 1050.0))]
        e2["sub_count"]["labels"] = [(sub_t[k], p, lab) for k, p, lab in ((32, 1300.0, "(i)"), (33, 1380.0, "(ii)"),
                                                                        (36, 1050.0, "(iii)"))]
        e2["sub_count"]["watch"]["from_t"] = sub_t[36]
        items = _wave_items(e2, rows)
        by = lambda st: [i for i in items if i.get("style") == st]           # noqa: E731
        self.assertTrue(any(i["label"].startswith("gap: breakaway") and i["shape"] == "zone" for i in by("Gap")))
        self.assertTrue(any(i.get("label") == "(iv) must stay below (i) end 1,300" and i["projected"]
                            for i in by("Sub invalidation")))
        self.assertTrue(any(i.get("label") == "WATCH (not an entry) 1,120-1,170" for i in by("Watch")))
        self.assertTrue(any(i.get("label") == "(iii) 1,050" for i in by("Subwave")))
        self.assertTrue(any(i.get("label") == "0.382 1,170" and i["projected"] for i in by("Retracement")))
        from ew_overlay import _px
        lo = min(r["low"] for r in rows)
        far = [lv for lv in e["levels"] if not lv.get("alternate") and lv["price"] < lo]
        note = off_chart_note(e, lo, max(r["high"] for r in rows))
        self.assertEqual(note["shape"], "note")
        self.assertTrue(note["lines"][0].startswith("Next (off-chart, conditional): "))
        self.assertTrue(far)
        for lv in far:
            self.assertIn(f'{lv["name"]} {_px(lv["price"])}', note["lines"][0])
        self.assertIsNone(off_chart_note(e, lo - 10_000, lo + 10_000))

    def test_cluster_box_lists_its_measurements(self):
        from ew_overlay import items as chart_items
        rows, e = _ka_engine()
        c = {"low": 1010.0, "high": 1050.0, "count": 3, "members": ["C = A", ".618 retrace", "(v) = (i)"]}
        lo, hi = 500, 1600
        spec = {"time_axis": [(r["t"], i) for i, r in enumerate(rows)], "price_axis": [(lo, 0), (hi, 1)]}
        got = [i for i in chart_items(dict(e, clusters=[c]), spec) if i.get("style") == "Fib cluster"]
        self.assertEqual(got[0]["label"], "CLUSTER 1,010-1,050: C = A | .618 retrace | (v) = (i)")
        from overlay import COLORS
        self.assertEqual(COLORS["Fib cluster"], "#15803d")                    # green box


class KEPrivate(unittest.TestCase):
    """E5 / F5: the K-E reference. Its source screenshot is not in trade-data (OPEN_QUESTIONS Q39), so the screenshot
    comparison cannot run; with the private bars (AMW_TRADE_DATA or AMW_KE_CSV) the engine count is checked against the
    expected values stored in trade-data (never in this public repo)."""

    def root(self):
        base = os.environ.get("AMW_TRADE_DATA") or os.environ.get("AMW_GOLDEN_DIR")
        if not base:
            self.skipTest("AMW_TRADE_DATA not set (private trade-data checkout)")
        return Path(base)

    def test_ke_source_screenshot_rendered_side_by_side(self):
        root = self.root()
        src = root / "handover" / "amw_ew" / "NIFTY15m_source.png"
        if not src.exists():
            self.skipTest("K-E source screenshot not in trade-data (OPEN_QUESTIONS Q39)")
        from auto_chart import run
        cfg_path = root / "handover" / "amw_ew" / "NIFTY15m_source.json"
        import json
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as tmp:
            report = run({**cfg, "source": str(src), "debug_layers": True}, Path(tmp))
        self.assertEqual(report["engine_primary"]["pattern"], "flat")

    def test_ke_bars_from_trade_data(self):
        root = self.root()
        path = Path(os.environ.get("AMW_KE_CSV") or root / "research" / "amw_a1" / "prompt4_KE" / "NIFTY_15m.csv")
        if not path.exists():
            self.skipTest("K-E bars not found")
        import csv
        with open(path, encoding="utf-8") as fh:
            rows = [{"t": k, **{f: float(r[f]) for f in ("open", "high", "low", "close")}}
                    for k, r in enumerate(csv.DictReader(fh))]                 # bar numbers only
        e = ew_engine.run(rows, {})
        self.assertEqual((e["primary"]["pattern"], e["primary"]["forming_reading"]), ("flat", "expanded_flat"))
        self.assertTrue(any(c["leg"] == 2 for c in e["primary"]["composition"]))


if __name__ == "__main__":
    unittest.main()
