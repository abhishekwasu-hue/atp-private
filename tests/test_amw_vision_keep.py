"""Owner 10 Dec (DECISIONS "LOCAL read keeps the plan", prompt v2.7): a LOCAL read keeps the earlier 15m / 5m marking exactly
(moved onto the new table by bar time) except the ids the answer removes; the message is only the changes + the 5m chart.
Made-up data."""
import json
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from typing import ClassVar

from atp_private.amw_vision import keep, run, telegram
from atp_private.amw_vision.frames import Frame
from tests.test_amw_vision import T0, FakeClient, candles, vision_dir
from tests.test_amw_vision_live import FakeHttp, full_no_chain


def _frame(times):
    return Frame(tf="5m", bars=[{"t": t, "open": 1, "high": 2, "low": 0, "close": 1} for t in times], live=False, rsi_period=None)


def _t(i):
    return datetime(2030, 1, 8, 4, 0, tzinfo=UTC) + timedelta(minutes=5 * i)


class Unit(unittest.TestCase):
    PREV: ClassVar[dict] = {"5m": {"bars": [[_t(i).isoformat(), 2, 0] for i in range(4)],
                   "labels": [{"bar": 0, "at": "high", "text": "a", "price": 2}, {"bar": 3, "at": "low", "text": "b", "price": 0}],
                   "lines": [{"from_bar": 1, "from_at": "high", "to_bar": 3, "to_at": "high", "p0": 2, "p1": 2,
                              "value_at_last_bar": 9, "extend_to_bar": 3}],
                   "zones": [{"kind": "rez", "proximal": 2, "distal": 1, "from_bar": 0}],
                   "levels": [{"kind": "invalidation", "price": 0.5}]},
            "1h": {"bars": [], "labels": [{"bar": 0, "at": "high", "text": "x"}]}}

    def test_items_move_to_the_new_table_by_bar_time(self):
        shown = {"5m": _frame([_t(i) for i in range(1, 6)])}            # the new table starts one bar later
        k = keep.earlier(self.PREV, shown)
        self.assertEqual(list(k), ["5m"])                                  # 15m / 5m only; 1h is not re-read
        self.assertEqual([(x["id"], x["text"], x["bar"]) for x in k["5m"]["labels"]], [("5m:L1", "b", 2)])   # "a" is off
        (ln,) = k["5m"]["lines"]
        self.assertEqual((ln["from_bar"], ln["to_bar"], ln["extend_to_bar"], "value_at_last_bar" in ln), (0, 2, None, False))
        self.assertEqual(k["5m"]["zones"][0]["from_bar"], None)            # its base is off the table: the zone stays
        self.assertEqual(k["5m"]["levels"][0]["id"], "5m:V1")
        text = keep.earlier_text(k)
        self.assertIn("5m:L1: label b at bar 2 low", text)
        self.assertIn("5m:N1: line line from bar 0 high to bar 2 high", text)

    def test_merge_keeps_all_but_the_removed_ids_and_adds_the_new(self):
        k = keep.earlier(self.PREV, {"5m": _frame([_t(i) for i in range(4)])})
        new = {"5m": {"labels": [{"bar": 3, "at": "low", "text": "c"}], "lines": [], "zones": [], "levels": []}}
        out, removed = keep.merged(k, new, ["5m:L2", "5m:Z9"])
        self.assertEqual([x["text"] for x in out["5m"]["labels"]], ["a", "c"])
        self.assertEqual(removed, ["5m:L2"])
        self.assertEqual(len(out["5m"]["lines"]) + len(out["5m"]["zones"]) + len(out["5m"]["levels"]), 3)
        self.assertNotIn("id", out["5m"]["labels"][0])

    def test_nothing_earlier_says_so(self):
        self.assertEqual(keep.earlier_text({}), "Earlier 15m / 5m marking: none.")
        self.assertEqual(keep.earlier(None, {"5m": _frame([_t(0)])}), {})


class LocalRead(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = vision_dir(self.tmp.name)
        self.at = T0 + timedelta(days=10)

    def tearDown(self):
        self.tmp.cleanup()

    def _read(self, n5, answer, previous=None):
        c = {"1d": candles(5, 1440), "1h": candles(10, 60), "15m": candles(12, 15), "5m": candles(n5, 5)}
        client = FakeClient([json.dumps(answer)])
        r = run.read("X", c, self.at, client=client, settings=run.Settings(instruments=("X",)), vision_dir=self.dir,
                     mode="LOCAL", plan={"json": full_no_chain(), "status": "APPROVED"}, previous_layer=previous)
        return r, [b.get("text") or "" for b in client.requests[0]["messages"][0]["content"]]

    def test_a_local_read_keeps_the_earlier_marking_and_reports_only_changes(self):
        first = dict(full_no_chain(), draw={"5m": {"labels": [{"bar": 2, "at": "high", "text": "a"},
                                                             {"bar": 5, "at": "low", "text": "b"}],
                                                  "lines": [{"from_bar": 0, "from_at": "high", "to_bar": 2, "to_at": "high",
                                                             "kind": "wave_line"}], "zones": [], "levels": []}})
        r1, _ = self._read(10, first)
        self.assertTrue(r1["ok"], r1)
        second = dict(full_no_chain(), draw={"5m": {"labels": [{"bar": 11, "at": "low", "text": "c"}], "lines": [],
                                                    "zones": [], "levels": []}},
                      remove=["5m:L2"], changes=["b removed", "c added at the new low"])
        r2, texts = self._read(12, second, previous=r1["layer"])
        self.assertTrue(r2["ok"], r2)
        self.assertTrue(any("5m:L1: label a at bar 2 high" in t for t in texts))
        self.assertEqual([x["text"] for x in r2["layer"]["5m"]["labels"]], ["a", "c"])
        self.assertEqual([(x["from_bar"], x["to_bar"]) for x in r2["layer"]["5m"]["lines"]], [(0, 2)])   # kept as drawn
        self.assertEqual((r2["removed"], r2["changes"]), (["5m:L2"], ["b removed", "c added at the new low"]))
        http = FakeHttp()
        telegram.send_read(http, "T", "1", r2, mode="LOCAL", plan_status="APPROVED", cost_line="cost $0.30")
        self.assertEqual([m for m, _, _ in http.sent], ["sendPhoto", "sendMessage"])          # the 5m chart only
        self.assertEqual(http.sent[0][2]["photo"][0], "5m.png")
        text = http.sent[1][1]["text"]
        self.assertIn("<b>Plan updated - changes:</b>\n• b removed\n• c added at the new low", text)
        self.assertNotIn("|", text)                                                   # no card table

    def test_without_an_earlier_layer_the_local_read_is_as_before(self):
        r, texts = self._read(12, full_no_chain())
        self.assertTrue(r["ok"], r)
        self.assertNotIn("changes", r)
        self.assertFalse(any(t.startswith("Earlier 15m / 5m marking") for t in texts))


if __name__ == "__main__":
    unittest.main()
