import copy
import json
import unittest
from unittest.mock import patch

from Agents import Crop_Chat_Agent as crop
from Agents import Crop_Schema_Review as review
from Agents import Crop_Intent_Contracts as intent
from test_cases import test_crop_task_contract as fixtures
from test_cases.test_crop_task_contract import completion
from test_cases.test_crop_llm_translation import review_reply
from test_cases.test_crop_query_contracts import aggregate, condition, ratio


class SchemaReviewTests(unittest.TestCase):
    def setUp(self):
        self.fx = fixtures.TaskContractTests(); self.fx.setUp()
        self.messages = [{'role':'user','content':'Return the sum for North. Include Alpha throughout.'}]
        self.spec = self.fx.spec()
        self.spec['ambiguities'] = [{'question':'Which population?','alternatives':['include Alpha','exclude Alpha']}]
        self.decision = {'decisions':[{'ambiguity_index':0,'status':'resolved_by_user',
                                      'source_quote':'Include Alpha throughout.','reason':'The explicit clause fixes inclusion.'}]}

    def test_review_cannot_change_any_executable_part(self):
        before = copy.deepcopy(self.spec)
        after = review.apply(self.spec,self.messages,self.decision)
        self.assertFalse(after['ambiguities'])
        for key in before:
            if key != 'ambiguities': self.assertEqual(after[key],before[key])
        self.assertEqual(self.spec,before)
        self.assertFalse(after['ambiguity_review']['complete_nl_verification'])

    def test_ungrounded_incomplete_duplicate_and_rewrite_decisions_leave_blockers(self):
        variants = []
        bad = copy.deepcopy(self.decision);bad['decisions'][0]['source_quote']='A quote the user never wrote.';variants.append(bad)
        bad = copy.deepcopy(self.decision);bad['decisions'][0]['source_quote']='';variants.append(bad)
        bad = copy.deepcopy(self.decision);bad['requested_outputs']=[];variants.append(bad)
        variants += [{'decisions':[]},{'decisions':self.decision['decisions']*2}]
        bad = copy.deepcopy(self.decision);bad['decisions'][0]['ambiguity_index']=1;variants.append(bad)
        for candidate in variants:
            with self.subTest(candidate=candidate):
                after = review.apply(self.spec,self.messages,candidate)
                self.assertEqual(after['ambiguities'],self.spec['ambiguities'])
                self.assertEqual(after['ambiguity_review']['status'],'rejected')

    def test_conflicting_host_constraints_cannot_be_overruled(self):
        self.spec['query_contract_errors']=['user_intent:user_constraint_conflict']
        after = review.apply(self.spec,self.messages,self.decision)
        self.assertEqual(after['ambiguities'],self.spec['ambiguities'])

    def test_presentation_quotes_require_an_exact_inner_source_span(self):
        source = self.decision['decisions'][0]['source_quote']
        for left, right in [('"','"'),("'","'"),('“','”'),('‘','’')]:
            candidate = copy.deepcopy(self.decision)
            candidate['decisions'][0]['source_quote'] = left + source + right
            after = review.apply(self.spec,self.messages,candidate)
            self.assertFalse(after['ambiguities'])
            grounded = after['ambiguity_review']['grounded_sources'][0]
            start,end = grounded['span']
            self.assertEqual(self.messages[-1]['content'][start:end],source)
            self.assertEqual(grounded['presentation_quotes'],[left,right])
        for invalid in ['"Exclude Alpha throughout."','"Include Alpha ..."','“'+source+'"',
                        '"'+source+'','""'+source+'""','" "','"include Alpha throughout."']:
            candidate = copy.deepcopy(self.decision)
            candidate['decisions'][0]['source_quote'] = invalid
            after = review.apply(self.spec,self.messages,candidate)
            self.assertEqual(after['ambiguities'],self.spec['ambiguities'])
            self.assertEqual(after['ambiguity_review']['status'],'rejected')

    def test_real_ambiguity_remains_blocking(self):
        decision = copy.deepcopy(self.decision)
        decision['decisions'][0].update(status='unresolved',source_quote='',reason='The weighting is unspecified.')
        self.assertEqual(review.apply(self.spec,self.messages,decision)['ambiguities'],self.spec['ambiguities'])

    def test_one_contextual_review_even_for_a_clear_plan(self):
        with self.fx.runtime(), patch.object(crop,'_create_model_completion',side_effect=[
                completion(json.dumps(self.fx.raw())),completion(json.dumps(review_reply(self.fx.messages)))]) as api:
            spec=crop._plan_question(None,'fake',self.fx.messages)
            self.assertEqual(api.call_count,2);self.assertEqual(spec['planning_model_calls'],2)

    def test_one_review_before_freeze_and_delivery(self):
        raw=self.fx.raw();raw['ambiguities']=self.spec['ambiguities']
        messages=[{'role':'user','content':'Return the sum for North. Include Alpha throughout.'}]
        with self.fx.runtime() as directory, patch.object(crop,'_create_model_completion',side_effect=[
                completion(json.dumps(raw)),completion(json.dumps(review_reply(messages,'revise',self.fx.raw())))]) as api:
            result=crop.run_chat(messages,{})
            self.assertEqual(api.call_count,2)
            self.assertEqual(result['meta']['answer_mode'],'typed_result')
            self.assertIn('30 acres',result['reply'])
            events=[json.loads(l) for l in next(directory.glob('*.jsonl')).read_text().splitlines()]
            kinds=[e['kind'] for e in events]
            self.assertLess(kinds.index('schema_translation_review'),kinds.index('task_contract'))
            self.assertLess(kinds.index('task_contract'),kinds.index('call'))

    def test_unresolved_or_failed_review_stops_before_planned_queries(self):
        raw=self.fx.raw();raw['ambiguities']=self.spec['ambiguities']
        decision=review_reply(self.messages,'clarify',raw)
        for second in [completion(json.dumps(decision)),completion('{}'),completion('unfinished',finish='length'),RuntimeError('offline')]:
            with self.fx.runtime(),patch.object(crop,'_create_model_completion',side_effect=[completion(json.dumps(raw)),second]) as api, \
                    patch.object(crop,'_dispatch_impl') as dispatch:
                result=crop.run_chat(self.messages,{})
                self.assertEqual(api.call_count,2);dispatch.assert_not_called()
                self.assertEqual(result['meta']['answer_mode'],'task_schema_clarification' if not isinstance(second,Exception) and second.choices[0].message.content == json.dumps(decision) else 'task_schema_conflict')
                if result['meta']['answer_mode']=='task_schema_clarification':
                    self.assertIn('Which population?',result['reply'])

    def test_review_consumes_one_of_the_four_total_model_calls(self):
        raw=self.fx.raw();raw['ambiguities']=self.spec['ambiguities']
        replies=[completion(json.dumps(raw)),completion(json.dumps(review_reply(self.messages,'revise',self.fx.raw()))),completion('{}'),completion('{}')]
        with self.fx.runtime(),patch.object(crop,'_create_model_completion',side_effect=replies) as api, \
                patch.object(crop,'_typed_result_delivery',return_value=None):
            result=crop.run_chat(self.messages,{})
            self.assertEqual(api.call_count,4)
            self.assertEqual(result['meta']['answer_round_limit'],2)

    def test_model_review_repairs_all_linked_population_queries(self):
        wrong=condition('CROP2023','Alpha','ne')
        num=aggregate(filters=[wrong,condition('ACRES2023',17,'ge')]);den=aggregate(filters=[wrong])
        raw=self.fx.raw();raw['requested_outputs']=[{'kind':'query','scope':'complete','id':str(i),'description':'Requested result','expression':e}
            for i,e in enumerate([ratio(num,den),aggregate('count','ALG_ID',filters=[wrong])])]
        messages=[{'role':'user','content':'Return share and count. Include Alpha in both populations.'}]
        corrected=copy.deepcopy(raw)
        for output in corrected['requested_outputs']:
            expression=output['expression']
            leaves=[expression['numerator'],expression['denominator']] if expression['op']=='ratio' else [expression]
            for leaf in leaves: leaf['filters']=[f for f in leaf['filters'] if f!=wrong]
        with self.fx.runtime(),patch.object(crop,'_controlled_value_catalog',return_value={'CROP2023':['Alpha','Beta']}), \
                patch.object(crop,'_create_model_completion',side_effect=[completion(json.dumps(raw)),completion(json.dumps(review_reply(messages,'revise',corrected)))]):
            spec=crop._plan_question(None,'fake',messages)
        self.assertFalse(spec['query_contract_errors'])
        self.assertEqual(spec['semantic_audit']['decision'],'revise')
        for output in spec['requested_outputs']:
            self.assertFalse(intent.check(output['expression'],spec['user_constraints']))
        self.assertEqual(spec['requested_outputs'][1]['expression']['filters'],[])


if __name__ == '__main__': unittest.main()
