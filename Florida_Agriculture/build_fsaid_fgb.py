#!/usr/bin/env python3
"""Build the Crop Viewer FlatGeobuf from an official FSAID XII layer.

The output intentionally contains only FSAID parcel attributes plus the viewer's
deterministic Crop/Region/calendar joins. Deprecated MCD12Q2 ``ph_*`` columns are
not copied. Run this in the application image, which supplies pyogrio, shapely and
pyproj.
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
    "ALG_ID", "PermitID", "COUNTY", "WMD", "ACRES2023", "Irrig2023", "CROP2023",
    "CROPSOURCE", "IRRIG_SYS", "Crop",
]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def lifecycle_map(path: Path) -> dict[str, str]:
    with path.open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    mapping = {row["Crop"]: row["cal_key"] for row in rows}
    if len(mapping) != len(rows):
        raise ValueError("crop_lifecycle.csv has duplicate Crop keys")
    return mapping


def transform_xy(geometry, transformer: Transformer):
    """Shapely 2.0-compatible vectorized coordinate transform."""
    def apply(coordinates):
        x, y = transformer.transform(coordinates[:, 0], coordinates[:, 1])
        return np.column_stack((x, y))
    return shapely.transform(geometry, apply)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True,
                        help="Official fsaid-12.gdb, extracted directory, or prepared vector file")
    parser.add_argument("--layer", default="FSAID12_2023_ALG_Final")
    parser.add_argument("--output", type=Path, default=HERE / "alg_4326.fgb")
    parser.add_argument("--lifecycle", type=Path, default=HERE / "crop_lifecycle.csv")
    parser.add_argument("--simplify-m", type=float, default=20.0)
    parser.add_argument("--input-prepared", action="store_true",
                        help="Input is an already simplified EPSG:4326 FGB; skip geometry processing")
    args = parser.parse_args()

    layer = None if args.source.suffix.casefold() == ".fgb" else args.layer
    info = pyogrio.read_info(args.source, layer=layer)
    available = set(info["fields"])
    missing = [field for field in CORE_FIELDS if field not in available]
    if missing:
        raise ValueError(f"source is missing required fields: {missing}")

    meta, _fid, geometry_wkb, values = raw_read(
        args.source, layer=layer, columns=CORE_FIELDS, force_2d=True
    )
    source_crs = info["crs"]
    names = list(meta["fields"])
    columns = {name: values[names.index(name)] for name in CORE_FIELDS}
    # The official geodatabase represents an absent PermitID as an empty string.
    # Normalize that sentinel to null so `isnull` / `notnull` queries report actual
    # permit-link coverage instead of treating 99,669 blank values as permits.
    columns["PermitID"] = np.asarray([
        (str(value).strip() or None) if value is not None else None
        for value in columns["PermitID"]
    ], dtype=object)
    ids = np.asarray(columns["ALG_ID"], dtype=str)
    if len(ids) != len(set(ids)):
        raise ValueError("ALG_ID is not unique")
    for field in ("ALG_ID", "COUNTY", "ACRES2023", "CROP2023", "Crop"):
        if any(value is None or str(value).strip() == "" for value in columns[field]):
            raise ValueError(f"required field {field} contains null/blank values")

    geometry = shapely.from_wkb(geometry_wkb)
    if not args.input_prepared:
        source = CRS.from_user_input(source_crs)
        projected = CRS.from_epsg(3087)
        if source != projected:
            tx = Transformer.from_crs(source, projected, always_xy=True)
            geometry = transform_xy(geometry, tx)
        # Assign the calendar region from the unsimplified official geometry so the
        # result is stable if display simplification tolerance changes.
        centroid_tx = Transformer.from_crs(projected, CRS.from_epsg(4326), always_xy=True)
        centroid_4326 = transform_xy(shapely.centroid(geometry), centroid_tx)
        latitudes = shapely.get_y(centroid_4326)
        geometry = shapely.simplify(geometry, args.simplify_m, preserve_topology=True)
        geometry = np.asarray(geometry, dtype=object)
        for _attempt in range(3):
            invalid = ~shapely.is_valid(geometry)
            if not invalid.any():
                break
            # MultiPolygon parts can overlap after independent simplification. A
            # zero-width buffer dissolves those overlaps into valid polygonal output.
            geometry[invalid] = shapely.buffer(geometry[invalid], 0)
        invalid = ~shapely.is_valid(geometry)
        if invalid.any():
            geometry[invalid] = shapely.buffer(shapely.make_valid(geometry[invalid]), 0)
        remaining_invalid = int((~shapely.is_valid(geometry)).sum())
        empty = int(shapely.is_empty(geometry).sum())
        if remaining_invalid or empty:
            bad_ids = ids[(~shapely.is_valid(geometry)) | shapely.is_empty(geometry)][:5].tolist()
            raise ValueError(
                f"geometry validation failed after simplification: invalid={remaining_invalid}, "
                f"empty={empty}, ALG_ID={bad_ids}"
            )
        tx = Transformer.from_crs(projected, CRS.from_epsg(4326), always_xy=True)
        geometry = transform_xy(geometry, tx)
        # Coordinate conversion can expose a few floating-point topology defects;
        # repair and revalidate in the served CRS as well.
        geometry = np.asarray(geometry, dtype=object)
        post_invalid = ~shapely.is_valid(geometry)
        if post_invalid.any():
            geometry[post_invalid] = shapely.buffer(geometry[post_invalid], 0)
        post_invalid = ~shapely.is_valid(geometry)
        if post_invalid.any():
            geometry[post_invalid] = shapely.buffer(shapely.make_valid(geometry[post_invalid]), 0)
        if (~shapely.is_valid(geometry)).any() or shapely.is_empty(geometry).any():
            raise ValueError("geometry validation failed in EPSG:4326")
    elif CRS.from_user_input(source_crs) != CRS.from_epsg(4326):
        raise ValueError("--input-prepared requires EPSG:4326 input")
    else:
        latitudes = shapely.get_y(shapely.centroid(geometry))

    mapping = lifecycle_map(args.lifecycle)
    crops = np.asarray(columns["Crop"], dtype=str)
    missing_crops = sorted(set(crops) - set(mapping))
    if missing_crops:
        raise ValueError(f"lifecycle mapping is missing {len(missing_crops)} crops: {missing_crops[:10]}")
    region = np.where(latitudes >= 29.1, "N", np.where(latitudes <= 27.3, "S", "C"))
    calendar = np.asarray([mapping[crop] for crop in crops], dtype=object)

    out_fields = CORE_FIELDS + ["Region", "cal_key"]
    out_values = [columns[field] for field in CORE_FIELDS] + [region, calendar]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite existing output: {args.output}")
    raw_write(
        args.output,
        shapely.to_wkb(geometry),
        out_values,
        out_fields,
        driver="FlatGeobuf",
        geometry_type="MultiPolygon",
        crs="EPSG:4326",
        promote_to_multi=True,
        dataset_metadata={
            "source_layer": args.layer,
            "source_sha256": sha256(args.source) if args.source.is_file() else "directory-not-hashed",
            "simplify_m": str(args.simplify_m),
            "region_method": "centroid latitude: N>=29.1, S<=27.3, else C",
            "mcd12q2": "excluded-deprecated",
        },
        layer_options={"SPATIAL_INDEX": "YES"},
    )
    print(json.dumps({"output": str(args.output), "features": len(ids), "sha256": sha256(args.output)}, indent=2))


if __name__ == "__main__":
    main()
