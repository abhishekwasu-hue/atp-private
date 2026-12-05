"""M7-M10 tests: setups S1-S14 (bull + mirrored bear), confirmation tags, stop state machine, options maths and the
book answer keys K9-K13, K15, K19. The key values are private (trade-data fixtures/amw_keys, read through
AMW_TRADE_DATA); CI runs the same formulas on made-up numbers."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from market import Bar
from ew_types import Policy, new_count, INSUFFICIENT
import ew_setups as M7
import ew_confirm as M8
import ew_manage as M9
import ew_options as M10

sys.path.insert(0, str(Path(__file__).resolve().parent))
from private_keys import REASON, load  # noqa: E402

KEY = {k: load(k) for k in ("K9", "K10", "K11", "K12", "K13", "K15", "K19")}

MIRROR = 300.0


def make(points):
    """Closed bars through the points (one midpoint bar between consecutive points). Point k sits at bar 2k."""
    closes = []
    for k, p in enumerate(points):
        if k:
            closes.append((points[k - 1] + p) / 2)
        closes.append(float(p))
    bars, prev = [], closes[0]
    for i, c in enumerate(closes):
        bars.append(Bar((i + 1) * 60, prev, max(prev, c), min(prev, c), c))
        prev = c
    return bars


def t_of(k):
    return (2 * k + 1) * 60


def count(pattern, d, points, idxs):
    return new_count(pattern, d, [(t_of(k), points[k], t_of(k)) for k in idxs])


class Case:
    """A scenario written in the LONG orientation; bear=True mirrors every price (p -> 300 - p) and direction."""

    def __init__(self, points, bear=False):
        self.bear = bear
        self.points = [MIRROR - p for p in points] if bear else list(points)
        self.bars = make(self.points)

    def c(self, pattern, d, idxs):
        return count(pattern, -d if self.bear else d, self.points, idxs)

    def p(self, price):
        return None if price is None else (MIRROR - price if self.bear else price)

    @property
    def side(self):
        return "SHORT" if self.bear else "LONG"


def by_id(rows, sid):
    hits = [r for r in rows if r["id"] == sid]
    return hits[0] if hits else None


AGG = Policy(entry_style="AGGRESSIVE")
CONS = Policy()


class SetupsS1toS14(unittest.TestCase):
    def check(self, row, case, trigger, inval, state, targets=None):
        self.assertIsNotNone(row)
        self.assertEqual(row["side"], case.side)
        if trigger is None:
            self.assertIsNone(row["trigger_level"])
        else:
            self.assertAlmostEqual(row["trigger_level"], case.p(trigger), places=6)
        self.assertAlmostEqual(row["invalidation_level"], case.p(inval), places=6)
        self.assertEqual(row["state"], state)
        self.assertIs(row["execution_eligible"], False)
        if targets is not None:
            for want, got in zip(targets, row["targets"]):
                self.assertAlmostEqual(got, case.p(want), places=6)

    def test_s1_after_five_waves(self):
        for bear in (False, True):
            k = Case([150, 130, 140, 110, 120, 112, 116, 104, 108, 100, 104, 109], bear)
            main, lower = k.c("impulse", -1, [0, 1, 2, 3, 4, 9]), k.c("impulse", -1, [4, 5, 6, 7, 8, 9])
            rows = M7.setups(main, CONS, bars=k.bars, lower_count=lower,
                             targets=[{"price": k.p(120)}, {"price": k.p(90)}])
            self.check(by_id(rows, "S1"), k, 108, 100, "TRIGGERED", [120])
            self.assertEqual(len(by_id(rows, "S1")["targets"]), 1)     # 90 lies against the trade
            no_lower = by_id(M7.setups(main, CONS, bars=k.bars), "S1")
            self.assertEqual(no_lower["state"], INSUFFICIENT)

    def test_s2_s3_ending_diagonal(self):
        for bear in (False, True):
            k = Case([150, 120, 140, 118, 132, 115, 125, 136], bear)
            diag = k.c("ending_diagonal", -1, [0, 1, 2, 3, 4, 5])
            rows = M7.setups(diag, Policy(entry_style="MODERATE"), bars=k.bars)
            self.check(by_id(rows, "S2"), k, 132, 115, "TRIGGERED", [150])
            self.check(by_id(rows, "S3"), k, 124, 115, "TRIGGERED", [150])   # 2-4 line at the trigger bar
            self.assertEqual(by_id(rows, "S3")["style"], "MODERATE")
            self.assertIsNone(by_id(M7.setups(diag, CONS, bars=k.bars), "S3"))   # style filter

    def test_s4_diagonal_wave5_forming(self):
        for bear in (False, True):
            k = Case([150, 120, 140, 118, 132, 125], bear)
            diag = k.c("ending_diagonal", -1, [0, 1, 2, 3, 4])
            rows = M7.setups(diag, AGG, bars=k.bars)
            self.check(by_id(rows, "S4"), k, None, 110, "ARMED", [150])   # 132 - 22
            self.assertEqual(M7.setups(diag, CONS, bars=k.bars), [])

    def test_s5_zigzag_iv_beyond_a(self):
        for bear in (False, True):
            k = Case([150, 120, 135, 118, 125, 112, 116, 100, 110, 118], bear)
            zz, lower = k.c("zigzag", -1, [0, 1, 2, 7]), k.c("impulse", -1, [2, 3, 4, 5, 6, 7])
            rows = M7.setups(zz, CONS, bars=k.bars, lower_count=lower)
            self.check(by_id(rows, "S5"), k, 116, 100, "TRIGGERED")
            self.check(by_id(rows, "S6"), k, 135, 100, "ARMED")

    def test_s5_not_emitted_when_iv_before_a_end(self):
        """Zigzag vs flat discriminator: (iv) of C inside A's end -> no S5."""
        for bear in (False, True):
            k = Case([150, 120, 135, 118, 128, 112, 122, 100], bear)
            zz, lower = k.c("zigzag", -1, [0, 1, 2, 7]), k.c("impulse", -1, [2, 3, 4, 5, 6, 7])
            rows = M7.setups(zz, CONS, bars=k.bars, lower_count=lower)
            self.assertIsNone(by_id(rows, "S5"))
            self.assertIsNotNone(by_id(rows, "S6"))

    def test_s6_and_closed_vs_intrabar(self):
        for bear in (False, True):
            k = Case([150, 120, 135, 100, 120], bear)
            zz = k.c("zigzag", -1, [0, 1, 2, 3])
            last = k.bars[-1]
            # a bar that trades beyond B (136) but closes back below it (133)
            hi, cl = k.p(136), k.p(133)
            spike = Bar(last.t + 60, last.close, max(hi, last.close), min(hi, last.close), cl)
            bars = k.bars + [spike]
            closed = by_id(M7.setups(zz, CONS, bars=bars), "S6")
            intra = by_id(M7.setups(zz, Policy(break_semantics="INTRABAR"), bars=bars), "S6")
            self.check(closed, k, 135, 100, "ARMED")
            self.check(intra, k, 135, 100, "TRIGGERED")
            buffered = by_id(M7.setups(zz, Policy(trigger_buffer=.5), bars=bars), "S6")
            self.assertAlmostEqual(buffered["trigger_level"], k.p(135.5))

    def test_s7_five_waves_through_b(self):
        for bear in (False, True):
            k = Case([150, 120, 135, 100, 110, 105, 140, 130, 145, 138], bear)
            zz = k.c("zigzag", -1, [0, 1, 2, 3])
            up = k.c("impulse", 1, [3, 4, 5, 6, 7, 8])
            rows = M7.setups(zz, CONS, bars=k.bars, lower_count=[up])
            self.check(by_id(rows, "S7"), k, None, 100, "ARMED")
            self.check(by_id(rows, "S6"), k, 135, 100, "TRIGGERED")

    def test_s8_flat(self):
        for bear in (False, True):
            k = Case([150, 130, 149, 136, 142, 124, 128, 120, 125, 130], bear)
            flat, lower = k.c("flat", -1, [0, 1, 2, 7]), k.c("impulse", -1, [2, 3, 4, 5, 6, 7])
            rows = M7.setups(flat, CONS, bars=k.bars, lower_count=lower)
            self.check(by_id(rows, "S8"), k, 128, 120, "TRIGGERED")
            self.assertIsNone(by_id(rows, "S6"))                       # B-extreme trigger is a zigzag setup

    def test_s9_s11_triangle(self):
        for bear in (False, True):
            k = Case([150, 130, 145, 134, 142, 137, 140, 144], bear)
            tri = k.c("triangle_contracting", -1, [0, 1, 2, 3, 4, 5])
            rows = M7.setups(tri, Policy(entry_style="MODERATE"), bars=k.bars)
            self.check(by_id(rows, "S9"), k, 142, 137, "TRIGGERED")
            self.check(by_id(rows, "S11"), k, 139, 137, "TRIGGERED")    # B-D line at the trigger bar

    def test_s10_triangle_e_forming(self):
        for bear in (False, True):
            k = Case([150, 130, 145, 134, 142, 138], bear)
            tri = k.c("triangle", -1, [0, 1, 2, 3, 4])
            self.check(by_id(M7.setups(tri, AGG, bars=k.bars), "S10"), k, None, 130, "ARMED")
            k2 = Case([150, 130, 145, 134, 142, 128], bear)          # beyond A: triangle invalid
            self.assertEqual(by_id(M7.setups(k2.c("triangle", -1, [0, 1, 2, 3, 4]), AGG, bars=k2.bars),
                                   "S10")["state"], "INVALIDATED")

    def test_s12_third_of_third(self):
        for bear in (False, True):
            k = Case([100, 120, 110, 115, 112, 116], bear)
            imp, lower = k.c("impulse", 1, [0, 1, 2]), k.c("impulse", 1, [2, 3, 4])
            self.check(by_id(M7.setups(imp, AGG, bars=k.bars, lower_count=lower), "S12"), k, 116, 110, "TRIGGERED")
            self.assertEqual(by_id(M7.setups(imp, AGG, bars=k.bars), "S12")["state"], INSUFFICIENT)

    def test_s13_correction_channel_break(self):
        for bear in (False, True):
            k = Case([150, 120, 135, 100, 115, 125], bear)
            zz, up = k.c("zigzag", -1, [0, 1, 2, 3]), k.c("impulse", 1, [3, 5])
            rows = M7.setups(zz, CONS, bars=k.bars, lower_count=up)
            self.check(by_id(rows, "S13"), k, 116.25, 100, "TRIGGERED")
            self.assertEqual(by_id(M7.setups(zz, CONS, bars=k.bars), "S13")["state"], INSUFFICIENT)

    def test_s14_cluster_early_entry(self):
        for bear in (False, True):
            k = Case([150, 120, 135, 100, 103], bear)
            zz = k.c("zigzag", -1, [0, 1, 2, 3])
            pol = Policy(entry_style="AGGRESSIVE", cluster_tolerance=1.0, trigger_buffer=.05)
            clusters = [{"price": k.p(100.5), "members": ["a", "b", "c"]}]
            row = by_id(M7.setups(zz, pol, bars=k.bars, clusters=clusters), "S14")
            self.check(row, k, 100.5, 99.95, "TRIGGERED")
            two = [{"price": k.p(100.5), "members": ["a", "b"]}]
            self.assertIsNone(by_id(M7.setups(zz, pol, bars=k.bars, clusters=two), "S14"))
            unset = by_id(M7.setups(zz, Policy(entry_style="AGGRESSIVE", cluster_tolerance=None), bars=k.bars,
                                    clusters=clusters), "S14")                # explicitly unset (default is 0.08)
            self.assertEqual(unset["state"], INSUFFICIENT)

    def test_dual_plan_oco(self):
        for bear in (False, True):
            k = Case([150, 130, 145, 134, 142, 137, 140], bear)
            tri = k.c("triangle", -1, [0, 1, 2, 3, 4, 5])               # implies LONG (thrust)
            alt = k.c("zigzag", 1, [1, 2, 3, 4])                        # implies SHORT
            rows = M7.setups(tri, CONS, bars=k.bars, alternate=alt)
            self.assertEqual({r["side"] for r in rows}, {"LONG", "SHORT"})
            self.assertTrue(all(r["oco"] == "OCO" for r in rows))
            s9, s6 = by_id(rows, "S9"), by_id(rows, "S6")
            self.assertEqual((s9["plan"], s6["plan"]), ("PRIMARY", "ALTERNATE"))
            self.assertAlmostEqual(s9["invalidation_level"], k.p(137))
            self.assertAlmostEqual(s6["invalidation_level"], k.p(142))
            same = M7.setups(tri, CONS, bars=k.bars, alternate=k.c("triangle", -1, [0, 1, 2, 3, 4, 5]))
            self.assertTrue(all(r["oco"] is None for r in same))

    def test_fail_count_and_no_execution(self):
        k = Case([150, 120, 135, 100])
        zz = k.c("zigzag", -1, [0, 1, 2, 3])
        zz["status"] = "FAIL"
        self.assertEqual(M7.setups(zz, AGG, bars=k.bars), [])
        zz["status"] = "PASS"
        rows = M7.setups(zz, AGG, bars=k.bars)
        self.assertTrue(rows and all(r["execution_eligible"] is False for r in rows))

    @unittest.skipUnless(KEY["K19"], REASON)
    def test_k19_diagonal_invalidation(self):
        k = KEY["K19"]
        d = new_count("ending_diagonal", k["inputs"]["direction"], [(i, p, i) for i, p in k["inputs"]["anchors"]])
        row = by_id(M7.setups(d, AGG), "S4")
        self.assertAlmostEqual(row["invalidation_level"], k["expected"]["invalidation"], places=4)
        self.assertEqual(row["side"], k["expected"]["side"])

    def test_diagonal_invalidation_where_wave5_equals_wave3(self):
        """Made-up numbers: P4 116 + len(w3) 15 = 131."""
        d = new_count("ending_diagonal", 1, [(60, 100, 60), (120, 120, 120), (180, 110, 180), (240, 125, 240), (300, 116, 300)])
        row = by_id(M7.setups(d, AGG), "S4")
        self.assertAlmostEqual(row["invalidation_level"], 131.0, places=9)
        self.assertEqual(row["side"], "SHORT")


