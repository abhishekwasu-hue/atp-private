"""Owner addendum 4 to vision live fix 1 (prompt v2.2): the 08:00 read gets GIFT Nifty (last, price at the previous NIFTY close,
implied gap and open, times); a missing quote says "GIFT not available"; the relevance range covers the last close and the
implied open; one "Exp. open ~<price>" tag right of the last bar. Made-up neutral prices only."""
import json
import tempfile
import unittest
from datetime import timedelta

from atp_private.amw_vision import draw, files, inputs, relevance, run
from tests.test_amw_vision import T0, FakeClient, candles, vision_dir
from tests.test_amw_vision_live import full_no_chain, texts
from tests.test_amw_vision_zones import frame

GIFT = {"last": 104.0, "quote_at": "08:00", "at_prev_close": 101.0, "snapshot_at": "15:30", "gap_points": 3.0,
        "gap_pct": 2.97, "prev_close": 100.0, "implied_open": 103.0}


class Gift(unittest.TestCase):
    def test_prompt_is_v2_7(self):
        self.assertEqual(files.PROMPT, "system_ew_v2.11.md")

    def test_text_with_and_without_a_quote(self):
        self.assertEqual(inputs.gift_text(GIFT),
                         "GIFT Nifty: last 104 at 08:00; at the previous NIFTY close 101 (snapshot 15:30); implied gap 3 points "
                         "(2.97 %); previous NIFTY close 100; implied open 103.")
        self.assertEqual(inputs.gift_text(None), "GIFT Nifty: GIFT not available.")
        self.assertEqual(inputs.gift_text({"note": "no 15:30 snapshot"}), "GIFT Nifty: GIFT not available (no 15:30 snapshot).")

    def test_no_snapshot_still_gives_the_quote_and_its_change(self):
        # owner 10 Dec: GIFT must reach the read even when the snapshot at the previous NIFTY close is missing
        g = {"last": 104.0, "quote_at": "08:00", "note": "no GIFT snapshot at the previous NIFTY close", "broker_prev_close": 102.0,
             "change_points": 2.0, "change_pct": 1.96, "prev_close": 100.0}
        self.assertEqual(inputs.gift_text(g),
                         "GIFT Nifty: last 104 at 08:00; no snapshot at the previous NIFTY close (no GIFT snapshot at the previous "
                         "NIFTY close); change against GIFT's own broker previous close 102: 2 points (1.96 %); previous NIFTY "
                         "close 100; no implied open.")
        self.assertNotIn("implied open 1", inputs.gift_text(g))

    def test_range_is_the_union_of_close_and_implied_open(self):
        d = frame("1d", 12, 1440)
        r = relevance.band({"1d": d}, 100.0, pct=1.0, implied_open=110.0)        # half = ADR 2
        self.assertEqual((r["low"], r["high"], r["half"], r["implied_open"]), (98.0, 112.0, 2.0, 110.0))
        r = relevance.band({"1d": d}, 100.0, pct=1.0, implied_open=99.0)
        self.assertEqual((r["low"], r["high"]), (97.0, 102.0))


class Read(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = vision_dir(self.tmp.name)
        self.c = {"1d": candles(12, 1440), "1h": candles(10, 60), "15m": candles(12, 15), "5m": candles(12, 5)}
        self.s = run.Settings(instruments=("X",))
        self.at = T0 + timedelta(days=20)

    def tearDown(self):
        self.tmp.cleanup()

    def test_the_08_00_read_carries_gift_and_draws_the_expected_open(self):
        a = full_no_chain()
        a["draw"] = {"15m": {"zones": [{"kind": "supply", "side": "sell", "proximal": 105.0, "distal": 106.0}]}}
        client = FakeClient([json.dumps(a)])
        drawn = []
        real = draw.annotated_png

        def spy(frame, inst, el, obj, **kw):
            drawn.append((frame.tf, el.get("expected_open"), [z["kind"] for z in el["zones"]]))
            return real(frame, inst, el, obj, **kw)
        draw.annotated_png = spy
        try:
            r = run.read("X", self.c, self.at, client=client, settings=self.s, vision_dir=self.dir,
                         data={"gift": GIFT, "settings": {}})
        finally:
            draw.annotated_png = real
        self.assertTrue(r["ok"], r)
        self.assertIn(inputs.gift_text(GIFT), texts(client.requests[0]))
        self.assertEqual(r["relevance"]["implied_open"], 103.0)
        self.assertIn(("15m", 103.0, ["supply"]), drawn)                    # 105-106 is inside only with the implied open
        el = {"labels": [], "levels": [], "zones": [], "lines": [], "expected_open": 103.0}
        self.assertEqual(draw.in_view(el, 3)["expected_open"], 103.0)       # the drawn window keeps the tag
        draw.annotated_png(frame("15m", 12, 15), "X", el, full_no_chain())
        self.assertIn("Exp. open ~103", draw.LAST_LAYOUT["tag_texts"])

    def test_without_the_gift_key_nothing_is_said(self):
        client = FakeClient([json.dumps(full_no_chain())])
        r = run.read("X", self.c, self.at, client=client, settings=self.s, vision_dir=self.dir, data={"settings": {}})
        self.assertTrue(r["ok"], r)
        self.assertFalse(any(x.startswith("GIFT Nifty") for x in texts(client.requests[0])))
        r2 = run.read("X", self.c, self.at, client=FakeClient([json.dumps(full_no_chain())]), settings=self.s,
                      vision_dir=self.dir, data={"settings": {}, "gift": None})
        self.assertTrue(r2["ok"])


if __name__ == "__main__":
    unittest.main()
