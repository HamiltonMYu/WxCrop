"""Regenerates Fz_calibration_table_v6.csv from panel_prism_winter.csv.gz (the insured winter panel the freeze line is fitted on).
Fz = F^2 exp(c z_TCC) per row, maximum over the rows of a county-month, bins at the p50/p75/p90/p97 of the county-months with F > 0 (the exposed sample, 2,258 of 4,287),
tier thresholds are the square roots of p50/p90/p97 (Fz_C, degrees-C equivalent): 1.3 / 4.8 / 6.2. c is read from fit_freeze_layer.json (params.tcc_coef, written by build_prism_product.py), so a refit needs no manual sync. Usage: python Fz_calibration_table_v6.py [c_tcc to override]"""
import sys, json, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; c = float(sys.argv[1]) if len(sys.argv) > 1 else float(json.load(open(HERE / "fit_freeze_layer.json"))["params"]["tcc_coef"]); print("c_tcc =", c)
w = pd.read_csv(HERE / "panel_prism_winter.csv.gz", dtype={"county_code": str}); w["Fz"] = w.F ** 2 * np.exp(c * w.z_TCC)
cm = w.groupby(["county_code", "loss_ym"]).agg(F=("F", "max"), Fz=("Fz", "max"), pos=("pos", "max"), I=("I_freeze", "sum")).reset_index(); cm["big"] = cm.I > 1e5
qs = cm[cm.F > 0].Fz.quantile([0.5, 0.75, 0.9, 0.97]).values; cm["bin"] = pd.cut(cm.Fz, [-1e-9, 1e-9] + list(qs) + [1e9])
t = cm.groupby("bin", observed=True).agg(n=("pos", "size"), p_claim=("pos", "mean"), p_big=("big", "mean")).round(3)
t.reset_index().assign(bin=lambda d: d.bin.astype(str)).to_csv(HERE / "Fz_calibration_table_v6.csv", index=False)
print("Fz_C thresholds (p50, p90, p97):", np.sqrt(qs[[0, 2, 3]]).round(2)); print(t)
