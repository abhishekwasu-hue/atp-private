from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))

from overlay import price_mapping, screenshot_counts


class ScreenshotViews(unittest.TestCase):
    def test_log_axis_and_deep_retracement(self):
        axis = [(1360,330),(1400,217),(1420,162),(1440,107),(1460,53)]
        pixel, price = price_mapping(axis,"log")
        self.assertAlmostEqual(price(pixel(1420)),1420)
        with self.assertRaises(ValueError):
            price_mapping(axis)
        marks = [(776,60),(860,240),(900,90),(1124,272)]
        results = screenshot_counts((10,30,1125,497),axis,[
            {"pattern":name,"pixels":marks} for name in ("zigzag","flat")
        ],"log")
        self.assertEqual(results[0]["status"],"PENDING")
        self.assertAlmostEqual(results[0]["b_retracement"],.83,places=2)
        # VG p.267: flat B "usually" retraces >= 90% of A: a guideline, never a FAIL (v0.5.0).
        self.assertNotIn("B_retracement",results[1]["rules"])
        self.assertEqual(results[1]["guidelines"]["flat_B_at_least_flat_min"],"DEVIATES")
        self.assertNotEqual(results[1]["status"],"FAIL")


class VisualChartReferences(unittest.TestCase):
    def test_references_are_explained_and_never_swing_levels(self):
        from screenshot_bundle import chart_references
        anchors = [{"label":"early high","pixel":[1,5],"side":"high"},
                   {"label":"S2","pixel":[4,9],"side":"high"},
                   {"label":"recent low","pixel":[5,20],"side":"low"}]
        valid = {a["label"]:a["pixel"] for a in anchors}
        refs = chart_references(anchors,valid,lambda y:100-y,{},{},{},"15m")
        by_price = {r["price"]:r for r in refs}
        self.assertEqual(set(by_price),{91,95,80})
        self.assertTrue(all("S2" not in r["name"] for r in refs))
        self.assertTrue(all("not a trigger" in r["use"] and r["timeframe"]=="15m" for r in refs))
        defined = chart_references(anchors,valid,lambda y:100-y,{},
                                   {"S2":{"formula":"2nd swing high","evidence":"wick-verified"}},{},"15m")
        self.assertTrue(any(r["name"].startswith("S2: 2nd swing high") for r in defined))


class AdvancePlanEvidence(unittest.TestCase):
    def test_independent_projections_and_missing_zone(self):
        from advance_plans import planned_area, projections
        a = {"pattern":"zigzag","status":"PENDING","anchors":[(1,110),(2,100),(3,106),(4,99)]}
        b = {"pattern":"zigzag","status":"PENDING","anchors":[(5,120),(6,110),(7,116),(8,114)]}
        primary=next(x for x in projections(a,"15m",approximate=True) if x["wave_role"]=="C" and x["ratio"]==.618)
        alt=next(x for x in projections(b,"15m",approximate=True) if x["wave_role"]=="C" and x["ratio"]==.618)
        self.assertAlmostEqual(primary["price"],99.82)
        self.assertEqual(primary["state"],"TOUCHED")
        self.assertEqual(alt["state"],"PENDING")
        self.assertIsNone(planned_area(None,[primary,alt],"LONG")["range"])
        z={"price_range":[99,101],"timeframe":"15m"}
        self.assertEqual(len(planned_area(z,[primary,primary],"LONG")["supporting_projections"]),1)

    def test_lifecycle_retest_order_and_terminal_states(self):
        from advance_plans import lifecycle
        events=[(1,"ZONE_TOUCHED"),(2,"CLOSED_BREAK"),(2,"CLOSED_RETEST")]
        self.assertEqual(lifecycle(events,expires=6,cutoff=3)[0],"WAIT_RETEST")
        self.assertEqual(lifecycle(events+[(4,"CLOSED_RETEST")],expires=6,cutoff=5)[0],"CONFIRMED")
        self.assertEqual(lifecycle(events+[(4,"INVALIDATED"),(5,"CLOSED_RETEST")],expires=6,cutoff=5)[0],"INVALIDATED")
        self.assertEqual(lifecycle(events+[(6,"CLOSED_RETEST")],expires=6,cutoff=6)[0],"EXPIRED")
