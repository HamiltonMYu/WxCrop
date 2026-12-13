"""Second answer stage: the rewritten text replaces the assembled answer only when its numbers, dates, counties, tables and bold values are those of the assembled answer."""
import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from Agents import Crop_Answer_Final as final

ASSEMBLED = ('Manatee County, 2024-10-09: hurricane hazard index **H = 7.627**, tier **severe**: 81% of county-months at this level had insured weather losses.\n\n'
             '| Crop group | Expected loss |\n|---|---:|\n| citrus | **12.3%** |\n\n'
             'Incomplete requested outputs:\n- A strawberry loss is unavailable because the loss model does not cover strawberries.')
ASK = 'What is the expected loss to strawberries in Manatee County from the hurricane on October 9, 2024?'
GOOD = ('A strawberry loss cannot be given, because the loss model does not cover strawberries. On October 9, 2024 the hurricane hazard index of Manatee County was **H = 7.627**, '
        'tier **severe**: 81% of county-months at this level had insured weather losses.\n\n| Crop group | Expected loss |\n|---|---:|\n| citrus | **12.3%** |')


class Host:
    def __init__(self, answer, finish='stop'):
        self.answer, self.finish, self.calls = answer, finish, []

    def _create_model_completion(self, client, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(choices=[SimpleNamespace(finish_reason=self.finish, message=SimpleNamespace(content=json.dumps({'answer': self.answer})))])


class FinalStageTests(unittest.TestCase):
    def test_the_stage_is_on_unless_switched_off(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop('CROP_ANSWER_STAGE2', None)
            self.assertTrue(final.enabled())
        with patch.dict(os.environ, {'CROP_ANSWER_STAGE2': '0'}):
            self.assertFalse(final.enabled())

    def test_a_faithful_rewrite_passes(self):
        self.assertEqual(final.problems(GOOD, ASSEMBLED, ASK), [])

    def test_changed_content_is_found(self):
        find = lambda text: ' '.join(final.problems(text, ASSEMBLED, ASK))
        self.assertIn('number_not_in_answer', find(GOOD.replace('7.627', '7.63')))          # rounded
        self.assertIn('number_not_in_answer', find(GOOD + ' That is 2 tiers above baseline.'))  # a number of its own
        self.assertIn('date_not_in_answer', find(GOOD.replace('October 9, 2024', 'October 10, 2024')))
        self.assertIn('county_not_in_answer', find(GOOD.replace('Manatee County', 'Sarasota County')))
        self.assertIn('table_changed', find(GOOD.replace('| citrus | **12.3%** |', '| citrus | 12.3% |')))
        self.assertIn('bold_value_missing', find(GOOD.replace('tier **severe**', 'a high tier')))
        self.assertIn('bold_value_missing', find(GOOD.replace('**H = 7.627**, ', '')))
        self.assertEqual(final.problems('', ASSEMBLED, ASK), ['empty_or_code'])

    def test_compose_keeps_the_assembled_answer_unless_the_rewrite_passes(self):
        closing = 'Would you like the expected loss for one crop group instead?'
        host = Host(GOOD)
        text, status = final.compose(host, None, 'm', ASK, ASSEMBLED + '\n\n' + closing, closing)
        self.assertEqual(status, 'rewritten'); self.assertEqual(text, GOOD + '\n\n' + closing)
        sent = json.loads(host.calls[0]['messages'][1]['content'])
        self.assertEqual(sent['verified_answer'], ASSEMBLED); self.assertEqual(sent['request'], ASK)      # the closing question is not given to the model
        text, status = final.compose(Host(GOOD.replace('7.627', '7.6')), None, 'm', ASK, ASSEMBLED)
        self.assertEqual(text, ASSEMBLED); self.assertTrue(status.startswith('rejected:number_not_in_answer'))
        text, status = final.compose(Host(GOOD, finish='length'), None, 'm', ASK, ASSEMBLED)
        self.assertEqual((text, status), (ASSEMBLED, 'incomplete'))


if __name__ == '__main__':
    unittest.main()
