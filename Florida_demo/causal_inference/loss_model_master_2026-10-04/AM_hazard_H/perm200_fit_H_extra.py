"""Extra candidates (declared before running): pressure law (rho=2) with the threshold w0 free on (0,25) instead of (10,25), and rho free with w0 free on (0,25) — to see whether the 18-25 m/s under-prediction of the pressure law is a threshold artefact."""
import json, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent
src = open(HERE / "fit_H.py").read()
src = src.replace('w0 = cfg["w0"] if cfg["w0"] is not None else 10 + 15 / (1 + np.exp(-x[10]))', 'w0 = cfg["w0"] if cfg["w0"] is not None else cfg.get("w0lo", 10) + (25 - cfg.get("w0lo", 10)) / (1 + np.exp(-x[10]))')
src = src.replace('range(60)', 'range(200)')
src = src.replace('CANDS = {', 'CANDS = {"H4b_pressure_w0_free0": dict(rain="mult", rho=2.0, w0=None, w0lo=0.0), "H2b_free_w0_free0": dict(rain="mult", rho=None, w0=None, w0lo=0.0)}\n_UNUSED = {')
src = src.replace('json.dump(out, open(HERE / "fit_H_results.json", "w")', 'json.dump(out, open(HERE / "perm200_fit_H_extra_results.json", "w")')
exec(compile(src, str(HERE / "fit_H.py"), "exec"), {"__name__": "__main__", "__file__": str(HERE / "fit_H.py")})
