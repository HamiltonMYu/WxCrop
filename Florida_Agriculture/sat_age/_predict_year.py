"""Year-precise establishment from the full annual NDVI trajectory.
Finds the most recent transition into sustained greenness (a land-cover onset screen):
the last year NDVI was below canopy before it rose to and stayed >= canopy for >=3 yr.
Green in the first annual observations -> source-start lower bound for land-cover continuity,
not verified current-tree age. Below threshold now -> low-vegetation screen."""
import json, sys, numpy as np
from pathlib import Path
CUR, EARLIEST, CANOPY = 2026, 1985, 0.42

def roll_median(v, w=3):
    return np.array([np.median(v[max(0, i-w//2):min(len(v), i+w//2+1)]) for i in range(len(v))])

def predict_year(years, y):
    years = np.array(years); s = roll_median(np.array(y), 3); n = len(s)
    if s[-2:].mean() < CANOPY - 0.03:
        return dict(est_year=None, age=None, kind='low_vegetation_recent')
    # most recent low->sustained-canopy transition
    est_i = None
    for i in range(n - 1):
        if s[i] < CANOPY - 0.05:
            fwd = s[i+1:i+1+4]
            if len(fwd) >= 3 and np.mean(fwd) >= CANOPY and np.min(fwd[:3]) >= CANOPY - 0.08:
                est_i = i           # last qualifying low year (loop keeps latest)
    if est_i is None:               # canopy the whole record (incl. 1985)
        return dict(est_year=None, age=CUR-EARLIEST, kind='canopy_observed_at_series_start')
    # FREEZE/disturbance guard: if the parcel was already sustained-green BEFORE the low, the low is a
    # disturbance-recovery (e.g. the Dec-1989 FL freeze), NOT a new planting -> mature. Prevents the finer
    # resolution from mislabeling freeze recovery as establishment (regression check found this on citrus).
    pre = s[:est_i]
    if len(pre) >= 2 and np.max([np.mean(pre[i:i+2]) for i in range(len(pre)-1)] or [0]) >= CANOPY - 0.03:
        return dict(est_year=None, age=CUR-EARLIEST, kind='canopy_observed_before_disturbance')
    ey = int(years[est_i]) + 1      # planting ~ start of the rise
    return dict(est_year=ey, age=CUR-ey, kind='established')

if __name__ == '__main__':
    traj = json.load(open(sys.argv[1]))
    meta = {f['properties']['pid']: f['properties']
            for f in json.load(open((sys.argv[2] if len(sys.argv)>2 else Path(__file__).resolve().parent / 'val_sample.geojson')))['features']}
    for pid, ser in traj.items():
        yrs = sorted(int(k) for k in ser); vals = [ser[str(k)] for k in yrs]
        r = predict_year(yrs, vals); m = meta.get(pid, {})
        age = (f"land-cover continuity >= {r['age']} yr" if r['kind'].startswith('canopy_observed')
               else f"{r['age']} yr onset estimate" if r['est_year'] else "low vegetation (recent screen)")
        print(f"{m.get('crop','?'):12} {m.get('acres','?'):>6}ac  {m.get('klass',''):22} -> est_year={r['est_year']}  age={age}")
