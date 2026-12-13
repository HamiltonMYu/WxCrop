"""Build an answer from model-selected, host-verified observations only.

No question schema, question IDs, reference answers, or new queries enter this
module. The model selects results; code owns their numbers, units and rendering.
"""
import re
from copy import deepcopy
from Agents import Crop_Evidence_Adapters as adapters
from Agents import Crop_Query_Contracts as q
from Agents import Crop_Weather_Tools as weather
from Agents import Answer_Wording as wording
from Agents import Crop_Tool_Selections as tool_views


def catalog(host, ledger, source):
    projection = adapters.project(ledger, source)
    available = {}
    allowed = {'typed_result', 'full_scope_matched_rows', 'query_matched_parcels',
               'query_aggregate', 'query_aggregate_table'}
    for fact in projection['facts']:
        origins = projection['origins'][fact['fact_id']]
        if not any(o['rule'] in allowed for o in origins):
            continue
        available['fact_' + fact['fact_id']] = {'fact': fact, 'origins': origins}
    for packet in ledger:
        if weather.verified(packet):
            observation = packet['result']['observation']
            available['observation_' + observation['id']] = {'observation': observation, 'packet': packet}
            for key, entry in weather.catalog_layers(observation).items():      # one selectable card per catalog layer
                available[f"observation_{observation['id']}_layer_{key}"] = {'catalog_layer': entry, 'layer': key, 'packet': packet}
        # A failed source call can be selected as a bounded unavailability
        # explanation, but never as a numeric result. Preserve the exact date.
        result = packet.get('result', {})
        if (packet.get('tool') == 'get_weather' and isinstance(result, dict)
                and result.get('error') == 'weather_unavailable'
                and result.get('requested') == packet.get('args')
                and isinstance(result.get('message'), str)):
            available['unavailable_' + packet['id']] = {'unavailable_observation': result, 'packet': packet}
        for view in tool_views.project(packet, source):
            available[view['selection_id']] = {'tool_view': view}
        if packet['tool'] not in {'set_date', 'zoom_to_county'} or not packet.get('action_active', True):
            continue
        action = {'tool': packet['tool'], 'arguments': packet['args']}
        if host._action_matches(action, packet):
            available['action_' + packet['id']] = {'action': action, 'packet': packet}
    return available


SHOWN_LIMIT = 600


def shown_as(host, item, source, chinese=False):
    """The text the host prints for one selectable result, as materialize renders it."""
    if 'fact' in item:
        return q.render(item['fact'], chinese=chinese)
    if 'observation' in item:
        return weather.render(item['observation'], chinese=chinese)
    if 'catalog_layer' in item:
        return weather.render_catalog_layer(item['catalog_layer'], chinese=chinese)
    if 'tool_view' in item:
        return tool_views.render(item['tool_view'], source, chinese=chinese)
    if 'unavailable_observation' in item:
        error = item['unavailable_observation']
        return (f"No result for requested date {error['requested'].get('date')}: {error['message']}. "
                "No replacement date, source or numerical value was used.")
    return host.tool_contracts.render(item['packet']['result']['action_receipt'], chinese=chinese)


def inventory(available, host=None, source=None, chinese=False):
    """What the model selects from. With host and source, each entry also carries shown_as: the text the host prints for it
    (cut at SHOWN_LIMIT characters), so the model knows what the answer already says before it writes a sentence of its own."""
    output = _inventory(available)
    if host is not None and source is not None:
        for entry, item in zip(output, available.values()):
            try:
                text = shown_as(host, item, source, chinese)
            except Exception:      # the inventory must not fail on a result that cannot be rendered; selecting it is checked in materialize
                continue
            entry['shown_as'] = text if len(text) <= SHOWN_LIMIT else text[:SHOWN_LIMIT].rstrip() + ' …'
    return output


