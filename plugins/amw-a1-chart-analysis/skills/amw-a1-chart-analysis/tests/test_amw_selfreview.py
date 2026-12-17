"""AMW-SELFREVIEW: the coded self-review of the chart reading - R1 rules, R2 labels, R6 areas / zones, R4 / R5 plan
consistency, R9 chart lint, R10 nothing invented, the review -> fix -> re-review loop and the report card.

Made-up neutral numbers on synthetic bars only (no market data, no book or prompt content)."""
import copy
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
sys.path.insert(0, os.path.dirname(__file__))

import ew_chart_reading as CR  # noqa: E402
import ew_selfreview as SR  # noqa: E402
from ew_types import Policy  # noqa: E402
from fixtures import owner_shape as OS  # noqa: E402

P = Policy()
# t, open, high, low, close: an up five (1 at t3, 2 at t5, 3 at t8, 4 at t10, 5 forming to t11) and a pullback bar
BARS = [(1, 104, 105, 100, 103), (2, 112, 130, 110, 128), (3, 141, 150, 140, 148), (4, 144, 145, 125, 127),
        (5, 126, 130, 120, 129), (6, 131, 160, 130, 158), (7, 161, 190, 160, 188), (8, 186, 200, 185, 196),
        (9, 194, 195, 175, 176), (10, 176, 180, 170, 179), (11, 180, 205, 178, 203), (12, 186, 194, 183, 192)]


def rows(bars=BARS):
    return {"A": [{"t": t, "open": float(o), "high": float(h), "low": float(lo), "close": float(c)}
                  for t, o, h, lo, c in bars]}


def label(t, price, text, degree=0, g=0, **kw):
    return dict({"t": t, "price": float(price), "label": text, "degree": degree, "g": g}, **kw)


def base_read():
    anchors = [(1, 100.0), (3, 150.0), (5, 120.0), (8, 200.0), (10, 170.0), (11, 205.0)]
    area = {"side": "demand", "low": 183.0, "high": 183.37, "width": 0.37, "tolerance": 2.8,
            "measures": ["swing", "retracement"],
            "basis": [{"kind": "swing", "price": 183.0}, {"kind": "retracement", "price": 183.37}],
            "leg": {"start": 170.0, "end": 205.0, "start_t": 10, "end_t": 11}}
    plan = {"side": "up", "timeframe": "A", "trigger_timeframe": "A", "area": area, "rez": None, "zones": {"A": []},
            "weakening": {"pattern": True, "divergence": None, "slower": True}, "in_area": True,
            "commitment": {"condition": "x", "seen": False, "text": "WAIT: no commitment candle closing up out of the area yet"},
            "q4": {"status": "WAIT", "missing": ["no commitment candle closing up out of the area yet"],
                   "text": "WAIT: no commitment candle closing up out of the area yet"},
            "since_t": 11, "next": [], "invalid": 170.0, "plan_invalidation": 170.0,
            "leg": {"start": 170.0, "end": 205.0, "start_t": 10, "end_t": 11}, "why": "price in the area"}
    r = {"status": "PRIMARY", "trend": "up", "wave": {"label": "5", "state": "forming", "pattern": "impulse"},
         "labels": [label(3, 150, "1"), label(5, 120, "2"), label(8, 200, "3"), label(10, 170, "4"),
                    label(11, 205, "5?")],
         "invalidation": 170.0, "count_invalidation": None, "deciding_level": None, "next": [], "reasons": [],
         "_anchors": anchors, "_done": False, "area": area, "plan": plan, "commitment": plan["q4"]["text"]}
    return {"A": r}


def ids(rv):
    return [(f["id"], f["fix"]["kind"]) for f in rv["findings"]]


def run(read, bars=BARS):
    return SR.review(read, rows(bars), P)


class Clean(unittest.TestCase):
    def test_a_consistent_read_passes(self):
        rv = run(base_read())
        self.assertEqual(rv["verdict"], "PASS", rv["findings"])

    def test_review_never_changes_its_input(self):
        read = base_read()
        read["A"]["invalidation"] = 999.0
        before = copy.deepcopy(read)
        rv = run(read)
        SR.fix(read, rv["findings"], ctx={"rows_of": rows(), "policy": P})
        self.assertEqual(read, before)


