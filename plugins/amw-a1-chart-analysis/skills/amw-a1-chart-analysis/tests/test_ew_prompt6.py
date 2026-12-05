"""Prompt 6 (full engine): answer keys. Slice 1 - N2 tolerance band (K-K), N4 likelihood weights and calibration (K-N),
book rule IDs on FAIL (N1 / H3)."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

from ew_likelihood import Calibration, assign  # noqa: E402
from ew_rules import evaluate  # noqa: E402
from ew_types import EQUAL_AT_LIMIT, FAIL, PASS, WARN, Policy  # noqa: E402


class KK(unittest.TestCase):
    """K-K: a wave-2 end equal to the start of wave 1 within Policy.rule_tolerance -> EQUAL-AT-LIMIT (kept, lower
    weight); beyond the tolerance -> FAIL."""

    def test_band(self):
        policy = Policy(rule_tolerance=0.25)
        kept = evaluate("impulse", [100, 110, 99.8, 120], policy=policy)
        self.assertEqual(kept["rules"]["wave_2_origin"], EQUAL_AT_LIMIT)
        self.assertNotEqual(kept["status"], FAIL)
        self.assertEqual(kept["at_limit"], ["I-R1"])
        gone = evaluate("impulse", [100, 110, 99.7, 120], policy=policy)
        self.assertEqual(gone["rules"]["wave_2_origin"], FAIL)
        self.assertEqual(gone["failed_ids"], ["I-R1"])
        self.assertEqual(evaluate("impulse", [100, 110, 99.8, 120])["rules"]["wave_2_origin"], FAIL)   # default band 0

    def test_at_limit_lowers_the_weight(self):
        policy = Policy()
        a = {"anchors": [(0, 1, 0), (5, 2, 5)], "guides": {"alternation": PASS}, "at_limit": []}
        b = {"anchors": [(0, 1, 0), (5, 2, 5)], "guides": {"alternation": PASS}, "at_limit": ["I-R1"]}
        assign([a, b], policy)
        self.assertGreater(a["weight"], b["weight"])
        self.assertAlmostEqual(a["weight"] + b["weight"], 100.0, places=1)
        self.assertIn("at limit: I-R1", b["why_text"])

    def test_book_ids_on_fail(self):
        zz = evaluate("zigzag", [100, 90, 101, 85], complete=True)        # B 101 beyond the start of A (100)
        self.assertIn("Z-R2", zz["failed_ids"])
        tri = evaluate("triangle", [100, 90, 98, 92, 96, 94], position="2")
        self.assertIn("T-R1", tri["failed_ids"])                           # never wave 2


class Weights(unittest.TestCase):
    def test_share_per_span_and_why(self):
        policy = Policy(guide_weights={"b_band": 2.0})
        x = {"anchors": [(0, 1, 0), (9, 2, 9)], "guides": {"b_band": PASS, "slope_c_vs_a": WARN}, "at_limit": []}
        y = {"anchors": [(0, 1, 0), (9, 2, 9)], "guides": {"b_band": WARN, "slope_c_vs_a": PASS}, "at_limit": []}
        z = {"anchors": [(3, 1, 3), (9, 2, 9)], "guides": {}, "at_limit": []}             # another span: its own 100 %
        assign([x, y, z], policy)
        self.assertGreater(x["weight"], y["weight"])
        self.assertEqual(z["weight"], 100.0)
        self.assertEqual(x["why"]["raised"], [("b_band", 2.0)])
        self.assertEqual(x["why"]["lowered"], [("slope_c_vs_a", 1.0)])


class KN(unittest.TestCase):
    """K-N: after resolved cases are recorded the report shows the measured hit-rate per pattern / position;
    calibration re-weights guides only - rules are unaffected."""

    def test_calibration(self):
        policy = Policy(min_calibration_cases=4)
        with tempfile.TemporaryDirectory() as tmp:
            store = Calibration(os.path.join(tmp, "cal.jsonl"))
            good = {"pattern": "zigzag", "position": "2", "guides": {"b_band": PASS}}
            plain = {"pattern": "zigzag", "position": "2", "guides": {}}
            for ok in (True, True, True, True):
                store.record(good, ok)
            for ok in (False, False, False, True):
                store.record(plain, ok)
            report = Calibration(os.path.join(tmp, "cal.jsonl")).report(policy)          # read back from disk
            self.assertEqual(report, [{"pattern": "zigzag", "position": "2", "cases": 8, "hit_rate": 0.625}])
            weights = store.weights(policy)
            self.assertGreater(weights["b_band"], 1.0)                                    # its met cases confirm more
            few = Calibration()
            few.record(good, True)
            self.assertIsNone(few.report(policy)[0]["hit_rate"])                         # below the minimum: not shown
        before = evaluate("impulse", [0, 10, 4, 14, 9])
        after = evaluate("impulse", [0, 10, 4, 14, 9], policy=Policy(guide_weights=weights))
        self.assertEqual(before["rules"], after["rules"])                                 # rules untouched


if __name__ == "__main__":
    unittest.main()


# --- slice 2: the reading matrix (H1 / H2 / H5), K-F and K-H --------------------------------------------------------
from ew_matrix import correction_matrix, label_test, span_readings  # noqa: E402
from ew_types import HIGH, LOW, Pivot  # noqa: E402


def _swings(prices, first=HIGH):
    other = LOW if first == HIGH else HIGH
    return [Pivot(idx=k, t=k * 10, known=k * 10, price=float(p), kind=first if k % 2 == 0 else other, degree="middle")
            for k, p in enumerate(prices)]


def _mirror(prices):
    return [200000 - p for p in prices]


from private_keys import REASON, load  # noqa: E402

KF_KEY, KG_KEY = load("K-F"), load("K-G")
NEUTRAL_W2 = {"prior": (100, 200), "pivots": [200, 160, 215, 160, 210, 160]}   # made-up: equal lows, B beyond A start


def _w2_expected(prior, piv):
    """K-F shape by formula: double three (3, 1, 1) to the last low; flat alternate to the first equal low."""
    return {"b_over_a": round((piv[2] - piv[1]) / (piv[0] - piv[1]), 3),
            "primary": {"form": "double_three", "parts": [3, 1, 1], "end": 5, "character": "SIDEWAYS",
                        "depth": round((piv[0] - piv[5]) / (prior[1] - prior[0]), 3)},
            "alternate": {"form": "flat", "end": 3},
            "levels": {"rule_level": prior[0], "void_beyond": float(piv[5]), "confirm_beyond": sorted(map(float, piv[2:5:2]))}}


class _KFShape:
    """K-F shape: wave 2 after wave 1 with three equal lows and B beyond the start of A. KF runs it on the private key,
    KFNeutral on made-up numbers."""
    P = prior = exp = None

    def test_supplied_labels_are_hypotheses(self):
        sw = _swings(self.P)
        self.assertIn("T-R1", label_test(sw, 0, 5, "triangle", "2")["failed_ids"])          # A-B-C-D-E as a triangle
        flat = label_test(sw, 0, 5, "flat", "2", parts=(1, 1, 3))                           # one flat to the last low
        self.assertTrue(any(x.startswith("F-R1") for x in flat["failed_ids"]))              # its C has three legs
        self.assertIn("Z-R2", label_test(sw, 0, 5, "zigzag", "2", parts=(1, 1, 3))["failed_ids"])   # B beyond A start
        self.assertEqual(label_test(sw, 0, 5, "triangle", "2")["instead"]["form"], "double_three")

    def test_primary_alternate_and_levels(self):
        out = span_readings(_swings(self.P), 0, 5, "2", Policy(), prior=tuple(self.prior))
        p, a, x = out["primary"], out["alternate"], self.exp
        self.assertEqual((p["form"], p["parts"], p["end"]), (x["primary"]["form"], tuple(x["primary"]["parts"]), x["primary"]["end"]))
        w = p["composition"][0]
        self.assertEqual(w["pattern"], "flat")
        self.assertAlmostEqual((self.P[2] - self.P[1]) / (self.P[0] - self.P[1]), x["b_over_a"], places=3)  # b / a guide
        self.assertEqual((p["character"], p["depth"]), (x["primary"]["character"], x["primary"]["depth"]))
        self.assertEqual((a["form"], a["end"]), (x["alternate"]["form"], x["alternate"]["end"]))   # ended at the first low
        self.assertEqual(a["forming"]["at_limit"], ["I-R1"])                                # then i and ii to the same low
        self.assertLess(a["weight"], p["weight"])
        self.assertEqual(out["levels"], x["levels"])

    def test_matrix_keeps_rejected_rows_with_ids(self):
        m = correction_matrix(_swings(self.P), 0, 5, "2", Policy())
        rejected = {(r["form"], r["parts"]): r["failed_ids"] for r in m["rows"] if r["result"] == "FAIL"}
        self.assertIn("T-R1", rejected[("triangle", (1, 1, 1, 1, 1))])
        self.assertIn("ZZ-R2", rejected[("double_zigzag", (1, 3, 1))])
        self.assertEqual(m["rejected"], len(rejected))


@unittest.skipUnless(KF_KEY, REASON)
class KF(_KFShape, unittest.TestCase):
    """K-F answer key: wave-1 span and wave-2 pivots from the private key file."""
    if KF_KEY:
        P, prior, exp = KF_KEY["inputs"]["pivots"], KF_KEY["inputs"]["prior"], KF_KEY["expected"]


class KFNeutral(_KFShape, unittest.TestCase):
    P, prior = NEUTRAL_W2["pivots"], NEUTRAL_W2["prior"]
    exp = _w2_expected(prior, P)


class KH(unittest.TestCase):
    """K-H: synthetic, both directions, one per form and position."""

    def both(self, prices, first=HIGH):
        return [_swings(prices, first), _swings(_mirror(prices), LOW if first == HIGH else HIGH)]

    def passes(self, prices, form, position, parts=None):
        for sw in self.both(prices):
            t = label_test(sw, 0, len(prices) - 1, form, position, parts=parts)
            self.assertNotEqual(t["result"], "FAIL", (form, position, t["failed_ids"]))

    def fails(self, prices, form, position, rule, parts=None):
        for sw in self.both(prices):
            t = label_test(sw, 0, len(prices) - 1, form, position, parts=parts)
            self.assertEqual(t["result"], "FAIL")
            self.assertTrue(any(x.startswith(rule) for x in t["failed_ids"]), (form, t["failed_ids"]))

    def test_wave_2(self):
        self.fails([100, 90, 98, 92, 96, 94], "triangle", "2", "T-R1")
        self.passes([100, 94, 101, 92], "flat", "2")                                       # expanded flat
        self.passes([100, 95, 98, 92, 96, 93, 95, 88], "double_zigzag", "2", parts=(3, 1, 3))
        self.passes([100, 96, 101, 95, 99, 95], "double_three", "2", parts=(3, 1, 1))

    def test_wave_4_triangles(self):
        self.passes([100, 90, 98, 92, 96, 94], "triangle", "4")                            # contracting
        self.passes([100, 90, 98, 92, 98, 95], "triangle", "4")                            # barrier (B = D)
        self.passes([100, 90, 101, 93, 99, 95], "triangle", "4")                           # running (B beyond A start)

    def test_rules(self):
        for forms in (["triangle", None, None], [None, "triangle", None]):                  # flat with a triangle A / B
            out = evaluate("flat", [100, 94, 99, 93], complete=True, forms=forms)
            self.assertIn("F-R2", out["failed_ids"])
        tri, zz = {"pattern": "triangle", "status": PASS}, {"pattern": "zigzag", "status": PASS}
        out = evaluate("double_three", [100, 94, 98, 92], complete=True, children=[tri, zz, zz])   # triangle not last
        self.assertIn("C-R2", out["failed_ids"])
        self.fails([100, 95, 101, 96], "double_zigzag", "2", "ZZ-R2")                       # X beyond the start of W
        self.fails([100, 90, 98, 89, 96, 94], "triangle", "4", "T-R2")                     # C beyond the end of A
        from ew_matrix import structures_rule
        self.assertEqual(structures_rule(4), ["C-R1"])                                      # four structures
        self.assertEqual(structures_rule(3), [])


# --- slice 3: readings (G1-G3), the cross-check loop (Q1-Q2), origin (N5); K-I, K-J -----------------------------------
import ew_readings as RD  # noqa: E402
from fixtures.ka_bars import bars as ka_bars  # noqa: E402


def _count(pattern, prices, t0=0, status=PASS, weight_raw=0.5, direction=-1):
    return {"pattern": pattern, "direction": direction, "status": status, "weight_raw": weight_raw,
            "anchors": [(t0 + 10 * k, float(p), t0 + 10 * k) for k, p in enumerate(prices)]}


class KI(unittest.TestCase):
    """K-I: a small reading gives a zigzag, a larger one a flat for the same span -> AMBIGUOUS with both and weights;
    a replay at an earlier cutoff is unchanged after bars are appended."""

    def test_ambiguous_with_both(self):
        zz = _count("zigzag", [100, 90, 96, 85])
        fl = _count("flat", [100, 90, 99, 89])
        readings = [{"width": 2, "merge_equal": True, "primary": zz, "ranked": [zz, fl], "rejected_counts": []},
                    {"width": 8, "merge_equal": True, "primary": fl, "ranked": [fl], "rejected_counts": []}]
        out = RD.combine(readings, Policy())
        self.assertEqual(out["agreement"], "AMBIGUOUS")
        self.assertEqual({p["pattern"] for p in out["primaries"]}, {"zigzag", "flat"})
        self.assertTrue(all(p["weight"] > 0 for p in out["primaries"]))
        self.assertGreaterEqual(len(out["passes"]), Policy().stable_passes)

    def test_falsified_leader_is_demoted_and_logged(self):
        zz = _count("zigzag", [100, 90, 96, 85], weight_raw=0.9)
        fl = _count("flat", [100, 90, 99, 89], weight_raw=0.1)
        fails = [{"pattern": "zigzag", "anchors": [100, 90, 96, 85]}]
        readings = [{"width": 2, "merge_equal": True, "primary": zz, "alternate": fl, "ranked": [zz, fl], "rejected_counts": []},
                    {"width": 5, "merge_equal": True, "primary": zz, "alternate": fl, "ranked": [zz, fl], "rejected_counts": []},
                    {"width": 8, "merge_equal": True, "primary": fl, "ranked": [fl], "rejected_counts": fails}]
        out = RD.combine(readings, Policy())
        self.assertIn("zigzag fails a rule in reading w8", out["passes"][0]["changed"])   # led on two readings ...
        self.assertEqual(out["primary"]["pattern"], "flat")                       # ... but fails a rule in the third
        self.assertIn("fails a rule in reading", " ".join(" ".join(p["changed"]) for p in out["passes"]))

    def test_replay_unchanged_after_bars_are_appended(self):
        full = ka_bars()
        cutoff = full[-3]["t"]
        a = RD.run(full[:-2], Policy(), cutoff=cutoff)
        b = RD.run(full, Policy(), cutoff=cutoff)
        self.assertEqual(RD._primary_key(a["primary"]), RD._primary_key(b["primary"]))
        self.assertEqual(a["agreement"], b["agreement"])
        self.assertEqual(len(a["readings"]), 6)                                   # 3 widths x merge on / off


class KJ(unittest.TestCase):
    """K-J: the first visible bar is never an origin unless it is a confirmed swing of the larger reading."""

    def test_origin(self):
        rows = [{"t": 10 * k} for k in range(60)]
        at_edge = _count("impulse", [100, 110, 105, 120], t0=0)
        inside = _count("impulse", [100, 110, 105, 120], t0=200)
        self.assertEqual(RD.origin_check(at_edge, rows, Policy())["status"], "UNVERIFIED")
        self.assertEqual(RD.origin_check(inside, rows, Policy())["status"], "VERIFIED")

    def test_wider_view_moves_the_origin(self):
        full = ka_bars()
        cut = RD.run(full[10:], Policy())                                         # starts in the middle of the rise
        wide = RD.run(full, Policy())
        self.assertLessEqual(RD._primary_key(wide["primary"])[2], RD._primary_key(cut["primary"])[2])
        if cut["origin"]["status"] == "UNVERIFIED":
            self.assertIn("wider view", cut["origin"]["ask"])


# --- slice 4: live state (I), plans at two degrees (J), scenarios (R), comparison (S); K-G, K-L, K-M --------------------
import ew_live as LV  # noqa: E402


@unittest.skipUnless(KG_KEY, REASON)
class KG(unittest.TestCase):
    """K-G answer key: impulse, zigzag A / B, last price and the sub-count from the private key file."""

    def setUp(self):
        i = KG_KEY["inputs"]
        self.x = KG_KEY["expected"]
        self.st = LV.correction_state(i["impulse"], i["a_end"], i["b_end"], i["last"], prior_lower_fourth=i["prior_lower_fourth"],
                                      wave2_character="SIDEWAYS")
        self.sub = LV.sub_count(*i["sub"])

    def test_state_zone_and_wave5(self):
        st, x = self.st, self.x
        self.assertEqual((st["alternation"], st["b_over_a"], st["rule_level"]), ("MET", x["b_over_a"], x["rule_level"]))
        self.assertEqual(next(lv for lv in st["levels"] if lv["name"] == "C = A"),
                         {"name": "C = A", "class": "multiple", "price": x["c_eq_a"], "state": "STALE"})
        self.assertEqual([round(st["zone"]["low"]), round(st["zone"]["high"])], x["zone"])
        self.assertEqual(set(st["zone"]["members"]), {"C = 1.618 A", "prior lower-degree fourth wave", ".382 of the motive"})
        w5 = {r["name"]: (round(r["low"]), round(r["high"]), r.get("tag")) for r in st["wave5"]}
        self.assertEqual(list(w5[".382 x net 0-3"][:2]), x["w5_382"])
        self.assertEqual(list(w5[".618 x net 0-3"][:2]), x["w5_618"])
        self.assertEqual(w5["wave 5 = wave 1"], (*x["w5_eq_w1"], "truncation risk"))

    def test_sub_count_and_plans(self):
        sub, x, i = self.sub, self.x, KG_KEY["inputs"]
        self.assertEqual([round(sub["sub4_zone"]["low"]), round(sub["sub4_zone"]["high"])], x["sub4_zone"])
        self.assertEqual(sub["rule_level"], x["sub_rule_level"])
        self.assertEqual([round(sub["sub5_projection"]["low"]), round(sub["sub5_projection"]["high"])], x["sub5_projection"])
        by = {p["degree"]: p for p in LV.plans(self.st, sub)}
        self.assertTrue(by["lower"]["state"].startswith("WAIT (price beyond the sub-wave 4 zone"))
        self.assertTrue(by["higher"]["state"].startswith("WAIT (armed only in the target zone"))
        self.assertEqual((by["higher"]["structure"], by["lower"]["structure"]), ("bull put credit spread", "bear call credit spread"))
        inside = LV.correction_state(i["impulse"], i["a_end"], i["b_end"], i["inside_last"], prior_lower_fourth=i["prior_lower_fourth"])
        self.assertEqual(LV.plans(inside, None)[0]["state"], "ARMED")
        for p in by.values():                                                   # J3: no strikes, stop, lots or exits
            self.assertFalse({"strike", "stop", "lots", "exit"} & set(p))


class KGNeutral(unittest.TestCase):
    """The K-G rules on made-up numbers: motive 100-140-125-300, zigzag A 260, B 290, last 250."""

    def test_state_levels_sub_count_and_plans(self):
        st = LV.correction_state([100, 140, 125, 300], 260, 290, 250, prior_lower_fourth=200, wave2_character="SIDEWAYS")
        self.assertEqual((st["alternation"], st["b_over_a"], st["rule_level"]), ("MET", 0.75, 140))   # b/a 30/40; P1
        self.assertEqual(next(lv for lv in st["levels"] if lv["name"] == "C = A"),
                         {"name": "C = A", "class": "multiple", "price": 250, "state": "STALE"})   # B - len(A), reached
        self.assertEqual(next(r for r in st["wave5"] if r["name"] == "wave 5 = wave 1").get("tag"), "truncation risk")
        sub = LV.sub_count(290, 280, 286, 240, 250)
        self.assertEqual((sub["sub4_zone"], sub["rule_level"]), ({"low": 250.9, "high": 257.6}, 280))  # iii end + .236 / .382 iii
        self.assertEqual(sub["sub5_projection"], {"low": 231.8, "high": 238.5})          # zone - .382 x net(c start..iii)
        by = {p["degree"]: p for p in LV.plans(st, sub)}
        self.assertTrue(by["lower"]["state"].startswith("WAIT (price beyond the sub-wave 4 zone"))
        self.assertTrue(by["higher"]["state"].startswith("WAIT (armed only in the target zone"))
        self.assertEqual((by["higher"]["structure"], by["lower"]["structure"]), ("bull put credit spread", "bear call credit spread"))
        z = st["zone"]
        inside = LV.correction_state([100, 140, 125, 300], 260, 290, (z["low"] + z["high"]) / 2, prior_lower_fourth=200)
        self.assertEqual(LV.plans(inside, None)[0]["state"], "ARMED")
        for p in by.values():
            self.assertFalse({"strike", "stop", "lots", "exit"} & set(p))


class KL(unittest.TestCase):
    """K-L: X wave 2 = zigzag retracing .618, Y wave 2 = a sideways double three (the K-F shape) - both PASS, compared
    side by side. CI runs Y on made-up numbers; the K-F key variant needs AMW_TRADE_DATA."""

    def test_deep_and_sideways(self):
        x = span_readings(_swings([110, 105, 108, 103.82], HIGH), 0, 3, "2", Policy(), prior=(100, 110))
        x_zz = next(r for r in x["readings"] if r["form"] == "zigzag")
        self.assertEqual((x_zz["character"], x_zz["depth"]), ("SHARP", 0.618))
        self._y_side(x_zz, NEUTRAL_W2["pivots"], NEUTRAL_W2["prior"], _w2_expected(NEUTRAL_W2["prior"], NEUTRAL_W2["pivots"]))

    @unittest.skipUnless(KF_KEY, REASON)
    def test_y_on_the_k_f_key(self):
        x = span_readings(_swings([110, 105, 108, 103.82], HIGH), 0, 3, "2", Policy(), prior=(100, 110))
        x_zz = next(r for r in x["readings"] if r["form"] == "zigzag")
        self._y_side(x_zz, KF_KEY["inputs"]["pivots"], KF_KEY["inputs"]["prior"], KF_KEY["expected"])

    def _y_side(self, x_zz, piv, prior, exp):
        """Y = the K-F shape (double three, sideways), compared with X side by side; scenarios on Y's matrix."""
        y = span_readings(_swings(piv), 0, 5, "2", Policy(), prior=tuple(prior))
        depth = exp["primary"]["depth"]
        self.assertEqual((y["primary"]["character"], y["primary"]["depth"]), ("SIDEWAYS", depth))
        table = LV.compare([{"instrument": "X", "position": "2", "pattern": "zigzag", "depth": .618, "character": "SHARP",
                             "weight": x_zz["weight"], "direction": 1},
                            {"instrument": "Y", "position": "2", "pattern": "double_three", "depth": depth,
                             "character": "SIDEWAYS", "weight": y["primary"]["weight"], "direction": 1}])
        self.assertEqual((table["characters"], table["rejected"], table["direction_scored"]), ("DIFFERENT (normal)", [], False))
        sc = LV.scenarios(prior[0], prior[1], correction_matrix(_swings(piv), 0, 5, "2", Policy()))
        self.assertEqual({s["character"].split(" (")[0] for s in sc}, {"deep / sharp", "shallow / sideways"})
        self.assertAlmostEqual(sum(s["weight"] for s in sc), 100.0, places=0)
        self.assertTrue(all(s["confirms"] and s["void"] for s in sc))


