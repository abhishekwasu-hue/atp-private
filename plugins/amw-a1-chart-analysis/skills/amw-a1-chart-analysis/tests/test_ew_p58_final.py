"""Orders 5-8 final gaps (engine reach): every rule / guide below is driven through the engine functions that
ew_engine.run -> ew_full.analyze calls, on made-up neutral numbers in both directions. The answer-key variants read the
private keys (tests/private_keys.py) in test_ew_p58_final_keys.py and skip without AMW_TRADE_DATA.

O5 S1 / S2 / L1 (ew_engine.run_group, analyze.py --group), O5 K-J (wider_bars in ew_engine.run), O5 L2 (ew_engine.run
to a drawn target zone), O8 E6 (orthodox measuring point), F6 (lesser second wave), F8 (triangle apex), F10 (wave 4's
extreme), F14 (commodity wave-4 triangle, overlapping phases), K-E4 (the following three is B)."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
sys.path.insert(0, os.path.dirname(__file__))

import ew_engine as EN  # noqa: E402
import ew_ewp as E  # noqa: E402
import ew_full as FULL  # noqa: E402
import ew_guides as G  # noqa: E402
import ew_readings as RD  # noqa: E402
from ew_matrix import correction_matrix  # noqa: E402
from ew_types import FAIL, HIGH, INSUFFICIENT, LOW, PASS, WARN, Policy  # noqa: E402
from test_ew_prompt6_gaps import IMPULSE, _count, _swings, mirror_bars, path  # noqa: E402

TOP = 1000.0
# Made-up shapes (searched on neutral numbers, not taken from any key or chart).
ZONE_SHAPE = [100, 165, 134, 306, 237, 291, 265]                      # 0-1-2-3, then A and B of a wave 4, C going
AFTER_FIVE = [300, 340, 325, 380, 365, 420, 405, 412, 380, 390, 370, 390, 380, 402, 395]   # five up, five down, three


def m(prices, mirror):
    return [TOP - p for p in prices] if mirror else list(prices)


class S1GroupEngine(unittest.TestCase):
    """S1 / S2 / L1: related instruments in one engine run; the Comparison section is in the Marathi tables."""

    def test_group_run_prints_the_comparison(self):
        bars = path(IMPULSE)
        data = {"ew_policy": {"instrument_groups": {"index and sector": ["X", "Y"]}}}
        got = EN.run_group({"X": (bars, {}), "Y": (path(ZONE_SHAPE), {})}, data)
        comp = got["comparisons"]["index and sector"]
        self.assertEqual([r["instrument"] for r in comp["table"]], ["X", "Y"])
        self.assertEqual(comp["rejected"], [])                                     # S2: never a reject
        for name in ("X", "Y"):
            text = got["reports"][name]["full"]["marathi"]
            self.assertIn("## Comparison (संबंधित instruments: index and sector)", text)
            self.assertIn("| X |", text)
            self.assertIn("| Y |", text)
            self.assertEqual(got["reports"][name]["full"]["comparisons"]["index and sector"], comp)
        # one member present: no comparison, no section; the single-instrument run is unchanged
        one = EN.run_group({"X": (bars, {})}, data)
        self.assertEqual(one["comparisons"], {})
        self.assertNotIn("## Comparison", one["reports"]["X"]["full"]["marathi"])
        self.assertEqual(one["reports"]["X"]["primary"], EN.run(bars, {})["primary"])

    def test_direction_switch_is_context_unless_scored(self):
        bars = path(IMPULSE)
        inst = {"X": (bars, {}), "Y": (mirror_bars(bars), {}), "Z": (bars, {})}
        groups = {"g": ["X", "Y", "Z"]}
        off = EN.run_group(inst, {"ew_policy": {"instrument_groups": groups}})["comparisons"]["g"]
        on = EN.run_group(inst, {"ew_policy": {"instrument_groups": groups, "compare_direction_scored": True,
                                               "direction_disagree_factor": .5}})["comparisons"]["g"]
        w_off = {r["instrument"]: r["weight"] for r in off["table"]}
        w_on = {r["instrument"]: r["weight"] for r in on["table"]}
        self.assertEqual((off["direction"], off["direction_scored"]), ("DISAGREE", False))
        self.assertEqual(w_on["Y"], round(w_off["Y"] * .5, 1))                       # against the majority only
        self.assertEqual((w_on["X"], w_on["Z"]), (w_off["X"], w_off["Z"]))
        self.assertEqual((off["rejected"], on["rejected"]), ([], []))

    def test_cli_group_report(self):
        import analyze
        bars = path(IMPULSE)
        with tempfile.TemporaryDirectory() as tmp:
            csv_path = os.path.join(tmp, "y.csv")
            with open(csv_path, "w", encoding="utf8") as fh:
                fh.write("t,open,high,low,close\n")
                for b in mirror_bars(bars):
                    fh.write(f"{b['t']},{b['open']},{b['high']},{b['low']},{b['close']}\n")
            data = {"instruments": {"X": {"bars": bars}, "Y": {"csv": csv_path}},
                    "ew_policy": {"instrument_groups": {"pair": ["X", "Y"]}}}
            text = analyze.group_report(data)
            self.assertEqual(text.count("## Comparison (संबंधित instruments: pair)"), 2)
            self.assertIn("# X", text)
            raw = json.loads(analyze.group_report(data, marathi=False))
            self.assertEqual([r["instrument"] for r in raw["comparisons"]["pair"]["table"]], ["X", "Y"])


class KJWiderViewInTheEngine(unittest.TestCase):
    def test_engine_reads_the_wider_view_and_logs_the_relabel(self):
        full = path([180, 140, 100, 200, 150, 400, 330, 360, 300, 450, 420])
        for bars in (full, mirror_bars(full)):
            narrow, earlier = bars[36:], bars[:36]
            out = EN.run(narrow, {"wider_bars": earlier})
            wv = out["wider_view"]
            self.assertEqual((wv["narrow_origin"]["status"], wv["wide_origin"]["status"]), ("UNVERIFIED", "VERIFIED"))
            self.assertTrue(wv["origin_moved"])
            self.assertTrue(any(r["now"].startswith("sub-wave inside wave") for r in wv["relabel"]))
            true = min(bars, key=lambda b: b["low"]) if bars is full else max(bars, key=lambda b: b["high"])
            self.assertEqual(out["full"]["origin"]["status"], "VERIFIED")             # the engine read is the wide one
            self.assertIn("## Wider view", out["full"]["marathi"])
            self.assertIn("sub-wave inside wave", out["full"]["marathi"])
            self.assertEqual(RD.run(bars, Policy())["primary"]["anchors"][0][0], true["t"])
            # the engine read is the wider read (same bars as one series), never more than the closed bars
            self.assertEqual(out["primary"], EN.run(bars, {})["primary"])
            self.assertNotIn("wider_view", EN.run(narrow, {}))                          # no earlier bars: no log


class L2EngineZone(unittest.TestCase):
    def test_run_draws_the_target_zone(self):
        from ew_overlay import live_items, status_lines
        for mirror in (False, True):
            bars = path(m(ZONE_SHAPE, mirror))
            out = EN.run(bars, {})
            live = out["live"]
            self.assertIsNotNone(live["zone"])
            self.assertEqual(live["state"]["b_over_a"] is not None, True)
            drawn = []
            live_items(out, lambda layer, pts, **kw: drawn.append(kw), bars[-1]["t"])
            zones = [d for d in drawn if d.get("shape") == "zone"]
            self.assertEqual(len(zones), 1)
            z = live["zone"]
            self.assertTrue(zones[0]["label"].startswith(f"TARGET ZONE {z['low']:.2f}-{z['high']:.2f}"))
            self.assertTrue(any(x.startswith("TARGET ZONE: ") for x in status_lines(out)))
            # the zone lies ahead of the forming C (below the last close for a falling C, above for a rising one)
            d = -1 if not mirror else 1
            self.assertGreater(d * (z["low"] - bars[-1]["close"]), 0)
            # replay: more bars appended, the same cutoff -> the same zone (closed bars only, no look-ahead)
            later = path(m(ZONE_SHAPE + [200], mirror))
            again = EN.run(later, {}, cutoff=bars[-1]["t"])
            self.assertEqual(again["live"]["zone"], z)


class E6Orthodox(unittest.TestCase):
    """E6: the matrix depth / PR / velocity and the count's whole-correction measure end at the orthodox end (the
    combination's Y end, not its W end beyond it); while the correction is forming, at the extreme so far."""

    def test_matrix_rows_measure_to_the_orthodox_end(self):
        for mirror in (False, True):
            sw = _swings(m([300, 400, 360, 385, 370], mirror), first=HIGH if mirror else LOW)
            done = correction_matrix(sw, 1, 4, "4", Policy(), prior=tuple(m([300.0, 400.0], mirror)),
                                     prior_idx=(0, 1))
            self.assertTrue(done["rows"])
            self.assertEqual({r["depth"] for r in done["rows"]}, {.3})               # 400 -> 370, not -> 360
            timed = [r for r in done["rows"] if r.get("time")]
            self.assertTrue(timed)
            self.assertEqual({r["time"]["pr"] for r in timed}, {.3})
            forming = correction_matrix(sw, 1, 4, "4", Policy(), prior=tuple(m([300.0, 400.0], mirror)),
                                        prior_idx=(0, 1), forming=True)
            self.assertEqual({r["depth"] for r in forming["rows"]}, {.4})            # no orthodox end yet

    def test_count_time_guides_measure_to_the_orthodox_end(self):
        for mirror in (False, True):
            p = m([400, 360, 385, 370], mirror)
            lower = {"prior_motive": (tuple(m([300.0, 400.0], mirror)), (0, 1))}
            c = _count("double_three", p, times=[10, 20, 30, 40], complete=True)
            G.time_guides(c, "combination", p, [1, 2, 3, 4], Policy(), lower)
            self.assertEqual(c["time"]["correction"]["pr"], .3)
            c = _count("double_three", p, times=[10, 20, 30, 40], complete=False)
            G.time_guides(c, "combination", p, [1, 2, 3, 4], Policy(), lower)
            self.assertEqual(c["time"]["correction"]["pr"], .4)

    def test_measure_point_and_signed_depth(self):
        c = {"anchors": [(0, 400.0), (1, 360.0), (2, 385.0), (3, 370.0)]}
        self.assertEqual(E.measure_point(c, -1), (3, 370.0))
        self.assertEqual(E.measure_point(c, -1, complete=False), (1, 360.0))
        self.assertEqual(E.orthodox_pivots(c)[1]["non_orthodox_extreme"], True)
        self.assertAlmostEqual(E.signed_depth((300.0, 400.0), 370.0), .3)
        self.assertAlmostEqual(E.signed_depth((300.0, 400.0), 410.0), -.1)         # beyond the wave's end
        self.assertAlmostEqual(E.signed_depth((700.0, 600.0), 630.0), .3)          # mirrored


