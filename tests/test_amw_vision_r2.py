"""Order 15 (AMW vision round 2): schema, inputs, gap flags, calc verification, track grading, panel / message order."""
import unittest
from datetime import UTC, datetime, timedelta
from typing import ClassVar

from atp_private.amw_vision import draw, frames, inputs, output, telegram, track, verify
from tests.test_amw_vision import answer, plan

SELL, BUY = "SELL", "BUY"


def leg(action, typ, strike, price):
    return {"action": action, "type": typ, "strike": strike, "price": price}


class Verify(unittest.TestCase):
    def test_bull_put_spread(self):
        c = verify.compute([leg(SELL, "PE", 100, 3.0), leg(BUY, "PE", 95, 1.0)])
        self.assertEqual((c["net"], c["max_profit"], c["max_loss"], c["breakeven"]), (2.0, 2.0, 3.0, [98.0]))

    def test_short_call_is_unlimited_loss(self):
        c = verify.compute([leg(SELL, "CE", 100, 3.0)])
        self.assertEqual(c["max_loss"], verify.UNLIMITED)
        self.assertEqual(c["breakeven"], [103.0])

    def test_iron_condor_two_breakevens(self):
        c = verify.compute([leg(SELL, "PE", 95, 2), leg(BUY, "PE", 90, 1), leg(SELL, "CE", 105, 2), leg(BUY, "CE", 110, 1)])
        self.assertEqual((c["net"], c["max_loss"], c["breakeven"]), (2.0, 3.0, [93.0, 107.0]))

    def test_matching_answer_has_no_mismatch_in_points_or_rupees(self):
        self.assertEqual(verify.mismatches(plan()["option"], lot_size=75), [])
        o = dict(plan()["option"], net_per_lot=150.0, net_total=150.0, max_profit=150.0, max_loss=225.0)
        self.assertEqual(verify.mismatches(o, lot_size=75), [])

    def test_wrong_numbers_are_listed_and_not_changed(self):
        o = dict(plan()["option"], max_loss=4.0, breakeven="97")
        lines = verify.mismatches(o, lot_size=75)
        self.assertTrue(any("max_loss" in x for x in lines) and any("breakeven" in x for x in lines), lines)
        self.assertEqual(o["max_loss"], 4.0)


class Track(unittest.TestCase):
    item: ClassVar[dict] = {"invalidation": 98.0, "projections": [{"price": 104}], "option": {}}

    def bars(self, *hl):
        return [{"high": h, "low": lo} for h, lo in hl]

    def test_projection_first_is_win(self):
        self.assertEqual(track.grade(self.item, self.bars((101, 99), (104.5, 100)), expired=False), ("WIN", 1))

    def test_invalidation_first_is_loss_and_same_bar_is_loss(self):
        self.assertEqual(track.grade(self.item, self.bars((101, 97.5)), expired=False)[0], "LOSS")
        self.assertEqual(track.grade(self.item, self.bars((105, 97)), expired=False)[0], "LOSS")

    def test_neither_is_open_then_expired(self):
        b = self.bars((101, 99))
        self.assertEqual(track.grade(self.item, b, expired=False)[0], "OPEN")
        self.assertEqual(track.grade(self.item, b, expired=True)[0], "EXPIRED")

    def test_bearish_plan(self):
        it = {"invalidation": 110.0, "projections": [100.0]}
        self.assertEqual(track.grade(it, self.bars((105, 99.5)), expired=False)[0], "WIN")

    def test_option_pnl_closes_at_the_far_side(self):
        legs = [leg(SELL, "PE", 100, 3.0), leg(BUY, "PE", 95, 1.0)]
        q = {(100.0, "PE"): {"bid": 0.9, "ask": 1.0, "ltp": 0.95}, (95.0, "PE"): {"bid": 0.2, "ask": 0.3}}
        self.assertEqual(track.option_pnl(legs, q, lots=2, lot_size=75), round(((3 - 1.0) + (0.2 - 1.0)) * 150, 2))

    def test_items_and_ready(self):
        a = answer()
        items = track.items_from(a)
        self.assertEqual(len(items), 1)
        self.assertFalse(items[0]["ready"])
        later = answer(decision={"action": "TRADE_NOW", "plan_ref": "A", "confidence_pct": 70, "wrong_if": "x",
                                 "ready_condition": None})
        self.assertTrue(track.became_ready(items[0], later))
        self.assertEqual(track.items_from(answer(decision={"action": "NO_TRADE", "plan_ref": None,
                                                           "confidence_pct": 50, "wrong_if": None,
                                                           "ready_condition": None})), [])


