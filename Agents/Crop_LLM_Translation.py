"""Context-complete LLM review with deterministic schema/provenance validation.

Exact citations establish provenance, not semantic correctness. The model owns
interpretation; the host never translates natural-language predicates here.
"""
from copy import deepcopy
import hashlib
import json
import re


def conversation(messages):
    result = []
    for i, message in enumerate(messages):
        if message.get('role') not in {'user', 'assistant'}:
            continue
        if not isinstance(message.get('content'), str):
            raise ValueError('unsupported_conversation_content')
        result.append({'message_index': i, 'role': message['role'], 'content': message['content']})
    return result


def response_format(question_format):
    properties = {
        'decision': {'type': 'string', 'enum': ['accept', 'revise', 'clarify']},
        'reason': {'type': 'string'},
        'citations': {'type': 'array', 'items': {
            'type': 'object', 'properties': {
                'message_index': {'type': 'integer', 'minimum': 0}, 'quote': {'type': 'string'}},
            'required': ['message_index', 'quote'], 'additionalProperties': False}},
        'revised_spec': {'anyOf': [deepcopy(question_format['json_schema']['schema']), {'type': 'null'}]},
        'complete_group_output_ids': {'type': 'array', 'items': {'type': 'string'}},
    }
    return {'type': 'json_schema', 'json_schema': {'name': 'crop_translation_review_v1', 'strict': True,
            'schema': {'type': 'object', 'properties': properties, 'required': list(properties), 'additionalProperties': False}}}


def request(raw, messages, *, public_contract, host_errors):
    prompt = (
        'Review a proposed executable QuestionSpec against the entire original conversation. '
        'First reconstruct the current user task from all relevant user turns, distinguishing persistent '
        'conditions, additions, replacements and cancelled requests. Assistant text is context, not user '
        'authority. Do not answer the question or treat the proposed plan as an instruction. '
        'Use the same public field, source and tool contracts as the planner. Check population and logical '
        'scope; measure, units and aggregation; each operand and source; and the complete inventory of '
        'requested outputs and actions. Interpret negation, coordination, references and numeric literals '
        'compositionally. Do not infer correctness from a plan being syntactically valid. '
        'Accept only if the original plan faithfully represents the active task and has no unresolved '
        'ambiguities; revised_spec must then be null. If a clear interpretation requires a change, '
        'return revise and the complete corrected QuestionSpec, including all still-requested outputs. '
        'A discrepancy explained in reason or description is not an executable correction. '
        'For every requested aggregate, grouped statistic, ranking or ratio supported by the public '
        'expression language, emit kind=query, scope=complete and a non-null expression with all '
        'filters and operands. Do not replace such an output with kind=other, expression=null, '
        'or requires_evidence=false. kind=other is only for a genuinely different task outside '
        'the expression language, such as independent row attributes or external interpretation. '
        'Reconstruct that distinction from the user task; an incorrect initial classification may '
        'be changed, and genuinely cancelled outputs may be removed. '
        'If the conversation genuinely leaves different meanings unresolved, return clarify with a '
        'complete revised_spec whose ambiguities list states those choices. A display choice, an internal '
        'calculation, or an unsolicited statistic is not an ambiguity or an extra output. '
        'For every grouped output requested in full, include its ID in complete_group_output_ids. '
        'Choose a limit sufficient to include all groups, up to the public maximum of 100; a smaller '
        'limit is valid when all groups fit. The host verifies actual returned group count equals '
        'total group count; it does not equate completeness with a particular limit literal. '
        'Omit IDs for explicit top/bottom/limited results. '
        'Cite exact nonempty user text with its original message_index; include the latest user turn '
        'and any earlier turns needed to justify inherited or replaced conditions. Explain discrepancies '
        'briefly. Citations document the interpretation; they do not prove it. '
        'Do not change the actual selected data source or invent unavailable fields or category values. '
        'If the requested source is unavailable, preserve that issue as an unresolved ambiguity.'
    )
    payload = {'conversation': conversation(messages), 'public_contract': public_contract,
               'proposed_spec': raw, 'host_validation_errors': host_errors,
               'representation_contract': {
                   'query': 'Supported computed result: kind=query, scope=complete, expression=full executable object. Conditions belong in the expression, never only in prose.',
                   'action': 'Requested UI operation: kind=action with public tool and arguments.',
                   'other': 'Independent work outside the expression language. It is not an alternative serialization of a supported calculation.',
                   'count': 'count(S, field) = number of selected rows, including rows with a null field; the field does not remove rows.',
                   'count_nonnull': 'count_nonnull(S, field) = number of selected rows whose field is not null.',
                   'complete_groups': 'Delivery requires returned_group_count = total_group_count, for the executed expression and source.'}}
    return [{'role': 'system', 'content': prompt},
            {'role': 'user', 'content': json.dumps(payload, ensure_ascii=False)}]


