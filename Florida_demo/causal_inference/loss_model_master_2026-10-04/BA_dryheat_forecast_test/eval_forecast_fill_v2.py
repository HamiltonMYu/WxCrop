#!/usr/bin/env python3
"""BA v2. Tier frequency counts and the loss-model layer of the dry-heat forecast-fill test, per policy_v2.json.
Reads the v1 intermediates county_date_dz.csv and filled_days.csv.gz (no new NBM reads), season_end_fills.csv.gz (build_season_end_fill.py) and the v1 json.
Writes eval_dryheat_forecast_v2.json. Run from anywhere: /path/to/WxCrop/.venv/bin/python <this file>
S is computed by the product's own Agents/County_Daily_Drought._features + _season_values from the rebuilt series (S is not a function of Dz alone). No Agents code is
modified and nothing is written outside this folder."""
import json, sys, time, warnings
from datetime import date, timedelta
from pathlib import Path
import numpy as np, pandas as pd
from scipy.stats import spearmanr
warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
import Agents.County_Daily_Drought as CDD
T0 = time.time(); HERE = Path(__file__).resolve().parent; AP = CDD.AP; rng = np.random.default_rng(20261118); NB = 1000; LEADS = (1, 3, 5, 7); SRC = ("nbm_fill", "persistence")
TN = {2: "elevated", 3: "likely", 4: "severe"}
R = pd.read_csv(HERE / "county_date_dz.csv", dtype={"county_code": str}); R["county_code"] = R.county_code.str.zfill(3)
F = pd.read_csv(HERE / "filled_days.csv.gz", dtype={"county_code": str}); F["county_code"] = F.county_code.str.zfill(3)
V1 = json.load(open(HERE / "eval_dryheat_forecast.json"))
B = CDD._base(); DATES, CODES = B["dates"], B["codes"]; Z = CDD._table(); GROUPS = [str(g) for g in Z["groups"]]; C, G = len(CODES), len(GROUPS)
assert [str(c) for c in Z["counties"]] == CODES, "county order"
DAYS = sorted(R.date.unique()); ND = len(DAYS)

def season(day, dates, P, E, H):
    """Dz_season, slow, S[county, group] on `day` from a county daily series, by the product's functions. The series is trimmed to start on 1 January of the previous
    year: every 120-day window of `day`'s year is then complete, so the values equal those from the full series (checked against the v1 csv below)."""
    k = dates >= pd.Timestamp(day.year - 1, 1, 1); s120, s30, hh = CDD._features(dates[k], P[k], E[k], H[k]); return CDD._season_values(dates[k], s120, s30, hh, day)

def filled_arrays(sub):
    days = sorted(sub.day.unique()); piv = lambda col: sub.pivot(index="day", columns="county_code", values=col).reindex(index=days, columns=CODES).values
    return pd.DatetimeIndex(pd.to_datetime(days)), piv("P_nbm"), piv("PET_clim"), piv("dd32_nbm")

def variants(d, L, sub):
    """(dz, S) of date d for the NBM fill and for persistence at lead L; sub = the filled county days of this job."""
    cut = d - timedelta(days=L); keep = DATES <= pd.Timestamp(cut); fd, fP, fE, fH = filled_arrays(sub)
    assert len(fd) == L and fd[0].date() == cut + timedelta(days=1) and fd[-1].date() == d, (d, L, fd)
    dz_f, _, S_f = season(d, DATES[keep].append(fd), np.vstack([B["P"][keep], fP]), np.vstack([B["PET"][keep], fE]), np.vstack([B["dd32"][keep], fH]))
    dz_p, _, S_p = season(d, DATES[keep], B["P"][keep], B["PET"][keep], B["dd32"][keep])
    return dz_f, S_f, dz_p, S_p
def reference(d):
    keep = DATES <= pd.Timestamp(d); dz, _, S = season(d, DATES[keep], B["P"][keep], B["PET"][keep], B["dd32"][keep]); return dz, S

# ---------------------------------------------------------------- liability weights (county, group, month of d; 2025 -> same month of 2024)
M = pd.read_csv(AP / "rma_drought_heat_county_group_month.csv.gz", dtype={"county_code": str}); M["county_code"] = M.county_code.str.zfill(3)
LIAB = {(r.county_code, r.group, r.loss_ym): float(r.liability) for r in M.itertuples(index=False)}
def weights(d):
    ym = f"{min(d.year, 2024)}-{d.month:02d}"; return np.array([[LIAB.get((c, g, ym), 0.0) for g in GROUPS] for c in CODES])

