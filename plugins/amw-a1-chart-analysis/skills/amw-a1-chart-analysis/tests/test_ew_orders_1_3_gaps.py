"""Remaining PARTIAL rows of orders 1-3 (build prompt, follow-ups 1 and 2), re-audit of v0.18.0.

Made-up neutral numbers only (no instrument prices, no dates, no book values). Every pattern test runs bull and bear
(mirrored). The cluster-calibration book cases are private (trade-data fixtures/amw_keys/BOOK-clusters.json through
AMW_TRADE_DATA) and skip without it. Bar numbers only; no clock logic."""
from pathlib import Path
from types import SimpleNamespace
import os
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE / "fixtures"))
sys.path.insert(0, str(HERE.parents[2] / "backtest"))
sys.path.insert(0, str(HERE))

from market import Bar
from ew_types import FAIL, HIGH, LOW, PASS, PENDING, WARN, Policy, new_count
import ew_rules as M3
import ew_guides as M4
import ew_fib as M5
import ew_confirm as M8
import ew_manage as M9
import ew_options as M10

SIDES = (1, -1)


def mirror(prices, s, pivot=200.0):
    """Bull prices as given; bear = pivot - p (every leg reversed, same lengths)."""
    return [p if s > 0 else pivot - p for p in prices]


def T(n):
    return list(range(0, 2 * n, 2))


def ev(pattern, prices, **kw):
    return M3.evaluate(pattern, prices, times=T(len(prices)), **kw)


# ---- M3 rules ------------------------------------------------------------------------------------------------

class M3dSubdivisionForms(unittest.TestCase):
    """I-R4: waves 1 / 5 motive, wave 3 an impulse (never a diagonal), waves 2 / 4 corrective, from the legs' forms."""
    P = [100, 110, 104, 120, 114, 126]

    def test_valid_forms_pass_both_directions(self):
        for s in SIDES:
            out = ev("impulse", mirror(self.P, s), complete=True,
                     forms=["leading", "zigzag", "impulse", "triangle", "ending"])
            self.assertEqual(out["rules"]["subdivision_forms"], PASS, s)
            self.assertNotEqual(out["status"], FAIL, s)

    def test_each_broken_leg_form_fails_with_i_r4(self):
        broken = {"wave 3 a diagonal": ["impulse", "zigzag", "ending", "flat", "impulse"],
                  "wave 1 an ending diagonal": ["ending", "zigzag", "impulse", "flat", "impulse"],
                  "wave 5 a leading diagonal": ["impulse", "zigzag", "impulse", "flat", "leading"],
                  "wave 2 motive": ["impulse", "impulse", "impulse", "flat", "impulse"],
                  "wave 4 motive": ["impulse", "zigzag", "impulse", "impulse", "impulse"],
                  "wave 1 corrective": ["zigzag", "zigzag", "impulse", "flat", "impulse"]}
        for s in SIDES:
            for why, forms in broken.items():
                out = ev("impulse", mirror(self.P, s), complete=True, forms=forms)
                self.assertEqual(out["rules"]["subdivision_forms"], FAIL, (s, why))
                self.assertIn("I-R4", out["failed_ids"], (s, why))

    def test_unread_legs_are_not_evidence(self):
        out = ev("impulse", self.P, complete=True, forms=[None] * 5)
        self.assertNotIn("subdivision_forms", out["rules"])
        part = ev("impulse", self.P, complete=True, forms=[None, None, "impulse", None, None])
        self.assertEqual(part["rules"]["subdivision_forms"], PASS)


class M3eExpandingDiagonalFlag(unittest.TestCase):
    P = [100, 103, 101, 105, 102, 107]           # L1 3 < L3 4 < L5 5, L4 3 > L2 2, lines diverge

    def test_expanding_ending_diagonal_is_flagged_rare_not_failed(self):
        for s in SIDES:
            out = ev("ending", mirror(self.P, s), position="5")
            self.assertEqual(out["subtype"], "ending_expanding", s)
            self.assertEqual(out["guides"]["expanding_diagonal_rare"], WARN, s)
            self.assertNotEqual(out["status"], FAIL, s)

    def test_contracting_diagonal_has_no_rare_flag(self):
        for s in SIDES:
            out = ev("ending", mirror([100, 106, 102, 106.5, 104, 106.8], s), position="5")
            self.assertEqual(out["subtype"], "ending_contracting", s)
            self.assertNotIn("expanding_diagonal_rare", out["guides"], s)


class M3gZigzagSubdivisions(unittest.TestCase):
    P = [100, 110, 104, 116]

    def test_5_3_5_passes_and_any_other_tuple_fails_z_r1(self):
        for s in SIDES:
            ok = ev("zigzag", mirror(self.P, s), complete=True, subdivisions=(5, 3, 5))
            self.assertEqual(ok["rules"]["subdivisions"], PASS, s)
            for bad in ((3, 3, 5), (5, 5, 5), (5, 3, 3)):
                out = ev("zigzag", mirror(self.P, s), complete=True, subdivisions=bad)
                self.assertEqual(out["rules"]["subdivisions"], FAIL, (s, bad))
                self.assertIn("Z-R1", out["failed_ids"], (s, bad))