class KM(unittest.TestCase):
    """K-M: motive rules."""

    def test_motive(self):
        ext3 = evaluate("extended_3", [0, 10, 5, 35, 28, 38], complete=True)           # wave 5 = wave 1 (10)
        self.assertNotEqual(ext3["status"], FAIL)
        trunc5 = evaluate("truncated", [0, 10, 5, 30, 22, 29], complete=True, subdivisions=(5, 3, 5, 3, 5))
        self.assertNotEqual(trunc5["status"], FAIL)                                      # kept, flagged by its pattern
        trunc3 = evaluate("truncated", [0, 10, 5, 30, 22, 29], complete=True, subdivisions=(5, 3, 5, 3, 3))
        self.assertEqual(trunc3["status"], FAIL)                                          # a "fifth" in three legs
        ending = evaluate("ending", [0, 10, 4, 12, 5, 13], complete=True, position="5")  # w4 (7) > w2 (6), contracting
        self.assertEqual(ending["status"], FAIL)
        leading = evaluate("leading", [0, 10, 4, 12, 7, 13.5], complete=True, position="1")
        self.assertNotEqual(leading["status"], FAIL)
        self.assertIn("I-R3", evaluate("impulse", [0, 10, 4, 14, 9])["failed_ids"])      # w4 into w1: impulse FAIL
        self.assertNotEqual(evaluate("leading", [0, 10, 4, 12, 7], position="1")["status"], FAIL)   # diagonal: allowed


