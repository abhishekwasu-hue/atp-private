"""Order 14 (AMW A1 vision analyst): plumbing only. A fake client and made-up neutral bars; the private prompt and
references are stood in by placeholder files in a temporary folder (the real ones never enter this repository)."""
import json
import struct
import tempfile
import unittest
import zlib
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace as NS

from atp_private.amw_vision import files, frames, output, request, run, telegram


def _png() -> bytes:
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    raw = b"\x00\x00\x00\x00"
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def vision_dir(tmp: str) -> str:
    base = Path(tmp)
    (base / "prompts").mkdir()
    (base / "references").mkdir()
    for name in ("system_ew_v1.5.md", files.PROMPT):                 # the earlier file and the current default
        (base / "prompts" / name).write_text("<!-- prompt_version: test_v1 | x -->\nplaceholder prompt\n")
    (base / "references" / "README.md").write_text("| Ref | File |\n|---|---|\n| R2 | b.png | y |\n| R1 | a.png | x |\n")
    for n in ("a.png", "b.png"):
        (base / "references" / n).write_bytes(_png())
    return str(base)


T0 = datetime(2030, 1, 1, tzinfo=UTC)


def candles(n, minutes):
    out = []
    for i in range(n):
        c = 100 + (i % 7) - (i % 3)
        out.append({"timestamp": (T0 + timedelta(minutes=minutes * i)).isoformat(), "open": c - 0.5, "high": c + 1,
                    "low": c - 1, "close": c})
    return out


def plan(**over):
    p = {"type": "A", "setup_id": "S1", "side": "buy", "area": {"low": 99, "high": 100, "basis": "x"},
         "trigger": "commitment candle", "invalidation": {"price": 98}, "projections": [{"price": 104}, {"price": 106}],
         "bar_window": "5-12", "horizon_fit": "FITS", "Q4_status": "WAIT", "missing_step": "trigger",
         "option": {"structure": "bull put spread",
                    "legs": [{"action": "SELL", "type": "PE", "strike": 100, "price": 3.0},
                             {"action": "BUY", "type": "PE", "strike": 95, "price": 1.0}],
                    "net_per_lot": 2.0, "lots": 1, "net_total": 2.0, "max_profit": 2.0, "max_loss": 3.0,
                    "breakeven": 98.0, "rr": "1:1.5", "n_d2": 0.7, "expected_move": 1.2, "theta_day": 0.1, "gamma": 0.01,
                    "sold_distance": 1, "stop": "x", "chart_invalidation": "98", "expiry_fit": "ok", "ranked": [],
                    "left_out": [], "inputs": "chain"}}
    p.update(over)
    return p


def answer(**over):
    obj = {"status": "OK", "last": {"bar": 9, "price": 101.0, "live": False}, "degrees": {},
           "readings": [{"name": "P1", "pattern": "zigzag", "position": "C", "weight_pct": 60},
                        {"name": "P2", "pattern": "flat", "position": "C", "weight_pct": 40}],
           "rejected": [], "time": [],
           "q": {"Q1": "up", "Q2": "C forming", "Q3": {"side": "buyer", "low": 99, "high": 100, "basis": "x"},
                 "Q4": {"status": "WAIT", "missing_step": "commitment candle"}, "Q5": {"price": 98, "basis": "A start"},
                 "deciding": {"price": 102, "basis": "B end"}, "Q6": [{"price": 104, "basis": "C=A"}],
                 "plan_invalidation": {"price": 98, "basis": "A start"}, "plans": [plan()]},
           "decision": {"action": "WAIT", "plan_ref": "A", "confidence_pct": 60, "wrong_if": "below 98",
                        "ready_condition": "commitment candle in 99-100"},
           "self_review": "checked",
           "draw": {"1H": {"labels": [{"bar": 2, "at": "high", "text": "A", "degree": "current"},
                                      {"bar": 99, "at": "low", "text": "B", "degree": "current"}],
                           "lines": [], "zones": [{"side": "buyer", "low": 99, "high": 100, "from_bar": 3}],
                           "levels": [{"kind": "invalidation", "price": 98, "text": "inval"}]},
                    "4h": {"labels": [], "lines": [], "zones": [], "levels": []}},
           "card_mr": "| Q | x |\n|---|---|\n| Q1 | up |\nnote", "details_mr": "| readings | % |", "cannot_read": None}
    obj.update(over)
    return obj


class FakeStream:
    def __init__(self, msg):
        self.msg = msg

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def get_final_message(self):
        return self.msg