# ---------------------------------------------------------------- S for every date, lead and source
Sref = np.zeros((ND, C, G)); W = np.zeros((ND, C, G)); S = {s: {L: np.zeros((ND, C, G)) for L in LEADS} for s in SRC}; chk = {"dz_ref": 0.0, "dz_nbm": 0.0, "dz_persist": 0.0, "S_ref_vs_table": 0.0}
Rk = {k: g.set_index("county_code").reindex(CODES) for k, g in R.groupby(["date", "lead"])}; Fk = {k: g for k, g in F.groupby(["date", "lead"])}; worst_S = None
for i, ds in enumerate(DAYS):
    d = date.fromisoformat(ds); dz_r, S_r = reference(d); Sref[i] = S_r; W[i] = weights(d)
    tS = np.nan_to_num(Z["S"][Z["didx"][ds]].astype(float)); e = float(np.abs(S_r - tS).max())
    if e > chk["S_ref_vs_table"]: chk["S_ref_vs_table"] = e; worst_S = ds
    for L in LEADS:
        dz_f, S_f, dz_p, S_p = variants(d, L, Fk[(ds, L)]); S["nbm_fill"][L][i] = S_f; S["persistence"][L][i] = S_p; r = Rk[(ds, L)]
        chk["dz_ref"] = max(chk["dz_ref"], float(np.abs(dz_r - r.dz_ref.values).max())); chk["dz_nbm"] = max(chk["dz_nbm"], float(np.abs(dz_f - r.dz_nbm.values).max())); chk["dz_persist"] = max(chk["dz_persist"], float(np.abs(dz_p - r.dz_persist.values).max()))
    if i % 31 == 0: print(f"S {i}/{ND} {time.time()-T0:.0f}s", flush=True)
chk["S_ref_vs_table_worst_date"] = worst_S; chk["S_ref_vs_table_mean_abs"] = float(np.mean([np.abs(Sref[i] - np.nan_to_num(Z["S"][Z["didx"][ds]].astype(float))).mean() for i, ds in enumerate(DAYS)]))
print("checks", json.dumps(chk), flush=True)

# ---------------------------------------------------------------- 1. index tiers
def tier_block(df, col):
    a = df.tier_ref.values; b = df[col].values; out = {"n_county_dates": int(len(df)), "frequency": {}}
    for T, nm in TN.items():
        na, nb = int((a >= T).sum()), int((b >= T).sum()); out["frequency"][nm] = {"n_source": nb, "n_reference": na, "ratio": (round(nb / na, 3) if na else None)}
    ea, eb = a >= 2, b >= 2; h, m, fa = int((ea & eb).sum()), int((ea & ~eb).sum()), int((~ea & eb).sum())
    out["county_date_elevated"] = {"hits": h, "misses": m, "false_alarms": fa, "POD": round(h / (h + m), 3), "FAR": round(fa / max(h + fa, 1), 3), "CSI": round(h / (h + m + fa), 3)}
    g = df.groupby("date"); ta, tb = g.tier_ref.max().values, g[col].max().values; out["state_level"] = {"n_dates": int(len(ta))}
    for T, nm in TN.items():
        x, y = ta >= T, tb >= T; out["state_level"][nm] = {"hits": int((x & y).sum()), "misses": int((x & ~y).sum()), "false_alarms": int((~x & y).sum()), "correct_negatives": int((~x & ~y).sum())}
    out["state_level"]["top_tier_same_share"] = round(float((ta == tb).mean()), 3); out["state_level"]["top_tier_reached_share"] = round(float((tb >= ta).mean()), 3)
    u = ea | eb; out["union_at_or_above_elevated"] = {"n": int(u.sum()), "same_tier": round(float((a[u] == b[u]).mean()), 3), "within_one_tier": round(float((np.abs(a[u] - b[u]) <= 1).mean()), 3), "under": round(float((b[u] < a[u]).mean()), 3), "over": round(float((b[u] > a[u]).mean()), 3)}
    # bootstrap over dates
    pd_ = pd.DataFrame({"date": df.date.values, **{f"a{T}": (a >= T) for T in TN}, **{f"b{T}": (b >= T) for T in TN}, "h": ea & eb, "m": ea & ~eb, "fa": ~ea & eb}).groupby("date").sum().reindex(DAYS).values.astype(float)
    idx = rng.integers(0, ND, (NB, ND)); s = pd_[idx].sum(1)   # [NB, 9]: a2 a3 a4 b2 b3 b4 h m fa
    for j, (T, nm) in enumerate(TN.items()):
        ok = s[:, j] > 0; rr = s[ok, 3 + j] / s[ok, j]; out["frequency"][nm]["ratio_ci95"] = [round(float(np.percentile(rr, 2.5)), 3), round(float(np.percentile(rr, 97.5)), 3)] if ok.sum() > 10 else None; out["frequency"][nm]["bootstrap_dropped"] = int((~ok).sum())
    csi = s[:, 6] / (s[:, 6] + s[:, 7] + s[:, 8]); out["county_date_elevated"]["CSI_ci95"] = [round(float(np.nanpercentile(csi, 2.5)), 3), round(float(np.nanpercentile(csi, 97.5)), 3)]
    return out

