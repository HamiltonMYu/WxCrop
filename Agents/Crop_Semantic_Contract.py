"""Legacy bounded interpretation checks, retained for historical replay tests.

Production planning no longer uses extract/reconcile: natural-language meaning
is owned by contextual LLM translation and review. source_predicate_errors is
the structural source-binding check still used by production.

Input is the latest original user text plus the public vocabulary, never planner
descriptions or answers. Each obligation retains a literal source span. This is
not a universal English parser: unsupported constructions remain visible, and
complete_nl_verification is always False. Only uniquely aligned, source-grounded
facets may repair a plan, before it is frozen. No labels or benchmark imports.
"""
from copy import deepcopy
import math
import re

from Agents import Crop_Query_Contracts as q

VERSION = 'crop-semantic-obligations/v1'
SOURCE_FIELDS = {'FSAID_VERSION', 'FSAID_BASE_YEAR'}
POPULATION_FIELDS = {'COUNTY', 'CROP2023', 'Crop', 'Irrig2023', 'ACRES2023'}
METRIC = re.compile(
    r'\b(?P<mean>(?:mean|average)\s+(?:mapped\s+|polygon\s+)?(?:acres?|acreage)(?:\s+per\s+(?:polygon|parcel))?)'
    r'|\b(?P<count>(?:(?:polygon|parcel)\s+counts?|number\s+of\s+[^,;.?!]{0,100}?\b(?:polygons|parcels)|count\s+of\s+(?:polygons|parcels)|counts?(?=\s+(?:by|[A-Z]))))'
    r'|\b(?P<sum>(?:(?:total|summed|combined)\s+(?:mapped\s+)?(?:acres?|acreage)|acreage))(?!\w)', re.I)
GROUPS = {'county': 'COUNTY', 'irrigation code': 'Irrig2023', 'coarse crop class': 'CROP2023',
          'coarse class': 'CROP2023', 'specific crop value': 'Crop', 'specific crop': 'Crop',
          'crop class': 'CROP2023', 'crop': 'Crop', 'county and irrigation code': None}
UNSUPPORTED = re.compile(r'\b(?:if|unless|suppose|example|whether|instead|except|either|weighted|median|percentile|maximum|minimum|largest|smallest|without|not\s+only|top|bottom|rank|ranking|ranked)\b', re.I)


def _filter(field, values, negative=False):
    values = list(dict.fromkeys(values))
    return {'col': field, 'op': ('ne' if negative else 'eq') if len(values) == 1 else ('not_in' if negative else 'in'),
            'value': values[0] if len(values) == 1 else values}


def _mentions(text, values):
    # Longest literal wins; punctuation/spacing are never fuzzily collapsed.
    names = sorted((str(v) for v in values), key=len, reverse=True)
    if not names: return []
    pattern = re.compile(r'(?<!\w)(?:' + '|'.join(re.escape(v) for v in names) + r')(?!\w)', re.I)
    lookup = {v.casefold(): v for v in names}
    return [(m.start(), m.end(), lookup[m[0].casefold()]) for m in pattern.finditer(text)]