class M3iExpandingTriangle(unittest.TestCase):
    P = [100, 103, 101, 106, 98, 110]            # each leg beyond the previous start

    def test_expanding_subtype_both_directions(self):
        for s in SIDES:
            out = ev("triangle", mirror(self.P, s), position="4", complete=True)
            self.assertEqual(out["subtype"], "expanding_triangle", s)
            self.assertEqual(out["rules"]["triangle_boundaries"], PASS, s)
            self.assertNotEqual(out["status"], FAIL, s)


class M3jCombinationRules(unittest.TestCase):
    ZZ = {"pattern": "zigzag", "status": PASS}

    def test_connector_families_and_directional_progress(self):
        for s in SIDES:
            good = ev("double_zigzag", mirror([100, 110, 105, 112], s), complete=True,
                      children=[self.ZZ, {"pattern": "flat", "status": PASS}, self.ZZ])
            self.assertEqual(good["rules"]["connector_families"], PASS, s)
            self.assertEqual(good["rules"]["directional_progress"], PASS, s)
            x_motive = ev("double_zigzag", mirror([100, 110, 105, 112], s), complete=True,
                          children=[self.ZZ, {"pattern": "impulse", "status": PASS}, self.ZZ])
            self.assertEqual(x_motive["rules"]["connector_families"], FAIL, s)
            no_progress = ev("double_zigzag", mirror([100, 110, 105, 108], s), complete=True,
                             children=[self.ZZ, {"pattern": "flat", "status": PASS}, self.ZZ])
            self.assertEqual(no_progress["rules"]["directional_progress"], FAIL, s)
            self.assertEqual(no_progress["status"], FAIL, s)

    def test_triple_zigzag_mirrored(self):
        kids = [self.ZZ, {"pattern": "zigzag", "status": PASS}] * 2 + [self.ZZ]
        for s in SIDES:
            ok = ev("triple_zigzag", mirror([100, 110, 105, 115, 111, 120], s), complete=True, children=kids)
            self.assertNotEqual(ok["status"], FAIL, s)
            x_beyond = ev("triple_zigzag", mirror([100, 110, 99, 115, 111, 120], s), complete=True, children=kids)
            self.assertIn("ZZ-R2", x_beyond["failed_ids"], s)


class M3lCorrectionNetRetracement(unittest.TestCase):
    """Every correction achieves some net retracement of the wave it corrects: its end lies beyond its start in the
    correction's direction (net of the whole correction, not B vs A)."""

    def test_flat_triangle_and_combination(self):
        cases = {"flat": ([100, 110, 98, 105], [100, 110, 98, 99], {"subdivisions": (3, 3, 5)}),
                 "triangle": ([100, 110, 95, 108, 97, 104], [100, 110, 95, 108, 97, 99], {"position": "4"}),
                 "double_three": ([100, 110, 95, 104], [100, 110, 95, 99],
                                  {"children": [{"pattern": "flat", "status": PASS}, {"pattern": "zigzag", "status": PASS},
                                                {"pattern": "flat", "status": PASS}]})}
        for s in SIDES:
            for pattern, (good, bad, kw) in cases.items():
                ok = ev(pattern, mirror(good, s), complete=True, **kw)
                self.assertEqual(ok["rules"]["correction_net_retracement"], PASS, (s, pattern))
                out = ev(pattern, mirror(bad, s), complete=True, **kw)
                self.assertEqual(out["rules"]["correction_net_retracement"], FAIL, (s, pattern))
                self.assertIn("M3-NET", out["failed_ids"], (s, pattern))

    def test_only_checked_once_complete(self):
        out = ev("flat", [100, 110, 98, 99], complete=False, subdivisions=(3, 3, 5))
        self.assertNotIn("correction_net_retracement", out["rules"])

    def test_motive_waves_are_not_corrections(self):
        out = ev("impulse", [100, 110, 104, 120, 114, 126], complete=True)
        self.assertNotIn("correction_net_retracement", out["rules"])


class T3LeadingDiagonalMirrored(unittest.TestCase):
    P = [100, 106, 102, 106.5, 104, 106.8]       # contracting, wave 4 overlaps wave 1

    def test_valid_and_each_rule_broken(self):
        for s in SIDES:
            ok = ev("leading", mirror(self.P, s), position="1", subdivisions=(5, 3, 5, 3, 5))
            self.assertIn(ok["status"], (PASS, PENDING), s)
            self.assertEqual(ok["subtype"], "leading_contracting", s)
            wrong_place = ev("leading", mirror(self.P, s), position="3")
            self.assertEqual(wrong_place["rules"]["wave_position"], FAIL, s)
            subs = ev("leading", mirror(self.P, s), position="1", subdivisions=(5, 5, 5, 5, 5))
            self.assertEqual(subs["rules"]["subdivisions"], FAIL, s)
            w2 = ev("leading", mirror([100, 106, 99, 106.5, 104, 106.8], s), position="1")
            self.assertEqual(w2["rules"]["wave_2_origin"], FAIL, s)
            lengths = ev("leading", mirror([100, 106, 102, 108.5, 104, 106.8], s), position="1")
            self.assertEqual(lengths["status"], FAIL, s)


