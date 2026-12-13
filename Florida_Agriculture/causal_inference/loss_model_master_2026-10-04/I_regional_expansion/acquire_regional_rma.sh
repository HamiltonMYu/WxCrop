#!/bin/bash
# National RMA COL + SOB(coverage level) 2004-2025 -> rows for Gulf/Atlantic states, gzipped per state-year. HTTP/1.1 with resume.
cd "$(dirname "$0")/sources"
UA="Mozilla/5.0 (X11; Linux x86_64) Chrome/124"
STATES="01 12 13 22 28 37 45 48 51"   # AL FL GA LA MS NC SC TX VA
for y in $(seq 2004 2025); do
  for kind in colsom sobcov; do
    if [ "$kind" = colsom ]; then url="https://pubfs-rma.fpac.usda.gov/pub/Web_Data_Files/Summary_of_Business/cause_of_loss/colsom_${y}.zip"; else url="https://pubfs-rma.fpac.usda.gov/pub/Web_Data_Files/Summary_of_Business/state_county_crop/sobcov_${y}.zip"; fi
    z="${kind}_${y}.zip"
    [ -s "$z" ] || curl -sSL --http1.1 -A "$UA" --retry 5 --retry-all-errors -C - -m 1800 -o "$z" "$url" || { echo "FAILED $z"; continue; }
    if [ ! -s "${kind}_${y}_gulfatl.txt.gz" ]; then
      unzip -p "$z" | awk -F'|' -v S="$STATES" 'BEGIN{n=split(S,a," "); for(i=1;i<=n;i++) ok[a[i]]=1} {st=$2; gsub(/ /,"",st); if (ok[st]) print}' | gzip > "${kind}_${y}_gulfatl.txt.gz"
    fi
    echo "$z $(stat -c %s $z) bytes -> $(zcat ${kind}_${y}_gulfatl.txt.gz | wc -l) rows"
  done
done
sha256sum *.zip > zips.sha256
echo DONE
