"""External-label evaluation of storm-day wind sources inside the deployed S v2.1 (parameters fixed). Harness = AH_new_S/wind_source_check.py with the final rule (non-storm days ERA5 gust/1.3)."""
import sys
import json, itertools, numpy as np, pandas as pd
from pathlib import Path
from scipy.stats import spearmanr, rankdata
HERE = Path(__file__).resolve().parent; M = HERE.parent; AH = M / "AH_new_S"; IP = Path("/path/to/WxCrop/research/ipwt_daily/four_factor_index_2026_10_02"); AA = M / "AA_noaa_stormevents"
GROUPS = ["citrus", "cotton", "grain_oilseed", "other_fruit", "peanut", "sugarcane", "tobacco", "vegetable"]
P = json.load(open(AH / "final_results.json"))["final_params"]; th = np.array([P["theta"][g] for g in GROUPS]); gamma, a, w0, rho = P["gamma"], P["a_rain"], P["w0_ms"], P["rho"]; mu, sd = P["r_standardization"]["mean_log1p_rmax"], P["r_standardization"]["sd_log1p_rmax"]
z = np.load(IP / "daily_factors.npz", allow_pickle=True); dates = pd.to_datetime(z["dates"]); cs = list(z["counties"]); V = z["values"]
keep = (dates >= "2004-01-01") & (dates <= "2024-12-31"); dates = dates[keep]; w_era = np.nan_to_num(V[keep][..., 0]); rain = np.nan_to_num(V[keep][..., 1]); r_t = (np.log1p(rain) - mu) / sd
didx = {d: i for i, d in enumerate(dates)}; cidx = {c: i for i, c in enumerate(cs)}
def w_from_csv(df):
    w = np.zeros_like(w_era)
    for r_ in df.itertuples():
        d0 = pd.Timestamp(r_.closest_time).normalize(); c = str(r_.county_code).zfill(3)
        if c not in cidx: continue
        for off in (-1, 0, 1):
            t = didx.get(d0 + pd.Timedelta(days=off))
            if t is not None: w[t, cidx[c]] = max(w[t, cidx[c]], r_.w_h_p90)
    return w
S_h = pd.read_csv(M / "C_censored_rma/pilot_v2/storm_county_wind_dose.csv", dtype={"county_code": str}); S_h["county_code"] = S_h.county_code.str.zfill(3)
import sys
ANCH = sys.argv[1] if len(sys.argv) > 1 else "closest"; SUF = "" if ANCH == "closest" else "_" + ANCH
O = pd.read_csv(HERE / f"storm_county_wind_ofcl{SUF}.csv", dtype={"county_code": str}); O["county_code"] = O.county_code.str.zfill(3)
W = {"era5_only": w_era / 1.3, "hurdat": None}
W["hurdat"] = (lambda wh: np.where(wh > 0, wh, w_era / 1.3))(w_from_csv(S_h))
for src, df in O.groupby("source"):
    W["ofcl_" + src] = (lambda wh: np.where(wh > 0, wh, w_era / 1.3))(w_from_csv(df))
    if src.startswith("lead_"): W["strict_" + src] = (lambda wh: np.where(wh > 0, wh, w_era / 1.3))(w_from_csv(df[df.true_lead == True]))
ph = pd.read_csv(M / "C_censored_rma/pilot_v5/phenology_daily.csv"); doy = dates.dayofyear.values.clip(1, 365)
def daily(w_day):
    R = (np.maximum(w_day - w0, 0) / 15) ** rho; return np.stack([1 - np.exp(-th[i] * ph[g].values[doy - 1][:, None].clip(0.02, 1) ** gamma * R * np.exp(a * r_t)) for i, g in enumerate(GROUPS)], axis=-1)
Gc = pd.read_csv(M / "G_citrus_production_track/cross_source_d_rma_vs_d_prod.csv", dtype={"county_code": str}); Gc["county_code"] = Gc.county_code.str.zfill(3)
rep = pd.read_csv(IP / "report_labels.csv", dtype={"county_code": str}); rep["county_code"] = rep.county_code.str.zfill(3)
srcAA = open(AA / "fit_s_vs_stormevents.py").read(); nsAA = {}; exec(srcAA.split("# ---------------- detection metrics")[0].replace('HERE = Path(__file__).resolve().parent', f'HERE = Path("{AA}")'), nsAA); yTC = nsAA["labels"]["TC"].ravel()
panel = pd.read_csv(M / "AB_did_causal/panel_FL_county_group_month.csv.gz", dtype={"county_code": str}); panel["county_code"] = panel.county_code.str.zfill(3)
def auc(score, y): rk = rankdata(score); n1 = y.sum(); return float((rk[y].sum() - n1 * (n1 + 1) / 2) / (n1 * (len(score) - n1)))
def concord(x, y):
    n = a_ = 0
    for i, j in itertools.combinations(range(len(x)), 2):
        if y[i] == y[j] or x[i] == x[j]: continue
        n += 1; a_ += (y[i] > y[j]) == (x[i] > x[j])
    return round(a_ / n, 3) if n else None
