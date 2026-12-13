import pandas as pd, numpy as np, io, re
def rdb(p):
    lines=[l for l in open(p) if not l.startswith("#")]; df=pd.read_csv(io.StringIO("".join(lines)), sep="\t", dtype=str); return df.iloc[1:]
s=rdb("sites_expanded.rdb")[["site_no","station_nm","county_cd","alt_va","nat_aqfr_cd","aqfr_cd","aqfr_type_cd","well_depth_va"]]
s["well_depth_ft"]=pd.to_numeric(s.well_depth_va, errors="coerce")
# multi-block parse
blocks=[]; cur=[]
for l in open("dv_626.rdb"):
    if l.startswith("#"): continue
    if l.startswith("agency_cd"):
        if cur: blocks.append(cur)
        cur=[l]
    else: cur.append(l)
if cur: blocks.append(cur)
recs=[]
for b in blocks:
    df=pd.read_csv(io.StringIO("".join(b)), sep="\t", dtype=str).iloc[1:]
    vc=[c for c in df.columns if re.search(r"_6261[01]_00003$",c)] or [c for c in df.columns if re.search(r"_6261[01]_0000[12]$",c)]
    if not vc: continue
    v=pd.to_numeric(df[vc[0]], errors="coerce")
    recs.append(pd.DataFrame({"site_no":df.site_no.values,"date":df.datetime.values,"level_ft":v.values}))
d=pd.concat(recs, ignore_index=True).dropna(subset=["level_ft"]); d["date"]=pd.to_datetime(d.date, errors="coerce"); d=d.dropna(subset=["date"])
print("daily rows", len(d), "sites", d.site_no.nunique(), d.date.min().date(), d.date.max().date())
d=d.merge(s[["site_no","county_cd","nat_aqfr_cd","well_depth_ft","alt_va"]], on="site_no", how="left")
d["alt_ft"]=pd.to_numeric(d.alt_va, errors="coerce"); d["depth_bls_ft"]=d.alt_ft-d.level_ft
shallow=d[d.nat_aqfr_cd.isin(["S100SURFCL","N400BISCYN"]) | (d.well_depth_ft<=50)]
print("shallow-aquifer sites", shallow.site_no.nunique(), "rows", len(shallow)); print("by county (sites):", shallow.groupby("county_cd").site_no.nunique().sort_values(ascending=False).head(25).to_dict())
print("median depth below land surface (ft) shallow sites:", shallow.groupby("site_no").depth_bls_ft.median().describe().round(1).to_dict())
shallow.to_parquet("shallow_wells_daily.parquet") if False else shallow.to_csv("shallow_wells_daily.csv.gz", index=False)
# per-site monthly max level (highest water table) and anomaly by site x calendar month
shallow["ym"]=shallow.date.dt.to_period("M").astype(str); shallow["mon"]=shallow.date.dt.month
sm=shallow.groupby(["site_no","county_cd","ym","mon"]).agg(lvl_max=("level_ft","max"), lvl_mean=("level_ft","mean"), n=("level_ft","size")).reset_index(); sm=sm[sm.n>=20]
clim=sm.groupby(["site_no","mon"]).lvl_max.agg(["mean","std","count"]).reset_index(); sm=sm.merge(clim, on=["site_no","mon"]); sm=sm[sm["count"]>=8]
sm["z_max"]=(sm.lvl_max-sm["mean"])/sm["std"].replace(0,np.nan); sm["anom_ft"]=sm.lvl_max-sm["mean"]
cm=sm.groupby(["county_cd","ym"]).agg(wt_z=("z_max","mean"), wt_anom_ft=("anom_ft","mean"), n_sites=("site_no","nunique")).reset_index()
cm=cm[cm.n_sites>=2]; cm.to_csv("county_month_well_anomaly.csv", index=False)
print("county-months with >=2 shallow sites:", len(cm), "counties:", cm.county_cd.nunique(), sorted(cm.county_cd.unique()))
flag=[("099","2004-08"),("051","2021-10"),("051","2020-10"),("051","2021-04"),("051","2011-10"),("051","2020-11"),("051","2019-12"),("099","2008-02"),("051","2022-04"),("099","2021-10"),("051","2012-02"),("099","2007-09"),("099","2018-05"),("021","2020-11"),("051","2006-08")]
f=pd.DataFrame(flag, columns=["county_cd","ym"]).merge(cm, on=["county_cd","ym"], how="left"); print("\nflagged county-months:\n", f.round(2).to_string())
print("\nclimatology of wt_z by county (p90):", cm.groupby("county_cd").wt_z.quantile(0.9).round(2).to_dict())
