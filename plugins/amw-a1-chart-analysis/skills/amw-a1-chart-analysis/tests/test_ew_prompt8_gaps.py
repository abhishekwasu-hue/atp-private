"""Prompt 8 (order 7) gap items: CH0 lines in screenshot mode, CH4 one S3 definition, CH6 triangle types, K-L5 parallel
lines, CH-OUT table / chart / clusters, and the NIFTY 30m reference check (private: AMW_TRADE_DATA). x = bar index,
no dates; every public number is made up."""
import csv
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
sys.path.insert(0, os.path.dirname(__file__))

import ew_lines as L  # noqa: E402
from ew_types import Policy  # noqa: E402
from private_keys import REASON, load, root  # noqa: E402
from test_ew_prompt8 import IMPULSE, bars, by_name, events  # noqa: E402

P = Policy()


def through(pivots, tail=(), wick=.3):
    """Bars along straight segments between made-up (bar, price) pivots; each pivot is its bar's exact extreme."""
    pts = list(pivots) + list(tail)
    out = []
    for (x0, p0), (x1, p1) in zip(pts, pts[1:]):
        for i in range(x0, x1):
            c = p0 + (p1 - p0) * (i - x0) / (x1 - x0)
            o = out[-1]["close"] if out else c - (p1 - p0) / (x1 - x0)       # a body: open = the previous close
            out.append({"t": i, "open": o, "close": c, "high": max(o, c) + wick, "low": min(o, c) - wick})
    x, p = pts[-1]
    o = out[-1]["close"]
    out.append({"t": x, "open": o, "close": p, "high": max(o, p) + wick, "low": min(o, p) - wick})
    for k, (i, price) in enumerate(pivots):                  # pivots are exact extremes (top = high, bottom = low)
        up = k % 2 == 1 if pivots[1][1] > pivots[0][1] else k % 2 == 0
        out[i]["high" if up else "low"] = float(price)
    return out


class CH0Screenshot(unittest.TestCase):
    """CH0: in screenshot mode the pixels are converted to (bar index, price) first; the lines are computed there."""

    def test_lines_from_digitized_bars_match_the_ohlc_lines(self):
        from digitize import digitize
        from ohlc_pipeline import candle_chart
        b = through(IMPULSE, tail=[(50, 160)])
        with tempfile.TemporaryDirectory() as tmp:
            png = Path(tmp) / "c.png"
            spec = candle_chart([SimpleNamespace(**r) for r in b], png, "neutral")
            dig = digitize(png, spec["plot"], sorted(spec["price_axis"]))
        shot = [{"t": k, **{f: c[f] for f in ("open", "high", "low", "close")}} for k, c in enumerate(dig["candles"])]
        self.assertEqual(len(shot), len(b))                                         # one candle column per bar
        pts = [(x, shot[x]["high"] if k % 2 else shot[x]["low"]) for k, (x, _) in enumerate(IMPULSE)]
        got, ref = by_name(L.book_lines("impulse", 1, pts, shot, P)), by_name(L.book_lines("impulse", 1, IMPULSE, b, P))
        tol = 3 * dig["price_resolution"]
        for name in ("2-4", "P3 parallel"):
            self.assertEqual([a["bar"] for a in got[name]["anchors"]], [a["bar"] for a in ref[name]["anchors"]])
            self.assertAlmostEqual(got[name]["value_last"], ref[name]["value_last"], delta=tol * 4)


class CH4OneS3Definition(unittest.TestCase):
    """CH4: ew_lines' S3 event and ew_setups' S3 setup use one definition (ew_lines.s3_offset / s3_trigger)."""
    DIAG = [(0, 100), (10, 130), (15, 115), (25, 140), (30, 130), (38, 150)]

    def _setup(self, b, policy):
        import ew_setups as M7
        from ew_types import new_count
        diag = new_count("ending", 1, [(x, float(p), x) for x, p in self.DIAG])
        rows = M7.setups(diag, policy, bars=[SimpleNamespace(**r) for r in b])
        return next(r for r in rows if r["id"] == "S3")

    def test_both_agree_with_a_decisive_margin(self):
        pol = Policy(entry_style="MODERATE", decisive_close=.25)                   # 0.25 x wave 5 (20) = 5 points
        close = {40: 137.0, 41: 134.0}                                              # 2-4 line 140.0 at 40, 140.5 at 41
        b = bars(45, lambda i: close.get(i, 145.0))
        rep = L.book_lines("ending", 1, self.DIAG, b, pol)
        ev = events(rep, "S3 trigger")
        self.assertEqual(ev[0]["bar"], 41)                                          # 137 is not 5 beyond, 134 is
        st = self._setup(b, pol)
        self.assertEqual(st["state"], "TRIGGERED")
        line = L.ch.line(self.DIAG[2], self.DIAG[4])
        self.assertAlmostEqual(st["trigger_level"], L.ch.value_at(line, 41) - L.s3_offset(20, pol))
        self.assertEqual(L.s3_offset(20, pol), 5.0)

    def test_both_stop_at_the_invalidation(self):
        pol = Policy(entry_style="MODERATE")
        close = {39: 151.0, 40: 139.0}                                              # beyond P5 first, then the line
        b = bars(45, lambda i: close.get(i, 145.0))
        self.assertEqual(events(L.book_lines("ending", 1, self.DIAG, b, pol), "S3 trigger"), [])
        self.assertEqual(self._setup(b, pol)["state"], "INVALIDATED")