class F6LesserSecondWave(unittest.TestCase):
    def test_guide(self):
        pol = Policy()
        for mirror in (False, True):
            w1 = tuple(m([300.0, 400.0], mirror))
            ii = m([335.0], mirror)[0]
            self.assertEqual(E.lesser_second_wave("zigzag", m([330.0], mirror)[0], w1, ii, pol)["status"], PASS)
            self.assertEqual(E.lesser_second_wave("zigzag", m([338.0], mirror)[0], w1, ii, pol)["status"], PASS)
            self.assertEqual(E.lesser_second_wave("zigzag", m([360.0], mirror)[0], w1, ii, pol)["status"], WARN)
            self.assertEqual(E.lesser_second_wave("flat", m([330.0], mirror)[0], w1, ii, pol)["status"], INSUFFICIENT)
            self.assertEqual(E.lesser_second_wave("zigzag", m([330.0], mirror)[0], w1, None, pol)["status"],
                             INSUFFICIENT)

    def test_matrix_rows_and_context(self):
        for mirror in (False, True):
            sw = _swings(m([300, 400, 350, 375, 330], mirror), first=HIGH if mirror else LOW)
            prior = tuple(m([300.0, 400.0], mirror))
            for ii, want in ((335.0, PASS), (300.0 + 5, WARN)):
                got = correction_matrix(sw, 1, 4, "2", Policy(), prior=prior, prior_idx=(0, 1),
                                        context={"lesser_second": m([ii], mirror)[0]})
                zz = next(r for r in got["rows"] if r["form"] == "zigzag" and r["status"] != FAIL)
                self.assertEqual(zz["guides"]["F6 depth"]["status"], want)
                self.assertEqual(zz["guides"]["F6 depth"]["target"], m([ii], mirror)[0])
            plain = correction_matrix(sw, 1, 4, "2", Policy(), prior=prior, prior_idx=(0, 1))
            self.assertNotIn("F6 depth", next(r for r in plain["rows"] if r["form"] == "zigzag")["guides"])
        # the context value comes from wave 1's own five subwaves (never assumed)
        c = _count("impulse", [300, 400, 330, 480], times=[0, 50, 80, 150],
                   subdivisions=[{"leg": 1, "waves": 5, "pattern": "impulse",
                                  "anchors": [(0, 300.0), (10, 330.0), (20, 315.0), (30, 380.0), (40, 360.0), (50, 400.0)]},
                                 "UNVERIFIED", "UNVERIFIED"])
        self.assertEqual(FULL._prior_lower_second(c, 1), 315.0)
        self.assertIsNone(FULL._prior_lower_second(_count("impulse", [300, 400, 330, 480]), 1))


