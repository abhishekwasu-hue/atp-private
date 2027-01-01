"""Owner addendum 7 (prompt v2.4): the LOCAL read after a confirmed break (15m + 5m only, the plan's daily and 1h reading as
text, effort medium, "FULL read needed" found for ATP) and a CHECK carrying the code's candle-pattern event. Made-up data."""
import json
import tempfile
import unittest
from datetime import timedelta

from atp_private.amw_vision import files, inputs, live, run
from tests.test_amw_vision import T0, FakeClient, candles, vision_dir
from tests.test_amw_vision_live import check_answer, full_no_chain


class Local(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = vision_dir(self.tmp.name)
        self.c = {"1d": candles(5, 1440), "1h": candles(10, 60), "15m": candles(12, 15), "5m": candles(12, 5)}
        self.at = T0 + timedelta(days=10)

    def tearDown(self):
        self.tmp.cleanup()

    def test_the_prompt_is_v2_7_and_local_is_a_mode(self):
        self.assertEqual(files.PROMPT, "system_ew_v2.11.md")
        self.assertIn("LOCAL", inputs.MODES)
        self.assertEqual(run.Settings().effort_for("LOCAL"), "medium")

    def test_local_reads_15m_and_5m_with_the_plan_as_text_and_the_break(self):
        client = FakeClient([json.dumps(full_no_chain())])
        r = run.read("X", self.c, self.at, client=client, settings=run.Settings(instruments=("X",)), vision_dir=self.dir,
                     mode="LOCAL", plan={"json": full_no_chain(), "status": "APPROVED"},
                     break_event={"text": "BREAK confirmed: demand zone distal 112 (15m)"})
        self.assertTrue(r["ok"], r)
        self.assertEqual([tf for tf, _ in r["charts"]], ["15m", "5m"])
        req = client.requests[0]
        texts = [b.get("text") or "" for b in req["messages"][0]["content"]]
        self.assertIn("Mode: LOCAL.", texts)
        self.assertTrue(any(t.startswith("Current plan (status APPROVED), your last answer as JSON - its daily and 1h") for t in texts))
        self.assertTrue(any(t.startswith("Break event: BREAK confirmed: demand zone distal 112") for t in texts))
        self.assertFalse(any(t.startswith("Image") and ("1d" in t or "1h" in t) for t in texts))
        self.assertEqual(req["output_config"]["effort"], "medium")

    def test_local_needs_a_plan(self):
        r = run.read("X", self.c, self.at, client=FakeClient([]), settings=run.Settings(instruments=("X",)),
                     vision_dir=self.dir, mode="LOCAL")
        self.assertFalse(r["ok"])
        self.assertIn("no plan", r["note"])

    def test_full_read_needed_is_found_in_the_answer(self):
        a = full_no_chain()
        self.assertIsNone(live.full_needed(a))
        a["decision"] = {**a["decision"], "action": "NO_TRADE", "wrong_if": "FULL read needed: the daily wave C is void"}
        self.assertEqual(live.full_needed(a), "FULL read needed: the daily wave C is void")
        self.assertIsNone(live.full_needed(None))

    def test_a_check_carries_the_pattern_event(self):
        client = FakeClient([json.dumps(check_answer())])
        r = run.read("X", self.c, self.at, client=client, settings=run.Settings(instruments=("X",)), vision_dir=self.dir,
                     mode="CHECK", plan={"json": full_no_chain(), "status": "APPROVED"},
                     break_event={"text": "bullish engulfing on 5m bar 09:40 inside REZ 108-105"})
        self.assertTrue(r["ok"], r)
        texts = [b.get("text") or "" for b in client.requests[0]["messages"][0]["content"]]
        self.assertIn("Event found by the code: bullish engulfing on 5m bar 09:40 inside REZ 108-105.", texts)


if __name__ == "__main__":
    unittest.main()
