"""Bounded parcel expressions, execution receipts and host-owned result rendering.

This module has no benchmark imports, question matching, or gold labels. A receipt
binds actual execution to a public query contract; it cannot prove that a language
model interpreted an arbitrary user question correctly.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import math
import re
from Agents import Answer_Wording as wording

AGGREGATES = ('sum', 'count', 'count_nonnull', 'nunique', 'mean', 'min', 'max', 'median', 'p90', 'p95')


def op_name(op):
    """The aggregate as a reader would name it."""
    return {'nunique': 'Distinct count', 'count_nonnull': 'Non-empty count'}.get(op, op.capitalize())


FILTER_OPS = ('eq', 'ne', 'gt', 'ge', 'lt', 'le', 'in', 'not_in', 'contains', 'isnull', 'notnull')
UNITS = {'ACRES2023': 'acres', 'age_min': 'years', 'value_fix': 'fraction'}
NUMERIC_FIELDS = frozenset(UNITS) | {'FSAID_BASE_YEAR'}
LABELS = {'ACRES2023': 'mapped acreage', 'ALG_ID': 'agricultural polygons', 'COUNTY': 'county',
          'CROP2023': 'crop class', 'Crop': 'specific crop', 'Irrig2023': 'irrigation status',
          'FSAID_VERSION': 'source version', 'FSAID_BASE_YEAR': 'base year'}


class QueryContractError(ValueError):
    def __init__(self, code, **details):
        self.code, self.details = code, details
        super().__init__(json.dumps({'error': code, **details}))


def signature(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def filter_schema(fields, field_key='col'):
    """Numeric field literals cannot be strings in either planner or tool schemas."""
    variants = []
    for selected, value_types in [(set(fields) & NUMERIC_FIELDS, ['number']), (set(fields) - NUMERIC_FIELDS, ['string', 'number', 'boolean'])]:
        if not selected:
            continue
        values = [{'type': t} for t in value_types]
        value = {'anyOf': [*values, {'type': 'null'}, {'type': 'array', 'items': {'anyOf': deepcopy(values)}}]}
        variants.append({'type': 'object', 'properties': {field_key: {'type': 'string', 'enum': sorted(selected)},
            'op': {'type': 'string', 'enum': list(FILTER_OPS)}, 'value': value},
            'required': [field_key, 'op', 'value'], 'additionalProperties': False})
    return {'anyOf': variants}


def expression_schema(fields):
    field = {'type': 'string', 'enum': sorted(fields)}
    filt = filter_schema(fields)
    aggregate = {'type': 'object', 'properties': {
        'op': {'type': 'string', 'enum': list(AGGREGATES)}, 'field': field,
        'filters': {'type': 'array', 'items': filt}, 'group_by': {'type': 'array', 'items': field},
        'order': {'type': 'string', 'enum': ['asc', 'desc']}, 'limit': {'type': 'integer', 'minimum': 1, 'maximum': 100},
        'include_ties': {'type': 'boolean'}},
        'required': ['op', 'field', 'filters', 'group_by', 'order', 'limit', 'include_ties'], 'additionalProperties': False}
    aggregate['description'] = ('Aggregate or grouped ranking. count counts selected rows, including null field values; '
                                'count_nonnull counts only rows with non-null field values. '
                                'sum rejects missing selected measurements; mean/min/max ignore null field values. '
                                'Grouped results use competition ranks; '
                                'equal values are ordered lexicographically by the group keys.')
    scalar = deepcopy(aggregate)
    scalar['properties']['group_by']['maxItems'] = 0
    scalar['description'] = 'Scalar aggregate: group_by must be empty, including when filters select one group.'
    ratio = {'type': 'object', 'properties': {'op': {'type': 'string', 'enum': ['ratio']},
        'numerator': deepcopy(scalar), 'denominator': deepcopy(scalar),
        'scale': {'type': 'integer', 'enum': [1, 100]}, 'require_subset': {'type': 'boolean'}},
        'required': ['op', 'numerator', 'denominator', 'scale', 'require_subset'], 'additionalProperties': False}
    ratio['description'] = 'scale * numerator / denominator. Each scalar operand has its own complete filters. Use scale=100 for a percentage or 1 for a unitless ratio; zero denominator yields an undefined result.'
    return {'anyOf': [aggregate, ratio]}


def canonical_filters(filters):
    # Conjunction order and repeated identical clauses do not change meaning.
    # NOT IN the empty set is True, including for missing values. IN [] stays
    # False and must never be silently removed.
    return [json.loads(s) for s in sorted({json.dumps(f, sort_keys=True) for f in filters
        if not (isinstance(f, dict) and f.get('op') == 'not_in' and f.get('value') == [])})]


def canonical_expression(expression, common_filters=()):
    expression = deepcopy(expression)
    if expression.get('op') == 'ratio':
        expression['numerator'] = canonical_expression(expression['numerator'], common_filters)
        expression['denominator'] = canonical_expression(expression['denominator'], common_filters)
        return expression
    expression['filters'] = canonical_filters(list(common_filters) + list(expression.get('filters', [])))
    expression.setdefault('group_by', [])
    expression.setdefault('order', 'desc')
    expression.setdefault('limit', 100)
    expression.setdefault('include_ties', True)
    if not expression['group_by']:
        expression.update(order='desc', limit=1, include_ties=True)
    return expression


def literal_key(col, value):
    """Comparison key for a categorical literal: case, spaces and punctuation are ignored ('Santa Rosa' = 'SantaRosa'); the dataset-version field also ignores the shared 'FSAID' prefix ('XIII' = 'FSAID XIII').
    Used only at the tool-call boundary to find the one official spelling; the contract itself stays an exact validator."""
    key = re.sub(r'[^a-z0-9]', '', str(value).lower())
    return key.removeprefix('fsaid') if col == 'FSAID_VERSION' else key


def checked_filters(frame, filters):
    """Validate exact categorical literals without turning errors into empty data."""
    import pandas as pd
    result = []
    for raw in filters:
        if isinstance(raw, dict) and raw.get('op') in {'isnull', 'notnull'} and 'value' not in raw:
            raw = dict(raw, value=None)
        if not isinstance(raw, dict) or set(raw) != {'col', 'op', 'value'}:
            raise QueryContractError('invalid_filter_shape')
        col, op, value = raw['col'], raw['op'], raw['value']
        if col not in frame.columns:
            raise QueryContractError('unknown_field', field=col, allowed_fields=list(frame.columns))
        if op not in FILTER_OPS:
            raise QueryContractError('invalid_filter_operator', allowed_operators=list(FILTER_OPS))
        series = frame[col]
        if pd.api.types.is_numeric_dtype(series) and op not in {'isnull', 'notnull'}:
            values = value if isinstance(value, list) else [value]
            if any(v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)) for v in values):
                raise QueryContractError('numeric_filter_requires_number', field=col,
                                         hint='Use numeric literals for numeric columns; invalid types are not evidence of zero matches.')
        if op in {'eq', 'ne', 'in', 'not_in'} and not pd.api.types.is_numeric_dtype(series):
            values = value if op in {'in', 'not_in'} and isinstance(value, list) else [value]
            allowed = {str(x) for x in series.dropna().unique()}
            # A large identifier universe can legitimately contain an absent key.
            # Low-cardinality enums, by contrast, have a concrete public vocabulary.
            if col not in {'ALG_ID', 'PermitID'} and len(allowed) <= 512:
                invalid = [v for v in values if v is not None and str(v) not in allowed]
                if invalid:
                    raise QueryContractError('invalid_categorical_value', field=col, rejected=invalid,
                                             allowed_values=sorted(allowed), hint='Correct the filter; an invalid literal is not evidence of zero matches.')
        result.append(deepcopy(raw))
    return canonical_filters(result)


def select_rows(frame, filters):
    import pandas as pd
    selected = frame
    for f in filters:
        s, op, value = selected[f['col']], f['op'], f['value']
        if op == 'eq': mask = s == value
        elif op == 'ne': mask = s != value
        elif op == 'in': mask = s.isin(value if isinstance(value, list) else [value])
        elif op == 'not_in': mask = ~s.isin(value if isinstance(value, list) else [value])
        elif op == 'contains': mask = s.astype('string').str.contains(str(value), case=False, regex=False, na=False)
        elif op == 'isnull': mask = s.isna()
        elif op == 'notnull': mask = s.notna()
        else:
            numeric = pd.to_numeric(s, errors='coerce')
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise QueryContractError('numeric_filter_requires_number', field=f['col'])
            mask = {'gt': numeric.gt, 'ge': numeric.ge, 'lt': numeric.lt, 'le': numeric.le}[op](value)
        selected = selected.loc[mask.fillna(False)]
    return selected


def _unit(expression):
    op = expression['op']
    if op == 'count': return 'polygons'
    if op == 'count_nonnull': return 'non-null values'
    if op == 'nunique': return 'distinct values'
    return UNITS.get(expression['field'], expression['field'])


def _unit_mismatch(n, d):
    return QueryContractError('ratio_unit_mismatch', numerator_unit=_unit(n), denominator_unit=_unit(d),
                              hint='A ratio needs identical units on both operands. For an average per row use a mean aggregate of the field instead of a ratio of a sum to a count.')


def _aggregate(frame, expression):
    import pandas as pd
    op, field = expression['op'], expression['field']
    if op == 'count': return len(frame)
    if op == 'count_nonnull': return int(frame[field].notna().sum())
    if op == 'nunique': return int(frame[field].nunique())
    original = frame[field]
    values = pd.to_numeric(original, errors='coerce')
    if (original.notna() & values.isna()).any():
        raise QueryContractError('non_numeric_aggregation', field=field, op=op)
    if any(not math.isfinite(float(x)) for x in values.dropna()):
        raise QueryContractError('nonfinite_input', field=field)
    # Missing numeric measurements are not silently counted as zero.
    if op == 'sum' and values.isna().any():
        raise QueryContractError('missing_sum_measurement', field=field)
    if not len(values.dropna()): return 0 if op == 'sum' and not len(frame) else None
    value = values.quantile(.9 if op == 'p90' else .95, interpolation='linear') if op in {'p90', 'p95'} else getattr(values, op)()
    return float(value)


def _evaluate(frame, expression):
    selected = select_rows(frame, expression['filters'])
    group = expression['group_by']
    if not group:
        return {'rows': [{'value': _aggregate(selected, expression)}], 'unit': _unit(expression),
                'matched_rows': len(selected), 'total_groups': 1, 'group_by': []}, set(selected.index)
    def cell(x):
        import pandas as pd
        return '(missing)' if pd.isna(x) else x.item() if hasattr(x, 'item') else x
    rows = []
    for key, sub in selected.groupby(group, dropna=False, sort=False):
        key = key if isinstance(key, tuple) else (key,)
        rows.append({**{g: cell(k) for g, k in zip(group, key)}, 'value': _aggregate(sub, expression)})
    sign = -1 if expression['order'] == 'desc' else 1
    rows.sort(key=lambda r: (r['value'] is None, sign * r['value'] if r['value'] is not None else 0,
                             tuple(str(r[g]) for g in group)))
    previous, rank = object(), 0
    for i, row in enumerate(rows, 1):
        if row['value'] != previous: rank = i
        row['rank'], previous = rank, row['value']
    output = [r for i, r in enumerate(rows, 1) if (r['rank'] if expression['include_ties'] else i) <= expression['limit']]
    return {'rows': output, 'unit': _unit(expression), 'matched_rows': len(selected),
            'total_groups': len(rows), 'group_by': group}, set(selected.index)


def validate_expression(expression, fields):
    from jsonschema import validate, ValidationError
    try:
        validate(expression, expression_schema(fields))
    except ValidationError as error:
        if isinstance(expression, dict) and expression.get('op') == 'ratio' and any(
                isinstance(expression.get(key), dict) and expression[key].get('group_by')
                for key in ('numerator', 'denominator')):
            raise QueryContractError('ratio_requires_scalar_operands', expected_group_by=[],
                                     hint='A filtered total is scalar. Grouped ratios require a different result contract.') from error
        raise QueryContractError('invalid_expression', detail=error.message[:500]) from error
    if expression.get('op') == 'ratio':
        numerator, denominator = expression['numerator'], expression['denominator']
        if _unit(numerator) != _unit(denominator):
            raise _unit_mismatch(numerator, denominator)
        if expression['require_subset'] and (numerator['op'] != denominator['op'] or
                numerator['op'] not in {'sum', 'count'} or numerator['field'] != denominator['field']):
            raise QueryContractError('share_requires_same_additive_measure_and_subset')


def execute(frame, expression, source, fields):
    validate_expression(expression, fields)
    if not source.get('fsaid_dataset') or source.get('fsaid_base_year') is None or not source.get('fsaid_artifact_sha256'):
        raise QueryContractError('unidentified_snapshot')
    expression = canonical_expression(expression)
    leaves = [expression['numerator'], expression['denominator']] if expression['op'] == 'ratio' else [expression]
    for leaf in leaves:
        leaf['filters'] = checked_filters(frame, leaf['filters'])
        if len(set(leaf['group_by'])) != len(leaf['group_by']):
            raise QueryContractError('duplicate_group_field')
    if expression['op'] == 'ratio':
        n, d = leaves
        if n['group_by'] or d['group_by']:
            raise QueryContractError('ratio_requires_scalar_operands')
        if _unit(n) != _unit(d):
            raise _unit_mismatch(n, d)
        nr, nids = _evaluate(frame, n)
        dr, dids = _evaluate(frame, d)
        nv, dv = nr['rows'][0]['value'], dr['rows'][0]['value']
        if expression['require_subset']:
            if n['op'] != d['op'] or n['op'] not in {'sum', 'count'} or n['field'] != d['field'] or not nids <= dids:
                raise QueryContractError('share_requires_same_additive_measure_and_subset')
            if nv is not None and dv is not None and not 0 <= nv <= dv:
                raise QueryContractError('share_measure_out_of_bounds')
        undefined = dv is None or nv is None or dv == 0
        value = None if undefined else expression['scale'] * nv / dv
        result = {'rows': [{'value': value}], 'unit': 'percent' if expression['scale'] == 100 else 'ratio',
                  'group_by': [], 'numerator': nr, 'denominator': dr,
                  'reason': 'zero_or_missing_denominator_or_operand' if undefined else None}
    else:
        result, _ = _evaluate(frame, expression)
    if any(isinstance(r['value'], float) and not math.isfinite(r['value']) for r in result['rows']):
        raise QueryContractError('nonfinite_output')
    return receipt(expression, result, source)


def source_identity(source):
    return {k: source.get(k) for k in ('fsaid_dataset', 'fsaid_base_year', 'fsaid_artifact_sha256')}


def receipt(expression, result, source):
    payload = {'schema': 'crop-expression/v1', 'expression': canonical_expression(expression),
               'source': source_identity(source), 'result': result, 'status': 'ok'}
    payload['fact_id'] = signature(payload)
    return payload


def verify_receipt(value, expression, source):
    if value.get('schema') != 'crop-expression/v1' or value.get('status') != 'ok': return False
    unsigned = {k: v for k, v in value.items() if k != 'fact_id'}
    return (value.get('fact_id') == signature(unsigned)
            and value.get('expression') == canonical_expression(expression)
            and value.get('source') == source_identity(source))


def adapt_scalar_query(args, result, expression):
    """Alternative path: bind an existing scalar query result without rereading data.

    Aggregation display aliases are transport keys, not semantic metric identities.
    Only the actual executed field/function/scope are compared with the goal.
    """
    if expression.get('op') == 'ratio' or expression.get('group_by') or args.get('group_by') or result.get('error'):
        return None
    actual_filters = canonical_filters(args.get('filters') or [])
    if actual_filters != canonical_filters(expression.get('filters') or []):
        return None
    for agg in args.get('aggregates') or []:
        if agg.get('col') != expression.get('field') or agg.get('func') != expression.get('op'):
            continue
        key = agg.get('as') or f"{agg['func']}_{agg['col']}"
        values = result.get('aggregate', {})
        if key not in values or isinstance(values[key], bool):
            continue
        if values[key] is not None and (not isinstance(values[key], (int, float)) or not math.isfinite(values[key])):
            continue
        return receipt(expression, {'rows': [{'value': values[key]}], 'unit': _unit(expression),
                       'group_by': [], 'matched_rows': result.get('matched_parcels'), 'total_groups': 1}, result.get('data_version', {}))
    return None


def compose_ratio(expression, numerator, denominator, source):
    """Combine observed scalar facts without rerunning queries or trusting model arithmetic.

    For a share, conjunction containment is a sufficient proof of row-set inclusion.
    This deliberately rejects other potentially equivalent predicates unless a separate
    proof is available. Both observations must belong to the same source snapshot.
    """
    if expression.get('op') != 'ratio':
        raise QueryContractError('composition_requires_ratio')
    expression = canonical_expression(expression)
    n, d = expression['numerator'], expression['denominator']
    fields = {leaf['field'] for leaf in (n, d)} | {f['col'] for leaf in (n, d) for f in leaf['filters']}
    validate_expression(expression, fields)
    if n['group_by'] or d['group_by']:
        raise QueryContractError('ratio_requires_scalar_operands')
    if not verify_receipt(numerator, n, source) or not verify_receipt(denominator, d, source):
        raise QueryContractError('operand_scope_or_source_mismatch')
    nr, dr = numerator['result'], denominator['result']
    if nr['group_by'] or dr['group_by'] or len(nr['rows']) != 1 or len(dr['rows']) != 1:
        raise QueryContractError('ratio_requires_scalar_operands')
    if nr['unit'] != _unit(n) or dr['unit'] != _unit(d) or _unit(n) != _unit(d):
        raise QueryContractError('ratio_unit_mismatch')
    nv, dv = nr['rows'][0]['value'], dr['rows'][0]['value']
    if any(v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)) for v in (nv, dv)):
        raise QueryContractError('nonfinite_or_invalid_operand')
    if expression['require_subset']:
        clauses = lambda leaf: {json.dumps(f, sort_keys=True) for f in leaf['filters']}
        if n['op'] != d['op'] or n['op'] not in {'sum', 'count'} or n['field'] != d['field'] or not clauses(d) <= clauses(n):
            raise QueryContractError('share_subset_not_proven')
        if nv is not None and dv is not None and not 0 <= nv <= dv:
            raise QueryContractError('share_measure_out_of_bounds')
    undefined = nv is None or dv is None or dv == 0
    value = None if undefined else expression['scale'] * nv / dv
    if value is not None and not math.isfinite(value):
        raise QueryContractError('nonfinite_output')
    return receipt(expression, {'rows': [{'value': value}], 'unit': 'percent' if expression['scale'] == 100 else 'ratio',
                    'group_by': [], 'numerator': nr, 'denominator': dr,
                    'operand_fact_ids': [numerator['fact_id'], denominator['fact_id']],
                    'reason': 'zero_or_missing_denominator_or_operand' if undefined else None}, source)


def render(fact, chinese=False):
    """Render only host facts. No model-authored number, path or unsupported prose."""
    expr, result, source = fact['expression'], fact['result'], fact['source']
    def number(v):
        return 'undefined' if v is None else wording.grouped(v)
    def escape(v): return str(v).replace('|', '\\|').replace('\n', ' ')
    unit = '%' if result['unit'] == 'percent' else ' ' + result['unit']
    group = result['group_by']
    if group:
        # A typed parcel_expression result is ranked and carries rank on every
        # row.  A complete table adapted from query_parcels is grouped but
        # unranked, so it deliberately has no rank field.  Rendering must keep
        # that distinction instead of rejecting a valid complete table.
        ranked = bool(result['rows']) and all('rank' in row for row in result['rows'])
        columns = (['Rank'] if ranked else []) + [LABELS.get(g, g) for g in group] + [result['unit']]
        lines = [op_name(expr['op']) + ' of ' + LABELS.get(expr['field'], expr['field']) + ' by ' + ', '.join(LABELS.get(g, g) for g in group) + ':', '',
                 '| ' + ' | '.join(columns) + ' |', '|'+ '---|' * len(columns)]
        lines += ['| ' + ' | '.join(([str(row['rank'])] if ranked else []) +
                  [escape(row[g]) for g in group] + [number(row['value'])]) + ' |' for row in result['rows']]
        if not result['rows']: lines = ['No matching groups were found.' if not chinese else '没有匹配的分组。']
    else:
        value = result['rows'][0]['value']
        name = 'Share' if expr['op'] == 'ratio' and expr['require_subset'] else 'Ratio' if expr['op'] == 'ratio' else op_name(expr['op']) + ' of ' + LABELS.get(expr['field'], expr['field'])
        if value is None:
            reason = ('an operand is missing or the denominator is zero' if expr['op'] == 'ratio'
                      else 'there are no valid matching values')
            lines = [f'{name}: **undefined** ({reason}).' if not chinese else
                     f'{name}：**未定义**（缺少操作数或分母为零）。' if expr['op'] == 'ratio' else
                     f'{name}：**未定义**（没有有效的匹配值）。']
        else:
            lines = [f'{name}: **{number(value)}{unit}**.']
    # Render the real query scope, never a planner-written scope summary.
    def scope(leaf):
        words = {'eq': '=', 'ne': 'excluding', 'gt': '>', 'ge': '≥', 'lt': '<', 'le': '≤',
                 'in': 'in', 'not_in': 'excluding', 'contains': 'contains', 'isnull': 'missing', 'notnull': 'known'}
        clauses = [f"{LABELS.get(f['col'], f['col'])} {words[f['op']]} {escape(f['value'])}" for f in leaf['filters']]
        if not any(f['col'] in {'CROP2023', 'Crop'} for f in leaf['filters']):
            clauses.append('no crop filter; Fallow is included where mapped')
        return '; '.join(clauses) or 'all mapped agricultural land'
    if expr['op'] == 'ratio':
        lines += ['', 'Numerator: ' + scope(expr['numerator']) + '.', 'Denominator: ' + scope(expr['denominator']) + '.']
    else:
        lines += ['', 'Scope: ' + scope(expr) + '.']
    lines += ['', f"Source: {source['fsaid_dataset']} (base year {source['fsaid_base_year']}). "
              "FSAID mapped acreage is modeled; it is not a direct observation of harvest or parcel condition on the map date."]
    return '\n'.join(lines)
