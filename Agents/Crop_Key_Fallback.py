"""Calendar key for FSAID parcels whose baked-in cal_key is "Unknown": looked up from the FSAID crop name in Florida_Agriculture/crop_mapping.json
(the same table the .fgb builds use), so crop names added to the table take effect without rebuilding the parcel files."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

_PATH = Path(__file__).resolve().parent.parent / "Florida_Agriculture" / "crop_mapping.json"


@lru_cache(maxsize=1)
def _mapping() -> dict:
    return json.loads(_PATH.read_text())


def resolve_cal_key(crop, cal_key):
    """cal_key unchanged unless it is missing or "Unknown" and the crop name has an entry in crop_mapping.json."""
    if cal_key not in (None, "", "Unknown"):
        return cal_key
    return _mapping().get(str(crop or "").strip(), cal_key)