class CH6TriangleTypes(unittest.TestCase):
    def test_contracting_expanding_and_e_vs_ac(self):
        contracting = [(0, 200), (5, 170), (10, 192), (15, 176), (20, 188), (25, 184)]
        rep = L.book_lines("triangle", -1, contracting, bars(30, lambda i: 185.0), P)
        self.assertEqual(rep["checks"]["type"], "contracting")
        self.assertEqual(rep["checks"]["e_vs_ac"], "short")                        # A-C line 182 at bar 25: E 184
        expanding = [(0, 200), (5, 185), (10, 190), (15, 175), (20, 196), (25, 165)]
        rep = L.book_lines("triangle", -1, expanding, bars(30, lambda i: 180.0), P)
        self.assertEqual(rep["checks"]["type"], "expanding")
        self.assertEqual(rep["checks"]["e_vs_ac"], "at")                            # A-C line 165 at bar 25
        beyond = contracting[:5] + [(25, 180)]
        self.assertEqual(L.book_lines("triangle", -1, beyond, bars(30, lambda i: 183.0), P)["checks"]["e_vs_ac"],
                         "beyond")


class KL5Parallel(unittest.TestCase):
    def test_parallel_lines_fail_the_contracting_check(self):
        # 1-3 and 2-4 lines both rise 2 points per 3 bars (parallel); wave lengths 30, 16, 26, 14.67, 20 contract
        parallel = [(0, 100), (10, 130), (15, 114), (25, 140), (32, 114 + 34 / 3), (38, 114 + 34 / 3 + 20)]
        rep = L.book_lines("ending", 1, parallel, bars(45), P)
        self.assertTrue(rep["checks"]["lengths_contract"])
        self.assertFalse(rep["checks"]["lines_converge"])
        self.assertEqual(rep["checks"]["contracting"], "FAIL")


class CHOutTable(unittest.TestCase):
    def test_line_and_event_rows(self):
        b = bars(56, lambda i: 157.0 if i == 55 else 170.0)
        rep = L.book_lines("impulse", 1, IMPULSE + [(50, 180)], b, P)
        rows = L.marathi_table(rep)
        self.assertTrue(any(r.startswith("| 2-4 | P2 (15, 110.00), P4 (40, 140.00) |") for r in rows))
        self.assertTrue(any(r.startswith("| throw-over | 50 | 180.00 |") for r in rows))
        self.assertTrue(any(r.startswith("| base-line break | 55 | 157.00 | 2-4 |") for r in rows))
        sec = L.marathi_section({"primary": rep, "alternate": None, "prior": None})
        self.assertEqual(sec[1], "## Channels / trendlines (पुस्तक, फक्त wave pivots)")
        self.assertEqual(L.marathi_section({"primary": None}), [])

    def test_engine_report_carries_the_section(self):
        from fixtures.ka_bars import bars as ka_bars
        from ew_engine import run
        out = run(ka_bars(), {})
        has_lines = any((out["lines"].get(k) or {}).get("lines") or (out["lines"].get(k) or {}).get("note")
                        for k in ("primary", "alternate"))
        self.assertEqual("## Channels / trendlines" in out["full"]["marathi"], bool(has_lines))


class CHOutChart(unittest.TestCase):
    def test_value_label_and_lighter_projection_right_of_the_last_bar(self):
        from ew_engine import channels
        from ew_overlay import items
        from ew_types import new_count
        b = bars(46, lambda i: 145.0)
        count = new_count("impulse", 1, [(x, float(p), x) for x, p in IMPULSE])
        chans = channels(count, b, P)
        par = next(c for c in chans if c["name"] == "P3 parallel")
        self.assertEqual(par["next_value"], round(150 + 1.2 * 16, 2))               # one bar right of bar 45
        engine = {"primary": {**count, "complete": False}, "channels": chans, "levels": [], "clusters": []}
        spec = {"time_axis": [(r["t"], 10 + 10 * k) for k, r in enumerate(b)] + [(46, 480)],
                "price_axis": [(90, 400), (130, 200), (180, 10)]}
        got = [i for i in items(engine, spec) if i.get("layer") == "Channels" and i["label"].startswith("P3 parallel")]
        self.assertEqual(got[0]["label"], f"P3 parallel {150 + 1.2 * 15:,.2f}")    # value at the last closed bar
        self.assertEqual(got[0]["points"][-1], (46, par["next_value"]))
        self.assertEqual(got[0]["light_from"], len(got[0]["points"]) - 3)           # beyond the last pivot: lighter


