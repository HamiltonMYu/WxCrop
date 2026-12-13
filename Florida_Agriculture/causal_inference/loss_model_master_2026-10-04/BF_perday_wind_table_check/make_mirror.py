"""A mirror of the research folder in which the daily hurricane table is the per-day one, so that the scripts that read the daily table can be rerun unchanged.
mirror/<folder> is a symlink to the real folder, except: AH_new_S (a folder of symlinks in which daily_S_storm_2004_2024.npz and daily_H_hazard_2004_2024.npz point to the
per-day files of this check) and the folders named on the command line (real copies of their scripts, so that their outputs are written inside the mirror, never beside the originals).
In the copy of AM_hazard_H/fit_H.py the storm-day mask is the per-day one. Nothing outside mirror/ is written."""
import os, sys, shutil, numpy as np
from pathlib import Path
HERE = Path(__file__).resolve().parent; M = HERE.parent; MIR = HERE / os.environ.get("BF_MIRROR", "mirror"); MIR.mkdir(exist_ok=True); copies = sys.argv[1:]
TABLE = os.environ.get("BF_TABLE", "perday"); PERDAY = TABLE != "deployed"   # BF_TABLE=deployed BF_MIRROR=mirror_control builds the control: same scripts, the deployed table
TS, TH = {"perday": ("perday_table_2004_2024.npz", "perday_H_2004_2024.npz"), "passrain": ("perday_passrain_table_2004_2024.npz", "perday_passrain_H_2004_2024.npz"), "prevrain": ("perday_prevrain_table_2004_2024.npz", "perday_prevrain_H_2004_2024.npz"), "prevrise": ("perday_prevrise_table_2004_2024.npz", "perday_prevrise_H_2004_2024.npz")}.get(TABLE, (None, None))   # passrain: build_passrain_table.py, BF_MIRROR=mirror_passrain
SKIP = {"build_v21_products.py", "final_loyo_metrics.py", "loyo_phi_floor_2026-11-12.py", "wind_source_auc_check.py"}   # AM_hazard_H scripts that write daily products or are not part of the check
z = np.load(HERE / "perday_table_2004_2024.npz", allow_pickle=True); zh = np.load(M / "AH_new_S/daily_H_hazard_2004_2024.npz", allow_pickle=True)
assert list(zh["dates"]) == list(z["dates"]) and list(zh["counties"]) == list(z["counties"])
if not (HERE / "perday_H_2004_2024.npz").exists(): np.savez_compressed(HERE / "perday_H_2004_2024.npz", dates=zh["dates"], counties=zh["counties"], H=z["H"], formula=str(zh["formula"]) + " | per-day wind table (check only)")
for e in sorted(M.iterdir()):
    dst = MIR / e.name
    if e.name == HERE.name: continue
    if e.name in copies and dst.is_symlink(): dst.unlink()                                  # a linked folder becomes a folder of script copies
    if e.name == "AH_new_S" and dst.is_dir():
        for f in e.glob("*.py"):                                                            # scripts are real copies, so that they resolve their folder to the mirror
            if (dst / f.name).is_symlink(): (dst / f.name).unlink(); shutil.copy2(f, dst / f.name)
    if dst.exists() or dst.is_symlink(): continue
    if e.name == "AH_new_S":
        dst.mkdir()
        for f in e.iterdir():
            tgt = {"daily_S_storm_2004_2024.npz": HERE / TS, "daily_H_hazard_2004_2024.npz": HERE / TH}.get(f.name, f) if PERDAY else f
            if f.suffix == ".py": shutil.copy2(f, dst / f.name)
            else: (dst / f.name).symlink_to(tgt)
    elif e.name in copies:
        dst.mkdir()
        for f in e.iterdir():
            if f.name in SKIP: continue
            if f.suffix == ".py" or f.name.startswith("policy"): shutil.copy2(f, dst / f.name)
            elif f.is_dir() or f.suffix in (".csv", ".gz", ".npz", ".npy", ".txt", ".parquet"): (dst / f.name).symlink_to(f)      # inputs stay links (guard_run.py replaces a link that a script writes to), result json files are not carried over
    else: dst.symlink_to(e)
f = MIR / "AM_hazard_H/fit_H.py"
if f.exists() and PERDAY:
    s = f.read_text(); old = "            if 0 <= t < len(dn): storm_day[t, cidx[r_.county_code]] = 1\n"
    if "perday_table_2004_2024" not in s:
        assert s.count(old) == 1; f.write_text(s.replace(old, old + f'storm_day = np.load("{HERE / "perday_table_2004_2024.npz"}", allow_pickle=True)["storm_day"].astype(float)   # per-day mask (BF check)\n'))
f = MIR / "AN_assessment/rebuild_assessment_v4.py"
if f.exists() and not f.is_symlink():                                                       # the serving code reads the tables of the mirror
    s = f.read_text(); old = "from Agents.Geospatial_Loss_Reporting_Agent import assess_storm_risk\n"
    if "_G._STORM_INDEX_DIR" not in s:
        assert s.count(old) == 1; f.write_text(s.replace(old, old + "import Agents.Geospatial_Loss_Reporting_Agent as _G; from pathlib import Path as _P; _G._STORM_INDEX_DIR = _P(__file__).resolve().parent.parent; assert not _G._STORM_INDEX_CACHE   # BF check\n"))
(MIR / "BF_extra").mkdir(exist_ok=True); shutil.copy2(HERE / "tier_and_case.py", MIR / "BF_extra/tier_and_case.py")
print("mirror", MIR, "copies", copies, "entries", len(list(MIR.iterdir())))