# --- slice 5: self-verification (K1-K2) and the Marathi tables (L1) ----------------------------------------------------
import ew_full as FULL  # noqa: E402


class Verification(unittest.TestCase):
    def test_full_report_on_closed_bars(self):
        rep = FULL.analyze(ka_bars())
        checks = {r["check"] for r in rep["verification"]}
        self.assertEqual(checks, {"ratios recomputed", "anchors on candle wicks", "bars after the last anchor",
                                  "rules re-run on the final labels", "origin", "notation"})
        text = FULL.marathi_tables(rep)
        for head in ("## Readings", "## Primary / alternates", "## Verification", "डेटा काय दाखवत नाही"):
            self.assertIn(head, text)

    def test_a_failed_check_downgrades_to_unverified(self):
        bars = ka_bars()
        count = _count("zigzag", [999999, 1, 2, 3], t0=bars[5]["t"])                  # anchors not on any candle
        table = FULL.verify(count, bars, Policy(), {"status": "VERIFIED", "bars_from_edge": 5})
        self.assertEqual(next(r for r in table if r["check"] == "anchors on candle wicks")["result"], "FAIL")


# --- partial items closed: lower subwaves into the guides (P2 / P3 / P6), channel break (P5), P7, nesting (G2) ---------
from ew_counts import lower_evidence, post_mortem  # noqa: E402
from ew_guides import channel_break  # noqa: E402


