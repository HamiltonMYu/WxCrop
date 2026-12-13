"""Reclassify the low-confidence (non-citrus 'mature') parcels using 2-epoch seasonal amplitude
(amp_lowconf.json: ea=early 1985-98 amp, la=late 2013-24 amp, lm=late median NDVI).
Separates stable evergreen-like signatures from row-crop-to-orchard conversion candidates. It does not establish
presence in 1985 because the early evidence is an epoch composite. Merges into ages.csv/crop_age.json."""
import json, csv
from pathlib import Path
from age_schema import write_age_outputs
CUR, CANOPY = 2026, 0.42

def reclass(ea, la, lm):
    if lm is None or lm < CANOPY - 0.03:
        return dict(age_display="recent imagery has low vegetation; no-standing-orchard screening flag", age_min=None, age_est=None,
                    cls='non_orchard_recent_imagery', confidence='medium', method='amp: low vegetation in recent observation window')
    if la is not None and la <= 0.22:                       # evergreen orchard now
        if ea is not None and ea >= 0.28:                   # was a row crop -> CONVERSION
            return dict(age_display="~20 yr (row-crop→orchard conversion, planted ~1998-2013)",
                        age_min=13, age_est=20, cls='recent_conversion_screen', confidence='medium',
                        method='amp: high early amp (row crop) -> low late amp (orchard) = conversion')
        if ea is not None and ea <= 0.22:                   # evergreen since 1985 -> genuinely old
            return dict(age_display="evergreen-like signal in 1985-1993 epoch; establishment year unknown", age_min=None, age_est=None,
                        cls='green_epoch_1985_1993', confidence='low', method='amp: low amplitude in early and late epochs')
        return dict(age_display="green signal in 1985-1993 epoch; amplitude ambiguous; establishment year unknown", age_min=None, age_est=None,
                    cls='green_epoch_1985_1993', confidence='low', method='amp: early amplitude ambiguous')
    # high amplitude now = not a settled evergreen orchard (young/establishing/deciduous/mixed) -> not confirmed old
    return dict(age_display="recent status/establishment timing uncertain", age_min=None, age_est=None,
                cls='uncertain', confidence='low_not_confirmed_old', method='amp: high late amp = not settled orchard')

# Amplitude reclass is ONLY valid for EVERGREEN orchards (validated on avocado via NAIP). Deciduous
# perennials (blueberry, peach, grape, pecan) have high seasonal amplitude naturally -> the method would
# mislabel them; catch-all OtherGroves is unknown. Those keep their original flag.
EVERGREEN = {'Avocados', 'Mangos', 'TropicalFruit', 'Carambola', 'Longan', 'Lychee', 'Mamey',
             'Sapodilla', 'Caimito', 'Papaya', 'Guava'}

def main():
    here = Path(__file__).resolve().parent
    amp = json.load(open(here / 'amp_lowconf.json'))
    rows = list(csv.DictReader(open(here / 'ages.csv')))
    from collections import Counter
    changed = Counter()
    for r in rows:
        if r['pid'] in amp and amp[r['pid']].get('lm') is not None and r['crop'] in EVERGREEN:
            v = amp[r['pid']]; nc = reclass(v.get('ea'), v.get('la'), v.get('lm'))
            r['age_display'] = nc['age_display']; r['age_min'] = nc['age_min']; r['age_est'] = nc['age_est']
            r['cls'] = nc['cls']; r['confidence'] = nc['confidence']; r['method'] = nc['method']
            changed[nc['cls']] += 1
    write_age_outputs(rows)
    print('reclassified', sum(changed.values()), 'low-confidence parcels:')
    for k, n in changed.most_common():
        print(f'  {k:22} {n:>5}')

if __name__ == '__main__':
    main()
