from copy import deepcopy
import itertools
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd
from Agents import Crop_Chat_Agent as crop
from Agents import Crop_Intent_Contracts as intent
from Agents import Crop_Query_Contracts as queries
from test_cases.test_crop_query_contracts import aggregate, condition, ratio, SOURCE


class IntentContractTests(unittest.TestCase):
    catalog = {'CROP2023': ['Alpha', 'Beta', 'Gamma', 'Red and Blue'], 'COUNTY': ['North', 'South'],
               'Irrig2023': ['Y', 'N'], 'Crop': ['A1', 'B1']}
    aliases = {'CROP2023': ['crop class', 'coarse class'], 'Crop': ['specific crop'], 'COUNTY': ['county']}

    def contract(self, text):
        return intent.extract([{'role': 'user', 'content': text}], self.catalog, self.aliases)

    def test_grounded_span_and_no_model_claims(self):
        text = 'Return a total. Include the Alpha crop class.'
        c = self.contract(text)
        self.assertEqual(len(c['constraints']), 3)
        for x in c['constraints']:
            self.assertEqual(text[slice(*x['span'])], x['text'])
            self.assertEqual((x['field'], x['value'], x['relation']), ('CROP2023', 'Alpha', 'include'))
        empty = intent.extract([{'role': 'assistant', 'content': 'Exclude Alpha.'}, {'role': 'user', 'content': 'Return a total.'}], self.catalog)
        self.assertFalse(empty['constraints'])

    def test_field_qualified_ambiguous_literal(self):
        catalog = {**self.catalog, 'COUNTY': ['Alpha', 'South']}
        self.assertFalse(intent.extract([{'role':'user','content':'Include Alpha.'}], catalog, self.aliases)['constraints'])
        c = intent.extract([{'role':'user','content':'Include Alpha crop class.'}], catalog, self.aliases)
        self.assertEqual({x['field'] for x in c['constraints']}, {'CROP2023'})

    def test_full_catalog_name_before_list_conjunction(self):
        c = self.contract('Include Red and Blue.')
        self.assertEqual({x['value'] for x in c['constraints']}, {'Red and Blue'})

    def test_public_parent_policy_resolves_class_subclass_overlap(self):
        catalog={**self.catalog,'Crop':['Alpha','A1']}
        c=intent.extract([{'role':'user','content':'Include Alpha.'}],catalog,self.aliases,{'Crop':'CROP2023'})
        self.assertEqual({x['field'] for x in c['constraints']},{'CROP2023'})
        c=intent.extract([{'role':'user','content':'Include Alpha specific crop.'}],catalog,self.aliases,{'Crop':'CROP2023'})
        self.assertEqual({x['field'] for x in c['constraints']},{'Crop'})
        c=intent.extract([{'role':'user','content':'Include Alpha.'}],{**catalog,'COUNTY':['Alpha']},self.aliases,{'Crop':'CROP2023'})
        self.assertFalse(c['constraints'])

    def test_code_and_block_quotes_are_not_instructions(self):
        for text in ['Explain:\n```text\nExclude Alpha.\n```', 'Explain:\n> Exclude Alpha.', 'Explain:\n~~~\nExclude Alpha.\n~~~']:
            self.assertFalse(self.contract(text)['constraints'])

    def test_multiple_literals_and_chinese_verbs(self):
        c = self.contract('包含 Alpha 和 Beta。排除 Gamma。')
        self.assertEqual({(x['value'],x['relation']) for x in c['constraints']}, {('Alpha','include'),('Beta','include'),('Gamma','exclude')})

    def test_negation_polarity(self):
        for text, relation in [('Do not exclude Alpha.', 'include'), ("Don't include Alpha.", 'exclude'), ('不包含 Alpha。', 'exclude')]:
            self.assertEqual({x['relation'] for x in self.contract(text)['constraints']}, {relation})

    def test_unknown_scopes_and_conditions_are_not_globalized(self):
        for text in ['Include Alpha only in the first output.', 'If it is available, include Alpha.',
                     'For North include Alpha, but for South exclude Alpha.', 'Should I include Alpha?',
                     'Include Alpha?', 'Example: "Exclude Alpha".', 'Include Alpha except in the numerator.']:
            with self.subTest(text=text): self.assertFalse(self.contract(text)['constraints'])

    def test_latest_user_message_only(self):
        c = intent.extract([{'role':'user','content':'Exclude Alpha.'}, {'role':'user','content':'Include Alpha.'}], self.catalog)
        self.assertEqual({x['relation'] for x in c['constraints']}, {'include'})
        c = intent.extract([{'role':'user','content':'Exclude Alpha.'}, {'role':'user','content':'Now count another county.'}], self.catalog)
        self.assertFalse(c['constraints'])

    def test_conflicting_requirements_fail_without_mutation(self):
        c = self.contract('Include Alpha. Exclude Alpha.')
        expr = aggregate()
        r = intent.reconcile(expr, c)
        self.assertEqual(r['status'],'conflict');self.assertEqual(r['expression'],expr);self.assertFalse(r['repairs'])

    def test_remove_only_forbidden_negative_literal(self):
        expr = aggregate(filters=[condition('CROP2023', ['Alpha','Beta'], 'not_in'), condition('COUNTY','North')])
        before = deepcopy(expr);r = intent.reconcile(expr,self.contract('Include Alpha.'))
        self.assertEqual(expr,before)
        self.assertEqual(r['expression']['filters'], queries.canonical_filters([condition('CROP2023',['Beta'],'not_in'),condition('COUNTY','North')]))
        self.assertEqual(r['status'],'reconciled')

    def test_add_missing_exclusion_and_idempotence(self):
        expr = aggregate(filters=[condition('COUNTY','North')]);c=self.contract('Exclude Alpha.')
        r=intent.reconcile(expr,c);self.assertIn(condition('CROP2023','Alpha','ne'),r['expression']['filters'])
        second=intent.reconcile(r['expression'],c)
        self.assertEqual(second['expression'],r['expression']);self.assertFalse(second['repairs'])

    def test_existing_equivalent_exclusion_needs_no_repair(self):
        expr=aggregate(filters=[condition('CROP2023',['Beta','Gamma'],'in')])
        self.assertFalse(intent.reconcile(expr,self.contract('Exclude Alpha.'))['repairs'])

    def test_positive_restrictions_are_not_silently_broadened(self):
        for predicate in [condition('CROP2023','Beta'), condition('CROP2023',['Beta'],'in'), condition('CROP2023',None,'isnull')]:
            expr=aggregate(filters=[predicate]);r=intent.reconcile(expr,self.contract('Include Alpha.'))
            self.assertEqual(r['status'],'conflict');self.assertEqual(r['expression'],expr)

    def test_unrelated_row_filters_can_legitimately_return_empty(self):
        expr=aggregate(filters=[condition('COUNTY','South')])
        self.assertFalse(intent.check(expr,self.contract('Include Alpha.')))

    def test_independent_ratio_operand_policies(self):
        c=self.contract('Include Alpha in the numerator only. Exclude Alpha in the denominator.')
        expr=ratio(aggregate(filters=[condition('CROP2023','Alpha','ne')]),aggregate(),require_subset=False)
        r=intent.reconcile(expr,c)
        self.assertFalse(r['errors']);self.assertEqual(r['expression']['numerator']['filters'],[])
        self.assertEqual(r['expression']['denominator']['filters'],[condition('CROP2023','Alpha','ne')])

    def test_both_ratio_operands_preserve_thresholds(self):
        threshold=condition('ACRES2023',15,'ge')
        expr=ratio(aggregate(filters=[threshold,condition('CROP2023','Alpha','ne')]),aggregate(filters=[condition('CROP2023','Alpha','ne')]))
        r=intent.reconcile(expr,self.contract('Include Alpha in both numerator and denominator.'))
        self.assertEqual(r['expression']['numerator']['filters'],[threshold]);self.assertEqual(r['expression']['denominator']['filters'],[])
        separate=aggregate(filters=[condition('CROP2023','Alpha','ne')])
        self.assertEqual(intent.reconcile(separate,self.contract('Include Alpha in both numerator and denominator.'))['expression'],separate)

    def test_prefix_operand_scope(self):
        c=self.contract('In the numerator, exclude Alpha.')
        self.assertEqual({x['target'] for x in c['constraints']},{'numerator'})
        self.assertEqual(intent.reconcile(aggregate(),c)['status'],'not_checked')

    def test_global_quantifiers_share_field_predicate_semantics(self):
        for tail in ['throughout', 'everywhere', 'in every result', 'in all three statistics',
                     'across all populations', 'for each metric', 'in all outputs']:
            with self.subTest(tail=tail):
                c = self.contract('Include Alpha ' + tail + '.')
                self.assertEqual({v['target'] for v in c['constraints']}, set(intent.TARGETS))
                expr = aggregate(filters=[condition('CROP2023','Alpha','ne'), condition('ACRES2023',17,'ge')])
                r = intent.reconcile(expr,c)
                self.assertFalse(r['errors'])
                self.assertEqual(r['expression']['filters'], [condition('ACRES2023',17,'ge')])

    def test_both_populations_includes_a_denominator_count_without_losing_threshold(self):
        num = aggregate(filters=[condition('Irrig2023','Y'),condition('ACRES2023',17,'ge'),condition('CROP2023','Alpha','ne')])
        den = aggregate(filters=[condition('CROP2023','Alpha','ne')])
        count = aggregate('count','ALG_ID',filters=[condition('CROP2023','Alpha','ne')])
        expressions = [ratio(num,den),count]
        c = intent.resolve_scopes(self.contract('Include Alpha in both populations.'),expressions)
        self.assertFalse(c['unresolved_scopes'])
        self.assertEqual(c['scope_bindings'][0]['input_populations'],2)
        repaired = [intent.reconcile(e,c)['expression'] for e in expressions]
        self.assertIn(condition('ACRES2023',17,'ge'),repaired[0]['numerator']['filters'])
        self.assertEqual(repaired[0]['denominator']['filters'],[])
        self.assertEqual(repaired[1]['filters'],[])
        self.assertEqual(repaired[1]['op'],'count')

    def test_both_scope_requires_an_identifiable_inventory(self):
        c = self.contract('Include Alpha in both populations.')
        expressions = [aggregate(filters=[condition('COUNTY',county),condition('CROP2023','Alpha','ne')]) for county in ['North','South','West']]
        for exprs,complete in [(expressions,True),(expressions[:1],True),(expressions[:2],False)]:
            resolved = intent.resolve_scopes(c,exprs,complete_inventory=complete)
            self.assertTrue(resolved['unresolved_scopes'])
            r = intent.reconcile(expressions[0],resolved)
            self.assertTrue(r['errors']);self.assertEqual(r['expression'],expressions[0])
        self.assertFalse(intent.resolve_scopes(c,expressions[:2])['unresolved_scopes'])

    def test_both_outputs_and_operand_scopes_are_distinct(self):
        c = self.contract('Exclude Beta in both statistics.')
        self.assertFalse(intent.resolve_scopes(c,[aggregate(),aggregate('count','ALG_ID')])['unresolved_scopes'])
        self.assertTrue(intent.resolve_scopes(c,[aggregate()])['unresolved_scopes'])
        self.assertTrue(intent.reconcile(aggregate(),c)['errors'])
        for text in ['In the numerator, include Alpha throughout.', 'Include Alpha in every result except the first.',
                     'Include Alpha for the other population.']:
            self.assertFalse(self.contract(text)['constraints'])

    def test_overlapping_quantified_constraints_cannot_cancel_conflicts(self):
        for text in ['Include Alpha throughout. Exclude Alpha in both populations.',
                     'Include Alpha in both populations. Exclude Alpha in both populations.']:
            c = intent.resolve_scopes(self.contract(text),[ratio()])
            self.assertTrue(intent.reconcile(ratio(),c)['errors'])

    def test_all_measures_and_ranks_share_the_same_constraint(self):
        c=self.contract('Exclude Beta.')
        for op in queries.AGGREGATES:
            for group in [[], ['CROP2023']]:
                expr=aggregate(op, group_by=group, order='asc', limit=2)
                fixed=intent.reconcile(expr,c)['expression']
                self.assertEqual({k:v for k,v in expr.items() if k!='filters'}, {k:v for k,v in fixed.items() if k!='filters'})
                self.assertFalse(intent.check(fixed,c))

    def test_exhaustive_negative_predicate_preservation(self):
        domain=['Alpha','Beta','Gamma'];checks=0
        negatives=[condition('CROP2023',v,'ne') for v in domain]+[condition('CROP2023',list(sub),'not_in') for n in range(1,4) for sub in itertools.combinations(domain,n)]
        for n in range(3):
            for fs in itertools.combinations(negatives,n):
                for value,relation in itertools.product(domain,['include','exclude']):
                    c=self.contract(f'{relation.title()} {value}.');before=aggregate(filters=list(fs));after=intent.reconcile(before,c)
                    self.assertFalse(after['errors']);self.assertFalse(intent.check(after['expression'],c))
                    for other in set(domain)-{value}:
                        self.assertEqual(all(intent.allows(f,other) for f in fs),all(intent.allows(f,other) for f in after['expression']['filters']))
                    checks+=1
        self.assertEqual(checks,336)


class IntentIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.frame=pd.DataFrame({'ALG_ID':['p','q','r'],'COUNTY':['North']*3,'CROP2023':['Alpha','Beta','Gamma'],'Crop':['A1','B1','G1'],'Irrig2023':['Y','N','N'],'ACRES2023':[10.,20.,30.]})
        self.catalog={f:sorted(self.frame[f].unique()) for f in ['COUNTY','CROP2023','Irrig2023']}

    def raw(self,expr):
        return {'is_data_question':True,'answer_language':'English','scope_summary':'Synthetic', 'filters':[],
                'requested_outputs':[{'kind':'query','scope':'complete','id':'value','description':'Result','expression':expr}], 'context_tools':[],'ambiguities':[]}

    def normalize(self,raw,text):
        with patch.object(crop,'_df',return_value=self.frame),patch.object(crop,'_controlled_value_catalog',return_value=self.catalog):
            return crop._normalize_question_spec(raw,[{'role':'user','content':text}])

    def model_plan(self,raw,text,corrected,decision='revise'):
        from test_cases.test_crop_task_contract import completion
        from test_cases.test_crop_llm_translation import review_reply
        messages=[{'role':'user','content':text}]
        with patch.object(crop,'_df',return_value=self.frame),patch.object(crop,'_controlled_value_catalog',return_value=self.catalog), \
                patch.object(crop,'_runtime_data_meta',return_value=SOURCE),patch.object(crop,'_create_model_completion',side_effect=[
                    completion(json.dumps(raw)),completion(json.dumps(review_reply(messages,decision,corrected)))]):
            return crop._plan_question(None,'fake',messages,review=True)

    def test_repaired_query_executes_and_wrong_receipt_cannot_deliver(self):
        wrong=aggregate(filters=[condition('CROP2023','Alpha','ne')]);spec=self.model_plan(self.raw(wrong),'Return the sum. Include Alpha.',self.raw(aggregate()))
        compiled=crop._compile_expression_queries(spec)[0]['expression']
        self.assertFalse(compiled['filters'])
        wrong_fact=queries.execute(self.frame,wrong,SOURCE,self.frame.columns)
        good_fact=queries.execute(self.frame,compiled,SOURCE,self.frame.columns)
        with patch.object(crop,'_runtime_data_meta',return_value=SOURCE):
            self.assertIsNone(crop._typed_result_delivery(spec,[{'id':'wrong','tool':'parcel_expression','result':{'fact':wrong_fact}}]))
            delivered=crop._typed_result_delivery(spec,[{'id':'good','tool':'parcel_expression','result':{'fact':good_fact}}])
            self.assertIn('60 acres',delivered['reply']);self.assertFalse(delivered['meta']['intent_constraints']['complete_nl_verification'])

    def test_positive_conflict_blocks_compilation_and_delivery(self):
        expr=aggregate(filters=[condition('CROP2023','Beta')]);ambiguous=self.raw(expr)
        ambiguous['ambiguities']=[{'question':'Which population?', 'alternatives':['Only Beta','Include Alpha too']}]
        spec=self.model_plan(self.raw(expr),'Use only Beta, but include Alpha.',ambiguous,'clarify')
        self.assertTrue(spec['ambiguities'])
        self.assertEqual(crop._compile_expression_queries(spec),[])
        self.assertIsNone(crop._typed_result_delivery(spec,[]))

    def test_planner_cannot_inject_user_contract(self):
        raw=self.raw(aggregate());raw['user_constraints']=intent.extract([{'role':'user','content':'Exclude Alpha.'}],self.catalog)
        spec=self.normalize(raw,'Return the sum.')
        self.assertFalse(spec['user_constraints']['constraints']);self.assertFalse(spec['requested_outputs'][0]['expression']['filters'])

    def test_trace_records_original_clause_and_repair(self):
        from Agents.Crop_Trace import ACTIVE,TraceRecorder
        with tempfile.TemporaryDirectory() as d:
            recorder=TraceRecorder(d,source=SOURCE,max_calls=8);token=ACTIVE.set(recorder)
            try:self.model_plan(self.raw(aggregate()),'Exclude Beta.',self.raw(aggregate(filters=[condition('CROP2023','Beta','ne')])))
            finally:ACTIVE.reset(token)
            events=[json.loads(l) for l in next(Path(d).glob('*.jsonl')).read_text().splitlines()]
            event=next(e for e in events if e['kind']=='schema_translation_review')
            self.assertTrue(event['review']['revised']);self.assertEqual(event['review']['citations'][0]['quote'],'Exclude Beta.')

    def test_full_entry_without_paid_api(self):
        from test_cases.test_crop_task_contract import completion
        from test_cases.test_crop_llm_translation import review_reply
        from openai.types.chat import ChatCompletion
        bad=self.raw(aggregate(filters=[condition('CROP2023','Alpha','ne')]))
        response=ChatCompletion.model_validate({'id':'fake-plan','created':0,'object':'chat.completion','model':'fake',
            'choices':[{'index':0,'finish_reason':'stop','message':{'role':'assistant','content':json.dumps(bad)}}]})
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{'CROP_TRACE_DIR':d,'OPENAI_API_KEY':'test-only','CROP_CHAT_LLM_BACKEND':'openai_api','CROP_SCHEMA_MODE':'legacy_plan','PIPELINE_COST_LEDGER_PATH':d+'/cost.sqlite3'}), \
             patch.object(crop,'_df',return_value=self.frame),patch.object(crop,'_runtime_data_meta',return_value=SOURCE), \
             patch.object(crop,'_create_model_completion',side_effect=[response,completion(json.dumps(review_reply([{'role':'user','content':'Return the sum. Include Alpha.'}],'revise',self.raw(aggregate()))))]) as api:
            result=crop.run_chat([{'role':'user','content':'Return the sum. Include Alpha.'}],{})
            self.assertEqual(result['meta']['answer_mode'],'typed_result');self.assertIn('60 acres',result['reply']);self.assertEqual(api.call_count,2)


if __name__=='__main__':unittest.main()