class R1Rules(unittest.TestCase):
    def failing(self):
        read = base_read()
        read["A"]["_anchors"][4] = (10, 140.0)                  # wave 4 into wave 1's territory
        return read

    def test_a_count_failing_a_rule_is_named_with_its_rule(self):
        rv = run(self.failing())
        r1 = [f for f in rv["findings"] if f["id"] == "R1"]
        self.assertEqual(len(r1), 1)
        self.assertIn("I-R3", r1[0]["rule"])
        self.assertEqual(r1[0]["fix"]["kind"], "drop_count")

    def test_the_fix_drops_that_count_and_rebuilds_from_the_ranked_list(self):
        asked = []

        def rebuild(drop):
            asked.append(drop)
            return base_read(), {"rows_of": rows(), "policy": P, "key_of": {"A": ("impulse", ())}}
        rv = run(self.failing())
        got = SR.fix(self.failing(), rv["findings"], ctx={"rows_of": rows(), "policy": P, "key_of": {"A": "k1"}},
                     rebuild=rebuild)
        self.assertEqual(asked, [{"A": {"k1"}}])
        self.assertEqual(run(got)["verdict"], "PASS")

    def test_readings_draw_a_count_that_passes_every_rule(self):
        out = CR.readings(OS.frames(), {}, None)
        top = next(r for r in out.values() if r.get("_anchors") and r.get("labels"))
        a = top["_anchors"]
        # the forming last wave judged with the incomplete-wave rules (a forming 5 is no failure while it can go on)
        self.assertEqual(SR.rule_failures(top["wave"]["pattern"], a, P, complete=top["wave"]["state"] == "complete"), [])
        for r in out.values():
            self.assertEqual(r["review"]["final"], "PASS")
            self.assertTrue(r["note"].startswith("Review: "))


class R1FormingWave(unittest.TestCase):
    A = [(1, 100.0), (3, 150.0), (5, 120.0), (8, 200.0), (10, 170.0), (11, 190.0)]    # 5 at 190, short of 3's 200

    def read(self, pattern, state, anchors=None):
        read = base_read()
        read["A"]["_anchors"] = list(anchors or self.A)
        read["A"]["wave"] = {"label": "5", "state": state, "pattern": pattern}
        return read

    def test_a_forming_5_not_yet_beyond_3_is_no_rule_failure(self):
        self.assertEqual(SR.check_rules(self.read("impulse", "forming"), "A", P), [])
        self.assertEqual(SR.check_rules(self.read("impulse", "complete_or_extending"), "A", P), [])

    def test_a_completed_5_short_of_3_follows_the_truncation_rule(self):
        got = SR.check_rules(self.read("impulse", "complete"), "A", P)
        self.assertEqual(len(got), 1)
        self.assertIn("wave_5_progress", got[0]["rule"])
        self.assertEqual(SR.check_rules(self.read("truncated", "complete"), "A", P), [])

    def test_a_forming_wave_already_beyond_a_rule_level_fails(self):
        a = self.A[:4] + [(10, 140.0)]                           # a forming 4 already inside 1's territory
        got = SR.check_rules(self.read("impulse", "forming", a), "A", P)
        self.assertEqual(len(got), 1)
        self.assertIn("I-R3", got[0]["rule"])

    def test_a_sub_count_failing_every_form_its_letters_name_drops_only_the_sub_count(self):
        read = base_read()
        # degree 1 inside the forming 5 (from 4's end at 170): (ii) below the sub-count's origin
        read["A"]["labels"] += [label(11, 205, "(i)", degree=1), label(12, 165, "(ii)?", degree=1)]
        got = [f for f in SR.check_rules(read, "A", P) if f["item"] == "sub-count A"]
        self.assertEqual(len(got), 1)
        fixed = SR.fix(read, got, ctx={"rows_of": rows(), "policy": P})
        self.assertEqual([x["label"] for x in fixed["A"]["labels"]], ["1", "2", "3", "4", "5?"])
        read["A"]["labels"][-1] = label(12, 183, "(ii)?", degree=1)   # a valid (ii) so far: kept
        self.assertEqual([f for f in SR.check_rules(read, "A", P) if f["item"] == "sub-count A"], [])

    def test_the_bounds_are_settings(self):
        self.assertEqual((P.review_fix_rounds, P.review_rebuilds), (2, 3))
        for bad in ({"review_fix_rounds": 0}, {"review_rebuilds": -1}):
            with self.assertRaises(ValueError):
                Policy(**bad)


