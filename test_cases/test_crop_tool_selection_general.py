"""Generic map-answer contracts: valid zero, same-scope ratios and guarded delivery."""
import unittest
from unittest.mock import patch
import json

import pandas as pd

from Agents import Crop_Chat_Agent as crop
from Agents import Crop_Answer_Selections as answer
from Agents import Crop_Tool_Selections as views


SOURCE = {'fsaid_dataset': 'Fixture FSAID', 'fsaid_base_year': 2022,
          'fsaid_artifact_sha256': 'fixture-digest'}


def parcel(county, coarse, specific, acres):
    return {'COUNTY': county, 'CROP2023': coarse, 'Crop': specific,
            'ACRES2023': acres, 'Irrig2023': 'N', 'ALG_ID': f'{county}-{coarse}-{specific}-{acres}'}


class CropToolSelectionGeneralTests(unittest.TestCase):
    def setUp(self):
        self.full = pd.DataFrame([
            parcel('North', 'A', 'Alpha', 10),
            parcel('North', 'A', 'Alpha', 30),
            parcel('North', 'B', 'Beta', 60),
            parcel('North', 'Fallow', 'Fallow_A', 20),
            parcel('South', 'B', 'Beta', 12),
            parcel('South', 'Fallow', 'Fallow_B', 3),
        ])
        # The viewport crosses county lines. Only North/B may enter its county ratio.
        self.view = self.full.iloc[[0, 2, 4]].copy()
        self.bbox = [-84.0, 25.0, -83.9, 25.1]

    def runtime(self):
        from contextlib import ExitStack
        stack = ExitStack()
        stack.enter_context(patch.object(crop, '_df', return_value=self.full))
        stack.enter_context(patch.object(crop, '_df_for_bbox', return_value=self.view))
        stack.enter_context(patch.object(crop, '_match_county', side_effect=lambda name: name if name in {'North', 'South'} else None))
        return stack

    def packet(self, tool, args, result):
        return {'id': 'evidence_1', 'tool': tool, 'args': args, 'result': dict(result, data_version=SOURCE),
                'source': SOURCE, 'error': None, 'invariant_validation': {'valid': True}}

    def test_valid_class_and_subclass_absent_in_county_are_zero_not_errors(self):
        with self.runtime():
            for named, expected in [('A', 'class'), ('Alpha', 'subclass')]:
                stats = crop.crop_stats('South', named)
                self.assertEqual(stats['crop_filter']['level'], expected)
                self.assertEqual(stats['crop_acres'], 0)
                self.assertEqual(stats['crop_match_status'], 'zero_matches')
                self.assertEqual(crop.crop_share('South', named)['pct_of_cropland'], 0)
            self.assertIn('error', crop.crop_stats('South', 'Unlisted'))
            self.assertIn('error', crop.crop_share('South', 'Unlisted'))
            self.assertIn('error', crop.crop_stats('Unknown', 'A'))

    def test_cross_county_viewport_uses_only_named_county_and_full_parcel_area(self):
        with self.runtime():
            r = crop.compare_view_to_county(self.bbox, 'B', 'North')
            self.assertEqual((r['county_acres'], r['view_acres']), (60, 60))
            self.assertEqual(r['view_pct_of_county'], 100)
            self.assertEqual(r['view_parcels'], 1)
            zero = crop.compare_view_to_county(self.bbox, 'A', 'South')
            self.assertEqual((zero['county_acres'], zero['view_acres']), (0, 0))
            self.assertIsNone(zero['view_pct_of_county'])
            self.assertEqual(zero['ratio_status'], 'undefined_zero_denominator')
            self.assertIn('error', crop.compare_view_to_county(self.bbox, 'Unlisted', 'North'))
            self.assertIn('error', crop.compare_view_to_county(self.bbox, 'A', 'Unknown'))

    def test_viewport_empty_valid_crop_still_yields_zero(self):
        with self.runtime(), patch.object(crop, '_df_for_bbox', return_value=self.full.iloc[0:0].copy()):
            r = crop.current_view_stats(self.bbox, 'B')
            self.assertEqual((r['crop_acres'], r['crop_parcels']), (0, 0))
            self.assertEqual(r['top_coarse_classes'], [])
            self.assertIn('error', crop.current_view_stats(self.bbox, 'Unlisted'))

    def test_crop_stage_reuses_shared_calendar_and_never_invents_value_fraction(self):
        for crop_name, specific, month in [('Citrus', 'Citrus', '08'),
                                            ('Fruit (Non-citrus)', 'Carambola', '01')]:
            result = crop.get_crop_stage(crop_name, specific, f'2024-{month}-12')
            self.assertEqual(result['stage_basis'], 'representative_map_calendar')
            self.assertFalse(result['actual_field_stage_observed'])
            self.assertIsNone(result['fruit_value_fraction'])
            self.assertTrue(result['source_refs'])
        self.assertIn('Fruit development', crop.get_crop_stage('Citrus', 'Citrus', '2024-08-12')['representative_stage'])
        self.assertEqual(crop.get_crop_stage('Fruit (Non-citrus)', 'Carambola', '2024-01-12')['calendar_key'], 'OtherFruitTree')
        self.assertIn('error', crop.get_crop_stage('Citrus', 'Citrus', 'invalid'))
        self.assertIn('error', crop.get_crop_stage('UnknownCalendar', '', '2024-08-12'))

    def test_share_and_ratio_views_check_arithmetic_source_and_zero_denominator(self):
        with self.runtime():
            share = crop.crop_share('North', 'A')
            packet = self.packet('crop_share', {'county': 'North', 'crop': 'A'}, share)
            found = views.project(packet, SOURCE)
            self.assertEqual({x['metric'] for x in found}, {'pct_of_cropland', 'pct_of_all_agland'})
            self.assertIn('40%', views.render(next(x for x in found if x['metric'] == 'pct_of_cropland'), SOURCE))
            packet['result']['pct_of_cropland'] = 99
            self.assertEqual(views.project(packet, SOURCE), [])
            packet['result']['pct_of_cropland'] = 40
            self.assertEqual(views.project(packet, dict(SOURCE, fsaid_base_year=2000)), [])
            ratio = crop.compare_view_to_county(self.bbox, 'B', 'North')
            ratio_packet = self.packet('compare_view_to_county', {'crop': 'B', 'county': 'North'}, ratio)
            self.assertEqual(len(views.project(ratio_packet, SOURCE)), 1)
            ratio_packet['result']['view_pct_of_county'] = 50
            self.assertEqual(views.project(ratio_packet, SOURCE), [])

    def test_host_renders_selected_tool_number_but_discards_unverified_prose_number(self):
        with self.runtime():
            packet = self.packet('crop_stats', {'county': 'South', 'crop': 'A'}, crop.crop_stats('South', 'A'))
            inventory = answer.inventory(answer.catalog(crop, [packet], SOURCE))
            ident = next(x['selection_id'] for x in inventory if x.get('metric') == 'crop_acres')
            _, reply, _ = answer.materialize(crop, {
                'selection_ids': [ident], 'narrative': 'The real amount is 999 acres.',
                'unavailable': [],
            }, [packet], SOURCE)
            self.assertIn('0 acres', reply)
            self.assertIn('known crop category', reply)
            self.assertNotIn('999', reply)
            packet['result']['crop_acres'] = -1
            self.assertFalse(any(x.get('metric') == 'crop_acres' for x in answer.inventory(answer.catalog(crop, [packet], SOURCE))))

    def test_inventory_shows_the_text_the_host_prints(self):
        with self.runtime():
            packet = self.packet('crop_stats', {'county': 'South', 'crop': 'A'}, crop.crop_stats('South', 'A'))
            available = answer.catalog(crop, [packet], SOURCE)
            entry = next(x for x in answer.inventory(available, crop, SOURCE) if x.get('metric') == 'crop_acres')
            self.assertEqual(entry['shown_as'], answer.shown_as(crop, available[entry['selection_id']], SOURCE))
            self.assertNotIn('shown_as', next(x for x in answer.inventory(available) if x.get('metric') == 'crop_acres'))
            _, reply, _ = answer.materialize(crop, {'selection_ids': [entry['selection_id']], 'narrative': '', 'unavailable': []}, [packet], SOURCE)
            self.assertIn(entry['shown_as'], reply)      # what the model was shown is what the answer prints

    def test_crop_stage_needs_only_the_specific_crop(self):
        with patch.object(crop, 'crop_taxonomy', return_value={'subclass': 'Carambola', 'coarse_class': 'Fruit (Non-citrus)'}):
            alone = crop.get_crop_stage('', 'Carambola', '2024-01-12')
        self.assertEqual(alone, crop.get_crop_stage('Fruit (Non-citrus)', 'Carambola', '2024-01-12'))
        with patch.object(crop, 'crop_taxonomy', side_effect=RuntimeError('no inventory loaded')):      # the crop's own name stands in
            self.assertIn('Fruit development', crop.get_crop_stage('', 'Citrus', '2024-08-12')['representative_stage'])
        self.assertIn('error', crop.get_crop_stage('', '', '2024-08-12'))
        # a call that names its own specific crop is not filed under the selected parcel's class
        state = {'date': '2024-08-12', 'selected': {'crop_class': 'Field Crops', 'crop': 'Cotton', 'region': 'C'}}
        with patch.object(crop, '_runtime_data_meta', return_value=SOURCE), patch.object(crop, 'crop_taxonomy', return_value={'coarse_class': 'Citrus'}):
            data = json.loads(crop._dispatch_impl('get_crop_stage', {'specific_crop': 'Citrus'}, [], state))
        self.assertEqual((data['crop_class'], data['calendar_key']), ('Citrus', 'Citrus'))

    def test_a_date_without_a_stage_says_what_the_calendar_holds(self):
        # northern sweet corn in February: outside both plantings, and not a harvest month of the north
        data = crop.get_crop_stage('Vegetables (Fresh Market)', 'Sweet Corn', '2024-02-15', 'N')
        self.assertEqual((data['calendar_key'], data['representative_stage'], data['map_stage_label']),
                         ('SweetCorn', 'No stage for this date', 'Planting / harvest status unknown'))
        self.assertEqual(data['no_stage'], {'month': 2, 'harvest_months': [4, 5, 6, 11], 'next_planting_start': '2024-03-15'})
        self.assertEqual(crop.get_crop_stage('Vegetables (Fresh Market)', 'Sweet Corn', '2023-12-10', 'N')['no_stage']['next_planting_start'], '2024-03-15')
        self.assertNotIn('no_stage', crop.get_crop_stage('Vegetables (Fresh Market)', 'Sweet Corn', '2024-04-20', 'N'))      # a date with a stage is unchanged
        with patch.object(crop, '_runtime_data_meta', return_value=SOURCE):
            ledger = []
            crop._record_evidence(ledger, 'get_crop_stage', {}, json.dumps(data))
            entry = next(x for x in answer.inventory(answer.catalog(crop, ledger, SOURCE), crop, SOURCE) if x.get('metric') == 'representative_stage')
        self.assertTrue(entry['shown_as'].startswith(
            'Sweet corn, northern Florida, 2024-02-15: the crop calendar gives **no stage for this date**. February is not a harvest month for the region '
            'in the calendar, and the next planting in the calendar starts on March 15. These are the typical dates for the region, not an observation of a field.'))
        self.assertNotIn('typical stage', entry['shown_as'])

    def test_public_stage_dispatch_uses_map_date_and_selected_crop(self):
        state = {'date': '2024-08-12', 'selected': {'crop_class': 'Citrus',
                 'crop': 'Citrus', 'region': 'C'}}
        with patch.object(crop, '_runtime_data_meta', return_value=SOURCE):
            result = crop._dispatch_impl('get_crop_stage', {}, [], state)
            data = json.loads(result)
            self.assertIn('Fruit development', data['representative_stage'])
            ledger = []
            crop._record_evidence(ledger, 'get_crop_stage', {}, result)
            inventory = answer.inventory(answer.catalog(crop, ledger, SOURCE))
            ident = next(x['selection_id'] for x in inventory if x.get('metric') == 'representative_stage')
            _, rendered, _ = answer.materialize(crop, {
                'selection_ids': [ident], 'narrative': '', 'unavailable': [],
            }, ledger, SOURCE)
            self.assertIn('Fruit development', rendered)
            self.assertIn('not an observation', rendered)

    def test_weather_unavailability_is_scope_bound_and_cannot_supply_a_number(self):
        args = {'date': '2031-08-20', 'layer': 'wind', 'scope': 'county', 'counties': ['North']}
        packet = {'id': 'evidence_1', 'tool': 'get_weather', 'args': args,
                  'result': {'error': 'weather_unavailable', 'requested': dict(args),
                             'message': 'Choose today or one of the next seven forecast days'},
                  'error': 'weather_unavailable'}
        inventory = answer.inventory(answer.catalog(crop, [packet], SOURCE))
        ident = next(x['selection_id'] for x in inventory if x.get('status') == 'unavailable')
        _, reply, _ = answer.materialize(crop, {
            'selection_ids': [ident], 'narrative': '', 'unavailable': [],
        }, [packet], SOURCE)
        self.assertIn('next seven forecast days', reply)
        self.assertIn('2031-08-20', reply)
        self.assertNotIn('mm', reply)  # No invented weather measurement.
        packet['result']['requested']['date'] = '2031-08-21'
        self.assertFalse(any(x.get('status') == 'unavailable' for x in answer.inventory(answer.catalog(crop, [packet], SOURCE))))

    def test_unfiltered_ratio_operand_discloses_fallow_inclusion(self):
        from Agents import Crop_Query_Contracts as query
        leaf = {'op': 'sum', 'field': 'ACRES2023', 'filters': [
            {'col': 'COUNTY', 'op': 'eq', 'value': 'North'}],
            'group_by': [], 'order': 'desc', 'limit': 1, 'include_ties': True}
        numerator = dict(leaf, filters=leaf['filters'] + [
            {'col': 'CROP2023', 'op': 'eq', 'value': 'A'}])
        expression = {'op': 'ratio', 'numerator': numerator, 'denominator': leaf,
                      'scale': 100, 'require_subset': True}
        fact = query.receipt(expression, {'rows': [{'value': 40.0}], 'unit': 'percent',
                             'group_by': [], 'numerator': {'rows': [{'value': 40.0}]},
                             'denominator': {'rows': [{'value': 100.0}]}}, SOURCE)
        rendered = query.render(fact)
        self.assertIn('Denominator: county = North; no crop filter; Fallow is included where mapped', rendered)
        self.assertNotIn('Numerator: county = North; no crop filter', rendered)

    def test_missing_viewport_preserves_separate_selected_county_scope(self):
        state = {'date': '2024-08-12', 'selected_weather_county': 'North', 'selected': None}
        result = json.loads(crop._dispatch_impl('current_view_stats', {'crop': 'B'}, [], state))
        self.assertEqual(result['available_county_scope'], 'North')
        self.assertIn('Do not equate county and viewport', result['next_step'])
        self.assertIn('error', result)
        result = json.loads(crop._dispatch_impl('current_view_stats', {'crop': 'B'}, [], {'date':'2024-08-12'}))
        self.assertIsNone(result['available_county_scope'])


if __name__ == '__main__':
    unittest.main()
