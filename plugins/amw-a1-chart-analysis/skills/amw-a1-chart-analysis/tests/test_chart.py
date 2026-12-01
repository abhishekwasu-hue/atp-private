"""Synthetic unit tests. Historical CSV replay is run separately."""
import sys
from pathlib import Path
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))

from analyze import analyze, commentary, replay
from market import (Bar, Pivot, Zone, clusters, fibonacci, indicator_evidence,
                    opposing, pivots, pullback, zone_state)
from overlay import render, screenshot_counts
from waves import Result, validate


class Waves(unittest.TestCase):
    def test_impulse(self):
        for side in (1,-1):
            points = [100+side*x for x in (0,10,5,23,14,26)]
            self.assertEqual(validate("impulse",points,subdivisions=(5,3,5,3,5),complete=True).status,Result.PASS)

    def test_overlap_and_shortest(self):
        r = validate("impulse",[0,10,7,12,9,20],complete=True)
        self.assertEqual(r.rules["wave_4_territory"],Result.FAIL)
        self.assertEqual(r.rules["wave_3_not_shortest"],Result.FAIL)
        self.assertEqual(r.status,Result.FAIL)

    def test_leading_and_ending(self):
        points = [0,10,4,13,8,14]
        kwargs = dict(complete=True,times=range(6))
        self.assertEqual(validate("leading",points,position="1",subdivisions=(5,3,5,3,5),**kwargs).status,Result.PASS)
        self.assertEqual(validate("ending",points,position="C",subdivisions=(3,3,3,3,3),**kwargs).status,Result.PASS)
        self.assertEqual(validate("ending",points,position="1",subdivisions=(3,3,3,3,3),**kwargs).status,Result.FAIL)

    def test_expanding_diagonal(self):
        count = validate("leading",[0,10,2,15,5,20],position="1",times=range(6),
                         subdivisions=(5,3,5,3,5),complete=True)
        self.assertEqual(count.status,Result.PASS)
        self.assertEqual(count.pattern,"leading_expanding")

    def test_zigzag_vs_flat(self):
        r = validate("zigzag",[100,80,104,75],subdivisions=(5,3,5),complete=True)
        self.assertEqual(r.rules["B_retracement"],Result.FAIL)
        self.assertAlmostEqual(r.b_retracement,1.2)
        for end,name in [(75,"expanded_flat"),(85,"running_flat")]:
            self.assertEqual(validate("flat",[100,80,104,end],subdivisions=(3,3,5),complete=True).pattern,name)
        self.assertEqual(validate("flat",[100,80,99,79],subdivisions=(3,3,5),complete=True).pattern,"regular_flat")
        self.assertEqual(validate("flat",[100,80,104,85]).pattern,"flat_family_subtype_provisional")
        self.assertEqual(validate("flat",[100,80,104,85],complete=True).status,Result.INSUFFICIENT_DATA)

    def test_triangle_in_combination(self):
        tri = [0,10,2,8,4,7]
        kwargs = dict(subdivisions=(3,3,3,3,3),complete=True)
        self.assertEqual(validate("triangle",tri,position="2",**kwargs).status,Result.FAIL)
        triangle = validate("triangle",tri,position="FINAL_Y",**kwargs)
        zig = validate("zigzag",[0,5,2,8],subdivisions=(5,3,5),complete=True)
        self.assertEqual(triangle.status,Result.PASS)
        self.assertEqual(validate("double_three",[0,8,3,10],children=[zig,zig,triangle],complete=True).status,Result.PASS)
        self.assertEqual(validate("double_three",[0,8,3,10],children=[triangle,zig,zig],complete=True).status,Result.FAIL)
        self.assertEqual(validate("double_zigzag",[0,8,3,10],children=[zig,zig,triangle],complete=True).status,Result.FAIL)


