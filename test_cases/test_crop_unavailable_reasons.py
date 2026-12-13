"""When requested outputs are listed as unavailable, the host adds the tools' own reasons (the model's free-text explanation is dropped if it contains numbers)."""
import unittest

from Agents import Crop_Answer_Selections as answer
from Agents import Crop_Chat_Agent as crop
from Agents.Geospatial_Loss_Reporting_Agent import assess_storm_risk_live

SOURCE = {'fsaid_dataset': 'Fixture FSAID', 'fsaid_base_year': 2022, 'fsaid_artifact_sha256': 'fixture-digest'}


def failed(tool, message, ident='evidence_1'):
    return {'id': ident, 'tool': tool, 'args': {'x': 1}, 'result': {'error': message}, 'error': message}


class FailureReasons(unittest.TestCase):
    def test_reasons_are_distinct_deduplicated_and_bounded(self):
        repeated = 'range check failed: E(1); E(1); E(1); E(2)'
        out = answer.failure_reasons([failed('tool_a', repeated), failed('tool_a', repeated, 'evidence_2'), failed('tool_b', 'other problem', 'evidence_3'), {'id': 'e4', 'tool': 'ok', 'result': {}, 'error': None}])
        self.assertEqual(out, ['tool_a: range check failed: E(1); E(2)', 'tool_b: other problem'])
        many = [failed(f't{i}', f'problem {i}', f'e{i}') for i in range(8)]
        self.assertEqual(len(answer.failure_reasons(many)), 3)
        self.assertEqual(len(answer.failure_reasons([failed('t', 'x' * 900)])[0]), len('t: ') + 280)

    def test_a_tool_sentence_is_the_reason_and_its_error_code_is_not(self):
        packet = {'id': 'evidence_1', 'tool': 'get_weather', 'args': {'date': '2031-01-01'}, 'error': 'weather_unavailable',
                  'result': {'error': 'weather_unavailable', 'message': 'Forecast dates must be today or within the next seven UTC calendar days'}}
        self.assertEqual(answer.failure_reasons([packet]), ['get_weather: Forecast dates must be today or within the next seven UTC calendar days'])
        self.assertEqual(answer.failure_reasons([failed('tool_a', 'plain message')]), ['tool_a: plain message'])

    def test_materialize_attaches_tool_reasons_only_when_something_is_unavailable(self):
        packet = failed('any_tool', 'the requested period is outside the data range')
        _, reply, _ = answer.materialize(crop, {'selection_ids': [], 'narrative': '', 'unavailable': ['the requested value']}, [packet], SOURCE)
        self.assertIn('Incomplete requested outputs', reply); self.assertIn('Reason reported by the tools', reply); self.assertIn('outside the data range', reply)
        _, reply2, _ = answer.materialize(crop, {'selection_ids': [], 'narrative': 'Nothing to report.', 'unavailable': []}, [packet], SOURCE)
        self.assertNotIn('Reason reported', reply2)
        _, reply3, _ = answer.materialize(crop, {'selection_ids': [], 'narrative': '', 'unavailable': ['the requested value']}, [], SOURCE)
        self.assertNotIn('Reason reported', reply3)

    def test_what_was_asked_and_cannot_be_given_opens_the_answer(self):
        from Agents import Crop_Tool_Selections as views
        from Agents.Geospatial_Loss_Reporting_Agent import assess_storm_risk
        src = {'fsaid_dataset': 'FSAID VII', 'fsaid_base_year': 2018, 'fsaid_source_selection': {'source_id': 'fsaid7', 'version': 'FSAID VII', 'base_year': 2018}}
        storm = {'id': 'evidence_1', 'tool': 'storm_assessment', 'args': {'county': 'Manatee', 'date': '2022-09-28', 'hazard': 'hurricane'},
                 'result': assess_storm_risk('Manatee', '2022-09-28', 3), 'error': None, 'invariant_validation': {'valid': True}, 'source': src}
        tier = next(v['selection_id'] for v in views.project(storm, src) if v['metric'] == 'hazard_tier')
        ask = 'What is the expected loss to strawberries in Manatee County from the hurricane on September 28, 2022?'
        gone = 'A strawberry-specific expected loss is unavailable because the loss model does not cover strawberries.'
        draft = {'selection_ids': [tier], 'asked': 'value', 'opening': '', 'narrative': 'The county hazard index is not a loss of strawberry fields.', 'unavailable': [gone]}
        spec, reply, _ = answer.materialize(crop, draft, [storm], src, request_text=ask)
        self.assertTrue(reply.startswith('Incomplete requested outputs:\n- ' + gone))      # the selected result is context: it follows the statement
        self.assertLess(reply.index(gone), reply.index('hurricane hazard index')); self.assertEqual(reply.count(gone), 1)
        self.assertEqual(spec['opening_source'], 'unavailable')
        own = dict(draft, asked='other', opening='A strawberry loss estimate is unavailable for Manatee County.')
        spec, reply, _ = answer.materialize(crop, own, [storm], src, request_text=ask)       # a verified opening of the model still leads
        self.assertTrue(reply.startswith(own['opening'])); self.assertTrue(reply.rstrip().endswith(gone)); self.assertEqual(spec['opening_source'], 'model')
        spec, reply, _ = answer.materialize(crop, dict(draft, selection_ids=[], narrative='Narnia is not a Florida county.'), [storm], src, request_text=ask)
        self.assertTrue(reply.startswith('Narnia is not')); self.assertEqual(spec['opening_source'], 'none')   # nothing selected: the order stays

    def test_out_of_range_assessment_date_gives_one_clear_message(self):
        for county, day in (('Miami-Dade', '1992-08-24'), ('Polk', '1999-01-05'), ('Alachua', '2003-12-31')):
            with self.assertRaises(ValueError) as ctx:
                assess_storm_risk_live(county, day, 3)
            self.assertIn('outside the supported range', str(ctx.exception)); self.assertEqual(str(ctx.exception).count(day), 1)


if __name__ == '__main__':
    unittest.main()
