"""Chat adapters for the map's shared weather service and browser context.

Browser context is a UI observation, never a weather measurement. Scientific
values are read again through the server service (which reuses its RAM cache).
Receipts below are only accepted from host-recorded tool calls, not user text.
"""
from copy import deepcopy
from datetime import date, timedelta
import hashlib
import json
import math
from Agents import Answer_Wording as wording


# The nine active crop-map layers, grouped by hazard (hurricane: wind, precip, hindex; freeze: tmin, cloud, findex; drought: deficit, heat, dindex).
LAYERS = ['wind', 'precip', 'hindex', 'tmin', 'cloud', 'findex', 'deficit', 'heat', 'dindex']
SIGNED_LAYERS = {'tmin'}      # temperatures can legitimately be below zero; every other layer is non-negative
TOOLS = [
    {'type': 'function', 'function': {
        'name': 'get_map_context',
        'description': 'Read the browser view captured when this message was sent: date, visible weather layers and loading/error states, viewport, selected county/parcel, hovered county, and displayed values. UI values are client-reported; use get_weather for verified numerical weather answers. No remote downloads.',
        'parameters': {'type': 'object', 'properties': {}}}},
    {'type': 'function', 'function': {
        'name': 'get_weather_catalog',
        'description': 'Read available daily weather sources, date coverage, units and time windows without downloading weather. Pass layer to read one layer entry (source, coverage start and end, forecast window). Availability is subject to actual source publication/completeness.',
        'parameters': {'type': 'object', 'properties': {'layer': {'type': 'string', 'enum': LAYERS, 'description': 'Optional: return only this layer entry.'}}}}},
    {'type': 'function', 'function': {
        'name': 'get_weather',
        'description': 'Fetch a daily map layer for one ISO date and Florida county/counties, all counties, or a point. Layers by hazard. Hurricane: wind (daily maximum wind: HURDAT2 best-track parametric sustained wind on days a tropical cyclone put at least 10 m/s on Florida, otherwise HRRR gust, ERA5 gust before 2014-07-30; the collection field says which), precip (AORC seven-day rain), hindex (weather-only hurricane hazard H from wind and rain, tiers 1/2/4). Freeze: tmin (PRISM minimum temperature of the night that starts on the date, degC; the low is reached on the morning of the next day. A date the user names is that night: pass it unchanged. Pass the day before only when the user asks in so many words for the low on the morning of a date), cloud (mean cloud cover of the same night, 12 UTC of the date to 11 UTC of the next day, percent), findex (weather-only freeze hazard Fz in degC-equivalent, tiers 1.3/4.8/6.2). Drought: deficit (SPEI-120 water deficit, sigma), heat (30-day degree-days above 32 degC), dindex (weather-only drought-heat hazard Dz, season to date from April, tiers 1.34/1.77/2.78; the season runs April to September, and a date from October to March has no value because it is outside the season). Each reading returns the value, its units and the map display level (the colour class); the index layers are weather hazards, not crop loss; use storm_assessment for crop-loss percentages. Each layer has its own start date (see get_weather_catalog); the freeze index, SPEI deficit, heat and drought index start on 2004-01-01. The last days before today use fallback sources named in the warning field. For today and the next seven UTC days the layers use forecast inputs (NOAA NBM; NHC official forecast winds when an active Atlantic tropical cyclone puts at least 10 m/s on Florida). Always report the forecast flag, the source and any warning field. Never substitute daily and seven-day rain. Omitted date uses map date. Omitted layer uses the one visible layer, otherwise requires clarification. County defaults to selected county; point defaults to selected parcel. Point values are grid-cell proxies, not parcel damage. Unpublished or undefined data stay unavailable.',
        'parameters': {'type': 'object', 'properties': {
            'date': {'type': 'string', 'description': 'Explicit YYYY-MM-DD; overrides map date.'},
            'layer': {'type': 'string', 'enum': LAYERS},
            'scope': {'type': 'string', 'enum': ['county', 'statewide', 'point'], 'description': 'Default county. statewide returns county means, not a statewide mean.'},
            'counties': {'type': 'array', 'items': {'type': 'string'}, 'minItems': 1, 'maxItems': 67, 'description': 'Exact Florida county names. Explicit values override map selection.'},
            'lat': {'type': 'number', 'minimum': 24.2, 'maximum': 31.2},
            'lon': {'type': 'number', 'minimum': -87.8, 'maximum': -79.8},
            'threshold': {'type': 'number', 'description': 'Optional, county or statewide scope: also count the returned counties whose value of the layer lies on the stated side of this number. Use it for "how many counties were above or below a value".'},
            'comparison': {'type': 'string', 'enum': ['above', 'below', 'at_least', 'at_most'], 'description': 'Side of the threshold that is counted. Default above.'},
        }}}},
]
TOOL_NAMES = {t['function']['name'] for t in TOOLS}
INSTRUCTIONS = """## Current weather and map context
- get_weather is the current daily weather tool; get_map_context reads the message-time browser view; get_weather_catalog describes sources. These work without enabling a layer first.
- Resolve dates and places from the original conversation. Explicit user dates/locations override map defaults. For 'here' distinguish selected county, selected parcel point, and the viewport; do not label county or point values as viewport averages. If ambiguous, ask. The message-time map snapshot is not a continuously live screen.
- Read weather_layers for actual loaded date, loading/error state and displayed scope. Browser-reported numbers are UI observations, not scientific evidence. Call get_weather for quantitative weather answers even if the UI already shows values; it reuses the server cache. Select the returned observation ID to deliver its host-rendered result.
- A reading for several counties states the highest and the lowest county itself. For "which county was highest or lowest" request statewide scope, for a comparison request the counties compared in one call, and for "how many counties were above or below a value" pass threshold and comparison: the host states the result from the verified values, so do not rank or count in narrative.
- Wind is the HURDAT2 best-track parametric sustained-wind field (a model of the storm, daily maximum, 1-minute sustained, not a gust) on days a tropical cyclone put at least 10 m/s on Florida (2004 onward), and otherwise the daily maximum HRRR surface gust (ERA5 gust before 2014). Say which source the returned collection names; never call the storm-field value a gust or a measurement. Precipitation is the AORC seven-day rain total. For the next seven UTC days these layers use issued forecast inputs: identify the issue time and say it is forecast guidance, not an observed outcome. Never answer a daily-rain question using a seven-day total. Risk tiers and percentage losses come from storm_assessment, which also reports the hazard index the tier is based on (the largest daily value in the 30 days that end on the date); the index layers of get_weather give the value of one single day or night.
- The hurricane, freeze and drought index layers (hindex, findex, dindex) are weather-only hazards with the tier thresholds listed in the tool description; they are not crop loss, and levels are fixed display bins. tmin is a temperature in degC and can be negative; its date is the night, and the low falls on the morning of the next day: state that morning's date in the answer. tmin, cloud and findex of one date describe the same night. dindex is a half-year-to-date value: since 1 April from April to September, and since 1 October from October to March. Dates after the latest published observation are filled from forecast guidance and carry a forecast flag and warning: always state both. For crop-loss percentages call storm_assessment, not these layers.
- Display levels are fixed bins, not validated damage severity. A county grade cannot be assigned to a grid point. Missing is not zero. Unsupported dates must remain unavailable; never change the date silently.
"""


