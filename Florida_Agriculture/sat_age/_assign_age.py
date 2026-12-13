"""Assign evidence-oriented age screens from three Landsat epoch composites.

The A composite spans 1985-1993. A green A value records evidence somewhere in that
nine-year epoch; it does not prove presence in 1985 and therefore does not create a
>=41-year lower bound. Fine annual/NAIP/CDL passes may add later source-specific bounds.
"""
import json
from pathlib import Path

from age_schema import write_age_outputs

CUR = 2026
EARLIEST = 1985
GREEN = 0.42
HERE = Path(__file__).resolve().parent

def age_of(a, b, c):
    GA = a is not None and a > GREEN
    GB = b is not None and b > GREEN
    GC = c is not None and c > GREEN
    if a is None and b is None and c is None:
        return dict(age_min=None, age_est=None, cls='no_data', dataset_limited=None, method='no NDVI')
    if GA:
        return dict(age_min=None, age_est=None, cls='green_epoch_1985_1993',
                    dataset_limited=True, method='epoch: green signal in A composite (1985-93); exact year unknown')
    if GB:                                   # greened between A(1989) and B(2007)
        return dict(age_min=CUR-2007, age_est=CUR-2000, cls='established_1993_2007',
                    dataset_limited=False, method='epoch: A->B greening (needs fine year)')
    if GC:                                   # greened between B(2007) and C(2021)
        return dict(age_min=CUR-2021, age_est=CUR-2014, cls='established_2007_2021',
                    dataset_limited=False, method='epoch: B->C greening (needs fine year)')
    return dict(age_min=None, age_est=None, cls='low_vegetation_epoch_2018_2024',
                dataset_limited=False, method='epoch: low vegetation in C composite (2018-24); screening flag')

def main():
    ep = json.load(open(HERE / 'epoch8k.json'))
    meta = {f['properties']['pid']: f['properties']
            for f in json.load(open(HERE / 'perennials.geojson'))['features']}
    rows = []
    from collections import Counter
    cnt = Counter()
    for pid, v in ep.items():
        r = age_of(v.get('a'), v.get('b'), v.get('c'))
        m = meta.get(pid, {}); crop = m.get('crop')
        confidence = 'low' if r['cls'] == 'green_epoch_1985_1993' else 'medium'
        disp = (f">={r['age_min']} yr (dataset-limited)" if r['dataset_limited']
                else (f"~{r['age_est']} yr" if r['age_est'] is not None
                      else (f"{r['age_min']} yr" if r['age_min'] is not None else "unknown")))
        rows.append(dict(pid=pid, crop=crop, county=m.get('county'), acres=m.get('acres'),
                         a=v.get('a'), b=v.get('b'), c=v.get('c'),
                         age_min=r['age_min'], age_est=r['age_est'], age_display=disp,
                         cls=r['cls'], dataset_limited=r['dataset_limited'], confidence=confidence,
                         method=r['method']))
        cnt[r['cls']] += 1
    write_age_outputs(rows)
    print(f'wrote ages.csv + crop_age.json ({len(rows)} parcels)')
    for k, n in cnt.most_common():
        print(f'  {k:24} {n:>5}  ({100*n/len(rows):.1f}%)')

if __name__ == '__main__':
    main()