# ---------------------------------------------------------------- 2. loss model
INS = W > 0
def loss_block(Ss):
    num, den = (Ss * W).sum((1, 2)), (Sref * W).sum((1, 2)); out = {"loss_ratio_liability_weighted": round(float(num.sum() / den.sum()), 4), "loss_ratio_unweighted_all_pairs": round(float(Ss.sum() / Sref.sum()), 4)}
    idx = rng.integers(0, ND, (NB, ND)); rr = num[idx].sum(1) / den[idx].sum(1); out["loss_ratio_ci95"] = [round(float(np.percentile(rr, 2.5)), 4), round(float(np.percentile(rr, 97.5)), 4)]
    out["loss_ratio_by_group"] = {g: (round(float((Ss[:, :, k] * W[:, :, k]).sum() / (Sref[:, :, k] * W[:, :, k]).sum()), 4) if (Sref[:, :, k] * W[:, :, k]).sum() > 0 else None) for k, g in enumerate(GROUPS)}
    rho_i, rho_a, skip_i, skip_a, day_i = [], [], 0, 0, []
    for i in range(ND):
        x, y = Ss[i][INS[i]], Sref[i][INS[i]]
        if len(x) < 3 or np.ptp(x) == 0 or np.ptp(y) == 0: skip_i += 1
        else: rho_i.append(spearmanr(x, y)[0]); day_i.append(DAYS[i])
        x, y = Ss[i].ravel(), Sref[i].ravel()
        if np.ptp(x) == 0 or np.ptp(y) == 0: skip_a += 1
        else: rho_a.append(spearmanr(x, y)[0])
    q = lambda v: {"median": round(float(np.median(v)), 4), "q25": round(float(np.percentile(v, 25)), 4), "q75": round(float(np.percentile(v, 75)), 4), "min": round(float(np.min(v)), 4), "n_dates": int(len(v))}
    out["spearman_by_date_insured_pairs"] = q(rho_i) | {"dates_skipped_constant": skip_i, "min_date": day_i[int(np.argmin(rho_i))], "n_dates_below_0.95": int((np.array(rho_i) < 0.95).sum()), "dates_below_0.95": [day_i[k] for k in np.where(np.array(rho_i) < 0.95)[0]]}; out["spearman_by_date_all_pairs"] = q(rho_a) | {"dates_skipped_constant": skip_a}
    dS = (Ss - Sref) * 100.0; a = np.abs(dS[INS])
    out["change_pp"] = {"liability_weighted_mean_abs": round(float((np.abs(dS) * W).sum() / W.sum()), 4), "liability_weighted_mean_signed": round(float((dS * W).sum() / W.sum()), 4), "p99_abs_insured_pairs": round(float(np.percentile(a, 99)), 3), "max_abs_insured_pairs": round(float(a.max()), 3),
                        "reference_liability_weighted_mean_S_pct": round(float((Sref * W).sum() / W.sum() * 100), 3), "n_insured_pair_dates": int(INS.sum())}
    return out

out = {"policy": "policy_v2.json", "n_dates": ND, "n_counties": C, "groups": GROUPS, "checks": {k: (round(v, 12) if isinstance(v, float) else v) for k, v in chk.items()}, "by_lead": {}}
for L in LEADS:
    df = R[R.lead == L]; out["by_lead"][str(L)] = {}
    for s, col in (("nbm_fill", "tier_nbm"), ("persistence", "tier_persist")):
        out["by_lead"][str(L)][s] = {"v1_index": V1["by_lead"][str(L)][s], "tiers": tier_block(df, col), "loss": loss_block(S[s][L])}

