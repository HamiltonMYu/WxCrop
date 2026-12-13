"""Source-grounded categorical constraints for a bounded instruction grammar.

The host reads explicit user clauses, independently of the planner. This is a
partial constraint extractor, not a general NL parser. Catalog literals and field
aliases are supplied by the public data dictionary; no task entities live here.

For each checked field and query operand, inclusion requires P(value)=True;
exclusion requires P(value)=False. This concerns that field's predicate only:
other explicit filters may legitimately leave no matching rows. Repair changes
only contradicted negative literals, or adds an explicitly requested exclusion.
Positive restrictions are never broadened by guessing user intent.
"""
from copy import deepcopy
import re

from Agents import Crop_Query_Contracts as queries

SCHEMA = 'crop-user-category-constraints/v2'
TARGETS = ('aggregate', 'numerator', 'denominator')
COMMAND = re.compile(r'^(?P<verb>do not exclude|don\'t exclude|do not include|don\'t include|'
                     r'include|including|exclude|excluding|包含|包括|排除|不包含|不包括|不要排除)\s*(?P<body>.+)$', re.I)
SCOPED = re.compile(r'^(?:in|from|for)\s+(?:the\s+)?(numerator|denominator)\s*,?\s*', re.I)
TAIL_SCOPE = re.compile(r'\s+(?:in|from|for)\s+(?:the\s+)?(?P<scope>'
                        r'both numerator and denominator|numerator and denominator|numerator|denominator)(?:\s+only)?$', re.I)
INCLUDE = {'include', 'including', 'do not exclude', "don't exclude", '包含', '包括', '不要排除'}
# Quantifiers have a declared scope, rather than becoming part of a category
# literal. "Both" is resolved against the complete query inventory below.
QUANTIFIED_SCOPE = re.compile(
    r'\s+(?:(?P<global>throughout|everywhere)|(?:in|for|across)\s+'
    r'(?:(?:all|every|each)\s+(?:(?:the|requested)\s+|\d+\s+|one\s+|two\s+|three\s+|four\s+)?'
    r'(?:results?|outputs?|statistics?|metrics?|queries|populations?)|'
    r'(?P<both>both)\s+(?P<kind>results|outputs|statistics|metrics|queries|populations)))$', re.I)


def _norm(value):
    return re.sub(r'\s+', ' ', str(value).strip()).casefold()


def _object(text, catalog, field_aliases, literal_parents):
    """Parse a complete literal, optionally accompanied by a public field name."""
    text = re.sub(r'^the\s+', '', text.strip(), flags=re.I)
    text = text.strip(' \t`\'"“”‘’')
    exact = [(field, value) for field, values in catalog.items() for value in values if _norm(value) == _norm(text)]
    # A dictionary may define unqualified names as parent categories when the
    # same label also names a subclass. Unrelated fields remain ambiguous.
    exact_fields = {field for field, _ in exact}
    exact = [(field, value) for field, value in exact if literal_parents.get(field) not in exact_fields]
    if len(exact) == 1: return exact[0]
    qualified = []
    for field, values in catalog.items():
        for alias in sorted({field, *field_aliases.get(field, [])}, key=len, reverse=True):
            for pattern in [r'^' + re.escape(alias) + r'\s*(?:=|:)\s*(.+)$',
                            r'^(.+?)\s+' + re.escape(alias) + r'$']:
                match = re.fullmatch(pattern, text, re.I)
                if match:
                    value_text = match[1].strip(' \t`\'"“”‘’')
                    qualified.extend((field, v) for v in values if _norm(v) == _norm(value_text))
    qualified = list(dict.fromkeys(qualified))
    return qualified[0] if len(qualified) == 1 else None


def _clause(text, catalog, aliases, literal_parents):
    source = text; text = text.strip().rstrip('.!。！').strip()
    # Questions, conditions, quotations, comparisons and output-local clauses
    # outside the declared grammar are not silently promoted to global policy.
    if text.endswith(('?', '？')): return None, 'interrogative'
    scope = 'all'
    prefix = SCOPED.match(text)
    if prefix: scope, text = prefix[1].lower(), text[prefix.end():]
    command = COMMAND.fullmatch(text)
    if not command: return None, 'not_a_standalone_constraint'
    body = command['body'].strip()
    tail = TAIL_SCOPE.search(body)
    if tail:
        tail_scope = tail['scope'].lower()
        tail_scope = 'operands' if ' and ' in tail_scope else tail_scope
        if scope != 'all' and scope != tail_scope: return None, 'conflicting_operand_scope'
        scope, body = tail_scope, body[:tail.start()]
    elif not _object(body, catalog, aliases, literal_parents):
        quantified = QUANTIFIED_SCOPE.search(body)
        if quantified:
            if scope != 'all': return None, 'conflicting_operand_scope'
            scope = ('both_populations' if quantified['kind'].lower() == 'populations' else 'both_outputs') if quantified['both'] else 'all'
            body = body[:quantified.start()]
    targets = list(TARGETS) if scope == 'all' else ['numerator', 'denominator'] if scope == 'operands' else [scope]
    # Try the full catalog literal before interpreting list conjunctions.
    single = _object(body, catalog, aliases, literal_parents)
    objects = [single] if single else [_object(x, catalog, aliases, literal_parents) for x in re.split(r'\s+and\s+|\s*,\s*|、|和|及', body, flags=re.I)]
    if not objects or any(obj is None for obj in objects): return None, 'unresolved_literal_or_unsupported_clause'
    relation = 'include' if command['verb'].lower() in INCLUDE else 'exclude'
    return [{'field': field, 'value': value, 'relation': relation, 'targets': targets} for field, value in objects], None