class Confirm(unittest.TestCase):
    def test_rsi_wilder(self):
        bars = [Bar(i * 60, i, i, i, i) for i in range(1, 17)]
        values = M8.rsi(bars, 14)
        self.assertIsNone(values[13])
        self.assertEqual(values[14], 100)

    def test_rsi_divergence(self):
        values = [None, 70.0, 50.0, 60.0]
        bear = M8.rsi_divergence([((1, 10.0, "HIGH"), (3, 11.0, "HIGH"))], values)[0]
        self.assertEqual(bear["type"], "BEARISH")
        bull = M8.rsi_divergence([((1, 10.0, "LOW"), (2, 9.0, "LOW"))], [None, 30.0, 35.0])[0]
        self.assertEqual(bull["type"], "BULLISH")
        self.assertEqual(M8.rsi_divergence([((0, 1.0, "LOW"), (2, .5, "LOW"))], values)[0]["type"], INSUFFICIENT)

    def test_wave_pair_divergence(self):
        pts = [100, 120, 110, 140, 130, 145]
        bars = make(pts)
        imp = count("impulse", 1, pts, [0, 1, 2, 3, 4, 5])
        values = [50.0] * len(bars)
        values[6], values[10] = 80.0, 70.0
        out = M8.wave_pair_divergence(imp, values, bars)
        self.assertEqual((out["pair"], out["type"]), ("3v5", "BEARISH"))

    def test_macd_gated(self):
        bars = make([100 + i for i in range(40)])
        res = M8.macd(bars)
        self.assertIsNone(res["line"][0])
        self.assertIsNotNone(res["hist"][-1])
        self.assertEqual(M8.macd_divergence([], res, Policy())["status"], "DISABLED")
        self.assertEqual(M8.macd_divergence([], res, Policy(enable_macd=True))["status"], "OK")

    def test_candles(self):
        on = Policy(enable_candles=True)
        prev, cur = Bar(60, 10, 10.5, 8.5, 9), Bar(120, 8.8, 10.6, 8.7, 10.2)
        self.assertEqual(M8.bullish_engulfing(prev, cur, on), "PRESENT")
        self.assertEqual(M8.bullish_engulfing(prev, cur, Policy()), "DISABLED")
        up, dc = Bar(60, 10, 12.2, 9.9, 12), Bar(120, 12.5, 12.6, 10.6, 10.8)
        self.assertEqual(M8.dark_cloud_cover(up, dc, on), INSUFFICIENT)          # depth None
        self.assertEqual(M8.dark_cloud_cover(up, dc, Policy(enable_candles=True, dark_cloud_depth=.5)), "PRESENT")
        self.assertEqual(M8.dark_cloud_cover(up, dc, Policy(enable_candles=True, dark_cloud_depth=.7)), "ABSENT")

    @unittest.skipUnless(KEY["K13"], REASON)
    def test_k13_close_location(self):
        k = KEY["K13"]
        i = k["inputs"]
        res = M8.close_location(Bar(i["t"], i["open"], i["high"], i["low"], i["close"]), Policy(enable_candles=True))
        self.assertAlmostEqual(res["loc"], k["expected"]["loc"], places=2)
        self.assertEqual(res["tag"], k["expected"]["tag"])

    def test_close_location_formula(self):
        """Made-up bar: (C - L) / (H - L) = 7 / 10 = .70 > .5."""
        res = M8.close_location(Bar(60, 104, 110, 100, 107), Policy(enable_candles=True))
        self.assertAlmostEqual(res["loc"], .70, places=9)
        self.assertEqual(res["tag"], "BEARS_NOT_IN_CONTROL")

    def test_conflict(self):
        self.assertEqual(M8.conflict("LONG", ["BEARISH"])["tag"], "CONFLICT")
        self.assertEqual(M8.conflict(-1, ["BEARISH", "DARK_CLOUD_COVER"])["tag"], "AGREE")
        self.assertEqual(M8.conflict(1, ["BEARS_NOT_IN_CONTROL"])["tag"], "NONE")


