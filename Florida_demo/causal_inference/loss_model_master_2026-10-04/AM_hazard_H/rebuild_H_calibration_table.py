"""Tier frequency table of H (Fig. 2e of the manuscript, tier statements of the assistant) from the current daily H table, without refitting anything: the last block of
build_v21_products.py on its own. County-months with insurance records, grouped by the largest daily H of the month. Writes H_calibration_table_v21.csv (2026-12-09)."""
import numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; M = HERE.parent; AH = M / "AH_new_S"
zh = np.load(AH / "daily_H_hazard_2004_2024.npz", allow_pickle=True); dn = pd.to_datetime(zh["dates"]); cs = list(zh["counties"]); H = zh["H"].astype(float)
Hm = pd.DataFrame(H, index=dn, columns=cs).resample("MS").max(); Hm.index = Hm.index.strftime("%Y-%m"); hm = Hm.stack().rename("H").reset_index().rename(columns={"level_0": "loss_ym", "level_1": "county_code"})
u = pd.read_csv(M / "Y_tail_fix/predictions.csv.gz", dtype={"county_code": str}); u["county_code"] = u.county_code.astype(int).astype(str).str.zfill(3); u["obs"] = u.LC * u.liability
cm = u.groupby(["county_code", "loss_ym"]).agg(obs=("obs", "sum"), d=("d_obs", lambda s: np.average(s, weights=u.loc[s.index, "liability"])), w=("w_h_p90", "first")).reset_index().merge(hm, on=["county_code", "loss_ym"])
bins = [0, 0.1, 0.25, 0.5, 1.0, 2.0, 4.0, 100]; cm["bin"] = pd.cut(cm.H, bins, right=False)
tab = cm.groupby("bin", observed=True).agg(n=("obs", "size"), p_claim=("obs", lambda s: (s > 0).mean()), p_claim_gt100k=("obs", lambda s: (s > 1e5).mean()), mean_d=("d", "mean"), mean_wind=("w", "mean")).round(3); print(tab.to_string())
tab.reset_index().assign(bin=lambda d: d.bin.astype(str)).to_csv(HERE / "H_calibration_table_v21.csv", index=False)
base = cm[cm.H < 1]; print("baseline tier (H < 1): n", len(base), "share with insured loss", round(float((base.obs > 0).mean()), 3))
