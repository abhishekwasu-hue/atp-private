"""Prompt 6 gap items (order 5 audit): every rule gets a synthetic test with made-up neutral numbers; the answer-key
variants (K-F, K-G) read the private key files through tests/private_keys.py and skip without AMW_TRADE_DATA."""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import ew_full as FULL  # noqa: E402
import ew_live as LV  # noqa: E402
import ew_readings as RD  # noqa: E402
from ew_types import EQUAL_AT_LIMIT, FAIL, HIGH, LOW, PASS, WARN, Pivot, Policy  # noqa: E402
from private_keys import REASON, load  # noqa: E402

KF_KEY, KG_KEY = load("K-F"), load("K-G")


def path(pivots, step=8, t0=0):
    """Bars along straight segments between made-up pivot prices; each segment end is an exact bar extreme."""
    bars, t = [], t0
    for a, b in zip(pivots, pivots[1:]):
        for k in range(1, step + 1):
            c = a + (b - a) * k / step
            o = a + (b - a) * (k - .5) / step if bars else a   # half a step back: no two bars share an extreme
            bars.append({"t": t, "open": o, "high": max(o, c), "low": min(o, c), "close": c})
            t += 10
    return bars


def end_t(seg, step=8):
    """Time of the bar that ends segment `seg` (0-based) in path()."""
    return (seg * step + step - 1) * 10


def mirror_bars(bars, top=1000.0):
    return [{"t": b["t"], "open": top - b["open"], "high": top - b["low"], "low": top - b["high"], "close": top - b["close"]}
            for b in bars]


def _swings(prices, first=HIGH):
    other = LOW if first == HIGH else HIGH
    return [Pivot(idx=k, t=k * 10, known=k * 10, price=float(p), kind=first if k % 2 == 0 else other, degree="middle")
            for k, p in enumerate(prices)]


def _count(pattern, prices, times=None, **extra):
    times = times or [10 * k for k in range(len(prices))]
    d = 1 if prices[1] > prices[0] else -1
    return {"pattern": pattern, "direction": d, "status": PASS, "weight_raw": .5,
            "anchors": [(t, float(p), t) for t, p in zip(times, prices)], **extra}


class C4NamedNumbers(unittest.TestCase):
    """C-4: the cross-check's numbers are Policy parameters (ranking_top, support_floor, nesting / falsified factors,
    the comparison's direction switch)."""

    def _readings(self, nest="NOT_NESTED"):
        a, b = _count("zigzag", [100, 90, 96, 85]), _count("flat", [100, 90, 99, 89])
        return [{"width": 2, "merge_equal": True, "primary": a, "alternate": None, "ranked": [a], "rejected_counts": [],
                 "nesting": nest},
                {"width": 5, "merge_equal": True, "primary": b, "alternate": None, "ranked": [b], "rejected_counts": [],
                 "nesting": "UNCHECKED"}]

    def test_support_floor_and_nesting_factor(self):
        off = dict(nesting_reject=False)
        w = lambda pol: {e["count"]["pattern"]: e["weight"] for e in RD.cross_check(self._readings(), pol)[0]}  # noqa: E731
        base = w(Policy(**off))
        self.assertLess(base["zigzag"], base["flat"])                                   # x nesting_factor .5
        self.assertEqual(w(Policy(nesting_factor=1.0, **off))["zigzag"], 50.0)
        self.assertEqual(w(Policy(nesting_factor=1.0, support_floor=1.0, **off)), {"zigzag": 50.0, "flat": 50.0})

    def test_ranking_top_and_validation(self):
        self.assertEqual(Policy().ranking_top, RD.TOP)
        for bad in (dict(ranking_top=0), dict(support_floor=1.5), dict(nesting_factor=0), dict(falsified_factor=2),
                    dict(direction_disagree_factor=0), dict(matrix_max_spans=0)):
            with self.assertRaises(ValueError):
                Policy(**bad)


class N2ToleranceEverywhere(unittest.TestCase):
    """N2: screenshot mode passes its pixel tolerance (in price) as the rule band; the band also covers the triangle
    limits (T-R2) and the diagonal length limits (D-R3) - kept and flagged within it, FAIL beyond it, both directions."""

    def test_screenshot_tolerance_becomes_the_band(self):
        self.assertEqual(Policy.from_data({"ew_screenshot": {"price_tolerance": 1.5}}).rule_tolerance, 1.5)
        own = Policy.from_data({"ew_screenshot": {"price_tolerance": 1.5}, "ew_policy": {"rule_tolerance": .2}})
        self.assertEqual(own.rule_tolerance, .2)                                        # the input's own band wins
        self.assertEqual(Policy.from_data({}).rule_tolerance, 0.0)

    def test_triangle_and_diagonal_limits(self):
        from ew_rules import evaluate
        for sign in (1, -1):
            tri = [sign * v for v in (100, 90, 98, 89.5, 96, 94)]          # C 0.3 beyond A's end (+ equal_tolerance)
            kept = evaluate("triangle", tri, position="4", policy=Policy(rule_tolerance=.35))
            self.assertEqual(kept["rules"]["triangle_boundaries"], EQUAL_AT_LIMIT)
            self.assertEqual(kept["at_limit"], ["T-R2"])
            self.assertEqual(evaluate("triangle", tri, position="4", policy=Policy(rule_tolerance=.25))["failed_ids"], ["T-R2"])
            self.assertIn("T-R2", evaluate("triangle", tri, position="4")["failed_ids"])        # default band 0
            dia = [sign * v for v in (0, 10, 4, 12, 5.5)]                   # w4 0.5 longer than w2, w3 < w1
            kept = evaluate("leading", dia, position="1", policy=Policy(rule_tolerance=.5))
            self.assertEqual(kept["rules"]["diagonal_lengths"], EQUAL_AT_LIMIT)
            self.assertIn("D-R3", evaluate("leading", dia, position="1", policy=Policy(rule_tolerance=.4))["failed_ids"])


