"""Order 8 answer keys K-E4 / K-E6 driven through the engine functions (ew_readings.run, ew_matrix.correction_matrix).
The key values are private: read from the trade-data checkout (AMW_TRADE_DATA, fixtures/amw_keys/K-EWP.json); every test
skips without it. The same rules run on made-up numbers in test_ew_p58_final.py."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
sys.path.insert(0, os.path.dirname(__file__))

import ew_ewp as E  # noqa: E402
import ew_readings as RD  # noqa: E402
from ew_matrix import correction_matrix  # noqa: E402
from ew_types import LOW, Policy  # noqa: E402
from private_keys import REASON, load  # noqa: E402
from test_ew_prompt6_gaps import _swings, path  # noqa: E402

KEY = load("K-EWP")
K = (KEY or {}).get("keys", {})
# Inner pivots of the legs the key gives only by their ends: fixed made-up fractions of each leg (a five, a five, a three).
FIVE_UP = (0, 1 / 3, 5 / 24, 2 / 3, 13 / 24, 1)
FIVE_DOWN = (0, .3, .16, .8, .6, 1)
THREE = (.4, .2, .64, .5)


@unittest.skipUnless(KEY, REASON)
class KE4Engine(unittest.TestCase):
    def test_ke4_engine_labels(self):
        k = K["K-E4"]
        s, e = k["impulse"]
        f = k["fall"][1]
        piv = [s + (e - s) * x for x in FIVE_UP] + [e - (e - f) * x for x in FIVE_DOWN[1:]] + \
              [f + (e - f) * x for x in THREE]
        am = RD.run(path(piv), Policy())["after_motive"]
        self.assertEqual([am["five"]["label"], am["three"]["label"]], k["expected"]["labels"])
        self.assertEqual(am["correction_complete"], k["expected"]["correction_complete"])
        self.assertEqual((am["five"]["prices"][0], am["five"]["prices"][-1]), (float(e), float(f)))


@unittest.skipUnless(KEY, REASON)
class KE6Engine(unittest.TestCase):
    def test_ke6_matrix_depth_from_the_orthodox_top(self):
        k = K["K-E6"]
        s, top = k["impulse"]
        fl = k["flat"]
        sw = _swings([s, top, fl["A"], fl["B"], fl["C"]], first=LOW)
        got = correction_matrix(sw, 1, 4, "4", Policy(), prior=(float(s), float(top)), prior_idx=(0, 1))
        self.assertEqual({r["depth"] for r in got["rows"]}, {k["expected"]["depth"]})
        t = k["truncated"]
        trunc = {"anchors": [(0, s), (1, s + 20), (2, s + 10), (3, t["w3_end"]), (4, t["w3_end"] - 10), (5, t["w5_end"])]}
        self.assertEqual(E.measure_point(trunc, 1)[1], t["measure_from"])


if __name__ == "__main__":
    unittest.main()