# ---- M4 guides -----------------------------------------------------------------------------------------------

class M4dBBands(unittest.TestCase):
    def test_running_triangle_flat_and_combination_bands(self):
        # A = 10; B retraces .25 / .45 / .60 of A.
        cases = {"running_triangle": (.25, .45), "flat": (.60, .85), "double_three": (.45, .60)}
        for s in SIDES:
            for form, (inside, outside) in cases.items():
                for r, want in ((inside, PASS), (outside, WARN)):
                    p = mirror([100, 110, 110 - 10 * r], s)
                    g = M4.b_band(p, form)
                    self.assertEqual(g["status"], want, (s, form, r))
            rules = ev("zigzag", mirror([100, 110, 107.5, 116], s), forms=["impulse", "running_triangle", "impulse"])
            self.assertEqual(rules["guides"]["B_band_for_form"], PASS, s)
            rules = ev("zigzag", mirror([100, 110, 104.5, 116], s), forms=["impulse", "running_triangle", "impulse"])
            self.assertEqual(rules["guides"]["B_band_for_form"], WARN, s)


class M4fExtensionConsequence(unittest.TestCase):
    def test_w1_extended_and_w1_about_w3(self):
        pol = Policy()
        for s in SIDES:
            w1_ext_ok = mirror([100, 120, 110, 118, 115, 123], s)       # w1 20, w3 8, w5 8
            self.assertEqual(M4.extension_consequence(w1_ext_ok, 1, pol)["status"], PASS, s)
            w1_ext_bad = mirror([100, 120, 110, 118, 115, 128], s)      # w5 13 vs w3 8
            self.assertEqual(M4.extension_consequence(w1_ext_bad, 1, pol)["status"], WARN, s)
            equal13 = mirror([100, 110, 105, 115, 112, 130], s)         # w1 10 ~ w3 10 -> expect an extended 5
            self.assertEqual(M4.extension_consequence(equal13, 5, pol)["status"], PASS, s)
            self.assertEqual(M4.extension_consequence(equal13, 3, pol)["status"], WARN, s)


# ---- M5 levels -----------------------------------------------------------------------------------------------

class M5bMultiples(unittest.TestCase):
    def test_double_zigzag_y_and_expanded_flat_beyond_a(self):
        for d in SIDES:
            w0, w1, x = 100.0, 100 + d * 10.0, 100 + d * 4.0
            lv = {(l["name"]): l["price"] for l in M5.double_zigzag_levels(w0, w1, x, d)}
            self.assertAlmostEqual(lv["Y = 0.618 x W"], x + d * 6.18)
            self.assertAlmostEqual(lv["Y = 0.618 x W beyond W end"], w1 + d * 6.18)
            a0, a1, b = 100.0, 100 + d * 10.0, 100 - d * 2.0
            fl = {l["name"]: l["price"] for l in M5.expanded_flat_levels(a0, a1, b, d)}
            self.assertAlmostEqual(fl["C = 0.618 x A beyond A end"], a1 + d * 6.18)
            self.assertAlmostEqual(fl["C = 1.618 x A"], b + d * 16.18)


class M5cBookSetsInPlans(unittest.TestCase):
    """INT-b / M5-c: advance_plans.projections draws every role from the book's own set, never the global list."""

    def test_roles_use_book_sets_only(self):
        from advance_plans import projections
        from ew_types import B_BANDS, RATIOS
        for s in SIDES:
            imp = {"pattern": "impulse", "status": "PENDING",
                   "anchors": list(zip(range(1, 6), mirror([100., 110., 104., 120., 114.], s)))}
            got = {}
            for l in projections(imp, "15m"):
                got.setdefault(l["wave_role"], set()).add(l["ratio"])
            self.assertEqual(got["2"], set(RATIOS["retrace_w2"]))
            self.assertEqual(got["3"], set(RATIOS["w3_of_w1"]))
            self.assertEqual(got["4"], set(RATIOS["retrace_w4"]))
            zz = {"pattern": "zigzag", "status": "PENDING",
                  "anchors": list(zip(range(1, 5), mirror([100., 110., 104., 116.], s)))}
            levels = projections(zz, "15m")
            b = [l for l in levels if l["wave_role"] == "B"]
            edges = {e for band in B_BANDS.values() for e in band}
            self.assertEqual({l["ratio"] for l in b}, edges)
            self.assertTrue(all(l["ratio"] < 1 and "B band if B is a" in l["condition"] for l in b))
            c = {l["ratio"] for l in levels if l["wave_role"] == "C" and l["measurement"] == "COMPLETION"}
            self.assertEqual(c, set(RATIOS["zigzag_c_of_a"]))
            for l in levels:
                self.assertNotIn(l["ratio"], (1.272, 2.0, 2.618) if l["wave_role"] in ("B", "C") else ())

    def test_flat_c_by_subtype(self):
        from advance_plans import projections
        a = list(zip(range(1, 5), [100., 110., 99., 112.]))
        c = lambda name: sorted(l["ratio"] for l in projections({"pattern": name, "status": "PENDING", "anchors": a},
                                                                 "15m")
                                if l["wave_role"] == "C" and l["measurement"] == "COMPLETION")
        self.assertEqual(c("regular_flat"), [1.0])
        self.assertEqual(c("expanded_flat"), [1.618])
        self.assertEqual(c("running_flat"), [])
        self.assertEqual(c("flat_family_subtype_provisional"), [1.0, 1.618])


