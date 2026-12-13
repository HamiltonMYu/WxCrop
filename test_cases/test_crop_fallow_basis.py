"""A request that leaves fallow land open is answered on both bases; a stated or fixed basis stays single."""
import json
import os
import tempfile
import unittest
from contextlib import ExitStack, contextmanager
from unittest.mock import patch

import pandas as pd

from Agents import Crop_Chat_Agent as crop, Crop_Answer_Selections as selections, Crop_Fallow_Basis as basis
from test_cases.test_crop_query_contracts import aggregate, condition, ratio, SOURCE

NO_FALLOW = condition('CROP2023', 'Fallow', 'ne')


class CounterpartTests(unittest.TestCase):
    def test_open_scalar_gains_the_exclusion_and_excluded_scalar_loses_it(self):
        with_fallow = aggregate(filters=[condition('COUNTY', 'North')])
        without = basis.counterpart(with_fallow)
        self.assertIn(NO_FALLOW, without['filters'])
        self.assertEqual(basis.counterpart(without), crop.query_contracts.canonical_expression(with_fallow))

    def test_not_in_list_keeps_the_other_excluded_classes(self):
        expression = aggregate(filters=[condition('CROP2023', ['Fallow', 'Other'], 'not_in')])
        self.assertEqual(basis.counterpart(expression)['filters'], [condition('CROP2023', ['Other'], 'not_in')])

    def test_a_selected_class_or_crop_fixes_the_basis(self):
        self.assertIsNone(basis.counterpart(aggregate(filters=[condition('CROP2023', 'Citrus')])))
        self.assertIsNone(basis.counterpart(aggregate(filters=[condition('Crop', ['Alpha'], 'in')])))

    def test_an_operand_that_selects_fallow_itself_is_never_paired(self):
        share = ratio(aggregate(filters=[condition('CROP2023', 'Fallow')]), aggregate())
        self.assertIsNone(basis.counterpart(share))
        self.assertIsNone(basis.counterpart(aggregate(filters=[condition('Crop', 'Fallow_Citrus')])))

    def test_class_share_switches_only_the_open_denominator(self):
        share = ratio(aggregate(filters=[condition('CROP2023', 'Citrus')]), aggregate())
        other = basis.counterpart(share)
        self.assertEqual(other['numerator']['filters'], [condition('CROP2023', 'Citrus')])
        self.assertEqual(other['denominator']['filters'], [NO_FALLOW])

    def test_operands_on_different_bases_are_left_alone(self):
        mixed = ratio(aggregate(filters=[condition('Irrig2023', 'Y')]), aggregate(filters=[NO_FALLOW]))
        self.assertIsNone(basis.counterpart(mixed))

    def test_only_a_request_that_names_fallow_idle_land_or_cropland_states_the_basis(self):
        for text in ('Top classes excluding fallow', 'How much idle land?', 'acres of cropland in North', '不算休耕地有多少'):
            self.assertTrue(basis.stated(text), text)
        for text in ('How many acres of agricultural land are mapped in North County?', 'Which classes cover the most acreage?'):
            self.assertFalse(basis.stated(text), text)


