#!/usr/bin/env python3
import glob, json, hashlib, re
from pathlib import Path
import pandas as pd
HERE = Path(__file__).resolve().parent
PAT = {"TAP": r"TREE ASSISTANCE", "NAP": r"NON-?INSURED|NAP ", "WHIP": r"WILDFIRES AND HURRICANES|WHIP", "ERP": r"EM(E)?RG(E)?NCY RELIEF|EMGNCY RELIEF", "ELAP": r"EMERG ASSIST LIVESTOCK|ELAP"}
rows, prov = [], {}
for f in sorted(glob.glob(str(HERE / "sources/*.xlsx"))):
    try:
        d = pd.read_excel(f, dtype=str)
    except Exception as e:
        prov[Path(f).name] = {"error": str(e)[:200], "bytes": Path(f).stat().st_size}; continue
    d.columns = [c.strip() for c in d.columns]
    fl = d[d["State FSA Name"].str.strip().str.upper() == "FLORIDA"].copy()
    fl["amount"] = pd.to_numeric(fl["Disbursement Amount"].str.replace(",", ""), errors="coerce")
    fl["desc"] = fl["Accounting Program Description"].str.upper().str.strip()
    fl["program"] = None
    for k, p in PAT.items(): fl.loc[fl.program.isna() & fl.desc.str.contains(p, regex=True, na=False), "program"] = k
    fl = fl[fl.program.notna()]
    fl["fiscal_file"] = Path(f).stem
    rows.append(fl[["fiscal_file", "County FSA Code", "County FSA Name", "program", "Accounting Program Code", "Accounting Program Description", "Accounting Program Year", "Payment Date", "amount"]])
    prov[Path(f).name] = {"bytes": Path(f).stat().st_size, "sha256": hashlib.sha256(Path(f).read_bytes()).hexdigest(), "rows_total": int(len(d)), "rows_florida": int((d["State FSA Name"].str.strip().str.upper() == "FLORIDA").sum()), "rows_florida_disaster_programs": int(len(fl))}
R = pd.concat(rows, ignore_index=True)
R.to_csv(HERE / "fl_disaster_program_payments_recipient_level.csv.gz", index=False, compression="gzip")
agg = R.groupby(["program", "County FSA Code", "County FSA Name", "Accounting Program Year"]).agg(payments=("amount", "size"), usd=("amount", "sum")).reset_index()
agg.to_csv(HERE / "fl_disaster_program_payments_by_county_programyear.csv", index=False)
summ = {"files": prov, "programs_usd_by_program_year": {p: g.groupby("Accounting Program Year").usd.sum().round(0).to_dict() for p, g in agg.groupby("program")}}
json.dump(summ, open(HERE / "aggregate_summary.json", "w"), indent=2, default=str)
print(json.dumps(summ["programs_usd_by_program_year"], indent=1, default=str))
