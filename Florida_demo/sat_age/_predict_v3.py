"""Detector v3 — baseline-AGNOSTIC rising-ramp establishment detection.
Fixes v2's failure (over-abstained on Miami-Dade tropical fruit whose bare-rock NDVI never
dips low). Fires on the RATE/MAGNITUDE of a sustained rise, regardless of absolute floor;
distinguishes establishment (rise from a new low) vs recovery (rise back to a prior plateau)."""
import json, sys, numpy as np

RAMP = 0.12          # min NDVI rise to call an establishment ramp
MAXSPAN = 12         # canopy closure window (yr)

def roll_median(v, w=3):
    return np.array([np.median(v[max(0, i-w//2):min(len(v), i+w//2+1)]) for i in range(len(v))])

def best_rise(s, years, maxspan=MAXSPAN):
    """largest monotone-ish rise s[j]-s[i] over <= maxspan yr (no interior dip below s[i]-0.05)."""
    best = (0.0, None, None)
    for i in range(len(s)):
        for j in range(i+3, len(s)):
            if years[j]-years[i] > maxspan:
                break
            if min(s[i:j+1]) >= s[i]-0.05:
                d = s[j]-s[i]
                if d > best[0]:
                    best = (d, i, j)
    return best

def best_fall(s, years):
    best = (0.0, None, None)
    for i in range(len(s)):
        for j in range(i+3, len(s)):
            if max(s[i:j+1]) <= s[i]+0.05:
                d = s[i]-s[j]
                if d > best[0]:
                    best = (d, i, j)
    return best

def predict(years, y):
    years = np.array(years); y = np.array(y); s = roll_median(y, 3)
    out = {'est_year': None, 'abstain': True, 'class': None, 'reason': '', 'decline': None}
    rup, ri0, ri1 = best_rise(s, years)
    fdn, fi0, fi1 = best_fall(s, years)

    if rup < RAMP:
        out['class'] = 'mature_flat'; out['reason'] = f'no sustained rise >= {RAMP} (max {rup:.2f}) -> mature/stable through record'
    else:
        t0, t1 = int(years[ri0]), int(years[ri1])
        pre_max = float(np.max(s[:ri0])) if ri0 > 0 else -1.0   # highest level BEFORE the ramp
        if pre_max >= s[ri1] - 0.08:
            out['class'] = 'decline_recovery'
            out['reason'] = f'ramp {t0}-{t1} returns to a prior plateau ({pre_max:.2f}) -> recovery after decline, not planting'
        else:
            out['abstain'] = False; out['class'] = 'establishment'; out['est_year'] = t0
            out['reason'] = (f'baseline-agnostic ramp {t0}->{t1} (+{rup:.2f}); pre-ramp level {s[ri0]:.2f} is a new low '
                             f'-> planting ~{t0} (canopy closes ~{t1})')
            if ri0 == 0:
                out['reason'] += ' [ramp at record start -> may predate]'
    # decline AFTER any establishment ramp = HLB/senescence/removal
    if fdn >= RAMP and (years[fi1]-years[fi0]) >= 3 and (ri1 is None or fi1 > ri1):
        out['decline'] = f'{int(years[fi0])}-{int(years[fi1])} (-{fdn:.2f})'
    return out

traj = json.load(open(sys.argv[1]))
preds = {}
for pid, ser in traj.items():
    yrs = sorted(int(k) for k in ser); vals = [ser[str(k)] for k in yrs]
    preds[pid] = predict(yrs, vals)
    p = preds[pid]
    print(f"{pid:16} class={p['class']:16} est={p['est_year']} abstain={p['abstain']} decline={p['decline']}")
json.dump(preds, open(sys.argv[2], 'w'))
print('saved', sys.argv[2])
