src=open("eval_sources.py").read().split("out = {}; per_row = {}")[0]
exec(src)
res={}
NM=["hurdat","era5_only","ofcl_analysis","strict_lead_0","strict_lead_24","strict_lead_72"]
for name in NM:
    Sd=daily(W[name]); Gc["s_"+name]=[wmax(Sd[...,0],c_,f"{y-1}-06-01",f"{y-1}-11-30") for c_,y in zip(Gc.county_code,Gc.season_end_year)]
g=Gc.dropna(subset=["s_hurdat"]).copy(); print(len(g))
for n in NM: print(n, round(spearmanr(g["s_"+n],g.d_prod_obs)[0],3))
# which seasons drive the lead_0 vs analysis gap: replace one season at a time
base=spearmanr(g.s_strict_lead_24,g.d_prod_obs)[0]
for y,s_ in g.groupby("season_end_year"):
    h=g.s_strict_lead_24.copy(); h[s_.index]=g.loc[s_.index,"s_hurdat"]; print(y, len(s_), "lead0->analysis for that season: ", round(spearmanr(h,g.d_prod_obs)[0]-base,3))
big=g.assign(diff=(g.s_strict_lead_24-g.s_hurdat)).sort_values("diff"); print(big[["county_code","season_end_year","d_prod_obs","s_hurdat","s_strict_lead_0","s_strict_lead_24","s_era5_only"]].head(8).round(3).to_string()); print(big[["county_code","season_end_year","d_prod_obs","s_hurdat","s_strict_lead_0","s_strict_lead_24","s_era5_only"]].tail(5).round(3).to_string())