class CHOutClusters(unittest.TestCase):
    def test_engine_cluster_holds_a_channel_member(self):
        from ew_engine import price_clusters
        from ew_types import new_count
        count = new_count("impulse", 1, [(x, float(p), x) for x, p in IMPULSE])
        chan = L.channel_levels(L.book_lines("impulse", 1, IMPULSE, bars(51), P), "impulse")   # 174.0
        levels = chan + [{"name": "w5 a", "price": 173.0, "anchors": (("P0", 100.0), ("P3", 150.0)), "count": "impulse"},
                         {"name": "w5 b", "price": 175.0, "anchors": (("P2", 110.0), ("P4", 140.0)), "count": "impulse"}]
        cl = price_clusters(levels, count, P)
        self.assertEqual(len(cl), 1)
        self.assertTrue(any("channel" in str(m) for m in cl[0]["members"]))

    def test_live_target_zone_takes_the_channel_target_as_a_member(self):
        from ew_live import correction_state
        base = correction_state([100, 140, 125, 300], 260, 290, 280, P)
        inside = (base["zone"]["low"] + base["zone"]["high"]) / 2
        got = correction_state([100, 140, 125, 300], 260, 290, 280, P, channel_target=inside)
        self.assertIn("C channel (end-A parallel)", got["zone"]["members"])
        self.assertEqual((got["zone"]["low"], got["zone"]["high"]), (base["zone"]["low"], base["zone"]["high"]))
        out = correction_state([100, 140, 125, 300], 260, 290, 280, P, channel_target=base["zone"]["low"] - 50)
        self.assertNotIn("C channel (end-A parallel)", out["zone"]["members"])        # never moves the zone
        self.assertEqual((out["zone"]["low"], out["zone"]["high"]), (base["zone"]["low"], base["zone"]["high"]))
        self.assertTrue(any(lv["class"] == "channel" for lv in out["levels"]))


REF = load("REF-NIFTY30m-check")


def _ref_bars():
    path = root() / REF["inputs"]["bars_csv"]
    return [{k: (int(v) if k == "t" else float(v)) for k, v in r.items()} for r in csv.DictReader(open(path))]


@unittest.skipUnless(REF, REASON)
class RefNIFTY30m(unittest.TestCase):
    """The NIFTY 30m reference check (prompt 8). Facts and expectations live in the private key file."""

    @classmethod
    def setUpClass(cls):
        from ew_engine import run
        cls.bars = _ref_bars()
        cls.out = run(cls.bars, {})

    def test_no_channel_for_a_flat_and_lines_only_on_count_pivots(self):
        for key in ("primary", "alternate"):
            c, rep = self.out[key], self.out["lines"].get(key)
            if not c or not rep:
                continue
            if c["pattern"] == "flat":
                self.assertEqual((rep["lines"], rep["note"]), ([], L.NO_LINE_NOTE))
            idx = {b["t"]: i for i, b in enumerate(self.bars)}
            pivots = {idx[a[0]] for a in c["anchors"]}
            self.assertTrue(all(a["bar"] in pivots for ln in rep["lines"] for a in ln["anchors"]))

    def test_book_construction_on_the_reference_pivots(self):
        pts = [tuple(p) for p in REF["inputs"]["reference_impulse"]]
        rep = L.book_lines("impulse", 1, pts, self.bars, P)
        self.assertEqual([ln["name"] for ln in rep["lines"]], REF["expected"]["lines"])
        self.assertEqual(events(rep, REF["expected"]["event"])[0]["price"], REF["expected"]["impulse_top"])

    @unittest.expectedFailure
    def test_engine_draws_the_impulse_lines_to_the_top(self):
        """Not reproduced: the reference impulse fails I-R2 (wave 3 shortest), so no rule-valid motive count ends at
        the top and no 2-4 / P3 line is drawn (OPEN_QUESTIONS Q35). Kept as an expected failure, never forced."""
        reports = [self.out["lines"].get("primary"), self.out["lines"].get("alternate"),
                   (self.out["lines"].get("prior") or {}).get("report")]
        hit = [r for r in reports if r and r["form"] in L.MOTIVE and r["lines"]
               and any(e["event"] == REF["expected"]["event"] and e["price"] == REF["expected"]["impulse_top"]
                       for e in r["events"])]
        self.assertTrue(hit)
        self.assertEqual([ln["name"] for ln in hit[0]["lines"]], REF["expected"]["lines"])


if __name__ == "__main__":
    unittest.main()