class Market(unittest.TestCase):
    def test_fibonacci(self):
        a = fibonacci("ABC",(1,100),(2,120),(3,115),timeframe="1D")
        equality = next(x for x in a if x["ratio"]==1)
        self.assertEqual(equality["price"],135)
        self.assertEqual(equality["formula"],"C+r*(B-A)")
        self.assertEqual(clusters(a+a,4),[])
        b = fibonacci("another",(4,100),(5,120),(6,115),timeframe="1H")
        self.assertTrue(clusters(a+b,0))

    def test_wick_and_close(self):
        z = Zone(1,90,100,1,2,"DBR","full_range")
        wick = Bar(3,103,104,89,101)
        close = Bar(4,99,101,86,87)
        self.assertEqual(zone_state(z,[])["state"],"FRESH")
        hit = zone_state(z,[wick])
        self.assertEqual(hit["state"],"TESTED")
        self.assertGreater(hit["penetration"],1)
        self.assertEqual(zone_state(z,[wick,close])["invalidation_state"],"INVALIDATED")
        self.assertEqual(opposing(1,110,[Zone(-1,113,120,1,2,"RBD","full_range")])[0],3)

    def test_shift_retest_mirror_and_invalidation(self):
        for side in (1,-1):
            def bar(t,o,h,l,c):
                return Bar(t,o,h,l,c) if side==1 else Bar(t,200-o,200-l,200-h,200-c)
            z = Zone(side,90 if side==1 else 100,100 if side==1 else 110,1,2,"DBR","full_range")
            path = [bar(3,102,104,96,101),bar(4,102,108,101,107),bar(5,104,109,103,108)]
            kwargs = dict(context=Result.PASS,shift=Result.PASS,count_conflict=False,
                          clearance=20,minimum=10,indicator_gate=Result.PASS)
            def decision(bars, **overrides):
                return pullback(bars,side,z,105 if side==1 else 95,3,**(kwargs|overrides))[0]
            self.assertEqual(decision(path[:2]),"WAIT")
            self.assertEqual(decision(path),"SETUP_CONFIRMED")
            self.assertEqual(decision(path,context=Result.PENDING),"WAIT")
            self.assertEqual(decision(path,count_conflict=True),"WAIT")
            self.assertEqual(decision(path+[bar(6,107,108,102,103)]),"INVALIDATED")

    def test_replay(self):
        prices = [10,11,15,11,10,9,10,12]
        bars = [{"t":t,"open":p,"high":p+1,"low":p-1,"close":p} for t,p in enumerate(prices,1)]
        settings = {"instrument":"synthetic","timeframes":["1D"],"pivot_width":1}
        full = analyze(settings|{"as_of":3,"ohlc":{"1D":bars}})
        prefix = analyze(settings|{"as_of":3,"ohlc":{"1D":bars[:3]}})
        self.assertEqual(full,prefix)
        point = next(pivots([Bar(**r) for r in bars],1))
        self.assertEqual((point.t,point.known),(3,4))

    def test_matched_rsi(self):
        bars = [Bar(t,p,p+1,p-1,p) for t,p in enumerate([11,10,13,9,12],1)]
        pts = [Pivot(2,3,9,-1),Pivot(4,5,8,-1)]
        samples = [{"t":2,"known":2,"rsi":25},{"t":4,"known":4,"rsi":33}]
        result = indicator_evidence(bars,pts,samples)
        self.assertEqual(result["divergences"][0]["kind"],"Regular Bullish")
        self.assertEqual(result["divergences"][0]["known"],5)

    def test_json_zone_roundtrip(self):
        from dataclasses import asdict
        import json
        original = Zone(1,90,100,1,2,"RBR","full_range",base=(1,))
        self.assertEqual(original,Zone(**json.loads(json.dumps(asdict(original)))))

    def test_full_json_path_and_first_signal(self):
        def rows(prices):
            return [{"t":t,"open":p,"close":p,"low":p-1,"high":p+1}
                    for t,p in enumerate(prices,1)]
        htf = rows([10,13,11,15,12,17,14,18])
        local = rows([115,125,110,120,105,110,98,103,112,112,114])
        local[9].update(open=110,low=109)
        demand = {"side":1,"low":96,"high":100,"formed":1,"confirmed":2,
                  "pattern":"DBR","plotting":"full_range","base":[1]}
        supply = {"side":-1,"low":130,"high":135,"formed":1,"confirmed":2,
                  "pattern":"RBD","plotting":"full_range","base":[1]}
        data = {"as_of":11,"timeframes":["1H","5m"],"pivot_width":1,"external_pivot_width":1,
                "ohlc":{"1H":htf,"5m":local},"zones":{"1H":[supply],"5m":[demand]},
                "setup":{"side":1,"zone":demand,"visit":7,"level":111,"minimum_clearance":10,
                         "indicator_gate":{"status":"PASS","known":10}}}
        before,accepted,later = replay(data,[9,10,11])
        self.assertEqual(before["status"],"WAIT")
        self.assertEqual(accepted["status"],"SETUP_CONFIRMED")
        self.assertEqual(later["signal_at"],accepted["signal_at"])
        self.assertEqual(later["entry_price"],accepted["entry_price"])
        self.assertEqual(accepted["signal_at"],10)
        self.assertEqual(later["invalidation"],96)
        self.assertTrue(later["a1"])

    def test_multitimeframe_conflict(self):
        def rows(prices):
            return [{"t":t,"open":p,"close":p,"low":p-1,"high":p+1}
                    for t,p in enumerate(prices,1)]
        up = rows([10,13,11,15,12,17,14,18])
        down = rows([20-p["open"] for p in up])
        r = analyze({"as_of":8,"timeframes":["1H","15m","5m"],"external_pivot_width":1,
                     "ohlc":{"1H":up,"15m":down}})
        self.assertTrue(r["evidence"]["mtf"]["conflict"])
        self.assertEqual(r["evidence"]["mtf"]["missing"],["5m"])
        self.assertEqual(r["status"],"WAIT")

    def test_missing(self):
        result = analyze({"as_of":1})
        self.assertEqual(result["status"],"WAIT")
        self.assertFalse(result["a1"])
        text = commentary(result)
        self.assertIn("N/A",text)
        self.assertLessEqual(len(text.split("**संक्षिप्त टिप्पणी**")[1].split()),80)


