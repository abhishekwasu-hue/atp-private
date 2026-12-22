"""AMW-PARITY (owner decisions PAR-D2 / D3 / D4): the chart reading's plan (ew_plan) - Q1 never "range", the relevance
range, FRESH + STRONG zones, the area from independent measurements, one REZ, the weakening correction (pattern, RSI
divergence when the user's RSI period is set, speed), the commitment candle on the trigger timeframe, READY / WAIT.

Made-up neutral numbers only (no market data, no book or prompt content)."""
import os
import sys
import unittest
from types import SimpleNamespace as NS

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
sys.path.insert(0, os.path.dirname(__file__))

import ew_chart_reading as CR  # noqa: E402
import ew_plan as EP  # noqa: E402
from ew_types import Policy  # noqa: E402
from test_g0_chart_reading import bars, count, td  # noqa: E402
from test_g0_round7 import owner_reading  # noqa: E402

P = Policy()


def bar(t, o, h, lo, c):
    return NS(t=t, open=o, high=h, low=lo, close=c)


def zone(side, low, high, *, formed=10, confirmed=12, state="FRESH", departure=1.0):
    prox, dist = (high, low) if side > 0 else (low, high)
    return {"side": side, "low": low, "high": high, "proximal": prox, "distal": dist, "formed": formed,
            "confirmed": confirmed, "base": [formed], "pattern": "DBR" if side > 0 else "RBD", "departure": departure,
            "state": state}


class D2TrendNeverRange(unittest.TestCase):
    def test_a_correction_inside_a_correction_takes_the_trend_the_larger_one_corrects(self):
        down_wxy = count("double_three", -1, [(1, 300), (2, 200), (3, 260), (4, 190)], complete=False)
        flat_up = count("flat", 1, [(0, 100), (1, 300)], complete=True)
        flat_down = count("flat", -1, [(0, 300), (1, 100)], complete=True)
        self.assertEqual(CR.q1_trend(down_wxy, flat_up), 0)               # the earlier reading kept for build()
        self.assertEqual(EP.decided_q1(down_wxy, flat_up), -1)            # the larger up correction corrects a down trend
        self.assertEqual(EP.decided_q1(down_wxy, flat_down), 1)

    def test_every_other_case_is_unchanged(self):
        imp_up = count("impulse", 1, [(0, 100), (1, 300)], complete=True)
        down_wxy = count("double_three", -1, [(1, 300), (2, 200), (3, 260), (4, 190)], complete=False)
        imp_down = count("impulse", -1, [(1, 300), (2, 200)], complete=False)
        for w, lg in ((down_wxy, None), (down_wxy, imp_up), (imp_down, None), (imp_down, imp_up)):
            self.assertEqual(EP.decided_q1(w, lg), CR.q1_trend(w, lg))
        self.assertEqual(EP.decided_q1(None, imp_up), 1)                  # no working direction: the larger motive's
        self.assertEqual(EP.decided_q1(None, None), 0)                    # nothing to read

    def test_build_with_decide_never_says_range(self):
        cur = count("zigzag", 1, [(4, 1000), (5, 1080), (6, 1040), (7, 1100)], complete=False, inval=1040)
        rows = bars([(t, 1210 - 10 * t, 1190 - 10 * t, 1200 - 10 * t) for t in (1, 2, 3)] +
                    [(4, 1010, 1000, 1005), (5, 1080, 1070, 1075), (6, 1050, 1040, 1045), (7, 1100, 1090, 1095)])
        self.assertEqual(CR.build(td(cur), rows, P)["trend"], "range")
        self.assertIn(CR.build(td(cur), rows, P, decide=True)["trend"], ("up", "down"))

    def test_the_owner_shape_reading_has_a_side_and_a_plan_on_every_chart(self):
        out = owner_reading()
        for tf, r in out.items():
            self.assertIn(r["trend"], ("up", "down"), tf)
            self.assertNotEqual(r["trend"], "range")
            plan = r["plan"]
            self.assertEqual(plan["q4"]["status"] in ("READY", "WAIT", "NO_TRADE"), True)
            area = plan["area"]
            if area is None:                                   # no agreeing members: WAIT names "no area"
                self.assertEqual(plan["q4"]["missing"][0], "no area")
            else:
                self.assertGreaterEqual(len(set(area["measures"])), 2)
                self.assertLessEqual(area["low"], area["high"])
                prices = [m["price"] for m in area["basis"]]             # edges = its own members (AREA-Q1)
                self.assertEqual((area["low"], area["high"]), (min(prices), max(prices)))
            self.assertEqual(r["commitment"], plan["q4"]["text"])