def _inventory(available):
    output = []
    for ident, item in available.items():
        if 'fact' in item:
            f = item['fact']
            output.append({'selection_id': ident, 'expression': f['expression'],
                           'unit': f['result']['unit'], 'rows': len(f['result']['rows']),
                           'total_groups': f['result'].get('total_groups'), 'origins': item['origins']})
        elif 'observation' in item:
            p = item['observation']['payload']
            output.append({'selection_id': ident, 'tool': item['packet']['tool'],
                           'kind': p['kind'], 'date': p.get('date'), 'layer': p.get('layer'),
                           'scope': p.get('scope'), 'locations': ([r.get('county', r.get('location')) for r in p.get('rows', [])] or ([p['data']['location']] if p.get('data', {}).get('location') else []))})
        elif 'tool_view' in item:
            output.append(tool_views.inventory(item['tool_view']))
        elif 'catalog_layer' in item:
            output.append({'selection_id': ident, 'tool': 'get_weather_catalog', 'kind': 'catalog_layer', 'layer': item['layer'],
                           'label': item['catalog_layer'].get('label')})
        elif 'unavailable_observation' in item:
            output.append({'selection_id': ident, 'tool': item['packet']['tool'],
                           'status': 'unavailable', 'requested': item['unavailable_observation']['requested'],
                           'reason': item['unavailable_observation']['message']})
        else:
            output.append({'selection_id': ident, 'action': item['action']})
    return output


def failure_reasons(ledger, limit=3, width=280):
    """Distinct, de-duplicated error messages that tools returned for this question, as 'tool: message'."""
    seen, out = set(), []
    for packet in ledger:
        error = packet.get('error')
        if not isinstance(error, str) or not error.strip():
            continue
        result = packet.get('result')      # a tool that returns an error code with a sentence: the sentence is the reason, the code is not
        if isinstance(result, dict) and result.get('error') == error and isinstance(result.get('message'), str) and result['message'].strip():
            error = result['message']
        parts = list(dict.fromkeys(x.strip() for x in error.split('; ') if x.strip()))      # providers repeat the same message once per day
        if parts and ': ' in parts[0]:                                                       # the first copy carries the prefix, later copies do not
            tail = parts[0].split(': ', 1)[1]
            parts = [parts[0]] + [x for x in parts[1:] if x != tail]
        message = '; '.join(parts)[:width].rstrip()
        key = (packet.get('tool'), message)
        if key not in seen:
            seen.add(key); out.append(f"{packet.get('tool')}: {message}")
        if len(out) == limit:
            break
    return out


_MONTH = r'(?:January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)'
_DATE_ECHO = re.compile(rf'\b\d{{4}}-\d{{2}}-\d{{2}}\b|\b{_MONTH}\.? \d{{1,2}}(?:st|nd|rd|th)?(?:,? \d{{4}})?\b|\b\d{{1,2}} {_MONTH} \d{{4}}\b|\b(?:19|20)\d{{2}}\b')


def narrative_allowed(narrative, request_text=''):
    """Free text is never promoted into a verified numerical result, so narrative with digits is dropped.
    Dates that the user typed themselves are not results: a verbatim copy of one is not counted as a digit."""
    text = narrative or ''
    echoes = {m.group(0) for m in _DATE_ECHO.finditer(request_text or '')}
    echoes |= {year for echo in echoes for year in re.findall(r'\b(?:19|20)\d{2}\b', echo)}      # the year inside a typed date is also the user's own
    for echo in sorted(echoes, key=len, reverse=True):
        text = text.replace(echo, ' ')
    return not any(c.isdigit() for c in text)


AREA_PREFACE = 'The request names no area, so the result is given for the current map view and for the whole state.'
AREA_PREFACE_ZH = '问题没有说明范围，下面分别给出当前地图视野和全州的结果。'
_AREA_WORDS = re.compile(r'\b(?:view|viewport|map|screen|here|state|statewide|florida|county|counties|area|region)\b|视野|视图|地图|屏幕|这里|全州|佛州|佛罗里达|县', re.I)


