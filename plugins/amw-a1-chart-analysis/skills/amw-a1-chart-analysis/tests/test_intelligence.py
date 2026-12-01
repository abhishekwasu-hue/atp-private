from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))

from analyze import analyze
from intelligence import price_action, refinement, reversal_areas, trade_plan, wave_evidence
from market import Bar, Pivot, Zone
from waves import Result


class Intelligence(unittest.TestCase):
    def test_internal_b_is_provisional(self):
        points = [(1,110,1),(5,90,5),(10,105,10)]
        inner = [Pivot(6,7,101,1),Pivot(8,9,94,-1)]
        item = wave_evidence(points,inner,"zigzag",{})[1]
        self.assertEqual(item["label"],"B")
        self.assertEqual(item["state"],"PROVISIONAL")
        self.assertEqual(item["candidates"][0]["rules"]["B_retracement"],Result.PASS)

    def test_nested_refinement_and_reversal(self):
        parent = Zone(1,90,110,1,2,"DBR","full_range",base=(1,))
        child = Zone(1,95,98,2,3,"RBR","full_range",base=(2,))
        opposing = Zone(-1,120,125,1,2,"RBD","full_range",base=(1,))
        evidence = {tf:{"momentum":{"atr_sma":5}} for tf in ("4H","5m")}
        zones = [("4H",parent),("5m",child),("4H",opposing)]
        rows = refinement(zones,("4H","5m"),evidence,{"4H":2,"5m":1})
        self.assertEqual(rows[0]["width_status"],"WIDE")
        self.assertEqual(rows[0]["execution_refinement"],("5m",child))
        self.assertEqual(refinement(zones[:1],("4H","5m"),evidence,{})[0]["refinement_status"],"PENDING")
        regions = reversal_areas([[{"price":96},{"price":97}],[{"price":121},{"price":123}]],zones)
        self.assertEqual({a["side"] for a in regions},{-1,1})

    def test_sweep_respects_confirmation(self):
        points = [Pivot(1,2,110,1)]
        bars = [Bar(2,105,113,104,108),Bar(3,106,112,104,108)]
        self.assertEqual([s["at"] for s in price_action(bars,points)["sweeps"]],[3])

    def test_targets_and_dual_plans(self):
        zone = Zone(-1,120,125,1,2,"RBD","full_range")
        setup = {"side":1,"level":103,"zone":{"low":100,"high":102}}
        self.assertEqual(trade_plan(setup,"SETUP_CONFIRMED",105,[("4H",zone)],None)["targets"],
                         [{"price":120,"reward_risk":3}])
        result = analyze({"as_of":1,"plans":{"Swing":{"timeframes":["1D"]},"Intraday":{"timeframes":["5m"]}}})
        self.assertEqual(result["plans"]["Swing"]["status"],"WAIT")
        self.assertEqual(result["plans"]["Intraday"]["profile"],("5m",))
