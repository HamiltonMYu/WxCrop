"""RMA SOB by type/practice/unit -> Florida non-irrigated liability share by county x commodity x year, and all-cause indemnity by practice (irrigated vs non-irrigated) for field crops."""
import zipfile, io, glob, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent
rows = []
for f in sorted(glob.glob(str(HERE / "sobtpu/sobtpu_*.zip"))):
    zf = zipfile.ZipFile(f); raw = zf.read(zf.namelist()[0]).decode("latin-1").replace("\r\n", "\n").replace("\r", "\n")
    for line in raw.split("\n"):
        if "|FL|" not in line: continue
        p = line.split("|")
        if len(p) < 25: continue
        rows.append(p[:27])
cols = ["year", "state_code", "state", "st", "county_code", "county", "commodity_code", "commodity", "plan_code", "plan", "cov_cat", "cov_level", "del_type", "type_code", "type", "practice_code", "practice", "unit_code", "unit", "policies", "unit_meas", "quantity", "endorsed", "liability", "premium", "subsidy", "indemnity"][:27]
df = pd.DataFrame(rows, columns=cols[:len(rows[0])]) if rows else None
print("FL rows", len(df), "years", df.year.min(), "-", df.year.max()); print("practice values:", df.practice.str.strip().value_counts().head(8).to_dict())
for c in ("liability", "indemnity", "quantity"): df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0)
df["county_code"] = df.county_code.str.zfill(3); df["year"] = df.year.astype(int); pr = df.practice.str.strip().str.lower()
df["pclass"] = np.where(pr.str.contains("non-irrigated|nonirrigated|non irrigated"), "nonirr", np.where(pr.str.contains("irrigated"), "irr", "unspecified"))
g = df.groupby(["county_code", "commodity_code", "year", "pclass"]).agg(L=("liability", "sum"), I=("indemnity", "sum")).unstack("pclass").fillna(0); g.columns = [f"{a}_{b}" for a, b in g.columns]; g = g.reset_index()
Ltot = g[[c for c in g.columns if c.startswith("L_")]].sum(axis=1); g["nonirr_share"] = g.get("L_nonirr", 0) / Ltot.replace(0, np.nan); g["spec_share"] = (g.get("L_nonirr", 0) + g.get("L_irr", 0)) / Ltot.replace(0, np.nan)
g["lc_nonirr"] = g.get("I_nonirr", 0) / g.get("L_nonirr", np.nan).replace(0, np.nan); g["lc_irr"] = g.get("I_irr", 0) / g.get("L_irr", np.nan).replace(0, np.nan)
g.to_csv(HERE / "rma_practice_by_county_commodity_year.csv.gz", index=False)
names = df.drop_duplicates("commodity_code").set_index("commodity_code").commodity.str.strip()
fc = g[g.commodity_code.isin([c for c, n in names.items() if any(k in n.upper() for k in ("PEANUT", "COTTON", "CORN", "SOYBEAN", "TOBACCO"))])]
print("field-crop county-years with specified practice share >= 0.8:", round(float((fc.spec_share >= 0.8).mean()), 2), "| non-irrigated liability share: median %.2f" % fc.nonirr_share.median())
ok = fc[(fc.spec_share >= 0.8) & (fc.get("L_nonirr", 0) > 1e5) & (fc.get("L_irr", 0) > 1e5)]; print("county-years with both practices insured (>$100k each):", len(ok), "| liability-weighted loss cost non-irrigated %.3f vs irrigated %.3f" % ((ok.I_nonirr.sum() / ok.L_nonirr.sum()), (ok.I_irr.sum() / ok.L_irr.sum())))
print("by commodity (median nonirr share):", {names[c]: round(float(s), 2) for c, s in fc.groupby("commodity_code").nonirr_share.median().items()})
