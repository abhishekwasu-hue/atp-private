"""P3a zone-formation options (MK, SD24); all off by default so the old method is unchanged."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))

from market import Bar, zone_candidates

BARS = [Bar(1,110,111,104,105),Bar(2,105,106,99,100),
        Bar(3,100,100.6,96,96.4),                                              # leg-in: a drop, body 78% of range
        Bar(4,96.5,97.2,96.2,96.8),Bar(5,96.8,97.3,96.3,96.6),Bar(6,96.6,97.1,96.1,96.9),   # three NRC base candles
        Bar(7,97,103,96.9,102.8),                                              # explosive rally (leg-out)
        Bar(8,102.8,103.5,96.9,103.2),                                         # touches the zone
        Bar(9,103.2,104,101,103.8)]                                            # first close not touching it
POLICY = dict(atr_period=2,base_body=.5,base_width_atr=1,departure_atr=1,departure_body=.6,plotting="full_range")


def zones(**options):
    return [(z.low,z.high,z.base,z.leg_in,z.confirmed) for z in zone_candidates(BARS,**POLICY,**options)]


class ZoneFormation(unittest.TestCase):
    def test_default_is_the_single_base_method(self):
        # The old method: one base candle, and the candle before it counts as the leg-in.
        self.assertEqual(zones(),[(96.1,97.1,(6,),5,7)])

    def test_multi_candle_base(self):                       # MK p30-31: "less than six" base candles
        self.assertEqual(zones(max_base_candles=3),[(96.1,97.3,(4,5,6),3,7)])
        self.assertEqual(zones(max_base_candles=5),zones(max_base_candles=3))   # one run only, never merged
        with self.assertRaises(ValueError):
            zones(max_base_candles=6)

    def test_leg_in_must_be_a_leg_candle(self):             # MK p13 (ERC >= 75% "ideally"), p21
        self.assertEqual(len(zones(max_base_candles=3,leg_in_body=.75)),1)
        self.assertEqual(zones(max_base_candles=3,leg_in_body=.9),[])

    def test_valid_after_a_close_not_touching(self):        # SD24 p8
        self.assertEqual(zones(max_base_candles=3,validity_close=True),[(96.1,97.3,(4,5,6),3,9)])
        self.assertEqual([z for z in zone_candidates(BARS[:8],**POLICY,max_base_candles=3,validity_close=True)],[])


if __name__=="__main__":
    unittest.main()


class OwnerDefaults(unittest.TestCase):
    def test_bundled_policy_uses_the_owners_choices(self):   # owner "A", 1 Dec
        from ohlc_pipeline import OWNER_ZONE_CHOICES, ZONE_POLICY
        self.assertEqual((ZONE_POLICY["max_base_candles"],ZONE_POLICY["validity_close"]),(5,True))
        self.assertNotIn("leg_in_body",ZONE_POLICY)               # pending his look at the 50% replay
        self.assertEqual(ZONE_POLICY["spring_window_bars"],6)        # owner "Defaults 6 candle"
        self.assertIs(ZONE_POLICY["spring_reactivates"],False)       # pending his decision
        self.assertEqual(OWNER_ZONE_CHOICES,("max_base_candles","validity_close","spring_window_bars"))
