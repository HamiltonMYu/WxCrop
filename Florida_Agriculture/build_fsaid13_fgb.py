#!/usr/bin/env python3
"""Build the versioned Crop Viewer artifact from official FSAID XIII (2024).

The artifact keeps FSAID XIII's native temporal field names (``ACRES``,
``IrrigStatus``, and ``CROP_Group``). Runtime adapters expose one stable query
schema without relabeling the underlying source file as 2023 data.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path

os.environ.setdefault("OGR_ORGANIZE_POLYGONS", "SKIP")

import numpy as np
import pyogrio
from pyogrio.raw import read as raw_read, write as raw_write
import shapely
from pyproj import CRS, Transformer


HERE = Path(__file__).resolve().parent
CORE_FIELDS = [
    "ALG_ID", "PermitID", "COUNTY", "WMD", "ACRES", "IrrigStatus",
    "CROP_Group", "CROPSOURCE", "IRRIG_SYS", "Crop",
]
CALENDAR_OVERRIDES = {
    "Boniato": "Potatoes",
    "Cantaloupe_Peppers": "MixedVegetables",
    "Citrus_CUPS": "Citrus",
    "Dry Beans": "SnapBeans",
    "Guava": "OtherFruitTree",
    "Peppers_Squash": "MixedVegetables",
    "Rye_Sorghum": "Sorghum",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def transform_xy(geometry, transformer: Transformer):
    def apply(coordinates):
        x, y = transformer.transform(coordinates[:, 0], coordinates[:, 1])
        return np.column_stack((x, y))
    return shapely.transform(geometry, apply)


def calendar_map(path: Path, crops: np.ndarray) -> dict[str, str]:
    with path.open(encoding="utf-8") as handle:
        mapping = {row["Crop"]: row["cal_key"] for row in csv.DictReader(handle)}
    mapping.update(CALENDAR_OVERRIDES)
    # New fallow labels retain historical-use detail in Crop, but their active
    # growth calendar is always Fallow.
    mapping.update({crop: "Fallow" for crop in set(crops) if crop.startswith("Fallow_")})
    missing = sorted(set(crops) - set(mapping))
    if missing:
        raise ValueError(f"lifecycle mapping is missing {len(missing)} FSAID13 crops: {missing}")
    return mapping


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--layer", default="FSAID13_2024_ALG_Final")
    parser.add_argument("--output", type=Path, default=HERE / "alg_4326_fsaid13.fgb")
    parser.add_argument("--lifecycle", type=Path, default=HERE / "crop_lifecycle.csv")
    parser.add_argument("--simplify-m", type=float, default=20.0)
    args = parser.parse_args()

    info = pyogrio.read_info(args.source, layer=args.layer)
    missing = [field for field in CORE_FIELDS if field not in set(info["fields"])]
    if missing:
        raise ValueError(f"source is missing required fields: {missing}")
    meta, _fid, geometry_wkb, values = raw_read(
        args.source, layer=args.layer, columns=CORE_FIELDS, force_2d=True
    )
    names = list(meta["fields"])
    columns = {name: values[names.index(name)] for name in CORE_FIELDS}
    columns["PermitID"] = np.asarray([
        (str(value).strip() or None) if value is not None else None
        for value in columns["PermitID"]
    ], dtype=object)
    # FSAID XIII contains one trailing-space crop spelling and a two-feature
    # capitalization variant of the Grazing Land group. Preserve the raw archive,
    # but normalize these exact presentation defects in the served derivative.
    columns["Crop"] = np.asarray([str(value).strip() for value in columns["Crop"]], dtype=object)
    columns["CROP_Group"] = np.asarray([
        "Grazing Land" if str(value).strip().casefold() == "grazing land" else str(value).strip()
        for value in columns["CROP_Group"]
    ], dtype=object)
    ids = np.asarray(columns["ALG_ID"], dtype=str)
    if len(ids) != len(set(ids)):
        raise ValueError("ALG_ID is not unique")
    for field in ("ALG_ID", "COUNTY", "ACRES", "CROP_Group", "Crop"):
        if any(value is None or str(value).strip() == "" for value in columns[field]):
            raise ValueError(f"required field {field} contains null/blank values")

    geometry = shapely.from_wkb(geometry_wkb)
    source_crs = CRS.from_user_input(info["crs"])
    projected = CRS.from_epsg(3087)
    if source_crs != projected:
        geometry = transform_xy(
            geometry, Transformer.from_crs(source_crs, projected, always_xy=True)
        )
    centroid_4326 = transform_xy(
        shapely.centroid(geometry),
        Transformer.from_crs(projected, CRS.from_epsg(4326), always_xy=True),
    )
    latitudes = shapely.get_y(centroid_4326)
    geometry = np.asarray(
        shapely.simplify(geometry, args.simplify_m, preserve_topology=True), dtype=object
    )
    for _attempt in range(3):
        invalid = ~shapely.is_valid(geometry)
        if not invalid.any():
            break
        geometry[invalid] = shapely.buffer(geometry[invalid], 0)
    invalid = ~shapely.is_valid(geometry)
    if invalid.any():
        geometry[invalid] = shapely.buffer(shapely.make_valid(geometry[invalid]), 0)
    geometry = transform_xy(
        geometry, Transformer.from_crs(projected, CRS.from_epsg(4326), always_xy=True)
    )
    geometry = np.asarray(geometry, dtype=object)
    invalid = ~shapely.is_valid(geometry)
    if invalid.any():
        geometry[invalid] = shapely.buffer(geometry[invalid], 0)
    if (~shapely.is_valid(geometry)).any() or shapely.is_empty(geometry).any():
        raise ValueError("geometry validation failed")

    crops = np.asarray(columns["Crop"], dtype=str)
    mapping = calendar_map(args.lifecycle, crops)
    region = np.where(latitudes >= 29.1, "N", np.where(latitudes <= 27.3, "S", "C"))
    calendar = np.asarray([mapping[crop] for crop in crops], dtype=object)

    out_fields = CORE_FIELDS + ["Region", "cal_key"]
    out_values = [columns[field] for field in CORE_FIELDS] + [region, calendar]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite existing output: {args.output}")
    raw_write(
        args.output, shapely.to_wkb(geometry), out_values, out_fields,
        driver="FlatGeobuf", geometry_type="MultiPolygon", crs="EPSG:4326",
        promote_to_multi=True,
        dataset_metadata={
            "source_layer": args.layer,
            "source_sha256": sha256(args.source) if args.source.is_file() else "directory-not-hashed",
            "fsaid_version": "FSAID XIII",
            "base_year": "2024",
            "simplify_m": str(args.simplify_m),
            "region_method": "centroid latitude: N>=29.1, S<=27.3, else C",
        },
        layer_options={"SPATIAL_INDEX": "YES"},
    )
    print(json.dumps({
        "output": str(args.output), "features": len(ids),
        "sha256": sha256(args.output),
    }, indent=2))


if __name__ == "__main__":
    main()
