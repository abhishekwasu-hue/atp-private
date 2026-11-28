from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))

from analyze import analyze
from signals import scan, to_signal, validate_signals


class TradeSignals(unittest.TestCase):
    def test_profiles_and_unavailable_inputs(self):
        report = validate_signals(scan({"instrument":"NIFTY","as_of":10},analyze))
        self.assertEqual(len(report),5)
        self.assertTrue(all(not s["execution_eligible"] and s["broker_position"] is None for s in report))

    def test_id_lifecycle_expiry_and_risk(self):
        zone = {"low":90,"high":100}
        plan = {"side":1,"entry":105,"trigger":103,"retest":103,"structural_stop":90,
                "targets":[{"price":135,"reward_risk":2}]}
        data = {"instrument_type":"SPOT","setup":{"visit":2,"expires_at":8},
                "minimum_reward_risk":2,"ohlc":{"5m":[{"t":2,"low":95,"high":101}]}}
        result = {"instrument":"NIFTY","exchange":"NSE","as_of":6,"profile":("1H","15m","5m"),
                  "trade_plan":plan,"support":zone,"status":"SETUP_CONFIRMED","a1":True,
                  "evidence":{"trigger_break_at":3,"5m":{},"15m":{},"1H":{}},"retest_at":5}
        live = to_signal(data,result,"INTRADAY")
        expired = to_signal(data,result|{"as_of":8},"INTRADAY")
        validate_signals([live,expired])
        self.assertEqual(live["signal_id"],expired["signal_id"])
        self.assertEqual(live["status"],"ENTRY_CONFIRMED")
        self.assertEqual(live["grade"],"A1")
        self.assertEqual(expired["status"],"EXPIRED")
        self.assertFalse(live["execution_eligible"])
        self.assertIn("WAITING_FOR_RETEST",live["lifecycle"])
        self.assertEqual(live["risk_points"],15)
