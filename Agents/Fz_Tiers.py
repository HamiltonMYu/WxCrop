"""Single source for the freeze-index (Fz_C, degC-equivalent) tier thresholds and the claim-frequency notes that go with them.
The thresholds are the square roots of the p50, p90 and p97 of Fz over the exposed county-months of the insured winter panel, rounded to one decimal
(AO_freeze/Fz_calibration_table_v6.py writes the table, test_cases/test_fz_tiers.py checks that the rounded values still match it).
Used by County_Daily_Freeze (map bins), Hazard_Layers (layer metadata) and Geospatial_Loss_Reporting_Agent (answer tier and note)."""
from __future__ import annotations

import csv
from pathlib import Path

ELEVATED, LIKELY, SEVERE = 1.3, 4.8, 6.2
THRESHOLDS = {"elevated": ELEVATED, "likely": LIKELY, "severe": SEVERE}
TABLE = Path(__file__).resolve().parents[1] / "Florida_Agriculture/causal_inference/loss_model_master_2026-10-04/AO_freeze/Fz_calibration_table_v6.csv"
COLORS = {"baseline": "#bfdbfe", "elevated": "#facc15", "likely": "#f97316", "severe": "#b91c1c"}


def _g(x: float) -> str:
    return f"{x:g}"


def tiers() -> list:
    """(threshold, level, name) from the highest tier down, the form County_Daily_Freeze.TIERS uses."""
    return [(SEVERE, 4, "severe"), (LIKELY, 3, "likely"), (ELEVATED, 2, "elevated"), (-1.0, 1, "baseline")]


def tier_bins() -> list:
    e, l, s = _g(ELEVATED), _g(LIKELY), _g(SEVERE)
    return [{"level": 1, "lower": 0, "upper": ELEVATED, "label": f"baseline, Fz below {e}", "color": COLORS["baseline"]},
            {"level": 2, "lower": ELEVATED, "upper": LIKELY, "label": f"elevated, Fz {e} to {l}", "color": COLORS["elevated"]},
            {"level": 3, "lower": LIKELY, "upper": SEVERE, "label": f"likely, Fz {l} to {s}", "color": COLORS["likely"]},
            {"level": 4, "lower": SEVERE, "upper": None, "label": f"severe, Fz {s} and above", "color": COLORS["severe"]}]


def bin_policy() -> str:
    e, l, s = _g(ELEVATED), _g(LIKELY), _g(SEVERE)
    return f"tiers of Fz: baseline below {e}, elevated {e} to {l}, likely {l} to {s}, severe {s} and above"


def _table() -> list:
    with open(TABLE, newline="") as f:
        return [{k: (float(v) if k != "bin" else v) for k, v in r.items()} for r in csv.DictReader(f)]


def notes() -> list:
    """(threshold, name, note) from the highest tier down. The frequencies are those of the calibration table: severe is the top bin (above the p97),
    likely the bin from the p90 to the p97, elevated the two bins from the p50 to the p90, and baseline the bins up to the p50."""
    t = _table(); pc = lambda r, k: round(100 * r[k])
    sev, lik, e1, e2 = t[5], t[4], t[2], t[3]
    return [(SEVERE, "severe", f"{pc(sev, 'p_claim')}% of county-months at this level had insured freeze losses, {pc(sev, 'p_big')}% above $100k"),
            (LIKELY, "likely", f"{pc(lik, 'p_claim')}% had insured freeze losses, {pc(lik, 'p_big')}% above $100k"),
            (ELEVATED, "elevated", f"{pc(e1, 'p_claim')}-{pc(e2, 'p_claim')}% had insured freeze losses (baseline {pc(t[0], 'p_claim')}%)"),
            (0.0, "baseline", "no different from a winter month without a freeze (<5% claim rate)")]