class Settings(unittest.TestCase):
    def test_plan_settings_are_checked(self):
        for bad in ({"relevance_pct": 0}, {"relevance_bars": 0}, {"divergence_width": 0},
                    {"commitment_body_share": 2}, {"plan_rsi_period": 1}, {"correction_slower_ratio": 0}):
            with self.assertRaises(ValueError):
                Policy(**bad)
        self.assertIsNone(Policy().plan_rsi_period)                  # RSI divergence only with the user's period
        self.assertEqual((Policy().plan_timeframe, Policy().trigger_timeframe), ("15m", "5m"))


class P1Relevance(unittest.TestCase):
    def test_the_larger_of_the_daily_range_and_the_percentage(self):
        daily = [bar(t, 100, 110, 90, 100) for t in range(20)]               # 20 points a day
        r = EP.relevance(daily, 100.0, P)
        self.assertEqual((r["half"], r["by"], r["low"], r["high"]), (20.0, "range", 80.0, 120.0))
        r = EP.relevance([], 100.0, P)                                       # no daily bars: the percentage alone
        self.assertEqual((r["half"], r["by"]), (2.0, "percent"))
        r = EP.relevance(daily, 100.0, Policy(relevance_multiplier=.05, relevance_pct=3.0))
        self.assertEqual((r["half"], r["by"]), (3.0, "percent"))


class ZoneOneCandle(unittest.TestCase):
    """Owner ZONE-1C: a zone spans ONE candle - the origin (last base) candle before the departure - never the merged
    base."""
    POL = {"atr_period": 2, "base_body": .5, "base_width_atr": 1, "departure_atr": 1, "departure_body": .6,
           "plotting": "full_range", "max_base_candles": 5, "validity_close": False}
    ROWS = [dict(t=1, open=104.0, high=104.5, low=102.5, close=103.0),
            dict(t=2, open=103.0, high=103.2, low=99.8, close=100.0),       # leg in
            dict(t=3, open=99.4, high=100.0, low=98.0, close=99.0),         # base 1
            dict(t=4, open=98.5, high=99.0, low=97.0, close=98.2),          # base 2
            dict(t=5, open=98.9, high=99.5, low=97.5, close=99.2),          # base 3 = the origin candle
            dict(t=6, open=99.3, high=104.2, low=99.2, close=104.0),        # departure
            dict(t=7, open=104.0, high=104.6, low=103.6, close=104.3)]

    def _zone(self, span):
        got = [z for z in EP.zones(self.ROWS, self.POL, span) if z["side"] == 1]
        self.assertEqual(len(got), 1)
        return got[0]

    def test_a_multi_candle_base_gives_the_origin_candles_high_to_low_only(self):
        z = self._zone("wick")
        self.assertEqual((z["low"], z["high"], z["base"], z["formed"], z["confirmed"]), (97.5, 99.5, [5], 5, 6))
        self.assertEqual((z["proximal"], z["distal"], z["state"]), (99.5, 97.5, "FRESH"))

    def test_the_body_option(self):
        z = self._zone("body")
        self.assertEqual((z["low"], z["high"]), (98.9, 99.2))
        with self.assertRaises(ValueError):
            EP.zones(self.ROWS, self.POL, "merged")
        with self.assertRaises(ValueError):
            Policy(zone_span="merged")


class P2Zones(unittest.TestCase):
    SW = [NS(t=40, price=130.0, kind="HIGH"), NS(t=50, price=105.0, kind="LOW")]

    def test_only_fresh_and_strong_zones_are_active(self):
        fresh = zone(1, 100, 104)
        tested = zone(1, 100, 104, state="TESTED")
        self.assertEqual(EP.active([fresh, tested], self.SW, None), [fresh])

    def test_a_base_without_a_completed_move_is_not_a_zone(self):
        self.assertFalse(EP.strong(zone(1, 100, 104, formed=44, confirmed=45), self.SW, None))   # no swing high after it

    def test_a_base_inside_the_running_correction_is_not_a_zone(self):
        z = zone(1, 100, 104, formed=22, confirmed=23)
        self.assertTrue(EP.strong(z, self.SW, None))
        self.assertFalse(EP.strong(z, self.SW, {"side": 1, "start_t": 21}))          # the down correction since t 21
        self.assertTrue(EP.strong(z, self.SW, {"side": -1, "start_t": 21}))          # the other side is not affected

    def test_the_nearest_zone_above_and_below_inside_the_range(self):
        zs = [zone(1, 90, 92), zone(1, 95, 97), zone(-1, 105, 107), zone(-1, 110, 112), zone(1, 50, 52)]
        got = EP.nearest_two(zs, 100.0, {"low": 80.0, "high": 120.0})
        self.assertEqual([(z["low"], z["high"]) for z in got], [(95, 97), (105, 107)])
        self.assertEqual(EP.nearest_two([zone(1, 50, 52)], 100.0, {"low": 80.0, "high": 120.0}), [])

    def test_zones_are_found_on_the_timeframes_own_bars(self):
        rows = [{"t": i, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0} for i in range(1, 20)]
        rows += [{"t": 20, "open": 100.0, "high": 100.5, "low": 95.0, "close": 95.5},          # leg-in (drop)
                 {"t": 21, "open": 95.5, "high": 95.9, "low": 95.2, "close": 95.6},           # base
                 {"t": 22, "open": 95.7, "high": 101.5, "low": 95.6, "close": 101.4},         # leg-out (rally)
                 {"t": 23, "open": 101.4, "high": 103.0, "low": 101.0, "close": 102.8}]       # away from the zone
        found = EP.zones(rows, None)
        self.assertTrue(any(z["side"] == 1 and z["state"] == "FRESH" and z["pattern"] == "DBR" for z in found), found)