class N4Emphasis(unittest.TestCase):
    """N4: weights start from the book's emphasis words (owner-set numbers); calibration is loaded by the engine, its
    report shown, and a replay never reads a resolution recorded after its cutoff."""

    def test_emphasis_words(self):
        from ew_types import GUIDE_EMPHASIS
        eff = Policy(emphasis_weights={"almost always": 2.0, "usually": 1.5, "often": 1.0}).effective_guide_weights()
        self.assertEqual(eff["c_beyond_a"], 2.0)
        self.assertEqual(eff["slope_w2_vs_w1"], 1.5)
        self.assertEqual(set(eff), set(GUIDE_EMPHASIS))
        self.assertEqual(Policy(guide_weights={"b_band": 3.0}).effective_guide_weights(), {"b_band": 3.0})
        from ew_likelihood import raw_weight
        c = {"guides": {"leg2.c_beyond_a": PASS, "b_band": WARN}, "at_limit": []}
        _, why = raw_weight(c, Policy(emphasis_weights={"almost always": 2.0, "usually": 1.0, "often": 1.0}))
        self.assertEqual(why["raised"], [("leg2.c_beyond_a", 2.0)])                     # a composed leg's guide

    def test_store_in_the_engine_and_replay(self):
        from ew_likelihood import Calibration
        policy = Policy(min_calibration_cases=2)
        with tempfile.TemporaryDirectory() as tmp:
            fn = os.path.join(tmp, "cal.jsonl")
            store = Calibration(fn)
            good = {"pattern": "zigzag", "position": "2", "guides": {"b_band": PASS}}
            store.record({**good, "anchors": [(0, 1.0, 0)]}, True, resolved_t=100)
            store.record({**good, "anchors": [(5, 1.0, 5)]}, True, resolved_t=200)
            self.assertIsNone(store.record({**good, "anchors": [(5, 1.0, 5)]}, True, resolved_t=200))   # once only
            self.assertEqual(store.report(policy, upto=150)[0]["cases"], 1)            # replay at an earlier cutoff
            self.assertEqual(store.report(policy)[0]["hit_rate"], 1.0)
            bars = path([100, 200, 150, 400, 330, 360, 300, 450, 420])
            rep = FULL.analyze(bars, {"ew_policy": {"calibration_store": fn, "min_calibration_cases": 2}})
            self.assertEqual(rep["calibration"], Calibration(fn).report(Policy(min_calibration_cases=2)))
            self.assertIn("## Calibration", FULL.marathi_tables(rep))

    def test_resolve(self):
        c = _count("zigzag", [100, 90, 96, 85], times=[0, 10, 20, 30], invalidation={"price": 100.0},
                   confirmation={"price": 90.0})
        rows = FULL._rows([{"t": 40, "high": 92, "low": 86, "close": 91}, {"t": 50, "high": 92, "low": 80, "close": 89}])
        self.assertEqual(FULL.resolve(c, rows), (True, 50))                             # C beyond A's end: confirmed
        rows = FULL._rows([{"t": 40, "high": 101, "low": 86, "close": 100.5}])
        self.assertEqual(FULL.resolve(c, rows), (False, 40))


class N5Origin(unittest.TestCase):
    def test_confirmed_swing_of_the_largest_reading(self):
        bars = path([180, 140, 100, 200, 150, 400])
        low_t = end_t(1)                                                                # the true low (100)
        good = _count("impulse", [100, 200, 150, 400], times=[low_t, end_t(2), end_t(3), end_t(4)])
        self.assertEqual(RD.origin_check(good, bars, Policy())["status"], "VERIFIED")
        mid = _count("impulse", [125, 200, 150, 400], times=[low_t + 20, end_t(2), end_t(3), end_t(4)])
        got = RD.origin_check(mid, bars, Policy())                                      # inside a leg, not a swing
        self.assertEqual(got["status"], "UNVERIFIED")
        self.assertIn("not a confirmed swing", got["ask"])
        for b in (bars, mirror_bars(bars)):
            edge = _count("impulse", [b[0]["low"], 1, 2, 3], times=[b[0]["t"], 1, 2, 3])
            self.assertEqual(RD.origin_check(edge, b, Policy())["status"], "UNVERIFIED")


