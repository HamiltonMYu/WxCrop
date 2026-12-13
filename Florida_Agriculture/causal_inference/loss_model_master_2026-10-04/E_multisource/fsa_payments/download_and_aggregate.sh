#!/bin/bash
# Download FSA Farm Payment Files (FOIA reading room) containing Florida, then aggregate FL disaster programs by county x program year.
cd "$(dirname "$0")"
UA="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"
declare -A URLS=(
 [fy2025_al-id]="https://www.fsa.usda.gov/sites/default/files/2026-02/state%20al-id.foia_.na_.pmt25.final_.dt25365.xlsx"
 [fy2024_al-in]="https://www.fsa.usda.gov/sites/default/files/2025-01/state%20al-in.foia_.na_.pmt24.final_.dt25002.xlsx"
 [fy2022_al-in]="https://www.fsa.usda.gov/sites/default/files/documents/STATE-AL-IN.FOIA.NA.PMT22.FINAL.DT23005.xlsx"
 [fy2021_al-id]="https://www.fsa.usda.gov/sites/default/files/documents/state_al_id.xlsx"
 [fy2018_al-id]="https://www.fsa.usda.gov/sites/default/files/documents/state-al-id.na.pmt18.final.dt20297.xlsx"
 [fy2017_al-id]="https://www.fsa.usda.gov/sites/default/files/documents/state-al-id.foia.na.pmt17.final.dt20297.xlsx"
)
for k in "${!URLS[@]}"; do
  f="sources/$k.xlsx"
  if [ ! -s "$f" ]; then echo "downloading $k"; curl -sSL --http1.1 -A "$UA" --retry 5 --retry-all-errors -C - -m 1800 -o "$f" "${URLS[$k]}" || echo "FAILED $k"; fi
  ls -la "$f"
done
/path/to/WxCrop/.venv/bin/python aggregate_fl_programs.py