class Manage(unittest.TestCase):
    def test_transitions_long(self):
        s = M9.new_state("LONG", 100)
        self.assertEqual((s["phase"], s["stop"]), ("ARMED", 100))
        s = M9.next_state(s, "TRIGGER", {"entry": 110})
        self.assertEqual((s["phase"], s["stop"]), ("OPEN", 100))
        s = M9.next_state(s, "SWING", {"swing": 105})
        self.assertEqual((s["phase"], s["stop"]), ("LESSEN", 105))
        s2 = M9.next_state(s, "SWING", {"swing": 103})                  # looser: ignored
        self.assertEqual((s2["phase"], s2["stop"]), ("LESSEN", 105))
        s = M9.next_state(s, "BREAKEVEN")
        self.assertEqual((s["phase"], s["stop"]), ("FREE", 110))
        s = M9.next_state(s, "TIGHTEN", {"trigger": "f", "level": 120})
        self.assertEqual((s["phase"], s["stop"]), ("PROTECT", 120))
        s = M9.next_state(s, "TRAIL", {"level": 122})
        self.assertEqual(s["stop"], 122)
        self.assertTrue(M9.stop_breached(s, Bar(60, 123, 124, 121, 121.5)))
        self.assertFalse(M9.stop_breached(s, Bar(60, 123, 124, 121, 122.5)))
        self.assertTrue(M9.stop_breached(s, Bar(60, 123, 124, 121, 122.5), "INTRABAR"))
        s = M9.next_state(s, "STOP_BREACHED")
        self.assertEqual(s["phase"], "EXIT")
        with self.assertRaises(ValueError):
            M9.next_state(s, "TRAIL", {"level": 130})

    def test_transitions_short_and_invalid(self):
        s = M9.next_state(M9.new_state(-1, 200), "TRIGGER", {"entry": 190})
        s = M9.next_state(s, "TIGHTEN", {"trigger": "TRIANGLE_IN_W4", "level": 185})
        self.assertEqual((s["phase"], s["stop"]), ("PROTECT", 185))
        self.assertEqual(M9.next_state(M9.new_state(1, 100), "INVALIDATED")["phase"], "EXIT")
        with self.assertRaises(ValueError):
            M9.next_state(M9.new_state(1, 100), "SWING", {"swing": 101})
        with self.assertRaises(ValueError):
            M9.next_state(s, "TIGHTEN", {"trigger": "z", "level": 180})
        self.assertIs(s["execution_eligible"], False)

    @unittest.skipUnless(KEY["K9"], REASON)
    def test_k9_reward_risk_documentation(self):
        i, x = KEY["K9"]["inputs"], KEY["K9"]["expected"]
        r = M9.reward_risk(i["entry"], i["stop"], i["target"])
        self.assertAlmostEqual(r["risk"], x["risk"], places=4)
        self.assertAlmostEqual(r["reward"], x["reward"], places=4)
        self.assertAlmostEqual(r["ratio"], x["ratio"], places=2)
        self.assertIs(r["filter"], False)

    @unittest.skipUnless(KEY["K15"], REASON)
    def test_k15_win_rate(self):
        for (p, rr), net in zip(KEY["K15"]["inputs"]["cases"], KEY["K15"]["expected"]["net"]):
            self.assertAlmostEqual(M9.win_rate_net(p, rr), net)

    def test_reward_risk_and_win_rate_formulas(self):
        """Made-up numbers: entry 100, stop 104, target 90 -> risk 4, reward 10, ratio 2.5 (documentation, never a
        filter); 10 trades at 60% and 2:1 -> 6 x 2 - 4 = +8."""
        r = M9.reward_risk(100, 104, 90)
        self.assertEqual((r["risk"], r["reward"], r["ratio"], r["filter"]), (4, 10, 2.5, False))
        self.assertAlmostEqual(M9.win_rate_net(.6, 2), 8)