class Inputs(unittest.TestCase):
    def test_unreadable_settings_are_not_given(self):
        t = inputs.settings_text({"lots": 2, "risk_reward": None})
        self.assertIn("lots: 2", t)
        self.assertIn("risk_reward: not given", t)
        self.assertIn("stop_loss_rule: not given", t)

    def test_chain_rows_around_price(self):
        rows = [{"strike": k, "call": {"bid": 1.0, "ask": 1.1, "ltp": 1.05, "iv": 12.0, "delta": 0.5, "oi": 10},
                 "put": {"bid": 2.0, "ask": 2.2}} for k in range(50, 151, 5)]
        t = inputs.chain_text("X", {"underlying_ltp": 100, "lot_size": 75, "sessions_to_expiry": 3, "rows": rows},
                              around=2)
        self.assertEqual(len([x for x in t.splitlines() if x[:1].isdigit()]), 5)
        self.assertIn("lot size 75", t)
        self.assertIn("Option chain X: not given", inputs.chain_text("X", None))

    def test_horizon_and_track_counts(self):
        self.assertEqual(inputs.horizon_text((150, "5m")), "Trade horizon: 150 bars of 5m")
        items = [{"outcome": o, "action": "TRADE_NOW"} for o in ("WIN", "LOSS", "WIN", "EXPIRED", "OPEN")]
        self.assertEqual(inputs.counts_line(items), "2 / 1 / 1")
        self.assertTrue(inputs.track_text(items).startswith("Track record (last 5"))


class Schema(unittest.TestCase):
    def test_v14_answer_passes(self):
        self.assertEqual(output.check(answer()), [])

    def test_missing_decision_and_plans_fail(self):
        a = answer()
        del a["decision"]
        a["q"]["plans"] = [plan(option={"structure": "x"})]
        errs = output.check(a)
        self.assertTrue(any(e.startswith("decision") for e in errs))
        self.assertTrue(any("option misses" in e for e in errs))

    def test_wait_needs_ready_condition(self):
        a = answer(decision={"action": "WAIT", "plan_ref": "A", "confidence_pct": 60, "wrong_if": "x",
                             "ready_condition": None})
        self.assertIn("decision.ready_condition is needed for WAIT", output.check(a))


class Gaps(unittest.TestCase):
    def test_zero_range_bars_flagged(self):
        t0 = datetime(2030, 1, 1, tzinfo=UTC)
        c = [{"t": t0 + timedelta(minutes=5 * i), "open": 10.0 + i, "high": 11.0 + i, "low": 9.0 + i, "close": 10.5 + i}
             for i in range(5)] + [{"t": t0 + timedelta(minutes=25), "open": 14.5, "high": 14.5, "low": 14.5,
                                    "close": 14.5}]
        f = frames.build("5m", c, t0 + timedelta(hours=1), 300)
        self.assertEqual(frames.gap_bars(f), {5})
        rows = frames.table(f, "X").splitlines()
        self.assertTrue(rows[-1].endswith(",gap"))
        self.assertIn("marked gap", rows[0])


class Output(unittest.TestCase):
    def test_panel_starts_with_the_decision_then_one_line_per_plan(self):
        rows = draw.panel(answer(), 101.0)
        self.assertTrue(rows[0][1].startswith("WAIT 60"))
        self.assertTrue(rows[1][1].startswith("Plan A buy S1 | area 99.00-100.00 | void 98.00 | 104.00 > 106.00"))
        self.assertIn("100/95 cr 2", rows[1][1])
        self.assertNotIn("…", "".join(t for _, t in rows))

    def test_message_first_line_decision_then_track_record(self):
        h = telegram.head_html("NIFTY", answer(), track_line="2 / 1 / 0", margins={0: "12,345"},
                               mismatch={0: ["calc mismatch: max_loss 4 vs legs 3"]}).splitlines()
        self.assertIn("NIFTY | WAIT 60%", h[0])
        self.assertEqual(h[1], "Track record (last 20): 2 / 1 / 0")
        self.assertTrue(any("Broker margin: 12,345" in x for x in h))
        self.assertTrue(any("calc mismatch" in x for x in h))

    def test_own_timeframe_prefix_dropped(self):
        self.assertEqual(draw.strip_tf("15m: void < 98", "15m"), "void < 98")
        self.assertEqual(draw.strip_tf("1h wave 1 top", "15m"), "1h wave 1 top")
        self.assertEqual(draw.strip_tf("5 = 1 104", "15m"), "5 = 1 104")


if __name__ == "__main__":
    unittest.main()
