"""Bounded, source-checked answer views over host-recorded public tool results.

The model chooses a view ID, never supplies the result number. Each view has a
fixed renderer and a local consistency check. This module contains no task text,
benchmark values or special entities.
"""
from __future__ import annotations

import math
import re
from datetime import date as _date, timedelta as _timedelta
from Agents import Answer_Wording as wording
from Agents import Crop_Query_Contracts as query


def _number(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def _close(actual, expected):
    return abs(actual - expected) <= max(1e-7, 1e-9 * max(abs(actual), abs(expected)))


def _base_ok(packet, source):
    result = packet.get('result')
    if not isinstance(result, dict) or packet.get('error') or not packet.get('invariant_validation', {}).get('valid', True):
        return False
    if query.source_identity(packet.get('source', {})) != query.source_identity(source):
        return False
    version = result.get('fsaid') if packet.get('tool') == 'rank_crops' else result.get('data_version', {})
    if packet.get('tool') not in {'get_crop_stage', 'storm_assessment', 'usda_citrus', 'get_calendar'} and query.source_identity(version or {}) != query.source_identity(source):
        return False
    return True


# Tools whose results the host cannot verify and render as a selection. The receipt path does not offer them:
# parcel_expression and rank_crops return the same rankings as verified results.
UNSELECTABLE = frozenset({'top_crops', 'rank_parcels'})


def _view(packet, metric, **fields):
    return {'selection_id': f"tool_{packet['id']}_{metric}", 'tool': packet['tool'],
            'metric': metric, 'packet': packet, **fields}


def project(packet, source):
    """Only finite, coherent, explicitly scoped metrics become selections."""
    if not _base_ok(packet, source):
        return []
    result, tool, args = packet['result'], packet['tool'], packet.get('args', {})
    if tool == 'crop_stats' and args.get('crop'):
        selected = result.get('crop_filter')
        acres, count = result.get('crop_acres'), result.get('crop_parcels')
        if (isinstance(selected, dict) and selected.get('level') in {'class', 'subclass'}
                and isinstance(selected.get('canonical'), str) and _number(acres)
                and type(count) is int and count >= 0
                and ((count == 0 and acres == 0) or count > 0)
                and result.get('crop_match_status') == ('zero_matches' if count == 0 else 'matched')):
            return [_view(packet, 'crop_acres', scope=result.get('scope'), crop_filter=selected,
                          value=acres, matched_parcels=count, unit='acres')]
    if tool == 'crop_share':
        selected = result.get('crop') or result.get('subclass')
        acres, cropland, all_ag = (result.get(key) for key in ('crop_acres', 'cropland_acres', 'all_agland_acres'))
        if not (isinstance(selected, str) and all(_number(v) for v in (acres, cropland, all_ag))
                and acres <= cropland + 1e-7 and cropland <= all_ag + 1e-7):
            return []
        views = []
        for metric, denominator, label in (
                ('pct_of_cropland', cropland, 'cropland excluding Fallow'),
                ('pct_of_all_agland', all_ag, 'all agricultural land including Fallow')):
            value = result.get(metric)
            if denominator:
                if not _number(value) or not _close(value, 100 * acres / denominator):
                    return []
            elif value is not None:
                return []
            views.append(_view(packet, metric, scope=result.get('scope'), crop_filter={
                'level': result.get('granularity'), 'canonical': selected}, value=value,
                numerator_acres=acres, denominator_acres=denominator,
                denominator_label=label, unit='percent'))
        return views
    if tool == 'current_view_stats' and args.get('crop'):
        selected = result.get('crop_filter')
        acres, count = result.get('crop_acres'), result.get('crop_parcels')
        if (isinstance(selected, dict) and selected.get('level') in {'class', 'subclass'}
                and _number(acres) and type(count) is int and count >= 0
                and (count > 0 or acres == 0) and len(result.get('bbox', [])) == 4):
            return [_view(packet, 'view_crop_acres', scope=result.get('scope'), bbox=result['bbox'],
                          crop_filter=selected, value=acres, unit='acres')]
    if tool == 'compare_view_to_county':
        selected = result.get('crop_filter')
        county, view, pct = (result.get(key) for key in ('county_acres', 'view_acres', 'view_pct_of_county'))
        if not (isinstance(selected, dict) and selected.get('level') in {'class', 'subclass'}
                and isinstance(result.get('county'), str) and len(result.get('bbox', [])) == 4
                and _number(county) and _number(view) and view <= county + 1e-7):
            return []
        if county:
            if not _number(pct) or not _close(pct, 100 * view / county) or result.get('ratio_status') != 'defined':
                return []
        elif pct is not None or result.get('ratio_status') != 'undefined_zero_denominator':
            return []
        return [_view(packet, 'view_over_county', scope=result.get('scope'), county=result['county'],
                      bbox=result['bbox'], crop_filter=selected, county_acres=county,
                      view_acres=view, value=pct, unit='percent')]
    if tool == 'place_stats' and not args.get('crop'):
        return _place_total_views(packet)
    if tool == 'place_stats' and args.get('crop'):
        selected, acres, count = result.get('crop_filter'), result.get('crop_acres'), result.get('crop_parcels')
        if (isinstance(selected, dict) and selected.get('level') in {'class', 'subclass'}
                and isinstance(selected.get('canonical'), str) and _number(acres)
                and type(count) is int and count >= 0 and (count > 0 or acres == 0)
                and isinstance(result.get('place'), str) and len(result.get('bbox', [])) == 4):
            fields = dict(scope=result.get('scope'), place=result['place'], bbox=result['bbox'], crop_filter=selected)
            return [_view(packet, 'place_crop_acres', value=acres, unit='acres', **fields),
                    _view(packet, 'place_crop_parcels', value=count, unit='polygons', **fields)]
    if tool == 'rank_crops':
        return _ranking_views(packet)
    if tool == 'usda_citrus':
        return _nass_views(packet)
    if tool == 'get_calendar':
        return _calendar_views(packet)
    if tool == 'storm_assessment':
        return _storm_views(packet)
    if tool == 'crop_taxonomy':
        return _class_list_views(packet) if not args.get('coarse_class') else _class_views(packet)
    if tool == 'get_crop_stage':
        if (isinstance(result.get('date'), str) and isinstance(result.get('crop_class'), str)
                and isinstance(result.get('representative_stage'), str)
                and result.get('stage_basis') == 'representative_map_calendar'
                and result.get('actual_field_stage_observed') is False
                and isinstance(result.get('source_refs'), list)):
            text = lambda key: result[key] if isinstance(result.get(key), str) and result[key].strip() else None
            none = result.get('no_stage')
            none = none if (isinstance(none, dict) and type(none.get('month')) is int and 1 <= none['month'] <= 12
                            and isinstance(none.get('harvest_months'), list) and (not none['harvest_months'] or _months(none['harvest_months']))
                            and (none.get('next_planting_start') is None or isinstance(none.get('next_planting_start'), str))) else None
            # The line names the crop whose calendar was read (its calendar label), not the class the request was filed under.
            return [_view(packet, 'representative_stage', date=result['date'],
                          crop_filter={'canonical': result['crop_class'], 'level': 'calendar'},
                          crop_label=text('calendar_label') or text('specific_crop') or result['crop_class'],
                          region=result.get('region') if result.get('region') in _REGIONS else None,
                          fruit=result.get('lifecycle') == 'perennial' and result.get('calendar_key') != 'Forage',
                          calendar_source=text('calendar_source'), no_stage=none,
                          value=result['representative_stage'], unit='stage')]
    return []


def _place_total_views(packet):
    """The crop totals of a Census place envelope when no crop is named: cropland without fallow, all agricultural land with it."""
    result = packet['result']
    cropland, all_ag, idle, count = (result.get(key) for key in ('cropland_acres_excluding_fallow', 'all_agland_acres', 'idle_fallow_acres', 'matched_parcels'))
    if not (all(_number(v) and v >= 0 for v in (cropland, all_ag, idle)) and type(count) is int and count >= 0
            and cropland <= all_ag + 0.15 and abs(cropland + idle - all_ag) <= 0.15
            and isinstance(result.get('place'), str) and len(result.get('bbox', [])) == 4 and not result.get('crop_filter')):
        return []
    return [_view(packet, 'place_cropland_acres', scope=result.get('scope'), place=result['place'], bbox=result['bbox'],
                  value=cropland, all_agland_acres=all_ag, idle_acres=idle, matched_parcels=count, unit='acres')]


def _class_list_views(packet):
    """Every coarse class with its subclasses, as the taxonomy tool returns them when no class or crop is named."""
    result = packet['result']
    classes = result.get('classes')
    if not (isinstance(classes, list) and classes and result.get('n_classes') == len(classes)):
        return []
    names = [row.get('class') if isinstance(row, dict) else None for row in classes]
    if not all(isinstance(name, str) and name for name in names) or len(set(names)) != len(names):
        return []
    for row in classes:
        subclasses = row.get('subclasses')
        if not (isinstance(subclasses, list) and subclasses and all(isinstance(name, str) and name for name in subclasses)
                and len(set(subclasses)) == len(subclasses) and row.get('n_subclasses') == len(subclasses)):
            return []
    return [_view(packet, 'crop_class_list', scope='all crop classes', value=names, unit='classes')]


def _class_views(packet):
    """The coarse class of one specific crop in the selected release, with the releases that file it under a different class."""
    result = packet['result']
    crop, single, split, other = result.get('subclass'), result.get('coarse_class'), result.get('ambiguous_parents'), result.get('other_releases')
    classes = [single] if isinstance(single, str) and single and split == [] else split
    names = lambda value: isinstance(value, list) and value and all(isinstance(name, str) and name for name in value)
    if not (isinstance(crop, str) and crop and names(classes) and (single is not None or len(classes) > 1) and isinstance(other, list)):
        return []
    for release in other:      # another release counts only when its classes differ from those of the selected one
        if not (isinstance(release, dict) and type(release.get('base_year')) is int and names(release.get('coarse_classes'))
                and set(release['coarse_classes']) != set(classes)):
            return []
    return [_view(packet, 'crop_class', scope=crop, value=classes, unit='class',
                  other_releases=[{'base_year': r['base_year'], 'coarse_classes': r['coarse_classes']} for r in other])]


def _listed(names, bold=False):
    names = [f'**{name}**' if bold else name for name in names]
    return names[0] if len(names) == 1 else ', '.join(names[:-1]) + ' and ' + names[-1]


def _render_class(view, source):
    """The class first; a second sentence when other releases of the inventory file the crop elsewhere, grouped by class."""
    crop, classes = view['scope'], view['value']
    line = (f"**{crop}** is in the {_listed(classes, bold=True)} crop class." if len(classes) == 1 else
            f"**{crop}** parcels are split between the {_listed(classes, bold=True)} crop classes.")
    groups = {}
    for release in sorted(view['other_releases'], key=lambda r: r['base_year']):
        groups.setdefault(tuple(release['coarse_classes']), []).append(str(release['base_year']))
    for listed, years in groups.items():
        line += (f" The {_listed(years)} release{'s' if len(years) > 1 else ''} of the inventory "
                 f"list{'' if len(years) > 1 else 's'} it under {_listed(listed)}.")
    return line + f"\nSource: {source['fsaid_dataset']} (base year {source['fsaid_base_year']})."


def _render_class_list(view, source):
    """One line per coarse class, the largest first as the tool orders them, each with all of its subclasses."""
    lines = [f"**{row['class']}**: {', '.join(row['subclasses'])}" for row in view['packet']['result']['classes']]
    return ('The crop classes and their subclasses:\n\n' + '\n'.join(lines) +
            f"\nSource: {source['fsaid_dataset']} (base year {source['fsaid_base_year']}).")


_MONTHS = ('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August',
           'September', 'October', 'November', 'December')
_REGIONS = {'N': 'northern', 'C': 'central', 'S': 'southern'}


def _ranking_views(packet):
    """Each ranking of the deterministic ranking engine, only when its rows are internally consistent."""
    result = packet['result']; views = []
    if not isinstance(result.get('rankings'), list) or not isinstance(result.get('scope'), str):
        return []
    for ranking in result['rankings']:
        rows, metric, direction = ranking.get('rows'), ranking.get('metric'), ranking.get('direction')
        definition = ranking.get('metric_definition') or {}
        if not (isinstance(rows, list) and rows and isinstance(metric, str) and direction in {'asc', 'desc'}
                and isinstance(definition.get('unit'), str) and type(ranking.get('requested_n')) is int):
            continue
        values, ranks, ok = [], [], True
        for row in rows:
            value, rank = row.get(metric), row.get('rank')
            ok = ok and isinstance(row.get('crop'), str) and _number(value) and type(rank) is int
            values.append(value); ranks.append(rank)
        if not ok:
            continue
        expected = []      # competition ranks on the sorted values
        for index, value in enumerate(values):
            expected.append(expected[index - 1] if index and _close(value, values[index - 1]) else index + 1)
        ordered = all((a >= b) if direction == 'desc' else (a <= b) for a, b in zip(values, values[1:]))
        within = len(rows) <= ranking['requested_n'] or (ranking.get('include_ties') and expected[-1] <= ranking['requested_n'])
        if ranks != expected or not ordered or not within:
            continue
        views.append(_view(packet, f"ranking_{ranking.get('id')}", scope=result['scope'], granularity=result.get('granularity'),
                           fallow_included=result.get('fallow_included'), ranked_metric=metric, metric_label=str(definition.get('description', metric)).rstrip('.'),
                           unit=definition['unit'], direction=direction, requested_n=ranking['requested_n'],
                           include_ties=bool(ranking.get('include_ties')), filters=ranking.get('filters') or [],
                           rows=[{'rank': r['rank'], 'crop': r['crop'], 'value': r[metric]} for r in rows],
                           crop_filter={'level': result.get('granularity'), 'canonical': 'ranking'}, value=None))
    return views


def _render_ranking(view, source):
    def num(value):
        return wording.grouped(value)
    grain = 'coarse crop class' if view['granularity'] == 'coarse_class' else 'specific crop'
    lines = [f"{view['metric_label']} by {grain}, {'highest' if view['direction'] == 'desc' else 'lowest'} first:", '',
             f"| Rank | {grain} | {view['unit']} |", '|---|---|---|']
    lines += [f"| {r['rank']} | {r['crop']} | {num(r['value'])} |" for r in view['rows']]
    scope = f"Scope: {view['scope']}; Fallow {'included' if view['fallow_included'] else 'excluded'}"
    if view['filters']:
        scope += '; filters ' + ', '.join(str(f) for f in view['filters'])
    lines += ['', scope + f"; top {view['requested_n']}" + (' with ties' if view['include_ties'] else '') + '.']
    return '\n'.join(lines) + f"\nSource: {source['fsaid_dataset']} (base year {source['fsaid_base_year']}). Mapped acreage is a FSAID snapshot, not a direct observation of harvest or parcel condition on the map date."


def _nass_views(packet):
    result = packet['result']
    if not (isinstance(result.get('source'), str) and isinstance(result.get('url'), str)):
        return []
    county, years = result.get('county'), result.get('total_ac_by_year')
    if isinstance(county, str) and isinstance(years, dict) and years:
        views = []
        for year, acres in sorted(years.items()):
            if str(year).isdigit() and type(acres) is int and acres >= 0:
                views.append(_view(packet, f'nass_county_acres_{year}', scope=county, year=int(year), value=acres, unit='acres'))
        a23, a25 = years.get('2023'), years.get('2025')
        ac, pct = result.get('decline_2023_to_2025_ac'), result.get('decline_2023_to_2025_pct')
        if (type(a23) is int and type(a25) is int and a23 > 0 and type(ac) is int and ac == a23 - a25
                and isinstance(pct, (int, float)) and abs(pct - round(100 * (a23 - a25) / a23, 1)) < 1e-9):
            views.append(_view(packet, 'nass_county_decline_2023_2025', scope=county, value=pct, acres_change=ac,
                               acres_2023=a23, acres_2025=a25, unit='percent'))
        return views
    total = result.get('statewide_total_ac_2025')
    if not county and type(total) is int and total >= 0:
        return [_view(packet, 'nass_statewide_acres_2025', scope='Florida', year=2025, value=total, unit='acres')]
    return []


def _months(value):
    return isinstance(value, list) and value and all(type(m) is int and 1 <= m <= 12 for m in value)


def _calendar_views(packet):
    result = packet['result']
    if len(result) != 1:
        return []
    key, entry = next(iter(result.items()))
    if not (isinstance(key, str) and isinstance(entry, dict) and isinstance(entry.get('label'), str)):
        return []
    views, label = [], entry['label']
    fields = dict(scope=label, calendar_key=key, source=entry.get('source'))
    if isinstance(entry.get('type'), str):
        views.append(_view(packet, 'calendar_type', value=entry['type'], unit='lifecycle', **fields))
    if _months(entry.get('harvest_months')):
        views.append(_view(packet, 'calendar_harvest_months', value=sorted(set(entry['harvest_months'])), unit='months', **fields))
    for region, block in (entry.get('by_region') or {}).items():
        for index, planting in enumerate((block or {}).get('plantings') or []):
            start, days = planting.get('start'), planting.get('maturity_days')
            if region in _REGIONS and isinstance(start, str) and len(start) == 5 and type(days) is int and days > 0:
                views.append(_view(packet, f'calendar_planting_{region}_{index + 1}', region=region, index=index + 1,
                                   value=start, maturity_days=days, unit='planting', **fields))
    return views


def _month_day(text):
    month, day = text.split('-')
    return f'{_MONTHS[int(month) - 1]} {int(day)}'


def _render_static(view):
    metric, scope, value = view['metric'], view['scope'], view['value']
    if metric.startswith('nass_'):
        source = view['packet']['result']
        tail = f"\nSource: {source['source']} ({source['url']})"
        if metric == 'nass_county_decline_2023_2025':
            return (f"{scope} County commercial citrus acreage changed from {view['acres_2023']:,} acres (2023) to "
                    f"{view['acres_2025']:,} acres (2025): a decline of **{view['acres_change']:,} acres** (**{value}%**)." + tail)
        place = 'Florida' if metric == 'nass_statewide_acres_2025' else f'{scope} County'
        return f"{place} commercial citrus acreage in {view['year']}: **{value:,} acres**." + tail
    tail = f"\nSource: {view['source']} (crop calendar)" if metric.startswith('calendar_') else ''
    if metric == 'calendar_type':
        return f"The crop calendar treats {scope} as **{value}**." + tail
    if metric == 'calendar_harvest_months':
        return f"Harvest months for {scope} in the crop calendar: **{', '.join(_MONTHS[m - 1] for m in value)}**." + tail
    if metric.startswith('calendar_planting_'):
        return (f"{scope}, {_REGIONS[view['region']]} Florida, planting {view['index']}: starts **{_month_day(value)}**, "
                f"**{view['maturity_days']} days** to maturity." + tail)
    if metric == 'place_cropland_acres':
        return (f"{view['scope']}, all crops: **{wording.grouped(float(value))} mapped acres** of cropland excluding fallow, "
                f"**{wording.grouped(float(view['all_agland_acres']))} mapped acres** of all agricultural land including "
                f"{wording.grouped(float(view['idle_acres']))} fallow acres, in {wording.grouped(view['matched_parcels'])} polygons intersecting the place's bounding box. "
                'Each polygon contributes its full mapped area, not the clipped portion.')
    crop = view['crop_filter']['canonical']
    base = f"{view['scope']}, {crop}: "
    if metric == 'place_crop_acres':
        base += f"**{wording.grouped(float(value))} mapped acres** in polygons intersecting the place's bounding box."
    else:
        base += f"**{value:,} polygons** intersect the place's bounding box."
    return base + " Each polygon contributes its full mapped area, not the clipped portion."


_HAZARDS = {  # hazard_type -> (index label, key of the value the loss follows, key of the value on the date, unit text)
    'hurricane': ('H', 'H_window_max', 'H_day', ''),
    'freeze': ('Fz', 'F_window_max', 'F_day', ' °C'),
    'drought': ('Dz', 'Dz_season_to_date', 'Dz_half_year_to_date', ''),      # from October to March the index of the date is that of its own half-year, and the loss follows the April to September season
}
_TIER_ORDER = ('baseline', 'elevated', 'likely', 'severe')


def _tier_of(value, thresholds):
    level = 'baseline'
    for name in _TIER_ORDER[1:]:
        if value >= thresholds[name]:
            level = name
    return level


def _storm_views(packet):
    result, args = packet['result'], packet.get('args', {})
    kind = result.get('hazard_type') or 'hurricane'
    if kind not in _HAZARDS or not isinstance(result.get('county'), str) or not isinstance(result.get('date'), str):
        return []
    label, key, day_key, unit = _HAZARDS[kind]
    hazard, tier = result.get('hazard'), result.get('tier')
    if not isinstance(hazard, dict) or not isinstance(tier, dict) or not _number(hazard.get(key)):
        return []
    thresholds = tier.get('thresholds')
    if (not isinstance(thresholds, dict) or not all(_number(thresholds.get(n)) for n in _TIER_ORDER[1:])
            or tier.get('level') not in _TIER_ORDER or not isinstance(tier.get('basis'), str)
            or _tier_of(hazard[key], thresholds) != tier['level']):
        return []     # the stated tier must follow from the stated index value and thresholds
    # The hurricane and freeze indices are daily: the index and its tier are those of the date. The largest value of the window is
    # what the expected loss follows, so it is kept beside them as the peak. Drought is one season-to-date value for both from April to
    # September. From October to March the index is that of the date's own half-year and the loss is that of the April to September
    # season (final to December, not started before April): the value of that season is kept as the peak in the same way.
    loss_season = result.get('loss_season') if kind == 'drought' and isinstance(result.get('loss_season'), dict) else None
    if loss_season is not None and not (type(loss_season.get('year')) is int and loss_season.get('status') in ('final', 'not started')
                                        and loss_season.get('tier') == tier['level'] and _number(loss_season.get('Dz')) and loss_season['Dz'] == hazard[key]):
        return []
    daily = bool(day_key and _number(hazard.get(day_key)) and (hazard.get('window_days') or loss_season is not None))
    season_field = {'loss_season': loss_season} if loss_season is not None else {}
    if daily:
        value = hazard[day_key]; level = _tier_of(value, thresholds); stated = result.get('tier_on_date') if isinstance(result.get('tier_on_date'), dict) else {}
        if stated.get('level') not in (None, level):
            return []
        basis = stated['basis'] if stated.get('level') == level and isinstance(stated.get('basis'), str) else tier['basis'] if level == tier['level'] else None
        inputs = {'wind_ms': hazard.get('wind_ms_day'), 'rain_z': hazard.get('rain_z_day'), 'tmin_c': hazard.get('tmin_coldest_cell_C_day'),
                  'peak_value': hazard[key], 'peak_tier': tier['level']}
    else:
        value, level, basis = hazard[key], tier['level'], tier['basis']
        inputs = {'wind_ms': hazard.get('wind_ms_peak_day', hazard.get('wind_ms_day')), 'rain_z': hazard.get('rain_z_peak_day', hazard.get('rain_z_day')), 'tmin_c': hazard.get('tmin_coldest_cell_C')}
    # What the rendered text of this selection states, so that a request for one of these values is seen as covered by it.
    finite = lambda x: type(x) in (int, float) and math.isfinite(x)      # a temperature or a standardised rain can be negative
    states = f"risk tier and {label} of the date" + (', the coldest farmland cell temperature of that night (tmin_c, °C)' if kind == 'freeze' and finite(inputs.get('tmin_c')) else '') \
        + (', the county wind and standardised rain of the date' if finite(inputs.get('wind_ms')) and finite(inputs.get('rain_z')) else '')
    groups = []
    for g in result.get('crop_groups') or []:
        s, p = g.get('expected_loss_fraction_insurance_scale'), g.get('claim_probability')
        if isinstance(g.get('group'), str) and _number(s) and _number(p) and s <= 1 + 1e-9 and p <= 1 + 1e-9:
            groups.append({'group': g['group'], 'expected': s, 'probability': p, 'not_modelled': 'not modelled' in str(g.get('confidence') or '').lower()})      # the tool's own coverage flag travels with the row
    views = [_view(packet, 'hazard_tier', hazard_type=kind, label=label, unit=unit, county=result['county'], date=result['date'],
                   value=value, window_days=hazard.get('window_days'), peak_day=hazard.get('peak_day'), tier=level, basis=basis, thresholds=thresholds,
                   path=result.get('path'), text_states=states, has_loss_table=bool(groups) and tier['level'] != 'baseline', **season_field, **inputs)]
    if groups and tier['level'] != 'baseline':
        views.append(_view(packet, 'loss_by_group', hazard_type=kind, county=result['county'], date=result['date'],
                           tier=tier['level'], window_days=hazard.get('window_days'), peak_day=hazard.get('peak_day'), label=label, unit=unit, peak_value=hazard[key], **season_field,
                           groups=sorted(groups, key=lambda x: (x['not_modelled'], -x['expected']))))
    return views


_GROUP_LABELS = {'grain_oilseed': 'grain and oilseed'}


_pct, _shown = wording.pct, wording.shown      # one rule for every number of an answer: at most three decimals, percentages with one


def _morning_after(day):
    """The freeze date is the night; its low is reached on the morning of the next day."""
    try:
        return (_date.fromisoformat(str(day)[:10]) + _timedelta(days=1)).isoformat()
    except ValueError:
        return None


def _window_phrase(view):
    n = view.get('window_days')
    return f"in the {n} days to the date" if view.get('hazard_type') in ('hurricane', 'freeze') else f"within ±{n} days"


def _window_note(view):
    """Which day the tier of a loss table belongs to, stated whenever a window or peak day is known."""
    window, peak = view.get('window_days'), view.get('peak_day')
    if window == 0:
        return ', that date only'
    if window and isinstance(peak, str):
        return f', highest {_window_phrase(view)}, on {peak}'
    return ''


def _season_final(view):
    """A dry-heat view of an October to December date: the loss is the final value of the April to September season of that year."""
    season = view.get('loss_season')
    return view.get('hazard_type') == 'drought' and isinstance(season, dict) and season.get('status') == 'final'


def _loss_basis(view):
    """The hazard a loss table rests on. Hurricane and freeze: the strongest day of the window, with its index and tier."""
    kind = view['hazard_type']
    if kind in ('hurricane', 'freeze') and view.get('window_days') and isinstance(view.get('peak_day'), str) and _number(view.get('peak_value')):
        return f"{kind} hazard, peak {'night' if kind == 'freeze' else 'day'} {view['peak_day']}, {view['label']} = {_shown(view['peak_value'])}{view['unit']}, tier **{view['tier']}**"
    if _season_final(view):
        return f"{kind} hazard of that season, {view['label']} = {_shown(view['peak_value'])}{view['unit']}, tier **{view['tier']}**"
    return f"{kind} hazard, tier **{view['tier']}**{_window_note(view)}"


def _loss_period(view):
    """The period an expected loss covers: the days of the window that end on the date, or the season to the date for drought (the whole season once it has ended)."""
    if view.get('hazard_type') in ('hurricane', 'freeze') and view.get('window_days'):
        return f"{view['window_days']} days to {view['date']}"
    if _season_final(view):
        return f"April to September season of {view['loss_season']['year']}, final"
    return f"season to {view['date']}" if view.get('hazard_type') == 'drought' else view['date']


def _render_storm(view):
    kind, county, date = view['hazard_type'], view['county'], view['date']
    if view['metric'] == 'loss_by_group':
        rows = '\n'.join(f"| {_GROUP_LABELS.get(g['group'], g['group'].replace('_', ' '))} | " + ("not modelled | not modelled |" if g.get('not_modelled') else f"**{_pct(g['expected'])}** | {_pct(g['probability'])} |") for g in view['groups'])
        uncovered = f" The {kind} model does not cover the crop groups marked not modelled, so no loss figure is given for them." if any(g.get('not_modelled') for g in view['groups']) else ""
        return (f"{county} County, {_loss_period(view)}: expected loss as a share of each crop group's expected season value "
                f"({_loss_basis(view)}; insured units).\n\n"
                "| Crop group | Expected loss | Probability of an insured loss |\n|---|---:|---:|\n" + rows +
                "\n\nThe expected loss is the loss fraction fitted to county-month insured-loss records, 2004 to 2024, "
                "and the probability is the chance that any payout follows; both are county-scale values for insured units." + uncovered)
    th, unit, label, value = view['thresholds'], view['unit'], view['label'], view['value']
    daily = _number(view.get('peak_value'))     # the value and the tier are those of the date; the window belongs to the loss table alone
    morning = _morning_after(date if daily else view.get('peak_day')) if kind == 'freeze' else None   # a freeze date is the night, and its low falls on the next morning
    when = f"night of {date} (low on the morning of {morning})" if kind == 'freeze' and daily and morning else date
    head = f"{county} County, {when}: {kind} hazard index **{label} = {_shown(value)}{unit}**"
    if daily:
        pass
    elif view.get('window_days'):
        head += f" (largest {_window_phrase(view)}" + ("" if view.get('hazard_type') in ('hurricane', 'freeze') else " of the date")
        if isinstance(view.get('peak_day'), str):
            head += f", reached on {view['peak_day']}"
        head += ")"
    elif view.get('window_days') == 0:
        head += " (that date only)"
    text = (head + f", tier **{view['tier']}**" + (f": {view['basis']}" if view.get('basis') else "") + ".\n"
            f"Tier boundaries on {label}: elevated ≥ {th['elevated']:g}, likely ≥ {th['likely']:g}, severe ≥ {th['severe']:g}.")
    if kind == 'hurricane':
        extra = []
        if _number(view.get('wind_ms')):
            extra.append(f"county wind {view['wind_ms']:.1f} m/s")
        if isinstance(view.get('rain_z'), (int, float)) and math.isfinite(view['rain_z']):
            extra.append(f"standardised rain z = {view['rain_z']:.2f}")
        text += (f"\nInputs on the {'date' if daily else 'peak day'}: " + ", ".join(extra) + ". " if extra else "\n") + \
                "The index covers wind and rain, and the wind is a model field."
    elif kind == 'freeze' and isinstance(view.get('tmin_c'), (int, float)) and math.isfinite(view['tmin_c']):
        text += f"\nColdest farmland cell that night: {view['tmin_c']:.1f} °C" + (f", reached on the morning of {morning}." if morning else ".")

    season = view.get('loss_season') if kind == 'drought' and isinstance(view.get('loss_season'), dict) else None
    if season and season['status'] == 'not started':      # January to March: the loss is that of the new crop year, whose season has not begun
        text += f"\nThe April to September season of {season['year']} has not started, so the expected dry-heat loss of the crop year is **0.0%** so far."
    elif season and season['tier'] == 'baseline':      # October to December: the loss is the final value of the season that ended on 30 September, and no loss table follows
        text += f"\nThe expected loss is that of the April to September season of {season['year']}, which ended at the **baseline** tier, so insured crop losses stay at their background level."
    elif season:      # the season ended above the baseline: its loss table states the season, its index and its tier, as the table of a storm states the peak day
        pass
    elif view.get('peak_tier', view['tier']) == 'baseline':      # no day of the window rises above the baseline, so no loss table follows
        text += '\nInsured crop losses stay at their background level at this tier, so the answer ends here.'
    if view.get('path'):
        text += f"\nComputed on the {str(view['path']).replace('_', ' ')} path; treat it as lower accuracy."
    return text


def _group_words(group):
    return _GROUP_WORDS.get(group, re.escape(group.replace('_', ' ')) + 's?')


def _named_groups(groups, text):
    """The rows of a loss table whose crop group the request names, by the group's own name or by a crop that belongs to it."""
    return [g for g in groups if re.search(r'\b(?:' + _group_words(g['group']) + (('|' + _GROUP_CROPS[g['group']]) if g['group'] in _GROUP_CROPS else '') + r')\b', text or '', re.I)]


def _group_label(named):
    """The label of a crop group in a sentence; when the request names the group through one of its crops, the sentence says so, because the figure is the group's."""
    name, crop = named
    return _GROUP_LABELS.get(name, name.replace('_', ' ')) + (f" (the crop group that holds {crop})" if crop else '')


def request_group(text):
    """The one crop group of the loss models that the request names: (group, crop) with crop the word of a member crop when the request
    names the group through one of its crops (tomatoes for vegetable), else None. None when it names no group or more than one.
    A crop that belongs to no group (strawberries, watermelon) names none: the loss models hold no records for it."""
    found = {}
    for group in _CROP_GROUPS:
        if re.search(r'\b(?:' + _group_words(group) + r')\b', text or '', re.I):
            found.setdefault(group, None)
        member = re.search(r'\b(?:' + _GROUP_CROPS[group] + r')\b', text or '', re.I) if group in _GROUP_CROPS else None
        if member and found.get(group) is None:
            found[group] = None if group in found else member.group(0).lower()
    return next(iter(found.items())) if len(found) == 1 else None


def _hazards_by_loss(county, date, tiers, losses, text):
    """Several hazards for one county and date when the request names one crop group, by its name or by one of its crops (user rule
    2026-12-10): the hazards are compared by the expected loss of that group, which covers the 30 days to the date (the season to the
    date for drought). A hazard whose loss period stays at the baseline tier has no loss table: its loss is at the background level.
    None when the request names no single crop group, or a hazard above the baseline has a loss table that was not selected; the tier comparison then stands."""
    named = request_group(text)
    if not named:
        return None
    name, label = named[0], _group_label(named)
    tables = {v['hazard_type']: v for v in losses if v['county'] == county and v['date'] == date and v['hazard_type'] in tiers}
    figures, background, no_figure, absent, unstarted = {}, [], [], False, None
    for kind, tier in tiers.items():
        season = tier.get('loss_season') if kind == 'drought' and isinstance(tier.get('loss_season'), dict) else None
        if season and season['status'] == 'not started':      # January to March: the dry-heat loss of the new crop year is zero, whatever the tier of the date
            unstarted = season['year']
            continue
        calm = tier.get('peak_tier', tier['tier']) == 'baseline'
        row = next((g for g in tables[kind]['groups'] if g['group'] == name), None) if kind in tables else None
        if row is not None and not row.get('not_modelled'):
            figures[kind] = row['expected']
        elif row is not None:      # the tool marks the group as not covered by this hazard's model
            no_figure.append(kind)
        elif kind in tables or (not calm and tier.get('has_loss_table') is False):
            absent = True      # every model lists a group for a county only when the county has insured or recorded value of it: no row, no such value
        elif calm:      # no day of the loss period rises above the baseline, so there is no loss table
            background.append(kind)
        else:
            return None      # a loss table exists for this hazard and was not selected: nothing is said about it here
    if absent:
        return None if figures else f"{county} County, {label}: the records behind the loss models hold no value for this crop group in the county, so no expected loss is given for it."
    ordered = sorted(figures, key=lambda kind: -figures[kind])
    shown = lambda kind: f"{_pct(figures[kind])} for {kind} ({_loss_period(tables[kind])})"
    not_begun = f" The April to September dry-heat season of {unstarted} has not started, so the expected dry-heat loss is 0.0% so far." if unstarted is not None else ''
    if not figures and not no_figure and not background and unstarted is not None:      # only the dry-heat season that has not started is left
        return f"{county} County, {label}:" + not_begun
    if not figures and not no_figure:      # every compared hazard stays at the baseline over its loss period: the answer is still about the loss of the named group
        several = len(background) > 1
        return (f"{county} County, {label}: {_listed(background)} {'stay' if several else 'stays'} at the baseline tier over {'their loss periods' if several else 'its loss period'}, "
                f"so {'none of them has an' if several else 'it has no'} expected loss above the background level." + not_begun)
    if not figures:
        line = f"{county} County, {label}: the loss models give no expected loss figure above the background level."
    elif len(ordered) > 1 and figures[ordered[0]] == figures[ordered[1]]:
        line = f"{county} County, {label}: the expected loss is equal at the top, " + ', '.join(shown(kind) for kind in ordered) + '.'
    else:
        top = ordered[0]
        head = 'has the only expected loss above the background level' if len(ordered) == 1 else f"has the {'higher' if len(ordered) == 2 else 'highest'} expected loss"
        line = (f"{county} County, {label}: **{top}** {head}, **{_pct(figures[top])}** of expected season value ({_loss_period(tables[top])})"
                + (', against ' + ' and '.join(shown(kind) for kind in ordered[1:]) if len(ordered) > 1 else '') + '.')
    if background:
        line += (f" {_listed(background).capitalize()} {'stays' if len(background) == 1 else 'stay'} at the baseline tier, "
                 f"so {'its' if len(background) == 1 else 'their'} insured losses stay at the background level.")
    for kind in no_figure:
        line += f" The {kind} model does not cover this crop group."
    return line + not_begun


def comparison(views, asked=None, request_text='', by_loss_places=None, leaders=None):
    """What several selected hazard assessments say together, one sentence per comparable set: one hazard and date in several
    counties, or several hazards for one county and date. Each sentence opens with the county or hazard that answers the
    request. Stated from the verified views only.

    Which hazard poses the higher crop risk (user rule 2026-12-10): when the request names no crop group the hazards are compared by
    their risk tier on the date, and when it names one, by its name or by a crop that belongs to it, they are compared by that group's expected loss. The places compared by loss are
    added to by_loss_places (a set) when one is given, so that the row of the named group is not stated a second time. leaders (a dict)
    receives, for every place whose hazards are compared, the one hazard the sentence puts first, or None when it puts none first."""
    tiers = [v for v in views if v.get('tool') == 'storm_assessment' and v.get('metric') == 'hazard_tier']
    losses = [v for v in views if v.get('tool') == 'storm_assessment' and v.get('metric') == 'loss_by_group']
    lines, by_hazard, by_place = [], {}, {}
    for v in tiers:
        by_hazard.setdefault((v['hazard_type'], v['date'], v.get('window_days')), {})[v['county']] = v
        by_place.setdefault((v['county'], v['date']), {})[v['hazard_type']] = v
    low = asked == 'lowest'
    for (kind, date, _), group in by_hazard.items():
        if len(group) < 2:
            continue
        ordered = sorted(group.values(), key=lambda v: v['value'] if low else -v['value'])
        label, shown = ordered[0]['label'], lambda v: f"{v['county']} County ({_shown(v['value'])}{v['unit']})"
        first, value = ordered[0], lambda v: f"{_shown(v['value'])}{v['unit']}"
        if first['value'] == ordered[1]['value']:
            lines.append(f"The {kind} hazard index {label} for {date} is equal at the {'bottom' if low else 'top'}: " + ', '.join(shown(v) for v in ordered) + '.')
        elif len(ordered) == 2:
            lines.append(f"**{first['county']} County** has the {'lower' if low else 'higher'} {kind} hazard index for {date}: "
                         f"{label} = {value(first)}, against {value(ordered[1])} in {ordered[1]['county']} County.")
        else:
            lines.append(f"**{first['county']} County** has the {'lowest' if low else 'highest'} {kind} hazard index for {date} ({label} = {value(first)}), "
                         f"{'below' if low else 'ahead of'} " + ', '.join(shown(v) for v in ordered[1:]) + '.')
    for (county, date), group in by_place.items():
        if len(group) < 2:
            continue
        by_loss = None if low else _hazards_by_loss(county, date, group, losses, request_text)
        if by_loss:
            lines.append(by_loss)
            if by_loss_places is not None:
                by_loss_places.add((county, date))
            if leaders is not None:
                named = re.match(r'[^:]*: \*\*(\w+)\*\* has the ', by_loss)
                leaders[(county, date)] = named.group(1) if named else None
            continue
        rank = lambda v: _TIER_ORDER.index(v['tier'])
        top = max(rank(v) for v in group.values())
        best = [kind for kind, v in group.items() if rank(v) == top]
        rest = [f"{kind} {v['tier']}" for kind, v in group.items() if rank(v) != top]
        count = {2: 'Both', 3: 'All three'}.get(len(group), f'All {len(group)}')
        if leaders is not None:
            leaders[(county, date)] = best[0] if top > 0 and len(best) == 1 else None
        if top == 0 and len(group) == 1:
            lines.append(f"{best[0].capitalize()} is at the baseline tier for {county} County on {date}.")
        elif top == 0:
            lines.append(f"{count} hazards are at the baseline tier for {county} County on {date}, so none stands above the others.")
        elif len(best) == 1:
            lines.append(f"**{best[0].capitalize()}** has the highest risk tier for {county} County on {date} ({_TIER_ORDER[top]})." + (f" Others: {', '.join(rest)}." if rest else ''))
        else:
            lines.append(f"The highest risk tier for {county} County on {date} ({_TIER_ORDER[top]}) is shared by {' and '.join(best)}." + (f" Others: {', '.join(rest)}." if rest else ''))
    return lines


_CROP_GROUPS = ('citrus', 'cotton', 'grain_oilseed', 'other_fruit', 'peanut', 'sugarcane', 'tobacco', 'vegetable')      # the crop groups of the three loss models
# The crops behind each group: the insured commodities the loss models were fitted on (RMA commodity codes in GROUPS of
# causal_inference/loss_model_master_2026-10-04/C_censored_rma/pilot/fit_censored_damage_model.py, names from
# C_censored_rma/insurance_cells_liability_by_coverage_level.csv.gz). Groups of one commodity (cotton, peanut, sugarcane, tobacco) need no list.
# A crop outside these lists (strawberries, watermelon) belongs to no group: the loss models hold no records for it.
_GROUP_CROPS = {'citrus': r'oranges?(?! county)|grapefruits?|lemons?|tangelos?|tangerines?|mandarins?|tangors?',
                'vegetable': r'sweet corn|cabbages?|peppers?|(?<!sweet )potato(?:es)?|tomato(?:es)?|(?:snap|green|string|fresh market) beans?|cucumbers?',
                'other_fruit': r'blueberr(?:y|ies)|avocados?',
                'grain_oilseed': r'wheat|oats|rice|(?<!sweet )(?:field )?corn|sorghum|soybeans?'}
_TIER_ASKED = re.compile(r'\b(?:tiers?|index|indices)\b', re.I)
# Crops of the Florida crop map that belong to no crop group of the loss models (the map's crop names, less the commodities of _GROUP_CROPS
# and the one-commodity groups). A request that names one of them asks about that crop: the loss models hold no records for it.
_OUTSIDE_CROPS = re.compile(r'\b(?:strawberr(?:y|ies)|watermelons?|melons?|cantaloupes?|carrots?|broccoli|zucchinis?|squash|peas|sweet potato(?:es)?|boniato|onions?|radish(?:es)?|eggplants?|turnips?'
                            r'|greens|collards?|kale|spinach|lettuce|arugula|watercress|bok choy|mushrooms?|pecans?|mango(?:e?s)?|peach(?:es)?|tropical fruits?|pongamia|rye|millet|dry beans?'
                            r'|hay|sod|pastures?|nurser(?:y|ies)|ornamentals?)\b', re.I)


def names_outside_crop(text):
    """Whether the request names a crop of the map that belongs to no crop group of the loss models."""
    return bool(_OUTSIDE_CROPS.search(text or ''))


CROP_QUESTION = ('The hazards are compared here by their risk tier on the date, which is the same for every crop. '
                 'Would you like the expected loss for one crop group instead, for example citrus or vegetables?')
CROP_QUESTION_ZH = '这里按当天的风险档位比较这几种灾害，档位不分作物。需要某一类作物（例如柑橘或蔬菜）的预期损失吗？'


_HAZARD_WORDS = (('hurricane', r'hurricanes?|tropical storms?|storms?|wind'), ('freeze', r'freez\w*|frosts?|cold'), ('drought', r'droughts?|dry|heat'))


def opening_agrees(opening, leaders):
    """Whether a model-written opening may stand next to the host's comparison of several hazards for one place (leaders, from comparison()).
    Its numbers are checked elsewhere. A sentence on which hazard is the bigger one carries no number, so this checks the hazard it names
    first against the hazard the host's comparison puts first. When the comparison puts none first, an opening that names a hazard does not agree."""
    if not leaders:
        return True
    found = sorted((m.start(), kind) for kind, words in _HAZARD_WORDS for m in [re.search(r'\b(?:' + words + r')\b', opening or '', re.I)] if m)
    if not found:
        return True
    return all(leader == found[0][1] for leader in leaders.values())


def crop_question(views, request_text='', chinese=False):
    """Several hazards compared for one county and date, in a request that names no crop group of the loss model and asks for no tier or
    index: the request can mean the hazards in general or the loss of one crop (user rule 2026-12-10). The answer gives the comparison by
    the tier of the date, and closes with this line, which says so and asks whether the loss of one crop group is wanted. A request that
    names a crop outside every group of the loss models (strawberries, watermelon) is not open in this way: it asks about that crop, so the
    line is left out (user rule 2026-12-10). None when it does not apply."""
    text = request_text or ''
    if _TIER_ASKED.search(text) or _named_groups([{'group': g} for g in _CROP_GROUPS], text) or names_outside_crop(text):      # a tier asked for, or a crop named: in a group (by its name or by one of its crops) or outside every group
        return None
    hazards = {}
    for v in views:
        if v.get('tool') == 'storm_assessment' and v.get('metric') == 'loss_by_group':
            return None      # a loss table is in the answer already (the request names a specific crop, and the model chose the table)
        if v.get('tool') == 'storm_assessment' and v.get('metric') == 'hazard_tier':
            hazards.setdefault((v['county'], v['date']), set()).add(v['hazard_type'])
    return (CROP_QUESTION_ZH if chinese else CROP_QUESTION) if any(len(kinds) > 1 for kinds in hazards.values()) else None


def peak_day(views, asked=None):
    """When the request asks on which day the hazard peaked: the strongest day of the 30 days to the date, with its index and tier.
    The index and tier of a hurricane or freeze answer are those of the date, so the peak of the window is stated only when it is asked for."""
    if asked != 'peak_day':
        return []
    lines = []
    for v in views:
        if v.get('tool') != 'storm_assessment' or v.get('metric') != 'hazard_tier' or v.get('hazard_type') not in ('hurricane', 'freeze'):
            continue
        if not (v.get('window_days') and isinstance(v.get('peak_day'), str) and isinstance(v.get('peak_value'), (int, float)) and math.isfinite(v['peak_value']) and v.get('peak_tier') in _TIER_ORDER):
            continue
        kind, head = v['hazard_type'], f"{v['county']} County, {v['window_days']} days to {v['date']}: "
        if v['peak_value'] <= 0:
            lines.append(head + f"the {kind} hazard index stayed at zero, so no day stands out.")
        else:
            lines.append(head + f"the {kind} hazard index was highest on {'the night of ' if kind == 'freeze' else ''}**{v['peak_day']}** "
                         f"({v['label']} = {_shown(v['peak_value'])}{v['unit']}, tier **{v['peak_tier']}**).")
    return lines


_GROUP_WORDS = {'other_fruit': r'other fruits?|non-citrus fruits?', 'grain_oilseed': r'grains?|oilseeds?', 'sugarcane': r'sugar ?cane', 'citrus': r'(?<!non-)(?<!non )citrus(?! county)'}      # "non-citrus fruit" names the other-fruit group, and Citrus County is a place


def named_group_loss(views, request_text, asked=None, skip_places=()):
    """When the request names exactly one crop group of a selected loss table, that row as a sentence, with the probability first
    when the request asks for the chance of a loss. The table stays in the answer."""
    lines, text = [], request_text or ''
    for v in views:
        if v.get('tool') != 'storm_assessment' or v.get('metric') != 'loss_by_group' or (v['county'], v['date']) in skip_places:
            continue      # skip_places: the hazards of that place are already compared by this group's loss in the opening sentence
        named = _named_groups(v['groups'], text)
        if len(named) != 1:
            continue
        g = named[0]; asked_group = request_group(text)
        label = _group_label(asked_group) if asked_group and asked_group[0] == g['group'] else _GROUP_LABELS.get(g['group'], g['group'].replace('_', ' '))
        head = f"{v['county']} County, {_loss_period(v)}, {label}: "
        loss, chance = f"expected {v['hazard_type']} loss **{_pct(g['expected'])}** of expected season value", f"probability of an insured loss **{_pct(g['probability'])}**"
        lines.append(head + (f"the {v['hazard_type']} model does not cover this crop group, so no loss figure is given." if g.get('not_modelled') else
                             f"{chance}; {loss}." if asked == 'payout_probability' else f"{loss}; {chance}."))      # what the request asks for comes first
    return lines


def area_pair(views):
    """One crop given for the current map view and for the whole state: both acreages, one line each."""
    num = wording.grouped
    lines = []
    for view in (v for v in views if v.get('metric') == 'view_crop_acres'):
        crop = view['crop_filter']['canonical']
        state = next((v for v in views if v.get('metric') == 'crop_acres' and str(v.get('scope', '')).startswith('Florida') and v['crop_filter']['canonical'] == crop), None)
        if state:
            lines += [f"Current map view, {crop}: **{num(view['value'])} mapped acres**.", f"Whole state, {crop}: **{num(state['value'])} mapped acres**."]
    return lines


def inventory(view):
    return {key: value for key, value in view.items() if key != 'packet'}


def render(view, source, chinese=False):
    if view['tool'] == 'storm_assessment':
        return _render_storm(view)
    if view['tool'] == 'rank_crops':
        return _render_ranking(view, source)
    if view['tool'] == 'crop_taxonomy':
        return _render_class_list(view, source) if view['metric'] == 'crop_class_list' else _render_class(view, source)
    if view['tool'] in {'usda_citrus', 'get_calendar', 'place_stats'}:
        line = _render_static(view)
        if view['tool'] == 'place_stats':
            line += f"\nSource: {source['fsaid_dataset']} (base year {source['fsaid_base_year']}). Mapped acreage is a FSAID snapshot, not a direct observation of harvest or parcel condition on the map date."
        return line
    def num(value):
        return wording.grouped(value)
    crop = view['crop_filter']['canonical']
    metric = view['metric']
    if metric == 'crop_acres':
        line = f"{view['scope']}: {crop} mapped acreage **{num(view['value'])} acres**."
        if view['matched_parcels'] == 0:
            line += ' This is a known crop category in the selected FSAID snapshot with no mapped matches in this scope.'
    elif metric == 'view_crop_acres':
        line = (f"Current viewport, {crop}: **{num(view['value'])} mapped acres**. "
                "Each intersecting parcel contributes its full mapped area, not the clipped portion.")
    elif metric in {'pct_of_cropland', 'pct_of_all_agland'}:
        value = 'undefined (zero denominator)' if view['value'] is None else f"{num(view['value'])}%"
        line = (f"{view['scope']}, {crop}: **{value}** of {view['denominator_label']} "
                f"({num(view['numerator_acres'])} / {num(view['denominator_acres'])} mapped acres).")
    elif metric == 'view_over_county':
        pct = 'undefined (county mapped acreage is zero)' if view['value'] is None else f"{num(view['value'])}%"
        line = (f"{view['county']} County, {crop}: **{num(view['county_acres'])} mapped acres** countywide; "
                f"**{num(view['view_acres'])} mapped acres** in the current viewport within that county; "
                f"viewport / county = **{pct}**. "
                "Each intersecting parcel contributes its full mapped area, not the clipped portion.")
    else:
        where = f", {_REGIONS[view['region']]} Florida" if view.get('region') else ''
        none = view.get('no_stage')
        if none:      # the date is outside every planting and its month is not a harvest month: say what the calendar does hold
            there = ' for the region' if view.get('region') else ''
            harvest = (f"{_MONTHS[none['month'] - 1]} is not a harvest month{there} in the calendar" if none['harvest_months']
                       else f"The calendar holds no harvest months{there}")
            planting = (f"the next planting in the calendar starts on {_month_day(none['next_planting_start'][5:])}" if none['next_planting_start']
                        else f"the calendar holds no planting date{there}")
            known = (f"{harvest}, and {planting}. These are the typical dates for the region, not an observation of a field."
                     if none['harvest_months'] or none['next_planting_start'] else f"The calendar holds no harvest months and no planting date{there}.")
            line = f"{view.get('crop_label') or crop}{where}, {view['date']}: the crop calendar gives **{view['value'][0].lower() + view['value'][1:]}**. {known}"
        else:
            line = (f"{view.get('crop_label') or crop}{where}, {view['date']}: the crop calendar shows **{view['value']}**. "
                    "This is the typical stage for the region, not an observation of a " +
                    ("parcel's stage, fruit load or fruit-value fraction." if view.get('fruit') else "field."))
        pages = [ref for ref in view['packet']['result']['source_refs'] if str(ref).startswith('http')]
        return (line + '\nSource: crop calendar' + (f" ({view['calendar_source']})" if view.get('calendar_source') else '')
                + ('; ' + ', '.join(pages) if pages else '') + '.')
    return (line + f"\nSource: {source['fsaid_dataset']} (base year {source['fsaid_base_year']}). "
            "Mapped acreage is a FSAID snapshot, not a direct observation of harvest or parcel condition on the map date.")
