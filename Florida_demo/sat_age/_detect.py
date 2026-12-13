"""Prototype trend/change-point detector on parcel NDVI trajectories.
Goal: auto-label establishment ramp / decline / recovery, and ABSTAIN honestly when the
signal can't date planting (no bare/young baseline, or mature through the whole archive).
Offline (cached trajectories) — no GEE calls, so iterating costs no quota.
Thresholds here are a FIRST GUESS; they get calibrated against FSAID/USGS ground truth next."""
import json, numpy as np
from pathlib import Path
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt

# cached from the GEE parcel-mean run (also dumped to ndvi_traj.json for the record)
SERIES = {
 "Pongamia (StLucie, 304ac)": {1985:.70,1986:.62,1987:.64,1988:.57,1989:.22,1990:.37,1991:.52,1992:.47,1993:.59,1994:.62,1995:.64,1996:.63,1997:.65,1998:.65,1999:.70,2000:.65,2001:.70,2002:.69,2003:.70,2004:.67,2005:.72,2006:.70,2007:.69,2008:.65,2009:.65,2010:.63,2011:.63,2012:.66,2013:.67,2014:.73,2015:.66,2016:.68,2017:.54,2018:.63,2019:.47,2020:.56,2021:.59,2022:.64,2023:.73,2024:.71,2025:.68},
 "Citrus (Highlands, 1059ac)": {1985:.43,1986:.53,1987:.52,1988:.50,1989:.46,1990:.49,1991:.31,1992:.22,1993:.34,1994:.50,1995:.49,1996:.53,1997:.55,1998:.58,1999:.59,2000:.59,2001:.55,2002:.59,2003:.65,2004:.61,2005:.43,2006:.41,2007:.47,2008:.54,2009:.45,2010:.50,2011:.52,2012:.50,2013:.61,2014:.62,2015:.44,2016:.45,2017:.39,2018:.38,2019:.44,2020:.67,2021:.71,2022:.74,2023:.72,2024:.73,2025:.74},
 "Avocados (MiamiDade, 479ac)": {1985:.34,1986:.27,1987:.24,1988:.22,1989:.23,1990:.27,1991:.38,1992:.19,1993:.23,1994:.22,1995:.25,1996:.37,1997:.46,1998:.37,1999:.34,2000:.42,2001:.29,2002:.36,2003:.43,2004:.33,2005:.39,2006:.29,2007:.29,2008:.41,2009:.49,2010:.37,2011:.32,2012:.31,2013:.50,2014:.52,2015:.54,2016:.50,2017:.50,2018:.54,2019:.58,2020:.46,2021:.47,2022:.61,2023:.58,2024:.43,2025:.46},
}
HERE = Path(__file__).resolve().parent
json.dump({k:{str(y):v for y,v in s.items()} for k,s in SERIES.items()},
          open(HERE / 'ndvi_traj.json','w'))

RAMP = 0.12       # NDVI change to count as an establishment/decline event
LOW_BASELINE = 0.45   # smoothed min must dip below this for a "young/bare" baseline to exist