class P3Area(unittest.TestCase):
    LEG = {"start": 100.0, "end": 200.0, "start_t": 1, "end_t": 10}
    TOL = P.cluster_tolerance * 100.0                            # the agreement band: tolerance x the corrected leg

    def test_every_candidate_and_the_tightest_two_kinds_nearest_price(self):
        sw = [NS(t=5, price=150.0, kind="LOW"), NS(t=6, price=120.0, kind="LOW")]
        labels = [{"t": 7, "price": 160.0, "label": "(iv)", "degree": 1}, {"t": 12, "price": 165.0, "label": "iv"}]
        basis = EP.members(1, 180.0, self.LEG, swings=sw, policy=P, projections=[140.0, 300.0], labels=labels,
                           channel=170.0, zone_list=[zone(1, 150, 155), zone(-1, 185, 190)])
        got = sorted((m["kind"], m["price"]) for m in basis)
        self.assertEqual(got, sorted([("retracement", 138.2), ("retracement", 150.0), ("retracement", 161.8),
                                      ("swing", 120.0), ("swing", 150.0), ("projection", 140.0),
                                      ("fourth_wave", 160.0), ("channel", 170.0), ("zone", 155.0)]))
        area = EP.area_of(1, basis, None, 180.0)
        # retracement 150 and swing 150 coincide (width 0): the tightest pair of two kinds; nothing else lies inside it
        self.assertEqual((area["side"], area["low"], area["high"], area["width"]), ("demand", 150.0, 150.0, 0.0))
        self.assertEqual(sorted(area["measures"]), ["retracement", "swing"])
        self.assertIsNone(area["tolerance"])

    def test_far_apart_members_still_make_the_area_with_their_edges(self):
        # AREA-Q1 (owner 17 Dec, prompt v2.9 section 8): no agreement tolerance - two kinds 55 points apart are the area
        basis = EP.members(1, 180.0, self.LEG, swings=[NS(t=5, price=120.0, kind="LOW")], policy=P, channel=175.0)
        area = EP.area_of(1, basis, EP.cluster_band(self.LEG, P), 180.0)
        self.assertEqual((area["low"], area["high"]), (161.8, 175.0))          # the tightest pair: retracement + channel
        self.assertEqual(area["measures"], ["retracement", "channel"])

    def test_one_kind_alone_is_no_area(self):
        basis = EP.members(1, 180.0, self.LEG, swings=[], policy=P)
        self.assertEqual({m["kind"] for m in basis}, {"retracement"})
        self.assertIsNone(EP.area_of(1, basis, None, 180.0))
        self.assertIsNone(EP.area_of(1, [], None, 180.0))

    def test_a_swing_and_a_zone_alone_are_no_area(self):
        # ENG-COUNT (owner 22 Dec): the area is where the correction is expected to end - an Elliott measurement of it
        # (retracement, fourth wave, projection, channel) is in every area; two chart prices alone are not
        cands = [{"kind": "swing", "price": 110.0}, {"kind": "zone", "price": 111.0}]
        self.assertIsNone(EP.area_of(1, cands, None, 170.0))
        cands.append({"kind": "retracement", "price": 140.0})
        area = EP.area_of(1, cands, None, 170.0)
        self.assertEqual((area["low"], area["high"]), (111.0, 140.0))

    def test_close_members_give_a_tight_band(self):
        basis = EP.members(1, 180.0, self.LEG, swings=[NS(t=5, price=151.0, kind="LOW")], policy=P)
        area = EP.area_of(1, basis, None, 180.0)
        self.assertEqual((area["low"], area["high"], area["width"]), (150.0, 151.0, 1.0))

    def test_kinds_inside_the_pair_join_it_and_ties_go_nearest_price(self):
        cands = [{"kind": "retracement", "price": 100.0}, {"kind": "swing", "price": 110.0},
                 {"kind": "zone", "price": 105.0}, {"kind": "retracement", "price": 150.0},
                 {"kind": "channel", "price": 160.0}]
        area = EP.area_of(1, cands, None, 170.0)
        # 100-105 and 150-160 (ENG-COUNT: 105-110 is a zone and a swing - no Elliott measurement, never an area)
        self.assertEqual((area["low"], area["high"]), (100.0, 105.0))
        cands.append({"kind": "projection", "price": 107.0})
        area = EP.area_of(1, cands, None, 170.0)
        self.assertEqual((area["low"], area["high"], area["measures"]), (105.0, 107.0, ["zone", "projection"]))

    def test_the_band_is_always_two_kinds_with_member_edges(self):
        import random
        rnd = random.Random(7)
        kinds = ["retracement", "swing", "projection", "fourth_wave", "channel", "zone"]
        for _ in range(300):
            cands = [{"kind": rnd.choice(kinds), "price": round(rnd.uniform(100, 200), 2)} for _ in range(rnd.randint(0, 12))]
            last = rnd.uniform(100, 200)
            area = EP.area_of(1, cands, None, last)
            # READY-Q1: a demand pair wholly above price (passed through) is never the area
            # ENG-COUNT: each pair holds at least one Elliott measurement of the correction
            ok = [(a, b) for a in cands for b in cands if a["kind"] != b["kind"] and min(a["price"], b["price"]) <= last
                  and {a["kind"], b["kind"]} & set(EP.ELLIOTT_MEASURES)]
            if not ok:
                self.assertIsNone(area)
                continue
            self.assertLessEqual(area["low"], last)
            self.assertGreaterEqual(len(set(area["measures"])), 2)
            self.assertEqual(len(area["measures"]), len(set(area["measures"])))
            prices = [m["price"] for m in area["basis"]]
            self.assertEqual((area["low"], area["high"]), (min(prices), max(prices)))
            pairs = [abs(a["price"] - b["price"]) for a, b in ok]
            self.assertAlmostEqual(area["width"], round(min(pairs), 2), places=2)   # never wider than the tightest pair

    def test_the_down_side_mirrors(self):
        leg = {"start": 200.0, "end": 100.0, "start_t": 1, "end_t": 10}
        basis = EP.members(-1, 120.0, leg, swings=[NS(t=5, price=150.0, kind="HIGH")], policy=P)
        area = EP.area_of(-1, basis, None, 120.0)
        self.assertEqual((area["side"], area["low"], area["high"]), ("supply", 150.0, 150.0))

    def test_no_area_is_a_wait_that_names_it(self):
        weak = {"pattern": True, "divergence": True, "slower": True}
        got = EP.q4(1, False, weak, {"seen": False}, False, has_area=False)
        self.assertEqual(got["status"], "WAIT")
        self.assertEqual(got["missing"][0], "no area")
        self.assertNotIn("price has not reached the area", got["missing"])