class FakeClient:
    def __init__(self, texts):
        self.texts = list(texts)
        self.requests = []
        self.beta = NS(messages=NS(stream=self._stream))

    def _stream(self, **req):
        self.requests.append(req)
        text = self.texts.pop(0)
        return FakeStream(NS(content=[NS(type="thinking", thinking=""), NS(type="text", text=text)], stop_reason="end_turn",
                             model="claude-opus-5-5",
                             usage=NS(input_tokens=1000, output_tokens=500, cache_read_input_tokens=3000,
                                      cache_creation_input_tokens=0)))


class Files(unittest.TestCase):
    def test_missing_folder_means_unavailable(self):
        with self.assertRaises(files.Unavailable):
            files.load("/no/such/folder")

    def test_prompt_version_and_references_in_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            vf = files.load(vision_dir(tmp))
        self.assertEqual(vf.version, "test_v1")
        self.assertNotIn("prompt_version", vf.prompt)
        self.assertEqual([r.name for r in vf.references], ["R1", "R2"])


class Frames(unittest.TestCase):
    def test_last_bars_numbered_from_zero_and_live_flag(self):
        f = frames.build("1h", candles(20, 60), T0 + timedelta(minutes=60 * 19 + 30), 10)
        self.assertEqual([b["bar"] for b in f.bars], list(range(10)))
        self.assertTrue(f.live)
        closed = frames.build("1h", candles(20, 60), T0 + timedelta(minutes=60 * 20), 10)
        self.assertFalse(closed.live)

    def test_no_bar_after_as_of_and_no_dates_in_the_table(self):
        f = frames.build("5m", candles(50, 5), T0 + timedelta(minutes=5 * 30), 300)
        self.assertEqual(len(f.bars), 31)
        t = frames.table(f, "X")
        self.assertNotIn("2030", t)
        self.assertIn("bar 30 is live", t)

    def test_rsi_column_only_with_the_owner_period(self):
        f = frames.build("5m", candles(50, 5), T0 + timedelta(days=1), 20, rsi_period=14)
        self.assertIn("rsi14", frames.table(f, "X"))
        self.assertNotIn("rsi", frames.table(frames.build("5m", candles(50, 5), T0 + timedelta(days=1), 20), "X"))


class Request(unittest.TestCase):
    def test_cached_prefix_ends_at_the_last_reference(self):
        with tempfile.TemporaryDirectory() as tmp:
            vf = files.load(vision_dir(tmp))
        content = request.content(vf, "X", [("1h", _png()), ("5m", _png())], ["t1", "t2"], trading_tf="5m",
                                  rsi_period=None)
        marked = [i for i, b in enumerate(content) if "cache_control" in b]
        self.assertEqual(marked, [3])                                   # R1 text, R1 image, R2 text, R2 image
        self.assertEqual(content[2]["text"], "Reference R2 (style only)")
        self.assertEqual(content[4]["text"], "Image 1: X 1h")
        self.assertIn("not checked", content[-1]["text"])
        req = request.build(vf, content, model="m", effort="high", max_tokens=10)
        self.assertEqual(req["output_config"], {"effort": "high"})

    def test_json_in_a_fence_is_read(self):
        self.assertEqual(request.parse_json("```json\n{\"a\": 1}\n```")[0], {"a": 1})
        self.assertIsNotNone(request.parse_json("nope")[1])


class Output(unittest.TestCase):
    def frames(self):
        return {"1h": frames.build("1h", candles(10, 60), T0 + timedelta(days=2), 300)}

    def test_shape_errors_are_named(self):
        bad = answer(status="MAYBE", q={})
        errs = output.check(bad)
        self.assertTrue(any("status" in e for e in errs) and any("Q1-Q6" in e for e in errs))
        self.assertEqual(output.check(answer()), [])

    def test_out_of_range_dropped_labels_snapped_nothing_else_changed(self):
        fr = self.frames()
        el, log = output.mechanical(answer(), fr)
        self.assertEqual([x["text"] for x in el["1h"]["labels"]], ["A"])
        self.assertEqual(el["1h"]["labels"][0]["price"], fr["1h"].bars[2]["high"])
        self.assertTrue(any("outside" in x for x in log))
        self.assertTrue(any("4h" in x and "not shown" in x for x in log))
        self.assertEqual(el["1h"]["levels"], [{"kind": "invalidation", "price": 98, "text": "inval"}])

    def test_over_budget_is_drawn_and_logged(self):
        many = answer(draw={"1h": {"labels": [{"bar": i % 10, "at": "low", "text": str(i)} for i in range(22)]}})
        el, log = output.mechanical(many, self.frames())
        self.assertEqual(len(el["1h"]["labels"]), 22)
        self.assertTrue(any("excess 2" in x for x in log))