class F8TriangleApex(unittest.TestCase):
    def test_apex_in_the_count_time_report(self):
        for mirror in (False, True):
            p = m([500, 470, 492, 476, 488, 481], mirror)
            x = [0, 10, 20, 30, 40, 50]
            c = _count("triangle", p, times=[10 * k for k in range(6)], complete=True)
            G.time_guides(c, "triangle", p, x, Policy(), {})
            apex = c["time"]["apex"]
            self.assertEqual(apex["bar"], 58.0)                                         # A-C meets B-D
            self.assertEqual(apex, E.triangle_apex(list(zip(x, p)), Policy()))
            self.assertIn("Triangle apex (F8, time window): bar 58", "\n".join(FULL.time_table({"primary": c})))
        expanding = _count("triangle", [500, 480, 495, 470, 505, 460])
        G.time_guides(expanding, "triangle", [500, 480, 495, 470, 505, 460], [0, 10, 20, 30, 40, 50], Policy(), {})
        self.assertNotIn("apex", expanding["time"])                                   # lines diverge: no apex


class F10WaveFourExtreme(unittest.TestCase):
    def test_golden_division_at_wave_four_extreme(self):
        for mirror in (False, True):
            p = m([500, 560, 530, 640, 610], mirror)
            tri = m([640, 600, 632, 612, 626, 610], mirror)
            c = _count("impulse", p, times=[0, 10, 20, 30, 80],
                       subdivisions=["UNVERIFIED", "UNVERIFIED", "UNVERIFIED",
                                     {"leg": 4, "waves": 3, "pattern": "triangle",
                                      "anchors": [(30 + 10 * k, float(v)) for k, v in enumerate(tri)]}])
            d = 1 if not mirror else -1
            self.assertEqual(E.wave4_extreme(c, d), m([600.0], mirror)[0])
            lv = {x["name"]: x["price"] for x in EN.count_levels(c, Policy(), ewp=True) if x.get("item") == "F10"}
            self.assertAlmostEqual(lv["golden division at 4's extreme (later 0.382)"], m([500 + 100 / .618], mirror)[0], 6)
            self.assertAlmostEqual(lv["golden division at 4's extreme (later 0.618)"], m([500 + 100 / .382], mirror)[0], 6)
            self.assertIn("golden division at 4's end (later 0.382)", lv)
        flat4 = _count("impulse", [500, 560, 530, 640, 610])                         # wave 4 not read: no extreme
        self.assertIsNone(E.wave4_extreme(flat4, 1))
        names = [x["name"] for x in EN.count_levels(flat4, Policy(), ewp=True)]
        self.assertFalse(any("4's extreme" in n for n in names))


