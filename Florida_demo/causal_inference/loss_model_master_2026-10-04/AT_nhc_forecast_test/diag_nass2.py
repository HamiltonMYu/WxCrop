src=open("eval_daily_head.py").read(); exec(src)
NM=["hurdat_daily","era5_only","strict_lead_0","strict_lead_24","strict_lead_48"]
for name in NM:
    Sd=daily(W[name]); Gc["s_"+name]=[wmax(Sd[...,0],c_,f"{y-1}-06-01",f"{y-1}-11-30") for c_,y in zip(Gc.county_code,Gc.season_end_year)]
g=Gc.dropna(subset=["s_hurdat_daily"]).copy()
for n in NM: print(n, round(spearmanr(g["s_"+n],g.d_prod_obs)[0],3))
for ref in ("strict_lead_24",):
    base=spearmanr(g["s_"+ref],g.d_prod_obs)[0]
    for y,s_ in g.groupby("season_end_year"):
        h=g["s_"+ref].copy(); h[s_.index]=g.loc[s_.index,"s_hurdat_daily"]; print(ref, y, len(s_), "gain if replaced by best-track in that season:", round(spearmanr(h,g.d_prod_obs)[0]-base,3))
pd.set_option("display.width",200)
big=g.assign(diff=(g.s_strict_lead_24-g.s_hurdat_daily)).sort_values("diff"); cols=["county_code","season_end_year","d_prod_obs","s_hurdat_daily","s_strict_lead_24","s_era5_only"]
print(big[cols].head(10).round(3).to_string())
