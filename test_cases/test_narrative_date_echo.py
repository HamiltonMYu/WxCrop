"""An explanation that repeats the user's own dates is kept; any other digit still drops the narrative (2026-10-18)."""
import unittest

from Agents import Crop_Answer_Selections as selections
from Agents import Crop_Answer_Audit as audit

REQ = "What hail crop-loss risk tier did Polk County have on April 12, 2019? Also 2021-05-03 please."


class Echo(unittest.TestCase):
    def test_echoed_dates_are_allowed(self):
        self.assertTrue(selections.narrative_allowed("The viewer does not cover hail, so April 12, 2019 cannot be assessed.", REQ))
        self.assertTrue(selections.narrative_allowed("Nothing for 2021-05-03 either.", REQ))
        self.assertTrue(selections.narrative_allowed("Only hurricane, freeze and drought are covered; 2019 is not special.", REQ))

    def test_other_digits_still_drop_the_narrative(self):
        self.assertFalse(selections.narrative_allowed("April 12, 2019 was tier 2.", REQ))
        self.assertFalse(selections.narrative_allowed("The loss on April 12, 2019 was 12%.", REQ))
        self.assertFalse(selections.narrative_allowed("It was 3 days after April 12, 2019.", REQ))
        self.assertFalse(selections.narrative_allowed("On April 13, 2019 it rained.", REQ))      # a date the user did not type
        self.assertFalse(selections.narrative_allowed("April 12, 2019 had H = 2.5", ""))      # no request text: nothing is an echo

    def test_user_text_joins_only_user_turns(self):
        msgs = [{"role": "user", "content": "A April 1, 2020"}, {"role": "assistant", "content": "reply May 5, 2021"}, {"role": "user", "content": "B"}]
        self.assertEqual(audit._user_text(msgs), "A April 1, 2020 B")


if __name__ == "__main__":
    unittest.main()
