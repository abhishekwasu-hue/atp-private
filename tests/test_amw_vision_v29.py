"""Prompt v2.9 (owner 11 Dec): (B) the independent REVIEW / FIX before Telegram and (A) the classic support / resistance,
trend lines and channels (drawing, tags, watch items, relevance). Fake client, made-up neutral prices only."""
import json
import tempfile
import unittest
from datetime import timedelta

from atp_private.amw_vision import draw, files, frames, output, relevance, run, telegram
from tests.test_amw_vision import T0, FakeClient, candles, vision_dir
from tests.test_amw_vision_live import chain, check_answer, full_no_chain


class Raising(FakeClient):
    """A FakeClient whose queue may hold an exception: that call raises it."""

    def _stream(self, **req):
        if self.texts and isinstance(self.texts[0], Exception):
            self.requests.append(req)
            raise self.texts.pop(0)
        return super()._stream(**req)


def review(verdict="PASS", findings=()):
    return json.dumps({"verdict": verdict, "findings": list(findings), "recomputed": []})


FINDINGS = [{"id": "F1", "item": "R1", "wrong": "wave 4 low 98 overlaps wave 1 high 99", "correct": "wave 4 at 100.5",
             "rule": "4: wave 4 never enters wave 1"},
            {"id": "F2", "item": "R6", "wrong": "demand 95-96 already tested", "correct": "drop the stale zone",
             "rule": "8c: FRESH only"},
            {"id": "F3", "item": "R8", "wrong": "debit spread", "correct": "net credit put spread", "rule": "7b: hedged "
                                                                                                         "net credit"}]


