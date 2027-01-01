"""Order AMW-SCN: the scenario set of a plan (A primary / B same count deeper or sideways / C alternate count), each with a
watchable activation; plan_levels "scenarios" / "active"; the action block with the active scenario first and the other
scenarios as one line each; the ONE switch card. Made-up neutral prices only."""
import unittest

from atp_private.amw_vision import live, output, telegram
from tests.test_amw_vision import answer, plan


def scen(sid, **over):
    return plan(scenario=sid, **over)


def three(**c_over):
    a = answer()
    a["q"]["plans"] = [
        scen("A", activation={"when": "now", "price": None, "tf": "15m"},
             area={"low": 99, "high": 100, "members": "Area 99-100 = 0.618 of W1 + C=A (+ zone)"}),
        scen("B", type="B", area={"low": 95, "high": 96, "members": "Area 95-96 = 0.786 of W1 + 1.618 C"},
             activation={"when": "close_below", "price": 98, "tf": "15m"}, invalidation={"price": 94},
             projections=[{"price": 99}, {"price": 102}], trigger="15m commitment candle"),
        {"scenario": "C", "none": "the alternate count gives no area"} if not c_over else scen("C", **c_over)]
    return a


class Schema(unittest.TestCase):
    def test_scenario_set_passes(self):
        self.assertEqual(output.check(three()), [])
        self.assertEqual(output.check(three(side="sell", area={"low": 90, "high": 91},
                                            activation={"when": "open_below", "price": 94, "tf": "1d"})), [])
        self.assertEqual(output.check_check(three()), [])

    def test_old_answer_without_scenario_keys_still_passes(self):
        self.assertEqual(output.check(answer()), [])
        self.assertEqual(output.check(answer(), chain=False), [])

    def test_a_none_scenario_needs_only_scenario_and_none(self):
        self.assertEqual(output.check(three(), chain=False), [])
        a = three()
        a["q"]["plans"][2] = {"none": "no area"}
        self.assertIn("q.plans[2].none needs its scenario (A | B | C)", output.check(a))
        a["q"]["plans"][2] = {"scenario": "C", "none": " "}
        self.assertIn("q.plans[2].none must be the reason (a non-empty string)", output.check(a))

    def test_unknown_scenario_and_malformed_activation_are_errors(self):
        a = three()
        a["q"]["plans"][0]["scenario"] = "D"
        self.assertIn("q.plans[0].scenario must be one of A, B, C", output.check(a))
        for act, msg in (("now", "activation must be {when"), ({"when": "below", "price": 1}, "activation must be {when"),
                         ({"when": "close_below", "price": None}, "activation.price must be a number for close_below"),
                         ({"when": "open_above", "price": "x"}, "activation.price must be a number for open_above"),
                         ({"when": "close_below", "price": 98, "tf": "4h"}, "activation.tf must be one of"),
                         ({"when": "now", "price": "x"}, "activation.price must be a number or null")):
            a = three()
            a["q"]["plans"][1]["activation"] = act
            errs = output.check(a)
            self.assertTrue(any(msg in e for e in errs), (act, errs))
            self.assertTrue(any(msg in e for e in output.check_check(a)), act)

    def test_members_must_be_text(self):
        a = three()
        a["q"]["plans"][0]["area"]["members"] = ["x"]
        self.assertIn("q.plans[0].area.members must be one line of text", output.check(a))

    def test_no_tf_is_fine(self):
        a = three()
        a["q"]["plans"][1]["activation"] = {"when": "close_below", "price": 98}
        self.assertEqual(output.check(a), [])