class Options(unittest.TestCase):
    @unittest.skipUnless(KEY["K10"], REASON)
    def test_k10_bear_put_spread(self):
        i, x = KEY["K10"]["inputs"], KEY["K10"]["expected"]
        r = M10.vertical_spread("BEAR_PUT", i["long_strike"], i["long_premium"], i["short_strike"], i["short_premium"])
        self.assertAlmostEqual(r["debit"], x["debit"], places=4)
        self.assertAlmostEqual(r["max_reward"], x["max_reward"], places=4)
        self.assertAlmostEqual(r["breakevens"][0], x["breakeven"], places=4)
        self.assertIs(r["execution_eligible"], False)

    @unittest.skipUnless(KEY["K11"], REASON)
    def test_k11_ladder(self):
        legs, x = KEY["K11"]["inputs"]["legs"], KEY["K11"]["expected"]
        r = M10.ladder("BEAR_CALL", *[v for leg in legs for v in leg])
        self.assertAlmostEqual(r["credit"], x["credit"], places=2)
        self.assertAlmostEqual(r["max_risk"], x["max_risk"], places=2)
        self.assertAlmostEqual(r["breakevens"][0], x["breakevens"][0], places=2)
        self.assertAlmostEqual(r["breakevens"][1], x["breakevens"][1], places=2)

    @unittest.skipUnless(KEY["K12"], REASON)
    def test_k12_straddle(self):
        i, x = KEY["K12"]["inputs"], KEY["K12"]["expected"]
        r = M10.straddle(*i["call"], *i["put"])
        self.assertEqual(r["debit"], x["debit"])
        self.assertEqual(r["breakevens"], x["breakevens"])

    def test_option_structure_formulas(self):
        """Made-up premiums. Bear put 100 / 90 for 5 / 2: debit 3, max reward 10 - 3 = 7, breakeven 97. Bear call ladder
        100 / 110 / 120 for 10 / 6 / 3: credit 1, max risk 10 - 1 = 9, breakevens 101 / 129. Straddle 500 for 20 + 22:
        debit 42, breakevens 458 / 542."""
        r = M10.vertical_spread("BEAR_PUT", 100, 5, 90, 2)
        self.assertEqual((r["debit"], r["max_reward"], r["breakevens"], r["execution_eligible"]), (3, 7, [97], False))
        r = M10.ladder("BEAR_CALL", 100, 10, 110, 6, 120, 3)
        self.assertEqual((r["credit"], r["max_risk"], r["breakevens"]), (1, 9, [101, 129]))
        r = M10.straddle(500, 20, 500, 22)
        self.assertEqual((r["debit"], r["breakevens"]), (42, [458, 542]))

    def test_selector_and_no_invented_premiums(self):
        self.assertEqual(M10.select_structure("SHORT_MOVE_TO_TARGET", "SHORT")["structure"], "BEAR_PUT_SPREAD")
        self.assertEqual(M10.select_structure("TREND_BIAS_WAVE4_RISK", "LONG")["structure"], "BEAR_CALL_LADDER")
        self.assertEqual(M10.select_structure("BIG_MOVE_EITHER_WAY", cheaper=True)["structure"], "LONG_STRANGLE")
        self.assertEqual(M10.straddle(500, None, 500, 22)["status"], INSUFFICIENT)
        r = M10.evaluate(M10.straddle(500, 20, 500, 22), (440, 560), 20, Policy())           # breakevens 458 / 542
        self.assertEqual((r["breakevens_inside_targets"], r["expiry_bars"]), ("PASS", None))
        r = M10.evaluate(M10.straddle(500, 20, 500, 22), (470, 560), 20, Policy(expiry_buffer_bars=5))
        self.assertEqual((r["breakevens_inside_targets"], r["expiry_bars"]), ("FAIL", 25))


if __name__ == "__main__":
    unittest.main()