class M5fNestedTriangleThrust(unittest.TestCase):
    OUTER = [(0, 100.0), (10, 120.0), (20, 104.0), (30, 116.0), (40, 107.0), (60, 113.0)]
    INNER = [(40, 107.0), (44, 112.0), (48, 108.5), (52, 111.5), (56, 109.5), (60, 113.0)]

    def test_e_triangle_measures_the_larger_triangle(self):
        for s in SIDES:
            outer = [(t, mirror([p], s)[0]) for t, p in self.OUTER]
            inner = [(t, mirror([p], s)[0]) for t, p in self.INNER]
            self.assertTrue(M5.contains_as_e(outer, inner))
            nested = M5.triangle_thrust_for(inner, -s, larger=outer)
            self.assertTrue(nested["nested_e"])
            self.assertAlmostEqual(nested["price"], M5.triangle_thrust(outer, -s)["price"])
            alone = M5.triangle_thrust_for(inner, -s)
            self.assertFalse(alone["nested_e"])
            self.assertAlmostEqual(alone["price"], M5.triangle_thrust(inner, -s)["price"])
            self.assertNotAlmostEqual(alone["price"], nested["price"])
            self.assertFalse(M5.contains_as_e(outer, inner[:5] + [(61, inner[-1][1])]))

    def test_engine_uses_the_larger_triangle_from_the_pool(self):
        import ew_engine
        rows = [{"t": t, "open": 100.0, "high": 121.0, "low": 99.0, "close": 100.0} for t in range(0, 61)]
        mk = lambda pts: dict(new_count("triangle", 1, [(t, p, t) for t, p in pts]), subtype="contracting_triangle",
                              status=PASS)
        inner, outer = mk(self.INNER), mk(self.OUTER)
        got = ew_engine.thrust(inner, rows, [outer, inner])
        self.assertTrue(got["nested_e"])
        self.assertAlmostEqual(got["price"], ew_engine.thrust(outer, rows)["price"])
        self.assertFalse(ew_engine.thrust(inner, rows, [inner])["nested_e"])


# ---- M6 -------------------------------------------------------------------------------------------------------

class M6eExtensionDegree(unittest.TestCase):
    def test_subwaves_compared_with_the_next_higher_degree_waves(self):
        from ew_counts import extension_degree_check, post_mortem
        p = [100, 110, 105, 135, 128, 140]                         # w1 10, w3 30, w5 12
        big = {3: [(i, v) for i, v in enumerate([105, 117, 112, 126, 121, 135])]}     # subwave max 14 >= 12
        small = {3: [(i, v) for i, v in enumerate([105, 111, 107, 116, 113, 124])]}   # 6 / 9 / 11 < 12
        for subs, larger in ((big, True), (small, False)):
            g = M4.extension(p, subs, Policy())
            count = {"pattern": "extended_3", "anchors": [(i, v) for i, v in enumerate(p)], "guides": {"extension": g}}
            chk = extension_degree_check(count)
            self.assertEqual(chk["next_higher_degree_max"], 12)
            self.assertEqual(chk["larger"], larger)
            warned = "extended wave whose own subwaves are not larger than the other motive waves" in post_mortem(count)
            self.assertEqual(warned, not larger)
        fallback = {"pattern": "extended_3", "anchors": [(i, v) for i, v in enumerate(p)],
                    "guides": {"extension": M4.extension(p, {}, Policy())}}
        self.assertIsNone(extension_degree_check(fallback))


# ---- M8 -------------------------------------------------------------------------------------------------------

def _bars(closes):
    out, prev = [], closes[0]
    for i, c in enumerate(closes):
        out.append(Bar((i + 1) * 60, prev, max(prev, c), min(prev, c), c))
        prev = c
    return out


class M8bWavePairAvC(unittest.TestCase):
    def test_a_vs_c_divergence_both_directions(self):
        for s in SIDES:
            pts = mirror([150, 130, 140, 125], s)                   # zigzag down (bull) / up (bear): C beyond A
            closes = []
            for k, p in enumerate(pts):
                if k:
                    closes.append((pts[k - 1] + p) / 2)
                closes.append(float(p))
            bars = _bars(closes)
            zz = new_count("zigzag", -s, [(bars[2 * k].t, pts[k], bars[2 * k].t) for k in range(4)])
            values = [50.0] * len(bars)
            values[2], values[6] = (20.0, 30.0) if s > 0 else (80.0, 70.0)
            out = M8.wave_pair_divergence(zz, values, bars)
            self.assertEqual((out["pair"], out["type"]), ("AvC", "BULLISH" if s > 0 else "BEARISH"), s)
            values[6] = 15.0 if s > 0 else 85.0
            self.assertEqual(M8.wave_pair_divergence(zz, values, bars)["type"], "NONE", s)


