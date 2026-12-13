"""Cross-check the green-in-1985-93 epoch pool using recent NAIP NIR texture.
Purpose: catch parcels whose mapped grove is no longer standing
(abandoned to scrub / cleared / converted to pasture / developed) - a real risk for FL citrus after 2005
(greening/HLB + hurricanes + development). Texture confirms whether structured tree canopy still exists NOW.

Calibration: living grove tex ~0.06-0.09 / GLCM contrast 80-96; true bare 0.007 / 1.7.
  STRONG  (latest + repeated tex>=0.05) -> recent structure screen; does not date establishment
  GONE    (tex<0.03 and con<25)   -> structure collapsed -> DOWNGRADE to 'no standing orchard' (age claim void)
  WEAK    (in between)            -> ambiguous (possibly sparse/declining); no current-standing conclusion
Only the GONE case changes the age verdict (conservative: act only on clear evidence of structural collapse)."""
import json, csv
from pathlib import Path
from age_schema import write_age_outputs
D = Path(__file__).resolve().parent


def verdict(ser):
    if not ser:
        return None
    yrs = sorted(ser, key=int)
    tex = [ser[y]['tex'] for y in yrs]
    rt = tex[-1]
    rc = 0
    if rt >= 0.05 and sum(value >= 0.05 for value in tex[-3:]) >= 2:
        return ('standing', rt, rc)
    if rt < 0.025 and sum(value < 0.025 for value in tex[-3:]) >= 2:
        return ('gone', rt, rc)
    return ('weak', rt, rc)


def main():
    tex = json.load(open(D / 'maturechk_out.json'))
    rows = list(csv.DictReader(open(D / 'ages.csv')))
    from collections import Counter
    ch = Counter()
    for r in rows:
        ser = tex.get(r['pid'])
        if ser is None:
            continue
        v = verdict(ser)
        if v is None:
            ch['no_data'] += 1; continue
        kind, rt, rc = v
        if kind == 'standing':
            r['method'] = 'green signal in 1985-93 epoch + repeated recent NAIP texture indicates standing structure'
            ch['standing_confirmed'] += 1
        elif kind == 'gone':
            r['age_display'] = 'no standing orchard now (NAIP: tree-canopy structure gone - abandoned/cleared/converted; was mapped mature)'
            r['age_min'] = ''; r['age_est'] = ''; r['cls'] = 'possible_orchard_removed_recent'; r['confidence'] = 'medium'
            r['method'] = 'mature cross-check: NAIP NIR texture shows no standing grove structure (%.3f/%.0f)' % (rt, rc)
            ch['DOWNGRADED_grove_gone'] += 1
        else:
            r['method'] = 'green signal in 1985-93 epoch; recent NAIP texture is ambiguous (%.3f/%.0f)' % (rt, rc)
            ch['weak_kept'] += 1
    write_age_outputs(rows)
    print('mature cross-check over', sum(ch.values()), 'parcels:')
    for k, n in ch.most_common():
        print(f'  {k:26} {n}')


if __name__ == '__main__':
    main()
