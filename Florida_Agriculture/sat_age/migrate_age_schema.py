"""Migrate the current age artifacts to the canonical evidence-oriented schema."""
from __future__ import annotations

import csv

from age_schema import AGES_CSV, write_age_outputs


def main() -> None:
    with open(AGES_CSV, encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    normalized = write_age_outputs(rows)
    counts = {}
    for row in normalized:
        counts[row["cls"]] = counts.get(row["cls"], 0) + 1
    print(f"migrated {len(normalized)} age rows")
    for key, value in sorted(counts.items(), key=lambda item: (-item[1], item[0])):
        print(f"  {key:38} {value:5}")


if __name__ == "__main__":
    main()