def wmax(arr, c_, d0, d1):
    mm = (dates >= d0) & (dates <= d1); return float(arr[mm, cidx[c_]].max()) if c_ in cidx and mm.any() else np.nan
out = {}; per_row = {}
for name, wsrc in W.items():
    Sd = daily(wsrc)
    Gc["s"] = [wmax(Sd[..., 0], c_, f"{y-1}-06-01", f"{y-1}-11-30") for c_, y in zip(Gc.county_code, Gc.season_end_year)]; gg = Gc.dropna(subset=["s"])
    rep["s"] = [wmax(Sd.max(axis=-1), c_, d0, d1) for c_, d0, d1 in zip(rep.county_code, rep.window_start, rep.window_end)]; rr = rep.dropna(subset=["s", "ratio"])
    rows = []
    for i, g in enumerate(GROUPS):
        mth = pd.DataFrame(Sd[..., i], index=dates, columns=cs).resample("MS").max(); mth.index = mth.index.strftime("%Y-%m"); mm = mth.stack().rename("s").reset_index().rename(columns={"level_0": "loss_ym", "level_1": "county_code"}); mm["group"] = g; rows.append(mm)
    pv = panel.merge(pd.concat(rows), on=["county_code", "loss_ym", "group"], how="left"); st = pv.w >= 18
    out[name] = {"ufifas_concord": concord(rr.s.values, rr.ratio.values), "nass_spearman": round(float(spearmanr(gg.s, gg.d_prod_obs)[0]), 3), "TC_auc": round(auc(Sd.max(axis=-1).ravel(), yTC), 3),
                 "rma_storm_spearman": round(float(spearmanr(pv.s[st], pv.d_w[st], nan_policy="omit")[0]), 3), "ufifas_by_event": {ev: round(float(spearmanr(s_.s, s_.ratio)[0]), 2) for ev, s_ in rr.groupby("event")}}
    per_row[name] = (rr[["s", "ratio"]].reset_index(drop=True), gg[["s", "d_prod_obs"]].reset_index(drop=True))
    print(name, out[name], flush=True)
# bootstrap: difference to era5_only and hurdat for ufifas concordance and NASS spearman
rng = np.random.default_rng(0); boot = {}
for name in per_row:
    if name in ("era5_only",): continue
    d_c, d_n = [], []
    for _ in range(300):
        i = rng.integers(0, len(per_row[name][0]), len(per_row[name][0])); j = rng.integers(0, len(per_row[name][1]), len(per_row[name][1]))
        a_u, b_u = per_row[name][0].iloc[i], per_row["era5_only"][0].iloc[i]; a_n, b_n = per_row[name][1].iloc[j], per_row["era5_only"][1].iloc[j]
        d_c.append(concord(a_u.s.values, a_u.ratio.values) - concord(b_u.s.values, b_u.ratio.values)); d_n.append(spearmanr(a_n.s, a_n.d_prod_obs)[0] - spearmanr(b_n.s, b_n.d_prod_obs)[0])
    boot[name] = {"ufifas_concord_minus_era5_ci95": [round(float(np.percentile(d_c, 2.5)), 3), round(float(np.percentile(d_c, 97.5)), 3)], "nass_minus_era5_ci95": [round(float(np.percentile(d_n, 2.5)), 3), round(float(np.percentile(d_n, 97.5)), 3)]}