def _bounded(value, depth=0):
    """Bound browser data before putting it in the model's context."""
    if depth > 7:
        return None
    if isinstance(value, str):
        return value[:600]
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, (float, int)):
        return value if math.isfinite(value) else None
    if isinstance(value, list):
        return [_bounded(v, depth + 1) for v in value[:70]]
    if isinstance(value, dict):
        return {str(k)[:80]: _bounded(v, depth + 1) for k, v in list(value.items())[:40]}
    return None


def map_context(state):
    fields = ('context_version', 'captured_at', 'date', 'hazard_date', 'zoom', 'bbox', 'basemap',
              'hazard_layers', 'hazard_view_modes', 'weather_layers', 'selected_weather_county',
              'hovered_weather_county', 'selected', 'parcel_display', 'fallow_visible',
              'county_crop_layer', 'county_loss_layer', 'weather_status', 'displayed_text')
    result = {k: _bounded(state[k]) for k in fields if k in (state or {})}
    if isinstance((state or {}).get('displayed_text'), dict):
        result['displayed_text'] = {k: str(v)[:4000] for k, v in state['displayed_text'].items()
                                    if k in ('popup', 'legend') and v is not None}
    return result


def _digest(payload):
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def receipt(tool, args, payload):
    body = {'schema': 'crop-weather-observation/v1', 'tool': tool, 'arguments': deepcopy(args), 'payload': payload}
    return {'observation': {**body, 'id': _digest(body)}}


