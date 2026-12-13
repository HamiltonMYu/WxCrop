import copy
import json
import os
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd

from Agents import Crop_Query_Contracts as q
from Agents import Crop_Chat_Agent as crop


SOURCE = {'fsaid_dataset': 'Test inventory', 'fsaid_base_year': 2011, 'fsaid_artifact_sha256': 'fixture-hash'}


def aggregate(op='sum', field='ACRES2023', filters=None, group_by=None, **kwargs):
    return {'op': op, 'field': field, 'filters': filters or [], 'group_by': group_by or [],
            'order': 'desc', 'limit': 3, 'include_ties': True, **kwargs}


def condition(col, value, op='eq'):
    return {'col': col, 'op': op, 'value': value}


def ratio(n=None, d=None, **kwargs):
    return {'op': 'ratio', 'numerator': n or aggregate(filters=[condition('Irrig2023', 'Y')]),
            'denominator': d or aggregate(), 'scale': 100, 'require_subset': True, **kwargs}


class ExpressionTests(unittest.TestCase):
    def setUp(self):
        self.frame = pd.DataFrame({'ALG_ID': ['a', 'b', 'c', 'd'], 'ACRES2023': [10., 20., 30., 40.],
            'Irrig2023': ['Y', 'N', 'Y', 'N'], 'COUNTY': ['North', 'North', 'South', 'South'],
            'CROP2023': ['Alpha', 'Alpha', 'Beta', 'Gamma'], 'Crop': ['A', 'B', 'C', 'D'],
            'FSAID_VERSION': ['Test inventory'] * 4, 'age_min': [1., 2., 3., 4.]})

    def execute(self, expression, frame=None):
        return q.execute(self.frame if frame is None else frame, expression, SOURCE, self.frame.columns)

    def test_independent_ratio_filters_and_common_scope(self):
        expr = ratio(n=aggregate(filters=[condition('Irrig2023', 'N')]))
        self.assertEqual(self.execute(expr)['result']['rows'], [{'value': 60.}])
        scoped = q.canonical_expression(expr, [condition('COUNTY', 'North')])
        self.assertAlmostEqual(self.execute(scoped)['result']['rows'][0]['value'], 200/3)
        self.assertEqual(expr['denominator']['filters'], [])

    def test_share_subset_and_dimensions_are_enforced(self):
        with self.assertRaisesRegex(q.QueryContractError, 'subset'):
            self.execute(ratio(d=aggregate(filters=[condition('COUNTY', 'North')])))
        with self.assertRaisesRegex(q.QueryContractError, 'unit_mismatch'):
            self.execute(ratio(d=aggregate('count', 'ALG_ID')))

    def test_general_ratio_can_exceed_one(self):
        result = self.execute(ratio(n=aggregate(), d=aggregate(filters=[condition('COUNTY', 'North')]),
                                    require_subset=False, scale=1))
        self.assertAlmostEqual(result['result']['rows'][0]['value'], 10/3)

    def test_zero_denominator_is_undefined(self):
        filters = [condition('COUNTY', 'North'), condition('CROP2023', 'Gamma')]
        result = self.execute(ratio(n=aggregate(filters=filters), d=aggregate(filters=filters)))
        self.assertIsNone(result['result']['rows'][0]['value'])
        self.assertIn('undefined', q.render(result))

    def test_count_empty_is_zero_and_count_nonnull_is_distinct(self):
        frame = self.frame.copy();frame.loc[0, 'ALG_ID'] = None
        self.assertEqual(self.execute(aggregate('count', 'ALG_ID'), frame)['result']['rows'][0]['value'], 4)
        self.assertEqual(self.execute(aggregate('count_nonnull', 'ALG_ID'), frame)['result']['rows'][0]['value'], 3)
        self.assertEqual(self.execute(aggregate('count', 'ALG_ID', filters=[condition('ALG_ID', 'absent')]))['result']['rows'][0]['value'], 0)

    def test_ties_permutation_and_direction(self):
        expr = aggregate(group_by=['CROP2023'], limit=2)
        a = self.execute(expr)['result']['rows']
        b = self.execute(expr, self.frame.sample(frac=1, random_state=11))['result']['rows']
        self.assertEqual(a, b)
        self.assertEqual([(r['CROP2023'], r['rank']) for r in a], [('Gamma', 1), ('Alpha', 2), ('Beta', 2)])
        asc = self.execute(dict(expr, order='asc', limit=1))['result']['rows']
        self.assertEqual([r['CROP2023'] for r in asc], ['Alpha', 'Beta'])

    def test_invalid_enum_is_error_not_empty_inventory(self):
        with self.assertRaisesRegex(q.QueryContractError, 'allowed_values'):
            self.execute(aggregate(filters=[condition('FSAID_VERSION', 'invented')]))

    def test_missing_sum_and_nonfinite_are_not_zero(self):
        for value in [None, float('inf')]:
            frame=self.frame.copy();frame.loc[0, 'ACRES2023']=value
            with self.assertRaises(q.QueryContractError): self.execute(aggregate(), frame)

    def test_receipt_binds_source_scope_and_values(self):
        expr=aggregate();fact=self.execute(expr)
        self.assertTrue(q.verify_receipt(fact, expr, SOURCE))
        self.assertFalse(q.verify_receipt(fact, expr, dict(SOURCE, fsaid_base_year=2012)))
        self.assertFalse(q.verify_receipt(fact, aggregate(filters=[condition('COUNTY', 'South')]), SOURCE))
        altered=copy.deepcopy(fact);altered['result']['rows'][0]['value']=99
        self.assertFalse(q.verify_receipt(altered, expr, SOURCE))

    def test_scalar_alias_adapter_matches_semantics_not_name(self):
        args={'filters': [], 'aggregates': [{'col':'ACRES2023','func':'sum','as':'arbitrary_alias'}]}
        result={'aggregate':{'arbitrary_alias':100.},'matched_parcels':4,'data_version':SOURCE}
        fact=q.adapt_scalar_query(args,result,aggregate())
        self.assertTrue(q.verify_receipt(fact,aggregate(),SOURCE))
        self.assertIsNone(q.adapt_scalar_query(args,result,aggregate('mean')))
        self.assertIsNone(q.adapt_scalar_query(args,result,aggregate(filters=[condition('COUNTY','North')])))

    def test_host_render_uses_bound_year_and_result(self):
        text=q.render(self.execute(aggregate()))
        self.assertIn('100 acres',text)
        self.assertIn('base year 2011',text)

    def test_planner_expressions_and_tools_share_schema(self):
        tool=next(t['function'] for t in crop._TOOLS if t['function']['name']=='parcel_expression')
        self.assertEqual(tool['parameters']['properties']['expression'], q.expression_schema(crop._PARCEL_FIELDS))
        ranking=next(t['function'] for t in crop._TOOLS if t['function']['name']=='rank_crops')
        allowed=ranking['parameters']['properties']['rankings']['items']['properties']['select']['items']['enum']
        self.assertIn('crop',allowed);self.assertNotIn('CROP2023',allowed)

    def test_unresolved_filter_cannot_disappear_into_a_broad_query(self):
        raw={'is_data_question':True,'filters':[{'field':'COUNTY','op':'eq','value':'absent county'}],
             'requested_outputs':[{'id':'total','operation':'sum','field':'ACRES2023','requires_evidence':True,
                                   'preferred_tool':'query_parcels','expression':aggregate()}]}
        with patch.object(crop,'_controlled_value_catalog',return_value={'COUNTY':['North','South']}):
            spec=crop._normalize_question_spec(raw,[{'role':'user','content':'Return the requested total.'}])
        self.assertTrue(spec['query_contract_errors'])
        self.assertEqual(crop._compile_expression_queries(spec),[])
        self.assertEqual(crop._compile_question_spec_queries(spec),[])

    def test_scalar_nonsemantic_display_options_do_not_change_contract(self):
        self.assertEqual(q.canonical_expression(aggregate(limit=50,order='asc',include_ties=False)),
                         q.canonical_expression(aggregate(limit=1,order='desc',include_ties=True)))

    def test_complete_host_delivery_requires_all_outputs_and_no_conflict(self):
        expr=aggregate();fact=self.execute(expr)
        spec={'requested_outputs':[{'id':'result','expression':expr}], 'filters':[], 'answer_language':'en'}
        ledger=[{'id':'e1','tool':'parcel_expression','result':{'fact':fact}}]
        with patch.object(crop,'_runtime_data_meta',return_value=SOURCE):
            self.assertIn('100 acres',crop._typed_result_delivery(spec,ledger)['reply'])
            self.assertIsNone(crop._typed_result_delivery(dict(spec,query_contract_errors=['unresolved']),ledger))
            self.assertIsNone(crop._typed_result_delivery(dict(spec,requested_outputs=spec['requested_outputs']+[{'id':'other','expression':None}]),ledger))
            other=q.receipt(expr,dict(fact['result'],rows=[{'value':99}]),SOURCE)
            self.assertIsNone(crop._typed_result_delivery(spec,ledger+[{'id':'e2','tool':'parcel_expression','result':{'fact':other}}]))

    def test_full_run_chat_compiles_and_delivers_without_model_proof_fields(self):
        expr=ratio()
        spec={'requested_outputs':[{'id':'result','expression':expr,'requires_evidence':True,'preferred_tool':'parcel_expression'}],
              'filters':[],'answer_language':'en','enforce':True,'required_tools':[],'context_tools':[]}
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ,{'CROP_TRACE_DIR':d,'OPENAI_API_KEY':'test-only',
                  'CROP_CHAT_LLM_BACKEND':'openai_api','CROP_SCHEMA_MODE':'legacy_plan','PIPELINE_COST_LEDGER_PATH':d+'/cost.sqlite3'}), \
             patch.object(crop,'_df',return_value=self.frame),patch.object(crop,'_runtime_data_meta',return_value=SOURCE), \
             patch.object(crop,'_plan_question',return_value=spec),patch.object(crop,'_create_model_completion') as api:
            result=crop.run_chat([{'role':'user','content':'What proportion is in the requested subset?'}],{})
            self.assertEqual(result['meta']['answer_mode'],'typed_result')
            self.assertIn('40%',result['reply']);api.assert_not_called()


if __name__ == '__main__':
    unittest.main()
