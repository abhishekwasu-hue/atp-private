from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))

from analyze import analyze
from ohlc_pipeline import read_csv, resample, run


def rows():
    return [{"t":i*60,"open":100+i,"high":102+i,"low":99+i,
             "close":101+i,"volume":i} for i in range(1,16)]


class Pipeline(unittest.TestCase):
    def test_closed_bucket_and_gap(self):
        src = rows()
        bars = resample(src,"1m","5m",670,[(0,900)])
        self.assertEqual([b["t"] for b in bars],[300,600])
        self.assertEqual(bars[0],{"t":300,"open":101,"high":107,"low":100,"close":106,"volume":15})
        self.assertEqual([b["t"] for b in resample(src[1:],"1m","5m",670,[(0,900)])],[600])
        self.assertEqual(resample(src,"1m","1D",899,[(0,900)]),[])

    def test_csv_and_original_render(self):
        with TemporaryDirectory() as path:
            csv = Path(path)/"bars.csv"
            csv.write_text("t,open,high,low,close,volume\n60,100,103,99,102,5\n")
            self.assertEqual(read_csv({"file":csv})[0]["volume"],5)
            data = {"instrument":"TEST","as_of":670,"ohlc":{"1m":rows()},
                    "plans":{"SCALPING":{"timeframes":["5m","1m"]}},
                    "source_timeframe":"1m","sessions":[[0,900]]}
            result = run(data,path,analyze)
            self.assertEqual(set(result["charts"]),{"1m","5m"})
            with Image.open(result["charts"]["5m"]["file"]) as chart:
                chart.verify()
            self.assertTrue(all(not s["execution_eligible"] for s in result["signals"]))