def verified(packet):
    """Validate host packet binding; never accepts receipts from map_state."""
    try:
        item = packet['result']['observation']
        body = {k: v for k, v in item.items() if k != 'id'}
        return (not packet.get('error') and packet['tool'] in TOOL_NAMES
                and item['tool'] == packet['tool'] and item['arguments'] == packet['args']
                and item['schema'] == 'crop-weather-observation/v1' and item['id'] == _digest(body))
    except (KeyError, TypeError, ValueError):
        return False


def _name(text):
    return ' '.join(str(text).casefold().split()).removesuffix(' county').strip()


def _metadata(metadata):
    result = deepcopy(metadata)
    times = result.pop('source_times', [])
    result['source_time_range'] = {'first': min(times) if times else None,
                                   'last': max(times) if times else None, 'samples': len(times)}
    return result


def _point(service, layer, day, lat, lon):
    import numpy as np
    from pyproj import Transformer
    from rasterio.transform import rowcol
    from shapely.geometry import Point, shape
    from Agents.Weather_Counties import county_domain
    if not (24.2 <= lat <= 31.2 and -87.8 <= lon <= -79.8):
        raise ValueError('point_outside_Florida_domain')
    counties = county_domain()[0]
    if not any(shape(f['geometry']).covers(Point(lon, lat)) for f in counties):
        raise ValueError('point_outside_Florida_counties')
    grid = service._county_grid(layer, date.fromisoformat(day), fetch=True)
    x, y = Transformer.from_crs('EPSG:4326', grid.crs, always_xy=True).transform(lon, lat)
    row, col = rowcol(grid.transform, x, y)
    complete = not grid.expected_source_samples or len(grid.source_times) == grid.expected_source_samples
    inside = 0 <= row < grid.values.shape[0] and 0 <= col < grid.values.shape[1]
    valid = inside and complete and np.isfinite(grid.values[row, col]) and (grid.values[row, col] >= 0 or layer in SIGNED_LAYERS)
    status = 'complete' if valid else 'incomplete_time' if not complete else 'no_data'
    values = {layer: {'value': float(grid.values[row, col]) if valid else None, 'units': grid.units, 'level': None}}
    meta = _metadata({'aggregation': grid.aggregation, 'source_times': list(grid.source_times),
                      'source_urls': list(grid.source_urls), 'collection': grid.collection,
                      'warning': grid.warning, 'temporal_complete': complete,
                      'data_kind': (grid.extra_metadata or {}).get('data_kind', 'historical'),
                      'forecast_issue_time': (grid.extra_metadata or {}).get('forecast_issue_time')})
    meta['interpretation'] = 'Value of the source grid cell containing the point; historical county levels apply to county scopes.'
    return {'rows': [{'location': {'lat': lat, 'lon': lon}, 'status': status, 'values': values}], 'metadata': meta}


