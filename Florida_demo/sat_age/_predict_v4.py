"""Detector v4 — perennial-canopy STABILITY primitive.
Pilot revealed level-based (v2) and slope+prior-plateau (v3) both fail on land-use conversion
(row-crop -> bare -> orchard = high->low->rise, misread as recovery). The robust signature of an
orchard is a transition INTO a stable high plateau (perennial canopy: high mean + LOW interannual
variance + non-declining), unlike annual row crops (high mean, HIGH variance). Establishment ~ the
low/clearing point just before that stable plateau begins."""
import json, sys, numpy as np

RAMP = 0.12; W = 5           # forward window for "stable plateau"

def roll_median(v, w=3):
    return np.array([np.median(v[max(0, i-w//2):min(len(v), i+w//2+1)]) for i in range(len(v))])

def predict(years, y):
    years = np.array(years); y = np.array(y); s = roll_median(y, 3); n = len(s)
    out = {'est_year': None, 'abstain': True, 'class': None, 'reason': '', 'decline': None}

    # stable perennial-canopy plateau: high mean, low variance, not declining, over next W yr
    plat = np.zeros(n, bool)
    for t in range(n-W+1):
        w = s[t:t+W]
        plat[t] = (w.mean() > 0.42) and (w.std() < 0.07) and (w[-1]-w[0] > -0.06)
    onset = next((t for t in range(n) if plat[t]), None)

    if onset is None:
        out['class'] = 'no_stable_canopy'; out['reason'] = 'never forms a stable high plateau -> not a persistent orchard (variable/cleared/declining)'
    elif onset <= 2:
        out['class'] = 'mature_prerecord'; out['reason'] = f'stable canopy from record start ({int(years[onset])}) -> establishment predates archive'
    else:
        pre0 = max(0, onset-8); lowrel = pre0 + int(np.argmin(s[pre0:onset]))
        rise = s[onset] - s[lowrel]
        if rise >= 0.10:
            out['abstain'] = False; out['class'] = 'establishment'; out['est_year'] = int(years[lowrel]) + 1
            out['reason'] = (f'stable canopy begins ~{int(years[onset])}; preceded by a low/clearing at {int(years[lowrel])} '
                             f'(+{rise:.2f} into plateau) -> planting ~{int(years[lowrel])+1}')
        else:
            out['class'] = 'stabilized_no_ramp'; out['reason'] = f'plateau at {int(years[onset])} not preceded by a clear rise -> ambiguous, abstain'

    # removal/decline: a sustained drop out of a plateau after onset
    if onset is not None:
        post = s[onset:]
        if len(post) >= 4 and (post.max() - post[-2:].mean()) >= RAMP:
            k = onset + int(np.argmax(post))
            out['decline'] = f'{int(years[k])}-{int(years[-1])} (-{(s[k]-s[-1]):.2f})'
    return out

traj = json.load(open(sys.argv[1]))
preds = {}
for pid, ser in traj.items():
    yrs = sorted(int(k) for k in ser); vals = [ser[str(k)] for k in yrs]
    preds[pid] = predict(yrs, vals)
    p = preds[pid]
    print(f"{pid:16} class={p['class']:18} est={p['est_year']} abstain={p['abstain']} decline={p['decline']}")
json.dump(preds, open(sys.argv[2], 'w'))
print('saved', sys.argv[2])
