"""Categorical literals are rewritten to the official spelling at the tool-call boundary when they are the same up to case, spaces and punctuation (2026-10-16);
the query contract itself stays an exact validator, and ambiguous or unknown values are never guessed."""
import copy
import unittest
from unittest.mock import patch

import pandas as pd

from Agents import Crop_Chat_Agent as crop
from Agents import Crop_Query_Contracts as q

FRAME = pd.DataFrame({
    'COUNTY': ['SantaRosa', 'PalmBeach', 'MiamiDade', 'StJohns', 'Polk', 'IndianRiver'],
    'FSAID_VERSION': ['FSAID XIII'] * 6, 'FSAID_BASE_YEAR': [2024] * 6,
    'CROP2023': ['Fruit (Non-citrus)', 'Citrus', 'Hay', 'hay', 'Sugarcane', 'Greenhouse/Nursery'],
    'Crop': ['ImprovedPastures', 'Oranges', 'Hay_Other', 'Hay_Other', 'Sugarcane', 'TreeNurseries'], 'ACRES2023': [10.0, 20.0, 30.0, 40.0, 50.0, 60.0]})
CATALOG = {f: sorted(str(v) for v in FRAME[f].dropna().unique()) for f in ('COUNTY', 'CROP2023', 'FSAID_VERSION')}


def run(name, args):
    with patch.object(crop, '_df', return_value=FRAME), patch.object(crop, '_controlled_value_catalog', return_value=copy.deepcopy(CATALOG)):
        return crop._canonical_literals(name, args)


def qp(*filters): return {'filters': [{'col': c, 'op': o, 'value': v} for c, o, v in filters], 'aggregates': [{'col': 'ALG_ID', 'func': 'count', 'as': 'n'}]}


class BoundaryNormalization(unittest.TestCase):
    def test_county_names_with_spaces_case_and_punctuation(self):
        for given, official in (('Santa Rosa', 'SantaRosa'), ('palm beach', 'PalmBeach'), ('Miami-Dade', 'MiamiDade'), ('St. Johns', 'StJohns'), ('indian river', 'IndianRiver'), ('POLK', 'Polk')):
            self.assertEqual(run('query_parcels', qp(('COUNTY', 'eq', given)))['filters'][0]['value'], official)

    def test_dataset_version_spellings(self):
        for given in ('XIII', 'xiii', 'FSAID XIII', 'fsaid xiii', 'FSAID-XIII'):
            self.assertEqual(run('query_parcels', qp(('FSAID_VERSION', 'eq', given)))['filters'][0]['value'], 'FSAID XIII')
        self.assertEqual(run('query_parcels', qp(('FSAID_VERSION', 'eq', 'XII')))['filters'][0]['value'], 'XII')      # a different version is never rewritten

    def test_class_and_specific_crop_names_and_list_operators(self):
        self.assertEqual(run('query_parcels', qp(('CROP2023', 'eq', 'fruit non citrus')))['filters'][0]['value'], 'Fruit (Non-citrus)')
        self.assertEqual(run('query_parcels', qp(('Crop', 'eq', 'Improved Pastures')))['filters'][0]['value'], 'ImprovedPastures')
        self.assertEqual(run('query_parcels', qp(('COUNTY', 'in', ['Santa Rosa', 'Polk', 'palm beach'])))['filters'][0]['value'], ['SantaRosa', 'Polk', 'PalmBeach'])
        self.assertEqual(run('query_parcels', qp(('COUNTY', 'not_in', ['Polk', None])))['filters'][0]['value'], ['Polk', None])

    def test_ratio_operands_are_normalised_independently(self):
        leaf = lambda *f: {'op': 'sum', 'field': 'ACRES2023', 'filters': [{'col': c, 'op': o, 'value': v} for c, o, v in f], 'group_by': []}
        args = {'expression': {'op': 'ratio', 'scale': 100, 'require_subset': True, 'numerator': leaf(('COUNTY', 'eq', 'Santa Rosa'), ('CROP2023', 'eq', 'hay')), 'denominator': leaf(('COUNTY', 'eq', 'santa rosa'))}}
        out = run('parcel_expression', args)
        self.assertEqual(out['expression']['numerator']['filters'][0]['value'], 'SantaRosa'); self.assertEqual(out['expression']['denominator']['filters'][0]['value'], 'SantaRosa')
        self.assertEqual(out['expression']['numerator']['filters'][1]['value'], 'hay')      # exact spelling kept: 'Hay' and 'hay' are both official, so 'hay' is not rewritten
        self.assertEqual(args['expression']['numerator']['filters'][0]['value'], 'Santa Rosa')      # the caller's dict is not mutated

    def test_ambiguous_unknown_and_other_tools_are_left_alone(self):
        for col, val in (('CROP2023', 'HAY'), ('COUNTY', 'Narnia'), ('COUNTY', 'Santa'), ('CROP2023', 'Fruit')):
            args = qp((col, 'eq', val)); self.assertEqual(run('query_parcels', args), args)
        args = qp(('COUNTY', 'eq', 'Santa Rosa')); self.assertEqual(run('crop_stats', args), args)
        self.assertEqual(run('query_parcels', qp(('FSAID_BASE_YEAR', 'eq', 2024))), qp(('FSAID_BASE_YEAR', 'eq', 2024)))

    def test_normalised_call_passes_the_exact_contract_and_selects_rows(self):
        out = run('query_parcels', qp(('COUNTY', 'eq', 'Santa Rosa'), ('FSAID_VERSION', 'eq', 'XIII')))
        filters = q.checked_filters(FRAME, out['filters']); self.assertEqual(list(q.select_rows(FRAME, filters).COUNTY), ['SantaRosa'])


class ContractStaysExact(unittest.TestCase):
    def test_contract_still_rejects_inexact_literals(self):
        for col, val in (('COUNTY', 'Santa Rosa'), ('FSAID_VERSION', 'XIII')):
            with self.assertRaises(q.QueryContractError) as e: q.checked_filters(FRAME, [{'col': col, 'op': 'eq', 'value': val}])
            self.assertIn('invalid_categorical_value', str(e.exception))


class RatioUnitGuidance(unittest.TestCase):
    def test_mismatch_error_points_to_the_mean_aggregate(self):
        from test_cases.test_crop_semantic_contract import ratio, aggregate, condition
        fs = [condition('COUNTY', 'East')]
        invalid = ratio(aggregate(filters=fs), aggregate('count', 'ALG_ID', filters=fs), scale=1, require_subset=False)
        with self.assertRaises(q.QueryContractError) as e:
            q.validate_expression(invalid, ['COUNTY', 'ACRES2023', 'ALG_ID'])
        self.assertIn('ratio_unit_mismatch', str(e.exception)); self.assertIn('mean aggregate', str(e.exception))


if __name__ == '__main__':
    unittest.main()


class EveryModelToolLoopNormalises(unittest.TestCase):
    """The helper must be wired into each loop that executes model-issued tool calls, not only one of them."""
    def test_call_sites(self):
        import inspect
        from Agents import Crop_Answer_Audit as audit
        src = inspect.getsource(audit); self.assertEqual(src.count('host._canonical_literals('), 2)
        self.assertIn('args = _canonical_literals(tc.function.name, args)', inspect.getsource(crop))
