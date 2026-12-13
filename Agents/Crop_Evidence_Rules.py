"""Bounded planner with exact integer partition rules; no float sum reassociation.

Inputs are a fixed expression, host-issued receipts, a source identity and public
capabilities. Numerical evidence never comes from planned/future calls. The host uses these rules to
check existing evidence before executing the original query.
"""
from copy import deepcopy
from fractions import Fraction
from itertools import combinations
import math

from Agents import Crop_Query_Contracts as q

MAX_NODES = 24
MAX_PARTITIONS = 4
ALLOWED = {'sum', 'count', 'count_nonnull', 'mean', 'ratio'}


def key(expression):
    return q.signature(q.canonical_expression(expression))


def unit(expression):
    if expression['op'] == 'ratio': return 'percent' if expression['scale'] == 100 else 'ratio'
    if expression['op'] == 'count': return 'polygons'
    if expression['op'] == 'count_nonnull': return 'non-null values'
    return q.UNITS.get(expression['field'], expression['field'])


def close(a, b):
    # Conflicting host receipts must not be merged using a numeric tolerance.
    # In particular, adjacent integer counts above 2**53 remain distinct.
    return a == b


def branches(expression):
    """Sufficient algebraic decompositions; no snapshot-dependent containment."""
    e = q.canonical_expression(expression)
    if e.get('group_by') or e['op'] not in ALLOWED:
        raise ValueError('unsupported_expression')
    if e['op'] == 'ratio':
        return [('ratio', [e['numerator'], e['denominator']])]
    if e['op'] == 'mean':
        s = deepcopy(e); s['op'] = 'sum'
        s['filters'] = q.canonical_filters(s['filters'] + [{'col': e['field'], 'op': 'notnull', 'value': None}])
        n = deepcopy(e); n['op'] = 'count_nonnull'
        return [('mean_nonnull', [s, n])]
    # Reassociating independently rounded sums is not the same floating-point
    # program. Only integer counts have a certified additive partition rule.
    if e['op'] not in {'count', 'count_nonnull'}:return []
    # Equality classes form a disjoint, exhaustive partition of one explicit IN.
    for index, clause in enumerate(e['filters']):
        vals = clause.get('value')
        if clause['op'] != 'in' or not isinstance(vals, list): continue
        if not 2 <= len(vals) <= MAX_PARTITIONS or any(type(v) not in (str, int) for v in vals): continue
        if len({(type(v), v) for v in vals}) != len(vals): continue
        children = []
        for value in vals:
            child = deepcopy(e)
            child['filters'][index] = {'col': clause['col'], 'op': 'eq', 'value': value}
            children.append(q.canonical_expression(child))
        return [('disjoint_partition', children)]
    return []


def graph(expression):
    nodes, rules = {}, {}
    def visit(e, depth=0):
        if depth > 5: raise ValueError('derivation_depth_limit')
        e = q.canonical_expression(e); k = key(e)
        if k in nodes: return
        fields = set()
        leaves = [e['numerator'], e['denominator']] if e['op'] == 'ratio' else [e]
        for leaf in leaves:
            fields.add(leaf['field']); fields.update(f['col'] for f in leaf['filters'])
        q.validate_expression(e, fields)
        nodes[k] = e
        if len(nodes) > MAX_NODES: raise ValueError('derivation_node_limit')
        rules[k] = branches(e)
        for _, children in rules[k]:
            for child in children: visit(child, depth + 1)
    visit(expression)
    return nodes, rules


def permitted(expression, capabilities):
    """Declared capability envelope, not a prediction of network success."""
    e = q.canonical_expression(expression)
    if e['op'] not in capabilities['operations']: return False
    leaves = [e['numerator'], e['denominator']] if e['op'] == 'ratio' else [e]
    if capabilities.get('single_value_scopes_only'):
        if any(f['op'] == 'in' and isinstance(f['value'], list) and len(f['value']) > 1
               for leaf in leaves for f in leaf['filters']): return False
    return True


def validate_fact(fact, source):
    try:
        e = fact['expression']; r = fact['result']; v = r['rows'][0]['value']
        if not q.verify_receipt(fact, e, source): return False
        if r['group_by'] or len(r['rows']) != 1 or r['unit'] != unit(e): return False
        if v is not None and (type(v) not in (int, float) or not math.isfinite(v)): return False
        if e['op'] in {'count', 'count_nonnull'} and (type(v) not in (int, float) or v < 0 or int(v) != v): return False
        if e['op'] == 'sum' and v is None: return False
        return True
    except (KeyError, TypeError, ValueError, IndexError): return False


