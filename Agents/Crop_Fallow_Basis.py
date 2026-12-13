"""Both fallow bases when the user states none.

Fallow (idle) land is mapped agricultural land and is not a crop. A request that does not say
whether it counts has two readings. The host therefore pairs each selected result with the same
result on the other basis and renders both, each under its own scope line. A pair is added only
when the two results differ, so a result that never touches fallow land stays single.

The module holds no question text, question IDs or reference values. It reads the request only
to see whether the user named fallow land at all.
"""
from __future__ import annotations

import re
from copy import deepcopy

from Agents import Answer_Wording as wording
from Agents import Crop_Query_Contracts as query

CLASS, CROP, FALLOW = 'CROP2023', 'Crop', 'Fallow'
_STATED = re.compile(r'fallow|\bidle\b|\bcropland\b|休耕|闲置|撂荒|弃耕|耕地', re.I)

PREFACE = ('The request does not say whether fallow (idle) land counts, so each result that depends on it '
           'is given both ways.')
PREFACE_ZH = '问题没有说明是否计入休耕地，受其影响的结果按两种口径分别给出。'
SAME = 'The request does not say whether fallow (idle) land counts: the result is the same either way.'
SAME_ZH = '问题没有说明是否计入休耕地：计入与否结果相同。'
SAME_AFTER = ' A result given once is the same either way.'
SAME_AFTER_ZH = '只给出一次的结果，计入与否相同。'


def _with_fallow(expression):
    expression = query.canonical_expression(expression)
    leaves = [expression['numerator'], expression['denominator']] if expression['op'] == 'ratio' else [expression]
    return 'open' in [_state(leaf) for leaf in leaves]


def headline(available, pairs, chinese=False):
    """Both results of each pair in words, one line per basis, for results that are a single value. Tables speak for themselves."""
    number = wording.grouped
    lines = []
    for pair in pairs:
        items = [available.get(i) or {} for i in pair]
        if all('fact' in x for x in items):
            facts = [x['fact'] for x in items]
            if any(f['result']['group_by'] or not f['result']['rows'] or f['result']['rows'][0]['value'] is None for f in facts):
                continue
            expr = facts[0]['expression']
            name = 'Share' if expr['op'] == 'ratio' else query.op_name(expr['op']) + ' of ' + query.LABELS.get(expr['field'], expr['field'])
            both = [(_with_fallow(f['expression']), number(f['result']['rows'][0]['value']) + ('%' if f['result']['unit'] == 'percent' else ' ' + f['result']['unit'])) for f in facts]
        elif all('tool_view' in x and x['tool_view'].get('tool') == 'crop_share' for x in items):
            views = [x['tool_view'] for x in items]
            if any(v['value'] is None for v in views):
                continue
            name = f"{views[0]['crop_filter']['canonical']} share of mapped acreage"
            both = [(v['metric'] == 'pct_of_all_agland', number(v['value']) + '%') for v in views]
        else:
            continue
        if {w for w, _ in both} != {True, False}:
            continue
        for with_fallow, text in sorted(both, key=lambda x: not x[0]):
            basis = ('计入休耕地' if with_fallow else '不计休耕地') if chinese else ('counting fallow land' if with_fallow else 'not counting fallow land')
            lines.append(f"{name}, {basis}: **{text}**.")
    return lines


def preface(paired, same, chinese=False):
    """The host sentence about the fallow basis: both results are given, or one result holds on both bases."""
    if paired:
        return (PREFACE_ZH if chinese else PREFACE) + ((SAME_AFTER_ZH if chinese else SAME_AFTER) if same else '')
    return (SAME_ZH if chinese else SAME) if same else ''


def stated(request_text):
    """True when the user named fallow land, idle land or cropland: the basis is then the user's own."""
    return bool(_STATED.search(request_text or ''))


def _names_fallow(clause):
    values = clause['value'] if isinstance(clause['value'], list) else [clause['value']]
    return any(isinstance(v, str) and 'fallow' in v.lower() for v in values)


def _state(leaf):
    """'named' = the operand selects fallow rows itself; 'fixed' = a crop or class is selected, so fallow never enters;
    'excluded' = fallow is filtered out; 'open' = fallow is included where mapped."""
    state = 'open'
    for f in leaf['filters']:
        if f['col'] in (CLASS, CROP) and f['op'] in ('eq', 'in', 'contains'):
            if _names_fallow(f):
                return 'named'
            state = 'fixed'
        elif state != 'fixed' and f['col'] == CLASS and (
                (f['op'] == 'ne' and f['value'] == FALLOW) or
                (f['op'] == 'not_in' and isinstance(f['value'], list) and FALLOW in f['value'])):
            state = 'excluded'
    return state


