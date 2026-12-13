# The causal analysis of the hazard indices, step by step

This file explains the design that the Methods of the manuscript (Hazard indices) refer to in a few sentences. Step 1 covers the first two questions of the Methods (inputs and form), Step 2 the third (real damage) and Step 3 the fourth (further factors). Step 4 covers the loss model (Loss model subsection of the Methods), which shares the first two questions through the index and takes a variation of the third and fourth. The records of each run are in `Florida_Agriculture/causal_inference/loss_model_master_2026-10-04/` (written `LM/` below), and each analysis there has a `policy.json` with its rules and a `README.md` with its results.

The full four-question record of the freeze and dry-heat indices, in the same notation, is in `FREEZE_DRYHEAT_INDEX_METHODS.md`.

## Step 1. The inputs and the form of the index (the first two questions of the Methods)

The form of an index is chosen against recorded events that carry no crop information, so that the index is judged on weather alone. For each candidate form the area under the receiver operating characteristic curve (AUC) is computed. The AUC is the probability that a day with a recorded event receives a higher index than a day without one. It is 0.5 for a random score and 1 for a perfect one.

For the hurricane index the events are the county-days with a recorded tropical cyclone in the NCEI Storm Events Database, and the candidates are in `LM/AM_hazard_H/README.md`. For the freeze index the events are freeze days of the same database, and for the dry-heat index the weeks with severe drought in the U.S. Drought Monitor.

## Step 2. Does the index mark real damage (the third question of the Methods)

The question is whether county-months in which the index is high also carry more insured loss than the same places and the same months otherwise do, and not only whether the two go along. The tool is a difference-in-differences regression with two-way fixed effects. The whole step is one equation and four refits of it.

### 2.1 The rows

One row is a county $c$, crop group $g$ and month $t$ (for dry heat, a crop year). Its outcome $d_{cgt}$ is the recorded damage fraction $d$ (see `docs/DATA_SOURCES_AND_PROCESSING.md`) averaged with liability weights over the commodities and insurance plans of that cell. The hurricane line uses the weather-cause $d$ over all Florida county-months 2004–2024 (24,053 rows). The freeze line uses the freeze-cause $d$ over November–March (10,099 rows). The dry-heat line uses the drought/heat-cause $d$ of insured field crops over April–September seasons (1,125 rows). Each row carries a liability weight $w_{cgt}$ (normalised to mean 1) and a cluster label, its year.

### 2.2 The equation

$$d_{cgt}=\alpha_{cg}+\lambda_t+\beta\,T_{cgt}+\varepsilon_{cgt}$$

- $d_{cgt}$ and $T_{cgt}$ are data. $T_{cgt}=1$ when the index of county $c$ in month $t$ is at or above the line, else 0. The line is the second tier boundary of the map legend (hurricane $H\ge2$, freeze $F_z\ge4.8$ °C-equivalent, dry heat the 75th percentile of the season index, 1.68 at the time of the run).
- $\alpha_{cg}$, $\lambda_t$ and $\beta$ are fitted. $\alpha_{cg}$ is one constant per county × crop group (its baseline), $\lambda_t$ one constant per month (what the month brought to every county), $\beta$ the one number of interest, $\varepsilon_{cgt}$ the residual.

### 2.3 How the fit is computed (`fe_reg` in `LM/AB_did_causal/run_did.py`)

1. **Demeaning.** $\alpha_{cg}$ and $\lambda_t$ are never estimated as numbers. Every column ($d$ and every regressor) has its liability-weighted mean within each county × crop group subtracted, then its weighted mean within each month subtracted, alternating until nothing changes (at most 50 passes, tolerance $10^{-10}$). This removes the two sets of constants exactly (the Frisch–Waugh–Lovell result).
2. **Weighted least squares** on the demeaned columns $\tilde d_{cgt}$, $\tilde T_{cgt}$, with liability weights $w_{cgt}$ normalised to mean 1. With one regressor,

$$\hat\beta=\frac{\sum_{cgt} w_{cgt}\,\tilde T_{cgt}\,\tilde d_{cgt}}{\sum_{cgt} w_{cgt}\,\tilde T_{cgt}^{2}},\qquad e_{cgt}=\tilde d_{cgt}-\hat\beta\,\tilde T_{cgt},$$

   the weighted covariance of demeaned $d$ and demeaned $T$ over the weighted variance of demeaned $T$. With several regressors (checks 2 and 3) the same thing in matrix form, $\hat{\boldsymbol\beta}=(X^\top X)^{-1}X^\top y$ after multiplying every row by $\sqrt{w_{cgt}}$, one coefficient per column of $X$.