class ExpandTests(unittest.TestCase):
    def setUp(self):
        self.frame = pd.DataFrame({
            'ALG_ID': list('abcdef'), 'COUNTY': ['North'] * 4 + ['South'] * 2,
            'CROP2023': ['Citrus', 'Hay', 'Fallow', 'Fallow', 'Citrus', 'Hay'],
            'Crop': ['Oranges', 'Bermuda', 'Fallow_Citrus', 'Fallow_Other', 'Oranges', 'Bermuda'],
            'Irrig2023': ['Y', 'N', 'N', 'N', 'Y', 'N'], 'ACRES2023': [10., 20., 30., 5., 40., 60.]})

    @contextmanager
    def runtime(self):
        with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
            stack.enter_context(patch.dict(os.environ, {'CROP_TRACE_DIR': directory}))
            for name, value in [('_runtime_data_meta', SOURCE), ('_df', self.frame)]:
                stack.enter_context(patch.object(crop, name, return_value=value))
            yield

    def answer(self, expressions, request):
        ledger, ids = [], []
        for expression in expressions:
            _, packet, _ = crop._execute_evidence_tool('parcel_expression', {'expression': expression}, ledger, [], {}, source=SOURCE)
            self.assertIsNone(packet['error'], packet['result'])
            ids.append('fact_' + packet['result']['fact']['fact_id'])
        chosen, paired, same = basis.expand(crop, ids, ledger, SOURCE, request, [], {})
        self.same = same
        _, reply, _ = selections.materialize(crop, {'selection_ids': chosen, 'narrative': '', 'unavailable': []}, ledger, SOURCE,
                                             False, request, preface=basis.preface(paired, same),
                                             opening=basis.headline(selections.catalog(crop, ledger, SOURCE), paired))
        return ids, chosen, paired, reply

    def test_a_pair_of_single_values_opens_the_answer_one_line_per_basis(self):
        with self.runtime():
            _, _, _, reply = self.answer([aggregate(filters=[condition('COUNTY', 'North'), NO_FALLOW])], 'How many acres are mapped in North County?')
        first = reply.split('\n\n')[0].splitlines()
        self.assertEqual(first, ['Sum of mapped acreage, counting fallow land: **65 acres**.', 'Sum of mapped acreage, not counting fallow land: **30 acres**.'])
        self.assertEqual(reply.split('\n\n')[1], basis.PREFACE)

    def test_same_result_on_both_bases_is_said_once(self):
        # Irrigated acreage: no irrigated parcel is fallow in the frame, so both bases give the same sum.
        with self.runtime():
            irrigated = aggregate(filters=[condition('COUNTY', 'North'), condition('Irrig2023', 'Y')])
            ids, chosen, paired, reply = self.answer([irrigated], 'How many irrigated acres are mapped in North County?')
        self.assertEqual(chosen, ids); self.assertFalse(paired); self.assertTrue(self.same)
        self.assertTrue(reply.startswith(basis.SAME)); self.assertNotIn('both ways', reply)

    def test_stated_basis_gets_no_same_result_sentence(self):
        with self.runtime():
            irrigated = aggregate(filters=[condition('COUNTY', 'North'), condition('Irrig2023', 'Y')])
            _, _, paired, reply = self.answer([irrigated], 'How many irrigated acres are mapped in North County, counting fallow land?')
        self.assertFalse(paired); self.assertFalse(self.same); self.assertNotIn('either way', reply)

    def test_open_total_is_given_with_and_without_fallow_each_under_its_scope(self):
        with self.runtime():
            ids, chosen, paired, reply = self.answer([aggregate(filters=[condition('COUNTY', 'North')])], 'How many acres are mapped in North County?')
        self.assertTrue(paired); self.assertEqual(len(chosen), 2); self.assertEqual(chosen[0], ids[0])
        self.assertIn(basis.PREFACE, reply)
        first, second = reply.split('Source:')[0], reply.split('Source:')[1]
        self.assertIn('**65 acres**', first); self.assertIn('Fallow is included where mapped', first)
        self.assertIn('**30 acres**', second); self.assertIn('crop class excluding Fallow', second)

    def test_the_pair_is_the_same_whichever_basis_was_selected(self):
        with self.runtime():
            _, _, paired, reply = self.answer([aggregate(filters=[condition('COUNTY', 'North'), NO_FALLOW])], 'How many acres are mapped in North County?')
        self.assertTrue(paired); self.assertIn('**30 acres**', reply); self.assertIn('**65 acres**', reply)

    def test_both_bases_selected_by_the_model_are_not_duplicated(self):
        with self.runtime():
            ids, chosen, paired, _ = self.answer([aggregate(filters=[condition('COUNTY', 'North')]),
                                                  aggregate(filters=[condition('COUNTY', 'North'), NO_FALLOW])], 'Acres mapped in North County?')
        self.assertTrue(paired); self.assertEqual(chosen, ids)

    def test_ranking_of_classes_is_paired_when_fallow_changes_the_rows(self):
        expression = aggregate(filters=[condition('COUNTY', 'North')], group_by=['CROP2023'], limit=2)
        with self.runtime():
            _, chosen, paired, reply = self.answer([expression], 'Which 2 crop classes cover the most acreage in North County?')
        self.assertTrue(paired); self.assertEqual(len(chosen), 2)
        self.assertIn('| 1 | Fallow | 35 |', reply); self.assertIn('| 2 | Citrus | 10 |', reply)

    def test_stated_basis_selected_class_and_fallow_free_scope_stay_single(self):
        total = aggregate(filters=[condition('COUNTY', 'North')])
        with self.runtime():
            for expression, request in [
                    (total, 'How many acres are mapped in North County, counting fallow land?'),
                    (aggregate(filters=[condition('COUNTY', 'North'), condition('CROP2023', 'Citrus')]), 'Acres of Citrus in North County?'),
                    (aggregate(filters=[condition('COUNTY', 'South')]), 'How many acres are mapped in South County?')]:
                ids, chosen, paired, reply = self.answer([expression], request)
                self.assertFalse(paired, request); self.assertEqual(chosen, ids); self.assertNotIn(basis.PREFACE, reply)

    def test_crop_share_view_is_paired_with_its_other_denominator(self):
        with self.runtime():
            ledger = []
            packet = crop._record_evidence(ledger, 'crop_share', {'county': 'North', 'crop': 'Citrus'}, json.dumps({
                'scope': 'North County', 'granularity': 'class', 'crop': 'Citrus', 'crop_acres': 10.0, 'cropland_acres': 30.0,
                'all_agland_acres': 65.0, 'pct_of_cropland': 100 * 10 / 30, 'pct_of_all_agland': 100 * 10 / 65, 'data_version': SOURCE}))
            ident = f"tool_{packet['id']}_pct_of_cropland"
            chosen, paired, _ = basis.expand(crop, [ident], ledger, SOURCE, 'What percentage of North County is Citrus?', [], {})
        self.assertTrue(paired); self.assertEqual(chosen, [ident, f"tool_{packet['id']}_pct_of_all_agland"])


