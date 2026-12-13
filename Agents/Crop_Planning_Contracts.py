"""Typed planner metadata: results, presentation constraints and unresolved choices."""
from copy import deepcopy
import re

from Agents import Crop_Query_Contracts as queries


def presentation_schema():
    return {'type': 'array', 'items': {'anyOf': [
        {'type': 'object', 'properties': {'property': {'type': 'string', 'enum': ['rank_rule']},
          'value': {'type': 'string', 'enum': ['competition']}}, 'required': ['property', 'value'], 'additionalProperties': False},
        {'type': 'object', 'properties': {'property': {'type': 'string', 'enum': ['tie_order']},
          'value': {'type': 'string', 'enum': ['group_keys_ascending']}}, 'required': ['property', 'value'], 'additionalProperties': False},
        {'type': 'object', 'properties': {'property': {'type': 'string', 'enum': ['include_ties']},
          'value': {'type': 'boolean'}}, 'required': ['property', 'value'], 'additionalProperties': False},
        {'type': 'object', 'properties': {'property': {'type': 'string', 'enum': ['order']},
          'value': {'type': 'string', 'enum': ['asc', 'desc']}}, 'required': ['property', 'value'], 'additionalProperties': False},
        {'type': 'object', 'properties': {'property': {'type': 'string', 'enum': ['limit']},
          'value': {'type': 'integer', 'minimum': 1, 'maximum': 100}}, 'required': ['property', 'value'], 'additionalProperties': False},
    ]}}


def question_format(legacy_format, fields):
    result = deepcopy(legacy_format)
    result['json_schema']['name'] = 'crop_question_spec_v4'
    schema = result['json_schema']['schema']
    other = deepcopy(schema['properties']['requested_outputs']['items'])
    other['properties']['kind'] = {'type': 'string', 'enum': ['other']}
    other['required'].append('kind')
    other['properties']['operation']['enum'] = ['argmax', 'argmin', 'list', 'field_lookup', 'interpretation', 'action', 'explanation', 'other']
    other['properties']['expression'] = {'type': 'null'}
    other['description'] = ('Independent row attributes or factual interpretation outside the expression language. '
                            'Never use this branch for a supported aggregate, grouped statistic, ranking or ratio; '
                            'describing such a calculation in description does not execute it.')
    query_props = {'kind': {'type': 'string', 'enum': ['query']}, 'id': {'type': 'string'},
                   'description': {'type': 'string'}, 'scope': {'type': 'string', 'enum': ['complete']},
                   'expression': queries.expression_schema(fields)}
    query = {'type': 'object', 'properties': query_props, 'required': list(query_props), 'additionalProperties': False,
             'description': 'Use this branch for every supported aggregate, grouped statistic, ranking or ratio. The full non-null expression implements the result; description is only a label. Root filters are not inherited. Ordering and ties belong to this expression; do not add unsolicited supporting outputs.'}
    schema['properties']['requested_outputs']['items'] = {'anyOf': [query, other]}
    # Sorting lives in the executable expression; entity/source bindings come from
    # validated filters and tool observations. Do not ask the model to duplicate
    # these facts in a second set of self-authored proof fields.
    schema['properties']['filters']['items'] = queries.filter_schema(fields, field_key='field')
    schema['properties']['filters']['description'] = 'Shared filters for kind=other legacy outputs only. Use [] for a plan containing only complete query expressions.'
    ambiguity_props = {'question': {'type': 'string'}, 'alternatives': {'type': 'array', 'minItems': 2,
        'items': {'type': 'string'}}}
    schema['properties']['ambiguities'] = {'type': 'array', 'items': {'type': 'object',
        'properties': ambiguity_props, 'required': list(ambiguity_props), 'additionalProperties': False},
        'description': 'Only unresolved choices between different meanings. A uniquely resolved filter value or explanatory parsing note is not an ambiguity.'}
    return result


def expand_query_output(item):
    """Derive redundant legacy metadata from a single executable expression."""
    if item.get('kind') != 'query':
        return item
    expression = item['expression']
    is_ratio = expression['op'] == 'ratio'
    leaf = expression['numerator'] if is_ratio else expression
    fields = {leaf['field']}
    if is_ratio:
        fields.add(expression['denominator']['field'])
    else:
        fields.update(leaf.get('group_by', []))
    return {**item, 'operation': 'share' if is_ratio else expression['op'], 'field': leaf['field'],
            'required_fields': sorted(fields), 'entity_ref': None, 'group_by': [] if is_ratio else leaf.get('group_by', []),
            'limit': 1 if is_ratio else leaf.get('limit', 1), 'preferred_tool': 'parcel_expression', 'requires_evidence': True}


def validate_presentation(expression, requirements):
    from jsonschema import validate, ValidationError
    try:
        validate(requirements, presentation_schema())
    except ValidationError:
        return ['invalid_presentation_constraint']
    if not requirements:
        return []
    if not expression or expression.get('op') == 'ratio' or not expression.get('group_by'):
        return ['presentation_requires_grouped_result']
    actual = {'rank_rule': 'competition', 'tie_order': 'group_keys_ascending',
              'include_ties': expression['include_ties'], 'order': expression['order'], 'limit': expression['limit']}
    return ['presentation_conflict:' + r['property'] for r in requirements if r['value'] != actual[r['property']]]


def validate_resolutions(resolutions, catalog, user_text, filters, normalize):
    errors = []
    for item in resolutions:
        if not isinstance(item, dict) or set(item) != {'field', 'surface', 'canonical_value'}:
            errors.append('invalid_entity_resolution'); continue
        field, surface, value = item['field'], item['surface'], item['canonical_value']
        if not all(isinstance(x, str) and x for x in (field, surface, value)):
            errors.append('invalid_entity_resolution'); continue
        candidates = [v for v in catalog.get(field, []) if normalize(v) == normalize(surface)]
        mentioned = re.search(r'(?<!\w)' + re.escape(surface) + r'(?!\w)', user_text, re.I)
        used = any(f['col'] == field and (f['value'] == value or isinstance(f['value'], list) and value in f['value']) for f in filters)
        if candidates != [value] or not mentioned or not used:
            errors.append('unproven_entity_resolution:' + field)
    return errors


def validate_ambiguities(items):
    errors = []
    for item in items:
        if isinstance(item, str):
            continue  # Legacy strings remain blocking; never silently discard them.
        if not isinstance(item, dict) or set(item) != {'question', 'alternatives'}:
            errors.append('invalid_ambiguity'); continue
        options = item['alternatives']
        if not isinstance(options, list) or any(not isinstance(x, str) or not x.strip() for x in options):
            errors.append('invalid_ambiguity'); continue
        if len({x.strip().casefold() for x in options}) < 2 or not str(item['question']).strip():
            errors.append('ambiguity_requires_distinct_alternatives')
    return errors