def _population(text, catalog, base=None, counties=(), operands=None):
    """Return recognized field predicates and unknown/ambiguous facets.

    A field is replaced only after its local population is explicitly specified.
    Inclusion is not equality: it leaves the category unrestricted, while an
    exclusive or category-selected population contributes a positive predicate.
    """
    fields = deepcopy(base or {}); issues = []
    operands = operands or {}
    refs = [key for key in ('numerator', 'denominator') if re.search(r'\b' + key + r'\b', text, re.I)]
    if len(refs) == 1 and refs[0] in operands:
        fields = deepcopy(operands[refs[0]])
    elif refs:
        issues.append('unresolved_operand_reference')
    if re.search(r'\bboth\s+(?:entire\s+)?counties\b', text, re.I):
        if len(set(counties)) == 2: fields['COUNTY'] = [_filter('COUNTY', counties)]
        else: issues.append('unresolved_county_reference')
    elif re.search(r'\b(?:whole|entire)\s+county\b', text, re.I) and 'COUNTY' not in fields:
        issues.append('unresolved_county_reference')
    mentioned = _mentions(text, catalog.get('COUNTY', []))
    # Require a geographic cue, so a colliding crop and county name is not guessed.
    if mentioned and re.search(r'\bcount(?:y|ies)\b', text, re.I):
        names = [v for start, end, v in mentioned if not re.search(r'(?:specific\s+crop|coarse\s+class)\s*$', text[:start], re.I)]
        if names: fields['COUNTY'] = [_filter('COUNTY', names)]

    # Catalog-valued irrigation codes, including hyphenated modifiers.
    code_pattern = r'\b(?:irrigation[- ]+)?codes?[- ]+('
    allowed_codes = catalog.get('Irrig2023', [])
    if allowed_codes:
        literal = '(?:' + '|'.join(re.escape(str(v)) for v in sorted(allowed_codes, key=len, reverse=True)) + ')'
        code_pattern += literal + r'(?:\s+(?:or|and)\s+' + literal + r')*)\b'
        match = re.search(code_pattern, text, re.I)
        if match:
            negative = bool(re.search(r'\b(?:exclude|excluding|not)\s*$', text[:match.start()], re.I))
            fields['Irrig2023'] = [_filter('Irrig2023', [v for _, _, v in _mentions(match[1], allowed_codes)], negative)]
    if re.search(r'\b(?:all|every)\s+(?:irrigation\s+)?codes?\b(?![-])', text, re.I): fields['Irrig2023'] = []

    # Public taxonomy supplies values; no domain category literals are embedded.
    class_spans = _mentions(text, catalog.get('CROP2023', []))
    for field in ('CROP2023', 'Crop'):
        hits = _mentions(text, catalog.get(field, [])); positive, negative, inclusive = [], [], []
        for start, end, value in hits:
            prefix, suffix = text[:start], text[end:]
            if any(a <= start and end <= b for a, b, _ in mentioned) and re.match(r'\s+(?:and\s+\w+\s+)?count(?:y|ies)\b', suffix, re.I):
                continue
            if field == 'Crop' and any(a <= start and end <= b for a, b, _ in class_spans) and not re.search(r'\bspecific\s+crop\s*$', prefix, re.I):
                continue
            if field == 'Crop' and any(v == value for _, _, v in _mentions(text, catalog.get('CROP2023', []))):
                if not re.search(r'\bspecific\s+crop\s*$', prefix, re.I): continue
            if field == 'CROP2023' and re.search(r'\bspecific\s+crop\s*$', prefix, re.I): continue
            if re.search(r'(?:\bnon[- ]|\bexclud(?:e|ing)\s+(?:the\s+)?|\bnot\s+|\bdo not include\s+)$', prefix, re.I) and not re.search(r'\bdo not exclude\s*$', prefix, re.I):
                negative.append(value)
            elif re.search(r'\b(?:includ(?:e|ing)|do not exclude)\s*$', prefix, re.I):
                inclusive.append(value)
            elif (re.search(r'\b(?:only\s+(?:the\s+)?(?:coarse\s+)?classes|coarse\s+(?:crop\s+)?class|specific\s+crop)\s*$', prefix, re.I)
                  or re.match(r'\s+(?:polygons|parcels|class)\b', suffix, re.I)
                  or re.search(r'\b(?:classes|class)\b', prefix, re.I)):
                positive.append(value)
            else:
                issues.append('unbound_category_literal:' + field)
        if positive and inclusive: issues.append('mixed_inclusive_exclusive_category:' + field)
        if positive: fields[field] = [_filter(field, positive)]
        elif inclusive: fields[field] = []
        if negative: fields[field] = fields.get(field, []) + [_filter(field, negative, True)]
    if re.search(r'\b(?:all|every)\s+(?:coarse\s+)?classes\b', text, re.I):
        fields['CROP2023'] = []; fields['Crop'] = []

    # Intervals are conjunctive, including two bounds sharing one area unit.
    number = r'(\d+(?:\.\d+)?)'
    compare = r'(at least|no less than|more than|greater than|over|at most|no more than|less than|smaller than|below|under|strictly below)\s+'
    matches = list(re.finditer(compare + number, text, re.I))
    area = []
    ops = {'at least': 'ge', 'no less than': 'ge', 'more than': 'gt', 'over': 'gt', 'at most': 'le',
           'no more than': 'le', 'less than': 'lt', 'smaller than': 'lt', 'greater than': 'gt', 'below': 'lt', 'under': 'lt', 'strictly below': 'lt'}
    for match in matches:
        if not re.search(r'\b(?:mapped\s+)?acres?\b', text[match.end():]):
            continue
        op = ops[match[1].lower()]
        # Negating a size restriction flips its bound, not the whole population.
        if re.search(r'\bexclude\b[^.;]*\bpolygons?\s*$', text[:match.start()], re.I):
            op = {'ge': 'lt', 'gt': 'le', 'le': 'gt', 'lt': 'ge'}[op]
        area.append({'col': 'ACRES2023', 'op': op, 'value': float(match[2])})
    if area: fields['ACRES2023'] = area
    if re.search(r'\bevery\s+size\b', text, re.I): fields['ACRES2023'] = []
    return fields, issues


