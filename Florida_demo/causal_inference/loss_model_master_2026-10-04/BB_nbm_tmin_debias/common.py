#!/usr/bin/env python3
"""Shared loading and index/loss functions for calibrate.py, check_order.py and AZ_freeze_forecast_test/eval_forecast_fz_v2.py (policy.json)."""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from Agents.Fz_Tiers import ELEVATED, LIKELY, SEVERE
from Agents import County_Daily_Freeze as CDF
HERE = Path(__file__).resolve().parent; LM = HERE.parent; AO = LM / "AO_freeze"; AZ = LM / "AZ_freeze_forecast_test"
TIERS = np.array([ELEVATED, LIKELY, SEVERE]); TIER_NAMES = ["elevated", "likely", "severe"]; tier = lambda x: np.digitize(np.asarray(x, float), TIERS)
DEPLOYED = (3.0, 3.6); band_of = lambda L: 0 if L <= 132 else 1; BAND_NAME = ["<=132h", ">132h"]
Z = np.load(HERE / "tmin_pairs.npz"); NIGHTS = pd.to_datetime([str(x) for x in Z["nights"]]); LEADS = [int(x) for x in Z["leads"]]; CELLS = Z["cells"]; FC = Z["fc"]; OBS = Z["obs"]; LA = Z["lead_actual"]; ISSUE = Z["issue"]
N, K, C = FC.shape; VALID = LA >= 0; li = {L: j for j, L in enumerate(LEADS)}
cm = CDF._cellmap(); DESIGN = cm["design"][CELLS]; pos = {c: i for i, c in enumerate(CELLS)}
z = np.load(AO / "daily_freeze_2004_2026.npz", allow_pickle=True); ZD = pd.to_datetime(z["dates"].astype(str)); CODES = [str(c) for c in z["counties"]]; NC = len(CODES)
FZ_TABLE = (z["F"] * np.sqrt(z["tcc_mult"])).astype(float)                       # every date of the analysis table
zi = pd.Series(np.arange(len(ZD)), index=ZD).reindex(NIGHTS).values; assert not np.isnan(zi).any(); zi = zi.astype(int)
F_AN, TC_AN = z["F"][zi].astype(float), z["tmin_cold"][zi].astype(float); FZ_AN = FZ_TABLE[zi]   # [N, county]
CMAP = []
for cc in CODES:
    u, aw = cm["map"].get(cc, (np.array([], int), np.array([]))); sel = aw > 0; CMAP.append((np.array([pos[c] for c in u[sel]], int), aw[sel]))
WINTER = np.array([f"{d.year}/{d.year+1}" if d.month >= 11 else f"{d.year-1}/{d.year}" for d in NIGHTS]); WINTERS = sorted(set(WINTER)); YM = np.array([str(d.date())[:7] for d in NIGHTS])
_cl = np.load(HERE / "cloud_mult.npz") if (HERE / "cloud_mult.npz").exists() else None
if _cl is not None:
    assert [str(x) for x in _cl["nights"]] == [str(x) for x in Z["nights"]] and [str(c) for c in _cl["counties"]] == CODES
    MULT = _cl["mult"].astype(float); CLOUD_OK = _cl["issue_cloud"] != ""                # [N, K, county], multiplier 1 where the cloud is missing (tcc NaN -> mean)
P = json.loads((AO / "fit_freeze_layer.json").read_text())["params"]
PAN = pd.read_csv(AO / "panel_prism_winter.csv.gz", dtype={"county_code": str}); PAN["county_code"] = PAN.county_code.str.zfill(3)
PAN = PAN[(PAN.loss_ym >= "2020-11") & (PAN.loss_ym <= "2024-12") & PAN.month.isin([11, 12, 1, 2, 3])].copy()
PAN["a"] = PAN.group.map(P["theta"]).values * PAN.phi.values ** P["gamma"]; ci = {c: k for k, c in enumerate(CODES)}; PAN["c"] = PAN.county_code.map(ci)
_PR = {y: (g.c.values.astype(int), g.a.values, g.liability.values) for y, g in PAN[PAN.c.notna()].groupby("loss_ym")}
LOSS_NIGHT = np.isin(YM, list(_PR))                                                 # nights whose month has panel rows (2020-11..2024-12)