class Overlay(unittest.TestCase):
    def test_abb_screen_measured_anchors(self):
        # Observed pixels from the ABB India Daily regression source.
        axis = [(6000,354),(6400,295),(7200,177),(7600,118)]
        for b in [(850,72),(945,77)]:
            points = [(428,88),(522,330),b,(1279,271)]
            zig,flat = screenshot_counts((68,12,1360,375),axis,[
                {"pattern":p,"pixels":points} for p in ("zigzag","flat")
            ])
            self.assertEqual(zig["rules"]["B_retracement"],Result.FAIL)
            self.assertGreater(flat["b_retracement"],1)
            self.assertEqual(flat["pattern"],"flat_family_subtype_provisional")
            self.assertEqual(flat["status"],Result.PENDING)

    def test_invalid_axis(self):
        with self.assertRaises(ValueError):
            screenshot_counts((0,0,200,100),[(1,70),(2,60),(3,20)],[])

    def test_pixels_and_collision(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as directory:
            source,destination = (Path(directory)/name for name in ("src.png","out.png"))
            Image.new("RGB",(240,140),"white").save(source)
            content = source.read_bytes()
            marks = [{"layer":"Elliott Wave","points":[(5,20)],"label":name} for name in ("A","B","C")]
            spec = {"plot":(10,10,230,130),"price_axis":[(10,110),(20,70),(30,30)],
                    "time_axis":[(1,30),(5,100),(8,180)],"items":marks,
                    "layer":"Elliott Wave"}
            render(source,destination,spec)
            with Image.open(destination) as im:
                self.assertEqual(im.size,(240,140))
                self.assertEqual(im.getpixel((100,70))[:3],(40,85,220))
                self.assertEqual(im.getpixel((5,5))[:3],(255,255,255))
            self.assertEqual(source.read_bytes(),content)
            spec["layer"] = "Clean Chart"
            render(source,destination,spec)
            with Image.open(destination) as im:
                self.assertEqual(im.getpixel((100,70))[:3],(255,255,255))


if __name__=="__main__":
    unittest.main()
