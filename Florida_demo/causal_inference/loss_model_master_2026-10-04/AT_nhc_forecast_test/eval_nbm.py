"""NHC OFCL forecast vs model-only NBM forecast (gust/1.3) for 2021-2024 storms, same lead anchor; plus ERA5 analysis and best track references."""
import json
src = open("eval_daily_head.py").read().split("out = {}; per_row = {}")[0]; exec(src)
N = pd.read_csv(HERE / "daily_wind_nbm.csv", dtype={"county_code": str}); N["county_code"] = N.county_code.str.zfill(3); N["day"] = pd.to_datetime(N.day)
storms = set(N.storm_id); Dh = D[(D.source == "hurdat") & D.storm_id.isin(storms)]
def over(df, wcol="w_p90"):
    w = w_era / 1.3; w = w.copy()
    for r_ in df.itertuples():
        t = didx.get(r_.day); c = cidx.get(r_.county_code)
        if t is not None and c is not None: w[t, c] = getattr(r_, wcol)
    return w
def w_nbm(L):
    df = N[N.lead == L]; return over(df)
def w_ofcl_strict(L):
    df = D[(D.source == f"lead_{L}") & D.storm_id.isin(storms) & (D.true_lead == True)]
    # OFCL days only where the forecast itself puts >=10 m/s in Florida (as deployed); other days ERA5/1.3
    return over(df)
srcs = {"era5_analysis": w_era / 1.3, "best_track": over(Dh)}
for L in (0, 24, 48, 72, 96, 120): srcs[f"nbm_{L}"] = w_nbm(L); srcs[f"ofcl_{L}"] = w_ofcl_strict(L)
out = {}
for name, wsrc in srcs.items():
    Sd = daily(wsrc)
    rep["s"] = [wmax(Sd.max(axis=-1), c_, d0, d1) for c_, d0, d1 in zip(rep.county_code, rep.window_start, rep.window_end)]; rr = rep.dropna(subset=["s", "ratio"])
    out[name] = {"ufifas_concord": concord(rr.s.values, rr.ratio.values), "by_event": {ev: round(float(spearmanr(s_.s, s_.ratio)[0]), 2) for ev, s_ in rr.groupby("event")}, "TC_auc_all_days": round(auc(Sd.max(axis=-1).ravel(), yTC), 3)}
    print(name, out[name], flush=True)
# storm-county agreement with best track
tiers = np.array([19.68, 25.9, 34.68]); Hd = Dh.groupby(["storm_id", "county_code"]).w_p90.max(); ag = {}
E = pd.Series({(sid, c): max((w_era[didx[d], cidx[c]] / 1.3 for d in g.day if d in didx), default=0.0) for (sid, c), g in Dh.groupby(["storm_id", "county_code"]) if c in cidx})
def met(h, x):
    m = h >= 15; return {"n": int(m.sum()), "spearman": round(float(spearmanr(h[m], x[m])[0]), 3), "MAE": round(float((h[m] - x[m]).abs().mean()), 2), "bias": round(float((x[m] - h[m]).mean()), 2), "tier_agree": round(float((np.digitize(h[m], tiers) == np.digitize(x[m], tiers)).mean()), 3), "tier_under": round(float((np.digitize(x[m], tiers) <= np.digitize(h[m], tiers) - 1).mean()), 3)}
for L in (0, 24, 48, 72, 96, 120):
    o = D[(D.source == f"lead_{L}") & D.storm_id.isin(storms) & (D.true_lead == True)]; ss = set(o.storm_id)
    n = N[(N.lead == L) & N.storm_id.isin(ss)]; h = Hd[[i[0] in ss for i in Hd.index]]
    ag[f"lead_{L}"] = {"storms": sorted(ss), "ofcl": met(h, o.groupby(["storm_id", "county_code"]).w_p90.max().reindex(h.index).fillna(0.0)), "nbm_gust_div1.3": met(h, n.groupby(["storm_id", "county_code"]).w_p90.max().reindex(h.index).fillna(0.0)), "era5_analysis": met(h, E.reindex(h.index).fillna(0.0))}
out["agreement_with_best_track"] = ag; print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk != "storms"} | {"storms": len(v["storms"])} for k, v in ag.items()}, indent=1))
json.dump(out, open(HERE / "eval_nbm.json", "w"), indent=1, default=float); print("DONE")