class P2P7(unittest.TestCase):
    def test_extended_fifth_targets_its_wave_ii(self):
        from ew_engine import count_levels
        sub5 = {"leg": 5, "waves": 5, "pattern": "impulse",
                "anchors": [(50, 120), (52, 135), (54, 128), (56, 160), (58, 150), (60, 170)]}
        for sign in (1, -1):
            c = {"pattern": "extended_5", "direction": sign,
                 "anchors": [(k * 10, sign * p, 0) for k, p in enumerate((0, 40, 20, 100, 90, 170))],
                 "subdivisions": ["UNVERIFIED"] * 4 + [{**sub5, "anchors": [(t, sign * p) for t, p in sub5["anchors"]]}]}
            names = {lv["name"]: lv["price"] for lv in count_levels(c)}
            self.assertEqual(names["wave 2 of extended 5 (start)"], sign * 135)
            self.assertEqual(names["wave 2 of extended 5 (end)"], sign * 128)
            c["subdivisions"] = "UNVERIFIED"                                          # unread: never assumed
            self.assertFalse(any(n.startswith("wave 2 of extended") for n in (lv["name"] for lv in count_levels(c))))

    def test_post_mortem_flags(self):
        from ew_counts import post_mortem
        steep = {"pattern": "impulse", "anchors": [(0, 0), (10, 10), (12, 4), (20, 20)]}
        self.assertIn("wave 2 steeper than wave 1: wave 2 may be unfinished", post_mortem(steep))
        flat = {"pattern": "flat", "anchors": [(0, 100), (10, 90), (20, 99), (40, 89)]}             # C slope 10/20 < A 10/10
        self.assertIn("C slope shallower than A: argues against a flat", post_mortem(flat))
        self.assertIn("flat whose A wave is itself a flat", post_mortem(flat, forms=["flat", None, None]))
        sharp = {"pattern": "flat", "anchors": [(0, 100), (10, 90), (20, 99), (25, 89)]}
        self.assertEqual(post_mortem(sharp, forms=["zigzag", None, None]), [])


class G1G2(unittest.TestCase):
    def test_at_least_three_readings(self):
        for bad in ((2, 5), (2, 2, 5), (5,)):
            with self.assertRaises(ValueError):
                Policy(reading_thresholds=bad)
        self.assertEqual(len(RD.reading_policies(Policy(reading_thresholds=(3, 6, 9, 12)))), 8)

    def test_not_nested_is_not_accepted(self):
        small = _count("zigzag", [100, 90, 96, 85], times=[0, 10, 20, 30])
        alt = _count("flat", [100, 90, 99, 89], times=[50, 60, 70, 80])
        other = _count("zigzag", [100, 90, 96, 85], times=[50, 60, 70, 80])
        big = _count("impulse", [80, 100, 85, 120, 110, 130], times=[-10, 0, 30, 40, 50, 60])
        readings = [{"width": 2, "merge_equal": True, "primary": other, "alternate": alt, "ranked": [other, alt],
                     "rejected_counts": []},
                    {"width": 5, "merge_equal": True, "primary": big, "alternate": None, "ranked": [big], "rejected_counts": []},
                    {"width": 8, "merge_equal": True, "primary": big, "alternate": None, "ranked": [big], "rejected_counts": []}]
        RD.nesting(readings, Policy())
        self.assertEqual(readings[0]["nesting"], "NOT_NESTED")                          # 50 -> 80 is no leg of big
        self.assertEqual(readings[0]["nesting_by_key"][RD._key(alt)], "NOT_NESTED")     # alternates are checked too
        out = RD.combine(readings, Policy())
        pooled = [e["count"]["pattern"] for e in out["pooled"]]
        self.assertEqual(pooled, ["impulse"])                                            # neither is accepted
        self.assertEqual(len(out["not_nested"]), 3)          # w2's two, and w5's impulse (no leg of w8's same count)
        self.assertEqual(out["pooled"][0]["readings"], ["w8"])                          # it stays from its own reading
        kept = RD.combine(readings, Policy(nesting_reject=False))
        self.assertEqual(len(kept["pooled"]), 3)                                         # off: kept, weight cut
        readings[0]["primary"] = small
        RD.nesting(readings, Policy())
        self.assertEqual(readings[0]["nesting"], "FITS")
        empty = [dict(readings[0]), {**readings[1], "ranked": [dict(big, status=FAIL)]}]
        RD.nesting(empty, Policy())
        self.assertEqual(empty[0]["nesting"], "UNCHECKED")                               # nothing to nest into


IMPULSE = [100, 200, 170, 190, 175, 185, 150, 400, 330, 360, 300, 450, 420]   # wave 2 in five legs, wave 4 in three