def _groups(tail):
    match = re.search(r'\b(?:by|for each)\s+(.+)', tail, re.I)
    if not match: return [], []
    body = re.split(r'\b(?:for|over|across|of|among|including|excluding)\b|[,.;]', match[1], maxsplit=1, flags=re.I)[0]
    body = re.sub(r'\s+and\s+(?:the|its|one|a|single|combined)?\s*$', '', body.strip().lower())
    fields = []
    for part in re.split(r'\s+and\s+', body):
        part = re.sub(r'^the\s+', '', part.strip())
        field = GROUPS.get(part)
        if not field: return None, ['unsupported_grouping:' + body]
        fields.append(field)
    return fields, []


def _leaf(op, fields, groups=()):
    return q.canonical_expression({'op': op, 'field': 'ALG_ID' if op == 'count' else 'ACRES2023',
        'filters': [f for values in fields.values() for f in values], 'group_by': list(groups),
        'order': 'desc', 'limit': 100, 'include_ties': True})


def extract(messages, catalog):
    text = next((m.get('content', '') for m in reversed(messages) if m.get('role') == 'user' and isinstance(m.get('content'), str)), '')
    result = {'version': VERSION, 'text_sha256': q.signature(text), 'obligations': [], 'unverified': [],
              'complete_nl_verification': False, 'coverage': 'bounded_explicit_statistics_latest_user_turn'}
    result['require_complete_groups'] = bool(re.search(r'\b(?:include|return|show)\s+(?:all|every(?: present)?)\s+groups?\b', text, re.I))
    # Quoted instructions, code, hypotheticals and prior-turn anaphora are outside
    # this grammar. Do not reinterpret their fragments as fresh commands.
    if re.search(r'```|~~~|^\s*>|[“”"]', text, re.M) or UNSUPPORTED.search(text):
        result['unverified'].append({'span': [0, len(text)], 'text': text, 'reason': 'outside_supported_instruction_grammar'})
        return result
    if re.search(r'\b(?:below|above|less than|more than|at least|at most)\b[^.;!?]*\bor\b', text, re.I):
        result['unverified'].append({'span': [0, len(text)], 'text': text, 'reason': 'disjunctive_numeric_scope'})
        return result
    all_counties = []
    for m in re.finditer(r'[^.!?;\n]+', text):
        if re.search(r'\bcounty|\bcounties', m[0], re.I) and not re.search(r'\bzoom|\bpan', m[0], re.I):
            all_counties += [v for _, _, v in _mentions(m[0], catalog.get('COUNTY', []))]
    all_counties = list(dict.fromkeys(all_counties))
    base, operands = {}, {}
    # Decimal points remain part of literals. Source routing is audited separately.
    chunks = list(re.finditer(r'(?:\d+\.\d+|[^.!?;\n])+[.!?]?', text))
    for chunk in chunks:
        clause = chunk[0].strip()
        if not clause: continue
        if re.match(r'^(?:label|use full numbers|mark an undefined|include every present group|set the map|zoom|do not replace|preserve these)', clause, re.I):
            continue
        clause = re.sub(r'^Using\s+FSAID\s+\w+\s*\(base year\s+\d{4}\),\s*', '', clause, flags=re.I)
        anchor = {'span': list(chunk.span()), 'text': text[chunk.start():chunk.end()]}
        ratio_match = re.search(r'\b(?:unitless\s+)?ratio\s+of\s+(.+?)\s+to\s+(.+?)[.!?]?$', clause, re.I)
        percent_match = re.search(r'\bwhat percentage\s+(?:of\s+)?(.+?)[?!]?$', clause, re.I)
        if ratio_match:
            parts = [ratio_match[1], ratio_match[2]]; parsed = []; issues = []
            for part in parts:
                population, gaps = _population(part, catalog, base, all_counties)
                issues += gaps
                op = 'count' if re.search(r'\bcount\b', part, re.I) else 'sum' if re.search(r'\bacres?\b|\bacreage\b', part, re.I) else None
                if not op: issues.append('unknown_ratio_measure')
                parsed.append((op, population))
            if not issues:
                operands = dict(zip(('numerator', 'denominator'), (p[1] for p in parsed)))
                expression = {'op': 'ratio', 'numerator': _leaf(*parsed[0]), 'denominator': _leaf(*parsed[1]), 'scale': 1, 'require_subset': False}
                result['obligations'].append({**anchor, 'expression': expression, 'fields': deepcopy(operands)})
            else: result['unverified'].append({**anchor, 'reason': issues})
            continue
        if percent_match:
            prefix = clause[:percent_match.start()]
            denominator, gaps = _population(prefix, catalog, base, all_counties)
            body = percent_match[1]
            separated = re.split(r'\b(?:has|is)\s+', body, maxsplit=1, flags=re.I)
            if len(separated) != 2:
                result['unverified'].append({**anchor, 'reason': 'unsupported_percentage_clause'}); continue
            op = 'count' if re.search(r'\bcount\b', separated[0], re.I) else 'sum' if re.search(r'acre', separated[0], re.I) else None
            numerator, more = _population(separated[1], catalog, denominator, all_counties)
            # A bare category after "is" is an explicit positive selection.
            exact = [(f, v) for f in ('CROP2023', 'Crop') for v in catalog.get(f, []) if separated[1].rstrip(' .?!').casefold() == str(v).casefold()]
            if exact:
                field, value = next((x for x in exact if x[0] == 'CROP2023'), exact[0])
                numerator[field] = [_filter(field, [value])]; more = [g for g in more if not g.startswith('unbound_category_literal:')]
            if gaps or more or op is None:
                result['unverified'].append({**anchor, 'reason': gaps + more + ([] if op else ['unknown_percentage_measure'])}); continue
            operands = {'numerator': numerator, 'denominator': denominator}
            expression = {'op': 'ratio', 'numerator': _leaf(op, numerator), 'denominator': _leaf(op, denominator), 'scale': 100, 'require_subset': True}
            result['obligations'].append({**anchor, 'expression': expression, 'fields': deepcopy(operands)})
            continue
        metrics = list(METRIC.finditer(clause))
        if not metrics:
            updated, gaps = _population(clause, catalog, base, all_counties, operands)
            if not gaps: base = updated
            else: result['unverified'].append({**anchor, 'reason': gaps})
            continue
        if not re.search(r'\b(?:give|report|return|show|what|how)\b|(?:^|,)\s*(?:(?:also|separately|finally)\s+)?count\b', clause, re.I):
            result['unverified'].append({**anchor, 'reason': 'descriptive_or_unsupported_metric_clause'})
            continue
        if len(metrics)>1:
            trailing_groups,_ = _groups(clause[metrics[-1].end():])
            # "count and area by county" has an unresolved shared modifier;
            # do not silently force the first statistic into a scalar.
            if trailing_groups and any(',' not in clause[m.end():metrics[i+1].start()] and not _groups(clause[m.end():metrics[i+1].start()])[0]
                                       for i,m in enumerate(metrics[:-1])):
                result['unverified'].append({**anchor, 'reason': 'shared_grouping_scope_not_established'})
                continue
        prefix = clause[:metrics[0].start()]
        if re.search(r'\b(?:by|for each)\s+(?:county|irrigation|crop|coarse)\b', prefix, re.I) or re.search(r'\bper\s+(?:county|class|code)\b', clause, re.I):
            result['unverified'].append({**anchor, 'reason': 'unsupported_grouping_position'})
            continue
        common, gaps = _population(prefix, catalog, base, all_counties, operands)
        # A header scope persists, but metric-local restrictions never leak to
        # the next request. Ratio referents are bound to the original clauses.
        if not gaps: base = deepcopy(common)
        # A shared trailing population ("area and count of the denominator")
        # applies to coordinated measures only when there is a single referent.
        shared_refs = [k for k in ('numerator', 'denominator') if re.search(r'\b' + k + r'\b', clause, re.I)]
        if len(shared_refs) == 1 and shared_refs[0] in operands:
            common = deepcopy(operands[shared_refs[0]])
        for i, metric in enumerate(metrics):
            end = metrics[i + 1].start() if i + 1 < len(metrics) else len(clause)
            tail = clause[metric.end():end]
            # Operand adjectives immediately before the next metric belong to
            # that metric, not the preceding result's scope.
            tail = re.sub(r'\band\s+(?:the\s+)?(?:numerator|denominator)\s*$', '', tail, flags=re.I)
            local_base = common
            leading = re.search(r'\b(numerator|denominator)\s*$', clause[:metric.start()], re.I)
            if leading and leading[1].lower() in operands:
                local_base = operands[leading[1].lower()]
            fields, local_gaps = _population(metric[0] + tail, catalog, local_base, all_counties, operands)
            groups, group_gaps = _groups(tail)
            issues = gaps + local_gaps + group_gaps
            if issues:
                result['unverified'].append({**anchor, 'reason': issues}); continue
            expression = _leaf(metric.lastgroup, fields, groups)
            result['obligations'].append({**anchor, 'expression': expression, 'fields': {'aggregate': fields}})
    # Standalone explicit policies apply to all indicated outputs, including
    # preceding requests. They may fill an unconstrained category facet, but may
    # not erase a contradictory population explicitly stated in another clause.
    from Agents import Crop_Intent_Contracts as intent
    policy = intent.extract(messages, catalog, literal_parents={'Crop': 'CROP2023'})
    result['categorical_policy'] = policy
    result['conflicts'] = []
    for obligation in result['obligations']:
        for target, fields in obligation['fields'].items():
            for constraint in policy.get('constraints', []):
                if constraint['target'] != target: continue
                field, value = constraint['field'], constraint['value']
                predicates = fields.get(field, [])
                if field in fields and predicates:
                    allowed = all(intent.allows(p, value) for p in predicates)
                    if allowed != (constraint['relation'] == 'include'):
                        result['conflicts'].append({'source': obligation['text'], 'policy': constraint})
                    continue
                if constraint['relation'] == 'include': fields.setdefault(field, [])
                else: fields[field] = [dict(col=field, op='ne', value=value)]
                obligation.setdefault('additional_sources', []).append(constraint)
            # Keep the independently parsed expression synchronized for audits.
            dict(q_leaves(obligation['expression']))[target]['filters'] = q.canonical_filters([f for ps in fields.values() for f in ps])
    return result


