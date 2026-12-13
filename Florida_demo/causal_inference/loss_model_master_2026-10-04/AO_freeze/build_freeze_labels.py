"""RMA freeze-cause label at unit level (county x commodity x plan x loss month) with deductible inversion and censoring, mirroring C/U for the hurricane line. Causes: Freeze, Frost, Cold Wet Weather, Cold Winter."""
import numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; M = HERE.parent
src = open(M / "C_censored_rma/pilot/fit_censored_damage_model.py").read(); ns = {"__name__": "x", "__file__": str(M / "C_censored_rma/pilot/fit_censored_damage_model.py")}
exec(src.split("# ----------------------------------------------------------------------------- model")[0], ns); invert_lc, LEVELS = ns["invert_lc"], ns["LEVELS"]; LC_COLS = [f"L_cov_{l:.2f}" for l in LEVELS]
u = pd.read_csv(M / "U_zero_inflated/predictions_U1_final.csv.gz", dtype={"county_code": str}, usecols=["county_code", "commodity_code", "plan_code", "group", "loss_ym", "year", "month", "commodity_year", "liability"] + LC_COLS + ["censor_c"])
u["county_code"] = u.county_code.astype(int).astype(str).str.zfill(3)
ind = pd.read_csv(M / "C_censored_rma/indemnity_by_cause_loss_month.csv.gz", dtype={"county_code": str}); ind["county_code"] = ind.county_code.astype(int).astype(str).str.zfill(3)
fz = ind[ind.cause.isin(["Freeze", "Frost", "Cold Wet Weather", "Cold Winter"])].groupby(["county_code", "commodity_code", "plan_code", "loss_ym"]).indemnity_usd.sum().rename("I_freeze").reset_index()
u = u.merge(fz, on=["county_code", "commodity_code", "plan_code", "loss_ym"], how="left"); u["I_freeze"] = u.I_freeze.fillna(0.0)
u["LC_f"] = np.clip(u.I_freeze / u.liability, 0, 1); W = u[LC_COLS].values; W = W / np.where(W.sum(1, keepdims=True) > 0, W.sum(1, keepdims=True), 1); u["d_f"] = invert_lc(W, u.LC_f.values); u["pos_f"] = u.I_freeze > 0
u.to_csv(HERE / "rma_freeze_units.csv.gz", index=False)
cg = u.groupby(["county_code", "group", "loss_ym", "year", "month"]).apply(lambda g: pd.Series({"liability": g.liability.sum(), "I_freeze": g.I_freeze.sum(), "d_f": np.average(g.d_f, weights=g.liability), "pos": g.I_freeze.sum() > 0})).reset_index()
cg.to_csv(HERE / "rma_freeze_county_group_month.csv.gz", index=False)
print("units", len(u), "positive freeze units", int(u.pos_f.sum()), "| county x group x month", len(cg), "positive", int(cg.pos.sum()), "| freeze $M total", round(u.I_freeze.sum() / 1e6, 1))
print("positive county-group-months by month:", cg[cg.pos].groupby("month").size().to_dict()); print("by group:", cg[cg.pos].groupby("group").size().to_dict())
print("share of freeze $ in Nov-Mar:", round(float(u[u.month.isin([11, 12, 1, 2, 3])].I_freeze.sum() / u.I_freeze.sum()), 3))
