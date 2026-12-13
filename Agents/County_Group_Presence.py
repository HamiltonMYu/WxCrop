"""Where each RMA crop group is grown: mapped FSAID acreage by county and crop group, from the latest FSAID version.
Used by the county loss map to separate "this crop is grown here" from "not grown here" (crop-group view). Cached in runtime/county_group_acres.json."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from Agents.FSAID_Source_Registry import county_name_key as county_key

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "runtime" / "county_group_acres.json"
MIN_ACRES = 100.0   # a crop group counts as grown in a county from this mapped acreage (or when RMA holds liability for it that year)
GROUP_OF_CAL = {
    "Citrus": "citrus", "Sugarcane": "sugarcane", "Peanuts": "peanut", "Cotton": "cotton",
    "FieldCorn": "grain_oilseed", "SmallGrains": "grain_oilseed", "Soybeans": "grain_oilseed", "Sorghum": "grain_oilseed",
    "MixedVegetables": "vegetable", "Tomatoes": "vegetable", "Potatoes": "vegetable", "Cucurbits": "vegetable",
    "SweetCorn": "vegetable", "Cabbage": "vegetable", "Peppers": "vegetable",
    "Strawberries": "other_fruit", "OtherFruitTree": "other_fruit", "Blueberries": "other_fruit",
}


def _build() -> dict:
    from collections import defaultdict
    from Agents import County_Crop_State as C
    from Agents.FSAID_Source_Registry import select_source
    src = select_source("2024-06-01"); st = src.path.stat()
    rows = C._source_groups(str(src.path), st.st_mtime_ns, st.st_size, tuple((f, src.field_map[f]) for f in C.READ_FIELDS))
    out: dict = defaultdict(lambda: defaultdict(float))
    for r in rows:
        g = GROUP_OF_CAL.get(str(r["cal_key"]))
        if g and r["COUNTY"]:
            out[r["COUNTY"]][g] += float(r["area_acres"])
    return {k: {g: round(a, 1) for g, a in v.items()} for k, v in out.items()}


@lru_cache(maxsize=1)
def group_acres() -> dict:
    """{county_key: {group: mapped acres}}."""
    if CACHE.exists():
        return json.loads(CACHE.read_text())
    data = _build()
    CACHE.parent.mkdir(parents=True, exist_ok=True); CACHE.write_text(json.dumps(data))
    return data
