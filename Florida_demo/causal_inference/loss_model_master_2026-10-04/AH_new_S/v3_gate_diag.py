"""Diagnostic (flagged post-hoc): does the storm-presence gate on the rain dose (±1 day of closest approach) cut off Helene/Idalia rain? Recompute daily v3 with gate ±3 days and with no gate; external checks only, parameters unchanged."""
import json, numpy as np, pandas as pd, itertools
from pathlib import Path
from scipy.stats import spearmanr, rankdata
HERE = Path(__file__).resolve().parent
src_v3 = open(HERE / "fit_new_S_v3.py").read()
pre = src_v3.split("# ---------- daily product + external checks")[0]
pre = pre.split("out = {}")[0]  # panel + model defs only (no LOYO)
exec(pre)
res = json.load(open(HERE / "fit_results_v3.json")); P = res["v3_params"]
x = np.r_[np.log([P["theta"][g] for g in GROUPS]), np.log(P["gamma"]), P["a"], np.log((P["w0"] - 10) / (25 - P["w0"])), np.log(P["rho"]), np.log(P["c"]), np.log((P["r0_mm"] - 20 + 1e-6) / (100 - P["r0_mm"]))]
post = src_v3.split("# ---------- daily product + external checks for v3 and v3_citrus_curve\n")[1].split("for name, x, cc in")[0]
exec(post)   # builds dates, w_day, w_h, storm_day(±1), rain, r_t, ph, doy, daily(), Gc, rep, yTC, auc, concord, wmax, cidx
def daily_gate(x, gate):
    th, gamma, a, w0, rho, c, r0 = unpack(x); R = (np.maximum(w_day - w0, 0) / 15) ** rho; Rr = np.maximum(rain - r0, 0) / 50 * gate; out_ = []
    for i, g in enumerate(GROUPS):
        phi = ph[g].values[doy - 1][:, None].clip(0.02, 1); out_.append(1 - np.exp(-th[i] * phi ** gamma * (R * np.exp(a * r_t) + c * Rr)))
    return np.stack(out_, axis=-1)
g1 = (w_h > 0).astype(float)
g3 = g1.copy()
for off in range(-3, 4): g3 = np.maximum(g3, np.roll(g1, off, axis=0))
gates = {"gate_pm1_day": g1, "gate_pm3_days": g3, "no_gate": np.ones_like(g1)}
out = {}
for name, gate in gates.items():
    Sd = daily_gate(x, gate)
    Gc["s"] = [wmax(Sd[..., GROUPS.index("citrus")], c_, f"{y-1}-06-01", f"{y-1}-11-30") for c_, y in zip(Gc.county_code, Gc.season_end_year)]; gg = Gc.dropna(subset=["s"])
    rep["s"] = [wmax(Sd.max(axis=-1), c_, d0, d1) for c_, d0, d1 in zip(rep.county_code, rep.window_start, rep.window_end)]; rr = rep.dropna(subset=["s", "ratio"])
    out[name] = {"nass": round(float(spearmanr(gg.s, gg.d_prod_obs)[0]), 3), "ufifas_concord": concord(rr.s.values, rr.ratio.values), "ufifas_by_event": {ev: round(float(spearmanr(s_.s, s_.ratio)[0]), 2) for ev, s_ in rr.groupby("event")}, "TC_auc": round(auc(Sd.max(axis=-1).ravel(), yTC), 3), "share_days_S>0.01_citrus": round(float((Sd[..., 0] > 0.01).mean()), 4)}
    print(name, out[name])
json.dump(out, open(HERE / "v3_gate_diag.json", "w"), indent=1, default=float); print("DONE")