# ---------------------------------------------------------------- 3. season value against insured losses, 2021-2024
PAN = pd.read_csv(AP / "panel_season_spei120.csv.gz", dtype={"county_code": str}); PAN["county_code"] = PAN.county_code.str.zfill(3); PAN = PAN[PAN.year.between(2021, 2024)].copy(); PAN["year"] = PAN.year.astype(int)
SE = pd.read_csv(HERE / "season_end_fills.csv.gz", dtype={"county_code": str}); SE["county_code"] = SE.county_code.str.zfill(3); SEk = {k: g for k, g in SE.groupby(["date", "lead"])}
SD = pd.read_csv(HERE / "season_end_dz.csv", dtype={"county_code": str}); SD["county_code"] = SD.county_code.str.zfill(3); SDk = {k: g.set_index("county_code").reindex(CODES) for k, g in SD.groupby(["date", "lead"])}
ci = {c: i for i, c in enumerate(CODES)}; gi = {g: i for i, g in enumerate(GROUPS)}; rows_c = PAN.county_code.map(ci).values; rows_g = PAN.group.map(gi).values; ok_rows = ~(pd.isna(rows_c) | pd.isna(rows_g)); PAN = PAN[ok_rows].copy(); rows_c = rows_c[ok_rows].astype(int); rows_g = rows_g[ok_rows].astype(int)
cols = {"table": np.zeros(len(PAN)), "reference": np.zeros(len(PAN))}; cols.update({f"{s}_L{L}": np.zeros(len(PAN)) for s in SRC for L in LEADS}); change = {s: {L: {"dz": [], "S": []} for L in LEADS} for s in SRC}; e2e_chk = {"dz_nbm": 0.0, "S_ref_vs_table": 0.0}
for y in (2021, 2022, 2023, 2024):
    d = date(y, 9, 30); ds = str(d); m = (PAN.year == y).values; dz_r, S_r = reference(d); tS = np.nan_to_num(Z["S"][Z["didx"][ds]].astype(float)); e2e_chk["S_ref_vs_table"] = max(e2e_chk["S_ref_vs_table"], float(np.abs(S_r - tS).max()))
    cols["reference"][m] = S_r[rows_c[m], rows_g[m]]; cols["table"][m] = tS[rows_c[m], rows_g[m]]
    for L in LEADS:
        dz_f, S_f, dz_p, S_p = variants(d, L, SEk[(ds, L)]); e2e_chk["dz_nbm"] = max(e2e_chk["dz_nbm"], float(np.abs(dz_f - SDk[(ds, L)].dz_nbm.values).max()))
        cols[f"nbm_fill_L{L}"][m] = S_f[rows_c[m], rows_g[m]]; cols[f"persistence_L{L}"][m] = S_p[rows_c[m], rows_g[m]]
        for s, dz_s, S_s in (("nbm_fill", dz_f, S_f), ("persistence", dz_p, S_p)):
            change[s][L]["dz"].append(np.abs(dz_s - dz_r)); change[s][L]["S"].append(np.abs(S_s - S_r)[rows_c[m], rows_g[m]] * 100)
dd = PAN.d.values.astype(float); ll = PAN.liability.values.astype(float); ex = cols["reference"] > 0
def e2e(Sv):
    o = {"spearman_exposed": round(float(spearmanr(Sv[ex], dd[ex])[0]), 4), "spearman_all_rows": round(float(spearmanr(Sv, dd)[0]), 4), "ratio_exposed": round(float((Sv[ex] * ll[ex]).sum() / (dd[ex] * ll[ex]).sum()), 4), "by_group": {}}
    for g in GROUPS:
        mg = ex & (PAN.group.values == g)
        if mg.sum() >= 20 and np.ptp(dd[mg]) > 0 and np.ptp(Sv[mg]) > 0: o["by_group"][g] = {"n": int(mg.sum()), "spearman": round(float(spearmanr(Sv[mg], dd[mg])[0]), 4)}
    return o