3. **Reading $\hat\beta$.** Because $d$ is a fraction, $\hat\beta=0.165$ means the rows above the line carry a damage fraction 16.5 percentage points higher than their own baseline and than what their month gave every other county. The second difference is built in by the demeaning: the comparison rows are the same county × crop group in its other months and the other counties in the same month.
4. **Clustering by year.** Rows of the same year share the same storms, so their residuals are not independent and the plain least-squares variance would be far too small. For each year $y$ the residuals are first summed into one score,

$$s_y=\sum_{(c,g,t)\in y} w_{cgt}\,\tilde T_{cgt}\,e_{cgt},$$

   so that whatever correlation exists inside a year is absorbed into that one number. The variance of $\hat\beta$ is then the sandwich over the $G=21$ years,

$$\widehat{\mathrm{Var}}(\hat\beta)=\frac{\sum_y s_y^{2}}{\big(\sum_{cgt} w_{cgt}\tilde T_{cgt}^{2}\big)^{2}}\cdot\frac{G}{G-1},\qquad \mathrm{SE}=\sqrt{\widehat{\mathrm{Var}}(\hat\beta)},\qquad \text{95\% interval } \hat\beta\pm1.96\,\mathrm{SE}.$$

   In matrix form, $V=(X^\top X)^{-1}\big(\sum_y s_ys_y^\top\big)(X^\top X)^{-1}\cdot G/(G-1)$ with $s_y=\sum_{\text{rows in }y}x_{cgt}e_{cgt}$. The width of the interval is set by how much the 21 yearly scores $s_y$ scatter, not by the 24,053 rows. Hurricane: $\hat\beta=0.165$, SE 0.023, interval [0.120, 0.210]. The freeze interval is wide relative to its $\hat\beta$ because freezes are mostly statewide, so the month fixed effect absorbs 80% of the variance of $T$ and little is left in $\tilde T$.

### 2.4 The four checks

Each check keeps $\alpha_{cg}$, $\lambda_t$, the weights and the clustering, and changes one thing in the equation.

**Check 1, the interval of $\beta$.** Fit the equation as written. Pass when the interval excludes zero. Hurricane +0.165 [0.120, 0.210]; freeze +0.046 [0.009, 0.083]; dry heat +0.028 [−0.009, 0.066], not passed.

**Check 2, leads and lags.** Replace the one column $T_{cgt}$ by seven columns $L^{k}_{cgt}=\mathbf 1[\,t-t^{*}_{cg}=k\,]$, $k=-3,\dots,3$, where $t^{*}_{cg}$ is the month in which county $c$ crossed the line (`run_did_H.py` lines 19–24). For one county × crop group that crossed in 2004-09 the panel rows look like this ($L^{0}$ is the original $T$):

| $t$ | $d$ | $L^{-3}$ | $L^{-2}$ | $L^{-1}$ | $L^{0}$ | $L^{+1}$ | $L^{+2}$ | $L^{+3}$ |
|---|---|---|---|---|---|---|---|---|
| 2004-06 | 0.01 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| 2004-07 | 0.02 | 0 | 1 | 0 | 0 | 0 | 0 | 0 |
| 2004-08 | 0.03 | 0 | 0 | 1 | 0 | 0 | 0 | 0 |
| 2004-09 | 0.40 | 0 | 0 | 0 | 1 | 0 | 0 | 0 |
| 2004-10 | 0.05 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |
| 2004-11 | 0.02 | 0 | 0 | 0 | 0 | 0 | 1 | 0 |
| 2004-12 | 0.01 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| 2005-01 | 0.01 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

Rows with all seven columns at zero (every other month of the county) are the reference. Fit

$$d_{cgt}=\alpha_{cg}+\lambda_t+\sum_{k=-3}^{3}\beta_k L^{k}_{cgt}+\varepsilon_{cgt}$$

and read $\beta_{-3},\beta_{-2},\beta_{-1}$: the extra loss in the three months before a crossing, relative to all other months of that county. Pass when their intervals include zero, which shows the loss was not already rising before the weather arrived. $\beta_0$ should reproduce check 1 and $\beta_{+1..+3}$ show whether the loss lingers. Hurricane −0.016 / −0.002 / +0.009, then +0.166, then −0.026 / −0.002 / +0.007. Freeze −0.008 / +0.001 / +0.003, then +0.046. Dry heat has no month of crossing (seasonal rows), so this check has no counterpart.

**Check 3, tiers.** Replace $T_{cgt}$ by one indicator per tier of the index, $D^{j}_{cgt}=1$ if the index of the row falls in tier $j$, with the lowest class as the reference (hurricane $H=0$; freeze no freezing night; dry heat the lowest quarter of the season index). Fit

