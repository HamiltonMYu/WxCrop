"""Reclassify the residual low parcels with the sharper NIR-NDVI texture + GLCM contrast. Confirms planted
structure the weaker visible-GRVI texture missed (esp. low blueberry bushes / plastic-tunnel beds -> GLCM catches
row periodicity even when NDVI is suppressed). Lower-bound age from earliest NIR-era NAIP year with structure."""
import json, csv
from pathlib import Path
from age_schema import write_age_outputs
CUR = 2026
D = Path(__file__).resolve().parent
HT, HC, YT = 0.035, 30, 0.030   # confirm if maxTex>=HT or (maxTex>=0.025 and maxCon>=HC); YT=per-yr structured cut

def interp(ser):
    if not ser:
        return None
    years = sorted(int(y) for y in ser)
    tex = {y: ser[str(y)]['tex'] for y in years}
    structured = [y for y in years if tex[y] >= YT or (tex[y] >= 0.025 and ser[str(y)]['con'] >= HC)]
    latest = years[-1]
    latest_structured = latest in structured
    mt = max(tex.values()); mc = max(ser[str(y)]['con'] for y in years)
    if latest_structured and len(structured) >= 2 and (mt >= HT or (mt >= 0.025 and mc >= HC)):
        sy = [y for y in years if tex[y] >= YT]
        earliest = min(sy) if sy else years[0]
        age = CUR - earliest
        return dict(cls='orchard_observed_nir', conf='medium', age_min=age, age_est='',
                    disp='>=%d yr (NAIP 1m NIR+texture-confirmed planting since >=%d; lower bound)' % (age, earliest),
                    method='NAIP NIR texture+GLCM: planted-row/bed structure since %d (lower bound)' % earliest)
    return None   # still weak -> keep low for SAR

def main():
    tex = json.load(open(D / 'nir_lowconf.json'))
    rows = list(csv.DictReader(open(D / 'ages.csv')))
    from collections import Counter
    ch = Counter()
    for r in rows:
        ser = tex.get(r['pid'])
        if ser is None:
            continue
        nc = interp(ser)
        if nc is None:
            ch['still_low'] += 1; continue
        r['age_display'] = nc['disp']; r['age_min'] = nc['age_min']; r['age_est'] = nc['age_est']
        r['cls'] = nc['cls']; r['confidence'] = nc['conf']; r['method'] = nc['method']
        ch[nc['cls']] += 1
    write_age_outputs(rows)
    print('NIR+GLCM pass:', dict(ch))

if __name__ == '__main__':
    main()
