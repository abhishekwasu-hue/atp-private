"""Vision live (prompt v1.7+ modes FULL / REVISE / CHECK): validators, mode inputs, plan levels, Telegram messages.
Fake client / fake http, made-up neutral prices only."""
import json
import tempfile
import unittest
from datetime import timedelta
from types import SimpleNamespace as NS

from atp_private.amw_vision import files, inputs, live, output, run, telegram
from tests.test_amw_vision import T0, FakeClient, answer, candles, plan, vision_dir


def no_option_plan():
    p = plan()
    p.pop("option")
    return p


def full_no_chain():
    a = answer()
    a["q"] = dict(a["q"], plans=[no_option_plan()])
    return a


def check_answer(**over):
    a = {"status": "OK", "decision": {"action": "WAIT", "plan_ref": "A", "confidence_pct": 55, "wrong_if": "x",
                                      "ready_condition": "commitment candle"},
         "card_mr": "| a | b |\n|---|---|", "draw": {"15m": {"labels": [], "lines": [], "zones": [], "levels": []}}}
    a.update(over)
    return a


def chain():
    return {"underlying_ltp": 100.0, "lot_size": 75, "sessions_to_expiry": 3,
            "rows": [{"strike": 100, "call": {"ltp": 2.0}, "put": {"ltp": 3.0}}]}


def texts(req):
    return [b.get("text", "") for b in req["messages"][0]["content"] if b["type"] == "text"]


class Validators(unittest.TestCase):
    def test_full_without_chain_needs_no_option(self):
        self.assertEqual(output.check(full_no_chain(), chain=False), [])
        self.assertTrue(any("option" in e for e in output.check(full_no_chain(), chain=True)))

    def test_full_without_chain_still_checks_given_legs_shape(self):
        a = full_no_chain()
        a["q"]["plans"][0]["option"] = {"legs": [{"action": "HOLD"}]}
        self.assertTrue(any("legs[0]" in e for e in output.check(a, chain=False)))
        a["q"]["plans"][0]["option"] = "none"
        self.assertTrue(any("object or null" in e for e in output.check(a, chain=False)))
        a["q"]["plans"][0]["option"] = None
        self.assertEqual(output.check(a, chain=False), [])

    def test_without_chain_a_leg_price_may_be_text_and_last_bar_may_be_text(self):
        """First live read (and 7 of 8 holdout reads): legs priced "chain not given" and a text `last.bar` were rejected
        twice, so the read was lost. Without a chain the price cannot come from one; nothing reads `last.bar`."""
        a = full_no_chain()
        a["q"]["plans"][0]["option"] = {"legs": [{"action": "BUY", "type": "CE", "strike": 22600, "price": "chain not given"},
                                                 {"action": "SELL", "type": "CE", "strike": 22700, "price": None}]}
        a["last"] = {**(a.get("last") or {}), "bar": "5m 299 (last closed)", "price": 22610.5}
        self.assertEqual(output.check(a, chain=False), [])
        a["q"]["plans"][0]["option"]["legs"][0]["strike"] = None          # action / type / strike stay required
        self.assertTrue(any("legs[0]" in e for e in output.check(a, chain=False)))
        a["last"]["price"] = "n/a"
        self.assertTrue(any(e.startswith("last must be") for e in output.check(a, chain=False)))
        self.assertTrue(any("price" in e for e in output._leg_errors(
            [{"action": "BUY", "type": "CE", "strike": 1, "price": "x"}], "w")))  # with a chain the price stays required

    def test_check_validator_is_lenient(self):
        self.assertEqual(output.check_check(check_answer(), chain=True), [])
        self.assertEqual(output.check_check({"status": "OK", "decision": {"action": "NO_TRADE"}}, chain=False), [])
        self.assertTrue(output.check_check({"status": "OK"}, chain=False))
        self.assertTrue(output.check_check({"decision": {"action": "WAIT"}}, chain=False))

    def test_check_validator_checks_options_only_with_a_chain(self):
        bad = check_answer(q={"plans": [dict(plan(), option={"legs": []})]})
        self.assertTrue(any("option" in e for e in output.check_check(bad, chain=True)))
        self.assertEqual(output.check_check(bad, chain=False), [])
        self.assertEqual(output.check_check(check_answer(q={"plans": [no_option_plan()]}), chain=True), [])
        self.assertTrue(output.check_check(check_answer(q={"plans": {"a": 1}}), chain=False))
        self.assertTrue(output.check_check(check_answer(draw={"15m": {"labels": [{"bar": 1}]}}), chain=False))