class PartialItems(unittest.TestCase):
    def test_lower_evidence_from_read_legs_only(self):
        sub3 = {"leg": 3, "waves": 5, "pattern": "impulse", "anchors": [(20, 5), (22, 12), (24, 9), (28, 25), (30, 20), (34, 30)]}
        count = {"subdivisions": [{"leg": 2, "waves": 3, "pattern": "flat", "anchors": [(10, 10), (20, 5)]}, sub3, "UNVERIFIED"]}
        lower = lower_evidence(count)
        self.assertEqual(set(lower["subwaves"]), {3})                                  # unread legs are no evidence
        self.assertEqual(lower["wave4_of_3"], (25.0, 20.0))
        self.assertEqual(lower["b_form"], "flat")
        self.assertEqual(lower_evidence({"subdivisions": "UNVERIFIED"}), {})

    def test_channel_break_is_completion_evidence(self):
        p = [100, 110, 105, 125, 118, 130]
        x = [0, 5, 8, 15, 18, 22]
        bars = [{"t": i, "open": 120, "high": 121, "low": 119, "close": 120} for i in range(30)]
        policy = Policy()
        self.assertEqual(channel_break(p, x, 1, bars[:23], policy)["status"], "NOT_YET")   # nothing after wave 5
        broken = bars[:23] + [{"t": 23, "open": 110, "high": 111, "low": 100, "close": 101}]
        out = channel_break(p, x, 1, broken, policy)
        self.assertEqual((out["status"], out["bar"]), (PASS, 23))

    def test_extension_post_mortem(self):
        base = {"pattern": "extended_3", "anchors": [(0, 0), (5, 10), (8, 5), (15, 35), (18, 28), (22, 38)]}
        fallback = post_mortem({**base, "guides": {"extension": {"method": {3: "FALLBACK"}, "candidates": [3]}}})
        self.assertIn("extension judged by the length fallback, not by its own subwaves", fallback)
        small = post_mortem({**base, "guides": {"extension": {"method": {3: "BOOK"}, "candidates": []}}})
        self.assertIn("extended wave whose own subwaves are not larger than the other motive waves", small)

    def test_nesting(self):
        small = _count("zigzag", [100, 90, 96, 85], t0=0)
        big_fit = _count("impulse", [80, 100, 85, 120, 110, 130], t0=-10)            # anchors t = -10, 0, 10, 20, 30, 40
        big_fit["anchors"][2] = (30, 85.0, 30)
        big_fit["anchors"] = [(-10, 80.0, -10), (0, 100.0, 0), (30, 85.0, 30), (40, 120.0, 40), (50, 110.0, 50), (60, 130.0, 60)]
        self.assertTrue(RD.fits_as_leg(small, [big_fit]))                              # 0 -> 30 is one leg (wave 2)
        self.assertFalse(RD.fits_as_leg(small, [_count("flat", [1, 2, 3, 4], t0=5)]))
        readings = [{"width": 2, "merge_equal": True, "primary": small, "ranked": [small]},
                    {"width": 5, "merge_equal": True, "primary": big_fit, "ranked": [big_fit]}]
        RD.nesting(readings)
        self.assertEqual([r["nesting"] for r in readings], ["FITS", "UNCHECKED"])