def both_areas(available, chosen, request_text=''):
    """True when the request names no area and the selection holds one crop for the current map view and for the whole state."""
    if _AREA_WORDS.search(request_text or ''):
        return False
    views = [available[i]['tool_view'] for i in chosen if 'tool_view' in available.get(i, {})]
    crops = lambda test: {v['crop_filter']['canonical'] for v in views if test(v)}
    return bool(crops(lambda v: v['metric'] == 'view_crop_acres') &
                crops(lambda v: v['metric'] == 'crop_acres' and str(v.get('scope', '')).startswith('Florida')))


def materialize(host, draft, ledger, source, chinese=False, request_text='', preface='', opening=()):
    available = catalog(host, ledger, source)
    chosen = draft['selection_ids']
    if len(chosen) != len(set(chosen)):
        raise ValueError('duplicate_answer_selection')
    outputs, rendered, facts = [], [], []
    for index, ident in enumerate(chosen):
        if ident not in available:
            raise ValueError('unknown_or_unverified_answer_selection')
        item = available[ident]
        if 'fact' in item:
            fact = item['fact']; expression = deepcopy(fact['expression'])
            ready = host._receipt_readiness(expression, ledger, source)
            if ready.get('status') != 'ready':
                raise ValueError('selected_evidence_' + str(ready.get('status')))
            if not q.verify_receipt(fact, expression, source):
                raise ValueError('selected_receipt_invalid')
            outputs.append({'id': 'answer_' + str(index), 'kind': 'query', 'expression': expression,
                            'expression_scope': 'complete', 'presentation_constraints': [],
                            'requires_evidence': True, 'action': None})
            rendered.append(shown_as(host, item, source, chinese)); facts.append(fact)
        elif 'observation' in item:
            if not weather.verified(item['packet']):
                raise ValueError('selected_weather_observation_invalid')
            outputs.append({'id': 'answer_' + str(index), 'kind': 'context',
                            'operation': 'field_lookup', 'preferred_tool': item['packet']['tool'],
                            'requires_evidence': True, 'expression': None, 'action': None})
            rendered.append(shown_as(host, item, source, chinese))
        elif 'catalog_layer' in item:
            if not weather.verified(item['packet']) or weather.catalog_layers(item['packet']['result']['observation']).get(item['layer']) != item['catalog_layer']:
                raise ValueError('selected_catalog_layer_invalid')
            outputs.append({'id': 'answer_' + str(index), 'kind': 'context',
                            'operation': 'field_lookup', 'preferred_tool': 'get_weather_catalog',
                            'requires_evidence': True, 'expression': None, 'action': None})
            rendered.append(shown_as(host, item, source, chinese))
        elif 'tool_view' in item:
            view = item['tool_view']
            if not any(v['selection_id'] == ident for v in tool_views.project(view['packet'], source)):
                raise ValueError('selected_tool_observation_invalid')
            outputs.append({'id': 'answer_' + str(index), 'kind': 'context',
                            'operation': 'field_lookup', 'preferred_tool': view['tool'],
                            'requires_evidence': True, 'expression': None, 'action': None})
            rendered.append(shown_as(host, item, source, chinese))
        elif 'unavailable_observation' in item:
            error = item['unavailable_observation']
            if error.get('requested') != item['packet'].get('args'):
                raise ValueError('selected_unavailability_scope_mismatch')
            outputs.append({'id': 'answer_' + str(index), 'kind': 'context',
                            'operation': 'field_lookup', 'preferred_tool': item['packet']['tool'],
                            'requires_evidence': True, 'expression': None, 'action': None})
            rendered.append(shown_as(host, item, source, chinese))
        else:
            outputs.append({'id': 'answer_' + str(index), 'kind': 'action', 'action': item['action'],
                            'requires_evidence': True, 'expression': None})
            rendered.append(shown_as(host, item, source, chinese))
    # Free text is never promoted into a verified numerical result. Numerical
    # questions need no prose copying: source, scope, values and units are rendered.
    narrative = draft['narrative'].strip()
    if narrative and narrative_allowed(narrative, request_text):
        outputs.append({'id': 'narrative', 'operation': 'explanation', 'expression': None,
                        'action': None, 'requires_evidence': False})
        rendered.append(narrative)
    missing = None      # what the model reports as requested and not obtainable
    if draft['unavailable']:
        text = 'Incomplete requested outputs:\n' + '\n'.join('- ' + x for x in draft['unavailable'])
        reasons = failure_reasons(ledger)
        if reasons:      # the model's own explanation may be dropped (free text with numbers is never promoted); the tools' reasons are host-recorded
            text += '\nReason reported by the tools:\n' + '\n'.join('- ' + x for x in reasons)
        rendered.append(text); missing = text
    # The answer opens with its conclusion, stated by the host from the verified results: a comparison of several assessments,
    # the row of a named crop group, the peak day of the loss window when it is asked for, a weather reading or the county or count it was asked for, and both results of a pair.
    # Each of these sentences puts first what the model says the request asks for (Answer_Wording.ASKED).
    views = [available[i]['tool_view'] for i in chosen if 'tool_view' in available[i]]
    asked = wording.asked_of(draft)      # what the request asks for first, named by the model that read it
    by_loss = set()      # places whose hazards are compared by a named crop group's loss: that sentence already states the group's row
    leaders = {}      # the hazard the host's comparison puts first, for each place whose hazards are compared
    first = tool_views.comparison(views, asked, request_text, by_loss, leaders) + tool_views.named_group_loss(views, request_text, asked, by_loss) + tool_views.peak_day(views, asked)
    for ident in chosen:
        if 'observation' in available[ident]:
            first += weather.headline(available[ident]['observation'], chinese, asked)
        elif 'catalog_layer' in available[ident]:
            first += weather.catalog_headline(available[ident]['catalog_layer'], asked)
    first += list(opening)
    # A request of a kind the host has no sentence for: the model's own opening sentence leads, provided every number and
    # county in it is found in the verified results rendered above. Otherwise it is dropped and the host lines open the answer.
    opening_source = 'host' if first else 'none'
    if asked == 'other' and str(draft.get('opening') or '').strip():
        own = wording.verified_opening(draft['opening'], '\n\n'.join(rendered), request_text) if rendered else None
        if own and not tool_views.opening_agrees(own, leaders):      # it names another hazard first than the host's own comparison of the hazards does
            own = None
        first, opening_source = ([own] + first, 'model') if own else (first, 'model_dropped')
    if both_areas(available, chosen, request_text):
        first += tool_views.area_pair(views)
    if preface and rendered:      # a host sentence about how the results are laid out; it carries no result
        rendered.insert(0, preface)
    if first and rendered:
        rendered.insert(0, '\n'.join(dict.fromkeys(first)))
    elif missing and chosen and not any('unavailable_observation' in available[i] for i in chosen):
        # No sentence states a conclusion of the selected results, and the model reports that what was asked cannot be given:
        # that statement is the conclusion, so it opens the answer and the selected results follow it as context.
        # (A selected "no result for the requested date" already opens the answer with that statement.)
        rendered.remove(missing); rendered.insert(0, missing); opening_source = 'unavailable'
    closing = tool_views.crop_question(views, request_text, chinese)      # a request that can mean the hazards in general or one crop: the default answer, then the question
    if closing and rendered:
        rendered.append(closing)
    spec = {'filters': [], 'requested_outputs': outputs, 'query_contract_errors': [],
            'ambiguities': [], 'planning_status': 'ready', 'enforce': True, 'opening_source': opening_source, 'asked': asked, 'closing': closing if closing and rendered else None}
    return spec, '\n\n'.join(rendered), facts