class Modes(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = vision_dir(self.tmp.name)
        self.c = {"1d": candles(5, 1440), "1h": candles(10, 60), "15m": candles(12, 15), "5m": candles(12, 5)}
        self.s = run.Settings(instruments=("X",))
        self.at = T0 + timedelta(days=10)

    def tearDown(self):
        self.tmp.cleanup()

    def test_defaults(self):
        s = run.Settings()
        self.assertEqual((s.prompt, files.PROMPT), ("system_ew_v2.11.md", "system_ew_v2.11.md"))
        self.assertEqual((s.effort_full, s.effort_revise, s.effort_check), ("high", "high", "medium"))
        self.assertEqual(s.model, run.MODEL)
        self.assertEqual(s.effort_for("CHECK"), "medium")

    def test_full_without_chain(self):
        client = FakeClient([json.dumps(full_no_chain())])
        r = run.read("X", self.c, self.at, client=client, settings=self.s, vision_dir=self.dir,
                     history=[{"at": "t1", "text": "first"}], typical_move="100-200")
        self.assertTrue(r["ok"], r)
        self.assertEqual((r["mode"], r["calls"], r["mismatch"]), ("FULL", 1, {}))
        self.assertEqual([tf for tf, _ in r["charts"]], ["1d", "1h", "15m", "5m"])
        req = client.requests[0]
        self.assertEqual(req["output_config"]["effort"], "high")
        t = texts(req)
        self.assertIn("Mode: FULL.", t)
        self.assertIn("Option chain X: not given.", t)
        self.assertIn("Typical move (points): 100-200.", t)
        self.assertTrue(any(x.startswith("Owner corrections history (last 1") and "t1: first" in x for x in t))
        self.assertFalse(any(x.startswith("Your last reading") for x in t))

    def test_revise_carries_plan_correction_and_owner_chart(self):
        client = FakeClient([json.dumps(full_no_chain())])
        prev = full_no_chain()
        r = run.read("X", self.c, self.at, client=client, settings=self.s, vision_dir=self.dir, mode="revise", plan=prev,
                     correction={"text": "wave 3 ends at bar 7", "image": b"\xff\xd8jpeg", "media_type": None})
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["mode"], "REVISE")
        req = client.requests[0]
        self.assertEqual(req["output_config"]["effort"], "high")
        content = req["messages"][0]["content"]
        t = texts(req)
        self.assertIn("Mode: REVISE.", t)
        self.assertTrue(any(x.startswith("Your last reading") and json.dumps(prev["q"]["Q1"]) in x for x in t))
        self.assertTrue(any("wave 3 ends at bar 7" in x for x in t))
        i = next(k for k, b in enumerate(content) if b.get("text") == "Owner chart")
        self.assertEqual(content[i + 1]["type"], "image")
        self.assertEqual(content[i + 1]["source"]["media_type"], "image/jpeg")
        self.assertEqual(len([b for b in content if b["type"] == "image"]), 2 + 4 + 1)   # refs + charts + owner chart

    def test_revise_and_check_need_a_plan(self):
        for mode in ("REVISE", "CHECK"):
            client = FakeClient([])
            r = run.read("X", self.c, self.at, client=client, settings=self.s, vision_dir=self.dir, mode=mode)
            self.assertFalse(r["ok"])
            self.assertIn("no plan", r["note"])
            self.assertEqual(client.requests, [])
        r = run.read("X", self.c, self.at, client=FakeClient([]), settings=self.s, vision_dir=self.dir, mode="LOOK")
        self.assertIn("unknown read mode", r["note"])

    def test_check_reads_15m_and_5m_only_with_plan_status(self):
        client = FakeClient([json.dumps(check_answer())])
        r = run.read("X", self.c, self.at, client=client, settings=self.s, vision_dir=self.dir, mode="CHECK",
                     plan={"json": full_no_chain(), "status": "APPROVED"}, data={"chain": chain()})
        self.assertTrue(r["ok"], r)
        self.assertEqual([tf for tf, _ in r["charts"]], ["15m", "5m"])
        req = client.requests[0]
        self.assertEqual(req["output_config"]["effort"], "medium")
        t = texts(req)
        self.assertIn("Mode: CHECK.", t)
        self.assertTrue(any(x.startswith("Current plan (status APPROVED)") for x in t))
        self.assertTrue(any(x.startswith("Option chain X (trading expiry") for x in t))
        self.assertNotIn("Option chain X: not given.", t)
        self.assertFalse(any("Image 1: X 1d" == x for x in t))

    def test_check_default_status_is_not_reviewed_and_effort_override(self):
        client = FakeClient([json.dumps(check_answer())])
        s = run.Settings(instruments=("X",), effort_check="low")
        r = run.read("X", self.c, self.at, client=client, settings=s, vision_dir=self.dir, mode="CHECK",
                     plan=full_no_chain())
        self.assertTrue(r["ok"], r)
        self.assertEqual(client.requests[0]["output_config"]["effort"], "low")
        self.assertTrue(any(x.startswith("Current plan (status NOT REVIEWED)") for x in texts(client.requests[0])))

    def test_full_answer_fails_check_with_chain_but_retries(self):
        client = FakeClient([json.dumps(full_no_chain()), json.dumps(answer())])
        r = run.read("X", self.c, self.at, client=client, settings=self.s, vision_dir=self.dir, data={"chain": chain()})
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["calls"], 2)