class HMatrices(unittest.TestCase):
    """H1 / H2 / H5: a matrix for every corrective span of each context and for the forming correction; positions of
    combinations (X, Y) too; every row carries its result, rule IDs, weight, invalidation, confirmation and why."""

    def test_every_span_both_directions(self):
        times = [0, end_t(0), end_t(5), end_t(6), end_t(9), end_t(10)]
        for f in (lambda v: v, lambda v: 1000 - v):
            bars = path([f(v) for v in IMPULSE])
            imp = {"count": _count("impulse", [f(v) for v in (100, 200, 150, 400, 300, 450)], times=times),
                   "readings": ["w2"], "weight": 60.0}
            spans = FULL.matrices([imp], FULL._rows(bars), Policy(), None)
            self.assertEqual([(m["position_label"], m["forming"]) for m in spans], [("2", False), ("4", False)])
            for m in spans:
                self.assertEqual(m["context"]["rank"], 1)
                fails = [r for r in m["rows"] if r["result"] == "FAIL"]
                self.assertTrue(all(r["failed_ids"] and r["why_text"].startswith("FAIL") and r["weight"] == 0
                                    for r in fails))
                ok = [r for r in m["rows"] if r["result"] != "FAIL"]
                self.assertTrue(ok)
                for r in ok:                                                          # H5 columns per row
                    self.assertGreater(r["weight"], 0)
                    self.assertTrue(r["why_text"])
                    self.assertIn("invalidation", r)
                    self.assertTrue(r["confirmation"]["beyond"])
            self.assertIn("T-R1", {i for r in spans[0]["rows"] for i in r["failed_ids"]})   # no triangle in wave 2

    def test_forming_correction_and_positions(self):
        bars = path(IMPULSE[:11])                                                       # ... 400, 330, 360, 300 (forming)
        c = _count("impulse", [100, 200, 150, 400], times=[bars[0]["t"], end_t(0), end_t(5), end_t(6)])
        c["anchors"][0] = (bars[0]["t"], bars[0]["low"], 0)
        self.assertEqual(FULL.forming_correction(c), (3, "4"))
        spans = FULL.matrices([{"count": c, "readings": ["w2"], "weight": 100.0}], FULL._rows(bars), Policy(), None)
        forming = [m for m in spans if m["forming"]]
        self.assertEqual(len(forming), 1)
        self.assertEqual((forming[0]["position_label"], forming[0]["span_prices"][0]), ("4", 400.0))
        self.assertEqual({FULL.POSITION_LABEL[FULL.ALL_POSITIONS[k]] for k in
                          (("double_three", 1), ("double_three", 2), ("triple_three", 4))}, {"X", "Y", "Z"})
        self.assertLessEqual(len(FULL.matrices([{"count": c, "readings": ["w2"], "weight": 1}] * 9, FULL._rows(bars),
                                               Policy(matrix_max_spans=2), None)), 2)

    def test_triangle_leg_ratio_guide(self):
        import ew_fib as fib
        from ew_guides import score
        for sign in (1, -1):
            p = [sign * v for v in (100, 90, 98, 92, 96)]
            target = fib.triangle_leg_levels(p, "contracting")[0]["price"]
            for e, want in ((target, PASS), (target + sign * 3, WARN)):
                c = {"pattern": "triangle", "direction": -sign, "subtype": "contracting_triangle",
                     "anchors": [(k * 10, v, k * 10) for k, v in enumerate(p + [e])]}
                g, _ = score(c, None, Policy())
                self.assertEqual(g["fibonacci_fit"]["status"], want)
                self.assertIn("error", g["fibonacci_fit"])                              # with its number


class RScenarios(unittest.TestCase):
    def test_prior_lower_fourth_and_events(self):
        sub3 = {"leg": 3, "waves": 5, "pattern": "impulse", "anchors": [(20, 150), (22, 250), (24, 220), (28, 360), (30, 330), (34, 400)]}
        c = _count("impulse", [100, 200, 150, 400], subdivisions=["UNVERIFIED", "UNVERIFIED", sub3])
        self.assertEqual(FULL._prior_lower_fourth(c, 3), 330.0)
        self.assertIsNone(FULL._prior_lower_fourth(c, 1))                               # wave 1 not read: none
        for sign in (1, -1):
            s0, s1 = sign * 100, sign * 200
            sc = LV.scenarios(s0, s1, {"passing": [{"weight": 40, "character": "SHARP"}, {"weight": 60, "character": "SIDEWAYS"}]},
                              prior_lower_fourth=sign * 160)
            self.assertEqual(next(x for x in sc if x["character"].startswith("deep"))["prior_lower_fourth"], sign * 160)
            got = LV.scenario_events(sc, s0, s1, [(1, sign * 160), (2, sign * 148), (3, sign * 140)])
            deep = next(x for x in got["scenarios"] if x["character"].startswith("deep"))
            side = next(x for x in got["scenarios"] if x["character"].startswith("shallow"))
            self.assertEqual([e["event"] for e in got["events"]], ["CONFIRM LEVEL CROSSED", "VOID"])
            self.assertEqual((e := got["events"][0])["t"], 1)                           # .382 crossed: logged only
            self.assertEqual(e["weights"][deep["character"]], 40.0)
            self.assertEqual((deep["weight"], side["weight"], side["state"]), (100.0, 0.0, "VOID"))   # .5 crossed
            self.assertEqual(got["events"][1]["t"], 2)
            self.assertEqual(got["scenarios"][0]["character"], deep["character"])        # re-ranked