class WaveFourForming(unittest.TestCase):
    """Owner 2 Dec (NIFTY 1H): waves 1-3 done and wave 4 forming with its own A-B (B may pass wave 3's end only as an
    expanded flat) is a count of its own; wave 4 never enters wave-1 territory (I-R3)."""

    def test_tail_rules(self):
        from ew_counts import forming_tail
        policy = Policy()
        t = forming_tail(100, 110, 140, [130, 142], policy)                    # A 130, B 142 beyond wave 3's end
        self.assertIsNotNone(t)
        self.assertTrue(t["beyond_wave3"])
        self.assertEqual(t["forms"], ["flat"])                               # a zigzag's B never passes A's start
        self.assertIsNone(forming_tail(100, 110, 140, [109], policy))         # A into wave-1 territory (I-R3)
        self.assertIsNone(forming_tail(100, 110, 140, [145], policy))         # wave 4 must turn against the trend

    def test_count_generated_with_its_tail(self):
        from ew_counts import wave4_forming
        sw = _swings([100, 110, 104, 140, 130, 142], LOW)
        got = wave4_forming(sw, Policy(), lambda c, complete=None: dict(c, status="PENDING"))
        prices = [[a[1] for a in c["anchors"]] for c in got]
        self.assertIn([100.0, 110.0, 104.0, 140.0], prices)
        c = got[prices.index([100.0, 110.0, 104.0, 140.0])]
        self.assertEqual(c["forming_tail"]["prices"], [140.0, 130.0, 142.0])
        self.assertEqual(c["explained_t"], sw[-1].t)