$$d_{cgt}=\alpha_{cg}+\lambda_t+\sum_{j}\beta_j D^{j}_{cgt}+\varepsilon_{cgt}$$

and read $\beta_j$: the extra loss of tier $j$ relative to the reference. Pass when $\beta_j$ rises from tier to tier, which shows the loss follows the index continuously and not only at the line of check 1. Hurricane +0.008 / +0.037 / +0.104 / +0.287 for $(0,1)$, $[1,2)$, $[2,4)$, $\ge4$. Freeze +0.008 / +0.024 / +0.061 / +0.087. Dry heat +0.008 / +0.051 / +0.064 / +0.112 for the quarters and the top decile.

**Check 4, model-implied effect.** Keep the right-hand side of the equation as in check 1 and replace the left-hand side: $d_{cgt}\to\hat S_{cgt}$, the loss fraction that the fitted loss model predicts for the same row (`model_ATT_T_H` in `run_did_H.py`, `did_drought_model_att.py`). The refit gives $\hat\beta_{\text{model}}$, the effect of crossing the line that the model would produce if it described the losses exactly. Pass when $\hat\beta_{\text{model}}$ lies inside the interval of check 1, which shows the model reproduces the size of an effect found without it. Hurricane +0.179 in [0.120, 0.210]; freeze +0.053 in [0.009, 0.083]; dry heat +0.054 in [−0.009, 0.066], near the upper edge.

**Outcome by hazard.** Hurricane and freeze pass all four. Dry heat passes checks 3 and 4, has no check 2, and does not pass check 1, so its index is used for ranking and tiers of field crops and its mean effect is not reported as a causal estimate. Records: `LM/AW_did_H/` (hurricane), `LM/AP_drought_heat/did_freeze_drought.json` (freeze and dry heat), `LM/AO_freeze/did_freeze.json` (freeze, earlier run).

## Step 3. Further factors (the fourth question of the Methods)

A factor $x$ can act on the loss by itself or by amplifying or weakening the effect of crossing the line. Only the second makes it part of the index. In the design, the two ways are two terms taken out of $\varepsilon$ of the equation above, together with two terms for the main input $m$ of the index (wind for hurricanes), all standardised:

$$d_{cgt}=\alpha_{cg}+\lambda_t+\beta\,T_{cgt}+\gamma\,z^{m}_{cgt}+\theta\,T_{cgt}z^{m}_{cgt}+\delta\,z^{x}_{cgt}+\eta\,T_{cgt}z^{x}_{cgt}+\varepsilon_{cgt}$$

- $\delta$: the factor acting by itself. $\eta$: its amplification of the crossing, the coefficient that decides. $\gamma$ and $\theta$ let the effect of crossing vary with the main input inside the line, so that a factor that rises on the same days as the main input (rain with wind) is not credited with what the main input does.
- For a site factor that does not change over time (soil drainage class, water-table depth, tree age), $z^{x}$ is constant within a county, so $\delta z^{x}$ is absorbed by $\alpha_{cg}$ and only $\eta$ is estimated.
- The expected sign of $\eta$ is written in the `policy.json` of the analysis before the run. A factor passes when $\eta$ has that sign with an interval that excludes zero and exceeds a permutation null: the factor is shuffled 200 times and the regression refitted, among the months of each county for a weather factor (link to the loss broken, distribution within the county kept) and among the counties for a site factor (`perm_static` in `LM/AG_drainage_interval/run_tests.py`, `LM/AK_tree_age/run.py`). $p$ is the share of refits whose $\eta$ reaches the observed one; none reaching it is reported as $p<0.005$.
- A factor that passes joins the index as a multiplier or an additive term, and its coefficient in the fitted index is tested against the same 200 shuffles, and the leave-one-year-out agreement of the loss model with the recorded losses must not fall.

The design test (the equation above) was run for the hurricane line (`LM/AB_did_causal/run_interaction_wind_control.py`: rain $\eta=+0.066$ [0.030, 0.102], 95th percentile of the shuffles 0.035; ponded water +0.024, $p=0.35$; wet hours −0.023, $p=0.80$) and for rain across nine states (`LM/AX_did_nine_rain/`). For the freeze and dry-heat lines the factors were tested in the fitted index only (`LM/AO_freeze/fit_freeze_layer.py`, `LM/AP_drought_heat/fit_D_layer.py`, `perm200_*`). The other hurricane factor tests are in `LM/AC_water_table/`, `AD_usgs_wells/`, `AE_bucket_proxy/`, `AF_wind_duration/`, `AG_drainage_interval/`, `AJ_wmd_wells/` and `AK_tree_age/`.