class R2Labels(unittest.TestCase):
    def test_a_label_off_its_swing_extreme_moves_to_the_extreme_candle(self):
        read = base_read()
        read["A"]["labels"][2] = label(7, 190, "3")             # 3 drawn on bar 7, the high is bar 8's 200
        read["A"]["_anchors"][3] = (7, 190.0)
        rv = run(read)
        f = [x for x in rv["findings"] if x["id"] == "R2"]
        self.assertEqual(len(f), 1)
        self.assertEqual(f[0]["fix"]["new"], [8, 200.0])
        got = SR.fix(read, rv["findings"], ctx={"rows_of": rows(), "policy": P})
        self.assertIn(label(8, 200, "3"), got["A"]["labels"])
        self.assertIn((8, 200.0), got["A"]["_anchors"])
        self.assertNotIn("R2", [x["id"] for x in run(got)["findings"]])

    def test_a_label_price_that_is_not_its_bar_extreme_is_found(self):
        read = base_read()
        read["A"]["labels"][1] = label(5, 122, "2")
        rv = run(read)
        self.assertIn(("R2", "move_label"), ids(rv))

    def test_a_lower_low_after_price_went_beyond_the_label_before_is_another_swing(self):
        read = base_read()
        read["A"]["labels"] = read["A"]["labels"][:3] + [label(10, 170, "4?")]
        read["A"]["_anchors"] = read["A"]["_anchors"][:5]
        b = list(BARS[:11]) + [(12, 200, 201, 165, 166)]        # above 3's high on bar 11, then below 4's low
        self.assertNotIn("R2", [f["id"] for f in SR.check_labels(read, rows(b), "A")])

    def test_the_level_that_was_the_label_moves_with_it(self):
        read = base_read()
        read["A"]["labels"][3] = label(9, 175, "4")              # 4 at bar 9; bar 10 holds the lower low 170
        read["A"]["_anchors"][4] = (9, 175.0)
        read["A"]["invalidation"] = 175.0
        read["A"]["plan"]["invalid"] = 175.0
        got = SR.fix(read, run(read)["findings"], ctx={"rows_of": rows(), "policy": P})
        self.assertEqual(got["A"]["invalidation"], 170.0)
        self.assertEqual(got["A"]["plan"]["invalid"], 170.0)

    def test_one_notation_per_degree(self):
        read = base_read()
        read["A"]["labels"][1] = label(5, 120, "(2)")
        read["A"]["labels"].append(label(12, 178, "a", degree=1))
        rv = run(read)
        fixes = {f["fix"]["label"]: f["fix"]["new"] for f in rv["findings"] if f["fix"]["kind"] == "notation"}
        self.assertEqual(fixes, {"(2)": "2", "a": "(a)"})