class FinerDegree(unittest.TestCase):
    """Owner Q27 ("Ho"): a count whose legs subdivide only at a finer reading is built with EVERY leg read on the same
    finer pivot set and its top-level anchors still pivots of the chart's own degree."""

    def test_every_leg_at_one_finer_degree(self):
        from ew_counts import finer_counts
        # middle degree: 0, A, B, C only; the finer set shows each leg's own subdivision (A = 5, B = 3, C = 5 legs)
        mid = _swings([100, 130, 112, 170], LOW)
        fine_prices = [100, 110, 105, 120, 116, 130, 121, 126, 112, 125, 120, 150, 140, 170]
        fine = [Pivot(idx=k, t=t, known=t, price=float(p), kind=LOW if k % 2 == 0 else HIGH, degree="lower")
                for k, (p, t) in enumerate(zip(fine_prices, [0, 2, 3, 5, 6, 10, 12, 14, 20, 22, 24, 26, 28, 30]))]
        mid = [Pivot(idx=i, t=t, known=t, price=float(p), kind=LOW if k % 2 == 0 else HIGH, degree="middle")
               for k, (i, t, p) in enumerate([(0, 0, 100), (5, 10, 130), (8, 20, 112), (13, 30, 170)])]
        got = finer_counts(mid, [(5, fine)], Policy(), lambda c, complete=None: dict(c, status="PENDING"))
        imp = [c for c in got if c["pattern"] == "zigzag"]                     # A five, B three, C five
        self.assertTrue(imp, [c["pattern"] for c in got])
        c = imp[0]
        self.assertEqual([a[1] for a in c["anchors"]], [100.0, 130.0, 112.0, 170.0])
        self.assertEqual(c["read_at"], 5)
        self.assertTrue(all(isinstance(sd, dict) for sd in c["subdivisions"]))   # every leg verified at width 5