class Levels(unittest.TestCase):
    def test_scenarios_and_active(self):
        lv = live.plan_levels(three())
        self.assertEqual([s["id"] for s in lv["scenarios"]], ["A", "B", "C"])
        self.assertEqual(lv["active"], "A")
        b = lv["scenarios"][1]
        self.assertEqual(b, {"id": "B", "side": "buy", "low": 95.0, "high": 96.0, "sl": 94.0, "t1": 99.0, "t2": 102.0,
                             "trigger": "15m commitment candle",
                             "activation": {"when": "close_below", "price": 98.0, "tf": "15m"},
                             "members": "Area 95-96 = 0.786 of W1 + 1.618 C", "none": None})
        c = lv["scenarios"][2]
        self.assertEqual((c["none"], c["low"], c["activation"]), ("the alternate count gives no area", None, None))
        self.assertEqual(lv["areas"][0], {"plan": 0, "side": "buy", "low": 99.0, "high": 100.0})   # existing keys unchanged

    def test_old_answer_is_scenario_a_now_and_later_plans_b_c_without_activation(self):
        a = answer()
        a["q"]["plans"].append(plan(type="B", side="sell", area={"low": 106, "high": 105}))
        a["q"]["plans"].append(plan(stop=97))
        a["q"]["plans"].append(plan())                                  # a fourth plan: at most 3 scenarios
        sc = live.plan_levels(a)["scenarios"]
        self.assertEqual([s["id"] for s in sc], ["A", "B", "C"])
        self.assertEqual(sc[0]["activation"], {"when": "now", "price": None, "tf": "15m"})
        self.assertEqual((sc[1]["activation"], sc[2]["activation"]), (None, None))
        self.assertEqual((sc[1]["side"], sc[1]["low"], sc[1]["high"]), ("sell", 105.0, 106.0))
        self.assertEqual((sc[0]["sl"], sc[2]["sl"]), (98.0, 97.0))        # stop first, else the plan's invalidation
        self.assertEqual(sc[0]["members"], "x")                           # older answers: area.basis
        self.assertEqual(live.plan_levels(a)["active"], "A")

    def test_active_is_the_first_with_an_area_when_none_is_now_and_order_is_a_b_c(self):
        a = three()
        a["q"]["plans"] = list(reversed(a["q"]["plans"]))
        a["q"]["plans"][2]["activation"] = {"when": "open_above", "price": 101}
        lv = live.plan_levels(a)
        self.assertEqual([s["id"] for s in lv["scenarios"]], ["A", "B", "C"])
        self.assertEqual(lv["active"], "A")
        self.assertEqual(lv["scenarios"][0]["activation"], {"when": "open_above", "price": 101.0, "tf": "15m"})
        a["q"]["plans"][2]["activation"] = {"when": "open_above", "price": None}    # malformed: never auto-activated
        self.assertIsNone(live.plan_levels(a)["scenarios"][0]["activation"])
        a["q"]["plans"] = [{"scenario": "A", "none": "n/a"}]
        self.assertIsNone(live.plan_levels(a)["active"])


class Card(unittest.TestCase):
    def test_active_first_then_one_line_per_other_scenario(self):
        block = telegram.action_html(three())
        lines = block.strip().split("\n")
        self.assertEqual(lines[0], "<b>\U0001F3AF Entry (A): Buy 99\u2013100</b>")
        self.assertEqual(lines[1], "Area basis: Area 99-100 = 0.618 of W1 + C=A (+ zone)")
        self.assertIn("<b>\U0001F6D1 SL: 98</b>", lines)
        self.assertEqual(lines[-2], "B (if 15m close below 98): Buy 95-96 \u00b7 SL 94 \u00b7 T1 99 \u00b7 T2 102")
        self.assertEqual(lines[-1], "C: none - the alternate count gives no area")

    def test_c_with_an_area_and_the_active_b_after_a_switch(self):
        a = three(side="sell", area={"low": 90, "high": 91}, invalidation={"price": 93}, projections=[{"price": 85}],
                  activation={"when": "open_below", "price": 94, "tf": "15m"})
        block = telegram.action_html(a, active="B", broken=("A",))
        lines = block.strip().split("\n")
        self.assertEqual(lines[0], "<b>\U0001F3AF Entry (B): Buy 95\u201396</b>")
        self.assertEqual(lines[1], "Area basis: Area 95-96 = 0.786 of W1 + 1.618 C")
        self.assertIn("\u23F1 When: 15m commitment candle", lines)
        self.assertIn("A (broken): Buy 99-100 \u00b7 SL 98 \u00b7 T1 104 \u00b7 T2 106", lines)
        self.assertEqual(lines[-1], "C (if open below 94): Sell 90-91 \u00b7 SL 93 \u00b7 T1 85")

    def test_no_active_scenario_says_a_re_read_runs(self):
        self.assertEqual(telegram.action_html(three(), active=None), "<b>No active plan - re-read running</b>\n\n")

    def test_old_answer_keeps_its_block(self):
        block = telegram.action_html(answer())
        self.assertTrue(block.startswith("<b>\U0001F3AF Entry: Buy 99\u2013100</b>\nArea basis: x\n\u23F1 When"), block)
        self.assertNotIn("(A)", block)