## Step 4. The loss model (the Loss model subsection of the Methods)

The loss model takes the hazard index as its weather input and adds the susceptibility $\theta_g$ of each crop group $g$ and the stage of the season. It is built by the same four questions. The first two concern the index alone and are shared, since the index is the input. Because the loss model carries the response of each crop group, the third and fourth questions take a variation: the third becomes which crop groups the hazard reaches and how large its effect is for each, and the fourth whether any further weather or site variable changes the effect beyond the index. Two yardsticks are used throughout and answer different things. The design regression of Step 2 says, with no model, whether the hazard changes the recorded loss, by how much, and which factors change that effect. The leave-one-year-out score (each of the 21 years left out in turn, the model fitted on the others, the year left out predicted; rank agreement = Spearman correlation of predicted and recorded damage across county-months, totals = ratio of predicted to recorded sums) says whether a chosen form with its parameters predicts years it was not fitted on, and is the yardstick on which forms are compared. A term enters only when it passes the design; a form is kept only when it scores. Every step below is recorded in Table 6 of the manuscript; the paths are under `LM/`.

**Third question by crop group** (`AW_did_H/run_did_H.py`, `ATT_by_group` in `did_H_results.json`). Equation (did) of Step 2 with the treatment $T=1[H\ge2]$ interacted with the group dummies, same fixed effects, clusters and weights. For the hazard index a direction was all that was needed and the pooled $\hat\beta$ served; for the loss each group gets its own $\hat\beta_g$: citrus +0.30, cotton +0.32, peanuts +0.16, tobacco +0.13, vegetables +0.06, grains and oilseeds +0.04, other fruit +0.02 and sugarcane −0.06, the last two with intervals containing zero. A group whose interval contains zero is expected to receive a $\theta_g$ near zero. After the fit, check 4 of Step 2 is repeated by group (`AW_did_H/model_att_by_group.py`, 2026-11-09): the same regression with the fitted $\hat S$ in place of $d$ gives the rise the model implies for each group, and it lies inside the design interval of $\hat\beta_g$ for seven of the eight groups. For vegetables the model implies about twice the recorded rise (0.124 against [0.006, 0.111]), possibly because vegetable policies are mostly dollar plans with a low insured share, so that the record understates their losses, or because $\theta_g$ runs high there.

**Structure** (`AH_new_S/`, `AM_hazard_H/`, Table 6 rows Structure and Curve). The loss fraction is built from $S^{*}_g=\theta_g\,\varphi_g(t)^{\gamma}H$. The damage cannot be below 0 or above 1 and rises with $S^{*}_g$ ever more slowly as it nears 1; the form chosen is $S_g=1-e^{-S^{*}_g}$. Against the IPWT product of four equally weighted factors and wind alone it ranked storm months of left-out years best (0.351, 0.361, 0.397). Other curves with the same properties, $S^{*}_g/(1+S^{*}_g)$ and $\tanh(S^{*}_g/2)$, with all parameters refitted, move the leave-one-year-out rank agreement by at most 0.003 for each of the three hazards (`AY_link_function/`, 2026-11-10: hurricane 0.397/0.396/0.396, freeze 0.334/0.334/0.334, dry heat 0.577/0.580/0.575), so the result is insensitive to the curve. The exponent $\gamma$ lets the data decide how strongly the stage of the season matters ($\gamma=1$ proportional to $\varphi_g$, $\gamma=0$ no stage effect; fitted 0.45).

