"""Screenshot regression on the deterministic 15m fixture (tests/fixtures/screenshot_15m.py)."""
from copy import deepcopy
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"scripts"))
sys.path.insert(0,str(HERE/"fixtures"))

import screenshot_15m
from screenshot_bundle import bundle, clearance, plan_timeframes


def run(mutate=None):
    tmp = tempfile.TemporaryDirectory()
    config = screenshot_15m.build(Path(tmp.name)/"in")
    config["debug_layers"] = True                       # prompt 12 X4.0: the old layer PNGs only behind the flag
    if mutate:
        mutate(config)
    out = Path(tmp.name)/"out"
    result = bundle(config,out)
    report = (out/f'{config["file_prefix"]}_Plans_MR.md').read_text(encoding="utf-8")
    saved = json.loads((out/f'{config["file_prefix"]}_Report.json').read_text(encoding="utf-8"))
    return tmp,config,out,result,report,saved


def section(report, heading):
    body = report.split(heading,1)[1]
    return body.split("\n## ",1)[0]


class FifteenMinuteScreenshot(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp,cls.config,cls.out,cls.result,cls.report,cls.saved = run()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def plans(self, category):
        return [p for p in self.result["advance_plans"] if p["category"]==category]

    def test_swing_rows_are_empty_wait_without_15m_levels(self):
        swing = self.plans("SWING")
        self.assertEqual([p["direction"] for p in swing],["LONG","SHORT"])
        reference_prices = {round(r["price"],2) for r in self.result["chart_references"]}
        for p in swing:
            self.assertEqual(p["status"],"WAIT")
            for key in ("watch_area","trigger","entry","stop","reward_risk","reference_level"):
                self.assertIsNone(p[key],key)
            self.assertEqual(p["targets"],[])
            self.assertIn("Daily/4H context",p["missing"])
            self.assertIn("1H execution evidence",p["missing"])
        table = section(self.report,"## Swing प्लॅन")
        rows = [l for l in table.splitlines() if l.startswith("| Buy") or l.startswith("| Sell")]
        self.assertEqual(len(rows),2)
        for row in rows:
            cells = [c.strip() for c in row.strip("|").split("|")]
            self.assertEqual(cells[2:8],["—"]*6)
            self.assertTrue(cells[8].startswith("WAIT"))
        numbers = {float(n.replace(",","")) for n in re.findall(r"\d{2},\d{3}\.\d{2}",table)}
        self.assertFalse(numbers & reference_prices)
        for s in self.result["signals"]:
            if s["trade_category"]=="SWING":
                self.assertIsNone(s["reference_level"])
                self.assertIsNone(s["entry_zone"])

    def test_15m_references_live_in_their_own_section(self):
        refs = section(self.report,"## 15m Chart References")
        self.assertIn("trigger, entry किंवा Swing पातळी नाहीत",refs)
        self.assertNotIn("S2",self.report)
        self.assertTrue(all(r["timeframe"]=="15m" for r in self.result["chart_references"]))

    def test_missing_5m_keeps_intraday_wait_with_rule_and_empty_trigger(self):
        for p in self.plans("INTRADAY"):
            self.assertEqual(p["status"],"WAIT")
            self.assertEqual(p["execution_timeframe"],"5m")
            self.assertIsNone(p["trigger"])
            self.assertIsNone(p["entry"])
            self.assertIn("5m execution evidence",p["missing"])
            self.assertIn("LATER",p["trigger_rule"])
        sell = next(p for p in self.plans("INTRADAY") if p["direction"]=="SHORT")
        self.assertIn("below the local higher low",sell["trigger_rule"])
        self.assertIn("bearish 5m close on the retest of that same level",sell["trigger_rule"])
        self.assertIn("execution TF: 5m",self.report)
        self.assertTrue(all(not s["execution_eligible"] and s["trigger_price"] is None for s in self.result["signals"]))

    def test_watch_area_visible_and_separate_from_trigger_and_entry(self):
        sell = next(p for p in self.plans("INTRADAY") if p["direction"]=="SHORT")
        self.assertEqual(sell["watch_area"]["kind"],"POTENTIAL_SUPPLY_ZONE")
        lo,hi = sell["watch_area"]["range"]
        self.assertAlmostEqual(lo,22344); self.assertAlmostEqual(hi,22358)
        self.assertIn("≈ 22,344.00–22,358.00",section(self.report,"## Intraday प्लॅन"))
        self.assertIn("Sell watch area ~22,344-22,358",self.result["drawn_labels"]["Intraday"])
        self.assertEqual(self.result["drawn_labels"]["Swing"],["Swing WAIT | Daily/4H context + 1H execution missing"])

    def test_broken_support_is_a_potential_retest_area(self):
        demand = next(z for z in self.result["visual_zones"] if z["side"]=="Demand")
        self.assertEqual(demand["state"],"BROKEN_BY_LAST_PRICE")
        self.assertEqual(demand["role"],"POTENTIAL_RETEST_AREA")
        self.assertEqual(demand["role_reversal"],"UNVERIFIED")
        self.assertEqual((demand["timeframe"],round(demand["proximal"]),round(demand["distal"])),("15m",22170,22156))
        buy = next(p for p in self.plans("INTRADAY") if p["direction"]=="LONG")
        self.assertIsNone(buy["watch_area"])

    def test_clearance_is_visual_distance_and_trade_clearance_pending(self):
        buy = next(p for p in self.plans("INTRADAY") if p["direction"]=="LONG")
        self.assertEqual(buy["visual_distance"]["label"],"visual distance")
        self.assertEqual(buy["visual_distance"]["from"],"LAST_PRICE")
        self.assertAlmostEqual(buy["visual_distance"]["points"],224)
        self.assertEqual(buy["trade_clearance"]["status"],"PENDING")
        self.assertIsNone(buy["clearance"])
        self.assertIn("(visual distance)",section(self.report,"## Clearance"))

    def test_same_anchors_give_same_values_in_json_report_and_chart(self):
        primary = self.result["primary_count"]
        a = [x["price"] for x in primary["anchor_set"]]
        past = [l for l in self.result["wave_projections"] if l["count_id"]=="P-zigzag" and l["measurement"]=="PAST_A"]
        self.assertEqual([round(l["price"],2) for l in past],[round(a[1]-.618*(a[0]-a[1]),2)])   # VG p.273
        self.assertIn(f'{past[0]["price"]:,.2f}',self.report)
        for level in [l for l in self.result["wave_projections"] if l["count_id"]=="P-zigzag"
                      and l["wave_role"]=="C" and l["measurement"]=="COMPLETION"]:
            self.assertAlmostEqual(level["price"],a[2]+level["ratio"]*(a[1]-a[0]))
            self.assertEqual([p[1] for p in level["anchors"]],a[:3])
        for chart in self.result["chart_levels"]:
            level = next(l for l in self.result["wave_projections"] if l["count_id"]==chart["count_id"]
                         and l["ratio"]==chart["ratio"] and l["wave_role"]=="C")
            self.assertEqual(chart["price"],level["price"])
            self.assertIn(f'{level["price"]:,.1f}',chart["label"])
            self.assertTrue(chart["drawn"],chart)
            self.assertIn(f'{level["price"]:,.2f}',self.report)
        self.assertEqual(self.saved["wave_projections"],json.loads(json.dumps(self.result["wave_projections"])))
        self.assertEqual(self.result["conditional_projections"],
                         [l for l in self.result["wave_projections"] if l["count_id"]=="P-zigzag"
                          and l["wave_role"]=="C" and l["measurement"]=="COMPLETION" and l["ratio"] in (.618,1,1.618)])
        off = next(c for c in self.result["chart_levels"] if c["ratio"]==1.618 and c["count_id"]=="P-zigzag")
        self.assertEqual(off["chart_position"],"BELOW_CHART")
        self.assertIn("chart बाहेर ↓",self.report)

    def test_counts_provisional_alternate_independent_parent_context(self):
        for c in self.result["counts"]:
            self.assertTrue(c["provisional"])
            self.assertNotEqual(c["status"],"PASS")
            self.assertEqual(c["subdivisions"]["status"],"UNVERIFIED")
        flat = next(c for c in self.result["counts"] if c["pattern"]=="flat")
        self.assertEqual(flat["subdivisions"]["required"],"3–3–5")
        alt = self.result["alternate_counts"][0]
        self.assertNotEqual(alt["pixel_anchors"],self.result["primary_count"]["pixel_anchors"])
        self.assertIsNotNone(alt["invalidation_price"])
        self.assertEqual(self.result["parent_context"]["status"],"CONTEXT_ONLY")
        self.assertFalse(any("Wave 4" in str(c.get("pattern")) for c in self.result["alternate_counts"]))
        for count in (self.result["primary_count"],alt):
            xs = [p[0] for p in count["pixel_anchors"]]
            self.assertEqual(xs,sorted(xs))

    def test_pngs_open_at_original_dimensions(self):
        from PIL import Image
        with Image.open(self.config["source"]) as original:
            size = original.size
        self.assertEqual(len(self.result["views"]),6)
        for name in self.result["views"].values():
            with Image.open(self.out/name) as im:
                im.load()
                self.assertEqual(im.size,size)


class InputValidation(unittest.TestCase):
    def test_alternate_on_primary_anchors_is_rejected(self):
        tmp,_,_,result,report,_ = run(lambda c:c["screenshot"].update(alternate_wave_order=["Start","A","B","C"],
                                                                      alternate_pattern="flat"))
        self.addCleanup(tmp.cleanup)
        self.assertEqual(result["alternate_counts"],[])
        self.assertIn("own anchors",result["rejected_alternates"][0]["reason"])
        self.assertIn("Alternate नाकारला",report)

    def test_flat_alternate_without_invalidation_is_rejected(self):
        tmp,_,_,result,_,_ = run(lambda c:c["screenshot"].update(alternate_pattern="flat"))
        self.addCleanup(tmp.cleanup)
        self.assertEqual(result["alternate_counts"],[])

    def test_chronology_and_calibration_are_enforced(self):
        with self.assertRaises(ValueError):
            run(lambda c:c["screenshot"].update(wave_order=["A","Start","B","C"]))
        with self.assertRaises(ValueError):
            run(lambda c:c["screenshot"].update(price_axis=[[22400,140],[22200,340],[22000,540]]))

    def test_displayed_prices_are_distinguished_from_estimates(self):
        tmp,_,_,result,report,_ = run(lambda c:c["screenshot"].update(displayed_prices={"B":22371.5}))
        self.addCleanup(tmp.cleanup)
        b = result["primary_count"]["anchor_set"][2]
        self.assertEqual((b["price"],b["price_source"]),(22371.5,"DISPLAYED_LABEL"))
        self.assertAlmostEqual(b["screenshot_estimate"],22370)
        self.assertIn("chart वर छापलेला भाव",report)
        c1 = next(l for l in result["wave_projections"] if l["count_id"]=="P-zigzag" and l["wave_role"]=="C" and l["ratio"]==1)
        self.assertAlmostEqual(c1["price"],22371.5-300)

    def test_timeframe_override_is_respected(self):
        def mutate(c):
            c["intraday_timeframes"] = {"context":"30m","execution":"3m"}
        tmp,_,_,result,_,_ = run(mutate)
        self.addCleanup(tmp.cleanup)
        intraday = [p for p in result["advance_plans"] if p["category"]=="INTRADAY"]
        self.assertTrue(all(p["execution_timeframe"]=="3m" and "3m" in p["trigger_rule"] for p in intraday))
        with self.assertRaises(ValueError):
            plan_timeframes({"swing_timeframes":{"trigger":"1H"}},"SWING")

    def test_measured_clearance_requires_planned_range_and_verified_zone(self):
        zone = {"side":"Supply","state":"ACTIVE_POTENTIAL","proximal":110,"timeframe":"15m","verified":True}
        visual,trade = clearance("LONG",{"range":[95,100]},None,[zone])
        self.assertIsNone(visual)
        self.assertEqual((trade["status"],trade["value"],trade["basis"]),("MEASURED",10,"WATCH_AREA_EDGE"))
        visual,trade = clearance("LONG",None,104,[zone])
        self.assertEqual((visual["from"],visual["points"],trade["status"]),("LAST_PRICE",6,"PENDING"))
        visual,trade = clearance("LONG",{"range":[95,100]},None,[dict(zone,verified=False)])
        self.assertEqual((visual["label"],trade["status"]),("visual distance","PENDING"))


if __name__=="__main__":
    unittest.main()