class Review(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = vision_dir(self.tmp.name)
        self.c = {"1d": candles(5, 1440), "1h": candles(10, 60), "15m": candles(12, 15), "5m": candles(12, 5)}
        self.s = run.Settings(instruments=("X",), review=True)
        self.at = T0 + timedelta(days=10)

    def tearDown(self):
        self.tmp.cleanup()

    def read(self, client, **kw):
        return run.read("X", self.c, self.at, client=client, settings=self.s, vision_dir=self.dir, **kw)

    def test_pass_sends_the_analyst_answer_with_the_review_line(self):
        client = FakeClient([json.dumps(full_no_chain()), review("PASS")])
        r = self.read(client)
        self.assertTrue(r["ok"], r)
        self.assertEqual((r["calls"], r["review"]["verdict"], r["review"]["line"], r["review"]["entry_ok"]),
                         (2, "PASS", "Review: PASS", True))
        self.assertEqual(r["json"]["review"]["line"], "Review: PASS")
        self.assertAlmostEqual(r["cost_usd"], r["read_cost_usd"] + r["review"]["cost_usd"])
        # the reviewer: mode REVIEW, the analyst's JSON only (no thinking), the same system prompt and charts
        a_req, r_req = client.requests
        r_text = [b.get("text", "") for b in r_req["messages"][0]["content"] if b["type"] == "text"]
        self.assertIn("Mode: REVIEW.", r_text)
        self.assertTrue(any(t.startswith("Analyst mode: FULL.") for t in r_text))
        self.assertEqual(len(r_req["messages"]), 1)                          # fresh context: no analyst turn
        self.assertEqual(r_req["system"], a_req["system"])
        n_img = sum(1 for b in a_req["messages"][0]["content"] if b["type"] == "image")
        self.assertEqual(sum(1 for b in r_req["messages"][0]["content"] if b["type"] == "image"), n_img)

    def test_fix_replaces_the_answer_and_counts_fixed_and_kept(self):
        broken = full_no_chain()
        fixed = full_no_chain()
        fixed["card_mr"] = "fixed card"
        fixed["review_response"] = [{"id": "F1", "result": "fixed", "why": "moved"},
                                    {"id": "F2", "result": "fixed", "why": "dropped"},
                                    {"id": "F3", "result": "kept", "why": "chain shows credit 12.5"}]
        client = FakeClient([json.dumps(broken), review("FIX", FINDINGS), json.dumps(fixed)])
        r = self.read(client)
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["calls"], 3)
        self.assertEqual(r["json"]["card_mr"], "fixed card")
        self.assertEqual((r["review"]["fixed"], r["review"]["kept"]), (2, 1))
        self.assertEqual(r["review"]["line"], "Review: 2 fixed, 1 kept (analyst disagreed)")
        self.assertEqual(r["review"]["analyst"]["card_mr"], broken["card_mr"])          # stored for the track record
        fix_req = client.requests[2]
        self.assertEqual([m["role"] for m in fix_req["messages"]], ["user", "assistant", "user"])   # the analyst's own turn
        last = [b["text"] for b in fix_req["messages"][-1]["content"]]
        self.assertEqual(last[0], "Mode: FIX.")
        self.assertIn("wave 4 low 98 overlaps wave 1 high 99", last[1])
        details = telegram.details_html(r["json"])
        self.assertIn("Review: 2 fixed, 1 kept (analyst disagreed)", details)
        self.assertIn("debit spread -> net credit put spread (7b: hedged net credit) (kept)", details)

    def test_a_failed_review_never_stops_the_read(self):
        client = Raising([json.dumps(full_no_chain()), RuntimeError("overloaded")])
        r = self.read(client)
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["review"]["line"], "Review: not done - model call failed (RuntimeError)")
        self.assertFalse(r["review"]["entry_ok"])
        self.assertTrue(r["charts"])

    def test_a_failed_analyst_call_logs_the_provider_reason(self):
        class BadRequest(Exception):
            status_code = 400
            body = {"type": "error", "error": {"type": "invalid_request_error", "message": "Your  credit balance\nis too low"}}

        r = self.read(Raising([BadRequest("Error code: 400")]))
        self.assertFalse(r["ok"])
        self.assertIn("model call failed (BadRequest)", r["note"])                      # the card keeps the type only
        self.assertIn("attempt 1: model call failed: BadRequest 400: Your credit balance is too low", r["log"])
        self.assertEqual(run.call_reason(RuntimeError("overloaded")), "RuntimeError: overloaded")

    def test_a_failed_fix_sends_the_analyst_answer_and_says_so(self):
        client = FakeClient([json.dumps(full_no_chain()), review("FIX", FINDINGS[:1]), "not json", "still not json"])
        r = self.read(client)
        self.assertTrue(r["ok"], r)
        self.assertTrue(r["review"]["line"].startswith("Review: 1 found, FIX failed"))
        self.assertFalse(r["review"]["entry_ok"])

    def test_a_wait_check_is_not_reviewed_a_trade_now_check_is_at_low_effort(self):
        plan_row = {"json": full_no_chain(), "status": "APPROVED"}
        client = FakeClient([json.dumps(check_answer())])
        r = self.read(client, mode="CHECK", plan=plan_row)
        self.assertTrue(r["ok"], r)
        self.assertEqual((r["calls"], r.get("review")), (1, None))
        now = check_answer(decision={"action": "TRADE_NOW", "plan_ref": "A", "confidence_pct": 70, "wrong_if": "x",
                                     "ready_condition": "done"})
        later = dict(now, review_response=[{"id": "F1", "result": "kept", "why": "x"}],
                     decision=dict(now["decision"], action="WAIT"))
        client = FakeClient([json.dumps(now), review("FIX", FINDINGS[:1]), json.dumps(later)])
        r = self.read(client, mode="CHECK", plan=plan_row)
        self.assertTrue(r["ok"], r)
        self.assertEqual(client.requests[1]["output_config"]["effort"], "low")
        self.assertFalse(r["review"]["entry_ok"])                             # the FIX answer is no longer TRADE_NOW

    def test_review_is_off_unless_the_caller_turns_it_on(self):
        client = FakeClient([json.dumps(full_no_chain())])
        r = run.read("X", self.c, self.at, client=client, settings=run.Settings(instruments=("X",)), vision_dir=self.dir)
        self.assertEqual((r["calls"], r.get("review")), (1, None))

    def test_validators_and_lines(self):
        self.assertEqual(output.check_review({"verdict": "PASS", "findings": []}), [])
        self.assertTrue(output.check_review({"verdict": "FIX", "findings": []}))
        self.assertTrue(output.check_review({"verdict": "MAYBE", "findings": []}))
        self.assertTrue(output.check_fix(full_no_chain(), mode="FULL", chain=False))          # no review_response
        self.assertEqual(output.review_line("FIX", 3, 0), "Review: 3 fixed")
        self.assertEqual(output.review_line("FIX", 0, 1), "Review: 1 kept (analyst disagreed)")
        self.assertEqual(telegram.cost_text(1.5, 4.0, {"FULL": 1}, {"FULL": 1}, review_usd=0.5).split(" · ")[0],
                         "read $1.00 + review $0.50")
        self.assertTrue(telegram.cost_text(1.5, 4.0, {}, {}).startswith("cost $1.50"))
        self.assertEqual(files.PROMPT, "system_ew_v2.11.md")
        self.assertTrue(chain())


def _frame():
    return frames.build("15m", candles(40, 15), T0 + timedelta(days=5), 40)