def roll_median(v, w=3):
    return np.array([np.median(v[max(0,i-w//2):min(len(v),i+w//2+1)]) for i in range(len(v))])

def longest_run(s, rising=True, tol=0.02):
    """longest monotone(within tol) run; returns (start_idx, end_idx, delta)."""
    best = (0, 0, 0.0)
    i = 0
    while i < len(s)-1:
        j = i
        while j+1 < len(s) and ((s[j+1] >= s[j]-tol) if rising else (s[j+1] <= s[j]+tol)):
            j += 1
        d = s[j]-s[i]
        if (d if rising else -d) > (best[2] if rising else -best[2]):
            best = (i, j, d)
        i = j+1 if j > i else i+1
    return best

def sustained_runs(mask, min_len=2):
    """indices belonging to runs of True with length >= min_len (drops 1-yr anomalies)."""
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

def detect(years, y):
    years = np.array(years); y = np.array(y); s = roll_median(y, 3)
    lo, hi = np.percentile(s, 20), np.percentile(s, 80); rng = max(hi-lo, 1e-6)
    thr = lo + 0.35*rng                       # "low regime" threshold
    low_idx = sustained_runs(s < thr, min_len=2)   # freeze/drought 1-yr dips excluded
    n = len(s); diag = {}

    if not low_idx or rng < RAMP:
        diag['establishment'] = (f"ABSTAIN — no sustained low regime (smoothed NDVI stays high, range {rng:.2f}): "
                                 f"mature through the whole archive OR planted into standing vegetation; planting year not datable from greenness")
    else:
        low_center = np.mean([years[k] for k in low_idx])
        first_low, last_low = years[min(low_idx)], years[max(low_idx)]
        # was there a HIGH plateau BEFORE the low regime? (=> the low is a mid-record decline, not a young start)
        pre = [s[k] for k in range(min(low_idx)) ]
        high_before = len(pre) >= 3 and np.percentile(pre, 75) > thr + 0.15
        span0, span1 = years[0] + (years[-1]-years[0])/3, years[-1] - (years[-1]-years[0])/3
        if high_before:
            diag['establishment'] = (f"ABSTAIN — low regime ({first_low}-{last_low}) is preceded by a higher plateau "
                                     f"=> mid-record DECLINE + recovery, not a young planting; establishment predates record")
        elif last_low <= span1:
            cand = int(last_low) + 1
            diag['establishment'] = (f"establishment/intensification: low regime through ~{last_low}, then ramp up "
                                     f"-> candidate planting ~{cand}±2 (low baseline at record start, no prior plateau)")
            if int(first_low) <= int(years[0]):
                diag['establishment'] += "  [caveat: low starts at archive start -> could predate record]"
        else:
            diag['establishment'] = f"low regime late ({first_low}-{last_low}) -> recent decline/removal, not establishment"

    # --- decline & recovery (independent of establishment call) ---
    fi0, fi1, fdn = longest_run(s, rising=False)
    ri0, ri1, rup = longest_run(s, rising=True)
    if fdn <= -RAMP and (years[fi1]-years[fi0]) >= 3:
        diag['decline'] = f"decline {int(years[fi0])}->{int(years[fi1])} ({fdn:+.2f}) -> possible HLB/senescence/removal"
    if rup >= RAMP and ri0 > fi1 and (years[ri1]-years[ri0]) >= 3:
        diag['recovery'] = f"recovery/rehab {int(years[ri0])}->{int(years[ri1])} ({rup:+.2f})"
    last, peak = s[-3:].mean(), s.max()
    diag['final_state'] = ("at/near peak (mature/recovered)" if last >= peak-0.05
                           else "below peak (declining/young)" if last < peak-0.15 else "intermediate")
    return s, diag

fig, axes = plt.subplots(len(SERIES), 1, figsize=(12, 3.1*len(SERIES)), sharex=True)
for ax, (lab, ser) in zip(axes, SERIES.items()):
    yrs = sorted(ser); vals = [ser[y] for y in yrs]
    s, diag = detect(yrs, vals)
    print(f"\n### {lab}")
    for k, v in diag.items():
        print(f"   {k:14}: {v}")
    ax.plot(yrs, vals, color="#cbd5e1", marker="o", ms=3, label="annual")
    ax.plot(yrs, s, color="#ea580c", lw=2, label="3-yr median")
    ax.set_title(lab, fontsize=10, loc="left")
    ax.set_ylim(0, 1); ax.grid(alpha=0.3); ax.legend(fontsize=8, loc="lower right")
    ax.text(0.01, 0.04, diag.get('establishment',''), transform=ax.transAxes, fontsize=7.5, color="#065f46")
axes[-1].set_xlabel("year")
plt.tight_layout(); plt.savefig(HERE / "ndvi_events.png", dpi=110)
print("\nsaved ndvi_events.png")