out["bootstrap_vs_era5"] = boot
# storm-county agreement with HURDAT
ag = {}; Hh = S_h.set_index(["storm_id", "county_code"]).w_h_p90; tiers = np.array([19.68, 25.9, 34.68])
for src, df in O.groupby("source"):
    s = df.set_index(["storm_id", "county_code"]).w_h_p90.reindex(Hh.index).fillna(0.0); h = Hh; m = h >= 15
    ag[src] = {"n_storms_with_track": int(df.storm_id.nunique()), "n_storm_county(HURDAT>=15)": int(m.sum()), "spearman": round(float(spearmanr(h[m], s[m])[0]), 3), "MAE_ms": round(float((h[m] - s[m]).abs().mean()), 2), "bias_ms(src-HURDAT)": round(float((s[m] - h[m]).mean()), 2),
               "H_tier_agree": round(float((np.digitize(h[m], tiers) == np.digitize(s[m], tiers)).mean()), 3), "H_tier_underestimate_by>=1": round(float((np.digitize(s[m], tiers) <= np.digitize(h[m], tiers) - 1).mean()), 3), "H_tier_overestimate_by>=1": round(float((np.digitize(s[m], tiers) >= np.digitize(h[m], tiers) + 1).mean()), 3),
               "true_lead_share": (round(float(df.drop_duplicates("storm_id").true_lead.mean()), 3) if df.true_lead.notna().any() else None)}
# strict agreement (true-lead storms only) and model-only reference
Hs = S_h.set_index(["storm_id", "county_code"])
for src, df in O[O.source.str.startswith("lead_")].groupby("source"):
    tl = set(df[df.true_lead == True].storm_id); allst = set(S_h.storm_id)
    # storms in HURDAT file: true-lead storms get the OFCL value; storms without advisory at that lead get the model value (ERA5/1.3 max over closest day +-1)
    pass
def era_storm_county():
    vals = {}
    for r_ in S_h.itertuples():
        d0 = pd.Timestamp(r_.closest_time).normalize(); c = r_.county_code
        if c not in cidx: vals[(r_.storm_id, c)] = np.nan; continue
        vals[(r_.storm_id, c)] = max(w_era[didx[d0 + pd.Timedelta(days=o)], cidx[c]] / 1.3 for o in (-1, 0, 1) if (d0 + pd.Timedelta(days=o)) in didx)
    return pd.Series(vals)
E = era_storm_county(); E.index = pd.MultiIndex.from_tuples(E.index); h = Hh; m = h >= 15; e = E.reindex(h.index).fillna(0.0)
ag["era5_gust_div1.3_reference"] = {"n_storm_county(HURDAT>=15)": int(m.sum()), "spearman": round(float(spearmanr(h[m], e[m])[0]), 3), "MAE_ms": round(float((h[m] - e[m]).abs().mean()), 2), "bias_ms(src-HURDAT)": round(float((e[m] - h[m]).mean()), 2), "H_tier_agree": round(float((np.digitize(h[m], tiers) == np.digitize(e[m], tiers)).mean()), 3), "H_tier_underestimate_by>=1": round(float((np.digitize(e[m], tiers) <= np.digitize(h[m], tiers) - 1).mean()), 3)}
for src, df in O[O.source.str.startswith("lead_")].groupby("source"):
    tl = df[df.true_lead == True]; sc = tl.set_index(["storm_id", "county_code"]).w_h_p90; ss = set(tl.storm_id)
    hh = Hh[[i[0] in ss for i in Hh.index]]; mm = hh >= 15; s_ = sc.reindex(hh.index).fillna(0.0); e_ = E.reindex(hh.index).fillna(0.0)
    ag["strict_" + src] = {"n_storms": len(ss), "n_storm_county(HURDAT>=15)": int(mm.sum()), "spearman_ofcl": round(float(spearmanr(hh[mm], s_[mm])[0]), 3), "spearman_era5": round(float(spearmanr(hh[mm], e_[mm])[0]), 3), "MAE_ofcl": round(float((hh[mm] - s_[mm]).abs().mean()), 2), "MAE_era5": round(float((hh[mm] - e_[mm]).abs().mean()), 2),
        "tier_agree_ofcl": round(float((np.digitize(hh[mm], tiers) == np.digitize(s_[mm], tiers)).mean()), 3), "tier_agree_era5": round(float((np.digitize(hh[mm], tiers) == np.digitize(e_[mm], tiers)).mean()), 3), "bias_ofcl": round(float((s_[mm] - hh[mm]).mean()), 2), "bias_era5": round(float((e_[mm] - hh[mm]).mean()), 2)}
out["agreement_with_hurdat"] = ag; print(json.dumps(ag, indent=1))
json.dump(out, open(HERE / f"eval_sources{SUF}.json", "w"), indent=1, default=float); print("DONE")