class P4Rez(unittest.TestCase):
    AREA = {"side": "demand", "low": 140.0, "high": 170.0, "basis": [{"kind": "swing", "price": 150.0},
                                                                     {"kind": "retracement", "price": 161.8}]}

    def test_one_rez_ranked_origin_then_confluence_then_leg_out(self):
        leg = {"start": 145.0, "end": 200.0, "start_t": 1, "end_t": 10}
        a = zone(1, 148, 152, departure=3.0)                     # one member inside
        b = zone(1, 143, 146, departure=1.0)                     # holds the leg's start
        c = zone(1, 160, 163, departure=5.0)                     # one member inside, stronger leg-out
        d = zone(-1, 150, 155)                                   # the other side
        got = EP.refined(self.AREA, 1, 130.0, leg, {"5m": [a, c, d], "15m": [b]})
        self.assertEqual((got["low"], got["tf"], got["origin"]), (143, "15m", True))
        got = EP.refined(self.AREA, 1, 130.0, None, {"5m": [a, c, d]})
        self.assertEqual((got["low"], got["confluence"]), (160, 1))

    def test_up_to_the_rule_level_and_none_outside(self):
        self.assertEqual(EP.refined(self.AREA, 1, 130.0, None, {"5m": [zone(1, 132, 138)]})["low"], 132)
        self.assertIsNone(EP.refined(self.AREA, 1, None, None, {"5m": [zone(1, 132, 138), zone(1, 175, 178)]}))