class SCompare(unittest.TestCase):
    def test_policy_switch_and_group_run(self):
        rows = [{"instrument": "X", "character": "SHARP", "weight": 60, "direction": 1},
                {"instrument": "Y", "character": "SIDEWAYS", "weight": 50, "direction": 1},
                {"instrument": "Z", "character": "SHARP", "weight": 40, "direction": -1}]
        off = LV.compare(rows)
        self.assertEqual(([r["weight"] for r in off["table"]], off["direction_scored"]), ([60, 50, 40], False))
        on = LV.compare(rows, policy=Policy(compare_direction_scored=True, direction_disagree_factor=.5))
        self.assertEqual([r["weight"] for r in on["table"]], [60, 50, 20.0])            # against the majority only
        self.assertEqual((on["rejected"], on["characters"]), ([], "DIFFERENT (normal)"))
        bars = path(IMPULSE)
        pol = Policy(instrument_groups={"index and sector": ["X", "Y"]})
        got = FULL.analyze_group({"X": (bars, {}), "Y": (mirror_bars(bars), {})}, pol)
        table = got["comparisons"]["index and sector"]
        self.assertEqual([r["instrument"] for r in table["table"]], ["X", "Y"])
        self.assertEqual(table["rejected"], [])
        self.assertIn("## Comparison", FULL.marathi_tables(got["reports"]["X"], table))
        self.assertEqual(FULL.analyze_group({"X": (bars, {})}, pol)["comparisons"], {})  # one instrument: none


class Q1Challenge(unittest.TestCase):
    def test_alternate_and_invalidation_challenge(self):
        lead = _count("zigzag", [100, 90, 96, 85], times=[0, 10, 20, 30], invalidation={"price": 100.0},
                      confirmation={"price": 80.0})
        alt = _count("flat", [100, 90, 99, 89], times=[0, 10, 20, 30], confirmation={"price": 88.0})
        bars = [{"t": 40, "close": 87.0}]
        self.assertEqual(RD.challenge(lead, [alt], bars), ["alternate flat confirmed by a close beyond 88.0"])
        self.assertEqual(RD.challenge(lead, [alt], [{"t": 40, "close": 101.0}])[0],
                         "zigzag: a close beyond its invalidation 100.0")
        self.assertEqual(RD.challenge(lead, [alt], [{"t": 40, "close": 79.0}]), [])     # the leader confirmed first
        readings = [{"width": w, "merge_equal": True, "primary": lead, "alternate": alt, "ranked": [lead, alt],
                     "rejected_counts": [], "nesting": "UNCHECKED"} for w in (2, 5, 8)]
        lead["weight_raw"], alt["weight_raw"] = .6, .4
        out = RD.combine(readings, Policy(), bars=bars)
        self.assertEqual(out["primary"]["pattern"], "flat")                             # re-ranked after the challenge
        self.assertIn("alternate flat confirmed by a close beyond 88.0", out["passes"][0]["changed"])


def kg_bars(motive, a_end, b_end, sub, last):
    """Bars along 0-1-2-3, A, B and the forming C's sub-waves (i, ii, iii) to the last close (made-up times)."""
    return path([*motive, a_end, b_end, *sub[1:4], last])


def kg_count(motive, a_end, b_end, plf, bars):
    p0, p1, p2, p3 = motive
    lead = (p3 - p2)
    sub3 = {"leg": 3, "waves": 5, "pattern": "impulse",
            "anchors": [(0, p2), (1, p2 + .4 * lead), (2, p2 + .3 * lead), (3, p2 + .9 * lead), (4, plf), (5, p3)]}
    c = _count("impulse", list(motive), times=[bars[0]["t"], end_t(0), end_t(1), end_t(2)],
               subdivisions=["UNVERIFIED", {"leg": 2, "waves": 3, "pattern": "flat"}, sub3])
    c["anchors"][0] = (bars[0]["t"], float(bars[0]["low"] if p1 > p0 else bars[0]["high"]), 0)
    c["status"], c["complete"] = "PENDING", False
    c["forming_tail"] = {"position": "4", "labels": ["A", "B"], "prices": [p3, a_end, b_end],
                         "times": [end_t(2), end_t(3), end_t(4)]}
    return c


