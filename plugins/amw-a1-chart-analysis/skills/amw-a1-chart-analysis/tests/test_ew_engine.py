"""ew_engine / ew_overlay integration: engine output shape, no orders, mirrored, replay at a cutoff, chart items."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from ew_engine import base_pattern, run
from ew_overlay import items, zoom_bars
from test_ew_m1_m2 import bars_from, path

SERIES = path([3, 0, 10, 4, 14, 11, 18, 15, 17, 12, 16, 13])


class Engine(unittest.TestCase):
    def test_shape_and_no_execution(self):
        out = run(bars_from(SERIES))
        for key in ("primary", "alternate", "agreement", "levels", "clusters", "channels", "thrust", "setups",
                    "confirmations", "management", "policy"):
            self.assertIn(key, out)
        self.assertFalse(out["execution_eligible"])
        self.assertTrue(all(s["execution_eligible"] is False for s in out["setups"]))

    def test_mirror(self):
        up, down = run(bars_from(SERIES)), run(bars_from(SERIES, -1))
        self.assertEqual(up["primary"]["pattern"], down["primary"]["pattern"])
        self.assertEqual(up["primary"]["direction"], -down["primary"]["direction"])
        self.assertEqual([s["side"] for s in up["setups"]],
                         [{"LONG": "SHORT", "SHORT": "LONG"}[s["side"]] for s in down["setups"]])

    def test_replay_cutoff_equals_truncated_input(self):
        bars = bars_from(SERIES)
        cut = bars[40].t
        a, b = run(bars[:41]), run(bars, cutoff=cut)
        self.assertEqual(a["primary"]["anchors"], b["primary"]["anchors"])
        self.assertEqual([(s["id"], s["state"]) for s in a["setups"]], [(s["id"], s["state"]) for s in b["setups"]])

    def test_base_pattern(self):
        self.assertEqual(base_pattern("ending_contracting"), "ending")
        self.assertEqual(base_pattern("expanded_flat"), "flat")
        self.assertEqual(base_pattern("barrier_triangle"), "triangle")

    def test_overlay_items_stay_on_chart(self):
        bars = bars_from(SERIES)
        out = run(bars)
        shown = zoom_bars(bars, out)
        spec = {"time_axis": [(b.t, i) for i, b in enumerate(shown)], "price_axis": [(-5, 500), (0, 300), (25, 0)]}
        marks = items(out, spec)
        times = {b.t for b in shown}
        self.assertTrue(marks)
        self.assertTrue(all(t in times and -5 <= p <= 25 for m in marks for t, p in m["points"]))
        self.assertIn("Elliott Wave", {m["layer"] for m in marks})


class AnalyzeIntegration(unittest.TestCase):
    def test_analyze_returns_engine_block(self):
        from analyze import analyze
        rows = [{"t": b.t, "open": b.open, "high": b.high, "low": b.low, "close": b.close} for b in bars_from(SERIES)]
        result = analyze({"as_of": rows[-1]["t"], "timeframes": ["15m"], "ohlc": {"15m": rows}})
        self.assertIn("elliott", result)
        self.assertFalse(result["elliott"]["execution_eligible"])


if __name__ == "__main__":
    unittest.main()
