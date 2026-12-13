#!/bin/bash
# PRISM 4 km daily tmin, Oct 15 .. Apr 15 of each winter 2003-04 .. 2025-26, Florida-cropped to keep disk small.
D=/path/to/WxCrop/Florida_Agriculture/causal_inference/loss_model_master_2026-10-04/AO_freeze/prism_tmin
PY=/path/to/WxCrop/.venv/bin/python
for y in $(seq 2003 2025); do
  for d in $(seq 0 183); do
    day=$(date -d "$y-10-15 +$d days" +%Y%m%d); yr=${day:0:4}; out=$D/fl_tmin_$day.tif
    [ -f "$out" ] && continue
    tmp=$(mktemp -d); curl -sL --max-time 120 -o $tmp/p.zip "https://data.prism.oregonstate.edu/time_series/us/an/4km/tmin/daily/$yr/prism_tmin_us_25m_$day.zip" || { rm -rf $tmp; continue; }
    unzip -q -o $tmp/p.zip -d $tmp 2>/dev/null; tif=$(ls $tmp/*.tif 2>/dev/null | head -1); stn=$(ls $tmp/*.stn.csv 2>/dev/null | head -1)
    if [ -n "$tif" ]; then gdal_translate -q -projwin -87.7 31.1 -79.9 24.4 -co COMPRESS=DEFLATE "$tif" "$out" 2>/dev/null || $PY -c "
import rasterio, sys
from rasterio.windows import from_bounds
with rasterio.open('$tif') as r:
    w=from_bounds(-87.7,24.4,-79.9,31.1,r.transform); a=r.read(1,window=w); pr=r.profile; pr.update(height=a.shape[0],width=a.shape[1],transform=r.window_transform(w),compress='deflate')
    with rasterio.open('$out','w',**pr) as o: o.write(a,1)"; fi
    [ -n "$stn" ] && awk -F, 'NR==1 || ($0 ~ /,FL,/)' "$stn" > $D/stn_$day.csv
    rm -rf $tmp
  done
  echo "winter $y done $(ls $D/fl_tmin_$y*.tif $D/fl_tmin_$((y+1))*.tif 2>/dev/null | wc -l) files" 
done
echo ALL DONE
