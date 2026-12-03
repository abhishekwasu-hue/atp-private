"""Prompt 7 (Part T, time analysis): answer keys K-T1 .. K-T8. Time = bar counts only; guide evidence only."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import ew_time as T  # noqa: E402
from ew_guides import score  # noqa: E402
from ew_likelihood import raw_weight  # noqa: E402
from ew_live import scenarios  # noqa: E402
from ew_matrix import span_readings  # noqa: E402
from ew_types import HIGH, LOW, PASS, WARN, Pivot, Policy, new_count  # noqa: E402

P = Policy()


def _sw(prices, bars, first=HIGH):
    other = LOW if first == HIGH else HIGH
    return [Pivot(idx=b, t=b, known=b, price=float(p), kind=first if k % 2 == 0 else other, degree="middle")
            for k, (p, b) in enumerate(zip(prices, bars))]


class KT1(unittest.TestCase):
    """Wave 1 bar 0 (53620) -> bar 23 (54971); wave 2 = double three ending bar 47 at 54580."""

    def test_time_correction(self):
        sw = _sw([54971, 54580, 55063, 54580, 55040, 54580], [23, 29, 33, 38, 42, 47])
        m = span_readings(sw, 0, 5, "2", P, prior=(53620, 54971), prior_idx=(0, 23))
        p = m["primary"]
        self.assertEqual((p["form"], p["parts"]), ("double_three", (3, 1, 1)))
        self.assertEqual((p["time"]["pr"], p["time"]["tr"], p["time"]["character"]), (0.289, 1.043, T.TIME))
        self.assertEqual(p["guides"]["time_depth"]["status"], PASS)                   # depth passes via time
        self.assertEqual(p["guides"]["time_depth"]["via"], "time")
        self.assertEqual(p["guides"]["time_form"]["status"], PASS)                    # sideways form, TIME character
        w = {x["ratio"]: x for x in p["time"]["windows"]}
        self.assertEqual((round(w[.618]["bar"]), round(w[1.0]["bar"]), w[1.0]["half"]), (37, 46, 2.3))


class KT2(unittest.TestCase):
    def test_price_correction(self):
        r = T.retracements(0, 1000, 382, 0, 40, 52)                                  # 618 points in 12 bars
        self.assertEqual((r["pr"], r["tr"]), (0.618, 0.3))
        ch = T.character(r["pr"], r["tr"], P)
        self.assertEqual(ch, T.PRICE)
        self.assertEqual(T.form_guide("zigzag", ch)["status"], PASS)
        self.assertEqual(T.form_guide("flat", ch)["status"], WARN)                    # a mismatch is a WARN, named


class KT3(unittest.TestCase):
    def test_incomplete_forming(self):
        live = T.forming(0, 1000, 750, 0, 40, 46, P)                                 # PR .25 after 6 of 40 bars
        self.assertEqual((live["pr"], live["character"]), (0.25, T.INCOMPLETE))
        self.assertEqual((live["next_window"]["ratio"], round(live["next_window"]["bar"] - 40), live["next_window"]["half"]),
                         (0.382, 15, 4.0))
        self.assertEqual(T.depth_guide(live["pr"], live["tr"], P, forming=True)["status"], "NOT_YET")   # no discard
        sc = {s["character"].split(" (")[0]: s for s in scenarios(0, 1000, None, time=live, policy=P)}
        self.assertGreater(sc["shallow / sideways"]["weight"], sc["deep / sharp"]["weight"])  # sideways kept open
        self.assertTrue(sc["shallow / sideways"]["time_windows"])


class KT4(unittest.TestCase):
    def test_alternation_in_time(self):
        ch2 = T.character(.60, .30, P)
        ch4 = T.character(.25, 1.2, P)
        self.assertEqual((ch2, ch4), (T.PRICE, T.TIME))
        self.assertEqual(T.alternation_guide(ch2, ch4, 6, 24)["status"], PASS)
        self.assertEqual(T.alternation_guide(ch2, ch4, 6, 24)["ratio_4_2"], 4.0)    # reported only
        self.assertEqual(T.alternation_guide(T.PRICE, T.PRICE, 6, 7)["status"], WARN)


class KT5(unittest.TestCase):
    def test_overbalance_shifts_weight_never_discards(self):
        ob = T.overbalance(18, 500, 30, 800)
        self.assertTrue(ob["overbalanced"])
        self.assertIn("larger trend may be changing", ob["warning"])
        base = {"anchors": [(0, 1, 0), (5, 2, 5)], "guides": {"alternation": PASS}, "at_limit": [], "status": PASS}
        plain, _ = raw_weight(base, P)
        over, why = raw_weight({**base, "time": {"overbalanced": True}}, P)
        self.assertAlmostEqual(over, plain * P.overbalance_factor)
        self.assertTrue(why["overbalanced"])
        self.assertFalse(T.overbalance(18, 500, 30, 400)["overbalanced"])           # longer but not larger in price


class KT6(unittest.TestCase):
    def test_degree_break(self):
        br = T.degree_breaks([0, 100, -800], [0, 4, 44], P)                          # 100 pts / 4 bars vs 900 / 40
        self.assertEqual(len(br), 1)
        self.assertIn("degree break", br[0]["warning"])
        self.assertEqual(T.degree_breaks([0, 100, -60], [0, 10, 18], P), [])


class KT7(unittest.TestCase):
    """Bar counts ignore empty x-space: the same candles with a gap between two sessions give the same durations."""

    def test_gap_is_not_a_bar(self):
        prices = [100, 120, 110, 140]
        def bars(gap):
            out, t = [], 0
            for k in range(40):
                t += 1 if k != 20 else gap                                           # a long pause before bar 20
                out.append({"t": t, "open": 100, "high": 150, "low": 90, "close": 120})
            return out
        for gap in (1, 500):
            b = bars(gap)
            count = new_count("impulse", 1, [(b[i]["t"], p, b[i]["t"]) for i, p in zip((0, 10, 15, 30), prices)])
            score(count, b, P)
            self.assertEqual([leg["bars"] for leg in count["time"]["legs"]], [10, 5, 15])


class KT8(unittest.TestCase):
    def test_replay_unchanged_after_bars_are_appended(self):
        from fixtures.ka_bars import bars as ka_bars
        from ew_engine import run
        full = ka_bars()
        cutoff = full[-3]["t"]
        a = run(full[:-2], {"full_engine": False}, cutoff=cutoff)
        b = run(full, {"full_engine": False}, cutoff=cutoff)
        self.assertEqual((a["primary"] or {}).get("time"), (b["primary"] or {}).get("time"))


if __name__ == "__main__":
    unittest.main()
