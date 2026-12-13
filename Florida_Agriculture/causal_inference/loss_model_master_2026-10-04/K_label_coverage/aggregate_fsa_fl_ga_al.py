#!/usr/bin/env python3
"""All FSA disaster-related programs for FL, GA, AL from the cached payment files, by state x county x program x program year."""
import glob, json, re
from pathlib import Path
import pandas as pd
HERE = Path(__file__).resolve().parent; SRC = HERE.parent / "E_multisource/fsa_payments/sources"
PAT = {"TAP": r"TREE ASSISTANCE", "NAP": r"NON-?INSURED|NAP ", "WHIP": r"WILDFIRES AND HURRICANES|WHIP", "ERP": r"EM(E)?RG(E)?NCY RELIEF|EMGNCY RELIEF", "SDRP": r"SUPP(LEMENTAL)? DISASTER RELIEF|SDRP",
       "ELAP": r"EMERG ASSIST LIVESTOCK|ELAP", "LFP": r"LIVESTOCK FORAGE", "LIP": r"LIVESTOCK INDEMNITY", "ECP": r"EMERGENCY CONSERVATION|^ECP", "EFRP": r"EMERGENCY FOREST", "ERP_other_ERFMCFSOF": r"^ERFMCFSOF"}
rows = []; prov = {}
for f in sorted(glob.glob(str(SRC / "*.xlsx"))):
    d = pd.read_excel(f, dtype=str); d.columns = [c.strip() for c in d.columns]
    d["st"] = d["State FSA Name"].str.strip().str.upper(); d = d[d.st.isin(["FLORIDA", "GEORGIA", "ALABAMA"])].copy()
    d["amount"] = pd.to_numeric(d["Disbursement Amount"].str.replace(",", ""), errors="coerce"); d["desc"] = d["Accounting Program Description"].str.upper().str.strip(); d["program"] = None
    for k, p in PAT.items(): d.loc[d.program.isna() & d.desc.str.contains(p, regex=True, na=False), "program"] = k
    prov[Path(f).name] = {"rows_3states": int(len(d)), "matched": int(d.program.notna().sum()), "top_unmatched_desc": d[d.program.isna()].groupby("desc").amount.sum().sort_values(ascending=False).head(8).round(0).to_dict()}
    d = d[d.program.notna()]; rows.append(d[["st", "County FSA Name", "program", "Accounting Program Description", "Accounting Program Year", "Payment Date", "amount"]].assign(file=Path(f).stem))
R = pd.concat(rows); R["county"] = R["County FSA Name"].str.split(",").str[0].str.strip(); R["py"] = pd.to_numeric(R["Accounting Program Year"], errors="coerce")
R.to_csv(HERE / "fsa_fl_ga_al_recipient_level.csv.gz", index=False, compression="gzip")
A = R.groupby(["st", "county", "program", "py"]).agg(payments=("amount", "size"), usd=("amount", "sum")).reset_index(); A.to_csv(HERE / "fsa_fl_ga_al_by_county_program_year.csv", index=False)
S = R.groupby(["st", "program", "py"]).amount.sum().unstack("program").fillna(0).div(1e6).round(1)
json.dump(prov, open(HERE / "fsa_aggregate_provenance.json", "w"), indent=2, default=str)
print(S.loc[(slice(None), slice(2016, 2025)), :].to_string())