class Telegram(unittest.TestCase):
    def test_tables_in_pre_and_status_first(self):
        h = telegram.report_html("OK", "a < b\n| x | y |\n|---|---|\ntext")
        self.assertTrue(h.startswith("<b>OK</b>"))
        self.assertIn("<pre>| x | y |\n|---|---|</pre>", h)
        self.assertIn("a &lt; b", h)

    def test_split_keeps_every_part_valid(self):
        text = telegram.report_html("OK", "\n".join(f"| row {i} | {'x' * 50} |" for i in range(300)))
        parts = telegram.split(text)
        self.assertGreater(len(parts), 1)
        for p in parts:
            self.assertLessEqual(len(p), telegram.LIMIT)
            self.assertEqual(p.count("<pre>"), p.count("</pre>"))

    def test_album_then_report(self):
        sent = []
        http = NS(post=lambda url, data=None, files=None: sent.append((url.rsplit("/", 1)[1], data, files))
                  or NS(json=lambda: {"ok": True}))
        telegram.send(http, "T", "1", [("1h", b"a"), ("5m", b"b")], "OK", "hello")
        self.assertEqual([s[0] for s in sent], ["sendMediaGroup", "sendMessage"])
        self.assertEqual(len(json.loads(sent[0][1]["media"])), 2)


class Read(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = vision_dir(self.tmp.name)
        self.c = {"1h": candles(10, 60), "1d": candles(5, 1440)}
        self.s = run.Settings(timeframes=("1h", "1d"), trading_tf="1h", instruments=("X",))

    def tearDown(self):
        self.tmp.cleanup()

    def test_one_retry_with_the_error_then_charts(self):
        client = FakeClient(["not json", json.dumps(answer())])
        r = run.read("X", self.c, T0 + timedelta(days=10), client=client, settings=self.s, vision_dir=self.dir)
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["calls"], 2)
        retry = client.requests[1]["messages"]
        self.assertEqual(retry[1]["role"], "assistant")
        self.assertIn("not valid JSON", retry[2]["content"][0]["text"])
        self.assertEqual([tf for tf, _ in r["charts"]], ["1d", "1h"])         # highest first
        for _tf, png in r["charts"]:
            self.assertTrue(png.startswith(b"\x89PNG"))
        self.assertGreater(r["cost_usd"], 0)

    def test_two_failures_give_a_one_line_note(self):
        r = run.read("X", self.c, T0 + timedelta(days=10), client=FakeClient(["x", "{}"]), settings=self.s,
                     vision_dir=self.dir)
        self.assertFalse(r["ok"])
        self.assertNotIn("\n", r["note"])

    def test_missing_vision_folder_is_a_note_without_a_call(self):
        client = FakeClient([])
        r = run.read("X", self.c, T0, client=client, settings=self.s, vision_dir="/no/such")
        self.assertFalse(r["ok"])
        self.assertEqual(client.requests, [])

    def test_budget_gate_stops_the_call(self):
        client = FakeClient([])
        r = run.read("X", self.c, T0 + timedelta(days=10), client=client, settings=self.s, vision_dir=self.dir,
                     budget_ok=lambda model: False)
        self.assertIn("budget", r["note"])
        self.assertEqual(client.requests, [])

    def test_only_listed_instruments_are_read(self):
        client = FakeClient([])
        r = run.read("SENSEX", self.c, T0 + timedelta(days=10), client=client, settings=run.Settings(),
                     vision_dir=self.dir)
        self.assertIn("not in the vision list", r["note"])
        self.assertEqual(client.requests, [])

    def test_defaults_nifty_only_on_opus(self):
        s = run.Settings()
        self.assertEqual(s.instruments, ("NIFTY",))
        self.assertEqual(s.model, "claude-opus-5-5")
        self.assertEqual(run.cost_usd(s.model, {"input_tokens": 10**6, "output_tokens": 0, "cache_read": 0,
                                                "cache_write": 0}), 4.0)


if __name__ == "__main__":
    unittest.main()


def test_panel_row_is_one_line():
    from atp_private.amw_vision.draw import one_line
    out = one_line("word " * 50, 30)
    assert len(out) == 30 and out.endswith("…") and "\n" not in out
    assert one_line("short  text") == "short text"


def test_price_not_duplicated():
    from atp_private.amw_vision.draw import with_price
    assert with_price("Q5 12,345.50", "12,345.50", (12345.5,)) == "Q5 12,345.50"
    assert with_price("Q5", "12,345.50", (12345.5,)) == "Q5 12,345.50"
