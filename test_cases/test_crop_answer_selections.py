"""Independent answering with real local receipts, including negative controls."""
from contextlib import contextmanager
from copy import deepcopy
import json
import os
import unittest
from unittest.mock import patch
from Agents import Crop_Chat_Agent as crop, Crop_Answer_Audit as audit, Crop_Answer_Selections as selections
from test_cases.test_crop_task_contract import TaskContractTests, completion, tool_call
from test_cases.test_crop_query_contracts import aggregate, condition, SOURCE


class SelectionTests(unittest.TestCase):
    def setUp(self):
        stage_one = patch.dict(os.environ, {'CROP_ANSWER_STAGE2': '0'}); stage_one.start(); self.addCleanup(stage_one.stop)      # these tests script the calls of the first stage only
        self.fx = TaskContractTests(); self.fx.setUp()
        self.messages = [{'role':'user','content':'For North, report total acreage.'}]
        self.requests = []
        self.schema = deepcopy(self.fx.raw()); self.schema['scope_summary'] = 'PRIVATE_INITIAL_SCHEMA'

    def selection(self, expressions=None, **extra):
        return {'selection_ids':['fact_'+self.fx.fact(e)['fact_id'] for e in (expressions or [self.fx.expression])],
                'asked':'value','opening':'','narrative':'','unavailable':[],**extra}

    def response(self, obj):return completion(json.dumps(obj))

    def query(self, expr=None):
        return completion(calls=[tool_call('parcel_expression',{'expression':expr or self.fx.expression})])

    def choose_observed(self, expressions):
        content=next(m['content'] for m in self.requests[-1]['messages'] if isinstance(m,dict) and
                     m.get('content','').startswith('Available verified result selections'))
        inventory=json.loads(content.split('\n',1)[1].split('\nAnswer/tool rounds')[0])
        ids=[next(item['selection_id'] for item in inventory if item.get('expression')==crop.query_contracts.canonical_expression(e)) for e in expressions]
        return self.response(self.selection(selection_ids=ids))

    def review(self, fault='equivalent', **extra):
        return {'fault':fault,'reason':'The result answers the original user request.',
                'citations':[{'message_index':0}], 'revised_schema':None,'revised_answer':None,'answer_feedback':'',**extra}

    @contextmanager
    def runtime(self, responses, **env):
        replies=iter(responses)
        def reply(client, **kwargs):
            self.requests.append(deepcopy(kwargs)); value=next(replies)
            return value() if callable(value) else value
        with self.fx.runtime() as path, patch.dict(os.environ, {
            'CROP_SCHEMA_MODE':'legacy_schema_audit','CROP_ANSWER_PROTOCOL':'receipt_selection',
            'CROP_CHAT_MODEL':'gpt-5.4-mini-2026-03-17','CROP_TRANSLATION_MODEL':'','CROP_REVIEW_MODEL':'',
            'CROP_CHAT_MAX_ANSWER_ROUNDS':'9','CROP_CHAT_MAX_MODEL_CALLS_PER_TURN':'8',**env}), \
            patch.object(crop,'_create_model_completion',side_effect=reply), \
            patch.object(crop,'_compile_expression_queries',side_effect=AssertionError('private schema execution')), \
            patch.object(crop,'_recover_contract_queries',side_effect=AssertionError('private schema execution')):
            yield path

    def test_three_serial_reads_then_answer_are_not_stopped_after_three_rounds(self):
        exprs=[self.fx.expression,aggregate(op='mean',filters=[condition('COUNTY','North')]),
               aggregate(op='count',field='ALG_ID',filters=[condition('COUNTY','North')])]
        raw=deepcopy(self.schema);raw['requested_outputs']=[dict(raw['requested_outputs'][0],id='out'+str(i),expression=e) for i,e in enumerate(exprs)]
        with self.runtime([self.response(raw),*[self.query(e) for e in exprs],lambda:self.choose_observed(exprs)]):
            result=crop.run_chat(self.messages,{})
        self.assertEqual(result['meta']['answer_mode'],'answer_audit_verified')
        self.assertEqual(len(self.requests),5)
        self.assertIn('30',result['reply']);self.assertIn('15',result['reply'])
        self.assertEqual(self.requests[-1]['tool_choice'],'none')
        for request in self.requests[1:]:
            self.assertNotIn('PRIVATE_INITIAL_SCHEMA',json.dumps(request,default=str))
            self.assertNotIn('numeric_claims',json.dumps(request['response_format']))

    def test_result_numbers_units_and_all_group_rows_are_host_rendered(self):
        expr=aggregate(group_by=['COUNTY'],limit=100)
        raw=deepcopy(self.schema);raw['requested_outputs'][0]['expression']=expr
        with self.runtime([self.response(raw),self.query(expr),self.response(self.selection([expr]))]):
            result=crop.run_chat(self.messages,{})
        self.assertEqual(result['meta']['answer_mode'],'answer_audit_verified')
        self.assertIn('North',result['reply']);self.assertIn('South',result['reply'])
        self.assertIn('30',result['reply']);self.assertIn('60',result['reply'])
        self.assertIn('acres',result['reply'])

    def test_complete_unranked_query_table_renders_without_rank_column(self):
        expr=aggregate(group_by=['COUNTY'],limit=100)
        fact=self.fx.fact(expr)
        for row in fact['result']['rows']:
            row.pop('rank',None)
        fact['fact_id']=crop.query_contracts.signature({k:v for k,v in fact.items() if k!='fact_id'})
        rendered=crop.query_contracts.render(fact)
        self.assertNotIn('| Rank |',rendered)
        self.assertIn('| North | 30 |',rendered)
        self.assertIn('| South | 60 |',rendered)

    def test_wrong_private_schema_does_not_steer_query_or_rendering(self):
        wrong=deepcopy(self.schema);wrong['requested_outputs'][0]['expression']=aggregate(filters=[condition('COUNTY','South')])
        decision=self.review('schema_wrong',revised_schema=self.schema)
        with self.runtime([self.response(wrong),self.query(),self.response(self.selection()),self.response(decision)]):
            result=crop.run_chat(self.messages,{})
        self.assertEqual(result['meta']['answer_mode'],'answer_audit_reviewed')
        self.assertIn('30',result['reply']);self.assertNotIn('60 acres',result['reply'])
        self.assertEqual(result['meta']['conditional_review']['citations'][0]['quote'],self.messages[0]['content'])

    def test_constant_source_and_singleton_in_are_mathematically_equivalent(self):
        self.schema['requested_outputs'][0]['expression']['filters']=[condition('COUNTY',['North'],'in'),
            condition('FSAID_VERSION',SOURCE['fsaid_dataset']),condition('FSAID_BASE_YEAR',SOURCE['fsaid_base_year'])]
        with self.runtime([self.response(self.schema),self.query(),self.response(self.selection())]):
            result=crop.run_chat(self.messages,{})
        self.assertEqual(result['meta']['answer_mode'],'answer_audit_verified')
        self.assertEqual(result['meta']['review_model_calls'],0)

    def test_complete_table_order_and_ratio_subset_guard_are_comparison_equivalent(self):
        top_asc=aggregate(group_by=['COUNTY'],limit=100);top_asc['order']='asc'
        top_desc=deepcopy(top_asc);top_desc['order']='desc'
        self.assertEqual(audit.comparison_expression(crop,top_asc,SOURCE),
                         audit.comparison_expression(crop,top_desc,SOURCE))
        short_asc=deepcopy(top_asc);short_asc['limit']=1
        short_desc=deepcopy(top_desc);short_desc['limit']=1
        self.assertNotEqual(audit.comparison_expression(crop,short_asc,SOURCE),
                            audit.comparison_expression(crop,short_desc,SOURCE))
        ratio={'op':'ratio','numerator':aggregate(filters=[condition('COUNTY','North')]),
               'denominator':aggregate(), 'scale':100, 'require_subset':True}
        unchecked=deepcopy(ratio);unchecked['require_subset']=False
        self.assertEqual(audit.comparison_expression(crop,ratio,SOURCE),
                         audit.comparison_expression(crop,unchecked,SOURCE))

    def test_direct_receipt_mode_never_translates_or_compares_a_schema(self):
        with self.runtime([self.query(),self.response(self.selection())], CROP_SCHEMA_MODE='answer_audit'), \
             patch.object(crop, '_plan_question', side_effect=AssertionError('schema_translation_called')):
            result=crop.run_chat(self.messages,{})
        self.assertEqual(result['meta']['answer_mode'],'receipt_direct_verified')
        self.assertEqual(result['meta']['planning_model_calls'],0)
        self.assertEqual(result['meta']['review_model_calls'],0)
        self.assertEqual(len(self.requests),2)
        self.assertIn('30',result['reply'])
        self.assertNotIn('PRIVATE_INITIAL_SCHEMA',json.dumps(self.requests,default=str))

    def test_direct_receipt_mode_offers_only_tools_with_selectable_results(self):
        self.messages[0]['content']='Which are the largest mapped fields in North County, ranked by acres?'
        with self.runtime([self.query(),self.response(self.selection())], CROP_SCHEMA_MODE='answer_audit'):
            crop.run_chat(self.messages,{})
        offered={t['function']['name'] for request in self.requests for t in request['tools']}
        self.assertFalse(offered & {'top_crops','rank_parcels'})
        self.assertIn('parcel_expression',offered)

    def test_direct_receipt_mode_asks_once_for_the_reason_of_an_unavailable_output(self):
        bare=self.selection(selection_ids=[],unavailable=['the requested value'])
        stated=self.selection(selection_ids=[],unavailable=['the requested value: the tools do not cover this period'])
        with self.runtime([self.response(bare),self.response(stated)], CROP_SCHEMA_MODE='answer_audit'):
            result=crop.run_chat(self.messages,{})
        self.assertEqual(result['meta']['answer_mode'],'receipt_direct_partial')
        self.assertEqual(len(self.requests),2)
        self.assertIn('no tool has reported why',json.dumps(self.requests[1]['messages'],default=str))
        self.assertIn('do not cover this period',result['reply'])
        self.requests.clear()
        with self.runtime([self.response(bare),self.response(bare)], CROP_SCHEMA_MODE='answer_audit'):       # asked once only
            result=crop.run_chat(self.messages,{})
        self.assertEqual(len(self.requests),2)
        self.assertEqual(result['meta']['answer_mode'],'receipt_direct_partial')

    def test_direct_receipt_mode_rejects_unknown_selection_then_recovers(self):
        with self.runtime([self.query(),self.response(self.selection(selection_ids=['invented'])),self.response(self.selection())],
                          CROP_SCHEMA_MODE='answer_audit'), \
             patch.object(crop, '_plan_question', side_effect=AssertionError('schema_translation_called')):
            result=crop.run_chat(self.messages,{})
        self.assertEqual(result['meta']['answer_mode'],'receipt_direct_verified')
        self.assertEqual(len(self.requests),3)
        self.assertIn('30',result['reply'])
        self.assertNotIn('invented',result['reply'])

    def test_direct_receipt_mode_releases_only_selected_action_receipt(self):
        date='2023-04-05'
        with self.runtime([completion(calls=[tool_call('set_date',{'date':date})]),
                           self.response(self.selection(selection_ids=['action_evidence_1']))],
                          CROP_SCHEMA_MODE='answer_audit'):
            result=crop.run_chat([{'role':'user','content':'Set the map date to 2023-04-05.'}],{})
        self.assertEqual(result['meta']['answer_mode'],'receipt_direct_verified')
        self.assertEqual(result['actions'],[{'type':'set_date','date':date}])

    def test_missing_group_cannot_be_excused_as_equivalent(self):
        complete=aggregate(group_by=['COUNTY'],limit=100)
        short=aggregate(group_by=['COUNTY'],limit=1)
        self.schema['requested_outputs'][0]['expression']=complete
        with self.runtime([self.response(self.schema),self.query(short),self.response(self.selection([short])),self.response(self.review())]):
            result=crop.run_chat(self.messages,{})
        self.assertEqual(result['meta']['answer_mode'],'answer_audit_unresolved')
        self.assertIn('incomplete_selected_table',result['meta']['answer_check']['grounding_errors'])

    def test_explicit_top_one_is_not_confused_with_incomplete_unranked_table(self):
        short=aggregate(group_by=['COUNTY'],limit=1)
        self.schema['requested_outputs'][0]['expression']=short
        with self.runtime([self.response(self.schema),self.query(short),self.response(self.selection([short]))]):
            result=crop.run_chat(self.messages,{})
        self.assertEqual(result['meta']['answer_mode'],'answer_audit_verified')

    def test_row_count_field_is_irrelevant_but_nonnull_count_remains_distinct(self):
        a=aggregate(op='count',field='ALG_ID')
        b=aggregate(op='count',field='ACRES2023')
        c=aggregate(op='count_nonnull',field='ACRES2023')
        self.assertEqual(audit.comparison_expression(crop,a,SOURCE),audit.comparison_expression(crop,b,SOURCE))
        self.assertNotEqual(audit.comparison_expression(crop,a,SOURCE),audit.comparison_expression(crop,c,SOURCE))

    def test_valid_user_indices_include_history_and_exclude_assistant(self):
        self.messages=[{'role':'user','content':'Use South.'},{'role':'assistant','content':'Okay.'},
                       {'role':'user','content':'Replace South with North.'}]
        with self.runtime([]):
            valid=self.review(citations=[{'message_index':0},{'message_index':2}])
            checked=audit.validate_review(crop,valid,self.messages)
            self.assertEqual([c['quote'] for c in checked['citations']],['Use South.','Replace South with North.'])
            for indices in [[0],[1,2],[2,99]]:
                with self.assertRaises(ValueError):
                    audit.validate_review(crop,self.review(citations=[{'message_index':i} for i in indices]),self.messages)

    def test_unknown_selection_cannot_be_waived_by_equivalence(self):
        with self.runtime([self.response(self.schema),self.query(),
                           self.response(self.selection(selection_ids=['invented'])),self.response(self.review())]):
            result=crop.run_chat(self.messages,{})
        self.assertEqual(result['meta']['answer_mode'],'answer_audit_unresolved')
        self.assertIn('unknown_or_unverified',str(result['meta']['answer_check']['grounding_errors']))

    def test_numeric_prose_is_discarded_while_selected_receipt_is_delivered(self):
        with self.runtime([self.response(self.schema),self.query(),
                           self.response(self.selection(narrative='The real total is 999 acres.'))]):
            result=crop.run_chat(self.messages,{})
        self.assertEqual(result['meta']['answer_mode'],'answer_audit_verified')
        self.assertNotIn('999',result['reply'])
        self.assertIn('30',result['reply'])

    def test_empty_materialized_reply_is_retried_without_relaxing_numeric_guard(self):
        self.messages = [{'role':'user','content':'Describe the current agricultural map in one sentence.'}]
        first = self.selection(selection_ids=[], narrative='The map uses the 2023 parcel snapshot.')
        second = self.selection(selection_ids=[], narrative='The map shows agricultural parcels colored by crop class.')
        with self.runtime([self.response(first), self.response(second)], CROP_SCHEMA_MODE='answer_audit'):
            result = crop.run_chat(self.messages,{})
        self.assertEqual(result['meta']['answer_mode'],'receipt_direct_verified')
        self.assertEqual(result['meta']['answer_model_calls'],2)
        self.assertEqual(result['reply'], second['narrative'])
        self.assertNotIn('2023', result['reply'])

    def test_wrong_source_or_tampered_value_has_no_selectable_fact(self):
        for field,value in [('value',999),('unit','hectares')]:
            packet=self.fx.evidence();packet.update(args={'expression':self.fx.expression})
            if field=='value':packet['result']['fact']['result']['rows'][0]['value']=value
            else:packet['result']['fact']['result'][field]=value
            with self.runtime([]):self.assertFalse(selections.catalog(crop,[packet],SOURCE))
        packet=self.fx.evidence(self.fx.fact(source=dict(SOURCE,fsaid_base_year=1900)))
        packet['args']={'expression':self.fx.expression}
        with self.runtime([]):self.assertFalse(selections.catalog(crop,[packet],SOURCE))

    def test_answer_retry_has_reserved_rounds_without_private_feedback(self):
        wrong=aggregate(filters=[condition('COUNTY','South')])
        decision=self.review('answer_wrong',answer_feedback='PRIVATE_INITIAL_SCHEMA must not enter the answer context')
        with self.runtime([self.response(self.schema),self.query(wrong),self.response(self.selection([wrong])),
                           self.response(decision),self.query(),self.response(self.selection())]):
            result=crop.run_chat(self.messages,{})
        self.assertEqual(result['meta']['answer_mode'],'answer_audit_verified')
        self.assertEqual(result['meta']['review_model_calls'],1)
        for request in self.requests:
            if request.get('response_format',{}).get('json_schema',{}).get('name')=='crop_answer_selection_v2':
                self.assertNotIn('PRIVATE_INITIAL_SCHEMA',json.dumps(request,default=str))

    def test_action_receipt_selection_releases_only_verified_requested_action(self):
        date='2023-04-05'
        self.schema['requested_outputs']=[{'kind':'action','id':'date','description':'Set date',
                                          'action':{'tool':'set_date','arguments':{'date':date}}}]
        with self.runtime([self.response(self.schema),completion(calls=[tool_call('set_date',{'date':date})]),
                           self.response(self.selection(selection_ids=['action_evidence_1']))]):
            result=crop.run_chat(self.messages,{})
        self.assertEqual(result['meta']['answer_mode'],'answer_audit_verified')
        self.assertEqual(result['actions'],[{'type':'set_date','date':date}])

    def test_action_retry_discards_old_receipt_selection(self):
        wanted,wrong='2023-04-05','2024-05-06'
        self.schema['requested_outputs']=[{'kind':'action','id':'date','description':'Set date',
                                          'action':{'tool':'set_date','arguments':{'date':wanted}}}]
        with self.runtime([self.response(self.schema),completion(calls=[tool_call('set_date',{'date':wrong})]),
                self.response(self.selection(selection_ids=['action_evidence_1'])),
                self.response(self.review('answer_wrong',answer_feedback='Reread the requested date.')),
                completion(calls=[tool_call('set_date',{'date':wanted})]),
                self.response(self.selection(selection_ids=['action_evidence_2']))]):
            result=crop.run_chat(self.messages,{})
        self.assertEqual(result['meta']['answer_mode'],'answer_audit_verified')
        self.assertEqual(result['actions'],[{'type':'set_date','date':wanted}])


if __name__=='__main__':unittest.main()