class ILive(unittest.TestCase):
    """I1-I3 / J2 through the engine path (ew_full.live_state): wave 4 forming as a zigzag after 0-1-2-3."""

    def run_live(self, motive, a_end, b_end, sub, last, plf, data=None):
        bars = kg_bars(motive, a_end, b_end, sub, last)
        c = kg_count(motive, a_end, b_end, plf, bars)
        return FULL.live_state(c, FULL._rows(bars), Policy(degree_widths={"higher": 4, "middle": 2, "lower": 1}),
                               data or {}, None, None)

    def test_neutral_state_zone_sub_count_and_plans(self):
        lv = self.run_live([100, 140, 125, 300], 260, 290, [290, 280, 286, 240], 250, 222)
        st = lv["state"]
        self.assertEqual((st["b_over_a"], st["rule_level"], st["alternation"]), (0.75, 140, "MET"))
        self.assertEqual(next(x for x in st["levels"] if x["name"] == "C = A")["state"], "STALE")
        self.assertIn("prior lower-degree fourth wave", lv["zone"]["members"])
        sub = lv["sub_count"]
        self.assertEqual([lab for _, _, lab in sub["labels"]], ["(i)", "(ii)", "(iii)"])
        self.assertEqual((sub["sub4_zone"], sub["rule_level"], sub["rules"]), ({"low": 250.9, "high": 257.6}, 280.0, "PENDING"))
        by = {p["degree"]: p for p in lv["plans"]}
        self.assertTrue(by["lower"]["state"].startswith("WAIT (price beyond the sub-wave 4 zone"))
        self.assertTrue(by["higher"]["state"].startswith("WAIT (armed only in the target zone"))
        self.assertEqual(lv["zone_from_t"], end_t(4))

    def test_off_screen_label(self):
        data = {"ew_screenshot": {"last_price": 230.0, "price_tolerance": 1.0}}
        lv = self.run_live([100, 140, 125, 300], 260, 290, [290, 280, 286, 240], 250, 222, data)
        self.assertEqual((lv["last"], lv["off_screen"]), (230.0, True))                 # used for the target state
        self.assertTrue(all(p["state"] == "WAIT (latest bars off-screen)" for p in lv["plans"]))
        on = self.run_live([100, 140, 125, 300], 260, 290, [290, 280, 286, 240], 250, 222,
                           {"ew_screenshot": {"last_price": 250.5, "price_tolerance": 1.0}})
        self.assertFalse(on["off_screen"])
        flag = FULL.last_price(FULL._rows([{"t": 0, "high": 2, "low": 1, "close": 1.5}]), {"ew_screenshot": {"off_screen": True}})
        self.assertEqual((flag["price"], flag["off_screen"]), (1.5, True))

    @unittest.skipUnless(KG_KEY, REASON)
    def test_kg_key_through_the_engine_path(self):
        i, x = KG_KEY["inputs"], KG_KEY["expected"]
        lv = self.run_live(i["impulse"], i["a_end"], i["b_end"], i["sub"], i["last"], i["prior_lower_fourth"])
        self.assertEqual([round(lv["zone"]["low"]), round(lv["zone"]["high"])], x["zone"])
        sub = lv["sub_count"]
        self.assertEqual([round(sub["sub4_zone"]["low"]), round(sub["sub4_zone"]["high"])], x["sub4_zone"])
        self.assertEqual(sub["rule_level"], x["sub_rule_level"])
        self.assertEqual([round(sub["sub5_projection"]["low"]), round(sub["sub5_projection"]["high"])], x["sub5_projection"])
        by = {p["degree"]: p for p in lv["plans"]}
        self.assertTrue(by["lower"]["state"].startswith("WAIT (price beyond the sub-wave 4 zone"))
        self.assertTrue(by["higher"]["state"].startswith("WAIT (armed only in the target zone"))

    def test_projection_states_and_sub_rules(self):
        c = _count("zigzag", [100, 90, 96], times=[0, 10, 20])
        c["complete"] = False
        got = {p["name"]: p["state"] for p in FULL.projection_states(c, [88.0])}       # C under way, at 88
        self.assertEqual((got["C = 0.618 x A"], got["C = 1.0 x A"], got["C = 1.618 x A"]), ("STALE", "ACTIVE", "ACTIVE"))
        self.assertEqual({p["state"] for p in FULL.projection_states(c, [70.0])}, {"STALE"})
        bad = LV.sub_count(290, 280, 291, 240, 250)                                      # ii beyond the leg's start
        self.assertEqual((bad["rules"], bad["failed_ids"]), (FAIL, ["I-R1"]))
        self.assertEqual([p["degree"] for p in LV.plans(None, bad)], [])                 # no lower plan on a FAIL
        inside = LV.sub_count(290, 280, 286, 240, 255)
        self.assertEqual(LV.plans(None, inside)[0]["state"], "ARMED")
        sw = _swings([300, 295, 280, 286, 240], HIGH)[1:]                                # a swing against the leg first
        sw[0] = Pivot(idx=1, t=10, known=10, price=301.0, kind=HIGH, degree="lower")
        leg = LV.forming_leg(0, 290.0, -1, sw, 250)
        self.assertEqual([p for _, p, _ in leg["labels"]], [280.0, 286.0, 240.0])


