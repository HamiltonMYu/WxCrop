"""Weather/UI contracts and real chat loop with scripted model, no paid calls."""
from copy import deepcopy
from datetime import date
import json
import os
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np
from rasterio.transform import from_origin
from Agents import Crop_Weather_Tools as weather
from Agents import Crop_Chat_Agent as crop, Crop_Answer_Selections as selections
from Agents.On_Demand_Weather import RasterGrid, WeatherDataError
from test_cases import test_crop_task_contract as fixtures
from test_cases.test_crop_query_contracts import SOURCE


def feature(name, value=12.3):
    return {'properties': {'NAME': name, 'mean': value, 'level': 4 if value is not None else None,
                          'status': 'complete' if value is not None else 'insufficient_coverage',
                          'coverage_fraction': 1 if value is not None else .4,
                          'components': {'rain': {'mean': 52.1 if value is not None else None, 'level': 5 if value is not None else None, 'units': 'mm'}}}}


class WeatherToolTests(unittest.TestCase):
    def setUp(self):
        self.service = Mock()
        self.service.providers = {key: SimpleNamespace(catalog_entry=lambda: {'source': 'fixture source'}) for key in weather.LAYERS}
        self.data = {'date': '2022-09-28', 'layer': 'wind',
                     'features': [feature('Polk'), feature('Martin', None)],
                     'metadata': {'units': 'dimensionless', 'source_times': ['2022-09-28T01Z'],
                                  'reference_caveats': [], 'aggregation': 'daily'}}
        self.service.counties.return_value = self.data
        self.state = {'context_version': 'crop-map/v2', 'date': '2024-10-09',
                      'hazard_layers': ['wind'], 'selected_weather_county': 'Martin'}

    def run_tool(self, args):
        return weather.execute('get_weather', args, self.state, self.service)

    def test_explicit_date_county_override_map_and_reuse_service(self):
        result = self.run_tool({'date': '2022-09-28', 'counties': ['Polk County']})
        p = result['observation']['payload']
        self.service.counties.assert_called_once_with('wind', '2022-09-28')
        self.assertEqual([r['county'] for r in p['rows']], ['Polk'])
        self.assertEqual(p['rows'][0]['values']['rain']['value'], 52.1)

    def test_map_defaults_and_missing_not_zero(self):
        self.data['date'] = self.state['date']
        result = self.run_tool({})['observation']['payload']
        self.assertEqual(result['date'], '2024-10-09')
        self.assertIsNone(result['rows'][0]['values']['wind']['value'])
        self.assertIsNone(result['rows'][0]['values']['wind']['level'])

    def test_ambiguous_layer_or_scope_never_downloads(self):
        self.state['hazard_layers'] = ['wind', 'precip']
        self.assertIn('error', self.run_tool({}))
        self.state['hazard_layers'] = ['wind']
        self.state.pop('selected_weather_county')
        self.assertIn('error', self.run_tool({}))
        self.assertIn('error', self.run_tool({'scope': 'statewide', 'counties': ['Polk']}))
        self.assertIn('error', self.run_tool({'scope': 'point', 'lat': 28.1}))
        self.service.counties.assert_not_called()
        self.service._county_grid.assert_not_called()

    def test_invalid_county_and_invalid_date_fail_before_download(self):
        for args in ({'counties': ['not a county']}, {'date': '2024-02-30'}, {'date': '20240928'}):
            self.assertIn('error', self.run_tool(args))
        self.service.counties.assert_not_called()

    def test_mismatched_response_and_source_failure_not_substituted(self):
        self.assertIn('error', self.run_tool({}))
        self.service.counties.side_effect = WeatherDataError('year unavailable', status_code=404)
        result = self.run_tool({})
        self.assertIn('year unavailable', result['message'])
        self.assertNotIn('observation', result)

    def test_same_adapter_retains_seven_day_source_definition(self):
        self.data.update(layer='precip', date=self.state['date'])
        self.data['metadata'].update(units='mm', aggregation='7-day sum')
        self.data['features'][0]['components'] = {}
        result = self.run_tool({'layer': 'precip', 'counties': ['Polk']})['observation']
        self.assertIn('7-day sum', weather.render(result))
        self.assertEqual(result['payload']['layer'], 'precip')

    def test_all_counties_and_multiple_counties_preserve_requested_population(self):
        result = self.run_tool({'date': self.data['date'], 'scope': 'statewide'})['observation']['payload']
        self.assertEqual(len(result['rows']), 2)
        result = self.run_tool({'date': self.data['date'], 'counties': ['Polk', 'Martin', 'Polk']})['observation']['payload']
        self.assertEqual(len(result['rows']), 2)

    def test_several_counties_state_highest_lowest_and_a_requested_count(self):
        self.data['features'] = [feature('Polk', 3.0), feature('Martin', 9.5), feature('Lee', 0.4), feature('Baker', None)]
        observation = self.run_tool({'date': self.data['date'], 'scope': 'statewide', 'threshold': 1.0})['observation']
        NOTE = 'Baker County has no value for this date and is not included above.'      # a county without a value is named, so the reader knows what the sentence leaves out
        self.assertEqual(observation['payload']['count'], {'comparison': 'above', 'threshold': 1.0, 'matching': 2, 'with_value': 3, 'locations': 4})
        # a count was asked for, so the count is the whole opening sentence
        self.assertEqual(weather.headline(observation), ['**2** of the 3 counties with a value have daily maximum wind gust above 1 dimensionless on 2022-09-28.', NOTE])
        ranked = self.run_tool({'date': self.data['date'], 'scope': 'statewide'})['observation']
        self.assertEqual(weather.headline(ranked), ['**Martin County** has the highest daily maximum wind gust on 2022-09-28 (9.5 dimensionless), '
                                                    'and **Lee County** has the lowest (0.4 dimensionless).', NOTE])
        self.assertEqual(weather.headline(ranked, asked='highest'),
                         ['**Martin County** has the highest daily maximum wind gust on 2022-09-28 of the 3 counties: 9.5 dimensionless.', NOTE])
        self.assertEqual(weather.headline(ranked, asked='lowest'),
                         ['**Lee County** has the lowest daily maximum wind gust on 2022-09-28 of the 3 counties: 0.4 dimensionless.', NOTE])
        self.assertNotIn('Highest', weather.render(observation))
        below = self.run_tool({'date': self.data['date'], 'scope': 'statewide', 'threshold': 3, 'comparison': 'at_most'})['observation']['payload']['count']
        self.assertEqual((below['matching'], below['comparison']), (2, 'at_most'))

    def test_one_county_gets_no_summary_and_bad_thresholds_fail_before_download(self):
        self.data['features'] = [feature('Polk', 3.0), feature('Martin', 9.5)]
        one = self.run_tool({'date': self.data['date'], 'counties': ['Polk']})['observation']
        self.assertEqual(weather.headline(one), ['Polk County, 2022-09-28: Daily maximum wind gust **3 dimensionless** (display level 4).'])
        missing = self.run_tool({'date': self.data['date'], 'counties': ['Martin']})['observation']; missing['payload']['rows'][0]['values']['wind']['value'] = None
        self.assertIn('is unavailable', weather.headline(missing)[0])
        self.service.counties.reset_mock()
        for args in ({'comparison': 'below'}, {'threshold': float('nan')}, {'threshold': 1, 'comparison': 'near'}, {'threshold': 1, 'scope': 'point', 'lat': 27.5, 'lon': -81.5}):
            self.assertEqual(self.run_tool({'date': self.data['date'], **args})['error'], 'weather_unavailable', args)
        self.service.counties.assert_not_called()

    def test_tied_counties_are_named_together(self):
        self.data['features'] = [feature('Polk', 2.0), feature('Martin', 2.0), feature('Lee', 0.5)]
        lines = weather.headline(self.run_tool({'date': self.data['date'], 'scope': 'statewide'})['observation'])
        self.assertTrue(lines[0].startswith('**Polk County and Martin County** share the highest daily maximum wind gust on 2022-09-28 (2 dimensionless)'), lines[0])

    def test_two_counties_open_with_the_one_asked_for(self):
        self.data['features'] = [feature('Polk', 3.0), feature('Martin', 9.54321)]
        pair = self.run_tool({'date': self.data['date'], 'counties': ['Polk', 'Martin']})['observation']
        self.assertEqual(weather.headline(pair, asked='highest'),
                         ['**Martin County** has the higher daily maximum wind gust on 2022-09-28: 9.543 dimensionless, against 3 dimensionless in Polk County.'])
        self.assertEqual(weather.headline(pair, asked='lowest'),
                         ['**Polk County** has the lower daily maximum wind gust on 2022-09-28: 3 dimensionless, against 9.543 dimensionless in Martin County.'])
        self.assertEqual(weather.headline(pair), weather.headline(pair, asked='highest'))      # no side named: the higher one leads
        self.assertIn('| 9.543 |', weather.render(pair))                                                                # at most three decimals in the table as well

    def test_the_opening_states_the_source_or_the_display_level_when_that_is_asked(self):
        self.data['features'] = [feature('Polk', 3.0)]
        one = self.run_tool({'date': self.data['date'], 'counties': ['Polk']})['observation']
        source = weather.headline(one, asked='data_source')
        self.assertEqual(source[0], f"The value shown comes from **{one['payload']['source']}**.")
        self.assertEqual(source[1], 'Polk County, 2022-09-28: Daily maximum wind gust **3 dimensionless** (display level 4).')
        self.assertEqual(weather.headline(one, asked='display_level'),
                         ['Polk County, 2022-09-28: Daily maximum wind gust is at **display level 4** (3 dimensionless).'])

    def test_point_grid_and_no_county_grade_and_incomplete_time(self):
        self.service._county_grid.return_value = RasterGrid(
            values=np.array([[2.5]]), transform=from_origin(-82, 29, 2, 2), crs='EPSG:4326',
            units='dimensionless', variable='S', aggregation='daily', source_times=('2022-09-28T24Z',),
            source_urls=('https://example.org/source',), expected_source_samples=1)
        args = {'scope': 'point', 'layer': 'wind', 'date': self.data['date'], 'lat': 28, 'lon': -81.7}
        row = self.run_tool(args)['observation']['payload']['rows'][0]
        self.assertEqual(row['values']['wind']['value'], 2.5)
        self.assertIsNone(row['values']['wind']['level'])
        self.service._county_grid.assert_called_with('wind', date(2022, 9, 28), fetch=True)
        from dataclasses import replace
        self.service._county_grid.return_value = replace(self.service._county_grid.return_value, expected_source_samples=2)
        row = self.run_tool(args)['observation']['payload']['rows'][0]
        self.assertEqual(row['status'], 'incomplete_time')
        self.assertIsNone(row['values']['wind']['value'])

    def test_receipt_corruption_and_wrong_tool_or_args_rejected(self):
        args = {'date': self.data['date'], 'counties': ['Polk']}
        result = self.run_tool(args)
        packet = {'tool': 'get_weather', 'args': args, 'result': result}
        self.assertTrue(weather.verified(packet))
        for key, val in [('args', {}), ('tool', 'get_map_context')]:
            bad = deepcopy(packet); bad[key] = val
            self.assertFalse(weather.verified(bad))
        result['observation']['payload']['rows'][0]['values']['wind']['value'] = 999
        self.assertFalse(weather.verified(packet))

    def test_ui_claim_cannot_supply_weather_receipt(self):
        state = {**self.state, 'weather_layers': {'wind': {'status': 'loading', 'displayed_date': None}},
                 'observation': {'value': 999}, 'unknown_secret': 'not forwarded'}
        self.assertNotIn('unknown_secret', weather.map_context(state))
        self.assertNotIn('observation', weather.map_context(state))
        result = weather.execute('get_map_context', {}, state)
        self.assertIn('loading', weather.render(result['observation']))
        self.assertEqual(result['observation']['payload']['kind'], 'map_context')

    def test_dispatch_to_answer_delivery_through_real_chat_loop(self):
        fx = fixtures.TaskContractTests(); fx.setUp()
        calls = []
        def completion(client, **kwargs):
            calls.append(kwargs)
            if len(calls) == 1:
                return fixtures.completion(calls=[fixtures.tool_call('get_weather', {'date': self.data['date'], 'counties': ['Polk']})])
            text = next(m['content'] for m in kwargs['messages'] if isinstance(m, dict) and m.get('content', '').startswith('Available verified result selections'))
            inventory = json.loads(text.split('\n', 1)[1].split('\nAnswer/tool rounds')[0])
            return fixtures.completion(json.dumps({'selection_ids': [inventory[0]['selection_id']], 'narrative': '', 'unavailable': []}))
        with fx.runtime(), patch.dict(os.environ, {'CROP_SCHEMA_MODE': 'answer_audit', 'CROP_ANSWER_PROTOCOL': 'receipt_selection', 'CROP_ANSWER_STAGE2': '0'}), \
             patch.object(crop, '_create_model_completion', side_effect=completion), \
             patch('Agents.On_Demand_Weather.get_weather_service', return_value=self.service):
            result = crop.run_chat([{'role': 'user', 'content': '请查询指定县指定日期的天气'}], self.state)
        self.assertEqual(result['meta']['answer_mode'], 'receipt_direct_verified')
        self.assertIn('2022-09-28', result['reply'])
        self.assertIn('52.1', result['reply'])
        self.assertIn('Polk', result['reply'])
        self.assertEqual(len(calls), 2)
        self.assertIn('selected_weather_county', str(calls[0]['messages']))

    def test_map_observation_selectable_without_remote_service(self):
        with patch('Agents.On_Demand_Weather.get_weather_service', side_effect=AssertionError('No weather I/O')):
            result = weather.execute('get_map_context', {}, self.state)
        ledger = [{'id': 'e1', 'tool': 'get_map_context', 'args': {}, 'result': result}]
        inventory = selections.inventory(selections.catalog(crop, ledger, SOURCE))
        _, answer, _ = selections.materialize(crop, {'selection_ids': [inventory[0]['selection_id']], 'narrative': '', 'unavailable': []}, ledger, SOURCE)
        self.assertIn('2024-10-09', answer)
        self.assertIn('Martin', answer)