def extract(messages, catalog, field_aliases=None, literal_parents=None):
    """Host-owned partial contract with original message offsets and provenance.

    Only the latest user message supplies newly verified constraints. Earlier
    conversation remains available to the planner, but implicit inheritance is
    not independently verified here. Contradictions are left unresolved.
    Assistant messages, tool data and model proof fields are ignored.
    """
    aliases = field_aliases or {}; literal_parents = literal_parents or {}
    resolved = {}; unsupported = []; conflicts = {}
    sources = []
    user_messages = [(i, m) for i, m in enumerate(messages) if m.get('role') == 'user']
    for index, message in user_messages[-1:]:
        if not isinstance(message.get('content'), str): continue
        content = message['content']; sources.append({'message_index': index, 'text_sha256': queries.signature(content)})
        current = {}; current_conflicts = set(); fence = None; visible = []
        for line in content.splitlines(keepends=True):
            marker = re.match(r'^\s*(```|~~~)', line)
            protected = bool(fence or marker or line.lstrip().startswith('>'))
            if marker: fence = None if fence == marker[1] else marker[1] if fence is None else fence
            visible.append(re.sub(r'[^\n]', ' ', line) if protected else line)
        for match in re.finditer(r'[^.!?;\n。！？；]+[.!?。！？]?', ''.join(visible)):
            literal = content[match.start():match.end()]
            if not match[0].strip(): continue
            constraints, reason = _clause(literal, catalog, aliases, literal_parents)
            if constraints is None:
                if re.search(r'\b(?:includ\w*|exclud\w*)\b|包含|包括|排除', literal, re.I):
                    unsupported.append({'message_index': index, 'span': [match.start(), match.end()], 'text': literal, 'reason': reason})
                continue
            for constraint in constraints:
                for target in constraint['targets']:
                    key = (constraint['field'], constraint['value'], target)
                    entry = {k: v for k, v in constraint.items() if k != 'targets'}
                    entry.update(target=target, message_index=index, span=[match.start(), match.end()], text=literal)
                    if key in current and current[key]['relation'] != entry['relation']: current_conflicts.add(key)
                    current[key] = entry
        for key, entry in current.items():
            resolved.pop(key, None); conflicts.pop(key, None)
            if key in current_conflicts: conflicts[key] = entry
            else: resolved[key] = entry
    return {'schema': SCHEMA, 'sources': sources, 'constraints': list(resolved.values()),
            'conflicts': list(conflicts.values()), 'unsupported': unsupported, 'literal_parent_policy': literal_parents,
            'coverage': 'partial_latest_user_explicit_categorical_clauses_only',
            'guarantee': 'Field-predicate compatibility, not complete natural-language equivalence or nonempty results.'}


def _remove_negative_literal(filters, field, value):
    result = []
    for f in filters:
        if f['col'] == field and f['op'] == 'ne' and f.get('value') == value:
            continue
        if f['col'] == field and f['op'] == 'not_in':
            values = f['value'] if isinstance(f['value'], list) else [f['value']]
            remaining = [v for v in values if v != value]
            if not remaining: continue
            f = {**f, 'value': remaining}
        result.append(deepcopy(f))
    return queries.canonical_filters(result)


def resolve_scopes(contract, expressions, *, complete_inventory=True):
    """Bind anaphoric 'both' only when the executable inventory identifies it.

    Both outputs requires two complete query outputs. Both populations requires
    two distinct filtered populations, or a ratio's two operands plus aggregates
    over those same populations. Grouping/metric choice does not change a leaf's
    input population. We remove only the prohibited negative category literal
    while comparing populations, not arbitrary predicates or positive restrictions.
    Unknown cardinality is a blocker; it is never silently made global.
    """
    result = deepcopy(contract)
    expanded, unresolved, bindings = [], [], []
    for constraint in result.get('constraints', []):
        scope = constraint['target']
        if scope in TARGETS:
            expanded.append(constraint); continue
        populations = set()
        for expression in expressions:
            for _, leaf in _leaves(expression):
                filters = leaf.get('filters', [])
                if constraint['relation'] == 'include':
                    filters = _remove_negative_literal(filters, constraint['field'], constraint['value'])
                populations.add(queries.signature(queries.canonical_filters(filters)))
        bound = complete_inventory and (
            scope == 'both_outputs' and len(expressions) == 2
            or scope == 'both_populations' and (len(populations) == 2 or
                len(populations) == 1 and any(e.get('op') == 'ratio' for e in expressions)))
        if not bound:
            unresolved.append({'constraint': constraint, 'reason': 'scope_cardinality_not_established',
                               'query_outputs': len(expressions), 'input_populations': len(populations)})
            continue
        expanded += [{**constraint, 'target': target} for target in TARGETS]
        bindings.append({'constraint': constraint, 'query_outputs': len(expressions),
                         'input_populations': len(populations), 'targets': list(TARGETS)})
    resolved = {}
    for c in expanded:
        key = (c['field'], c['value'], c['target'])
        if key in resolved and resolved[key]['relation'] != c['relation']:
            result.setdefault('conflicts', []).append(c)
        resolved[key] = c
    result['constraints'] = list(resolved.values())
    result['unresolved_scopes'] = unresolved
    result['scope_bindings'] = bindings
    return result


