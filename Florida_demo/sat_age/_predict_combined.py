"""Combined establishment detector: NDVI level + within-year seasonal AMPLITUDE.
Amplitude tells whether a parcel was ever an annual ROW CROP (high amp) vs an evergreen ORCHARD
(green + low amp). This separates the two cases NDVI level alone cannot:
- green->dip->green with LOW amp throughout  = evergreen orchard hit by a freeze -> MATURE (not a planting).
- ROW CROP (high amp) -> ORCHARD (green+low amp) = land conversion -> establishment at the transition.
- BARE (low med) -> ORCHARD = fresh planting -> establishment at the transition.
Input per parcel: {year: {med, amp}}."""
import json, sys, numpy as np
CUR, EARLIEST = 2026, 1985
CANOPY, LOW_AMP, HIGH_AMP = 0.42, 0.22, 0.28

def rollm(v, w=3):
    return np.array([np.median(v[max(0, i-w//2):min(len(v), i+w//2+1)]) for i in range(len(v))])

def predict(years, med, amp):
    years = np.array(years); m = rollm(np.array(med)); a = rollm(np.array(amp)); n = len(m)
    orchard = (m >= CANOPY) & (a <= LOW_AMP + 0.02)      # evergreen canopy: green + low seasonal amplitude
    rowcrop = a >= HIGH_AMP                                # annual row crop: high seasonal amplitude
    if orchard[-2:].sum() == 0:                            # not an orchard now
        return dict(est_year=None, age=None, kind='not_orchard_now')
    # most recent transition INTO sustained orchard (>=3 yr)
    est_i = None
    for i in range(n - 1):
        if not orchard[i] and orchard[i+1:i+4].sum() >= 3:
            est_i = i
    if est_i is None:
        return dict(est_year=None, age=CUR-EARLIEST, kind='mature_evergreen')  # orchard whole record
    # was it EVER a row crop before the transition? -> conversion. Else if orchard before -> freeze/disturbance.
    was_orchard_before = orchard[:est_i].sum() >= 2
    was_rowcrop_before = rowcrop[:est_i+1].sum() >= 2
    if was_orchard_before and not was_rowcrop_before:
        return dict(est_year=None, age=CUR-EARLIEST, kind='mature_disturbed')  # freeze recovery of an old orchard
    ey = int(years[est_i]) + 1
    kind = 'established_conversion' if was_rowcrop_before else 'established_bare'
    return dict(est_year=ey, age=CUR-ey, kind=kind)

if __name__ == '__main__':
    data = json.load(open(sys.argv[1]))   # {pid: {year: {med, amp}}}
    meta = {f['properties']['pid']: f['properties']
            for f in json.load(open(sys.argv[2]))['features']} if len(sys.argv) > 2 else {}
    for pid, ser in data.items():
        yrs = sorted(int(k) for k in ser)
        med = [ser[str(y)]['med'] for y in yrs]; amp = [ser[str(y)]['amp'] for y in yrs]
        r = predict(yrs, med, amp); mt = meta.get(pid, {})
        age = (f">={r['age']} yr" if r['age'] == CUR-EARLIEST else f"{r['age']} yr" if r['est_year'] else "n/a")
        print(f"{mt.get('crop','?'):11}{float(mt.get('acres',0)):>6.1f} {mt.get('klass',''):22} -> {r['kind']:24} est={r['est_year']} age={age}")