class F14Commodity(unittest.TestCase):
    def test_wave_four_triangle_expects_an_extended_fifth(self):
        com, idx = Policy(instrument_class="commodity"), Policy()
        for mirror in (False, True):
            tri = {4: {"pattern": "triangle", "anchors": [(k, v) for k, v in enumerate(m([640, 600, 632, 612, 626, 610],
                                                                                            mirror))]}}
            short = m([500, 560, 530, 640, 610, 645], mirror)                       # thrust target 650 not passed
            long_ = m([500, 560, 530, 640, 610, 700], mirror)
            self.assertEqual(E.prolonged_fifth("impulse", short, tri, idx)["status"], PASS)    # index: short thrust
            self.assertEqual(E.prolonged_fifth("impulse", short, tri, com)["status"], WARN)    # commodity: not short
            self.assertEqual(E.prolonged_fifth("extended_5", long_, tri, com)["status"], PASS)
            self.assertEqual(E.prolonged_fifth("impulse", long_, tri, com)["status"], WARN)
            self.assertEqual(E.prolonged_fifth("impulse", short, tri)["status"], PASS)          # old call unchanged

    def test_phases_may_overlap(self):
        for mirror in (False, True):
            larger = _count("zigzag", m([500, 600, 540, 580], mirror), times=[0, 40, 60, 100])
            five = _count("impulse", m([540, 560, 550, 575, 565, 580], mirror), times=[60, 70, 75, 85, 90, 100])
            idx = E.five_position(five, [larger], Policy())
            com = E.five_position(five, [larger], Policy(instrument_class="commodity"))
            self.assertEqual((idx["phase"]["new_extreme"], com["phase"]["new_extreme"]), (False, False))
            self.assertIn("larger reading decides", idx["phase"]["note"])
            self.assertIn("phases may overlap", com["phase"]["note"])
            self.assertEqual({k: v for k, v in idx.items() if k != "phase"},
                             {k: v for k, v in com.items() if k != "phase"})          # context only: no other change
            higher = _count("impulse", m([540, 560, 550, 600, 590, 620], mirror), times=[60, 70, 75, 85, 90, 100])
            big = _count("zigzag", m([500, 600, 540, 620], mirror), times=[0, 40, 60, 100])
            self.assertTrue(E.five_position(higher, [big])["phase"]["new_extreme"])


