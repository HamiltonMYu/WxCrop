"""Collapse the per-parcel perennial VALUE from an age-uncertainty BAND [fix_floor, fix_ceiling] to a POINT
(or a narrowed band) using the satellite-derived plant age. `fix` = perennial standing-asset fraction of total
insured value; it was a band ONLY because tree age was unknown. With age:
  - mature (age >= years_to_maturity), flat plateau (no quantified decline) -> fix = fix_ceiling  (POINT; a
    '>=X yr' lower bound is fine because value has plateaued)
  - precisely dated on the establishment ramp -> linear interpolate fix_floor..fix_ceiling at age/ytm  (POINT)
  - age is only a LOWER bound X < ytm -> value >= fix(X) (monotone ramp) -> narrow to [fix(X), fix_ceiling]
  - no standing plant (removed/cleared/bare) -> fix = 0
  - crop has a quantified post-peak decline (blueberry -3%/yr) + only a lower bound -> stays a band
  - crop value not sourced (fix=0 placeholder) -> null (value-data gap, not an age gap)
Reads crop_value_age.csv + crop_age.json + sat_age/perennials.geojson; writes crop_value_fix.json."""
import json, csv, re
from collections import Counter
from pathlib import Path

D = Path(__file__).resolve().parent
CITRUS_FAM = {'Satsuma', 'Lemons', 'Lemon', 'Tangerines', 'Tangerine', 'Oranges', 'Orange',
              'Grapefruit', 'Tangelo', 'Tangelos', 'Limes', 'Lime', 'Mandarin', 'Mandarins',
              'Kumquat', 'Kumquats'}


def load_va():
    va = {}
    for r in csv.DictReader(open(D / 'crop_value_age.csv')):
        def num(v):
            try:
                return float(v)
            except (TypeError, ValueError):
                return None
        m = re.findall(r'\d+', r['years_to_maturity_yr'] or '')
        ytm = int(m[-1]) if m else None
        dec = r['post_peak_decline'] or ''
        ud = bool(re.search(r'\d+\s*%/yr', dec)) and 'MISSING' not in dec  # usable quantified decline
        note = (r.get('notes', '') or '') + (r.get('source', '') or '')
        vconf = 'proxy' if re.search(r'\bP:|PROXY|LOW/PROXY', note) else 'sourced'  # value-basis confidence
        va[r['cal_key']] = {'floor': num(r['fix_floor']), 'ceil': num(r['fix_ceiling']),
                            'ytm': ytm, 'ud': ud, 'vconf': vconf}
    return va


def main():
    va_tab = load_va()
    age = json.load(open(D / 'crop_age.json'))
    crop = {f['properties']['pid']: f['properties'].get('crop', '?')
            for f in json.load(open(D / 'sat_age/perennials.geojson'))['features']}

    def key(c):
        if c in va_tab:
            return c
        if c in CITRUS_FAM:
            return 'Citrus'
        return 'OtherFruitTree'

    def toint(x):
        try:
            return int(float(x))
        except (TypeError, ValueError):
            return None

    def valfix(pid):
        va = va_tab.get(key(crop.get(pid, '?')), {})
        a = age.get(pid, {}); cls = a.get('cls', '')
        age_kind = a.get('age_kind')
        standing_status = a.get('standing_status')
        fl, ce, ytm = va.get('floor'), va.get('ceil'), va.get('ytm')
        yr, amin = toint(a.get('est')), toint(a.get('min'))
        if fl is None or (fl == 0 and ce == 0):
            return (None, 'no_value_data')
        if key(crop.get(pid, '?')) == 'Nursery':
            return (1.0, 'point')
        if standing_status == 'no_standing_screen':
            return (0.0, 'point_no_plant')
        if not ytm:
            return ([fl, ce], 'band_no_ytm')
        if yr and yr > 0:
            return (ce, 'point_dated_mature') if yr >= ytm else (round(fl + (ce - fl) * yr / ytm, 3), 'point_ramp')
        if age_kind == 'lower_bound' and amin and amin > 0:
            if amin >= ytm and not va['ud']:
                return (ce, 'point_bound_mature')
            return ([round(fl + (ce - fl) * min(amin, ytm) / ytm, 3), ce], 'band_narrowed_LB')
        return ([fl, ce], 'band_full')

    res = {}; kind = Counter()
    for pid in crop:
        v, k = valfix(pid); kind[k] += 1
        vconf = va_tab.get(key(crop.get(pid, '?')), {}).get('vconf', 'none')
        res[pid] = {'fix': v, 'basis': k, 'value_conf': (vconf if v is not None else 'none')}
    json.dump(res, open(D / 'crop_value_fix.json', 'w'))
    n = sum(kind.values()); pt = sum(v for k, v in kind.items() if k.startswith('point'))
    for k, v in kind.most_common():
        print(f'  {v:5}  {k}')
    print(f'  => POINT {pt} ({100*pt/n:.1f}%)  narrowed {kind.get("band_narrowed_LB",0)}  no_value {kind.get("no_value_data",0)}')


if __name__ == '__main__':
    main()
