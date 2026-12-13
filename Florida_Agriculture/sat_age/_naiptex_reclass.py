"""Classify the 683 undetermined parcels by their NAIP 1m visible-texture time series (2004-2023).

Calibrated on controls (14-parcel pilot, GRVI local-stdDev texture):
  known bare/pasture:  max texture <= 0.026 (usually <= 0.011)   -> NO planted structure ever
  known orchard/grove: max texture  0.06-0.083                   -> strong planted-row structure
  planted berry/nursery/grove:      0.03-0.10                    -> structure present

NAIP texture is a good CONFIRMER (is there planted-row structure vs smooth pasture/bare?) but a POOR exact-year
dater (biennial series is noisy). So it yields: (a) confirm planting-vs-not, (b) a LOWER-BOUND age = years since
the earliest NAIP year that already shows structure. Presented as ">=X yr", matching the charter's dataset-limit rule.

  STRUCTURED  (latest structured and >=2 structured observations) -> planted-row screen; lower-bound observation
  BARE        (latest and >=3 recent observations all smooth)     -> no-standing-canopy screening flag
  else                                           -> weak/ambiguous structure -> keep honest low flag (inconclusive)
"""
import json, csv
from pathlib import Path
from age_schema import write_age_outputs
CUR = 2026
D = Path(__file__).resolve().parent
HI, P75, LO, YR = 0.035, 0.030, 0.015, 0.030   # thresholds; YR = per-year "structured" cutoff for earliest-year


def pct(vals, q):
    v = sorted(vals)
    if not v:
        return 0.0
    i = min(len(v) - 1, int(q * (len(v) - 1) + 0.5))
    return v[i]


def interp(ser):
    if not ser:
        return None
    years = sorted(int(y) for y in ser)
    tex = [ser[str(y)]['tex'] for y in years]
    structured = [y for y in years if ser[str(y)]['tex'] >= YR]
    latest_structured = tex[-1] >= YR
    if latest_structured and len(structured) >= 2 and (max(tex) >= HI or pct(tex, 0.75) >= P75):
        struct_years = [y for y in years if ser[str(y)]['tex'] >= YR]
        earliest = min(struct_years) if struct_years else years[0]
        age = CUR - earliest
        return dict(cls='orchard_observed_naip', conf='medium', age_min=age, age_est='',
                    disp='>=%d yr (NAIP-confirmed planting, structure since >=%d; lower bound)' % (age, earliest),
                    method='NAIP 1m texture: planted-row structure present since %d (earliest NAIP w/ structure)' % earliest)
    recent = tex[-min(3, len(tex)):]
    if len(recent) >= 2 and tex[-1] <= LO and all(value <= LO for value in recent):
        return dict(cls='non_orchard_naip_review', conf='medium', age_min='', age_est='',
                    disp='no-standing-canopy screen (recent NAIP observations are consistently smooth)',
                    method='NAIP 1m texture: latest and recent observations show no planted-row structure')
    return None   # weak/ambiguous -> keep existing honest low flag


def main():
    tex = json.load(open(D / 'naiptex_lowconf.json'))
    rows = list(csv.DictReader(open(D / 'ages.csv')))
    from collections import Counter
    ch = Counter()
    for r in rows:
        ser = tex.get(r['pid'])
        if ser is None:
            continue
        nc = interp(ser)
        if nc is None:
            ch['kept_low_weak_structure'] += 1
            continue
        r['age_display'] = nc['disp']; r['age_min'] = nc['age_min']; r['age_est'] = nc['age_est']
        r['cls'] = nc['cls']; r['confidence'] = nc['conf']; r['method'] = nc['method']
        ch[nc['cls']] += 1
    write_age_outputs(rows)
    print('NAIP-texture pass over', sum(ch.values()), 'parcels:')
    for k, n in ch.most_common():
        print(f'  {k:26} {n}')


if __name__ == '__main__':
    main()