def _shape(expression):
    if expression.get('op') == 'ratio': return ('ratio',)
    return (expression.get('op'), expression.get('field'), tuple(sorted(expression.get('group_by', []))))


def _mean_candidate(expression):
    if expression.get('op') != 'ratio' or expression.get('scale') != 1: return False
    n, d = expression.get('numerator', {}), expression.get('denominator', {})
    return (n.get('op') == 'sum' and n.get('field') == 'ACRES2023' and d.get('op') == 'count'
            and not n.get('group_by') and not d.get('group_by')
            and q.canonical_filters(n.get('filters', [])) == q.canonical_filters(d.get('filters', [])))


def predicate_comparison(actual, expected, field, catalog):
    """Finite counterexample for conjunctions of supported field predicates.

    Categorical comparison covers the public vocabulary and missing values.
    Numeric bounds partition finite float values: test each endpoint and its
    adjacent representable values. Unsupported
    operators yield unknown, never an equivalence claim. This proves only the
    recognized predicate comparison, not the text extractor's correctness.
    """
    conditions = actual + expected
    allowed = {'eq', 'ne', 'in', 'not_in', 'gt', 'ge', 'lt', 'le'}
    if any(f['op'] not in allowed for f in conditions): return {'status': 'unknown'}
    if field in q.NUMERIC_FIELDS:
        literals = [v for f in conditions for v in (f['value'] if isinstance(f['value'], list) else [f['value']])]
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in literals): return {'status': 'unknown'}
        bounds = sorted(set(literals))
        values = bounds + [x for b in bounds for x in (math.nextafter(b,-math.inf),math.nextafter(b,math.inf)) if math.isfinite(x)] if bounds else [0]
        values.append(None)
        domain = 'finite_float_interval_partition_plus_missing'
    else:
        if field not in catalog: return {'status': 'unknown'}
        values = list(catalog[field])
        literals = [v for f in conditions for v in (f['value'] if isinstance(f['value'], list) else [f['value']])]
        if any(v not in values for v in literals): return {'status': 'unknown'}
        values.append(None)
        domain = 'public_category_domain_plus_missing'
    def accept(predicates, value):
        for f in predicates:
            op, bound = f['op'], f['value']
            if op == 'eq': good = value == bound
            elif op == 'ne': good = value != bound
            elif op == 'in': good = value in (bound if isinstance(bound, list) else [bound])
            elif op == 'not_in': good = value not in (bound if isinstance(bound, list) else [bound])
            elif value is None: good = False
            elif op == 'gt': good = value > bound
            elif op == 'ge': good = value >= bound
            elif op == 'lt': good = value < bound
            else: good = value <= bound
            if not good: return False
        return True
    for value in values:
        a, e = accept(actual, value), accept(expected, value)
        if a != e: return {'status': 'different', 'domain': domain, 'witness': {field: value}, 'actual_accepts': a, 'expected_accepts': e}
    return {'status': 'equivalent', 'domain': domain, 'tested_cells': len(values)}


