"""TG-GRADE (order 14) T2: the owner's case as a private answer key (K-TG-GRADE in trade-data; skipped without it).
Checks, never a count to copy: the daily forming wave carries "?" while its sub-count forms (F4); the 1h and 15m labels
of the forming wave sit on one pivot set (F3); the area of record comes from the forming correction near price, the
daily area is context (F7); wave 5 = wave 1 from the low so far is shown as a target (B9 / D6); no zone is taller
than its base (F9); every plan field is present (F8)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import ew_chart_reading as CR  # noqa: E402
import private_keys  # noqa: E402

KEY = private_keys.load("K-TG-GRADE")


@unittest.skipIf(KEY is None, private_keys.REASON)
class OwnerCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from ohlc_pipeline import ZONE_POLICY
        req = KEY["request"]
        frames = {**(req.get("context") or {}), **req["ohlc"]}          # the daily rides in the context frames
        data = {"instrument": req.get("instrument") or "NIFTY", "zone_policy": {tf: dict(ZONE_POLICY) for tf in frames},
                "grade_settings": {"typical_move_points": "100-200", "horizon_sessions": 2}}
        cls.read = CR.readings(frames, data, cutoff=int(req["as_of"]))
        cls.grade = next(r["grade"] for r in cls.read.values() if isinstance(r, dict) and r.get("grade"))

    def test_f4_the_daily_forming_wave_carries_a_question_mark(self):
        daily = self.read["1D"]
        self.assertEqual(daily["move_points"][-1]["label"], KEY["expect"]["daily_forming_label"])

    def test_f3_one_pivot_set_for_the_forming_wave(self):
        def ids(tf):
            return {x["label"].rstrip("?"): x.get("pivot_id") for x in self.read[tf]["labels"] if x.get("degree") == 1}
        h, m = ids("1H"), ids("15m")
        for label in KEY["expect"]["shared_labels"]:
            self.assertIn(label, h)
            self.assertEqual(h[label], m.get(label), label)

    def test_f7_the_area_of_record_is_near_price_and_the_daily_area_is_context(self):
        plan = self.grade["plan"]
        last = float(KEY["request"]["ohlc"]["15m"][-1]["close"])
        area, ctx = plan["area"], plan["context_area"]
        self.assertIsNotNone(area)
        self.assertIsNotNone(ctx)
        self.assertLess(min(abs(last - area["low"]), abs(last - area["high"])),
                        min(abs(last - ctx["low"]), abs(last - ctx["high"])))

    def test_b9_wave_5_equals_wave_1_from_the_low_is_a_target(self):
        plan = self.grade["plan"]
        want, tol = KEY["expect"]["wave5_equals_wave1_near"], KEY["expect"]["near_tolerance"]
        targets = [plan.get(k) for k in ("t1", "t2", "t3")] + [c.get("t1") for c in plan.get("cases") or []]
        self.assertTrue(any(t and t["formula"] == "5 = 1" and abs(t["price"] - want) <= tol for t in targets), targets)

    def test_f9_no_zone_is_taller_than_its_base(self):
        for tf, zs in self.grade["zones"].items():
            for z in zs:
                self.assertLessEqual(z["height"], z["base_height"] + 1e-6, tf)

    def test_f8_every_plan_field_is_present(self):
        plan = self.grade["plan"]
        for k in ("side", "area", "trigger", "entry", "sl", "t1", "t2", "horizon_verdict", "state", "option"):
            self.assertTrue(plan.get(k), k)
        self.assertIn(plan["state"], ("WATCH", "ARMED", "READY", "IN TRADE", "DONE", "VOID"))
        self.assertTrue(self.grade["tree_line"])
        self.assertIn(self.grade["review"]["result"].split(" ")[0], ("PASS", "UNVERIFIED") + tuple(str(n) for n in range(1, 20)))
