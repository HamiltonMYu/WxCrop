#!/usr/bin/env python3
"""Coarse class of every specific crop in each installed FSAID release.

Reads the served artifacts named in fsaid_source_registry.json and writes
crop_class_history.json: for each `Crop` name and each base year, the coarse
classes its parcels carry in that release (largest acreage first). The chat
tool uses it to say when releases of the inventory file a crop under
different classes. Run again after a release is added.
"""
import json
from pathlib import Path

import pyogrio

HERE = Path(__file__).resolve().parent


def main() -> None:
    registry = json.loads((HERE / "fsaid_source_registry.json").read_text())
    releases, crops = [], {}
    for source in registry["sources"]:
        group, area = source["field_map"]["CROP2023"], source["field_map"]["ACRES2023"]
        frame = pyogrio.read_dataframe(HERE / source["artifact"], columns=["Crop", group, area], read_geometry=False)
        frame["Crop"] = frame["Crop"].astype(str).str.strip()
        frame[group] = frame[group].astype(str).str.strip()
        # same presentation fix as the served FSAID XIII derivative (build_fsaid13_fgb.py)
        frame.loc[frame[group].str.casefold() == "grazing land", group] = "Grazing Land"
        acres = frame.groupby(["Crop", group])[area].sum().reset_index().sort_values(area, ascending=False)
        year = str(source["base_year"])
        for crop, block in acres.groupby("Crop"):
            crops.setdefault(crop, {})[year] = [str(value) for value in block[group]]
        releases.append({"id": source["id"], "version": source["version"], "base_year": source["base_year"],
                         "artifact": source["artifact"], "crops": int(acres["Crop"].nunique())})
    differing = sorted(crop for crop, years in crops.items() if len({tuple(sorted(classes)) for classes in years.values()}) > 1)
    out = {"schema": "crop-class-history/v1",
           "note": "classes[crop][base_year] = coarse classes of that crop's parcels in that release, largest acreage first",
           "releases": releases, "differing": differing,
           "classes": {crop: crops[crop] for crop in sorted(crops)}}
    (HERE / "crop_class_history.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print(len(crops), "crops,", len(differing), "with different classes between releases:", differing)


if __name__ == "__main__":
    main()