out["season_value_vs_insured_losses_2021_2024"] = {"n_rows": int(len(PAN)), "n_exposed": int(ex.sum()), "n_exposed_with_loss": int((ex & (dd > 0)).sum()), "checks": {k: round(v, 12) for k, v in e2e_chk.items()}, "sources": {k: e2e(v) for k, v in cols.items()},
    "change_caused_by_the_fill": {s: {str(L): {"season_end_Dz_max_abs": round(float(np.concatenate(change[s][L]["dz"]).max()), 4), "season_end_Dz_mean_abs": round(float(np.concatenate(change[s][L]["dz"]).mean()), 5),
                                                   "season_end_S_max_abs_pp_panel_rows": round(float(np.concatenate(change[s][L]["S"]).max()), 4), "season_end_S_mean_abs_pp_panel_rows": round(float(np.concatenate(change[s][L]["S"]).mean()), 5)} for L in LEADS} for s in SRC},
    "spearman_S_source_vs_S_reference_panel_rows": {k: round(float(spearmanr(v, cols["reference"])[0]), 5) for k, v in cols.items() if k not in ("reference",)}}

# ---------------------------------------------------------------- reading rule of policy_v2.json
b7 = out["by_lead"]["7"]["nbm_fill"]; A = {"freq_ratio_elevated_L7": b7["tiers"]["frequency"]["elevated"]["ratio"], "loss_ratio_L7": b7["loss"]["loss_ratio_liability_weighted"]}
A["holds"] = bool(0.90 <= A["freq_ratio_elevated_L7"] <= 1.10 and 0.95 <= A["loss_ratio_L7"] <= 1.05)
Bq = {str(L): {"CSI_nbm": out["by_lead"][str(L)]["nbm_fill"]["tiers"]["county_date_elevated"]["CSI"], "CSI_persistence": out["by_lead"][str(L)]["persistence"]["tiers"]["county_date_elevated"]["CSI"],
               "abs_loss_ratio_minus_1_nbm": round(abs(out["by_lead"][str(L)]["nbm_fill"]["loss"]["loss_ratio_liability_weighted"] - 1), 4), "abs_loss_ratio_minus_1_persistence": round(abs(out["by_lead"][str(L)]["persistence"]["loss"]["loss_ratio_liability_weighted"] - 1), 4)} for L in LEADS}
for v in Bq.values(): v["nbm_better_on_both"] = bool(v["CSI_nbm"] > v["CSI_persistence"] and v["abs_loss_ratio_minus_1_nbm"] < v["abs_loss_ratio_minus_1_persistence"])
out["reading_rule"] = {"A_fill_leaves_index_and_loss_essentially_unchanged": A, "B_fill_beats_persistence_at_every_lead": {"by_lead": Bq, "holds": bool(all(v["nbm_better_on_both"] for v in Bq.values()))}}
out["wall_s"] = round(time.time() - T0); json.dump(out, open(HERE / "eval_dryheat_forecast_v2.json", "w"), indent=1)

# ---------------------------------------------------------------- print
print(json.dumps(out["checks"]))
for L in LEADS:
    for s in SRC:
        b = out["by_lead"][str(L)][s]; t, l = b["tiers"], b["loss"]; f = t["frequency"]; e = t["county_date_elevated"]; st = t["state_level"]
        print(f"L={L} {s:11s} freq ele {f['elevated']['ratio']} {f['elevated']['ratio_ci95']} lik {f['likely']['ratio']} sev {f['severe']['ratio']} ({f['severe']['n_source']}/{f['severe']['n_reference']}) | hits {e['hits']} miss {e['misses']} FA {e['false_alarms']} POD {e['POD']} FAR {e['FAR']} CSI {e['CSI']} {e['CSI_ci95']} | union same {t['union_at_or_above_elevated']['same_tier']} within1 {t['union_at_or_above_elevated']['within_one_tier']}"
              f" | state ele {st['elevated']} lik {st['likely']} sev {st['severe']} top same {st['top_tier_same_share']} reached {st['top_tier_reached_share']}")
        print(f"      loss ratio {l['loss_ratio_liability_weighted']} {l['loss_ratio_ci95']} unweighted {l['loss_ratio_unweighted_all_pairs']} rho insured {l['spearman_by_date_insured_pairs']} change {l['change_pp']} by group {l['loss_ratio_by_group']}")
print(json.dumps(out["season_value_vs_insured_losses_2021_2024"], indent=0)); print(json.dumps(out["reading_rule"], indent=0)); print("wall", out["wall_s"], "s")