class BothAreasTests(unittest.TestCase):
    def catalog(self):
        view = lambda metric, scope: {'tool_view': {'metric': metric, 'scope': scope, 'crop_filter': {'level': 'class', 'canonical': 'Hay'}}}
        return {'v': view('view_crop_acres', 'FSAID polygons intersecting current map viewport bbox'), 's': view('crop_acres', 'Florida (statewide)'),
                'c': view('crop_acres', 'North County')}

    def test_view_and_state_for_one_crop_with_no_area_in_the_request(self):
        self.assertTrue(selections.both_areas(self.catalog(), ['v', 's'], 'How many acres of Hay are mapped?'))

    def test_a_named_area_or_a_single_area_gets_no_sentence(self):
        self.assertFalse(selections.both_areas(self.catalog(), ['v', 's'], 'Compare Hay in the current view with the state total.'))
        self.assertFalse(selections.both_areas(self.catalog(), ['v'], 'How many acres of Hay are mapped?'))
        self.assertFalse(selections.both_areas(self.catalog(), ['v', 'c'], 'How many acres of Hay are mapped?'))


class HeadlineNumberTests(unittest.TestCase):
    def test_both_results_are_shown_to_three_decimals(self):
        def view(value, metric):
            return {'tool_view': {'tool': 'crop_share', 'value': value, 'metric': metric, 'crop_filter': {'canonical': 'Grazing Land'}}}
        lines = basis.headline({'a': view(27.873368, 'pct_of_all_agland'), 'b': view(28.248703, 'pct_of_cropland')}, [('a', 'b')])
        self.assertEqual(lines, ['Grazing Land share of mapped acreage, counting fallow land: **27.873%**.',
                                 'Grazing Land share of mapped acreage, not counting fallow land: **28.249%**.'])

    def test_the_distinct_count_has_a_plain_name(self):
        self.assertEqual(crop.query_contracts.op_name('nunique'), 'Distinct count')
        self.assertEqual(crop.query_contracts.op_name('sum'), 'Sum')


if __name__ == '__main__':
    unittest.main()
