"""P1 owner-rule fixes: no unstated R:R filter (C.3), no session framing (C.4), labelled settings."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))

from market import Bar, Pivot
from signals import to_signal
from technical import qualify_watch, structural_models


class NoUnstatedRewardRiskFilter(unittest.TestCase):
    watch = {"side":1,"trigger":100.0,"stop":90.0}
    opposing = [{"side":-1,"low":103.0,"high":106.0}]

    def test_unset_minimum_reports_but_never_rejects(self):
        q = qualify_watch(self.watch,self.opposing,None,.05)
        self.assertEqual(q["quality"],"CONDITIONAL")
        self.assertAlmostEqual(q["targets"][0]["reward_risk"],.3)
        self.assertIn("not filtered",q["quality_reason"])

    def test_users_own_minimum_is_applied(self):
        self.assertEqual(qualify_watch(self.watch,self.opposing,1.5,.05)["quality"],"REJECTED")
        self.assertEqual(qualify_watch(self.watch,self.opposing,.25,.05)["quality"],"CONDITIONAL")

    def test_no_opposing_zone_ahead_is_a_stop_loss_trade(self):
        # Owner decision (1 Dec): "Trade ghyaycha with stop loss" - not rejected, no target.
        for minimum in (None,1.5):
            q = qualify_watch(self.watch,[],minimum,.05)
            self.assertEqual((q["quality"],q["targets"],q["stop"]),("CONDITIONAL",[],90.0))
            self.assertIn("stop-loss trade",q["quality_reason"])
        inside = qualify_watch(self.watch,[{"side":-1,"low":99.0,"high":101.0}],None,.05)
        self.assertEqual(inside["quality"],"REJECTED")             # trigger inside an opposing zone

    def test_signal_gate_not_set_does_not_block(self):
        result = {"instrument":"X","profile":("1H","15m","5m"),"as_of":None,"screenshot":True,"bias":"NEUTRAL"}
        signal = to_signal({},result,"INTRADAY")
        self.assertEqual(signal["risk_gates"]["minimum_reward_risk"],"NOT_SET")
        self.assertFalse(any("reward/risk" in r for r in signal["blocking_reasons"]))
        configured = to_signal({"minimum_reward_risk":2},result,"INTRADAY")
        self.assertIs(configured["risk_gates"]["minimum_reward_risk"],False)
        self.assertTrue(any("reward/risk" in r for r in configured["blocking_reasons"]))


class A1WithoutOpposingZone(unittest.TestCase):
    def test_open_room_passes_the_clearance_gate_but_missing_evidence_waits(self):
        from market import Zone, pullback
        from waves import Result
        zone = Zone(side=1,low=95,high=97,formed=60,confirmed=120,pattern="DBR",plotting="full_range")
        bars = [Bar(180,98,98.5,96,96.5),Bar(240,96.5,101,96.4,100.8),Bar(300,100.2,101,99.5,100.7)]   # retest: touches 100, bullish close above
        kwargs = dict(context=Result.PASS,shift=Result.PASS,count_conflict=False,minimum=0,
                      indicator_gate=Result.PASS,shift_times={240})
        self.assertEqual(pullback(bars,1,zone,100,180,clearance=float("inf"),**kwargs)[0],"SETUP_CONFIRMED")
        self.assertEqual(pullback(bars,1,zone,100,180,clearance=None,**kwargs)[0],"WAIT")


class ContinuousChartModels(unittest.TestCase):
    """A break near the end of one session must still be read after the next session opens."""

    def setUp(self):
        base = 1_000_000
        closes = [100,98,95,97,101,104,106,107,108,108.5,109,109.5]
        self.bars = [Bar(base+60*(i+1),c-.5,c+.5,c-.5,c) for i,c in enumerate(closes)]
        low = Pivot(self.bars[2].t,self.bars[4].t,94.5,-1)
        high = Pivot(self.bars[0].t,self.bars[2].t,105.0,1)
        self.broken = self.bars[6].t        # close 106 > 105: closed break
        self.frame = {"internal":{"events":[("BOS",self.broken,high)],"swings":[("HH",high),("HL",low)]},
                      "zones":[],"liquidity":{"sweeps":[]}}
        # Old behaviour: a "session" that ended right after the break.
        self.sessions = [(base,self.bars[7].t),(self.bars[7].t,self.bars[-1].t)]

    def models(self, **settings):
        return structural_models(self.bars,self.frame,[],None,self.sessions,self.bars[-1].t,None,"BULLISH",**settings)

    def test_break_in_the_previous_session_is_still_read(self):
        models = self.models()
        self.assertEqual([(m["model"],m["broken_at"]) for m in models],[("BOS_RETEST",self.broken)])
        self.assertIsNone(models[0]["expiry"])
        self.assertNotEqual(models[0]["status"],"EXPIRED")

    def test_expiry_only_from_the_users_bar_count(self):
        model = self.models(expiry_bars=3)[0]
        self.assertEqual(model["expiry"],self.bars[9].t)
        self.assertEqual(model["status"],"EXPIRED")
        self.assertEqual(self.models(lookback_bars=4),[])
        with self.assertRaises(ValueError):
            self.models(expiry_bars=0)


if __name__=="__main__":
    unittest.main()
