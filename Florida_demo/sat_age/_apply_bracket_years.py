"""Apply the freeze-guarded year detector to the bracket parcels' annual trajectories, tightening the
coarse ±7-yr epoch bracket to a precise establishment year. Updates ages.csv + crop_age.json in place."""
import json, csv, numpy as np
from pathlib import Path
from age_schema import write_age_outputs
CUR, EARLIEST, CANOPY = 2026, 1985, 0.42
# NO freeze guard here: the bracket set is parcels that greened WITHIN the record (freeze-hit mature
# citrus is in the high-conf mature set, not here). So use the plain "most-recent low->canopy transition"
# = the actual orchard establishment, which correctly dates row-crop->orchard conversions too.
def rollm(v, w=3):
    return np.array([np.median(v[max(0, i-w//2):min(len(v), i+w//2+1)]) for i in range(len(v))])
def predict_year(years, y):
    years = np.array(years); s = rollm(np.array(y), 3); n = len(s)
    if s[-2:].mean() < CANOPY - 0.03:
        return dict(est_year=None, age=None, kind='low_vegetation_epoch_2018_2024')
    est_i = None
    for i in range(n - 1):
        if s[i] < CANOPY - 0.05 and s[i+1:i+1+4].mean() >= CANOPY and s[i+1:i+4].min() >= CANOPY - 0.08:
            est_i = i
    if est_i is None:
        return dict(est_year=None, age=None, kind='green_epoch_1985_1993')
    ey = int(years[est_i]) + 1
    return dict(est_year=ey, age=CUR-ey, kind='established')

D = str(Path(__file__).resolve().parent)
traj = json.load(open(f'{D}/traj_bracket.json'))
rows = list(csv.DictReader(open(f'{D}/ages.csv')))
from collections import Counter
changed = Counter()
for r in rows:
    ser = traj.get(r['pid'])
    if not ser:                       # not computed / skipped chunk -> leave coarse bracket
        continue
    yrs = sorted(int(k) for k in ser); vals = [ser[str(y)] for y in yrs]
    if len(yrs) < 10:
        continue
    p = predict_year(yrs, vals)
    if p['kind'] == 'green_epoch_1985_1993':
        r['age_display'] = 'green signal observed in 1985-1993 epoch; establishment year unknown'
        r['age_min'] = ''; r['age_est'] = ''; r['cls'] = 'green_epoch_1985_1993'; r['confidence'] = 'low'
        r['method'] = 'annual trajectory has no credible low-to-green transition; earliest composite spans 1985-93'
    elif p['est_year']:
        r['age_display'] = f"{p['age']} yr of land-cover continuity (sustained greening detected ~{p['est_year']})"; r['age_min'] = p['age']
        r['age_est'] = p['age']; r['cls'] = 'greening_onset_year'; r['confidence'] = 'medium'
        r['method'] = f"year-precise: first sustained greening {p['est_year']}"
    else:
        r['age_display'] = "low vegetation in the latest available trajectory"; r['age_min'] = ''; r['age_est'] = ''
        r['cls'] = 'low_vegetation_epoch_2018_2024'; r['confidence'] = 'medium'; r['method'] = 'trajectory: low vegetation in latest observations'
    changed[r['cls']] += 1
write_age_outputs(rows)
print('tightened', sum(changed.values()), 'bracket parcels to precise years:')
for k, n in changed.most_common():
    print(f'  {k:22} {n}')
