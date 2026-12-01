from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))

from market import Bar
from technical import rsi_samples, session_evidence
from ohlc_pipeline import resample


class Technical(unittest.TestCase):
    def test_gap_partial_then_full(self):
        bars = [Bar(60,100,103,99,100),Bar(120,100,102,99,100),
                Bar(240,110,111,106,108),Bar(300,108,109,99,101)]
        sessions = [(0,120),(180,300)]
        gap = session_evidence(bars[:3],sessions,1)["gaps"][0]
        self.assertEqual((gap["state"],gap["fill_fraction"]),("PARTIAL",.4))
        gap = session_evidence(bars,sessions,1)["gaps"][0]
        self.assertEqual((gap["state"],gap["filled_at"]),("FULL",300))

    def test_wilder_and_tail(self):
        bars = [Bar(i*60,i,i,i,i) for i in range(1,17)]
        self.assertEqual(rsi_samples(bars)[0]["rsi"],100)
        rows = [dict(t=b.t,open=b.open,high=b.high,low=b.low,close=b.close) for b in bars]
        output = resample(rows,"1m","5m",960,[(0,960)],include_tail=True)
        self.assertTrue(output[-1]["partial"])
        self.assertEqual(output[-1]["close"],16)
        self.assertEqual(len(resample(rows,"1m","5m",959,[(0,960)],include_tail=True)),3)


class PlanQuality(unittest.TestCase):
    def test_nested_containment_and_local_trigger_required(self):
        from technical import nested_execution, qualify_watch
        parent={"side":1,"low":95,"high":110,"confirmed":1,"base":[1]}
        middle={"side":1,"low":98,"high":104,"confirmed":2,"base":[2]}
        child={"side":1,"low":99,"high":102,"confirmed":3,"base":[3]}
        w={"side":1,"zone":middle,"trigger":120,"stop":98,"targets":[]}
        r=nested_execution(w,[parent],[child],101)
        self.assertEqual(r["stop"],99)
        self.assertIsNone(r["trigger"])
        self.assertEqual(qualify_watch(r,[],1.5,.1)["quality"],"REJECTED")
        self.assertIsNone(nested_execution(w,[],[child],101)["stop"])

    def test_target_dedup_and_first_obstacle(self):
        from technical import qualify_watch
        w={"side":1,"trigger":100,"stop":98}
        t=[{"low":102,"high":102.5},{"low":102.02,"high":103},{"low":110,"high":111}]
        r=qualify_watch(w,t,1.5,.05)
        self.assertEqual([a["price"] for a in r["targets"]],[102,110])
        self.assertEqual(r["quality"],"REJECTED")


class PullbackReplay(unittest.TestCase):
    def test_valid_later_retest_and_no_breakout_entry(self):
        from technical import retest_lifecycle
        bars = [Bar(60,99,103,98,102),Bar(120,100,104,100,103)]
        states, entry = retest_lifecycle(bars,1,100,98,60,180,120)
        self.assertEqual(states[-1],"ENTRY_CONFIRMED")
        self.assertEqual(entry.t,120)
        self.assertIsNone(retest_lifecycle(bars,1,100,98,60,180,60)[1])

    def test_failed_retest_and_expiry(self):
        from technical import retest_lifecycle
        seed = Bar(60,99,103,98,102)
        failed = Bar(120,100,102,98,99)
        ambiguous = Bar(120,100,104,97,103)
        for bar in (failed,ambiguous):
            self.assertEqual(retest_lifecycle([seed,bar],1,100,98,60,180,120)[0][-1],"INVALIDATED")
        self.assertEqual(retest_lifecycle([seed],1,100,98,60,180,180)[0][-1],"EXPIRED")