class M8cMacdDivergence(unittest.TestCase):
    @staticmethod
    def series():
        c = [100 + .05 * i * i for i in range(40)]                     # accelerating rise to the first high
        top = c[-1]
        c += [top - 1.5 * i for i in range(1, 11)]
        base = c[-1]
        c += [base + (top - base + .3) * i / 17 for i in range(1, 18)]    # slower rise to a marginally higher high
        return c

    def test_line_and_histogram_divergence_detected(self):
        for s in SIDES:
            c = mirror(self.series(), s)
            bars = _bars(c)
            kind = HIGH if s > 0 else LOW
            m = M8.macd(bars)
            r = M8.macd_divergence([((39, c[39], kind), (len(c) - 1, c[-1], kind))], m, Policy(enable_macd=True))
            want = "BEARISH" if s > 0 else "BULLISH"
            self.assertEqual((r["line"][0]["type"], r["hist"][0]["type"]), (want, want), s)

    def test_no_look_ahead(self):
        c = self.series()
        full, part = M8.macd(_bars(c)), M8.macd(_bars(c[:45]))
        self.assertEqual(full["line"][:45], part["line"])
        self.assertEqual(full["hist"][:45], part["hist"])


# ---- M9 -------------------------------------------------------------------------------------------------------

class M9bTriggerDetection(unittest.TestCase):
    """Tighten triggers found from bars / counts where the order defines them; FAST_MOVE stays undefined."""

    def rows(self, s, closes):
        out, prev = [], None
        for i, c in enumerate(mirror(closes, s)):
            o = c if prev is None else prev
            hi, lo = max(o, c) + .2, min(o, c) - .2
            out.append({"t": i, "open": o, "high": hi, "low": lo, "close": c})
            prev = c
        return out

    def test_each_defined_trigger(self):
        for s in SIDES:
            closes = [100, 101, 102, 103, 104, 105, 106, 107]
            rows = self.rows(s, closes)
            lv = lambda p, role="MULTIPLE": {"price": mirror([p], s)[0], "role": role, "name": "w3 = 2.618 x w1"}
            got = M9.detect_triggers(s, rows, after_t=1, targets=[lv(104.5), lv(103.5, "RETRACEMENT")])
            a = [x for x in got if x["trigger"] == "a"]
            self.assertEqual((len(a), a[0]["t"]), (1, 5), s)
            self.assertEqual([x["trigger"] for x in got], ["a"], s)
            self.assertEqual([x["trigger"] for x in M9.detect_triggers(s, rows, after_t=1, wave4_form="triangle")],
                             ["b"], s)
            self.assertEqual(M9.detect_triggers(s, rows, after_t=1, wave4_form="zigzag"), [], s)
            gap_rows = self.rows(s, [100, 101, 102, 104, 105, 106])
            gap_rows[3] = {"t": 3, "open": mirror([103.5], s)[0], "close": mirror([104], s)[0],
                           "high": max(mirror([103.5, 104.2], s)), "low": min(mirror([103.5, 104.2], s))}
            got = M9.detect_triggers(s, gap_rows, after_t=1)
            self.assertEqual([(x["trigger"], x["t"]) for x in got], [("c", 3)], s)
            self.assertEqual(M9.detect_triggers(-s, gap_rows, after_t=1), [], s)
            leg = {"pattern": "impulse", "direction": s, "status": PENDING, "complete": True,
                   "anchors": [(t, 0.0, t) for t in (2, 3, 4, 5, 6, 7)]}
            self.assertEqual([x["trigger"] for x in M9.detect_triggers(s, rows, after_t=1, target_leg=leg)], ["d"], s)
            self.assertEqual(M9.detect_triggers(s, rows, after_t=1, target_leg=dict(leg, complete=False)), [], s)
            self.assertEqual(M9.detect_triggers(s, rows, after_t=1, target_leg=dict(leg, status=FAIL)), [], s)
            got = M9.detect_triggers(s, rows, after_t=1, minimum_target=mirror([105.5], s)[0])
            self.assertEqual([(x["trigger"], x["t"]) for x in got], [("f", 6)], s)

    def test_closed_bars_after_the_trigger_only_and_fast_move_undefined(self):
        rows = self.rows(1, [100, 106, 101, 102])
        self.assertEqual(M9.detect_triggers(1, rows, after_t=1, minimum_target=105), [])
        self.assertEqual(M9.detect_triggers(1, rows[:2], after_t=1, minimum_target=105), [])
        self.assertIn("e", M9.UNDEFINED_TRIGGERS)
        self.assertNotIn("e", M9.DETECTED_TRIGGERS)
        intrabar = M9.detect_triggers(1, self.rows(1, [100, 101, 104.9, 103]), after_t=0, minimum_target=105,
                                      break_semantics="INTRABAR")
        self.assertEqual([x["trigger"] for x in intrabar], ["f"])

    def test_detected_trigger_feeds_the_state_machine(self):
        st = M9.next_state(M9.new_state(1, 95.0), "TRIGGER", {"entry": 101.0})
        trig = M9.detect_triggers(1, self.rows(1, [100, 101, 103, 106]), after_t=1, minimum_target=105)[0]
        st = M9.next_state(st, "TIGHTEN", {"trigger": trig["trigger"], "level": 102.0})
        self.assertEqual((st["phase"], st["stop"]), (M9.PROTECT, 102.0))
        self.assertIn("MIN_TARGET", st["last_reason"])

    def test_engine_wiring_for_a_triggered_setup(self):
        import ew_engine
        rows = self.rows(1, [100, 101, 102, 103, 104, 105, 106, 107])
        primary = dict(new_count("ending", -1, [(0, 120.0, 0), (1, 110.0, 1)]), status=PENDING)
        out = {"primary": primary, "alternate": None, "levels": [], "thrust": None, "_lower_primary": []}
        setup = {"id": "S2", "side": "LONG", "state": "TRIGGERED", "triggered_t": 2, "plan": "PRIMARY"}
        got = ew_engine.tighten_triggers(setup, out, rows, Policy())
        self.assertEqual(got, [])                                    # origin 120 not reached
        rows += [{"t": 8, "open": 107.0, "high": 121.0, "low": 106.8, "close": 120.5}]
        got = ew_engine.tighten_triggers(setup, out, rows, Policy())
        self.assertEqual([(x["trigger"], x["t"], x["level"]) for x in got], [("f", 8, 120.0)])
        self.assertEqual(ew_engine.tighten_triggers(dict(setup, state="ARMED"), out, rows, Policy()), [])


