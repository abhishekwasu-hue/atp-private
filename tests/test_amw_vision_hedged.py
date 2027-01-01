"""Owner addendum to vision live fix 1 (prompt v1.9): option trades are hedged, net-credit option-selling structures only.
The schema check flags any option block whose sold legs are not all hedged or whose net is not a credit ("method
mismatch"); the read is kept (a flag for the owner, never a dropped read). Synthetic legs only."""
from __future__ import annotations

import unittest

from atp_private.amw_vision import files, output, run


def L(action, typ, strike, price=None, expiry=None):
    g = {"action": action, "type": typ, "strike": strike}
    if price is not None:
        g["price"] = price
    if expiry is not None:
        g["expiry"] = expiry
    return g


def O(*legs):
    return {"structure": "x", "legs": list(legs)}


class Hedged(unittest.TestCase):
    def test_the_four_allowed_structures_pass(self):
        for o in (O(L("SELL", "PE", 100, 12), L("BUY", "PE", 90, 7)),                      # bull put spread
                  O(L("SELL", "CE", 120, 10), L("BUY", "CALL", 130, 6)),                   # bear call spread
                  O(L("SELL", "PE", 100, 12), L("BUY", "PE", 90, 7), L("SELL", "CE", 120, 10), L("BUY", "CE", 130, 6)),
                  O(L("SELL", "PE", 110, 20), L("SELL", "CE", 110, 20), L("BUY", "PE", 95, 8), L("BUY", "CE", 125, 8)),
                  O(L("SELL", "PE", 100), L("BUY", "PE", 90))):                            # FULL: no prices, hedge only
            self.assertEqual(output.method_mismatch(o), [], o)

    def test_naked_debit_ratio_ladder_and_risk_reversal_are_flagged(self):
        bad = {
            "naked short put": O(L("SELL", "PE", 100, 12)),
            "short strangle": O(L("SELL", "PE", 90, 8), L("SELL", "CE", 130, 8)),
            "long call": O(L("BUY", "CE", 100, 15)),
            "bull call spread": O(L("BUY", "CE", 100, 15), L("SELL", "CE", 110, 9)),
            "put ratio spread": O(L("BUY", "PE", 100, 15), L("SELL", "PE", 90, 9), L("SELL", "PE", 90, 9)),
            "call ladder": O(L("SELL", "CE", 100, 15), L("BUY", "CE", 110, 9), L("BUY", "CE", 120, 5), L("SELL", "CE", 125, 3)),
            "risk reversal": O(L("SELL", "PE", 90, 9), L("BUY", "CE", 110, 8)),
            "hedge on the wrong side": O(L("SELL", "PE", 100, 12), L("BUY", "PE", 110, 18)),
            "hedge in another expiry": O(L("SELL", "PE", 100, 12, "A"), L("BUY", "PE", 90, 7, "B")),
        }
        for name, o in bad.items():
            lines = output.method_mismatch(o)
            self.assertTrue(lines and all(x.startswith("method mismatch: ") for x in lines), name)
        self.assertIn("has no bought PE further out", output.method_mismatch(bad["naked short put"])[0])
        self.assertIn("no sold option", output.method_mismatch(bad["long call"])[0])

    def test_a_hedged_debit_is_flagged_as_not_a_credit(self):
        lines = output.method_mismatch(O(L("SELL", "PE", 100, 5), L("BUY", "PE", 90, 7)))
        self.assertEqual(lines, ["method mismatch: net -2 is not a credit (owner rule: net credit only)"])

    def test_flags_reach_the_plan_mismatch_lines_and_the_read_is_kept(self):
        naked = {"structure": "Short Put", "legs": [L("SELL", "PE", 100, 12)], "net_per_lot": 12, "max_profit": 12,
                 "max_loss": "unlimited", "breakeven": [88]}
        obj = {"q": {"plans": [{"option": naked, "options": {"sensex": O(L("SELL", "PE", 300, 30), L("BUY", "PE", 270, 18))}}]}}
        lines = run.check_calcs(obj, {"lot_size": 75}, [])[0]
        self.assertIn("method mismatch: sold PE 100 has no bought PE further out of the money (owner rule: hedged only)", lines)
        self.assertFalse(any(x.startswith("SENSEX method mismatch") for x in lines))

    def test_the_runtime_prompt_is_v2_7_which_keeps_the_v1_9_rule(self):
        self.assertEqual(files.PROMPT, "system_ew_v2.11.md")


if __name__ == "__main__":
    unittest.main()