def reconcile(outputs, obligations, catalog=None):
    """Unique shape alignment, facet repair, and atomic postcondition checking.

    Preserve every unconstrained field. Ambiguous output binding or unrecognized
    structure cannot authorize a repair. Duplicate/missing outputs are errors
    only when the source grammar has established their expected multiplicity.
    """
    result = deepcopy(outputs); used = set(); checks = []; errors = []; repairs = []
    catalog = catalog or {}
    if obligations.get('conflicts'):
        return result, {'version': VERSION, 'obligations': obligations, 'checks': [], 'repairs': [],
                        'errors': ['semantic_conflicting_source_constraints'], 'status': 'conflict',
                        'unbound_output_ids': [o['id'] for o in outputs if o.get('expression')], 'complete_nl_verification': False}
    if obligations.get('unverified'):
        return result, {'version': VERSION, 'obligations': obligations, 'checks': [], 'repairs': [], 'errors': [],
                        'unbound_output_ids': [o['id'] for o in outputs if o.get('expression')],
                        'status': 'unverified_grammar', 'complete_nl_verification': False}
    for obligation in obligations['obligations']:
        expected = obligation['expression']; shape = _shape(expected)
        candidates = [i for i, o in enumerate(result) if i not in used and isinstance(o.get('expression'), dict)
                      and (_shape(o['expression']) == shape or (shape == ('mean', 'ACRES2023', ()) and _mean_candidate(o['expression'])))]
        if not candidates and expected['op'] != 'ratio':
            # A single matching measure can safely receive an explicitly parsed
            # grouping. Multiple same-measure requests still require scope binding.
            candidates = [i for i, o in enumerate(result) if i not in used and isinstance(o.get('expression'), dict)
                          and _shape(o['expression'])[:2] == shape[:2]]
        if len(candidates) > 1:
            compatible = []
            for index in candidates:
                leaves = dict(q_leaves(result[index]['expression']))
                if all(target in leaves and all(predicate_comparison(
                        [f for f in leaves[target].get('filters', []) if f['col'] == field], predicates, field, catalog)['status'] == 'equivalent'
                        for field, predicates in fields.items()) for target, fields in obligation['fields'].items()):
                    compatible.append(index)
            if len(compatible) == 1: candidates = compatible
        if len(candidates) != 1:
            decomposed = [o for i,o in enumerate(result) if i not in used and isinstance(o.get('expression'),dict)
                          and o['expression'].get('op')==expected['op'] and o['expression'].get('field')==expected.get('field')
                          and not o['expression'].get('group_by') and expected.get('group_by')
                          and all(any(f['col']==g and f['op']=='eq' for f in o['expression'].get('filters',[])) for g in expected['group_by'])]
            if len(decomposed)>1:
                return deepcopy(outputs), {'version': VERSION, 'obligations': obligations, 'checks': [], 'repairs': [], 'errors': [],
                    'status': 'unverified_output_decomposition', 'unbound_output_ids': [o['id'] for o in outputs if o.get('expression')],
                    'complete_nl_verification': False}
            # A recognized request must not disappear simply because the plan
            # used another operator or grouping. Do not guess a binding.
            errors.append('semantic_output_alignment:' + str(len(checks)))
            checks.append({'status': 'unverified', 'reason': 'output_alignment_not_unique', 'source': obligation,
                           'candidate_ids': [result[i]['id'] for i in candidates]})
            continue
        index = candidates[0]; used.add(index); output = result[index]
        original = q.canonical_expression(output['expression']); candidate = deepcopy(original)
        if expected['op'] == 'mean' and _mean_candidate(original):
            candidate = q.canonical_expression({**deepcopy(original['numerator']), 'op': 'mean'})
        if expected['op'] != 'ratio' and set(candidate.get('group_by', [])) != set(expected['group_by']):
            candidate['group_by'] = deepcopy(expected['group_by'])
            candidate['limit'] = expected['limit']
            candidate = q.canonical_expression(candidate)
        if candidate.get('group_by') and obligations.get('require_complete_groups'):
            output['require_complete_groups'] = True
            candidate['limit'] = 100  # Public tool maximum; runtime must attest completeness.
        expected_leaves = dict(q_leaves(expected)); actual_leaves = dict(q_leaves(candidate))
        differences = []
        for target, fields in obligation['fields'].items():
            for field, predicates in fields.items():
                leaf = actual_leaves[target]
                actual = [f for f in leaf['filters'] if f['col'] == field]
                comparison = predicate_comparison(actual, predicates, field, catalog)
                # Canonical single-element IN and EQ are semantically identical.
                def normal(fs):
                    return q.canonical_filters([{**f, 'op': 'eq' if f['op'] == 'in' else 'ne', 'value': f['value'][0]}
                        if f['op'] in {'in', 'not_in'} and isinstance(f['value'], list) and len(f['value']) == 1 else f for f in fs])
                if normal(actual) != normal(predicates) and comparison['status'] != 'equivalent':
                    if comparison['status'] == 'unknown':
                        errors.append('semantic_predicate_unverified:' + output['id'] + ':' + field)
                        continue
                    differences.append({'target': target, 'field': field, 'before': actual, 'after': predicates, 'comparison': comparison})
                    leaf['filters'] = q.canonical_filters([f for f in leaf['filters'] if f['col'] != field] + predicates)
        if expected['op'] == 'ratio':
            for key in ('scale', 'require_subset'):
                if candidate.get(key) != expected[key]:
                    differences.append({'property': key, 'before': candidate.get(key), 'after': expected[key]})
                    candidate[key] = expected[key]
        if candidate != original:
            if any(predicate_comparison([f for f in actual_leaves[target]['filters'] if f['col'] == field], predicates, field, catalog)['status'] != 'equivalent'
                   for target, fields in obligation['fields'].items() for field, predicates in fields.items()):
                errors.append('semantic_repair_postcondition:' + output['id'])
                continue
            output['expression'] = candidate; output['expression_scope'] = 'complete'
            output.update(operation='share' if candidate['op'] == 'ratio' else candidate['op'],
                          field=(candidate['numerator'] if candidate['op'] == 'ratio' else candidate)['field'],
                          group_by=candidate.get('group_by', []),
                          required_fields=sorted({leaf['field'] for _,leaf in q_leaves(candidate)} | set(candidate.get('group_by', []))))
            repairs.append({'output_id': output['id'], 'source': obligation, 'before': original,
                            'after': deepcopy(candidate), 'differences': differences})
        checks.append({'output_id': output['id'], 'status': 'repaired' if candidate != original else 'compatible',
                       'source': obligation, 'checked_facets': ['measure', 'grouping', *obligation['fields']],
                       'complete_nl_verification': False})
    unbound = [o['id'] for i, o in enumerate(result) if o.get('expression') and i not in used]
    if obligations['obligations'] and not obligations.get('unverified') and unbound:
        errors.append('semantic_unbound_outputs:' + ','.join(unbound))
    # Never commit a partially repaired plan with unresolved alignment/type
    # conflicts. The caller blocks execution using these host-owned errors.
    if errors:
        result = deepcopy(outputs)
        for check in checks:
            if check['status'] == 'repaired': check['status'] = 'proposed_repair_blocked'
    return result, {'version': VERSION, 'obligations': obligations, 'checks': checks, 'repairs': repairs,
                    'errors': errors, 'unbound_output_ids': unbound,
                    'status': 'conflict' if errors else 'partial_checked' if checks else 'unverified_grammar',
                    'complete_nl_verification': False}


