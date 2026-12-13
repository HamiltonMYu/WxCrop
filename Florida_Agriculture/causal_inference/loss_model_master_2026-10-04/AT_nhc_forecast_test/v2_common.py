"""Shared loader for the v2 evaluation of the NHC-forecast test. Same harness as eval_daily.py (storm-day county wind replaces ERA5 gust/1.3 on the days a source has a storm field),
but every input is read from this repository (WxCrop) and the parameter set is selectable:
  params="deployed"  -> AH_new_S/final_results.json["final_params"] + C_censored_rma/pilot_v5/phenology_daily.csv (what the product serves since the AU refit, 2026-10-19)
  params="pre_AU"    -> final_results.json["final_params_v21_pre_AU"] + AU_phi0_adoption/pre_phi0_backup/pilot_v5/phenology_daily.csv (what eval_daily.py used on 2026-10-11)"""
import json, itertools
from pathlib import Path
import numpy as np, pandas as pd
from scipy.stats import spearmanr, rankdata
HERE = Path(__file__).resolve().parent; M = HERE.parent; AH = M / "AH_new_S"; IP = M / "_inputs"; AA = M / "AA_noaa_stormevents"
GROUPS = ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]
LEADS = [0, 24, 48, 72, 96, 120]
H_TIERS = np.array([1.0, 2.0, 4.0])   # deployed: Agents/County_Daily_Index.py, "tiers": {"elevated": 1.0, "likely": 2.0, "severe": 4.0}; baseline below 1
TIER_NAMES = ["elevated", "likely", "severe"]

def load(params="deployed"):
    C = {}
    fr = json.load(open(AH / "final_results.json")); P = fr["final_params"] if params == "deployed" else fr["final_params_v21_pre_AU"]
    ph_path = (M / "C_censored_rma/pilot_v5/phenology_daily.csv") if params == "deployed" else (M / "AU_phi0_adoption/pre_phi0_backup/pilot_v5/phenology_daily.csv")
    C["P"] = P; C["th"] = np.array([P["theta"][g] for g in GROUPS]); C["gamma"], C["a"], C["w0"], C["rho"] = P["gamma"], P["a_rain"], P["w0_ms"], P["rho"]
    mu, sd = P["r_standardization"]["mean_log1p_rmax"], P["r_standardization"]["sd_log1p_rmax"]
    z = np.load(IP / "daily_factors.npz", allow_pickle=True); dates = pd.to_datetime(z["dates"]); cs = [str(c) for c in z["counties"]]; V = z["values"]
    keep = (dates >= "2004-01-01") & (dates <= "2024-12-31"); dates = dates[keep]; C["dates"] = dates; C["cs"] = cs
    C["w_era"] = np.nan_to_num(V[keep][..., 0]); rain = np.nan_to_num(V[keep][..., 1]); C["r_t"] = (np.log1p(rain) - mu) / sd
    C["didx"] = {d: i for i, d in enumerate(dates)}; C["cidx"] = {c: i for i, c in enumerate(cs)}
    D = pd.read_csv(HERE / "daily_wind.csv", dtype={"county_code": str}); D["county_code"] = D.county_code.str.zfill(3); D["day"] = pd.to_datetime(D.day); C["D"] = D
    C["ph"] = pd.read_csv(ph_path); C["doy"] = dates.dayofyear.values.clip(1, 365); C["ph_path"] = str(ph_path.relative_to(M)); C["params"] = params
    return C

def w_daily(C, df, col="w_p90"):
    """County daily wind of a source: the storm-field county p90 where the source has a row, ERA5 gust/1.3 elsewhere (the rule of eval_daily.py)."""
    w = np.full_like(C["w_era"], np.nan); didx, cidx = C["didx"], C["cidx"]
    t = df.day.map(didx); c = df.county_code.map(cidx); ok = t.notna() & c.notna(); t = t[ok].astype(int).values; c = c[ok].astype(int).values; v = df.loc[ok, col].values.astype(float)
    order = np.argsort(v); w[t[order], c[order]] = v[order]   # ascending write = maximum where two storms share a county-day
    return np.where(np.isfinite(w), w, C["w_era"] / 1.3)

