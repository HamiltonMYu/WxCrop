#!/usr/bin/env python3
"""Build deterministic Florida place bboxes from a Census cartographic boundary ZIP."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import shapely
from pyogrio.raw import read as raw_read


HERE = Path(__file__).resolve().parent
DEFAULT_SOURCE = HERE / "sources" / "cb_2025_12_place_500k.zip"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--output", type=Path, default=HERE / "place_bboxes.json")
    args = parser.parse_args()

    meta, _fid, geometry_wkb, values = raw_read(args.source, columns=["GEOID", "NAME"])
    names = list(meta["fields"])
    geoid = values[names.index("GEOID")]
    place_name = values[names.index("NAME")]
    bounds = shapely.bounds(shapely.from_wkb(geometry_wkb))
    places = [
        {"name": str(name), "geoid": str(code),
         "bbox": [round(float(value), 7) for value in box]}
        for name, code, box in zip(place_name, geoid, bounds)
    ]
    places.sort(key=lambda item: (item["name"].casefold(), item["geoid"]))
    payload = {
        "_meta": {
            "source": "U.S. Census Bureau 2025 Cartographic Boundary File, Florida Places, 1:500,000",
            "url": "https://www2.census.gov/geo/tiger/GENZ2025/shp/cb_2025_12_place_500k.zip",
            "source_sha256": sha256(args.source),
            "scope_note": "Census legal/statistical place envelope; not a colloquial metro or farm-market boundary",
        },
        "places": places,
    }
    with args.output.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, separators=(",", ":"))
    print(f"wrote {len(places)} places to {args.output}")


if __name__ == "__main__":
    main()