class Inputs(unittest.TestCase):
    def test_history_keeps_the_last_20_oldest_first(self):
        h = [{"at": f"t{i}", "text": f"c{i}"} for i in range(25)] + [{"at": "x", "text": "  "}]
        t = inputs.history_text(h)
        self.assertIn("last 20", t)
        self.assertNotIn("c4\n", t + "\n")
        self.assertTrue(t.rstrip().endswith("t24: c24"))
        self.assertEqual(inputs.history_text(None), "Owner corrections history: none yet.")

    def test_correction_and_typical_move_not_given(self):
        self.assertIn("not given", inputs.correction_text(None))
        self.assertEqual(inputs.typical_move_text(None), "Typical move (points): not given.")


class PlanLevels(unittest.TestCase):
    def test_levels_from_the_plan(self):
        a = answer()
        a["q"]["plans"].append(dict(plan(), type="B", side="sell", area={"low": 106, "high": 105},
                                    invalidation=107.5, projections=["103", 101]))
        lv = live.plan_levels(a)
        self.assertEqual(lv["areas"], [{"plan": 0, "side": "buy", "low": 99.0, "high": 100.0},
                                       {"plan": 1, "side": "sell", "low": 105.0, "high": 106.0}])
        self.assertEqual((lv["invalidation"], lv["deciding"]), (98.0, 102.0))
        self.assertEqual(lv["projections"], [{"plan": 0, "price": 104.0}, {"plan": 1, "price": 103.0}])
        self.assertEqual(lv["plan_inval"], [{"plan": 0, "price": 98.0}, {"plan": 1, "price": 107.5}])
        self.assertEqual(lv["levels"], [98.0, 99.0, 100.0, 102.0, 103.0, 104.0, 105.0, 106.0, 107.5])

    def test_tolerant_of_missing_and_non_numeric(self):
        empty = {"areas": [], "invalidation": None, "deciding": None, "projections": [], "plan_inval": [], "levels": [], "trigger": None,
                 "scenarios": [], "active": None}
        for obj in (None, {}, {"q": "x"}, {"q": {"plans": "x"}}):
            self.assertEqual(live.plan_levels(obj), empty)
        obj = {"q": {"plan_invalidation": {"price": "n/a"}, "deciding": True,
                     "plans": ["x", {"area": {"low": "a", "high": 1}, "projections": [None, 5], "invalidation": float("nan")}]}}
        a0 = {"id": "A", "side": None, "low": None, "high": None, "sl": None, "t1": 5.0, "t2": None, "trigger": None,
              "activation": {"when": "now", "price": None, "tf": "15m"}, "members": None, "none": None}
        self.assertEqual(live.plan_levels(obj), {**empty, "scenarios": [a0], "active": "A"})   # AMW-SCN back-compat: A, now


class FakeHttp:
    def __init__(self, ok=True):
        self.sent = []
        self.ok = ok
        self.n = 0

    def post(self, url, data=None, files=None):
        method = url.rsplit("/", 1)[1]
        self.sent.append((method, data, files))
        self.n += 1
        if method == "sendMediaGroup":
            res = [{"message_id": self.n * 10 + i} for i in range(len(json.loads(data["media"])))]
        else:
            res = {"message_id": self.n * 10}
        return NS(json=lambda: {"ok": self.ok, "result": res})


KB = {"inline_keyboard": [[{"text": "Approve plan", "callback_data": "x"}]]}


def read_res(obj, charts=(("1h", b"a"), ("5m", b"b"))):
    return {"ok": True, "json": obj, "charts": list(charts), "mismatch": {}, "instrument": "NIFTY", "status": "OK"}


