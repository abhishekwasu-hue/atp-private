"""Owner 10 Dec ("Ho", prompt v2.6): the WAIT's own trigger as a watched price level (decision.trigger_level)."""
import unittest

from atp_private.amw_vision import files, live


def answer(action="WAIT", t=None):
    return {"decision": {"action": action, "ready_condition": "a 5m close above 25,777.30", "trigger_level": t}, "q": {"plans": []}}


class Trigger(unittest.TestCase):
    def test_prompt_is_v2_7(self):
        self.assertEqual(files.PROMPT, "system_ew_v2.11.md")

    def test_the_wait_trigger_is_read_as_given(self):
        self.assertEqual(live.trigger_of(answer(t={"price": "25,777.30", "close": "above"})), {"price": 25777.3, "close": "above"})
        self.assertEqual(live.plan_levels(answer(t={"price": 25700, "close": "Below"}))["trigger"], {"price": 25700.0, "close": "below"})

    def test_nothing_is_guessed(self):
        for a in (answer(), answer(t={"price": 1.0}), answer(t={"price": None, "close": "above"}), answer(t="25777"),
                  answer("TRADE_NOW", {"price": 1.0, "close": "above"}), {}, None):
            self.assertIsNone(live.trigger_of(a))


if __name__ == "__main__":
    unittest.main()
