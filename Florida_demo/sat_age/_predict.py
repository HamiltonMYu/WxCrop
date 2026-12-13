"""Run the trend/change-point detector on cached trajectories -> structured predictions."""
import json, sys, numpy as np

RAMP = 0.12

def roll_median(v, w=3):
    return np.array([np.median(v[max(0, i-w//2):min(len(v), i+w//2+1)]) for i in range(len(v))])

def sustained_runs(mask, min_len=2):
    out, i = [], 0
    while i < len(mask):
        if mask[i]:
            j = i
            while j+1 < len(mask) and mask[j+1]:
                j += 1
            if j-i+1 >= min_len:
                out += list(range(i, j+1))
            i = j+1
        else:
            i += 1
    return out

def longest_run(s, rising=True, tol=0.02):
    best = (0, 0, 0.0); i = 0
    while i < len(s)-1:
        j = i
        while j+1 < len(s) and ((s[j+1] >= s[j]-tol) if rising else (s[j+1] <= s[j]+tol)):
            j += 1
        d = s[j]-s[i]
        if (d if rising else -d) > (best[2] if rising else -best[2]):
            best = (i, j, d)
        i = j+1 if j > i else i+1
    return best

def predict(years, y):
    years = np.array(years); y = np.array(y); s = roll_median(y, 3)
    lo, hi = np.percentile(s, 20), np.percentile(s, 80); rng = max(hi-lo, 1e-6)
    thr = lo + 0.35*rng
    low_idx = sustained_runs(s < thr, min_len=2)
    out = {'est_year': None, 'abstain': True, 'class': None, 'reason': '', 'decline': None}

    if not low_idx or rng < RAMP:
        out['class'] = 'mature_or_veg'; out['reason'] = f'no sustained low regime (range {rng:.2f}); mature all-record or planted-into-vegetation'
    else:
        first_low, last_low = int(years[min(low_idx)]), int(years[max(low_idx)])
        pre = [s[k] for k in range(min(low_idx))]
        high_before = len(pre) >= 3 and np.percentile(pre, 75) > thr + 0.15
        span1 = years[-1] - (years[-1]-years[0])/3
        if high_before:
            out['class'] = 'decline_recovery'; out['reason'] = f'low regime {first_low}-{last_low} preceded by higher plateau -> mid-record decline, establishment predates record'
        elif last_low <= span1:
            out['abstain'] = False; out['class'] = 'establishment'; out['est_year'] = last_low + 1
            out['reason'] = f'low baseline through ~{last_low}, then ramp -> planting ~{last_low+1}'
            if first_low <= int(years[0]):
                out['reason'] += ' [low starts at archive start -> could predate]'
        else:
            out['class'] = 'recent_decline'; out['reason'] = f'low regime late ({first_low}-{last_low}) -> recent decline/removal'
    fi0, fi1, fdn = longest_run(s, rising=False)
    if fdn <= -RAMP and (years[fi1]-years[fi0]) >= 3:
        out['decline'] = f'{int(years[fi0])}-{int(years[fi1])} ({fdn:+.2f})'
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