def execute(tool, args, state=None, service=None):
    from Agents.On_Demand_Weather import get_weather_service, WeatherDataError
    state = state or {}
    try:
        if tool == 'get_map_context':
            return receipt(tool, args, {'kind': 'map_context', 'basis': 'client-reported UI at message send; not verified weather', 'view': map_context(state)})
        service = service or get_weather_service()
        if tool == 'get_weather_catalog':
            catalog = dict(service.catalog())
            if isinstance(catalog.get('layers'), list):
                catalog['layers'] = [x for x in catalog['layers'] if not isinstance(x, dict) or x.get('key') in LAYERS]
            if args.get('layer'):
                if args['layer'] not in LAYERS:
                    raise ValueError('unknown_layer')
                catalog['layers'] = [x for x in catalog['layers'] if isinstance(x, dict) and x.get('key') == args['layer']]
            return receipt(tool, args, {'kind': 'catalog', 'catalog': catalog})
        if tool != 'get_weather':
            raise ValueError('unknown_weather_tool')
        day = args.get('date') or state.get('hazard_date') or state.get('date')
        if not isinstance(day, str) or date.fromisoformat(day).isoformat() != day:
            raise ValueError('date_required_as_YYYY-MM-DD')
        layer = args.get('layer')
        if layer is None:
            visible = [x for x in state.get('hazard_layers', []) if x in LAYERS]
            if len(visible) != 1:
                raise ValueError('layer_required_when_no_unique_visible_layer')
            layer = visible[0]
        if layer not in LAYERS:
            raise ValueError('unknown_weather_layer')
        scope = args.get('scope', 'county')
        if scope not in ('county', 'point', 'statewide'):
            raise ValueError('unknown_weather_scope')
        if scope != 'point' and any(k in args for k in ('lat', 'lon')):
            raise ValueError('coordinates_require_point_scope')
        if scope != 'county' and args.get('counties'):
            raise ValueError('counties_require_county_scope')
        comparison = args.get('comparison', 'above')
        if 'comparison' in args and 'threshold' not in args:
            raise ValueError('comparison_requires_threshold')
        if 'threshold' in args:
            if scope == 'point':
                raise ValueError('threshold_requires_county_or_statewide_scope')
            if isinstance(args['threshold'], bool) or not isinstance(args['threshold'], (int, float)) or not math.isfinite(args['threshold']):
                raise ValueError('threshold_must_be_a_finite_number')
            if comparison not in _COMPARISONS:
                raise ValueError('unknown_comparison')
        if scope == 'point':
            if ('lat' in args) != ('lon' in args):
                raise ValueError('supply_both_lat_and_lon')
            selected = state.get('selected') or {}
            lat, lon = args.get('lat', selected.get('lat')), args.get('lon', selected.get('lon'))
            if lat is None or lon is None:
                raise ValueError('point_coordinates_required')
            result = _point(service, layer, day, float(lat), float(lon))
        else:
            requested = args.get('counties')
            if scope == 'county' and not requested:
                county = state.get('selected_weather_county') or (state.get('selected') or {}).get('county')
                if not county:
                    raise ValueError('county_required_no_selected_county')
                requested = [county]
            # Resolve before any download; no fuzzy matching or expensive invalid queries.
            from Agents.Weather_Counties import county_domain
            known = {_name(f['properties']['NAME']): f['properties']['NAME'] for f in county_domain()[0]}
            if requested and any(_name(c) not in known for c in requested):
                return {'error': 'unknown_county', 'requested': requested, 'available_counties': sorted(known.values())}
            requested = list(dict.fromkeys(_name(c) for c in (requested or [])))
            data = service.counties(layer, day)
            if data['date'] != day or data['layer'] != layer:
                raise ValueError('weather_response_date_or_layer_mismatch')
            rows = []
            for feature in data['features']:
                p = feature['properties']
                if scope == 'county' and _name(p['NAME']) not in requested:
                    continue
                def value(item, units):
                    return {'value': item.get('mean'), 'units': units, 'level': item.get('level'),
                            'classification_status': item.get('classification_status')}
                values = {layer: value(p, data['metadata']['units'])}
                values.update({k: {**value(v, v['units']), 'label': v.get('label')} for k, v in p.get('components', {}).items()})   # the parts behind a county index keep the layer's own name for them
                rows.append({'county': p['NAME'], 'status': p['status'], 'coverage_fraction': p['coverage_fraction'], 'values': values})
            if scope == 'county' and {_name(r['county']) for r in rows} != set(requested):
                raise ValueError('weather_response_missing_requested_county')
            result = {'rows': rows, 'metadata': _metadata(data['metadata'])}
            if 'threshold' in args:      # counted by the host from the same rows that are returned
                values = [r['values'][layer]['value'] for r in rows if r['values'][layer]['value'] is not None]
                result['count'] = {'comparison': comparison, 'threshold': float(args['threshold']),
                                   'matching': sum(1 for v in values if _COMPARISONS[comparison][1](v, args['threshold'])),
                                   'with_value': len(values), 'locations': len(rows)}
        result.update(kind='weather', date=day, layer=layer, scope=scope,
                      source=result.get('metadata', {}).get('collection') or service.providers[layer].catalog_entry()['source'])
        return receipt(tool, args, result)
    except (ValueError, TypeError, WeatherDataError) as exc:
        return {'error': 'weather_unavailable', 'message': str(exc), 'requested': args,
                'policy': 'No replacement date, source, or fabricated value was used.'}


_COMPARISONS = {'above': ('above', lambda v, t: v > t), 'below': ('below', lambda v, t: v < t),
                'at_least': ('at or above', lambda v, t: v >= t), 'at_most': ('at or below', lambda v, t: v <= t)}