def H_daily(C, w_day): return (np.maximum(w_day - C["w0"], 0) / 15) ** C["rho"] * np.exp(C["a"] * C["r_t"])
def S_daily(C, w_day):
    H = H_daily(C, w_day); return np.stack([1 - np.exp(-C["th"][i] * C["ph"][g].values[C["doy"] - 1][:, None].clip(0.02, 1) ** C["gamma"] * H) for i, g in enumerate(GROUPS)], axis=-1)

def auc(score, y): rk = rankdata(score); n1 = y.sum(); return float((rk[y].sum() - n1 * (n1 + 1) / 2) / (n1 * (len(score) - n1)))
def concord(x, y):
    n = a_ = 0
    for i, j in itertools.combinations(range(len(x)), 2):
        if y[i] == y[j] or x[i] == x[j]: continue
        n += 1; a_ += (y[i] > y[j]) == (x[i] > x[j])
    return round(a_ / n, 3) if n else None

def load_labels(C):
    L = {}
    Gc = pd.read_csv(M / "G_citrus_production_track/cross_source_d_rma_vs_d_prod.csv", dtype={"county_code": str}); Gc["county_code"] = Gc.county_code.str.zfill(3); L["Gc"] = Gc
    rep = pd.read_csv(IP / "report_labels.csv", dtype={"county_code": str}); rep["county_code"] = rep.county_code.str.zfill(3); L["rep"] = rep
    srcAA = open(AA / "fit_s_vs_stormevents.py").read(); nsAA = {}
    exec(srcAA.split("# ---------------- detection metrics")[0].replace('HERE = Path(__file__).resolve().parent', f'HERE = Path("{AA}")'), nsAA); L["yTC"] = nsAA["labels"]["TC"].ravel()
    panel = pd.read_csv(M / "AB_did_causal/panel_FL_county_group_month.csv.gz", dtype={"county_code": str}); panel["county_code"] = panel.county_code.str.zfill(3); L["panel"] = panel
    return L

def external(C, L, Sd):
    """The four v1 external-label metrics for a daily S array [T, county, group]."""
    dates, cs, cidx = C["dates"], C["cs"], C["cidx"]
    def wmax(arr, c_, d0, d1):
        mm = (dates >= d0) & (dates <= d1); return float(arr[mm, cidx[c_]].max()) if c_ in cidx and mm.any() else np.nan
    Gc, rep, panel = L["Gc"].copy(), L["rep"].copy(), L["panel"]
    Gc["s"] = [wmax(Sd[..., 0], c_, f"{y-1}-06-01", f"{y-1}-11-30") for c_, y in zip(Gc.county_code, Gc.season_end_year)]; gg = Gc.dropna(subset=["s"])
    rep["s"] = [wmax(Sd.max(axis=-1), c_, d0, d1) for c_, d0, d1 in zip(rep.county_code, rep.window_start, rep.window_end)]; rr = rep.dropna(subset=["s", "ratio"])
    rows = []
    for i, g in enumerate(GROUPS):
        mth = pd.DataFrame(Sd[..., i], index=dates, columns=cs).resample("MS").max(); mth.index = mth.index.strftime("%Y-%m"); mm = mth.stack().rename("s").reset_index().rename(columns={"level_0": "loss_ym", "level_1": "county_code"}); mm["group"] = g; rows.append(mm)
    pv = panel.merge(pd.concat(rows), on=["county_code", "loss_ym", "group"], how="left"); st = pv.w >= 18
    return {"ufifas_concord": concord(rr.s.values, rr.ratio.values), "nass_spearman": round(float(spearmanr(gg.s, gg.d_prod_obs)[0]), 3), "TC_auc": round(auc(Sd.max(axis=-1).ravel(), L["yTC"]), 3),
            "rma_storm_spearman": round(float(spearmanr(pv.s[st], pv.d_w[st], nan_policy="omit")[0]), 3), "n_ufifas": int(len(rr)), "n_nass": int(len(gg)), "n_rma_storm_rows": int(st.sum())}

def sources(C):
    """All v1 wind sources as daily county arrays."""
    D = C["D"]; W = {"era5_only": C["w_era"] / 1.3}
    for src, df in D.groupby("source"):
        W["hurdat_daily" if src == "hurdat" else "ofcl_" + src] = w_daily(C, df)
        if src.startswith("lead_"): W["strict_" + src] = w_daily(C, df[df.true_lead == True])
    return W