if __name__ == '__main__':
    unittest.main()


class NewHazardLayerTests(unittest.TestCase):
    """The nine active crop-map layers are readable from chat; retired layers are not (2026-10-15)."""
    def setUp(self):
        self.service = Mock()
        self.service.providers = {key: SimpleNamespace(catalog_entry=lambda: {'source': 'fixture source'}) for key in weather.LAYERS}
        self.state = {'context_version': 'crop-map/v2', 'date': '2022-01-30', 'hazard_layers': ['tmin'], 'selected_weather_county': 'Polk'}

    def test_layer_set_is_the_nine_active_layers(self):
        self.assertEqual(set(weather.LAYERS), {'wind', 'precip', 'hindex', 'tmin', 'cloud', 'findex', 'deficit', 'heat', 'dindex'})
        schema = [t for t in weather.TOOLS if t['function']['name'] == 'get_weather'][0]['function']['parameters']['properties']['layer']['enum']
        self.assertEqual(set(schema), set(weather.LAYERS))
        for gone in ('flood', 'compound'):   # removed layers are not accepted
            self.assertEqual(weather.execute('get_weather', {'layer': gone, 'date': '2022-01-30', 'counties': ['Polk']}, self.state, self.service)['error'], 'weather_unavailable')

    def test_each_active_layer_reaches_the_service_with_its_own_key(self):
        for layer in weather.LAYERS:
            self.service.counties.return_value = {'date': '2022-09-28', 'layer': layer, 'features': [feature('Polk', 2.5)], 'metadata': {'units': 'unit', 'source_times': ['2022-09-28'], 'reference_caveats': [], 'aggregation': 'daily'}}
            payload = weather.execute('get_weather', {'layer': layer, 'date': '2022-09-28', 'counties': ['Polk']}, self.state, self.service)['observation']['payload']
            self.service.counties.assert_called_with(layer, '2022-09-28')
            self.assertEqual(payload['layer'], layer); self.assertIn(layer, payload['rows'][0]['values'])

    def test_negative_minimum_temperature_is_a_valid_point_value_but_other_layers_stay_non_negative(self):
        import numpy as np
        grid = RasterGrid(values=np.array([[-3.5, 4.0]], dtype='float32'), transform=from_origin(-82.0, 28.0, 0.5, 0.5), crs='EPSG:4326', units='°C', variable='tmin', aggregation='daily minimum', source_times=('2022-01-30',), source_urls=('x',), expected_source_samples=1, collection='PRISM', resampling='nearest')
        self.service._county_grid.return_value = grid
        got = weather._point(self.service, 'tmin', '2022-01-30', 27.8, -81.8)
        self.assertEqual(got['rows'][0]['values']['tmin']['value'], -3.5); self.assertEqual(got['rows'][0]['status'], 'complete')
        neg = weather._point(self.service, 'heat', '2022-01-30', 27.8, -81.8)
        self.assertIsNone(neg['rows'][0]['values']['heat']['value']); self.assertEqual(neg['rows'][0]['status'], 'no_data')

    def test_catalog_offers_only_active_layers(self):
        self.service.catalog.return_value = {'layers': [{'key': k} for k in weather.LAYERS + ['flood', 'compound']]}
        keys = [x['key'] for x in weather.execute('get_weather_catalog', {}, self.state, self.service)['observation']['payload']['catalog']['layers']]
        self.assertEqual(keys, weather.LAYERS)

    def test_undefined_dates_stay_unavailable_with_the_provider_message(self):
        from Agents.On_Demand_Weather import WeatherDataError
        self.service.counties.side_effect = WeatherDataError('Dz is defined for the Apr–Sep growing season (held through December); choose a date from 1 April', status_code=404)
        out = weather.execute('get_weather', {'layer': 'dindex', 'date': '2022-02-10', 'counties': ['Polk']}, self.state, self.service)
        self.assertEqual(out['error'], 'weather_unavailable'); self.assertIn('Apr', out['message']); self.assertIn('No replacement', out['policy'])

    def test_render_names_every_layer(self):
        for layer in weather.LAYERS:
            obs = {'payload': {'kind': 'weather', 'date': '2022-09-28', 'layer': layer, 'scope': 'county', 'source': 's', 'rows': [{'county': 'Polk', 'status': 'complete', 'values': {layer: {'value': 1.5, 'units': 'u', 'level': 3}}}], 'metadata': {'source_time_range': {}}}}
            self.assertNotRegex(weather.render(obs), rf'\| Polk \| {layer} \|')     # a readable label, not the raw layer key
