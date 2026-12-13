#!/usr/bin/env python3
"""For every storm and lead: is there an official advisory issued at least L h before the best-track onset of >= 18 m/s winds in Florida (true_lead), which advisory the v1 build used, and how many advisories the a-deck holds.
daily_wind.csv cannot tell 'no advisory at this lead' from 'advisory whose forecast field never reached Florida'; this index can. Reads the a-deck files from adeck/ in this folder (untracked, from ftp.nhc.noaa.gov/atcf/archive) or, failing that, from the old working copy.
Output advisory_index.csv."""
import sys
from pathlib import Path
import pandas as pd, numpy as np
sys.argv = [sys.argv[0], "onset"]
import build_ofcl_wind as B
HERE = Path(__file__).resolve().parent
ADECK_DIR = HERE if (HERE / "adeck").is_dir() else Path("/path/to/WxCrop/Florida_Agriculture/causal_inference/loss_model_master_2026-10-04/AT_nhc_forecast_test")   # a-deck files: local untracked copy (adeck/, 79 MB), else the old working copy
B.HERE = ADECK_DIR; B.init()
S = pd.read_csv(B.PV2 / "storm_county_wind_dose.csv", dtype={"county_code": str}); rows = []
for sid in sorted(S.storm_id.unique()):
    t_on = B.onset_time(sid)
    try: adv = B.parse_adeck(sid)
    except FileNotFoundError: adv = {}
    pts, _ = B.track_for(adv, "analysis", t_on) if adv else (None, None)
    rows.append({"storm_id": sid, "source": "analysis", "onset": t_on, "n_advisories": len(adv), "advisory": None, "true_lead": bool(pts), "usable": bool(pts)})
    for L in B.LEADS:
        pts, meta = B.track_for(adv, f"lead_{L}", t_on) if adv else (None, None)
        rows.append({"storm_id": sid, "source": f"lead_{L}", "onset": t_on, "n_advisories": len(adv), "advisory": (meta[0] if meta else None), "true_lead": bool(meta[1]) if meta else False, "usable": bool(pts)})
A = pd.DataFrame(rows); A.to_csv(HERE / "advisory_index.csv", index=False); print(A.groupby("source")[["true_lead", "usable"]].sum().to_string())