class Switch(unittest.TestCase):
    def test_switch_to_b(self):
        lv = live.plan_levels(three())
        self.assertEqual(telegram.switch_html("A", "B", 97.6, "15m close below the SL 98", lv),
                         "<b>Scenario A broken at 98 (15m close below the SL 98) -&gt; scenario B active:</b> Buy 95-96 \u00b7 "
                         "When: 15m commitment candle \u00b7 SL 94 \u00b7 T1 99 \u00b7 T2 102\n"
                         "Area basis: Area 95-96 = 0.786 of W1 + 1.618 C")

    def test_no_remaining_scenario(self):
        self.assertEqual(telegram.switch_html("B", None, 93.2, "open below the SL", live.plan_levels(three())),
                         "<b>Scenario B broken at 93 -&gt; No active plan - re-read running</b>")

    def test_switch_without_reason(self):
        text = telegram.switch_html("A", "B", 97.0, None, live.plan_levels(three()))
        self.assertTrue(text.startswith("<b>Scenario A broken at 97 -&gt; scenario B active:</b> Buy 95-96"), text)


if __name__ == "__main__":
    unittest.main()


class Lead(unittest.TestCase):
    def test_old_answer_with_plan_ref_b_keeps_plan_b_in_the_block(self):
        a = answer()
        a["q"]["plans"] = [plan(), plan(type="B", area={"low": 90, "high": 91})]
        a["decision"]["plan_ref"] = "plan B"
        self.assertIn("Entry: Buy 90\u201391", telegram.action_html(a))

    def test_chart_line_uses_the_active_scenario(self):
        from atp_private.amw_vision import draw
        a = three()
        a["q"]["plans"][0]["activation"] = {"when": "close_below", "price": 97, "tf": "15m"}
        a["q"]["plans"][1]["activation"] = {"when": "now", "price": None, "tf": "15m"}
        self.assertEqual(live.plan_levels(a)["active"], "B")
        self.assertIn("95-96", draw.chart_line(a)[1])

    def test_check_card_names_a_none_scenario(self):
        h = telegram.head_html("NIFTY", three(), track_line=None)
        self.assertIn("C: none - the alternate count gives no area", h)
        self.assertNotIn("Plan ?", h)


class BreakText(unittest.TestCase):
    def test_the_switch_event_reaches_the_break_read(self):
        from atp_private.amw_vision import inputs
        t = inputs.break_text({"text": "15m close 97", "scenario": {"broken": "A", "active": "B", "price": 97,
                                                                   "why": "15m close below the SL"}})
        self.assertIn("scenario A broken at 97 (15m close below the SL); scenario B is active now", t)
        self.assertIn("fresh scenario set A / B / C", t)
        self.assertIn("no scenario is left", inputs.break_text({"text": "x", "scenario": {"broken": "C", "active": None}}))
        self.assertNotIn("Scenario switch", inputs.break_text({"text": "x"}))


class Zones(unittest.TestCase):
    def test_zone_list_is_optional_and_checked_when_given(self):
        a = three()
        self.assertEqual(output.zones_errors(None), [])
        self.assertEqual(output.zones_errors([{"side": "demand", "tf": "15m", "proximal": 96, "distal": 95, "status": "fresh"}]), [])
        self.assertTrue(output.zones_errors([{"proximal": "x", "distal": 95}]))
        self.assertTrue(output.zones_errors([{"proximal": 96, "distal": 95, "status": "old"}]))
        a["zones"] = "bad"
        self.assertIn("zones must be a list", output.check(a, chain=False))

    def test_card_shows_the_zone_line(self):
        a = three()
        a["zones"] = [{"side": "demand", "tf": "15m", "proximal": 96, "distal": 95, "status": "fresh"},
                      {"side": "supply", "tf": "1h", "proximal": 104, "distal": 105, "status": "tested"}]
        self.assertIn("Zones: Demand 15m 95-96 fresh \u00b7 Supply 1h 104-105 tested", telegram.action_html(a))
        self.assertEqual(telegram.zones_line(three()), "")


class BreakPlan(unittest.TestCase):
    def test_a_scenario_break_full_gets_the_stored_plan_and_a_plain_full_does_not(self):
        from atp_private.amw_vision import inputs
        self.assertIn("stored plan before this break", inputs.plan_text("BREAK", {"q": {}}))

    def test_mode_blocks(self):
        from atp_private.amw_vision import run
        kw = dict(data={}, plan={"q": {"plans": []}}, plan_status=None, correction=None, history=None, typical_move=None)
        sw = run.mode_blocks("NIFTY", "FULL", break_event={"text": "x", "scenario": {"broken": "A", "active": "B"}}, **kw)
        self.assertTrue(any("stored plan before this break" in b.get("text", "") for b in sw))
        plain = run.mode_blocks("NIFTY", "FULL", break_event={"text": "x"}, **kw)
        self.assertFalse(any("stored plan" in b.get("text", "") for b in plain))