def _named(payload, label, condition=''):
    """The layer label as it reads inside a sentence, with the date it belongs to and any condition on its value.
    A minimum temperature belongs to a night, so the night is named."""
    name, day = wording.mid(label), str(payload.get('date'))[:10]
    return name.replace(' of the night (', f' of the night of {day} (') + condition if ' of the night (' in name else f'{name}{condition} on {day}'


def summary_lines(payload, label, chinese=False, asked=None):
    """What a table of several counties says, as one sentence that answers the request, followed by the counties that have no value
    and are therefore not part of that sentence."""
    lines = _summary(payload, label, chinese, asked)
    return lines + _without_value(payload, chinese) if lines else lines


def _without_value(payload, chinese=False):
    """The counties in the table that have no value for the layer, named (up to ten) so that the reader knows what the sentence above leaves out."""
    layer = payload['layer']
    missing = [f"{row['county']} County" for row in payload.get('rows', [])
               if row.get('county') and not (isinstance(row['values'].get(layer), dict) and row['values'][layer]['value'] is not None)]
    if not missing:
        return []
    one = len(missing) == 1
    who = f'{len(missing)} counties' if len(missing) > 10 else ', '.join(missing[:-1]) + ' and ' + missing[-1] if not one else missing[0]
    if chinese:
        return [f"{'、'.join(missing) if len(missing) <= 10 else f'{len(missing)} 个县'}在该日期没有这一项的数值，未计入上面的结论。"]
    return [f"{who} {'has' if one else 'have'} no value for this date and {'is' if one else 'are'} not included above."]


def _summary(payload, label, chinese=False, asked=None):
    """The count against a requested threshold, the higher or lower of two counties, or the highest or lowest of several
    (both when the request names no side). Computed from the rows that are rendered; the layer value is the row's own layer entry."""
    layer, lines = payload['layer'], []
    values = [(row['values'][layer]['value'], row['county']) for row in payload.get('rows', [])
              if row.get('county') and isinstance(row['values'].get(layer), dict) and row['values'][layer]['value'] is not None]
    units = next((row['values'][layer]['units'] for row in payload.get('rows', []) if isinstance(row['values'].get(layer), dict)), '')
    name, num = _named(payload, label), lambda v: f'{wording.shown(v)} {units}'
    count = payload.get('count')
    if isinstance(count, dict):      # a count was asked for, so the count is the answer
        side = _COMPARISONS[count['comparison']][0]
        return [(f"{label} {side} {count['threshold']:g} {units} 的县数：**{count['matching']}**（共 {count['with_value']} 个有数值的县）。" if chinese else
                 f"**{count['matching']}** of the {count['with_value']} counties with a value have " + _named(payload, label, f" {side} {count['threshold']:g} {units}") + '.')]
    if len(values) < 2:
        return lines
    high, low = max(v for v, _ in values), min(v for v, _ in values)
    if high == low:
        return [f"{'各县数值相同' if chinese else 'All counties shown have the same value'}: {label}, {num(high)}."]
    def who(target):      # (subject, verb) of the counties at one end
        tied = [f'{county} County' for value, county in values if value == target]
        if len(tied) > 10:      # a long tie is given by its size; up to ten tied counties are named
            return f'{len(tied)} counties', 'share'
        return (', '.join(tied[:-1]) + ' and ' + tied[-1] if len(tied) > 1 else tied[0]), 'has' if len(tied) == 1 else 'share'
    asked = {'highest': 'high', 'lowest': 'low'}.get(asked)      # the side the model says the request asks for
    first, other = (low, high) if asked == 'low' else (high, low)
    subject, verb = who(first)
    if len(values) == 2:
        word = ('较低' if asked == 'low' else '较高') if chinese else ('lower' if asked == 'low' else 'higher')
        rest = who(other)[0]
        return [f"**{subject}** 的{label}{word}：{num(first)}，{rest} 为 {num(other)}。" if chinese else
                f"**{subject}** {verb} the {word} {name}: {num(first)}, against {num(other)} in {rest}."]
    if asked:
        word = ('最低' if asked == 'low' else '最高') if chinese else ('lowest' if asked == 'low' else 'highest')
        return [f"**{subject}** 的{label}{word}：{num(first)}（共 {len(values)} 个县）。" if chinese else
                f"**{subject}** {verb} the {word} {name} of the {len(values)} counties: {num(first)}."]
    rest, rest_verb = who(low)
    return [f"{label}最高：**{subject}**（{num(high)}）。最低：**{rest}**（{num(low)}）。" if chinese else
            f"**{subject}** {verb} the highest {name} ({num(high)}), and **{rest}** {rest_verb} the lowest ({num(low)})."]


