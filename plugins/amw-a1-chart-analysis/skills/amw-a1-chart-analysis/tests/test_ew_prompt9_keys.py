"""Prompt 9 answer keys K-E1 .. K-E17 (Frost & Prechter additions). The key values are private: they are read from the
trade-data checkout (AMW_TRADE_DATA, fixtures/amw_keys/K-EWP.json) and every test here is skipped without it. The same
rules and guides are covered on made-up numbers in test_ew_prompt9.py."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
sys.path.insert(0, os.path.dirname(__file__))

import ew_ewp as E  # noqa: E402
from ew_rules import evaluate, validate_count  # noqa: E402
from ew_types import FAIL, PASS, Policy, new_count  # noqa: E402
from private_keys import REASON, load  # noqa: E402

KEY = load("K-EWP")
K = (KEY or {}).get("keys", {})
P = Policy()


def _times(n, step=4):
    return [i * step for i in range(n)]


@unittest.skipUnless(KEY, REASON)
class Rules(unittest.TestCase):
    def test_ke1_diagonal_wave4_beyond_wave3(self):
        k = K["K-E1"]
        out = evaluate(k["pattern"], k["prices"])
        self.assertEqual(out["status"], k["expected"]["status"])
        self.assertIn(k["expected"]["id"], out["failed_ids"])
        p = k["prices"]
        self.assertEqual((abs(p[4] - p[3]), abs(p[3] - p[2])), (k["expected"]["w4"], k["expected"]["w3"]))

    def test_ke2_wave3_not_beyond_wave1(self):
        k = K["K-E2"]
        out = evaluate(k["pattern"], k["prices"])
        self.assertEqual(out["status"], k["expected"]["status"])
        self.assertIn(k["expected"]["id"], out["failed_ids"])

    def test_ke3_points_pass_percent_fail_split(self):
        k = K["K-E3"]
        out = evaluate(k["pattern"], k["prices"], complete=True)
        x = k["expected"]
        self.assertEqual(out["rules"]["wave_3_not_shortest"], x["points"])
        pc = out["wave_3_percent"]
        self.assertEqual([round(pc[w], 3) for w in ("w1", "w3", "w5")], x["pct"])
        self.assertEqual(pc["percent"], x["percent"])
        self.assertEqual(out["rules"]["wave_3_not_shortest_pct"], x["outcome"])
        self.assertEqual(out["split"], [x["id"]])
        self.assertNotEqual(out["status"], FAIL)                                     # kept

    def test_ke4_five_after_impulse_is_a(self):
        k = K["K-E4"]
        got = E.labels_after_motive(k["moves"])
        self.assertEqual(got["labels"], k["expected"]["labels"])
        self.assertEqual(got["correction_complete"], k["expected"]["correction_complete"])
        self.assertEqual(E.labels_after_motive(k["moves"][:1])["correction_complete"], "NO")
        five = [k["fall"][0], None, None, None, None, k["fall"][1]]
        self.assertLess(five[-1], k["impulse"][1])                                    # a counter-trend five

    def test_ke5_two_zigzags(self):
        k = K["K-E5"]
        dt = evaluate("double_three", k["prices"], children=k["children"])
        self.assertEqual(dt["status"], k["expected"]["double_three"])
        self.assertIn(k["expected"]["id"], dt["failed_ids"])
        dz = evaluate("double_zigzag", k["prices"], children=k["children"])
        self.assertNotEqual(dz["status"], FAIL)

    def test_ke6_orthodox_measures(self):
        k = K["K-E6"]
        f = k["flat"]
        start, top = k["impulse"]
        self.assertEqual(round(E.depth_from_orthodox(start, top, f["C"]), 2), k["expected"]["depth"])
        piv = E.orthodox_pivots({"anchors": [(0, top), (1, f["A"]), (2, f["B"]), (3, f["C"])]})
        self.assertTrue(piv[2]["non_orthodox_extreme"])
        self.assertEqual(piv[0]["price"], k["expected"]["from"])
        t = k["truncated"]
        trunc = {"anchors": [(0, start), (1, start + 20), (2, start + 10), (3, t["w3_end"]), (4, t["w3_end"] - 10),
                             (5, t["w5_end"])]}
        self.assertTrue(E.orthodox_pivots(trunc)[3]["non_orthodox_extreme"])
        self.assertEqual(E.orthodox_end(trunc)[1], t["measure_from"])

    def test_ke16_hourly_five(self):
        k = K["K-E16"]
        out = evaluate("impulse", k["prices"], complete=True)
        p = k["prices"]
        self.assertEqual((round(abs(p[4] - p[3])), round(abs(p[3] - p[2]))), (k["expected"]["w4"], k["expected"]["w3"]))
        self.assertEqual(out["rules"]["wave_4_vs_wave_3"], k["expected"]["E1"])
        self.assertEqual(out["rules"]["wave_3_progress"], k["expected"]["E2"])
        self.assertEqual((out["rules"]["wave_3_not_shortest"], out["rules"]["wave_3_not_shortest_pct"]),
                         (k["expected"]["E3"], k["expected"]["E3"]))
        five = {"pattern": "impulse", "anchors": [(t, v) for t, v in zip(_times(6), p)]}
        self.assertEqual(E.five_position(five, [])["trend_call"], "NOT_UNTIL_NESTED")    # the daily reading decides

    def test_ke17_gorman_precedence(self):
        k = K["K-E17"]
        ld = k["leading_all_zigzags"]
        out = evaluate("leading", ld["prices"], times=ld["times"], subdivisions=tuple(ld["subdivisions"]),
                       position=ld["position"], complete=True)
        self.assertNotEqual(out["status"], FAIL)
        w2 = k["wave2_triangle"]
        tri = evaluate("triangle", [100, 90, 97, 92, 96, 93], position=w2["position"])
        self.assertEqual(tri["status"], w2["expected"])
        self.assertIn(w2["id"], tri["failed_ids"])
        xt = k["x_triangle_double_three"]
        dt = evaluate("double_three", [0, 10, 6, 12], children=xt["children"])
        self.assertEqual(dt["status"], xt["expected"])
        self.assertIn(xt["id"], dt["failed_ids"])


@unittest.skipUnless(KEY, REASON)
class Guides(unittest.TestCase):
    def test_ke7_relabel(self):
        k = K["K-E7"]
        c = validate_count(new_count("impulse", 1, [(t, v, t + 1) for t, v in zip(_times(5), k["prices"])]), P)
        self.assertEqual(c["status"], k["expected"]["impulse"])
        self.assertIn(k["expected"]["failed"], c["failed_ids"])
        got = E.relabel_candidates([c], lambda x, complete=None: validate_count(x, P, complete=False))
        self.assertEqual(got[0]["ewp_relabel"]["labels"], k["expected"]["relabel"])
        self.assertEqual(E.relabel_1_2_i_ii(k["prices"])["status"], k["expected"]["relabel_status"])

    def test_ke8_extensions(self):
        k = K["K-E8"]
        e = k["equal"]
        p = [0, e["w1"], e["w1"] / 2, e["w1"] / 2 + e["w3"]]
        g = E.extension_expect(p + [p[3] - 10, p[3] + 200], "extended_5", None, P)
        self.assertEqual((g["status"], g["expect"]), (PASS, "wave 5 extended"))
        x = k["ext3"]
        lv = E.wave5_after_extended_3(x["prices"], 1)
        self.assertEqual(sorted(round(v["price"] - x["prices"][4], 1) for v in lv), sorted(x["w5_targets_from_4"]))

    def test_ke9_slowdown(self):
        k = K["K-E9"]
        w3, slow, fast = k["w3"], k["w5_slow"], k["w5_fast"]

        def run(w5):
            p = [0, 40, 30, 30 + w3["points"], 30 + w3["points"] - 10, 20 + w3["points"] + w5["points"]]
            x = [0, 5, 8, 8 + w3["bars"], 10 + w3["bars"], 10 + w3["bars"] + w5["bars"]]
            return E.diagonal_vs_series(p, x, P)["favours"]
        self.assertEqual(run(slow), k["expected"]["slow"])
        self.assertEqual(run(fast), k["expected"]["fast"])

    def test_ke10_depth(self):
        k = K["K-E10"]
        self.assertEqual(E.depth_targets(k["prices"], k["extended"])[0]["price"], k["expected"]["depth_target"])

    def test_ke11_golden_division(self):
        k = K["K-E11"]
        lv = {x["name"]: round(x["price"], 1) for x in E.golden_division(k["P0"], k["P3"], k["P4"], 1, k["extended5"])}
        self.assertEqual(lv["golden division at 4's end (later 0.382)"], k["expected"]["from_4_end"])
        self.assertEqual(lv["golden division at 4's start (later 0.382)"], k["expected"]["from_4_start"])
        for name, price in lv.items():
            anchor = k["P4"] if "end" in name else k["P3"]
            self.assertAlmostEqual((price - anchor) / (price - k["P0"]), k["expected"]["later_part"], places=2)

    def test_ke12_thrust(self):
        k = K["K-E12"]
        lv = E.thrust_a_leg(k["a_leg"][0], k["a_leg"][1], k["e"])
        self.assertEqual((lv["width"], lv["price"]), (k["expected"]["width"], k["expected"]["thrust"]))

    def test_ke13_commodity(self):
        k = K["K-E13"]
        lv = {x["name"]: round(x["price"], 1) for x in E.commodity_wave5(k["P0"], k["P3"], k["P4"], 1)}
        x = k["expected"]
        self.assertEqual(lv["commodity w5 = end of 3 + 0.618 L"], x["618_from_3"])
        self.assertEqual(lv["commodity w5 = end of 4 + 0.618 L"], x["618_from_4"])
        self.assertEqual(lv["commodity w5 = end of 3 + 1.618 L"], x["1618_from_3"])
        self.assertEqual(lv["commodity w5 = end of 4 + 1.618 L"], x["1618_from_4"])

    def test_ke14_leg_count(self):
        k = K["K-E14"]
        self.assertEqual(E.wave_count_evidence(k["motive"]["legs"], k["motive"]["overlaps"], P), k["expected"]["motive"])
        self.assertEqual(E.wave_count_evidence(k["corrective"]["legs"], k["corrective"]["overlaps"], P),
                         k["expected"]["corrective"])

    def test_ke15_daily_combination(self):
        k = K["K-E15"]
        W, X, Y = k["W"], k["X"], k["Y"]
        top = k["bull"][1]
        prices = [top, W["c"], X, Y["c"]]
        dt = evaluate("double_three", prices, children=["flat", "zigzag", "zigzag"])
        self.assertEqual(dt["rules"]["one_zigzag_at_most"], k["expected"]["E5"])
        self.assertNotIn("EWP-K2", dt["failed_ids"])
        ratio = abs(X - Y["c"]) / abs(top - W["c"])
        self.assertEqual(round(ratio, 2), k["expected"]["y_over_w"])
        fit = [lv for lv in E.combination_y(top, W["c"], X, -1) if lv["ratio"] == 1.0][0]
        self.assertLessEqual(abs(fit["price"] - Y["c"]) / fit["base"], P.fib_fit_tolerance)      # F10 PASS
        lo, hi = k["prior_fourth"]
        self.assertTrue(lo <= Y["c"] <= hi)                                                       # depth PASS
        c5 = k["Y_c"]
        five = {"pattern": "impulse", "anchors": [(20 + i, v) for i, v in enumerate(c5)]}
        y = {"pattern": "zigzag", "status": PASS, "anchors": [(10, X), (15, Y["a"]), (20, Y["b"]), (25, Y["c"])]}
        self.assertNotEqual(evaluate("impulse", c5, complete=True)["status"], FAIL)
        self.assertEqual(E.five_position(five, [y])["trend_call"], k["expected"]["trend_call_from_c"])


if __name__ == "__main__":
    unittest.main()