def q_leaves(expression):
    return [('numerator', expression['numerator']), ('denominator', expression['denominator'])] if expression.get('op') == 'ratio' else [('aggregate', expression)]


def source_predicate_errors(outputs, source):
    """Bind source predicates to the selected snapshot before executing reads."""
    errors = []
    values = {'FSAID_VERSION': source.get('fsaid_dataset'), 'FSAID_BASE_YEAR': source.get('fsaid_base_year')}
    from Agents import Crop_Intent_Contracts as intent
    for output in outputs:
        if not output.get('expression'): continue
        for target, leaf in q_leaves(output['expression']):
            for f in leaf.get('filters', []):
                if f.get('col') not in values: continue
                value = values[f['col']]
                try:
                    if f['op'] in {'gt','ge','lt','le'} and isinstance(value,(int,float)):
                        bound=f['value'];allowed={'gt':value>bound,'ge':value>=bound,'lt':value<bound,'le':value<=bound}[f['op']]
                    else: allowed = intent.allows(f,value)
                except (ValueError,TypeError,KeyError): allowed=False
                if value is None or not allowed: errors.append('semantic_source_predicate_conflict:' + output['id'] + ':' + target)
    return sorted(set(errors))


def source_errors(outputs, messages, source):
    """Legacy source-text recognizer; production uses source_predicate_errors."""
    errors = source_predicate_errors(outputs, source)
    text=next((m.get('content','') for m in reversed(messages) if m.get('role')=='user'), '')
    declared=re.findall(r'\bbase year\s+(\d{4})\b',text,re.I)
    if declared and any(int(year)!=source.get('fsaid_base_year') for year in declared):
        errors.append('semantic_source_request_conflict')
    return sorted(set(errors))
