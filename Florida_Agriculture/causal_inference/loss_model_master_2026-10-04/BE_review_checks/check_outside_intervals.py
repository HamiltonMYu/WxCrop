"""Review checks 2026-11-23 (policy.json): intervals for the share of county pairs ordered correctly against citrus production records and UF/IFAS reports."""
import json, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; M = HERE.parent
def cd(x, y):
    x = np.asarray(x, float); y = np.asarray(y, float); s = np.sign(x[:, None] - x[None, :]) * np.sign(y[:, None] - y[None, :]); iu = np.triu_indices(len(x), 1)
    return int((s[iu] > 0).sum()), int((s[iu] < 0).sum())
def share(df, grp, xc, yc):
    c = d = 0
    for _, s_ in df.groupby(grp):
        a, b = cd(s_[xc].values, s_[yc].values); c += a; d += b
    return c / (c + d), c + d
def run(df, grp, xc, yc, unit="county_code", B=2000, seed=20261123):
    rng = np.random.default_rng(seed); s0, n0 = share(df, grp, xc, yc); units = df[unit].unique(); by = {u: df[df[unit] == u] for u in units}; bs = []
    for _ in range(B):
        bs.append(share(pd.concat([by[u] for u in rng.choice(units, len(units))]), grp, xc, yc)[0])
    loo = {str(k): round(share(df[df[grp] != k], grp, xc, yc)[0], 3) for k in sorted(df[grp].unique())}
    return {"share": round(s0, 3), "pairs": int(n0), "units": int(len(df)), "counties": int(len(units)), "ci95_county_bootstrap": [round(float(np.percentile(bs, q)), 2) for q in (2.5, 97.5)],
            "share_of_draws_above_one_half": round(float(np.mean(np.array(bs) > 0.5)), 4), "leave_one_out": loo}
c = pd.read_csv(M / "AN_assessment/citrus_within_season_70_2026-11-13.csv", dtype={"county_code": str})
u = pd.read_csv(M / "AH_new_S/ufifas_county_event_vs_S.csv", dtype={"county_code": str})
out = {"citrus_within_season": run(c, "season_end_year", "pred_S", "d_prod_obs"), "ufifas_within_storm": run(u, "event", "S_val_weighted", "ratio")}
json.dump(out, open(HERE / "check_outside_intervals.json", "w"), indent=1); print(json.dumps(out, indent=1))
