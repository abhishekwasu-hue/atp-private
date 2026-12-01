"""P2 Elliott corrections, each tied to the owner's book (Visual Guide = VG, Sanden = SAN)."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))

from waves import Result, validate
from advance_plans import projections
from analyze import anchor_momentum


class RulesAndGuidelines(unittest.TestCase):
    def test_diagonal_overlap_is_a_guideline(self):           # VG p.265 "almost always"
        c = validate("leading",[0,10,4,13,11,15],position="1")
        self.assertEqual(c.guidelines["wave_4_overlaps_wave_1"],"DEVIATES")
        self.assertNotEqual(c.status,Result.FAIL)
        self.assertEqual(validate("leading",[0,10,4,13,9,15],position="1").guidelines["wave_4_overlaps_wave_1"],"MET")

    def test_flat_b_ninety_percent_is_a_guideline(self):      # VG p.267 "usually"
        shallow = validate("flat",[0,-10,-4,-12])
        self.assertEqual(shallow.guidelines["flat_B_at_least_flat_min"],"DEVIATES")
        self.assertNotEqual(shallow.status,Result.FAIL)
        self.assertEqual(validate("flat",[0,-10,-.5,-12]).guidelines["flat_B_at_least_flat_min"],"MET")

    def test_zigzag_b_limit_stays_a_rule(self):                 # VG p.267 "can never"
        self.assertEqual(validate("zigzag",[0,-10,1,-12]).rules["B_retracement"],Result.FAIL)

    def test_flat_a_b_never_triangles(self):                    # VG p.267
        c = validate("flat",[0,-10,-.5,-12],forms=["zigzag","contracting_triangle","impulse"])
        self.assertEqual(c.rules["A_B_not_triangles"],Result.FAIL)

    def test_barrier_is_a_horizontal_b_d_line(self):            # VG p.270
        self.assertEqual(validate("triangle",[0,10,2,8,2.1,6.5],position="4").pattern,"barrier_triangle")
        self.assertEqual(validate("triangle",[0,10,2,10,5,10],position="4").pattern,"contracting_triangle")

    def test_double_zigzag_x_not_beyond_w_start(self):          # VG p.73
        self.assertEqual(validate("double_zigzag",[0,10,-1,15]).rules["X_not_beyond_W_start"],Result.FAIL)
        self.assertEqual(validate("double_zigzag",[0,10,4,15]).rules["X_not_beyond_W_start"],Result.PASS)

    def test_truncated_c_is_flagged_not_failed(self):           # VG p.267
        done = validate("zigzag",[0,-10,-4,-9],complete=True)
        self.assertEqual(done.guidelines["C_beyond_A_end"],"DEVIATES")
        self.assertEqual(validate("zigzag",[0,-10,-4,-9]).guidelines["C_beyond_A_end"],"NOT_YET")

    def test_live_wave_5_cap_when_wave_3_shorter(self):         # VG p.32 + rule 2
        self.assertEqual(validate("impulse",[0,10,4,12,11,20]).rules["wave_3_not_shortest"],Result.FAIL)
        self.assertNotIn("wave_3_not_shortest",validate("impulse",[0,10,4,12,11,18]).rules)

    def test_b_band_by_form(self):                              # VG p.272 Figure A.21
        self.assertEqual(validate("zigzag",[0,-10,-4,-12],forms=["impulse","zigzag","impulse"])
                         .guidelines["B_band_for_form"],"MET")
        self.assertEqual(validate("zigzag",[0,-10,-4,-12],forms=["impulse","triangle","impulse"])
                         .guidelines["B_band_for_form"],"DEVIATES")


class BookProjections(unittest.TestCase):
    impulse = {"pattern":"impulse","status":"PENDING","anchors":[(1,0.),(2,10.),(3,4.),(4,12.),(5,11.)]}

    def levels(self, count, **where):
        return [l for l in projections(count,"15m") if all(l[k]==v for k,v in where.items())]

    def test_wave_5_by_source_never_merged(self):
        vg = {l["ratio"]:l["price"] for l in self.levels(self.impulse,wave_role="5",measurement="EXTENSION_VG_NET_1_3")}
        san = {l["ratio"]:l["price"] for l in self.levels(self.impulse,wave_role="5",measurement="EXTENSION_SAN_WAVE_1")}
        self.assertAlmostEqual(vg[.618],11+.618*12)            # VG p.272: net distance 1-3
        self.assertAlmostEqual(vg[.382],11+.382*12)
        self.assertAlmostEqual(san[1],11+10)                    # SAN p31: = wave 1
        self.assertFalse(self.levels(self.impulse,wave_role="5",measurement="EXTENSION"))

    def test_wave_5_cap_and_wave_4_invalidation(self):
        five = self.levels(self.impulse,wave_role="5")[0]
        self.assertAlmostEqual(five["wave_5_cap"],19)           # w3 (8) < w1 (10): 11 + 8
        four = self.levels(self.impulse,wave_role="4")[0]
        self.assertEqual((four["count_invalidation"],four["invalidation_scope"]),(10.,"WAVE_RULE_REFERENCE"))

    def test_zigzag_and_flat_variants(self):
        zig = {"pattern":"zigzag","status":"PENDING","anchors":[(1,100.),(2,90.),(3,96.),(4,88.)]}
        past = self.levels(zig,measurement="PAST_A")[0]
        self.assertAlmostEqual(past["price"],90-.618*10)       # VG p.273
        flat = dict(zig,pattern="flat_family_subtype_provisional")
        b = {l["ratio"]:l["price"] for l in self.levels(flat,measurement="EXPANDED_FLAT_B")}
        self.assertAlmostEqual(b[1.236],90+12.36)               # VG p.274
        self.assertAlmostEqual(b[1.382],90+13.82)


class AnchorMomentum(unittest.TestCase):
    def test_rsi_at_matched_anchors_is_evidence_only(self):
        count = {"anchors":[[1,100,2],[3,90,4],[5,96,6],[7,88,8]]}
        self.assertEqual(anchor_momentum(count,{3:30,7:38})["status"],"DIVERGENCE")
        self.assertEqual(anchor_momentum(count,{3:38,7:30})["status"],"NO_DIVERGENCE")
        self.assertEqual(anchor_momentum(count,{3:38})["status"],"UNAVAILABLE")


if __name__=="__main__":
    unittest.main()
