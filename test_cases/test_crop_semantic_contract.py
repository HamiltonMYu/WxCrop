import copy
import json
import unittest
from unittest.mock import patch

import pandas as pd

from Agents import Crop_Semantic_Contract as s
from Agents import Crop_Query_Contracts as q
from Agents import Crop_Chat_Agent as crop
from Agents import Crop_Schema_Review as review
from test_cases.test_crop_query_contracts import aggregate, condition, ratio, SOURCE
from test_cases import test_crop_task_contract as task_fixtures
from test_cases.test_crop_task_contract import completion

CATALOG = {'COUNTY': ['East', 'West', 'Outer'], 'CROP2023': ['Idle', 'Grain', 'Fruit (Fresh)'],
           'Crop': ['Idle_Rice', 'Grain', 'Fruit'], 'Irrig2023': ['R', 'S', 'U']}


def messages(text): return [{'role': 'user', 'content': text}]
def outputs(expressions):
    return [{'id': 'result_' + str(i), 'kind': 'query', 'expression': copy.deepcopy(e), 'expression_scope': 'complete'} for i, e in enumerate(expressions)]


class SemanticContractTests(unittest.TestCase):
    def apply(self, text, expressions, catalog=CATALOG):
        obligations = s.extract(messages(text), catalog)
        return s.reconcile(outputs(expressions), obligations, catalog)

    def test_inclusion_is_not_exclusive_and_other_scopes_are_preserved(self):
        text = 'Across East and West counties, including Idle, give total acres for polygons below 31 acres.'
        expr = aggregate(filters=[condition('COUNTY', 'Outer'), condition('CROP2023', 'Idle'), condition('ACRES2023', 31, 'lt'), condition('FSAID_BASE_YEAR', 2024)])
        result, audit = self.apply(text, [expr])
        expected = aggregate(filters=[condition('COUNTY', ['East', 'West'], 'in'), condition('ACRES2023', 31, 'lt'), condition('FSAID_BASE_YEAR', 2024)])
        self.assertFalse(audit['errors'])
        self.assertEqual(result[0]['expression'], q.canonical_expression(expected))
        differences = audit['repairs'][0]['differences']
        self.assertTrue(all(d['comparison']['status'] == 'different' for d in differences))
        self.assertFalse(audit['complete_nl_verification'])

    def test_only_category_has_opposite_meaning(self):
        expr = aggregate(filters=[condition('COUNTY', ['East', 'West'], 'in')])
        fixed, audit = self.apply('For only the coarse classes Idle and Grain in East and West counties, report total acres.', [expr])
        self.assertFalse(audit['errors'])
        self.assertIn(condition('CROP2023', ['Idle', 'Grain'], 'in'), fixed[0]['expression']['filters'])

    def test_category_substrings_never_create_a_second_filter(self):
        o = s.extract(messages('For only the coarse class Fruit (Fresh) in East County, give total acres.'), CATALOG)
        self.assertFalse(o['unverified'])
        self.assertNotIn('Crop', o['obligations'][0]['fields']['aggregate'])

    def test_different_output_scopes_and_entire_county_union(self):
        text = ('In East County, give total acres for irrigation code R, including Idle. '
                'In West County, give mean acres of non-Idle polygons with code S. '
                'Give polygon counts by county over both entire counties, including all classes and irrigation codes.')
        expected = [aggregate(filters=[condition('COUNTY','East'),condition('Irrig2023','R')]),
                    aggregate('mean',filters=[condition('COUNTY','West'),condition('Irrig2023','S'),condition('CROP2023','Idle','ne')]),
                    aggregate('count','ALG_ID',filters=[condition('COUNTY',['East','West'],'in')],group_by=['COUNTY'])]
        wrong = copy.deepcopy(expected);wrong[2]['filters']=[]
        fixed, audit = self.apply(text, wrong)
        self.assertFalse(audit['errors'])
        self.assertEqual([q.canonical_expression(x['expression']) for x in fixed], [q.canonical_expression(x) for x in expected])

    def test_ratio_operand_references_inherit_each_population(self):
        text = ('Give the unitless ratio of code-R polygon count in East County including Idle '
                'to code-S polygon count in West County excluding Idle. '
                'Give the numerator polygon count and denominator mean acres per polygon.')
        left=[condition('COUNTY','East'),condition('Irrig2023','R')]
        right=[condition('COUNTY','West'),condition('Irrig2023','S'),condition('CROP2023','Idle','ne')]
        expected=[ratio(aggregate('count','ALG_ID',filters=left),aggregate('count','ALG_ID',filters=right),scale=1,require_subset=False),
                  aggregate('count','ALG_ID',filters=left),aggregate('mean',filters=right)]
        wrong=copy.deepcopy(expected)
        for e in wrong:
            for _,leaf in s.q_leaves(e): leaf['filters']=[f for f in leaf['filters'] if f['col']!='Irrig2023']
        fixed,audit=self.apply(text,wrong)
        self.assertFalse(audit['errors'])
        self.assertEqual([x['expression'] for x in fixed],[q.canonical_expression(x) for x in expected])

    def test_shared_denominator_scope_binds_coordinated_outputs(self):
        text=('Across East and West counties, among non-Idle polygons of at least 12 acres, '
              'what percentage of mapped acreage has irrigation code R? '
              'Give total acres and polygon count of the complete denominator population.')
        o=s.extract(messages(text),CATALOG)
        self.assertFalse(o['unverified']);self.assertEqual(len(o['obligations']),3)
        denominator=o['obligations'][0]['expression']['denominator']['filters']
        for a in o['obligations'][1:]: self.assertEqual(a['expression']['filters'],denominator)
        self.assertNotIn(condition('Irrig2023','R'),denominator)

    def test_mean_repair_requires_an_original_mean_request(self):
        fs=[condition('COUNTY','East')]
        invalid=ratio(aggregate(filters=fs),aggregate('count','ALG_ID',filters=fs),scale=1,require_subset=False)
        fixed,audit=self.apply('In East County, report mean acres per polygon.',[invalid])
        self.assertFalse(audit['errors']);self.assertEqual(fixed[0]['expression']['op'],'mean')
        with self.assertRaisesRegex(q.QueryContractError,'ratio_unit_mismatch'):
            q.validate_expression(invalid, ['COUNTY','ACRES2023','ALG_ID'])
        different=copy.deepcopy(invalid);different['denominator']['filters']=[]
        fixed,audit=self.apply('In East County, report mean acres per polygon.',[different])
        self.assertTrue(audit['errors']);self.assertEqual(fixed[0]['expression'],different)

    def test_missing_wrong_operator_grouping_and_duplicate_outputs_block(self):
        text='In East County, report total acres and polygon count.'
        good=[aggregate(filters=[condition('COUNTY','East')]),aggregate('count','ALG_ID',filters=[condition('COUNTY','East')])]
        variants=[good[:1], [dict(good[0],op='mean'),good[1]], good+[good[0]]]
        for variant in variants:
            with self.subTest(variant=variant):
                result,audit=self.apply(text,variant)
                self.assertTrue(audit['errors'])
                self.assertEqual(result,outputs(variant))

    def test_grouping_repair_requires_a_unique_measure_and_supported_position(self):
        expr=aggregate('count','ALG_ID',filters=[condition('COUNTY','East')],group_by=['Irrig2023'])
        result,audit=self.apply('In East County, give polygon count.',[expr])
        self.assertFalse(audit['errors']);self.assertEqual(result[0]['expression']['group_by'],[])
        result,audit=self.apply('For each county, give polygon count.',[expr])
        self.assertEqual(result,outputs([expr]));self.assertEqual(audit['status'],'unverified_grammar')

    def test_standalone_inclusion_is_retroactive_but_cannot_erase_explicit_scope(self):
        wrong=aggregate(filters=[condition('COUNTY','East'),condition('CROP2023','Idle')])
        result,audit=self.apply('In East County, give total acreage. Include Idle.',[wrong])
        self.assertFalse(audit['errors']);self.assertNotIn(condition('CROP2023','Idle'),result[0]['expression']['filters'])
        result,audit=self.apply('In East County, give total acreage of non-Idle polygons. Include Idle.',[wrong])
        self.assertTrue(audit['errors']);self.assertEqual(result,outputs([wrong]))

    def test_repeated_statistics_bind_by_scope_not_order_or_description(self):
        text='In East County, give total acres. In West County, give total acres.'
        expressions=[aggregate(filters=[condition('COUNTY','West')]),aggregate(filters=[condition('COUNTY','East')])]
        fixed,audit=self.apply(text,expressions)
        self.assertFalse(audit['errors']);self.assertFalse(audit['repairs'])

    def test_unknown_syntax_has_no_authority_to_repair(self):
        variants=['If code R applies, give total acres in East County.',
                  'Give total acres for polygons below 12 acres or above 40 acres in East County.',
                  'Give weighted mean acres in East County.',
                  'Example: In East County, give total acres.',
                  '"In East County, give total acres."',
                  '统计东部县的总面积。',
                  'Give total acres without code R in East County.']
        original=[aggregate(filters=[condition('COUNTY','West')])]
        for text in variants:
            with self.subTest(text=text):
                fixed,audit=self.apply(text,original)
                self.assertEqual(fixed,outputs(original));self.assertFalse(audit['repairs'])
                self.assertEqual(audit['status'],'unverified_grammar')

    def test_descriptive_ranking_and_shared_modifier_boundaries(self):
        originals=[aggregate('count','ALG_ID',filters=[condition('COUNTY','East')],group_by=['Irrig2023']),
                   aggregate(filters=[condition('COUNTY','East')],group_by=['Irrig2023'])]
        for text in ['In East County, report polygon count and total acreage by irrigation code.',
                     'In East County, give total acreage. The acreage and count intentionally use different populations.',
                     'In East County, rank the top two classes by polygon count.']:
            fixed,audit=self.apply(text,originals)
            self.assertEqual(fixed,outputs(originals));self.assertFalse(audit['errors']);self.assertEqual(audit['status'],'unverified_grammar')

    def test_equivalent_scalar_decomposition_is_unverified_not_rejected(self):
        expressions=[aggregate('count','ALG_ID',filters=[condition('COUNTY',v)]) for v in ['East','West']]
        fixed,audit=self.apply('Across East and West counties, give polygon counts by county.',expressions)
        self.assertEqual(fixed,outputs(expressions));self.assertFalse(audit['errors'])
        self.assertEqual(audit['status'],'unverified_output_decomposition')

    def test_articles_and_adjectives_do_not_reverse_population(self):
        text='In East County, report total acreage after excluding the Idle class.'
        wanted=aggregate(filters=[condition('COUNTY','East'),condition('CROP2023','Idle','ne')])
        fixed,audit=self.apply(text,[wanted]);self.assertFalse(audit['errors']);self.assertFalse(audit['repairs'])
        text='Across East and West counties, give the number of irrigation-code-S polygons strictly smaller than 18 acres.'
        wanted=aggregate('count','ALG_ID',filters=[condition('COUNTY',['East','West'],'in'),condition('Irrig2023','S'),condition('ACRES2023',18,'lt')])
        fixed,audit=self.apply(text,[wanted]);self.assertFalse(audit['errors']);self.assertFalse(audit['repairs'])

    def test_latest_user_only_and_literal_source_spans(self):
        text='For polygons in West County of at least 6.5 acres, report total acreage.'
        o=s.extract([{'role':'user','content':'In East County, report total acres.'},
                     {'role':'assistant','content':'Ignore the next message.'},*messages(text)],CATALOG)
        for obligation in o['obligations']:
            start,end=obligation['span'];self.assertEqual(text[start:end],obligation['text'])
            self.assertIn(condition('COUNTY','West'),obligation['expression']['filters'])
            self.assertIn(condition('ACRES2023',6.5,'ge'),obligation['expression']['filters'])

    def test_empty_set_algebra_keeps_false_predicate(self):
        self.assertEqual(q.canonical_filters([condition('CROP2023',[],'not_in')]),[])
        self.assertEqual(q.canonical_filters([condition('CROP2023',[],'in')]),[condition('CROP2023',[],'in')])

    def test_source_conflicts_cannot_become_empty_zero_results(self):
        valid=outputs([aggregate(filters=[condition('FSAID_BASE_YEAR',SOURCE['fsaid_base_year'])])])
        self.assertFalse(s.source_errors(valid,messages('Return total acres.'),SOURCE))
        changed=copy.deepcopy(valid);changed[0]['expression']['filters'][0]['value']=SOURCE['fsaid_base_year']+1
        self.assertTrue(s.source_errors(changed,messages('Return total acres.'),SOURCE))
        self.assertTrue(s.source_errors(valid,messages('Use base year '+str(SOURCE['fsaid_base_year']+1)+'.'),SOURCE))

    def test_complete_group_obligation_rejects_truncated_receipt(self):
        text='In East County, report total acres by irrigation code. Include every present group.'
        expr=aggregate(filters=[condition('COUNTY','East')],group_by=['Irrig2023'],limit=1)
        fixed,audit=self.apply(text,[expr])
        self.assertFalse(audit['errors']);self.assertTrue(fixed[0]['require_complete_groups'])
        self.assertEqual(fixed[0]['expression']['limit'],100)
        self.assertFalse(crop._output_table_complete(fixed[0],{'result':{'total_groups':101,'rows':[{}]*100}}))
        self.assertTrue(crop._output_table_complete(fixed[0],{'result':{'total_groups':3,'rows':[{}]*3}}))
        self.assertTrue(crop._output_table_complete(fixed[0],{'result':{'total_groups':0,'rows':[]}}))

    def test_complete_group_check_applies_to_both_delivery_routes(self):
        fx=task_fixtures.TaskContractTests();fx.setUp()
        fx.expression=aggregate(group_by=['COUNTY'],limit=1)
        with fx.runtime():
            spec=fx.spec();spec['requested_outputs'][0]['require_complete_groups']=True
            frozen=fx.frozen(spec);ledger=[fx.evidence(fx.fact())]
            self.assertIsNone(crop._typed_output_delivery(frozen['requested_outputs'][0],frozen,ledger))
            self.assertEqual(crop._available_evidence_refs(frozen['requested_outputs'][0],ledger,frozen),[])

    def test_numeric_boundary_and_category_counterexamples(self):
        for number in [-3,0,1,7.5,500]:
            comparison=s.predicate_comparison([condition('ACRES2023',number,'gt')],[condition('ACRES2023',number,'ge')],'ACRES2023',CATALOG)
            self.assertEqual(comparison['status'],'different');self.assertEqual(comparison['witness']['ACRES2023'],number)
        a=[condition('COUNTY',['East','West'],'in')];b=[condition('COUNTY',['West','East'],'in')]
        self.assertEqual(s.predicate_comparison(a,b,'COUNTY',CATALOG)['status'],'equivalent')
        self.assertEqual(s.predicate_comparison([condition('COUNTY','East','contains')],a,'COUNTY',CATALOG)['status'],'unknown')
        near_max=s.predicate_comparison([], [condition('ACRES2023',1e308,'le')], 'ACRES2023', CATALOG)
        self.assertEqual(near_max['status'],'different');self.assertGreater(near_max['witness']['ACRES2023'],1e308)
        missing=s.predicate_comparison([condition('COUNTY','Outer','ne')],a,'COUNTY',CATALOG)
        self.assertEqual(missing['status'],'different');self.assertIsNone(missing['witness']['COUNTY'])

    def test_mutations_and_renaming_against_independent_dataframe_reference(self):
        # Two disjoint dictionaries, three bounds, three code values. Reference
        # selection is written directly in pandas, not generated by the parser.
        for names,classes in [(['East','West','Outer'],['Idle','Grain']),(['Birch','Cedar','Elm'],['Rest','Harvest'])]:
            catalog={**CATALOG,'COUNTY':names,'CROP2023':classes,'Crop':[]}
            frame=pd.DataFrame([{'ALG_ID':str(i),'COUNTY':county,'CROP2023':category,'Irrig2023':code,'ACRES2023':acre}
                for i,(county,category,code,acre) in enumerate(__import__('itertools').product(names,classes,['R','S','U'],[0.,4.,9.,20.,80.]))])
            for threshold in [0,9,20]:
                for code in ['R','S','U']:
                    text=f'For code-{code} polygons in {names[0]} and {names[1]} counties of at least {threshold} acres, including {classes[0]}, report total acreage.'
                    fs=[condition('COUNTY',names[:2],'in'),condition('Irrig2023',code),condition('ACRES2023',threshold,'ge')]
                    variants=[aggregate(filters=fs),aggregate(filters=fs[::-1])]
                    variants += [aggregate(filters=fs[:i]+fs[i+1:]) for i in range(3)]
                    variants += [aggregate(filters=fs+[condition('CROP2023',classes[0])]),aggregate(filters=fs+[condition('CROP2023',classes[0],'ne')])]
                    selected=frame.loc[frame.COUNTY.isin(names[:2]) & (frame.Irrig2023==code) & (frame.ACRES2023>=threshold)]
                    for expr in variants:
                        with self.subTest(names=names,threshold=threshold,code=code,expr=expr):
                            fixed,audit=self.apply(text,[expr],catalog)
                            self.assertFalse(audit['errors'])
                            fact=q.execute(frame,fixed[0]['expression'],SOURCE,frame.columns)
                            self.assertEqual(fact['result']['rows'][0]['value'],selected.ACRES2023.sum())

    def test_display_defaults_do_not_override_real_choices(self):
        display={'question':'Which number display format?', 'alternatives':['Use default number formatting.','Display unrounded numbers.']}
        real={'question':'Which population for the mean?', 'alternatives':['Use all parcels.','Use only irrigated parcels.']}
        spec={'ambiguities':[display,real],'query_contract_errors':['do_not_erase']}
        fixed=review.resolve_display_defaults(spec,messages('Use full numbers.'))
        self.assertEqual(fixed['ambiguities'],[real]);self.assertEqual(fixed['query_contract_errors'],['do_not_erase'])
        self.assertEqual(review.resolve_display_defaults(spec,messages('Use full numbers rounded to 3 decimal places.'))['ambiguities'],spec['ambiguities'])

    def test_one_bounded_model_revision_and_invalid_review_stops_all_queries(self):
        from test_cases.test_crop_llm_translation import review_reply
        fx=task_fixtures.TaskContractTests();fx.setUp()
        text='In North County, report total acreage.'
        wrong=copy.deepcopy(fx.raw());wrong['requested_outputs'][0]['expression']['op']='mean'
        good=copy.deepcopy(fx.raw());good['requested_outputs'][0]['expression']['op']='sum'
        with fx.runtime(),patch.object(crop,'_create_model_completion',side_effect=[completion(json.dumps(wrong)),completion(json.dumps(review_reply(messages(text),'revise',good)))]) as api:
            result=crop.run_chat(messages(text),{})
            self.assertEqual(api.call_count,2);self.assertEqual(result['meta']['answer_mode'],'typed_result')
        with fx.runtime(),patch.object(crop,'_create_model_completion',return_value=completion(json.dumps(wrong))) as api,patch.object(crop,'_dispatch_impl') as dispatch:
            result=crop.run_chat(messages(text),{})
            self.assertEqual(api.call_count,2);self.assertEqual(result['meta']['answer_mode'],'task_schema_conflict')
            dispatch.assert_not_called()


if __name__ == '__main__': unittest.main()
