"""Prompt v2.9 0b proof harness (owner 11 Dec): the real read, then the same answer broken on purpose replayed as the analyst's
answer - the analyst call is not made again, REVIEW and FIX are. Fake client, made-up neutral prices only."""
import json
import tempfile
import unittest
from datetime import timedelta

from atp_private.amw_vision import run, selftest
from tests.test_amw_vision import T0, FakeClient, candles, vision_dir
from tests.test_amw_vision_live import full_no_chain
from tests.test_amw_vision_v29 import FINDINGS, review


class SelfTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = vision_dir(self.tmp.name)
        self.c = {"1d": candles(5, 1440), "1h": candles(10, 60), "15m": candles(40, 15), "5m": candles(12, 5)}
        self.at = T0 + timedelta(days=10)

    def tearDown(self):
        self.tmp.cleanup()

    def test_the_broken_answer_is_replayed_and_only_review_and_fix_reach_the_model(self):
        fixed = full_no_chain()
        fixed["card_mr"] = "fixed card"
        fixed["review_response"] = [{"id": f["id"], "result": "fixed", "why": "corrected"} for f in FINDINGS]
        client = FakeClient([json.dumps(full_no_chain()), review("PASS"),       # the real read: analyst + review
                             review("FIX", FINDINGS), json.dumps(fixed)])        # the replay: review + FIX only
        out = selftest.run_test("X", self.c, self.at, client=client, data=None, vision_dir=self.dir,
                                settings=run.Settings(instruments=("X",)))
        self.assertTrue(out["real"]["ok"], out["real"])
        self.assertEqual(out["replayed_calls"], 1)
        self.assertEqual(len(client.requests), 4)                                # 2 real + review + FIX, no 2nd analyst
        rep = out["replay"]
        self.assertTrue(rep["ok"], rep)
        self.assertEqual((rep["review"]["verdict"], rep["review"]["fixed"]), ("FIX", 3))
        self.assertEqual(rep["json"]["card_mr"], "fixed card")
        fix_req = client.requests[3]
        self.assertEqual(fix_req["messages"][1]["role"], "assistant")            # FIX continues the planted answer
        self.assertIn(json.loads(fix_req["messages"][1]["content"][0].text)["card_mr"], (full_no_chain()["card_mr"],))
        self.assertTrue(any(p.startswith("R8 debit structure") for p in out["planted"]), out["planted"])

    def test_break_option_makes_a_net_debit_vertical_on_the_plan_side(self):
        obj = {"q": {"plans": [{"side": "sell", "option": {"structure": "Bear Call Spread"}}]}}
        line = selftest.break_option(obj, 1012.0)
        o = obj["q"]["plans"][0]["option"]
        self.assertEqual((o["structure"], [(x["action"], x["strike"]) for x in o["legs"]], o["net_per_lot"]),
                         ("Bear Put Spread", [("BUY", 1000), ("SELL", 800)], -75.0))
        self.assertIn("net DEBIT", line)

    def test_wave4_moves_into_wave1_territory_and_a_broken_zone_is_marked_fresh(self):
        from types import SimpleNamespace as NS
        bars = [{"bar": i, "high": h, "low": lo, "close": c} for i, (h, lo, c) in enumerate(
            [(101, 99, 100), (110, 100, 109), (108, 103, 104), (115, 104, 114), (113, 106, 107), (112, 105, 106),
             (111, 98, 99), (100, 96, 97)])]
        shown = {"15m": NS(bars=bars)}
        obj = {"draw": {"15m": {"labels": [{"bar": 1, "at": "high", "text": "1", "degree": "current"},
                                           {"bar": 4, "at": "low", "text": "4", "degree": "current"}]}}}
        line = selftest.break_wave4(obj, shown)
        self.assertEqual(obj["draw"]["15m"]["labels"][1]["bar"], 7)              # low 96 < wave-1 high 110
        self.assertIn("inside wave 1", line)
        z_line = selftest.break_zone(obj, shown)
        z = obj["draw"]["15m"]["zones"][0]
        self.assertEqual((z["distal"], z["proximal"], z["fresh"]), (99, 101, True))   # later closes 97 < 99
        self.assertIn("R6 stale zone", z_line)


if __name__ == "__main__":
    unittest.main()
