"""Final S_storm: wetness term dropped (b not beyond permutation in v1/v2, measured-only too). Fit a, gamma, theta_g, w0, rho with b=0; LOYO; then build the daily county x group series 2004-2024."""
import json, numpy as np, pandas as pd
from pathlib import Path
from scipy.optimize import minimize
from scipy.stats import spearmanr
HERE = Path(__file__).resolve().parent; M = HERE.parent
src = open(HERE / "fit_new_S_v2.py").read(); exec(src.split("out = {}; preds = {}")[0])   # panel p, unpack, eta, S_of, loss, fit, metrics, loyo
def fit_b0(df, x0=None):
    def L(params):
        q = params.copy(); q[10] = 0; return loss(q, df, "h_t", False)
    r = minimize(L, X0 if x0 is None else x0, method="L-BFGS-B", options={"maxiter": 800}); q = r.x.copy(); q[10] = 0; return q
pred = np.full(len(p), np.nan)
for yr in sorted(p.year.unique()):
    tr, te = p.year != yr, p.year == yr; q = fit_b0(p[tr]); pred[te.values] = S_of(q, p[te], "h_t")
res = {"final_loyo": metrics(p, pred)}; q = fit_b0(p); th, gamma, a, b, w0, rho = unpack(q)
res["final_params"] = {"theta": {g: round(float(th[i]), 4) for i, g in enumerate(GROUPS)}, "gamma": round(float(gamma), 3), "a_rain": round(float(a), 3), "w0_ms": round(float(w0), 2), "rho": round(float(rho), 3),
                       "r_standardization": {"mean_log1p_rmax": float(np.log1p(p.r).mean()), "sd_log1p_rmax": float(np.log1p(p.r).std())}}
st = p.w >= 18; res["final_group_ratio_storm"] = {g: round(float((pred[st & (p.group == g)] * p.liability[st & (p.group == g)]).sum() / max((p.d_w[st & (p.group == g)] * p.liability[st & (p.group == g)]).sum(), 1)), 2) for g in GROUPS}
res["by_year_storm_ratio"] = {int(y): round(float((pred[st & (p.year == y)] * p.liability[st & (p.year == y)]).sum() / max((p.d_w[st & (p.year == y)] * p.liability[st & (p.year == y)]).sum(), 1)), 2) for y in sorted(p.year.unique()) if (st & (p.year == y)).sum() > 0 and (p.d_w[st & (p.year == y)] * p.liability[st & (p.year == y)]).sum() > 1e5}
print("final LOYO", res["final_loyo"]); print("params", res["final_params"]); print("group ratio", res["final_group_ratio_storm"]); print("year ratio", res["by_year_storm_ratio"])
# ---------- daily series
z = np.load(M / "_inputs/daily_factors.npz", allow_pickle=True); dates = pd.to_datetime(z["dates"]); cs = list(z["counties"]); V = z["values"]
keep = (dates >= "2004-01-01") & (dates <= "2024-12-31"); dates = dates[keep]; w_era = np.nan_to_num(V[keep][..., 0]); rain = np.nan_to_num(V[keep][..., 1])
# HURDAT storm dose on its closest day (county p90), else ERA5 gust
S_st = pd.read_csv(M / "C_censored_rma/pilot_v2/storm_county_wind_dose.csv", dtype={"county_code": str}); S_st["county_code"] = S_st.county_code.str.zfill(3); S_st["day"] = pd.to_datetime(S_st.closest_time).dt.normalize()
w_h = np.zeros_like(w_era); didx = {d: i for i, d in enumerate(dates)}; cidx = {c: i for i, c in enumerate(cs)}
for _, r in S_st.iterrows():
    if r.day in didx and r.county_code in cidx:
        for off in (-1, 0, 1):   # storm influence spans the closest day +-1
            t = didx[r.day] + off
            if 0 <= t < len(dates): w_h[t, cidx[r.county_code]] = max(w_h[t, cidx[r.county_code]], r.w_h_p90)
w_day = np.maximum(w_h, w_era)
mu, sd = res["final_params"]["r_standardization"]["mean_log1p_rmax"], res["final_params"]["r_standardization"]["sd_log1p_rmax"]
r_t = (np.log1p(rain) - mu) / sd
ph = pd.read_csv(M / "C_censored_rma/pilot_v5/phenology_daily.csv"); doy = dates.dayofyear.values.clip(1, 365)
R = (np.maximum(w_day - w0, 0) / 15) ** rho
out = {}
for i, g in enumerate(GROUPS):
    phi = ph[g].values[doy - 1][:, None].clip(0.02, 1)
    out[g] = 1 - np.exp(-th[i] * phi ** gamma * R * np.exp(a * r_t))
np.savez_compressed(HERE / "daily_S_storm_2004_2024.npz", dates=dates.strftime("%Y-%m-%d").values, counties=np.array(cs), groups=np.array(GROUPS), S=np.stack([out[g] for g in GROUPS], axis=-1).astype("float32"), w_day=w_day.astype("float32"), r_t=r_t.astype("float32"))
# validation of the daily product: month max of daily S vs panel d_w, storm months
Sd = pd.DataFrame(index=dates)
rows = []
for i, g in enumerate(GROUPS):
    m = pd.DataFrame(out[g], index=dates, columns=cs).resample("MS").max(); m.index = m.index.strftime("%Y-%m"); mm = m.stack().rename("S_daily_max").reset_index().rename(columns={"level_0": "loss_ym", "level_1": "county_code"}); mm["group"] = g; rows.append(mm)
md = pd.concat(rows); pv = p.merge(md, on=["county_code", "loss_ym", "group"], how="left")
stv = pv.w >= 18; res["daily_product_check"] = {"storm_spearman_monthmax_daily_S_vs_d_w": round(float(spearmanr(pv.S_daily_max[stv], pv.d_w[stv], nan_policy="omit")[0]), 3), "storm_pooled_ratio": round(float((pv.S_daily_max[stv] * pv.liability[stv]).sum() / (pv.d_w[stv] * pv.liability[stv]).sum()), 3),
                               "share_days_S_gt_0.01_citrus": round(float((out["citrus"] > 0.01).mean()), 4), "max_daily_S_citrus": round(float(out["citrus"].max()), 3)}
print("daily product check", res["daily_product_check"])
# example: Irma 2017-09-10/11 and Ian 2022-09-28/29 top counties
for d0 in ("2017-09-10", "2022-09-28", "2024-10-10"):
    t = didx.get(pd.Timestamp(d0)); 
    if t is None: continue
    top = sorted(zip(cs, out["citrus"][t], out["vegetable"][t], w_day[t]), key=lambda x: -x[1])[:5]; res[f"example_{d0}"] = [(c, round(float(sc), 3), round(float(sv), 3), round(float(w), 1)) for c, sc, sv, w in top]; print(d0, res[f"example_{d0}"])
json.dump(res, open(HERE / "final_results.json", "w"), indent=1, default=float); print("DONE")