class KE4FollowingThreeIsB(unittest.TestCase):
    def test_engine_labels_the_following_three_b(self):
        for mirror in (False, True):
            bars = path(m(AFTER_FIVE, mirror))
            am = RD.run(bars, Policy())["after_motive"]
            self.assertEqual((am["five"]["label"], am["three"]["label"], am["correction_complete"]), ("A or 1", "B", "NO"))
            self.assertEqual(am["motive"]["prices"], m([300.0, 340.0, 325.0, 380.0, 365.0, 420.0], mirror))
            self.assertEqual((am["five"]["prices"][-1], am["three"]["prices"][-1]), tuple(m([370.0, 402.0], mirror)))
            out = EN.run(bars, {})
            self.assertEqual(out["full"]["after_motive"]["three"]["label"], "B")
            self.assertIn("= **B**", out["full"]["marathi"])
            self.assertIn("= **A or 1**", out["full"]["marathi"])
            # replay: the same cutoff on a longer series gives the same labels
            later = path(m(AFTER_FIVE + [410], mirror))
            self.assertEqual(RD.run(later, Policy(), cutoff=bars[-1]["t"])["after_motive"], am)

    def test_no_label_without_a_complete_motive_first(self):
        self.assertIsNone(E.after_motive(_swings([300, 340, 325, 380, 365]), Policy()))


if __name__ == "__main__":
    unittest.main()
