# AW. Hurricane DiD with H tier as the treatment (2026-10-22)

`policy.json` is written first (treatment T_H = 1[H ≥ 2], tier groups, acceptance rule), `run_did_H.py` → `did_H_results.json`. Florida county × crop group × month panel (24,053 rows, same as AM), two-way fixed effects for county × group and month, clustered by year (21), weighted by liability. The nine-state panel has no county-month rainfall, so H cannot be computed there, and only Florida is used.

| Quantity | Result |
|---|---|
| Treated county-months T_H (H ≥ 2) | 760, of which 650 also satisfy wind ≥25 m/s (old treatment 664) |
| ATT (d_w) | **+0.165 [0.120, 0.210]** |
| Old treatment T (wind ≥25) on the same sample | +0.160 [0.099, 0.221] |
| Event study L−3 / L−2 / L−1 | −0.016 / −0.002 / +0.009, intervals all contain zero |
| Event study L0 / L+1 / L+2 / L+3 | +0.166 / −0.026 / −0.002 / +0.007 |
| Exposure tiers (reference H=0) (0,1) / [1,2) / [2,4) / ≥4 | +0.008 [−0.012, 0.028] / +0.037 [0.007, 0.068] / +0.104 [0.067, 0.141] / +0.287 [0.222, 0.353] |
| Model-implied ATT (S_g fitted on the full sample as the outcome) | **+0.179 [0.145, 0.214]**, the point estimate falls inside the design interval [0.120, 0.210] |
| ATT by crop | Citrus +0.298, cotton +0.324, peanuts +0.156, tobacco +0.126, grains and oilseeds +0.042, vegetables +0.059, other fruit +0.024 (contains zero), sugarcane −0.063 (contains zero) |

All four acceptance rules are satisfied: pre-period coefficients contain zero, the ATT interval does not contain zero, the exposure tiers are monotone, and the model effect lies inside the design interval.

Note: the old treatment gives +0.160 on the same sample, while the AB record for Florida is +0.133 [0.074, 0.191]. The panel file was regenerated (24,053 rows, while AB then had 24,304), and the intervals overlap. The difference comes from the sample and not from the treatment definition.

## Addendum (2026-11-09): order check of θ_g against the group β̂_g (`theta_order_check.py` → `theta_order_check.json`)

**Superseded by group check 4 in the next section. The paper no longer cites the ranking.**

Computed post hoc, to supply the concrete comparison method for the sentence in the paper Methods "the group β̂_g is used to check the order of the fitted θ_g". θ_g takes the paper values (AU fit: cotton 0.116, tobacco 0.085, vegetables 0.066, citrus 0.064, peanuts 0.051, other fruit 0.022, grains and oilseeds 0.012, sugarcane 0.001), and β̂_g takes ATT_by_group from `did_H_results.json` in this folder (line H≥2).

| Quantity | Value |
|---|---|
| Spearman between θ_g and β̂_g over the eight crop groups | 0.786 (p=0.021) |
| Groups whose β̂_g interval contains zero | Other fruit, sugarcane |
| Rank of these two groups in θ_g | 6th, 8th (grains and oilseeds 7th, β̂_g=+0.042, interval just excludes zero) |

The order is not fully consistent: citrus is 2nd in β̂_g and 4th in θ_g, and peanuts and vegetables are swapped. The reason is that β̂_g is an average treatment effect on the d scale, which mixes θ_g with the exposure in treated months (how far H exceeds 2) and the phenology φ_g. Citrus has φ=1 all year and lies on the path of the strongest storms, so its average effect is large while its sensitivity per unit H is moderate. The sentence "same order as the DiD group effects" in the AH README should be read as a Spearman of 0.79 and agreement for the lower three groups, and not as identical position by position.

## Addendum (2026-11-09): group check 4 by crop group (`model_att_by_group.py` → `model_att_by_group.json`)

Computed post hoc. The same regression as `ATT_by_group` (county × group and month fixed effects, clustered by year, liability-weighted), but with the fitted $S_g$ (S_model, θ_g as in the paper: cotton 0.116, tobacco 0.085, vegetables 0.066, citrus 0.064, peanuts 0.051, other fruit 0.022, grains and oilseeds 0.012, sugarcane 0.001) as the dependent variable in place of $d_w$. This gives the model-implied group effect, which is compared with the interval of the design-based $\hat\beta_g$.

| Group | $\hat\beta_g$ [CI] | Model-implied | Inside the interval |
|---|---|---|---|
| Citrus | +0.298 [0.186, 0.411] | +0.278 | Yes |
| Cotton | +0.324 [0.222, 0.426] | +0.386 | Yes |
| Peanuts | +0.156 [0.109, 0.203] | +0.177 | Yes |
| Tobacco | +0.126 [0.010, 0.241] | +0.133 | Yes |
| Vegetables | +0.059 [0.006, 0.111] | +0.124 | **No** (model is high) |
| Grains and oilseeds | +0.042 [0.002, 0.082] | +0.019 | Yes |
| Other fruit | +0.024 [−0.009, 0.057] | +0.035 | Yes |
| Sugarcane | −0.063 [−0.138, 0.012] | −0.080 | Yes |

7 of the 8 groups are inside the interval. The model-implied effect for vegetables is about twice the design estimate: the vegetable θ_g=0.066 gives too high an average response in storm months, consistent with the AB finding that "vegetables are mostly dollar-amount policies with low insurance take-up and show no detectable effect". This is a more direct check than the θ_g versus β̂_g ranking of the previous section: β̂_g ≈ θ_g × the mean of φ_g^γ H over treated months, and the ranking is only a rough proxy.
