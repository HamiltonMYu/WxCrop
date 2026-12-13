"""Coverage-level mixture and liability by county x crop group x loss month (2026-11-17).
Replaces coverage_weights_county_year_group.csv, whose columns were stick-breaking fractions L_k / sum_{j>=k} L_j, not
shares, and which the assistant normalised as if they were shares (loss cost overstated, total 1.38x on the 1,188 H>=1
county-months). Source: the unit table U_zero_inflated/predictions_U1_final.csv.gz (county x commodity x plan x loss
month, 2004-01..2024-12, liability by coverage level). Shares are liability-weighted over the units active in the month,
so they and the liability match the panel the loss model was fitted on. Writes coverage_shares_county_group_month.csv.gz."""
import numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; M = HERE.parent
LEVELS = [0.50, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80, 0.85]; C = [f"L_cov_{l:.2f}" for l in LEVELS]
u = pd.read_csv(M / "U_zero_inflated/predictions_U1_final.csv.gz", usecols=["county_code", "group", "loss_ym", "liability"] + C)
u["county_code"] = u.county_code.astype(int).astype(str).str.zfill(3)
g = u.groupby(["county_code", "group", "loss_ym"])[["liability"] + C].sum().reset_index()
assert np.allclose(g[C].sum(1), g.liability, rtol=1e-6)
for c in C: g[c.replace("L_cov_", "share_")] = g[c] / g.liability
out = g[["county_code", "group", "loss_ym", "liability"] + [c.replace("L_cov_", "share_") for c in C]]
out = out[out.liability > 0]
out.to_csv(HERE / "coverage_shares_county_group_month.csv.gz", index=False, compression="gzip")
print("rows", len(out), "months", out.loss_ym.min(), out.loss_ym.max(), "county-groups", out.groupby(["county_code", "group"]).ngroups)
# consistency with the fitted panel
p = pd.read_csv(M / "AB_did_causal/panel_FL_county_group_month.csv.gz", dtype={"county_code": str}, usecols=["county_code", "group", "loss_ym", "liability"]); p["county_code"] = p.county_code.str.zfill(3)
j = p.merge(out[["county_code", "group", "loss_ym", "liability"]], on=["county_code", "group", "loss_ym"], how="left", suffixes=("_panel", "_tab"))
print("panel rows matched", j.liability_tab.notna().mean().round(4), "liability equal", np.isclose(j.liability_panel, j.liability_tab.fillna(-1)).mean().round(4))
