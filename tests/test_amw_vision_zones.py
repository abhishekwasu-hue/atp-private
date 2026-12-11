"""Owner addenda 2-3 to vision live fix 1 (prompt v2.1): demand / supply zones with proximal / distal edges, book wave lines
run on to the right margin, only inside the relevance range (the larger of the 10-day average daily range x multiplier and
the owner's % of price), the watch items for ATP's break watcher, and the break event + effort of a break re-read.
Made-up neutral prices only."""
import json
import tempfile
import unittest
from datetime import timedelta

from atp_private.amw_vision import draw, frames, output, relevance, run
from tests.test_amw_vision import T0, FakeClient, answer, candles, vision_dir
from tests.test_amw_vision_live import full_no_chain, texts


def frame(tf, n, minutes, live=False):
    end = T0 + timedelta(minutes=minutes * (n - 1)) + timedelta(minutes=minutes // 2) if live else \
        T0 + timedelta(minutes=minutes * (n + 5))
    return frames.build(tf, candles(n, minutes), end, n)


def zone(kind, prox, dist, **kw):
    return {"side": "buy" if kind == "demand" else "sell", "kind": kind, "proximal": prox, "distal": dist, "fresh": True,
            "role": "obstacle", **kw}


def line(a, b, **kw):
    return {"from_bar": a, "from_at": "low", "to_bar": b, "to_at": "low", "kind": "2-4 base", **kw}


class Schema(unittest.TestCase):
    def test_a_zone_needs_proximal_distal_or_low_high(self):
        a = answer(draw={"15m": {"zones": [zone("demand", 99.5, 98.5)]}})
        self.assertEqual(output.check(a), [])
        a = answer(draw={"15m": {"zones": [{"kind": "supply", "proximal": 103}]}})
        self.assertIn("draw.15m.zones[0] needs proximal, distal (or low, high)", output.check(a))

    def test_mechanical_gives_low_high_from_the_edges(self):
        f = frame("15m", 12, 15)
        el, _ = output.mechanical({"draw": {"15m": {"zones": [zone("supply", 103, 104, from_bar=2)]}}}, {"15m": f})
        z = el["15m"]["zones"][0]
        self.assertEqual((z["low"], z["high"], z["proximal"], z["distal"]), (103, 104, 103, 104))

    def test_budget_is_plan_area_plus_two_zones_and_two_lines(self):
        self.assertEqual((output.BUDGET["zones"], output.BUDGET["lines"]), (3, 4))   # v2.9: + 1 channel or 2 trend lines


class Band(unittest.TestCase):
    def test_the_larger_of_range_and_percent(self):
        d = frame("1d", 12, 1440)                        # every daily bar: high - low = 2
        r = relevance.band({"1d": d}, 100.0, multiplier=1.0, pct=1.5)
        self.assertEqual((r["half"], r["adr"], r["by"], r["low"], r["high"]), (2.0, 2.0, "range", 98.0, 102.0))
        r = relevance.band({"1d": d}, 100.0, multiplier=1.0, pct=3.0)        # narrow days: the % keeps it wide
        self.assertEqual((r["half"], r["by"]), (3.0, "percent"))
        r = relevance.band({"1d": d}, 100.0, multiplier=2.0, pct=3.0)
        self.assertEqual((r["half"], r["by"]), (4.0, "range"))
        self.assertEqual(relevance.band({}, 100.0, pct=1.5)["half"], 1.5)       # no daily bars: the % alone
        self.assertIsNone(relevance.band({"1d": d}, None))

    def test_the_forming_daily_bar_is_not_counted(self):
        c = candles(12, 1440)
        c[-1] = {**c[-1], "high": c[-1]["close"] + 50, "low": c[-1]["close"] - 50}
        live = frames.build("1d", c, T0 + timedelta(days=11, hours=2), 12)
        self.assertTrue(live.live)
        self.assertEqual(relevance.band({"1d": live}, 100.0, pct=0.1)["adr"], 2.0)

    def test_owner_settings_or_defaults(self):
        self.assertEqual(relevance.setting({"relevance_pct": "2"}, "relevance_pct", 1.5), 2.0)
        self.assertEqual(relevance.setting({"relevance_pct": 0}, "relevance_pct", 1.5), 1.5)
        self.assertEqual(relevance.setting(None, "relevance_multiplier", 1.0), 1.0)
        self.assertEqual(relevance.DEFAULT_PCT, 2.0)


class Keep(unittest.TestCase):
    def test_far_zones_and_lines_are_dropped_and_logged_plan_area_kept(self):
        f = frame("15m", 12, 15)
        last_bar = len(f.bars) - 1
        el = {"15m": {"labels": [], "levels": [{"kind": "projection", "price": 140}],
                      "zones": [zone("demand", 99, 98, low=98, high=99), zone("supply", 130, 131, low=130, high=131),
                                {"side": "buy", "low": 60, "high": 61}],
                      "lines": [{**line(0, 3), "p0": 98.0, "p1": 98.0}, {**line(0, 3), "p0": 98.0, "p1": 104.0}]}}
        log = []
        out = relevance.keep(el, {"15m": f}, {"low": 96.0, "high": 106.0}, log)["15m"]
        self.assertEqual([z.get("kind") for z in out["zones"]], ["demand", None])        # far supply gone, plan area kept
        self.assertEqual(len(out["lines"]), 1)                                            # the rising line ends far up
        self.assertEqual(out["levels"], el["15m"]["levels"])
        self.assertEqual(len(log), 2)
        self.assertIn("supply zone 130-131 outside the relevance range 96-106, dropped", log[0])
        self.assertAlmostEqual(relevance.line_value({**line(0, 3), "p0": 98.0, "p1": 104.0}, last_bar), 98 + 2 * last_bar)

    def test_watch_items_are_the_distal_lines_and_the_line_values(self):
        f15, f1h = frame("15m", 12, 15), frame("1h", 10, 60)
        el = {"15m": {"labels": [], "levels": [], "lines": [{**line(0, 4), "p0": 98.0, "p1": 100.0, "close_beyond_means": "iv ended"}],
                      "zones": [zone("demand", 99.5, 98.5, low=98.5, high=99.5), {"side": "buy", "low": 99, "high": 100}]},
              "1h": {"labels": [], "levels": [], "lines": [],
                     "zones": [zone("demand", 99.5, 98.5, low=98.5, high=99.5), {"kind": "supply", "low": 103, "high": 104}]}}
        w = relevance.watch_items(el, {"15m": f15, "1h": f1h})
        self.assertEqual(w["zones"], [{"tf": "15m", "kind": "demand", "proximal": 99.5, "distal": 98.5},
                                      {"tf": "1h", "kind": "supply", "proximal": 103.0, "distal": 104.0}])
        ln = w["lines"][0]
        self.assertEqual((ln["tf"], ln["tf_minutes"], ln["slope"], ln["value_last"], ln["text"]),
                         ("15m", 15, 0.5, 98.0 + 0.5 * 11, "iv ended"))
        self.assertEqual(ln["last_t"], f15.bars[-1]["t"].isoformat())


class Read(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = vision_dir(self.tmp.name)
        self.c = {"1d": candles(12, 1440), "1h": candles(10, 60), "15m": candles(12, 15), "5m": candles(12, 5)}
        self.s = run.Settings(instruments=("X",))
        self.at = T0 + timedelta(days=20)

    def tearDown(self):
        self.tmp.cleanup()

    def obj(self):
        a = full_no_chain()
        a["draw"] = {"15m": {"zones": [zone("demand", 99.5, 98.5, from_bar=3), zone("supply", 150, 151)],
                             "lines": [line(2, 9, close_beyond_means="close below = wave 4 longer")]},
                     "1h": {"zones": [zone("supply", 102.5, 103.5)], "lines": []}}
        return a

    def test_break_read_carries_the_event_and_the_break_effort(self):
        client = FakeClient([json.dumps(self.obj())])
        ev = {"text": "closed 15m bar 98 beyond the demand zone distal 98.5 (15m)"}
        r = run.read("X", self.c, self.at, client=client, settings=self.s, vision_dir=self.dir, break_event=ev,
                     effort="medium", data={"settings": {"relevance_pct": 1.5, "relevance_multiplier": 1}})
        self.assertTrue(r["ok"], r)
        req = client.requests[0]
        self.assertEqual(req["output_config"]["effort"], "medium")
        t = texts(req)
        self.assertTrue(any(x.startswith("Break event: closed 15m bar 98 beyond the demand zone distal 98.5") for x in t))
        self.assertTrue(any("relevance_multiplier: 1" in x and "relevance_pct: 1.5" in x for x in t))
        self.assertEqual(r["relevance"]["by"], "range")
        self.assertEqual([(z["kind"], z["distal"]) for z in r["watch"]["zones"]], [("supply", 103.5), ("demand", 98.5)])
        self.assertTrue(any("supply zone 150-151 outside the relevance range" in x for x in r["log"]))
        self.assertEqual(len(r["watch"]["lines"]), 1)
        self.assertEqual([tf for tf, _ in r["charts"]], ["1d", "1h", "15m", "5m"])

    def test_a_plain_full_read_keeps_its_effort_and_has_no_break_text(self):
        client = FakeClient([json.dumps(self.obj())])
        r = run.read("X", self.c, self.at, client=client, settings=self.s, vision_dir=self.dir)
        self.assertTrue(r["ok"], r)
        self.assertEqual(client.requests[0]["output_config"]["effort"], "high")
        self.assertFalse(any(x.startswith("Break event") for x in texts(client.requests[0])))
        self.assertAlmostEqual(r["relevance"]["half"], 2.02)          # defaults: 2 % of 101 > 1 x ADR 2

    def test_redraw_uses_the_owner_range(self):
        wide = run.redraw("X", self.c, self.at, self.obj(), settings=self.s, owner={"relevance_pct": 60})
        self.assertEqual(len(wide), 4)


class Draw(unittest.TestCase):
    def test_colours_demand_green_supply_red_plan_area_by_side(self):
        self.assertEqual(draw.zone_colour({"kind": "demand", "side": "sell"}), draw.GREEN)
        self.assertEqual(draw.zone_colour({"kind": "supply"}), draw.RED)
        self.assertEqual(draw.zone_colour({"kind": "plan_area", "side": "buy"}), draw.GREEN)
        self.assertEqual(draw.zone_colour({"side": "sell"}), draw.RED)


if __name__ == "__main__":
    unittest.main()