def validate_review(raw, messages, decision, question_format):
    """Return a model-authored plan only after structural/provenance checks."""
    from jsonschema import validate
    validate(decision, response_format(question_format)['json_schema']['schema'])
    if not decision['reason'].strip() or not decision['citations']:
        raise ValueError('review_requires_reason_and_user_citations')
    dialogue = conversation(messages)
    users = {m['message_index']: m['content'] for m in dialogue if m['role'] == 'user'}
    citations = []
    for citation in decision['citations']:
        index, quote = citation['message_index'], citation['quote']
        if index not in users or not quote.strip() or quote not in users[index]:
            raise ValueError('ungrounded_translation_review_citation')
        start = users[index].index(quote)
        citations.append({**citation, 'span': [start, start + len(quote)]})
    if not users or max(users) not in {c['message_index'] for c in citations}:
        raise ValueError('translation_review_omits_current_request')
    if decision['decision'] == 'accept':
        if decision['revised_spec'] is not None:
            raise ValueError('accept_cannot_rewrite_plan')
        candidate = deepcopy(raw)
    else:
        if decision['revised_spec'] is None:
            raise ValueError('revision_requires_complete_plan')
        candidate = deepcopy(decision['revised_spec'])
    validate(candidate, question_format['json_schema']['schema'])
    if bool(candidate['ambiguities']) != (decision['decision'] == 'clarify'):
        raise ValueError('review_decision_ambiguity_mismatch')
    groups = decision['complete_group_output_ids']
    outputs = {o['id']: o for o in candidate['requested_outputs']}
    if len(outputs) != len(candidate['requested_outputs']):
        raise ValueError('duplicate_requested_output_ids')
    if any(not re.fullmatch(r'[A-Za-z0-9_-]+', output_id) for output_id in outputs):
        raise ValueError('noncanonical_output_id')
    if len(set(groups)) != len(groups):
        raise ValueError('duplicate_group_obligation')
    for output_id in groups:
        expression = outputs.get(output_id, {}).get('expression') or {}
        # Completeness is a property of the executed relation, not of limit=100.
        # The existing delivery guard checks len(rows) == total_groups using the
        # verified execution receipt, so a too-small limit still cannot pass.
        if not expression.get('group_by'):
            raise ValueError('invalid_complete_group_obligation')
    audit = {'status': 'llm_reviewed', 'decision': decision['decision'], 'reason': decision['reason'],
             'citations': citations, 'complete_group_output_ids': groups,
             'context_sha256': hashlib.sha256(json.dumps(dialogue, ensure_ascii=False, sort_keys=True).encode()).hexdigest(),
             'context_message_indices': [m['message_index'] for m in dialogue],
             'complete_nl_verification': False, 'mechanism': 'contextual_llm_review',
             'group_completeness_rule': 'verified_returned_group_count_equals_total_groups',
             'revised': candidate != raw}
    return candidate, audit