class R6Areas(unittest.TestCase):
    def test_a_wide_area_from_two_kinds_is_kept(self):
        # AREA-Q1 (owner 17 Dec, prompt v2.9 section 8): no agreement-width check - two kinds, edges = its members
        read = base_read()
        area = read["A"]["area"]
        area.update(low=178.0, basis=[{"kind": "swing", "price": 178.0}, {"kind": "retracement", "price": 183.37}])
        self.assertNotIn(("R6", "drop_area"), ids(run(read)))

    def test_an_area_on_the_wrong_side_or_from_one_kind_is_removed(self):
        for change in ({"side": "supply"}, {"basis": [{"kind": "swing", "price": 183.0}, {"kind": "swing", "price": 183.37}]},
                       {"low": 193.0, "high": 194.0, "basis": [{"kind": "retracement", "price": 193.0},
                                                              {"kind": "swing", "price": 194.0}]}):   # wholly above 192
            read = base_read()
            read["A"]["area"].update(change)
            self.assertIn(("R6", "drop_area"), ids(run(read)), change)

    def test_an_area_holding_price_is_kept(self):
        # READY-Q1 (owner 17 Dec): price (192) inside the demand area does not remove it
        read = base_read()
        read["A"]["area"].update(low=191.63, high=194.0, basis=[{"kind": "retracement", "price": 191.63},
                                                                {"kind": "swing", "price": 194.0}])
        self.assertNotIn(("R6", "drop_area"), ids(run(read)))

    def zone(self, base, low, high, confirmed):
        return {"side": 1, "low": float(low), "high": float(high), "proximal": float(high), "distal": float(low),
                "formed": base, "confirmed": confirmed, "base": [base], "pattern": "DBR", "departure": 1.0,
                "state": "FRESH"}

    def test_zones_fresh_and_one_candle_only(self):
        read = base_read()
        good = self.zone(5, 120, 130, 6)                         # one candle, never visited after
        touched = self.zone(4, 125, 145, 5)                      # bar 6 came back into it
        wide = self.zone(5, 118, 130, 6)                         # not the origin candle's span
        read["A"]["plan"]["zones"] = {"A": [good, touched, wide]}
        rv = run(read)
        dropped = [(f["fix"]["formed"], f["wrong"]) for f in rv["findings"] if f["fix"]["kind"] == "drop_zone"]
        self.assertEqual(len(dropped), 2)
        self.assertTrue(any("not fresh" in w for _, w in dropped))
        self.assertTrue(any("not one candle" in w for _, w in dropped))
        got = SR.fix(read, rv["findings"], ctx={"rows_of": rows(), "policy": P})
        self.assertEqual(got["A"]["plan"]["zones"]["A"], [good])

    def test_a_rez_outside_the_area_or_on_the_other_side_is_removed(self):
        read = base_read()
        read["A"]["plan"]["rez"] = dict(self.zone(5, 120, 130, 6), tf="A")    # below the rule level: outside the band
        rv = run(read)
        self.assertIn(("R6", "drop_rez"), ids(rv))
        self.assertIsNone(SR.fix(read, rv["findings"], ctx={"rows_of": rows(), "policy": P})["A"]["plan"]["rez"])


class R4R5Plan(unittest.TestCase):
    def test_invalid_on_the_wrong_side_makes_the_plan_wait_with_the_reason(self):
        read = base_read()
        read["A"]["plan"]["invalid"] = read["A"]["invalidation"] = 194.0     # a bar price above the last close 192
        rv = run(read)
        self.assertIn(("R5", "plan_wait"), ids(rv))
        got = SR.fix(read, rv["findings"], ctx={"rows_of": rows(), "policy": P})
        self.assertIn("Invalid on the wrong side of price", got["A"]["plan"]["q4"]["missing"])
        self.assertNotIn("R5", [f["id"] for f in run(got)["findings"]])          # named once: the re-review passes

    def test_next_on_the_wrong_side_and_decides_beyond_invalid(self):
        read = base_read()
        read["A"]["plan"]["next"] = [150.0]
        read["A"]["deciding_level"] = 120.0
        why = {f["fix"]["why"] for f in run(read)["findings"] if f["fix"]["kind"] == "plan_wait"}
        self.assertEqual(why, {"a next level on the wrong side of price", "Decides beyond Invalid"})

    def test_timeframes_that_contradict(self):
        read = base_read()
        other = dict(read["A"], trend="down", labels=[], _anchors=None)
        read["B"] = other
        why = {f["fix"]["why"] for f in SR.review(read, {**rows(), "B": rows()["A"]}, P, top_tf="A")["findings"]
               if f["fix"]["kind"] == "plan_wait"}
        self.assertIn("the timeframes contradict", why)

    def test_ready_only_with_every_step(self):
        read = base_read()
        read["A"]["plan"]["q4"] = {"status": "READY", "missing": [], "text": "READY: x"}
        self.assertEqual(run(read)["verdict"], "PASS")           # bar 12: body half its range, closed out of the area
        weak = copy.deepcopy(read)
        b = list(BARS)
        b[-1] = (12, 191, 194, 183, 192)                         # body 1 of range 11: no commitment candle
        rv = run(weak, b)
        self.assertEqual([f["fix"]["why"] for f in rv["findings"] if f["fix"]["kind"] == "plan_wait"],
                         ["no commitment candle closing up out of the area yet"])
        got = SR.fix(weak, rv["findings"], ctx={"rows_of": rows(b), "policy": P})
        self.assertEqual(got["A"]["plan"]["q4"]["status"], "WAIT")
        slow = copy.deepcopy(read)
        slow["A"]["plan"]["weakening"]["slower"] = False
        self.assertIn("correction not slower than the leg it corrects",
                      [f["fix"]["why"] for f in run(slow)["findings"] if f["fix"]["kind"] == "plan_wait"])

    def test_no_trade_is_left_as_it_is(self):
        read = base_read()
        read["A"]["plan"]["q4"] = {"status": "NO_TRADE", "missing": ["rule level crossed"], "text": "NO TRADE"}
        read["A"]["plan"]["invalid"] = read["A"]["invalidation"] = 194.0
        self.assertNotIn(("R5", "plan_wait"), ids(run(read)))