**Yield vulnerability** $\varphi_g(t)$ (`C_censored_rma/pilot_v4`, `pilot_v5`, `AU_phi0_adoption/`, `AV_parcel_vulnerability/`). The progress $p$ of the crop calendar with its establishment-cost floor $q$ (the manuscript's symbol; `s` in the web code), averaged over the crops of the group weighted by insured liability and over regions, between 0.02 and 1, 1 at maturity through the harvest months, perennial groups 1 throughout. The fixed fraction $f$ of the map's parcel vulnerability $v=f+(1-f)p$ is left out because it lies outside what crop insurance pays. Raising the floor from 0.02 to the establishment-cost fraction left the storm-month rank agreement unchanged (0.405, 0.405; AU), and replacing $\varphi_g$ for annual crops by the acreage-weighted parcel vulnerability of each county reproduced the performance (0.407 against 0.397, totals 1.010 against 1.018; AV).

**Fourth question, further terms** (`Z_periphery_fix/`, `Y_tail_fix/`, `T_moisture_candidates/`, `S_parcel_flood_feature/`). Candidates were sought where the model fell short and declared in a `policy.json` before any fit. Under-prediction of counties at the edge of the wind field (20–25 m/s band ratio 0.77) motivated terms for the periphery of a storm: the fraction of the county at or above 18 m/s, thresholds by crop group, hours above 18 m/s per 1 km cell, and rainfall extremes within the county. Losses in wet months without strong wind motivated terms for moisture: runs of wet days and 7/14/30-day rain sums, NWM 1 km soil moisture, and parcel-level ponding. Each was tested by the rules of Step 3 and all were set aside, because none was larger than the permutation spread.

**Fit and claim layer** (`AM_hazard_H/build_v21_products.py`, `AN_assessment/fit_kappa_claim.py`, `AO_freeze/build_prism_product.py`, `AP_drought_heat/finalize_v3.py`). $\theta_g$ and $\gamma$ (and $a$, $w_0$ of $H$) are fitted together by least squares weighted by liability to $d$ on the county × group × month panel, with a small penalty on the size of $\theta_g$. The freeze and dry-heat layers use the same form with $F_z^2$ and the season mean of $D_z$ raised to a fitted power in place of $H$, each fitted to the insured losses of its own causes. The probability that an insurable loss occurs, $P_g=1-(1-b_g)e^{-k_gS^{*}_g}$, is fitted by maximum likelihood to whether any weather-cause payout occurred (leave-one-year-out Brier 0.177 against 0.224 for climatology). $P_g$ also passed the four checks of Step 2 with the payout indicator in place of $d$ (`AN_assessment/did_claim.py`, 2026-11-11): effect of crossing $H\ge2$ +0.357 [0.279, 0.435] (payout share 0.49 in treated months against 0.10); leads and lags −0.08, −0.04, +0.04 before and −0.00, +0.01, +0.01 after, all intervals containing zero; tiers +0.04, +0.14, +0.30, +0.60; model-implied effect +0.307 inside the interval; by group the model-implied effect lies inside the design interval for all eight groups (citrus 0.56/0.43, cotton 0.57/0.51, peanuts 0.49/0.52, grains 0.24/0.33, vegetables 0.15/0.11, tobacco 0.17/0.22, other fruit 0.11/0.06, sugarcane −0.14/−0.16). $S_g$ is fitted to $d$ over all county-months, those without a payout included, so it is the expected loss fraction given the index (ratio of predicted to recorded totals 1.00 on storm rows); $P_g$ is reported beside it. The product $P_gS_g$ was the assistant's former headline: it ranks storm months slightly better (leave-one-year-out Spearman 0.438 against 0.397) but totals only 0.57 of the recorded losses (wind classes 0.23–0.85, crop groups 0.21–0.63, 50% of the 20 largest county-months within a factor of two against 90%), because it counts the months without a payout twice (`AN_assessment/ps_vs_s_loyo.py`). Decision 2026-11-11: the assistant reports $S_g$ as the expected loss and $P_g$ beside it; $P_gS_g$ is no longer reported.

## References for the methods

Difference-in-differences with two-way fixed effects: Bertrand, Duflo and Mullainathan (2004), Quarterly Journal of Economics 119, 249-275, and the textbook treatment in Angrist and Pischke, Mostly Harmless Econometrics (Princeton University Press, 2009). Event studies and their assumptions: Goodman-Bacon (2021), Journal of Econometrics 225, 254-277, and Roth, Sant'Anna, Bilinski and Poe (2023), Journal of Econometrics 235, 2218-2244. Permutation tests: Good (2005), Permutation, Parametric and Bootstrap Tests of Hypotheses (Springer). The same family of designs applied to insured crop losses: Perry, Yu and Tack (2020), Nature Communications 11, 4542 (loss-cost ratios from the Risk Management Agency Cause of Loss files with county and year fixed effects and errors clustered by year), and Biram, Cameron-Harp and Tack (2025), American Journal of Agricultural Economics 107, 1438-1456. The latter runs a two-period difference-in-differences for each hurricane on a county-month panel of cause-specific loss-cost ratios, with county and year fixed effects and errors clustered by county, compares four definitions of hurricane treatment (centroid, polygon, interpolated and the wind-index trigger of the Risk Management Agency), and finds that simple definitions attenuate the estimate. It does not use an event study or tiers of intensity, and the design here differs in its panel (county, crop group and month), its treatment (the index at or above a tier), its fixed effects (unit and month), its checks and its clustering (by year). Perry and others (2020) is a fixed-effects panel regression, not a difference-in-differences. Cross-validation by year: Roberts and others (2017), Ecography 40, 913-929. AUC: Hanley and McNeil (1982), Radiology 143, 29-36.