class TelegramLive(unittest.TestCase):
    def test_cost_text(self):
        self.assertEqual(telegram.cost_text(1.844, 3.1, {"full": 1, "check": 1}, {"full": 1, "revise": 3, "check": 4}),
                         "cost $1.84 · today $3.10 · FULL 1/1 REVISE 0/3 CHECK 1/4")
        self.assertIn("CHECK 0/-", telegram.cost_text(0, 0, {}, {}))

    def test_broken_text(self):
        t = telegram.broken_text("invalidation", 98, 97.5)
        self.assertTrue(t.startswith("VISION LIVE TEST\nPlan BROKEN"))
        self.assertIn("97.50", t)
        self.assertIn("plan invalidation 98.00", t)
        self.assertIn("deciding level", telegram.broken_text("deciding", 102, 102.5))
        self.assertIn("opened at", telegram.broken_text("gap", 104, 105, label=""))
        self.assertFalse(telegram.broken_text("gap", 104, 105, label="").startswith("VISION"))

    def test_send_read_album_then_text_with_keyboard_last(self):
        http = FakeHttp()
        a = answer(card_mr="\n".join(f"| row {i} | {'x' * 60} |" for i in range(120)))
        out = telegram.send_read(http, "T", "1", read_res(a), mode="FULL", plan_status="NOT_REVIEWED",
                                 cost_line="cost $1.00", keyboard=KB)
        methods = [m for m, _, _ in http.sent]
        self.assertEqual(methods[0], "sendMediaGroup")
        self.assertGreater(len(methods), 2)
        self.assertEqual(json.loads(http.sent[0][1]["media"])[0]["caption"], "VISION LIVE TEST")
        msgs = [d for m, d, _ in http.sent if m == "sendMessage"]
        for d in msgs:
            self.assertTrue(d["text"].startswith("<b>VISION LIVE TEST</b>\n"))
            self.assertLessEqual(len(d["text"]), telegram.LIMIT)
        self.assertEqual([("reply_markup" in d) for d in msgs], [False] * (len(msgs) - 1) + [True])
        self.assertEqual(json.loads(msgs[-1]["reply_markup"]), KB)
        self.assertIn("FULL · plan: not reviewed · cost $1.00", msgs[-1]["text"])       # fix 1: one short line, last
        self.assertTrue(out["ok"])
        self.assertEqual(out["message_ids"][:2], [10, 11])

    def test_send_read_without_chain_shows_no_option_lines(self):
        http = FakeHttp()
        telegram.send_read(http, "T", "1", read_res(full_no_chain(), charts=[("1h", b"a")]), mode="REVISE",
                           plan_status=None, cost_line=None)
        self.assertEqual(http.sent[0][0], "sendPhoto")
        text = http.sent[1][1]["text"]
        self.assertNotIn("Broker margin", text)
        self.assertNotIn("Track record", text)
        self.assertIn("REVISE", text)

    def test_failed_read_sends_its_note(self):
        http = FakeHttp()
        out = telegram.send_read(http, "T", "1", {"ok": False, "note": "AMW vision NIFTY: no candles."}, mode="FULL",
                                 plan_status=None, cost_line="cost $0.00", keyboard=KB)
        self.assertEqual(len(http.sent), 1)
        self.assertEqual(http.sent[0][1]["text"], "VISION LIVE TEST\nAMW vision NIFTY: no candles.\ncost $0.00")
        self.assertIn("reply_markup", http.sent[0][1])
        self.assertTrue(out["ok"])

    def test_send_check_short_card_and_5m_chart_only(self):
        p = dict(plan(), options={"SENSEX": plan()["option"]})
        obj = check_answer(q={"plans": [p]})
        http = FakeHttp()
        res = dict(read_res(obj, charts=[("15m", b"a"), ("5m", b"b")]), mismatch={0: ["calc mismatch: x"]})
        out = telegram.send_check(http, "T", "1", res, plan_status="APPROVED", trigger="price in plan area",
                                  cost_line="cost $0.40", keyboard=KB, margins={0: "Rs 1,000"})
        self.assertEqual([m for m, _, _ in http.sent], ["sendMessage", "sendPhoto"])     # owner: the 5m chart only
        self.assertEqual([f[1] if isinstance(f, tuple) else f for f in http.sent[1][2].values()], [b"b"])
        lines = http.sent[0][1]["text"].split("\n")
        self.assertEqual(lines[0], "<b>VISION LIVE TEST</b>")
        self.assertTrue(lines[1].startswith("<b>NIFTY | WAIT 55%"))
        self.assertEqual(lines[2:5], ["trigger: price in plan area", "plan: approved", "cost $0.40"])
        text = http.sent[0][1]["text"]
        for gone in ("bull put spread", "Broker margin", "calc mismatch"):              # details sit behind Details
            self.assertNotIn(gone, text)
        self.assertIn("reply_markup", http.sent[0][1])
        self.assertTrue(out["ok"])

    def test_send_note_with_keyboard_and_failure_flag(self):
        http = FakeHttp(ok=False)
        out = telegram.send_note(http, "T", "1", "voice not set up yet", keyboard=KB)
        self.assertEqual(http.sent[0][1]["text"], "voice not set up yet")
        self.assertNotIn("parse_mode", http.sent[0][1])
        self.assertEqual(json.loads(http.sent[0][1]["reply_markup"]), KB)
        self.assertFalse(out["ok"])
        http = FakeHttp()
        out = telegram.send_note(http, "T", "1", "x" * 5000)
        self.assertEqual(len(http.sent), 2)
        self.assertEqual(out["message_ids"], [10, 20])


if __name__ == "__main__":
    unittest.main()