class R9Lint(unittest.TestCase):
    def test_structure_tags_are_dropped(self):
        read = base_read()
        read["A"]["labels"].append(label(9, 195, "LH", g=1))
        rv = run(read)
        self.assertIn(("R9", "drop_labels"), ids(rv))
        got = SR.fix(read, rv["findings"], ctx={"rows_of": rows(), "policy": P})
        self.assertNotIn("LH", [x["label"] for x in got["A"]["labels"]])
        self.assertEqual(len(got["A"]["labels"]), 5)

    def test_two_labels_over_each_other_but_not_a_peak_and_a_trough_on_one_bar(self):
        read = base_read()
        read["A"]["labels"][-1] = label(10, 205, "5?", t_live=11)      # 5? drawn on 4's bar: above it, no overlap
        self.assertNotIn("R9", [f["id"] for f in run(read)["findings"]])
        read = base_read()
        read["A"]["labels"].append(label(10, 170, "(c)", degree=1))     # a trough label on 4's trough
        rv = run(read)
        f = [x for x in rv["findings"] if x["id"] == "R9"]
        self.assertEqual(len(f), 1)
        self.assertEqual(f[0]["fix"]["degree"], 1)

    def test_a_degree_1_wave_ending_on_its_parent_s_end_is_drawn_beside_it(self):
        read = base_read()
        read["A"]["labels"] += [label(11, 205, "(iii)", degree=1, g=None), label(12, 183, "(iv)?", degree=1, g=None)]
        rv = SR.check_lint(read, "A")
        self.assertEqual([f["fix"]["kind"] for f in rv], ["beside"])   # (iii) on 5?'s bar, both peaks
        got = SR.fix(read, rv, ctx={"rows_of": rows(), "policy": P})
        both = [x for x in got["A"]["labels"] if int(x["t"]) == 11]
        self.assertEqual(sorted(x["label"] for x in both), ["(iii)", "5?"])           # never dropped
        self.assertEqual(next(x for x in both if x["degree"] == 1)["beside"], "5?")
        self.assertEqual(SR.check_lint(got, "A"), [])

    def test_the_stated_levels_equal_the_drawn_ones(self):
        read = base_read()
        read["A"]["invalidation"] = 175.0
        rv = run(read)
        got = SR.fix(read, [f for f in rv["findings"] if f["id"] == "R9"], ctx={"rows_of": rows(), "policy": P})
        self.assertEqual(got["A"]["invalidation"], 170.0)
        read = base_read()
        read["A"]["q1_note"] = "Trend: EW up, price structure down, decides 195.00"
        got = SR.fix(read, run(read)["findings"], ctx={"rows_of": rows(), "policy": P})
        self.assertEqual(got["A"]["deciding_level"], 195.0)
        read["A"]["deciding_level"] = 200.0                            # the chart draws another level of record
        rv = run(read)
        self.assertEqual([(f["id"], f["fix"]["kind"]) for f in rv["findings"]], [("R9", "note_level")])
        got = SR.fix(read, rv["findings"], ctx={"rows_of": rows(), "policy": P})
        self.assertEqual(got["A"]["q1_note"], "Trend: EW up, price structure down, decides 200.00")
        self.assertEqual(got["A"]["deciding_level"], 200.0)
        self.assertEqual(run(got)["verdict"], "PASS")

    def test_the_summary_line_built_from_the_note_carries_the_level_of_record(self):
        # the provider's `pending` line is the trend note + the plan's Q4 text (atp_private amw_a1 chart_readings)
        read = base_read()
        read["A"]["q1_note"] = read["A"]["plan"]["q1_note"] = "Trend: EW up, price structure range, decides 205.00"
        read["A"]["deciding_level"] = 200.0
        out = SR.reviewed(read, {"rows_of": rows(), "policy": P})
        pending = "; ".join(x for x in (out["A"]["q1_note"], out["A"]["commitment"]) if x)
        self.assertIn("decides 200.00", pending)
        self.assertNotIn("205.00", pending)
        self.assertEqual(out["A"]["plan"]["q1_note"], out["A"]["q1_note"])