def _labels(payload):
    forecast = payload['metadata'].get('data_kind') == 'forecast'
    storm_field = str(payload['metadata'].get('collection') or '').startswith('HURDAT2')
    try:   # the tmin date is the night; the low is reached on the morning of the next day
        night = f"minimum temperature of the night (low on the morning of {(date.fromisoformat(str(payload.get('date'))[:10]) + timedelta(days=1)).isoformat()})"
    except ValueError:
        night = 'minimum temperature of the night (low on the next morning)'
    labels = {'wind': 'Daily maximum sustained wind (HURDAT2 storm field)' if storm_field else 'Daily maximum wind gust', 'precip': 'AORC 7-day rain',
              'hindex': 'Hurricane hazard H (weather-only)', 'tmin': night[0].upper() + night[1:], 'cloud': 'Night cloud cover',
              'findex': 'Freeze hazard Fz (weather-only)', 'deficit': 'SPEI-120 water deficit', 'heat': '30-day heat, degree-days above 32 C',
              'dindex': 'Drought-heat hazard Dz (half-year to date, weather-only)'}
    if forecast:
        labels.update(wind='NBM forecast daily maximum gust',
                      precip='AORC + NBM forecast 7-day rain', tmin='NBM forecast ' + night, cloud='NBM forecast night cloud cover')
    return labels


def headline(observation, chinese=False, asked=None):
    """The conclusion of a weather reading in words, placed before everything else in the answer. It states what the request
    asks for first: the data source, the display level, the reading itself for one county or point, and for several counties
    the count or the county on the side asked for."""
    payload = observation.get('payload') or {}
    if payload.get('kind') == 'catalog':      # the whole catalogue: a question about forecasts is answered by its forecast window
        catalog = payload.get('catalog') or {}; layers = [x for x in catalog.get('layers', []) if isinstance(x, dict)]
        if len(layers) == 1:
            return catalog_headline(layers[0], asked)
        forecast = _catalog_forecast(catalog) if asked == 'forecast_range' else None
        return [f"地图图层的预报范围：**{forecast}**。" if chinese else f"The map layers show forecasts for **{forecast}**."] if forecast else []
    if payload.get('kind') != 'weather':
        return []
    layer, rows = payload['layer'], payload.get('rows', [])
    label = _labels(payload).get(layer, layer)
    lines = []
    if asked == 'data_source' and payload.get('source'):
        lines.append(f"数值来自 **{payload['source']}**。" if chinese else f"The value shown comes from **{payload['source']}**.")
    if len(rows) == 1 and isinstance(rows[0]['values'].get(layer), dict):
        row = rows[0]; v = row['values'][layer]; place = row.get('location')
        where = f"{row['county']} County" if row.get('county') else f"Point {place['lat']:.3f}, {place['lon']:.3f}" if isinstance(place, dict) and 'lat' in place and 'lon' in place else str(place)
        if v['value'] is None:
            lines.append(f"{where}, {payload['date']}: {label} is unavailable ({row['status']}).")
        else:
            number = f"{wording.shown(v['value'])} {v['units']}"
            level = f" (display level {v['level']})" if v.get('level') is not None else ''
            by_level = asked == 'display_level' and v.get('level') is not None      # the display level is what was asked: it comes first, the value after it
            if by_level:
                lines.append(f"{where}, {payload['date']}: {label} is at **display level {v['level']}** ({number}).")
            else:
                lines.append(f"{where}, {payload['date']}: {label} **{number}**{level}.")
    return lines + (summary_lines(payload, label, chinese, asked) if payload['scope'] != 'point' else [])


def catalog_layers(observation):
    """Layer entries of a catalog observation, keyed by layer key (empty for other observations)."""
    payload = observation.get('payload') or {}
    if payload.get('kind') != 'catalog':
        return {}
    return {x['key']: x for x in (payload.get('catalog') or {}).get('layers', []) if isinstance(x, dict) and isinstance(x.get('key'), str)}