# ---- M10 ------------------------------------------------------------------------------------------------------

class M10bBullBranches(unittest.TestCase):
    def test_bull_call_spread_and_bull_put_ladder(self):
        # Made-up premiums. Bull call 100 / 110 for 6 / 2: debit 4, max reward 10 - 4 = 6, breakeven 104.
        r = M10.vertical_spread("BULL_CALL", 100, 6.0, 110, 2.0)
        self.assertEqual((r["debit"], r["max_risk"], r["max_reward"], r["breakevens"]), (4.0, 4.0, 6.0, [104.0]))
        # Bull put ladder: sell 100 put for 10, buy 90 and 80 puts for 6 and 3: credit 1, max risk 10 - 1 = 9,
        # breakevens 100 - 1 = 99 and 80 - 9 = 71.
        r = M10.ladder("BULL_PUT", 100, 10.0, 90, 6.0, 80, 3.0)
        self.assertEqual((r["credit"], r["max_risk"], r["breakevens"]), (1.0, 9.0, [71.0, 99.0]))
        r = M10.ladder("BULL_PUT", 100, 8.0, 90, 6.0, 80, 3.0)          # net debit: only the far breakeven
        self.assertEqual((r["credit"], r["breakevens"]), (-1.0, [69.0]))
        self.assertIs(r["execution_eligible"], False)


# ---- integration ----------------------------------------------------------------------------------------------

def _ka():
    from ka_bars import bars
    import ew_engine
    if not hasattr(_ka, "cache"):
        _ka.cache = (bars(), ew_engine.run(bars(), {}))
    return _ka.cache


class IntcScreenshotEngine(unittest.TestCase):
    @staticmethod
    def shot(pattern, prices, hyp="PRIMARY", cid="P-x"):
        return {"count_id": cid, "hypothesis": hyp, "pattern": pattern, "anchors": list(zip((10, 20, 30, 40), prices)),
                "status": "PENDING", "rules": {}, "guidelines": {}, "invalidation": None,
                "invalidation_price": prices[0] if pattern == "zigzag" else None}

    def test_m4_to_m7_on_recorded_counts(self):
        from screenshot_bundle import engine_context
        for s in SIDES:
            zz = self.shot("zigzag", mirror([150., 130., 140., 125.], s), cid="P-zigzag")
            fl = self.shot("flat", mirror([150., 130., 149., 128.], s), hyp="ALTERNATE", cid="ALT-flat")
            out = engine_context([zz, fl])
            self.assertIn(out["primary"]["count_id"], ("P-zigzag", "ALT-flat"))
            self.assertIn("score_detail", out["primary"])                               # M4 score
            self.assertIn(out["agreement"], ("AGREE", "OPPOSE"))                         # M6
            self.assertTrue(out["levels"])                                              # M5
            self.assertTrue(all(st["execution_eligible"] is False for st in out["setups"]))   # M7
            self.assertTrue(out["approximate"] and out["provisional"])

    def test_bundle_report_carries_the_engine_section(self):
        from test_screenshot_regression import run
        tmp, _config, _out, result, _report, saved = run()
        try:
            self.assertIn("elliott_engine", saved)
            ids = {c["count_id"] for c in [result["primary_count"], *result["alternate_counts"]]}
            engine = saved["elliott_engine"]
            self.assertIn(engine["primary"]["count_id"], ids)      # M6 guide-scored ranking of the recorded counts
            self.assertEqual({engine["primary"]["count_id"], engine["alternate"]["count_id"]}, ids)
        finally:
            tmp.cleanup()