class R10Traced(unittest.TestCase):
    def test_an_invented_level_is_removed(self):
        read = base_read()
        read["A"]["next"] = [195.0, 333.33]
        rv = run(read)
        self.assertEqual([f["fix"]["value"] for f in rv["findings"] if f["id"] == "R10"], [333.33])
        got = SR.fix(read, rv["findings"], ctx={"rows_of": rows(), "policy": P})
        self.assertEqual(got["A"]["next"], [195.0])

    def test_a_retracement_between_the_reads_own_points_traces(self):
        read = base_read()
        read["A"]["deciding_level"] = round(205 - (205 - 120) * 0.382, 2)    # 38.2% of the 2-5 rise
        self.assertNotIn("R10", [f["id"] for f in run(read)["findings"]])

    def test_an_area_member_that_traces_to_nothing_removes_the_area(self):
        read = base_read()
        read["A"]["area"]["basis"][0] = {"kind": "swing", "price": 183.1}
        read["A"]["area"]["low"] = 183.1
        self.assertIn(("R10", "drop_area"), ids(run(read)))


class Loop(unittest.TestCase):
    def test_note_line(self):
        self.assertEqual(SR.note_line("PASS", []), "Review: PASS")
        self.assertEqual(SR.note_line("FIX", ["R6 area A", "R9 Invalid A"]), "Review: FIX - R6 area A; R9 Invalid A")

    def test_rev_q2_a_review_whose_only_fix_rewords_a_note_says_pass(self):
        """REV-DRAW (owner 16 Dec, REV-Q2): FIX only when a fix changes something drawn."""
        self.assertEqual(SR.note_line("FIX", [], reworded=True), "Review: PASS (note reworded)")
        self.assertEqual(SR.note_line("FIX", ["R6 area A"], reworded=True), "Review: FIX - R6 area A")
        self.assertEqual(SR.note_line(None, [], reworded=True), "Review: not run")
        read = base_read()
        read["A"]["q1_note"] = "Trend: EW up, price structure down, decides 195.00"
        read["A"]["deciding_level"] = 200.0                            # only the note's level differs from the chart
        out = SR.reviewed(read, {"rows_of": rows(), "policy": P})
        self.assertEqual(out["A"]["review"]["verdict"], "FIX")
        self.assertEqual(out["A"]["note"], "Review: PASS (note reworded)")
        keep = {}
        SR.reviewed(base_read(), {"rows_of": rows(), "policy": P, "drawn": {"A": "x"}}, keep=keep)
        self.assertEqual(keep["ctx"]["drawn"], {"A": "x"})

    def test_reviewed_fixes_then_re_reviews_and_states_it_on_every_chart(self):
        read = base_read()
        read["A"]["next"] = [333.33]
        out = SR.reviewed(read, {"rows_of": rows(), "policy": P})
        rv = out["A"]["review"]
        self.assertEqual((rv["verdict"], rv["final"]), ("FIX", "PASS"))
        self.assertEqual(out["A"]["note"], "Review: FIX - R10 next A")
        self.assertEqual(out["A"]["next"], [])

    def test_the_loop_is_bounded(self):
        calls = []

        def rebuild(drop):
            calls.append(drop)
            bad = base_read()
            bad["A"]["_anchors"][4] = (10, 140.0)
            return bad, {"rows_of": rows(), "policy": P, "key_of": {"A": len(calls)}}
        bad = base_read()
        bad["A"]["_anchors"][4] = (10, 140.0)
        out = SR.reviewed(bad, {"rows_of": rows(), "policy": P, "key_of": {"A": 0}}, rebuild=rebuild)
        self.assertEqual(len(calls), P.review_rebuilds)
        self.assertEqual(out["A"]["review"]["final"], "FIX")

    def test_a_review_that_fails_never_costs_the_read(self):
        out = SR.reviewed({"A": {"labels": []}}, {"rows_of": rows()})       # no policy: the review cannot run
        self.assertIsNone(out["A"]["review"]["verdict"])
        self.assertEqual(out["A"]["note"], "Review: not run")

    def test_no_look_ahead(self):
        frames = OS.frames()
        tf = min(frames, key=lambda k: len(frames[k]))
        cut = int(sorted(int(getattr(b, "t", None) or b["t"]) for b in frames[tf])[-2])

        def t(b):
            return int(b["t"] if isinstance(b, dict) else b.t)
        full = CR.readings(frames, {}, cut)
        trimmed = CR.readings({k: [b for b in v if t(b) <= cut] for k, v in frames.items()}, {}, cut)
        self.assertEqual(json.dumps(full, sort_keys=True, default=str), json.dumps(trimmed, sort_keys=True, default=str))