def catalog_headline(entry, asked=None):
    """What a request asks about one catalogue layer, as the opening sentence: its resolution, source, forecast window or first date.
    Nothing when the request names none of these; the card itself opens with the coverage."""
    label, lines = entry.get('label', entry.get('key')), []
    spans = [x for x in entry.get('availability') or [] if isinstance(x, dict)]
    for fact in [wording.CATALOG_FACTS[asked]] if asked in wording.CATALOG_FACTS else []:
        if fact == 'resolution' and entry.get('native_resolution'):
            lines.append(f"{label}: native resolution **{entry['native_resolution']}**.")
        elif fact == 'source' and entry.get('source'):
            lines.append(f"{label}: the data source is **{entry['source']}**.")
        elif fact == 'forecast' and entry.get('forecast_availability'):
            lines.append(f"{label}: forecasts cover **{entry['forecast_availability']}**" + (f", from {entry['forecast_source']}." if entry.get('forecast_source') else '.'))
        elif fact == 'begin' and spans and spans[0].get('start'):
            lines.append(f"{label}: data begins **{spans[0]['start']}**.")
    return lines


def _catalog_forecast(catalog):
    """The forecast window of the whole catalogue in its own words, with the layers' own wording when they all agree."""
    window = (catalog.get('forecast_policy') or {}).get('window')
    per_layer = {x.get('forecast_availability') for x in catalog.get('layers', []) if isinstance(x, dict) and x.get('forecast_availability')}
    if len(per_layer) == 1:
        return f"{per_layer.pop()}" + (f" ({window})" if window else '')
    return window


def render_catalog(catalog, chinese=False):
    """The whole catalogue as a table of its layers, with the policies that hold for all of them."""
    layers = [x for x in catalog.get('layers', []) if isinstance(x, dict)]
    lines = [f"{'气象数据目录' if chinese else 'Weather catalogue'}: {(catalog.get('domain') or {}).get('name', '')}, {len(layers)} {'个图层' if chinese else 'layers'}."]
    forecast = _catalog_forecast(catalog)
    if forecast:
        also = '; '.join(f"{key.replace('_', ' ')}: {value}" for key, value in (catalog.get('forecast_policy') or {}).items() if key != 'window')
        lines.append(f"Forecast window: {forecast}." + (f" Forecast source, {also}." if also else ''))
    lines += ['', '| Layer | Key | Data begin | Data end | Native resolution | Source |', '|---|---|---|---|---|---|']
    cell = lambda value: str(value if value is not None else '').replace('|', '/')
    for x in layers:
        spans = [a for a in x.get('availability') or [] if isinstance(a, dict)]
        lines.append(f"| {cell(x.get('label', x.get('key')))} | `{cell(x.get('key'))}` | {cell(spans[0].get('start') if spans else '')} | {cell(spans[-1].get('end') if spans else '')} | "
                     f"{cell(x.get('native_resolution'))} | {cell(x.get('source'))} |")
    for key in ('request_policy', 'storage_policy'):
        if catalog.get(key):
            lines += ['', str(catalog[key])] if key == 'request_policy' else [str(catalog[key])]
    return '\n'.join(lines)


def render_catalog_layer(entry, chinese=False):
    """One catalog entry as a short card; the coverage start is the headline value."""
    spans = [x for x in entry.get('availability') or [] if isinstance(x, dict)]
    lines = [f"{entry.get('label', entry.get('key'))} (layer `{entry.get('key')}`)"]
    if spans:
        first = spans[0]
        lines.append((f"数据起始 **{first.get('start')}**，至 {spans[-1].get('end')}。" if chinese else
                      f"Data begins **{first.get('start')}**; ends {spans[-1].get('end')}.") +
                     ''.join(f" {x['note']}" for x in spans if x.get('note')))
        if len(spans) > 1:
            lines.append('Coverage spans: ' + '; '.join(f"{x.get('start')} to {x.get('end')}" + (f" ({x['collection']})" if x.get('collection') else '') for x in spans))
    for label, key in (('Source', 'source'), ('Variable', 'variable'), ('Native resolution', 'native_resolution'),
                       ('Daily value', 'display_aggregation'), ('Fallback', 'fallback'), ('Forecast source', 'forecast_source'),
                       ('Forecast window', 'forecast_availability'), ('Note', 'note')):
        if entry.get(key):
            lines.append(f"- {label}: {entry[key]}")
    return '\n'.join(lines)