class P5Weakening(unittest.TestCase):
    def rows(self):
        """A rise to 200 (t 1-10), then a correction: a swing low, a bounce, and a lower low on a slower, choppy fall."""
        out = [{"t": t, "open": 100 + 10 * (t - 1), "high": 100 + 10 * t, "low": 100 + 10 * (t - 1) - 1,
                "close": 100 + 10 * t} for t in range(1, 11)]
        seq = [190, 180, 170, 160, 166, 172, 168, 164, 166, 161, 163, 158, 160, 156, 159, 163, 166]
        prev = 200.0
        for k, c in enumerate(seq):
            out.append({"t": 11 + k, "open": prev, "high": max(prev, c) + .5, "low": min(prev, c) - .5, "close": c})
            prev = c
        return out

    def test_divergence_is_evaluated_only_with_the_users_rsi_period(self):
        self.assertIsNone(EP.divergence(self.rows(), 1, 10, None, 2))
        got = EP.divergence(self.rows(), 1, 10, 3, 2)
        self.assertEqual(got, {"seen": True, "kind": "bullish"})
        self.assertFalse(EP.divergence(self.rows()[:24], 1, 10, 3, 2)["seen"])     # the low is the newest bar
        self.assertFalse(EP.divergence(self.rows(), -1, 10, 3, 2)["seen"])        # no higher high in a down move

    def test_pattern_and_speed(self):
        top = {"wave": {"label": "C", "state": "forming", "pattern": "zigzag"}, "_anchors": [(1, 200.0), (2, 150.0),
                                                                                              (3, 180.0), (4, 160.0)]}
        leg = {"start": 100.0, "end": 200.0}
        w = EP.weakening(top, 1, leg, {"extreme": 155.0, "bars": 20, "leg_bars": 10}, P, rsi=None)
        self.assertEqual((w["pattern"], w["divergence"], w["slower"], w["ratio"]), (True, None, True, .225))
        w = EP.weakening(dict(top, wave={"label": "B", "state": "forming", "pattern": "zigzag"}), 1, leg,
                         {"extreme": 100.0, "bars": 2, "leg_bars": 10}, P, rsi={"seen": False})
        self.assertEqual((w["pattern"], w["divergence"], w["slower"]), (False, False, False))
        inner = [{"t": 5, "price": 1.0, "label": "c?", "degree": 1}]
        w = EP.weakening(dict(top, wave={"label": "2", "state": "forming", "pattern": "impulse"}), 1, leg, None, P,
                         rsi=None, plan_labels=inner)
        self.assertTrue(w["pattern"])                                  # wave 2's own last leg (c) is forming


class P6P7CommitmentAndQ4(unittest.TestCase):
    BAND = {"low": 100.0, "high": 110.0}

    def test_a_decisive_close_out_of_the_band_after_it_was_reached(self):
        reach = bar(5, 108, 109, 101, 104)
        good = bar(6, 104, 113, 103, 112.5)
        self.assertTrue(EP.commitment(1, self.BAND, [reach, good], 4, P)["seen"])
        self.assertFalse(EP.commitment(1, self.BAND, [reach, bar(6, 104, 113, 103, 109)], 4, P)["seen"])  # inside
        self.assertFalse(EP.commitment(1, self.BAND, [reach, bar(6, 110.5, 120, 103, 112)], 4, P)["seen"])  # small body
        self.assertFalse(EP.commitment(1, self.BAND, [bar(5, 112, 115, 111, 113), bar(6, 112, 116, 111.5, 115.8)], 4,
                                       P)["seen"])                                                      # never reached
        self.assertTrue(EP.commitment(-1, self.BAND, [bar(5, 104, 109, 101, 108), bar(6, 106, 107, 96, 96.5)], 4,
                                      P)["seen"])

    def test_ready_only_when_every_step_holds(self):
        weak = {"pattern": True, "divergence": None, "slower": True}
        seen = {"seen": True}
        self.assertEqual(EP.q4(1, True, weak, seen, False)["status"], "READY")
        got = EP.q4(1, False, dict(weak, divergence=False), {"seen": False}, False)
        self.assertEqual(got["status"], "WAIT")
        self.assertEqual(got["missing"], ["price has not reached the area", "no RSI divergence",
                                          "no commitment candle closing up out of the area yet"])
        self.assertEqual(EP.q4(1, True, weak, seen, True)["status"], "NO_TRADE")
        for text in (EP.q4(1, True, weak, seen, False)["text"], got["text"]):
            self.assertNotRegex(text.lower(), r"\b(buy|sell|target|stop)")


if __name__ == "__main__":
    unittest.main()
