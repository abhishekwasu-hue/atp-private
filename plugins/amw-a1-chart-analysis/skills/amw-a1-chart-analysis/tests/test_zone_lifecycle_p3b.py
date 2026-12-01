"""P3b broken-zone states (owner decisions 1 Dec): spring within 6 bars, flip on the first return, else dead."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))

from market import Bar, Zone, zone_state

DEMAND = Zone(side=1,low=100,high=102,formed=1,confirmed=2,pattern="DBR",plotting="full_range")


def bars(*closes, start=3):
    """Each bar: open = previous close (first opens at 103), a 0.3 wick both sides."""
    out, prev = [], 103.0
    for i,c in enumerate(closes):
        out.append(Bar(start+i,prev,max(prev,c)+.3,min(prev,c)-.3,c)); prev = c
    return out


class BrokenZoneStates(unittest.TestCase):
    def test_spring_closes_back_inside_within_the_window(self):
        s = zone_state(DEMAND,bars(101.5,99,98.5,98,100.6,103),6,spring_reactivates=True)
        self.assertEqual(s["state"],"SPRING")
        self.assertTrue(s["active"])
        self.assertEqual(s["springs"],[{"violated_at":4,"spring_at":7}])

    def test_spring_as_a_flag_only_keeps_the_zone_broken(self):
        s = zone_state(DEMAND,bars(101.5,99,98.5,98,100.6,103),6)          # default until the owner decides
        self.assertEqual(s["springs"],[{"violated_at":4,"spring_at":7}])
        self.assertFalse(s["active"])

    def test_back_inside_after_the_window_is_not_a_spring(self):
        s = zone_state(DEMAND,bars(101.5,99,98,97,96,95,94,93,96,100.5),6)
        self.assertEqual(s["state"],"BROKEN_DEAD")             # first return closed back above the distal edge
        self.assertFalse(s["active"])

    def test_flip_on_the_first_return(self):
        # Breaks, stays out beyond 6 bars, returns and closes back below the distal edge with a bearish body.
        out = bars(101.5,99,98,97,96,95,94,93)                               # t3..t10; violation at t4
        out += [Bar(11,93,99.0,92.8,98.8),                                    # rises, does not reach the zone
                Bar(12,99.9,100.4,98.9,99.1)]                                 # first return: touches, bearish close below 100
        s = zone_state(DEMAND,out,6)
        self.assertEqual(s["state"],"ROLE_REVERSAL_CONFIRMED")
        self.assertEqual(s["reversal_at"],12)

    def test_waiting_for_the_first_return(self):
        self.assertEqual(zone_state(DEMAND,bars(101.5,99,98,97,96,95,94,93,92),6)["state"],"ROLE_REVERSAL_CANDIDATE")

    def test_without_a_window_the_old_states_are_unchanged(self):
        s = zone_state(DEMAND,bars(101.5,99,98.5,98,100.6,103))
        self.assertEqual((s["state"],s["active"]),("ROLE_REVERSAL_CANDIDATE",False))
        self.assertNotIn("springs",s)


if __name__=="__main__":
    unittest.main()
