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
                          "file_prefix":"T","debug_layers":True},Path(tmp)/"out")   # prompt 12: old layers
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


class Labels(unittest.TestCase):
    def test_labels_never_hide_their_marker_and_come_after_shapes(self):
        from PIL import Image
        from overlay import render
        with tempfile.TemporaryDirectory() as tmp:
            src,dst = Path(tmp)/"s.png",Path(tmp)/"d.png"
            Image.new("RGB",(300,200),"white").save(src)
            items = [{"layer":"Demand–Supply","shape":"zone","style":"Demand","points":[(1,100),(3,120)],"label":"zone"},
                     {"layer":"Demand–Supply","style":"Spring","points":[(2,110)],"label":"spring"}]
            labels = render(src,dst,{"plot":(10,10,290,190),"price_axis":[(90,180),(110,100),(130,20)],
                                     "time_axis":[(1,40),(2,150),(3,260)],"items":items,"layer":"Demand–Supply",
                                     "legend":"concepts"})
            with Image.open(dst) as im:
                marker = im.getpixel((150,100))[:3]
        self.assertEqual(set(labels),{"zone","spring"})
        self.assertNotEqual(marker,(255,255,255))          # the spring marker is not covered by a label box


class OhlcLevels(unittest.TestCase):
    def test_full_chart_items_fit_the_visible_candles(self):
        from auto_chart import fit_items
        items = [{"layer":"Demand–Supply","shape":"zone","points":[(1,10),(9,12)]},
                 {"layer":"Market Structure","points":[(2,11)]},
                 {"layer":"Market Structure","points":[(7,11)]}]
        kept = fit_items(items,{5,6,7,8,9},5)
        self.assertEqual([i["points"] for i in kept],[[(5,10),(9,12)],[(7,11)]])
