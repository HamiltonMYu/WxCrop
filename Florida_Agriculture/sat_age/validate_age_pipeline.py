#!/usr/bin/env python3
"""Report preserved/missing age-pipeline evidence and optionally fail on gaps."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--strict", action="store_true", help="exit nonzero if any required artifact is absent")
    args = parser.parse_args()
    with open(HERE / "pipeline_manifest.json", encoding="utf-8") as handle:
        manifest = json.load(handle)
    missing = []
    for stage in manifest["stages"]:
        path = HERE / stage["required_output"]
        present = path.exists()
        print(f"{'OK' if present else 'MISSING':7} {stage['name']:28} {path.name}")
        if not present:
            missing.append(path.name)
    primary = HERE / manifest["primary_input"]["path"]
    if not primary.exists() or digest(primary) != manifest["primary_input"]["sha256"]:
        print("ERROR   primary input is missing or checksum-mismatched")
        missing.append(primary.name)
    if missing:
        print(f"clean rebuild is not currently reproducible; missing {len(missing)} required artifact(s)")
    else:
        print("all declared required artifacts are present")
    return 1 if args.strict and missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
