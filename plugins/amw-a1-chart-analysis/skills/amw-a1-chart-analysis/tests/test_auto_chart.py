"""Any uploaded chart -> digitized candles -> full engine -> annotations (owner order, 1 Dec)."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"scripts"))
sys.path.insert(0,str(HERE/"fixtures"))

import screenshot_15m
from auto_chart import run
from digitize import digitize


class Digitizer(unittest.TestCase):
    def test_reads_every_candle_within_a_pixel(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = screenshot_15m.build(tmp)
            out = digitize(cfg["source"],cfg["screenshot"]["plot"],cfg["screenshot"]["price_axis"])
        truth = screenshot_15m.candles()
        self.assertEqual(len(out["candles"]),len(truth))
        for got,true in zip(out["candles"],truth):
            self.assertEqual(got["rising"],true["close"]>=true["open"])
            for k in ("open","high","low","close"):
                self.assertLessEqual(abs(got[k]-true[k]),1.0+1e-9)       # 1 px = 1 point on this chart

    def test_refuses_a_chart_without_candles(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"blank.png"
            Image.new("RGB",(300,200),"white").save(path)
            with self.assertRaises(ValueError):
                digitize(path,[10,10,280,190],[[100,180],[110,100],[120,20]])


class AutoChart(unittest.TestCase):
    def test_full_engine_on_an_uploaded_chart(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = screenshot_15m.build(Path(tmp)/"in")
            report = run({"source":cfg["source"],"instrument":"fixture","timeframe":"15m",
                          "plot":cfg["screenshot"]["plot"],"price_axis":cfg["screenshot"]["price_axis"],
                          "file_prefix":"T"},Path(tmp)/"out")
            from PIL import Image
            with Image.open(cfg["source"]) as src:
                size = src.size
            for name in report["views"].values():
                with Image.open(Path(tmp)/"out"/name) as im:
                    self.assertEqual(im.size,size)
            mr = (Path(tmp)/"out"/"T_MR.md").read_text(encoding="utf-8")
        self.assertEqual(report["candles_read"],100)
        self.assertTrue(report["last_candle_dropped"])                    # unknown close: the last candle is left out
        self.assertFalse(report["execution_enabled"])
        self.assertEqual(set(report["views"]),{"Waves","Fibonacci","Structure","Zones","Setup","Combined"})
        states = {z["state"] for z in report["zones"]}
        self.assertTrue(states & {"FRESH","TESTED","SPRING","BROKEN_DEAD","ROLE_REVERSAL_CANDIDATE","ROLE_REVERSAL_CONFIRMED"})
        self.assertTrue(any("Supply" in l or "Demand" in l for l in report["drawn_labels"]["Zones"]))
        self.assertTrue(any(l in ("HH","HL","LH","LL","H","L") for l in report["drawn_labels"]["Structure"]))
        self.assertIn("भाव अंदाजे", mr)


if __name__=="__main__":
    unittest.main()