class IntdOverlayLayers(unittest.TestCase):
    def test_triangle_thrust_and_setups_layers_dashed(self):
        from ew_overlay import items
        rows, e = _ka()
        lo, hi = min(r["low"] for r in rows), max(r["high"] for r in rows)
        mid = (lo + hi) / 2
        e = dict(e, thrust={"t": rows[-5]["t"], "price": mid},
                 setups=[{"id": "S9", "side": "LONG", "state": "ARMED", "trigger_level": mid + (hi - mid) / 4,
                          "invalidation_level": mid - (mid - lo) / 4}])
        spec = {"time_axis": [(r["t"], i) for i, r in enumerate(rows)], "price_axis": [(lo - 10, 0), (hi + 10, 1)]}
        got = items(e, spec)
        thrust = [i for i in got if i["layer"] == "Triangle Thrust"]
        setups = [i for i in got if i["layer"] == "Setups"]
        self.assertEqual(len(thrust), 1)
        self.assertTrue(thrust[0]["projected"] and thrust[0]["label"].startswith("Thrust min"))
        self.assertEqual({i["style"] for i in setups}, {"Trigger", "Invalidation"})
        self.assertTrue(all(i["projected"] for i in setups))


class InteMarathiReport(unittest.TestCase):
    def engine(self, **kw):
        c = lambda pat, score, inv: {"pattern": pat, "subtype": None, "status": "PENDING", "score": score,
                                     "score_detail": {"text": "2/3 met, 1 deviation"}, "anchors": [(1, 10.0), (2, 20.0)],
                                     "invalidation": {"price": inv}, "live_limits": []}
        base = {"primary": c("zigzag", .33, 10.0), "alternate": c("flat", .2, 9.5), "agreement": "OPPOSE",
                "setups": [{"id": "S6", "side": "SHORT", "style": "MODERATE", "trigger_level": 18.5,
                            "invalidation_level": 21.0, "state": "ARMED"}],
                "clusters": [{"low": 14.1, "high": 14.4, "count": 3}], "warnings": ["wave 2 steeper than wave 1"],
                "confirmations": [{"pair": "AvC", "count": "primary", "type": "BULLISH", "rsi_period": 9,
                                   "rsi_period_source": "INPUT"}], "policy": {"cluster_tolerance": .08}}
        return {**base, **kw}

    def test_every_report_line(self):
        from advance_plans import engine_lines
        text = "\n".join(engine_lines("primary", self.engine()))
        for want in ("| Primary | zigzag | PENDING | 0.33 (2/3 met, 1 deviation)", "| 10.00 |",
                     "| Alternate | flat |", "dual plan (OCO)", "| S6 | SHORT | MODERATE | 18.50 | 21.00 | ARMED |",
                     "Fibonacci cluster: 14.10–14.40 (3", "- Flag: wave 2 steeper than wave 1",
                     "- RSI AvC (primary): BULLISH · RSI period 9 (input)"):
            self.assertIn(want, text)

    def test_no_cluster_line_names_the_owner_tolerance(self):
        from advance_plans import engine_lines
        text = "\n".join(engine_lines("primary", self.engine(clusters=[])))
        self.assertIn("cluster_tolerance 8% वर एकही cluster नाही", text)
        self.assertNotIn("सेट नाही", text)
        unset = "\n".join(engine_lines("primary", self.engine(clusters=[], policy={"cluster_tolerance": None})))
        self.assertIn("cluster_tolerance सेट नाही", unset)
        default = self.engine(confirmations=[{"pair": "3v5", "count": "primary", "type": "NONE", "rsi_period": 14,
                                              "rsi_period_source": "DEFAULT"}])
        self.assertIn("RSI period 14 (code default", "\n".join(engine_lines("primary", default)))


class Q3RsiPeriod(unittest.TestCase):
    def test_mapping_and_source(self):
        self.assertEqual(Policy.from_data({"rsi_period": 9}).rsi_period, 9)
        self.assertEqual(Policy.from_data({"ew_policy": {"rsi_period": 21}}).rsi_period, 21)
        self.assertEqual(Policy.from_data({"rsi_period": 9, "ew_policy": {"rsi_period": 21}}).rsi_period, 21)
        self.assertEqual(Policy.rsi_period_source({"rsi_period": 9}), "INPUT")
        self.assertEqual(Policy.rsi_period_source({"ew_policy": {"rsi_period": 21}}), "INPUT")
        self.assertEqual(Policy.rsi_period_source({}), "DEFAULT")

    def test_engine_uses_and_reports_the_input_period(self):
        import ew_confirm
        import ew_engine
        from ka_bars import bars
        seen = []
        real = ew_confirm.rsi

        def spy(b, period):
            seen.append(period)
            return real(b, period)
        ew_confirm.rsi = spy
        try:
            out = ew_engine.run(bars(), {"rsi_period": 9})
        finally:
            ew_confirm.rsi = real
        self.assertIn(9, seen)
        tags = [t for t in out["confirmations"] if "rsi_period" in t]
        self.assertTrue(tags)
        self.assertTrue(all((t["rsi_period"], t["rsi_period_source"]) == (9, "INPUT") for t in tags))
        _, plain = _ka()
        self.assertTrue(all(t["rsi_period_source"] == "DEFAULT" for t in plain["confirmations"] if "rsi_period" in t))


# ---- order 2 item 8, order 3 item 6 -----------------------------------------------------------------------------