def _switch(leaf, state):
    leaf = deepcopy(leaf)
    if state == 'open':
        leaf['filters'] = [*leaf['filters'], {'col': CLASS, 'op': 'ne', 'value': FALLOW}]
    elif state == 'excluded':
        kept = []
        for f in leaf['filters']:
            if f['col'] == CLASS and f['op'] == 'ne' and f['value'] == FALLOW:
                continue
            if f['col'] == CLASS and f['op'] == 'not_in' and isinstance(f['value'], list) and FALLOW in f['value']:
                rest = [v for v in f['value'] if v != FALLOW]
                if rest:
                    kept.append({**f, 'value': rest})
                continue
            kept.append(f)
        leaf['filters'] = kept
    return leaf


def counterpart(expression):
    """The same expression on the other fallow basis, or None when the basis is fixed, named or mixed."""
    expression = query.canonical_expression(expression)
    ratio = expression['op'] == 'ratio'
    leaves = [expression['numerator'], expression['denominator']] if ratio else [expression]
    states = [_state(leaf) for leaf in leaves]
    moving = {s for s in states if s in ('open', 'excluded')}
    if 'named' in states or len(moving) != 1:
        return None
    switched = [_switch(leaf, s) for leaf, s in zip(leaves, states)]
    if ratio:
        return query.canonical_expression({**expression, 'numerator': switched[0], 'denominator': switched[1]})
    return query.canonical_expression(switched[0])


SAME_RESULT = object()      # the other basis exists and gives the same rows


def _rows(result):
    return [{k: v for k, v in row.items()} for row in result.get('rows', [])]


def _fact_counterpart(host, fact, ledger, source, actions, map_state):
    expression = counterpart(fact['expression'])
    if expression is None:
        return None
    _, packet, _ = host._execute_evidence_tool('parcel_expression', {'expression': expression}, ledger, actions,
                                               map_state, source=source)
    other = packet.get('result', {}).get('fact') if not packet.get('error') else None
    if not isinstance(other, dict):
        return None
    return SAME_RESULT if _rows(other['result']) == _rows(fact['result']) else 'fact_' + other['fact_id']


def _view_counterpart(host, view, ledger, source, actions, map_state):
    from Agents import Crop_Tool_Selections as tool_views
    packet, metric = view['packet'], view['metric']
    if view['tool'] == 'crop_share':
        other = {'pct_of_cropland': 'pct_of_all_agland', 'pct_of_all_agland': 'pct_of_cropland'}.get(metric)
        twin = next((v for v in tool_views.project(packet, source) if v['metric'] == other), None)
        return None if not twin else SAME_RESULT if twin['value'] == view['value'] else twin['selection_id']
    if view['tool'] == 'rank_crops':
        args = {**packet['args'], 'include_fallow': not view['fallow_included']}
        result = host._dispatch('rank_crops', args, actions, map_state)
        twin_packet = host._record_evidence(ledger, 'rank_crops', args, result)
        twin = next((v for v in tool_views.project(twin_packet, source) if v['metric'] == metric), None)
        return None if not twin else SAME_RESULT if twin['rows'] == view['rows'] else twin['selection_id']
    return None


def expand(host, selection_ids, ledger, source, request_text, actions, map_state=None):
    """(selection ids with the other basis placed after each result that depends on it, the pairs as (selected, other),
    whether any result was checked on the other basis and found the same)."""
    from Agents import Crop_Answer_Selections as selections
    if stated(request_text):
        return list(selection_ids), [], False
    out, paired, same = [], [], False
    for ident in selection_ids:
        out.append(ident)
        item = selections.catalog(host, ledger, source).get(ident)
        if not item:
            continue
        if 'fact' in item:
            other = _fact_counterpart(host, item['fact'], ledger, source, actions, map_state)
        elif 'tool_view' in item:
            other = _view_counterpart(host, item['tool_view'], ledger, source, actions, map_state)
        else:
            other = None
        if other is SAME_RESULT:
            same = True
        if not other or other is SAME_RESULT:
            continue
        paired.append((ident, other))
        if other not in selection_ids and other not in out:
            out.append(other)
    return out, paired, same