def combine(e, rule, children, source):
    facts = [c['fact'] for c in children]
    vals = [f['result']['rows'][0]['value'] for f in facts]
    if rule == 'ratio':
        fact = q.compose_ratio(e, facts[0], facts[1], source)
    else:
        if rule == 'mean_nonnull':
            a, n = vals
            if a is None or n is None: raise ValueError('missing_operand')
            if n == 0 and a != 0: raise ValueError('inconsistent_empty_population')
            # Preserve the runtime's binary floating division. Converting an
            # already rounded sum to decimal rational changes its value again.
            value = None if n == 0 else a / n
        elif rule == 'disjoint_partition':
            if any(v is None for v in vals): raise ValueError('missing_partition_value')
            exact = sum((Fraction(str(v)) for v in vals), Fraction(0))
            if exact.denominator != 1:raise ValueError('noninteger_count_partition')
            value = int(exact)
        else: raise ValueError('unknown_derivation_rule')
        fact = q.receipt(e, {'rows': [{'value': value}], 'unit': unit(e), 'group_by': [],
                            'derivation_rule': rule, 'operand_fact_ids': [f['fact_id'] for f in facts]}, source)
    return {'fact': fact, 'proof': {'rule': rule, 'expression': e, 'children': [c['proof'] for c in children]}}


def inspect(expression, receipts, source, capabilities, budget, ambiguities=()):
    """Return readiness plus minimum *call count within this finite rule graph*."""
    if ambiguities:
        return {'status': 'needs_clarification', 'reasons': list(ambiguities), 'calls': [], 'fact': None}
    identity = q.source_identity(source)
    if any(identity.get(k) is None for k in identity):
        return {'status': 'unsupported', 'reason': 'incomplete_source_identity', 'calls': [], 'fact': None}
    try: nodes, rules = graph(expression)
    except (ValueError, KeyError, TypeError, q.QueryContractError) as exc:
        return {'status': 'unsupported', 'reason': str(exc), 'calls': [], 'fact': None}
    observed = {}; invalid = 0
    for f in receipts:
        if not validate_fact(f, source): invalid += 1; continue
        k = key(f['expression'])
        if k in nodes: observed.setdefault(k, []).append(f)
    memo = {}; conflicts = set()
    def derive(k):
        if k in memo: return memo[k]
        options = [{'fact': f, 'proof': {'rule': 'observed', 'fact_id': f['fact_id'], 'expression': nodes[k]}}
                   for f in observed.get(k, [])]
        for rule, children in rules[k]:
            parts = [derive(key(c)) for c in children]
            if all(parts):
                try: options.append(combine(nodes[k], rule, parts, source))
                except q.QueryContractError as exc:
                    # A sufficient subset proof can be unavailable even though a
                    # direct execution certified actual row-set containment.
                    # Missing proof is not contradictory numerical evidence.
                    if exc.code != 'share_subset_not_proven':
                        conflicts.add(k)
                except (ValueError, KeyError, TypeError):
                    conflicts.add(k)
        if options and any(not close(options[0]['fact']['result']['rows'][0]['value'],
                                     other['fact']['result']['rows'][0]['value']) for other in options[1:]):
            conflicts.add(k)
        memo[k] = options[0] if options and k not in conflicts else None
        return memo[k]
    root = key(expression); result = derive(root)
    common = {'invalid_receipts_ignored': invalid, 'graph_nodes': len(nodes), 'calls': [], 'fact': None}
    if conflicts:
        return {**common, 'status': 'conflicting_evidence', 'conflicting_nodes': sorted(conflicts)}
    if result:
        return {**common, 'status': 'ready', **result}
    ready = {k for k, v in memo.items() if v}
    def reaches(keys):
        reached = set(ready) | set(keys)
        while True:
            new = {k for k in nodes if any(all(key(c) in reached for c in children) for _, children in rules[k])}
            if new <= reached: return root in reached
            reached |= new
    candidates = sorted(k for k, e in nodes.items() if k not in ready and permitted(e, capabilities))
    # The hard bound prevents silently treating an incomplete search as impossible.
    if len(candidates) > 14:
        return {**common, 'status': 'unsupported', 'reason': 'planning_search_limit'}
    minimum = None
    for n in range(len(candidates) + 1):
        viable = [ks for ks in combinations(candidates, n) if reaches(ks)]
        if viable:
            # Prefer fewer returned operands/partitions for ties, then stable signature.
            def tie(ks):
                def weight(k):
                    e = nodes[k]; return len(str(e))
                return sum(weight(k) for k in ks), ks
            minimum = min(viable, key=tie); break
    if minimum is None:
        return {**common, 'status': 'unavailable_under_capabilities', 'reason': 'no_supported_derivation_in_declared_envelope'}
    if len(minimum) > budget:
        return {**common, 'status': 'unavailable_under_budget', 'minimum_calls': len(minimum)}
    return {**common, 'status': 'needs_evidence', 'minimum_calls': len(minimum),
            'calls': [nodes[k] for k in minimum], 'reason': 'declared_tools_can_supply_missing_operands'}
