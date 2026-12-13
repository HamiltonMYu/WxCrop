#!/usr/bin/env python3
"""BA v2, item 3. Forecast fill of the last L days of the season (d = 30 September of 2021-2024, L = 1, 3, 5, 7) with the v1 build function, so that the season value the
loss model is fitted on can be formed with a forecast-filled tail. Writes season_end_fills.csv.gz (filled county days) and season_end_dz.csv (Dz of d by variant).
Run from the repo root: /path/to/WxCrop/.venv/bin/python Florida_Agriculture/causal_inference/loss_model_master_2026-10-04/BA_dryheat_forecast_test/build_season_end_fill.py
Policy: policy_v2.json (frozen before this script was first run). Same in-process patches as build_forecast_fill.py; no Agents code is modified, nothing is written under runtime/."""
import json, sys, time
from datetime import date
from pathlib import Path
import pandas as pd
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
import build_forecast_fill as B1
if __name__ == "__main__":
    t0 = time.time(); jobs = [(date(y, 9, 30), L) for y in (2021, 2022, 2023, 2024) for L in B1.LEADS]; rows, filled, errs, missing = [], [], [], []
    for job in jobs:
        r = B1.one(job)
        if "error" in r: errs.append(r["error"]); print(r["error"], flush=True); continue
        rows += r["rows"]; filled += r["filled"]; missing += r["missing"]; print(job, f"{r['secs']:.1f}s", flush=True)
    pd.DataFrame(rows).to_csv(HERE / "season_end_dz.csv", index=False); pd.DataFrame(filled).to_csv(HERE / "season_end_fills.csv.gz", index=False)
    json.dump({"jobs": len(jobs), "errors": errs, "missing_fields": missing, "wall_s": round(time.time() - t0)}, open(HERE / "build_season_end_info.json", "w"), indent=1)
    print(f"DONE {len(rows)} rows, {len(filled)} filled-day rows, {len(errs)} errors, {len(missing)} missing fields, {time.time()-t0:.0f}s", flush=True)