class Order2Item8ClusterSources(unittest.TestCase):
    """>= 3 levels from >= 2 source swings (notes_FibDecks C2); a source swing is a level's measured base swing."""
    lv = staticmethod(lambda p, anchors: {"price": p, "anchors": anchors, "name": f"L{p}"})
    COUNT = {"anchors": [(0, 100.0), (1, 200.0)]}                   # reference range 100 -> band 8 at 8%

    def test_three_measurements_of_one_source_swing_are_not_a_cluster(self):
        from ew_engine import price_clusters, source_swing
        pol = Policy(cluster_tolerance=.08)
        x = (("P0", 120.0), ("P1", 180.0))                            # one swing, measured three ways
        one = [self.lv(150.0, x), self.lv(151.0, x + (("P2", 160.0),)), self.lv(152.0, x + (("P4", 170.0),))]
        self.assertEqual(len({source_swing(l) for l in one}), 1)
        self.assertEqual(price_clusters(one, self.COUNT, pol), [])
        two = one[:2] + [self.lv(152.0, (("P2", 160.0), ("P3", 190.0)))]
        got = price_clusters(two, self.COUNT, pol)
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["count"], 3)
        self.assertEqual(price_clusters(two[:1] + two[2:], self.COUNT, pol), [])    # two levels only

    def test_labels_do_not_make_a_new_source(self):
        from ew_engine import source_swing
        self.assertEqual(source_swing(self.lv(1.0, (("P0", 120.0), ("P1", 180.0)))),
                         source_swing(self.lv(2.0, (("A0", 120.0), ("A1", 180.0), ("B", 150.0)))))


class Order3Item6Calibration(unittest.TestCase):
    """backtest/ew_cluster_calibration.py: synthetic checks of its pieces; the book cases are private."""

    @classmethod
    def setUpClass(cls):
        import ew_cluster_calibration as cc
        cls.cc = cc

    def test_book_minimum_on_made_up_levels(self):
        width, trio, span = self.cc.book_minimum([0.0, 100.0], [(50.0, "a"), (51.0, "a"), (53.0, "b"), (70.0, "b")])
        self.assertEqual(span, 100.0)
        self.assertAlmostEqual(width, .03)
        self.assertEqual(sorted(p for p, _ in trio), [50.0, 51.0, 53.0])
        width, trio, _ = self.cc.book_minimum([0.0, 100.0], [(50.0, "a"), (50.5, "a"), (51.0, "a"), (60.0, "b")])
        self.assertAlmostEqual(width, .095)                           # a trio needs two sources: 50.5 .. 60

    def test_outcome_classes(self):
        bar = lambda lo, hi, c: {"low": lo, "high": hi, "close": c}
        held = [bar(103, 106, 105), bar(99.5, 103, 102), bar(101, 105, 104.5)]     # band 100-102: touch, back out
        false = [bar(103, 106, 105), bar(98, 103, 99)]
        self.assertEqual(self.cc.outcome(held, 0, 100.0, 102.0, 1), "HELD")
        self.assertEqual(self.cc.outcome(false, 0, 100.0, 102.0, 1), "FALSE")
        self.assertEqual(self.cc.outcome([bar(103, 106, 105)], 0, 100.0, 102.0, 1), "UNTESTED")
        self.assertEqual(self.cc.outcome([bar(101, 104, 103)], 0, 100.0, 102.0, 1), "TOUCHED_OPEN")
        mirrored = [bar(94, 97, 95), bar(97, 100.5, 98), bar(95, 99, 95.5)]
        self.assertEqual(self.cc.outcome(mirrored, 0, 98.0, 100.0, -1), "HELD")

    def test_clusters_at_uses_the_engine_rule(self):
        count = {"anchors": [(0, 100.0), (1, 200.0)]}
        lv = lambda p, src: {"price": p, "anchors": src, "name": f"L{p}"}
        levels = [lv(150.0, (("A0", 110.0), ("A1", 190.0))), lv(152.0, (("B0", 120.0), ("B1", 180.0))),
                  lv(154.0, (("A0", 110.0), ("A1", 190.0), ("C", 140.0)))]
        self.assertEqual(len(self.cc.clusters_at(levels, count, .05)), 1)     # band 5 holds 150 .. 154
        self.assertEqual(self.cc.clusters_at(levels, count, .03), [])        # band 3 holds two levels only

    @unittest.skipUnless(os.environ.get("AMW_TRADE_DATA") or os.environ.get("AMW_GOLDEN_DIR"),
                         "private book cluster cases (AMW_TRADE_DATA)")
    def test_book_cases_fit_the_owner_tolerance(self):
        book, two_level = self.cc.book_cases()
        self.assertTrue(book)
        mins = [self.cc.book_minimum(anchors, levels)[0] for _, anchors, levels, _, _ in book]
        owner = Policy().cluster_tolerance
        self.assertEqual(owner, .08)
        self.assertTrue(all(m <= owner for m in mins))                # the owner's 8% captures every book case
        self.assertEqual(sum(m <= .03 for m in mins), 1)               # OPEN_QUESTIONS Q14: 3% and 5% capture one
        self.assertEqual(sum(m <= .05 for m in mins), 1)
        self.assertTrue(two_level)


if __name__ == "__main__":
    unittest.main()