def apply_k(V, k):
    """The deployed form: v - k clip((15 - v)/5, 0, 1)."""
    return V - k * np.clip((15.0 - V) / 5.0, 0.0, 1.0)

def county_F(V):
    """V [n, cell] forecast tmin at the farmland cells -> county farmland-weighted mean exceedance F [n, county] and coldest farmland cell."""
    F = np.zeros((V.shape[0], NC)); tc = np.full((V.shape[0], NC), np.nan)
    for k, (ix, aw) in enumerate(CMAP):
        if len(ix) == 0: continue
        v = V[:, ix]; F[:, k] = np.nansum(np.maximum(DESIGN[ix][None, :] - v, 0) * aw[None, :], axis=1)
        with np.errstate(all="ignore"): tc[:, k] = np.nanmin(v, axis=1)
    return F, tc

def fz_forecast(j, k):
    """Forecast Fz_C [N, county] at lead index j with shift k (applied on the PRISM grid) and the forecast cloud multiplier of the same run."""
    F, _ = county_F(apply_k(FC[:, j].astype(float), k)); return F * np.sqrt(MULT[:, j])

def loss_per_night(Fz, ym=None):
    """Liability-weighted loss of each night: sum over the panel rows (county, crop group) of the night's month of liability x (1 - exp(-theta phi^gamma Fz^2)); 0 outside 2020-11..2024-12."""
    ym = YM if ym is None else ym; out = np.zeros(Fz.shape[0])
    for y, (c, a, L) in _PR.items():
        m = ym == y
        if m.any(): out[m] = ((1 - np.exp(-a[None, :] * Fz[m][:, c] ** 2)) * L[None, :]).sum(1)
    return out

def detection(A, B):
    """A analysis, B forecast Fz_C [n, county]: frequency ratios, county-night POD/FAR/CSI for elevated, state-night hits/misses/false alarms per tier, tier agreement on the union."""
    r = {"n_nights": int(A.shape[0])}
    for nm, thr in zip(TIER_NAMES, TIERS):
        a, b = A >= thr, B >= thr; r[f"freq_ratio_{nm}"] = round(float(b.sum() / a.sum()), 3) if a.sum() else None; r[f"county_nights_{nm}"] = {"analysis": int(a.sum()), "forecast": int(b.sum())}
        sa, sb = a.any(1), b.any(1); r[f"state_{nm}"] = {"events": int(sa.sum()), "hits": int((sa & sb).sum()), "misses": int((sa & ~sb).sum()), "false_alarms": int((~sa & sb).sum())}
    a, b = A >= ELEVATED, B >= ELEVATED; h, mi, fa = int((a & b).sum()), int((a & ~b).sum()), int((~a & b).sum())
    r["county_elevated"] = {"hits": h, "misses": mi, "false_alarms": fa, "POD": round(h / max(h + mi, 1), 3), "FAR": round(fa / max(h + fa, 1), 3), "CSI": round(h / max(h + mi + fa, 1), 3)}
    ta, tb = tier(A), tier(B); u = (ta > 0) | (tb > 0)
    r["union"] = {"n": int(u.sum()), "same_tier": round(float((ta[u] == tb[u]).mean()), 3) if u.any() else None, "within_one_tier": round(float((np.abs(ta[u] - tb[u]) <= 1).mean()), 3) if u.any() else None,
                  "under": round(float((tb[u] < ta[u]).mean()), 3) if u.any() else None, "over": round(float((tb[u] > ta[u]).mean()), 3) if u.any() else None}
    return r
