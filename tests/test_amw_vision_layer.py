"""ATP's terminal "Vision plan" layer: a read returns `layer` = per timeframe the bar start times (with high / low) of the
OHLC table it used and the elements its Telegram charts draw (after the relevance range). Made-up numbers."""
from __future__ import annotations

import json
import tempfile
import unittest
from datetime import timedelta

from atp_private.amw_vision import live, run
from tests.test_amw_vision import T0, FakeClient, candles, vision_dir
from tests.test_amw_vision_live import full_no_chain
from tests.test_amw_vision_zones import line, zone


class Layer(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = vision_dir(self.tmp.name)
        self.c = {"1d": candles(12, 1440), "1h": candles(10, 60), "15m": candles(12, 15), "5m": candles(12, 5)}
        self.at = T0 + timedelta(days=20)

    def tearDown(self):
        self.tmp.cleanup()

    def test_the_read_returns_its_drawing_with_bar_times(self):
        a = full_no_chain()
        a["draw"] = {"15m": {"labels": [{"bar": 4, "at": "high", "text": "3", "degree": "current"}],
                             "zones": [zone("demand", 99.5, 98.5, from_bar=3), zone("supply", 150, 151)],
                             "lines": [line(2, 9)], "levels": [{"kind": "invalidation", "price": 98.0, "text": "SL 98"}]}}
        r = run.read("X", self.c, self.at, client=FakeClient([json.dumps(a)]), settings=run.Settings(instruments=("X",)),
                     vision_dir=self.dir)
        self.assertTrue(r["ok"], r)
        lay = r["layer"]
        self.assertEqual(set(lay), {"1d", "1h", "15m", "5m"})
        m = lay["15m"]
        self.assertEqual(len(m["bars"]), 12)
        t, hi, _lo = m["bars"][4]
        self.assertEqual(m["labels"], [{"bar": 4, "at": "high", "text": "3", "degree": "current", "price": hi}])
        self.assertIsInstance(t, str)
        self.assertEqual([(z["kind"], z["distal"], z["from_bar"]) for z in m["zones"]], [("demand", 98.5, 3)])   # 150 out of range
        self.assertEqual([(ln["from_bar"], ln["to_bar"]) for ln in m["lines"]], [(2, 9)])
        self.assertEqual(m["levels"], [{"kind": "invalidation", "price": 98.0, "text": "SL 98"}])
        self.assertIsNone(m["expected_open"])
        self.assertEqual(lay["1h"]["labels"], [])
        json.dumps(lay)                                                   # stored as JSON by ATP

    def test_layer_of_keeps_only_chart_fields(self):
        from tests.test_amw_vision_zones import frame
        f = frame("15m", 3, 15)
        el = {"labels": [{"bar": 1, "at": "low", "text": "2", "degree": "forming", "price": 1.0, "why": "x"}], "lines": [],
              "zones": [], "levels": [], "expected_open": 103.4}
        out = live.layer_of({"15m": f}, {"15m": el})
        self.assertEqual(out["15m"]["labels"], [{"bar": 1, "at": "low", "text": "2", "degree": "forming", "price": 1.0}])
        self.assertEqual(out["15m"]["expected_open"], 103.4)
        self.assertEqual(len(out["15m"]["bars"]), 3)


if __name__ == "__main__":
    unittest.main()
