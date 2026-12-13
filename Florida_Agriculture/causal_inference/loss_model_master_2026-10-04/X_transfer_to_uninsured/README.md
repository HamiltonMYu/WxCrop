# X. Can the loss rate on insured land be transferred to uninsured land: a consistency test stratified by insured rate (2026-10-05)

Question: the model is built on insured units, and whether its high accuracy is enough to claim it can be applied to uninsured land.
Test: NASS county-level production covers all parcels in the whole county. If the consistency between the insurance-basis d and the county-wide production loss rate does not worsen as the insured rate of the county falls, the transfer holds. If it worsens, insured and uninsured land are not homogeneous (adverse selection or management differences).
Data: the five-state field crop exposed county-years of L (wind exposure ≥33 m/s). Insured rate = SOB insured acres ÷ NASS harvested acres (buy-up and CAT both counted, can exceed 1, and >1 means almost fully insured, harvested area >500 acres).

| Insured rate tercile (corn excluded, as corn is harvested before the storm) | n | Insured rate range | Spearman(d_RMA, d_prod) | Median κ |
|---|---|---|---|---|
| Low | 52 | 0.28–0.94 | **0.24** | 1.57 |
| Middle | 51 | 0.94–0.99 | 0.43 | 2.54 |
| High | 51 | 0.99–1.42 | **0.54** | 2.22 |

By crop: soybean low-insured-rate half 0.26 vs high-insured-rate half 0.69. Peanut 0.31 vs 0.37. Corn both halves ≤0.22 (the harvest period is outside the storm season).

## Result
Consistency worsens clearly as the insured rate falls. Even though the overall insured rate of these field crops is already close to 100%, going from 0.99 to about 0.85 drops the ranking consistency from 0.5 to 0.25. Low-insured-rate counties also have smaller samples, noisier yields and lighter losses. This is a confounder, but the direction agrees with adverse selection.
Therefore the claim that **"accurate on insured land ⇒ applicable to uninsured land" does not hold under the current evidence**, at least not unconditionally. The statement that can stand is: the loss rate model applies to insured crops. For uninsured area it can only serve as a scenario value with explicit assumptions, calibrated with NASS county-wide production (for crops where it is available). The insured rate of Florida vegetables is 3%–40%, far outside the tested range, and there is no basis for extrapolation.