class KVerify(unittest.TestCase):
    def test_ratios_projections_notation(self):
        bars = path([100, 90, 96, 85, 87])
        times = [bars[0]["t"], end_t(0), end_t(1), end_t(2)]
        c = _count("zigzag", [100, 90, 96, 85], times=times)
        c["anchors"][0] = (bars[0]["t"], bars[0]["high"], 0)
        ba = 6 / (c["anchors"][0][1] - 90)
        c["guides"] = {"b_band": {"status": PASS, "retracement": ba}}
        good = FULL.verify(c, bars, Policy(), {"status": "VERIFIED"})
        self.assertEqual(next(r for r in good if r["check"] == "ratios recomputed")["result"], PASS)
        c["guides"]["b_band"]["retracement"] = ba + .1                                    # stored ratio wrong
        bad = FULL.verify(c, bars, Policy(), {"status": "VERIFIED"})
        self.assertEqual(next(r for r in bad if r["check"] == "ratios recomputed")["result"], FAIL)
        c["guides"]["b_band"]["retracement"] = ba
        c["forming_tail"] = {"labels": ["A", "B"]}                                       # A / B at two degrees
        note = next(r for r in FULL.verify(c, bars, Policy(), {"status": "VERIFIED"}) if r["check"] == "notation")
        self.assertEqual(note["result"], FAIL)
        self.assertIn("reused at two degrees", note["detail"])
        c.pop("forming_tail")
        c["complete"] = True
        after = next(r for r in FULL.verify(c, path([100, 90, 96, 85, 120]), Policy(), {"status": "VERIFIED"})
                     if r["check"] == "bars after the last anchor")
        self.assertIn("projections STALE", after["detail"])

    def test_failed_check_relabels_or_downgrades(self):
        bars = path([100, 90, 96, 85, 87])
        good = _count("zigzag", [100, 90, 96, 85], times=[bars[0]["t"], end_t(0), end_t(1), end_t(2)])
        good["anchors"][0] = (bars[0]["t"], bars[0]["high"], 0)
        broken = _count("flat", [999, 90, 96, 85], times=[bars[0]["t"], end_t(0), end_t(1), end_t(2)])
        verified = {"status": "VERIFIED", "bars_from_edge": 9}

        def fake(pooled):
            return {"primary": pooled[0], "alternate": pooled[1] if len(pooled) > 1 else None, "origin": verified,
                    "pooled": [{"count": c, "weight": 50.0, "readings": ["w2"]} for c in pooled],
                    "readings": [], "agreement": "AGREED", "primaries": [], "passes": [], "not_nested": []}
        with mock.patch.object(FULL, "run_readings", lambda *a, **k: fake([broken, good])), \
                mock.patch.object(FULL, "origin_check", lambda *a, **k: verified):
            rep = FULL.analyze(bars)
        self.assertEqual((rep["primary"]["pattern"], rep["relabel"]["to"]), ("zigzag", "zigzag"))
        self.assertIn("anchors on candle wicks", rep["relabel"]["failed_checks"])
        self.assertIn("Relabel: flat → zigzag", FULL.marathi_tables(rep))
        with mock.patch.object(FULL, "run_readings", lambda *a, **k: fake([broken])):
            rep = FULL.analyze(bars)
        self.assertEqual((rep["primary"]["pattern"], rep["status"], rep["relabel"]), ("flat", "UNVERIFIED", None))


class LOutput(unittest.TestCase):
    def test_tables_engine_live_and_chart(self):
        bars = kg_bars([100, 140, 125, 300], 260, 290, [290, 280, 286, 240], 250)
        c = kg_count([100, 140, 125, 300], 260, 290, 222, bars)
        rep = FULL.analyze(bars)
        rep["live"] = FULL.live_state(c, FULL._rows(bars), Policy(degree_widths={"higher": 4, "middle": 2, "lower": 1}),
                                      {}, None, None)
        text = FULL.marathi_tables(rep)
        for head in ("## Live state", "Target zone", "## Plans", "Sub-count", "## Verification"):
            self.assertIn(head, text)
        from ew_engine import run
        out = run(bars, {})
        self.assertIn("live", out)
        self.assertEqual(out["live"], out["full"]["live"])
        from ew_overlay import live_items, status_lines
        engine = {**out, "live": rep["live"], "sub_count": None}
        lines = status_lines(engine)
        self.assertTrue(any(x.startswith("TARGET ZONE: ") for x in lines))
        self.assertTrue(any(x.startswith("STALE targets: ") for x in lines))
        self.assertTrue(any(x.startswith("PLAN higher: WAIT") for x in lines))
        drawn = []
        live_items(engine, lambda layer, pts, **kw: drawn.append(kw), bars[-1]["t"])
        self.assertTrue(any(str(d.get("label", "")).startswith("TARGET ZONE") and d["shape"] == "zone" for d in drawn))
        self.assertTrue(any(d.get("style") == "Stale" for d in drawn))                  # crossed targets grey
        self.assertTrue(any(d.get("style") == "Subwave" for d in drawn))                # forming leg, lower degree

    def test_live_drawn_without_chart_primary(self):
        """L2: the live zone and the panel are drawn even when the chart's own tracked primary is missing."""
        bars = kg_bars([100, 140, 125, 300], 260, 290, [290, 280, 286, 240], 250)
        c = kg_count([100, 140, 125, 300], 260, 290, 222, bars)
        live = FULL.live_state(c, FULL._rows(bars), Policy(degree_widths={"higher": 4, "middle": 2, "lower": 1}),
                               {}, None, None)
        from ew_overlay import items
        spec = {"time_axis": [(r["t"], 0) for r in bars], "price_axis": [(50.0, 0), (350.0, 0)]}
        self.assertEqual(items({"primary": None}, spec), [])                          # nothing to draw
        got = items({"primary": None, "live": live}, spec)
        self.assertTrue(any(g.get("shape") == "zone" and str(g.get("label", "")).startswith("TARGET ZONE") for g in got))
        panel = [g for g in got if g.get("shape") == "panel"]
        self.assertEqual(len(panel), 1)
        self.assertTrue(any(x.startswith("TARGET ZONE: ") for x in panel[0]["lines"]))


