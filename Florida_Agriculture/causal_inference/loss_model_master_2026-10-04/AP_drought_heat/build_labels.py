"""RMA drought/heat label: causes Drought, Heat, Hot Wind, Failure of Irrigation Supply; deductible inversion & censoring as C/U; county x group x month 2004-2024."""
import numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; M = HERE.parent
src = open(M / "C_censored_rma/pilot/fit_censored_damage_model.py").read(); ns = {"__name__": "x", "__file__": str(M / "C_censored_rma/pilot/fit_censored_damage_model.py")}
exec(src.split("# ----------------------------------------------------------------------------- model")[0], ns); invert_lc, LEVELS = ns["invert_lc"], ns["LEVELS"]; LC_COLS = [f"L_cov_{l:.2f}" for l in LEVELS]
u = pd.read_csv(M / "U_zero_inflated/predictions_U1_final.csv.gz", dtype={"county_code": str}, usecols=["county_code", "commodity_code", "plan_code", "group", "loss_ym", "year", "month", "commodity_year", "liability"] + LC_COLS); u["county_code"] = u.county_code.astype(int).astype(str).str.zfill(3)
ind = pd.read_csv(M / "C_censored_rma/indemnity_by_cause_loss_month.csv.gz", dtype={"county_code": str}); ind["county_code"] = ind.county_code.astype(int).astype(str).str.zfill(3)
CAUSES = ["Drought", "Heat", "Hot Wind", "Failure of Irrigation Supply"]
dh = ind[ind.cause.isin(CAUSES)].groupby(["county_code", "commodity_code", "plan_code", "loss_ym"]).indemnity_usd.sum().rename("I_dh").reset_index()
u = u.merge(dh, on=["county_code", "commodity_code", "plan_code", "loss_ym"], how="left"); u["I_dh"] = u.I_dh.fillna(0.0)
u["LC_dh"] = np.clip(u.I_dh / u.liability, 0, 1); W = u[LC_COLS].values; W = W / np.where(W.sum(1, keepdims=True) > 0, W.sum(1, keepdims=True), 1); u["d_dh"] = invert_lc(W, u.LC_dh.values)
u.to_csv(HERE / "rma_drought_heat_units.csv.gz", index=False)
cg = u.groupby(["county_code", "group", "loss_ym", "year", "month"]).apply(lambda g: pd.Series({"liability": g.liability.sum(), "I_dh": g.I_dh.sum(), "d_dh": np.average(g.d_dh, weights=g.liability), "pos": g.I_dh.sum() > 0})).reset_index(); cg.to_csv(HERE / "rma_drought_heat_county_group_month.csv.gz", index=False)
print("units", len(u), "positive", int((u.I_dh > 0).sum()), "| county x group x month", len(cg), "positive", int(cg.pos.sum()), "| $M", round(u.I_dh.sum() / 1e6, 1))
print("by cause $M:", (ind[ind.cause.isin(CAUSES) & (ind.commodity_year >= 2004)].groupby("cause").indemnity_usd.sum() / 1e6).round(1).to_dict())
print("positive county-group-months by month:", cg[cg.pos].groupby("month").size().to_dict()); print("by group $M:", (cg[cg.pos].groupby("group").I_dh.sum() / 1e6).round(1).to_dict()); print("by year $M:", (cg.groupby("year").I_dh.sum() / 1e6).round(1).to_dict())