class Classic(unittest.TestCase):
    def test_tags_colours_and_dashes(self):
        lower = {"family": "channel_lower", "p0": 100.0, "p1": 104.0, "touches": 3, "kind": "line"}
        upper = {"family": "channel_upper", "p0": 110.0, "p1": 114.0, "touches": 2}
        tl = {"family": "trendline", "p0": 120.0, "p1": 110.0, "touches": 3, "kind": "2-4 line"}
        self.assertEqual(draw.line_tag(lower, 25640.4, "15m"), "Channel low 25,640")
        self.assertEqual(draw.line_tag(upper, 26120, "15m"), "Channel high 26,120")
        self.assertEqual(draw.line_tag(tl, 25700, "15m"), "TL 25,700 (3) · 2-4 line")          # both names, drawn once
        self.assertEqual(draw.sr_tag({"kind": "support", "price": 25350, "touches": 3}), "S 25,350 (3x)")
        self.assertEqual(draw.sr_tag({"kind": "resistance", "price": 26140, "touches": 2}), "R 26,140 (2x)")
        self.assertEqual((draw.line_colour(lower), draw.line_colour(upper), draw.line_colour(tl)),
                         (draw.GREEN, draw.RED, draw.RED))
        self.assertEqual(draw.line_colour({"family": "elliott", "p0": 1, "p1": 2}), draw.WHITE)
        self.assertTrue(draw.tentative(upper) and not draw.tentative(lower))
        self.assertEqual(draw.level_colour({"kind": "support", "price": 1}, 5), draw.GREEN)

    def test_the_chart_draws_classic_lines_and_sr(self):
        f = _frame()
        lo = f.bars[5]["low"]
        el = {"labels": [], "zones": [], "levels": [{"kind": "support", "price": lo, "touches": 3}],
              "lines": [{"from_bar": 5, "to_bar": 20, "from_at": "low", "to_at": "low", "p0": lo,
                         "p1": f.bars[20]["low"], "family": "channel_lower", "touches": 3, "extend_to_bar": None}]}
        png = draw.annotated_png(f, "X", el, {"status": "OK"})
        self.assertTrue(png.startswith(b"\x89PNG"))
        tags = draw.LAST_LAYOUT["tag_texts"]
        self.assertTrue(any(t.startswith("Channel low ") for t in tags), tags)
        self.assertTrue(any(t.startswith("S ") and t.endswith("(3x)") for t in tags), tags)

    def test_watch_items_carry_family_and_validity_and_sr_as_flat_lines(self):
        f = _frame()
        el = {"15m": {"labels": [], "zones": [],
                      "levels": [{"kind": "resistance", "price": 150.0, "touches": 2}, {"kind": "deciding", "price": 1.0}],
                      "lines": [{"from_bar": 0, "to_bar": 10, "p0": 100.0, "p1": 110.0, "family": "trendline",
                                 "touches": 2},
                                {"from_bar": 0, "to_bar": 10, "p0": 100.0, "p1": 110.0, "family": "channel_lower",
                                 "touches": 4},
                                {"from_bar": 0, "to_bar": 10, "p0": 100.0, "p1": 110.0, "kind": "2-4"}]}}
        w = relevance.watch_items(el, {"15m": f})["lines"]
        self.assertEqual([(x["family"], x["valid"]) for x in w],
                         [("trendline", False), ("channel_lower", True), ("elliott", None), ("resistance", True)])
        self.assertEqual((w[-1]["value_last"], w[-1]["slope"]), (150.0, 0.0))

    def test_sr_outside_the_relevance_range_is_dropped(self):
        f = _frame()
        el = {"15m": {"labels": [], "zones": [], "lines": [],
                      "levels": [{"kind": "support", "price": 10.0}, {"kind": "support", "price": 100.0},
                                 {"kind": "invalidation", "price": 10.0}]}}
        log = []
        kept = relevance.keep(el, {"15m": f}, {"low": 50.0, "high": 200.0}, log)
        self.assertEqual([(x["kind"], x["price"]) for x in kept["15m"]["levels"]],
                         [("support", 100.0), ("invalidation", 10.0)])
        self.assertTrue(any("support 10 outside the relevance range" in x for x in log))

    def test_schema_accepts_families_and_sr_kinds(self):
        a = full_no_chain()
        a["draw"] = {"15m": {"lines": [{"from_bar": 1, "from_at": "low", "to_bar": 5, "to_at": "low",
                                        "family": "channel_lower", "touches": 3, "valid": True}],
                             "levels": [{"kind": "support", "price": 100, "touches": 3}]}}
        self.assertEqual(output.check(a, chain=False), [])
        a["draw"]["15m"]["lines"][0]["family"] = "fan"
        self.assertTrue(any("family" in e for e in output.check(a, chain=False)))


if __name__ == "__main__":
    unittest.main()