class ReportCard(unittest.TestCase):
    def later(self, bars):
        return {"A": [{"t": t, "open": float(o), "high": float(h), "low": float(lo), "close": float(c)}
                      for t, o, h, lo, c in bars]}

    def test_grade_reached_area_and_invalid_first(self):
        read = base_read()
        g = SR.grade(read, self.later([(13, 192, 193, 182, 185), (14, 185, 186, 160, 165)]), P)
        self.assertTrue(g["reached_area"])
        self.assertTrue(g["invalid_broke"])
        self.assertFalse(g["invalid_first"])
        g = SR.grade(read, self.later([(13, 192, 193, 168, 169)]), P)  # the area and a close below Invalid, one bar
        self.assertTrue(g["invalid_first"] is False and g["reached_area"])
        g = SR.grade(read, self.later([(13, 192, 196, 186, 195)]), P)
        self.assertFalse(g["reached_area"])

    def test_ready_resolution(self):
        read = base_read()
        read["A"]["plan"]["q4"] = {"status": "READY", "missing": [], "text": "READY"}
        self.assertEqual(SR.grade(read, self.later([(13, 192, 207, 190, 206)]), P)["ready"], "with")
        self.assertEqual(SR.grade(read, self.later([(13, 192, 193, 160, 165)]), P)["ready"], "against")
        self.assertEqual(SR.grade(read, self.later([(13, 192, 195, 185, 190)]), P)["ready"], "open")
        s = SR.summary([SR.grade(read, self.later([(13, 192, 207, 190, 206)]), P), None])
        self.assertEqual((s["reads"], s["status"]["READY"], s["ready"]["with"]), (1, 1, 1))

    def test_the_cli_prints_json(self):
        frames = OS.frames()

        def row(b):
            b = b if isinstance(b, dict) else vars(b)
            return [b["t"], b["open"], b["high"], b["low"], b["close"]]
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "bars.json")
            with open(path, "w") as fh:
                json.dump({tf: [row(b) for b in v] for tf, v in frames.items()}, fh)
            buf = io.StringIO()
            with redirect_stdout(buf):
                self.assertEqual(SR.main([path, "--last", "2"]), 0)
        got = json.loads(buf.getvalue())
        self.assertEqual(set(got), {"grades", "summary"})
        self.assertIn("reached_area", got["summary"])


if __name__ == "__main__":
    unittest.main()
