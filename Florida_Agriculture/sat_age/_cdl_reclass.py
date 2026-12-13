"""Resolve the amplitude-unresolvable parcels (deciduous perennials + OtherGroves + evergreen conversion-risk)
with the USDA CDL annual crop-class trajectory (2008-2024). CDL labels perennial crops explicitly.

CDL is used as EVIDENCE-GRADED, not blindly:
 - CDL POSITIVE (sustained perennial class now) -> TRUSTWORTHY confirmation. Confirms the orchard and dates
   its onset. This is the strong signal (esp. Avocados=215: CDL confirms the conversion-risk avocados as real
   avocado groves with an onset year -> resolves them with an independent second reference).
 - CDL NEGATIVE (no perennial class now) is WEAKER and crop-dependent:
     * DECIDUOUS perennials (blueberry/peach/grape/blackberry) are poorly mapped by CDL at 30 m in Florida
       (low deciduous bushes read as pasture=176) -> CDL false-negative -> INCONCLUSIVE, keep the honest low flag.
     * CDL shows woody/natural (forest/shrub/wetland) -> ambiguous (could be old canopy) -> INCONCLUSIVE.
     * CDL shows sustained NON-woody land (pasture/hay/fallow/developed/row crop) for an EVERGREEN-expected crop
       -> only a no-standing screen when modal share is high and repeated; otherwise inconclusive.
Legacy mode-only records are now treated as inconclusive. New `_cdl_one.py` output retains modal share,
allowing a conservative coverage threshold before any no-standing screen is assigned."""
import json, csv
from pathlib import Path
from age_schema import write_age_outputs
CUR, CDL0 = 2026, 2008
D = str(Path(__file__).resolve().parent)
# CDL perennial tree/vine/bush crop classes
PERENNIAL = {66, 67, 68, 69, 71, 72, 74, 75, 76, 77, 204, 210, 211, 212, 215, 217, 218, 220, 223, 242, 250}
# CDL natural/woody classes: woody vegetation present -> can't confirm grove, but not clearly cleared either
WOODY_AMBIG = {63, 64, 141, 142, 143, 152, 190, 195}
# FSAID crops that CDL maps poorly (deciduous / novelty) -> a CDL-negative is unreliable here
CDL_POOR = {'Blueberries', 'Peaches', 'Grapes', 'Blackberries', 'Berries', 'Macadamia', 'Dragonfruit', 'Carambola'}


def interp(ser, crop):
    yrs = sorted(int(k) for k in ser)
    if not yrs:
        return None
    def item(year):
        value = ser[str(year)]
        return (int(value.get('mode')), value.get('mode_share')) if isinstance(value, dict) else (int(value), None)
    recent = [item(y) for y in yrs if y >= 2019]
    per_now = recent and sum(code in PERENNIAL and (share is None or share >= 0.5)
                             for code, share in recent) >= 0.6 * len(recent)
    if per_now:
        # CONFIRMED perennial orchard now -> when did it first become sustained-perennial?
        onset = min(y for y in yrs if item(y)[0] in PERENNIAL)
        for y in yrs:
            fwd = [item(yy)[0] in PERENNIAL and (item(yy)[1] is None or item(yy)[1] >= 0.5)
                   for yy in yrs if yy >= y]
            if len(fwd) >= 4 and sum(fwd) >= 0.6 * len(fwd):
                onset = y; break
        if onset <= CDL0:
            return dict(cls='orchard_present_at_cdl_start', conf='medium', age_min=CUR - CDL0, age_est='',
                        disp='>=%d yr (perennial since >=2008, CDL-confirmed, dataset-limited)' % (CUR - CDL0),
                        method='CDL: perennial crop class since 2008 (lower bound)')
        # LOWER BOUND only: NAIP adjudication showed CDL's class-onset can lag a pre-2008 orchard by years
        # (class noise), so treat CUR-onset as a MINIMUM age, not an exact planted year. The parcel may be older.
        return dict(cls='orchard_observed_cdl', conf='medium', age_min=CUR - onset, age_est='',
                    disp='>=%d yr (CDL-confirmed perennial since >=%d; lower bound, may be older)' % (CUR - onset, onset),
                    method='CDL: sustained perennial class from %d (onset is a lower bound, not exact)' % onset)
    # CDL does NOT see a perennial orchard now -> weaker, crop-dependent
    if crop in CDL_POOR:
        return None                       # deciduous/novelty: CDL false-negative-prone -> keep honest low flag
    codes = [code for code, _share in recent]
    modal = max(set(codes), key=codes.count) if codes else None
    if modal is None or modal in WOODY_AMBIG or modal in PERENNIAL:
        return None                       # woody/natural or mixed-perennial: ambiguous -> keep low flag
    shares = [share for code, share in recent if code == modal and share is not None]
    if len(shares) < 4 or sum(share >= 0.8 for share in shares) < 4:
        return dict(cls='cdl_nonwoody_recent_inconclusive', conf='low', age_min='', age_est='',
                    disp='recent CDL modal class is non-woody; parcel coverage is insufficient to infer removal',
                    method='CDL: legacy mode-only or insufficient modal share; inconclusive')
    return dict(cls='non_orchard_recent_imagery', conf='medium', age_min='', age_est='',
                disp='no-standing-orchard screening flag (CDL non-woody share >=80% in at least four recent years)',
                method='CDL: sustained high-share non-woody coverage in recent years')


def main():
    cdl = json.load(open(f'{D}/cdl_lowconf.json'))
    crop = {f['properties']['pid']: f['properties'].get('crop', '?')
            for f in json.load(open(f'{D}/cdl_target.geojson'))['features']}
    rows = list(csv.DictReader(open(f'{D}/ages.csv')))
    from collections import Counter
    ch = Counter()
    for r in rows:
        ser = cdl.get(r['pid'])
        if ser is None:
            continue
        nc = interp(ser, crop.get(r['pid'], '?'))
        if nc is None:
            ch['kept_low_inconclusive'] += 1
            continue
        r['age_display'] = nc['disp']; r['age_min'] = nc['age_min']; r['age_est'] = nc['age_est']
        r['cls'] = nc['cls']; r['confidence'] = nc['conf']; r['method'] = nc['method']
        ch[nc['cls']] += 1
    write_age_outputs(rows)
    print('CDL pass over', sum(ch.values()), 'parcels:')
    for k, n in ch.most_common():
        print(f'  {k:24} {n}')


if __name__ == '__main__':
    main()