def allows(condition, value):
    op, literal = condition['op'], condition.get('value')
    values = literal if isinstance(literal, list) else [literal]
    if op == 'eq': return value == literal
    if op == 'ne': return value != literal
    if op == 'in': return value in values
    if op == 'not_in': return value not in values
    if op == 'contains': return str(literal).casefold() in str(value).casefold()
    if op == 'isnull': return value is None
    if op == 'notnull': return value is not None
    raise ValueError('unsupported_categorical_predicate:' + str(op))


def _leaves(expression):
    return [('numerator', expression['numerator']), ('denominator', expression['denominator'])] if expression.get('op') == 'ratio' else [('aggregate', expression)]


def check(expression, contract):
    """Check constraints against actual expression predicates, not prose labels."""
    errors = [{'code': 'unresolved_user_constraint_scope', 'scope': item}
              for item in contract.get('unresolved_scopes', [])]
    errors += [{'code': 'unresolved_user_constraint_scope', 'constraint': c}
               for c in contract.get('constraints', []) if c['target'] not in TARGETS]
    targets = {target: leaf for target, leaf in _leaves(expression)}
    for conflict in contract.get('conflicts', []):
        if conflict['target'] in targets or conflict['target'] not in TARGETS:
            errors.append({'code': 'contradictory_user_constraints', 'constraint': conflict})
    for constraint in contract.get('constraints', []):
        target = constraint['target']
        if target not in targets: continue
        predicates = [f for f in targets[target].get('filters', []) if f['col'] == constraint['field']]
        try: permitted = all(allows(f, constraint['value']) for f in predicates)
        except ValueError:
            errors.append({'code': 'unsupported_predicate_for_user_constraint', 'constraint': constraint}); continue
        if permitted != (constraint['relation'] == 'include'):
            errors.append({'code': 'user_constraint_conflict', 'constraint': constraint, 'actual_predicates': deepcopy(predicates)})
    return errors


def reconcile(expression, contract):
    """Minimum negative-literal repairs, with an atomic postcondition check.

    Exclusion: P' = P AND field != value.
    Inclusion: remove only explicit != value / NOT IN members that reject value;
    retain other conjuncts. If those still reject value, return a conflict rather
    than inventing a broader scope. Unrelated fields and metrics are unchanged.
    """
    original = deepcopy(expression); candidate = deepcopy(expression)
    repairs = []
    for target, leaf in _leaves(candidate):
        for constraint in contract.get('constraints', []):
            if constraint['target'] != target: continue
            field, value = constraint['field'], constraint['value']
            before = deepcopy(leaf.get('filters', [])); after = []
            if constraint['relation'] == 'include':
                for f in before:
                    if f['col'] == field and f['op'] == 'ne' and f.get('value') == value: continue
                    if f['col'] == field and f['op'] == 'not_in' and value in (f['value'] if isinstance(f['value'], list) else [f['value']]):
                        remaining = [v for v in (f['value'] if isinstance(f['value'], list) else [f['value']]) if v != value]
                        if remaining: after.append({**f, 'value': remaining})
                    else: after.append(f)
            else:
                after = before
                predicates = [f for f in before if f['col'] == field]
                try: already_excluded = any(not allows(f, value) for f in predicates)
                except ValueError: already_excluded = False
                if not already_excluded: after = before + [{'col': field, 'op': 'ne', 'value': value}]
            leaf['filters'] = queries.canonical_filters(after)
            if queries.canonical_filters(before) != leaf['filters']:
                repairs.append({'target': target, 'constraint': constraint, 'before_filters': before, 'after_filters': deepcopy(leaf['filters'])})
    errors = check(candidate, contract)
    if errors: return {'expression': original, 'repairs': [], 'errors': errors, 'status': 'conflict'}
    applicable = any(c['target'] in {target for target, _ in _leaves(candidate)} for c in contract.get('constraints', []))
    return {'expression': candidate, 'repairs': repairs, 'errors': [],
            'status': 'reconciled' if repairs else 'compatible' if applicable else 'not_checked'}