class KFExtra(unittest.TestCase):
    """K-F: the W flat meets the expanded-flat B guide; X and Y are the anchors the order names."""

    def check(self, piv, prior, x_end, y_end):
        from ew_matrix import span_readings
        out = span_readings(_swings(piv), 0, 5, "2", Policy(), prior=tuple(prior))
        p = out["primary"]
        w = p["composition"][0]
        self.assertEqual((w["pattern"], w["book_guides"]["flat_b_size"]["status"]), ("flat", PASS))
        self.assertGreater(w["book_guides"]["flat_b_size"]["b_of_a"], 1.0)              # B beyond A's start: expanded
        self.assertEqual(p["legs"][2:], [x_end, y_end])

    def test_neutral(self):
        self.check([200, 160, 215, 160, 210, 160], (100, 200), 210.0, 160.0)

    @unittest.skipUnless(KF_KEY and "x_end" in KF_KEY.get("expected", {}), REASON)
    def test_key(self):
        x = KF_KEY["expected"]
        self.check(KF_KEY["inputs"]["pivots"], KF_KEY["inputs"]["prior"], x["x_end"], x["y_end"])
        self.assertEqual(x["w_flat_b_size"], PASS)


class KHBothDirections(unittest.TestCase):
    def test_rules_mirrored_and_kinds(self):
        from ew_rules import evaluate
        tri, zz = {"pattern": "triangle", "status": PASS}, {"pattern": "zigzag", "status": PASS}
        for sign in (1, -1):
            m = lambda v: [sign * x for x in v]                                         # noqa: E731
            for forms in (["triangle", None, None], [None, "triangle", None]):
                self.assertIn("F-R2", evaluate("flat", m([100, 94, 99, 93]), complete=True, forms=forms)["failed_ids"])
            self.assertIn("C-R2", evaluate("double_three", m([100, 94, 98, 92]), complete=True, children=[tri, zz, zz])["failed_ids"])
            four = evaluate("triple_three", m([100, 94, 98, 92, 96, 90]), complete=True, children=[zz, zz, zz, zz, zz, zz, zz])
            self.assertIn("C-R1", four["failed_ids"])                                    # four structures, judged
            for prices, kind in (([100, 90, 98, 92, 96, 94], "contracting_triangle"),
                                 ([100, 90, 98, 92, 98, 95], "barrier_triangle"),
                                 ([100, 90, 101, 93, 99, 95], "running_triangle")):
                got = evaluate("triangle", m(prices), position="4")
                self.assertEqual((got["subtype"], got["status"] != FAIL), (kind, True))


class KJWiderView(unittest.TestCase):
    def test_engine_origin_moves_and_relabel_is_logged(self):
        full = path([180, 140, 100, 200, 150, 400, 330, 360, 300, 450, 420])
        for bars in (full, mirror_bars(full)):
            got = RD.wider_view(bars[36:], bars, Policy())
            self.assertEqual(got["narrow"]["origin"]["status"], "UNVERIFIED")
            self.assertIn("wider view", got["narrow"]["origin"]["ask"])
            self.assertEqual(got["wide"]["origin"]["status"], "VERIFIED")
            true = min(bars, key=lambda b: b["low"]) if bars is full else max(bars, key=lambda b: b["high"])
            self.assertEqual(got["wide"]["primary"]["anchors"][0][0], true["t"])          # the true extreme
            self.assertTrue(got["origin_moved"])
            inside = [r for r in got["relabel"] if r["now"].startswith("sub-wave inside wave")]
            self.assertTrue(inside)
            self.assertEqual(len(got["relabel"]), len(got["narrow"]["primary"]["anchors"]))

    def test_story_waves_1_2_become_sub_waves_of_4(self):
        narrow = _count("impulse", [250, 400, 330], times=[45, 50, 60])
        wide = _count("impulse", [100, 200, 150, 400, 300], times=[10, 20, 30, 50, 80])
        log = RD.relabel_log(narrow, wide)
        self.assertEqual([r["now"] for r in log], ["sub-wave inside wave 3 (impulse)", "3 (impulse)",
                                                     "sub-wave inside wave 4 (impulse)"])
        self.assertEqual([r["was"].split()[0] for r in log], ["0", "1", "2"])


if __name__ == "__main__":
    unittest.main()