def render(observation, chinese=False):
    payload = observation['payload']
    if payload['kind'] == 'map_context':
        view = payload['view']
        lines = [('发送消息时的地图界面（界面显示值，非独立验证的气象观测）：' if chinese else
                  'Map at message send (UI display, not independently verified weather):'), '']
        for label, key in [('Date', 'date'), ('Selected county', 'selected_weather_county'),
                           ('Zoom', 'zoom'), ('Viewport', 'bbox'), ('Selected parcel', 'selected'),
                           ('Weather status', 'weather_status')]:
            if view.get(key) is not None:
                lines.append(f"- {label}: {view[key]}")
        for key, layer in (view.get('weather_layers') or {}).items():
            if layer.get('enabled') or key in view.get('hazard_layers', []) or layer.get('status') == 'error':
                lines.append(f"- {key}: {layer.get('status')}; requested {layer.get('requested_date')}; "
                             f"displayed {layer.get('displayed_date')}; {layer.get('displayed_mode') or 'no rendered layer'}")
        for key, text in (view.get('displayed_text') or {}).items():
            if text:
                lines += ['', f'{key} (UI):', '```text', text.replace('```', '~~~'), '```']
        return '\n'.join(lines)
    if payload['kind'] == 'catalog':
        layers = [x for x in (payload.get('catalog') or {}).get('layers', []) if isinstance(x, dict)]
        if len(layers) == 1:
            return render_catalog_layer(layers[0], chinese=chinese)
        if layers:
            return render_catalog(payload['catalog'], chinese=chinese)
    if payload['kind'] != 'weather':
        label = ('地图状态（发送消息时的界面信息，非气象观测）' if chinese else 'Map context (message-time UI, not a weather observation)') if payload['kind'] == 'map_context' else ('气象数据目录' if chinese else 'Weather catalogue')
        return label + '\n```json\n' + json.dumps(payload.get('view', payload.get('catalog')), ensure_ascii=False, indent=2) + '\n```'
    forecast = payload['metadata'].get('data_kind') == 'forecast'
    labels = _labels(payload)
    text = [f"{payload['date']} · {payload['source']} · {payload['scope']}",
            payload['metadata'].get('county_aggregation', payload['metadata'].get('interpretation', '')),
            payload['metadata'].get('aggregation', ''), '',
            ('| 地点 / Location | 指标 / Metric | 数值 / Value | 单位 / Unit | 等级 / Level | 状态 / Status |' if chinese else '| Location | Metric | Value | Unit | Level | Status |'),
            '|---|---|---:|---|---|---|']
    for row in payload['rows']:
        loc_raw = row.get('location'); location = row.get('county') or (f"{loc_raw['lat']:.3f}, {loc_raw['lon']:.3f}" if isinstance(loc_raw, dict) and 'lat' in loc_raw and 'lon' in loc_raw else str(loc_raw))
        for key, v in row['values'].items():
            number = 'Unavailable' if v['value'] is None else wording.shown(v['value'])
            level = str(v['level']) if v.get('level') is not None else 'N/A'
            text.append(f"| {location} | {v.get('label') or labels.get(key, key)} | {number} | {v['units']} | {level} | {row['status']} |")
    meta = payload['metadata']
    times = meta.get('source_time_range', {})
    text += ['', f"Source samples: {times.get('first')} — {times.get('last')} ({times.get('samples')}); collection: {meta.get('collection')}."]
    if forecast:
        text.append(f"Forecast issued {meta.get('forecast_issue_time')}.")
    if meta.get('reference_period'):
        text.append(f"Historical reference: {meta['reference_period']}; {meta.get('bin_policy', '')}")
    if payload['scope'] != 'point':
        text.append('独立图层的分档是固定数值，取自全部佛罗里达陆地格点、全部日期合并后的历史分位数（Q50、Q75、Q90、Q95、Q99），所有县和日期相同；不是县内相对排位，也不是损失等级。' if chinese else 'Standalone layers use fixed display bins set from the historical quantiles (Q50, Q75, Q90, Q95, Q99) of all Florida land cells and days pooled, the same for every county and date; they are not county-relative ranks or damage classes.')
    for warning in [meta.get('warning'), *(meta.get('reference_caveats') or [])]:
        if warning:
            text.append(str(warning))
    return '\n'.join(text)
