# M. Definition conversion factor κ = d_RMA / d_prod (2026-10-04)

Source: the units with positive payment and d_prod > 0.05 in the two cross-source tables G (citrus county × season) and L (five-state field crop county × year), with a cluster bootstrap of 2,000 draws by event year (× state). `bootstrap_ratio.py` → `kappa_summary.json`.

| Subset | n | Clusters | Median κ | 95% interval | Liability-weighted geometric mean |
|---|---|---|---|---|---|
| Citrus (G) | 58 | 7 | 1.46 | 1.23–1.94 | 1.63 |
| Field crops (L) | 210 | 23 | 1.79 | 1.35–2.17 | 1.89 |
| **Combined** | 268 | 30 | **1.65** | **1.36–2.00** | 1.77 |

By crop: cotton 1.71 (1.37–1.91), soybean 1.80, corn 1.29 (interval contains 1), peanut 3.24 (3.0–4.9).
By wind exposure: 33–40 m/s 1.62, 40–50 1.86, above 50 2.08, so κ rises slightly with wind.

## Recommendation
The product uses **κ = 1.65, interval 1.36–2.00**: d_prod = d_RMA / κ. Both definitions are output together, κ is used only for the county-level loss rate given by the censored RMA model, and it is defined only on units with loss.
The 3.2 for peanut shows that peanut insurance payments amplify yield loss far more than other crops, so a per-crop κ is more suitable than the global κ. But the intervals for crops other than citrus and peanut roughly overlap, so the global value is used first and per-crop values serve as a sensitivity check.

## Notes
- κ is not all of "insurance ≠ loss": it corrects the scale of the loss rate and not the coverage rate (insured rate see K).
- The denominator of κ is the NASS county yield or production anomaly, which already includes other shocks of the same year. The numerator is the d inverted from the deductible, which is undefined on zero-payment units.
- The interval width of 30 clusters (±0.3) is the precision that can be claimed now.
