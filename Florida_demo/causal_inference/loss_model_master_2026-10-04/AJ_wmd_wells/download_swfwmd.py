"""Download SWFWMD KiWIS period-of-record daily water levels for surficial / shallow (<=50 ft) groundwater stations (public Guest service)."""
import pandas as pd, requests, json, time, gzip, io
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
HERE = Path(__file__).resolve().parent; OUT = HERE / "swfwmd" / "series"; OUT.mkdir(exist_ok=True)
m = pd.read_csv(HERE / "swfwmd" / "stations_gw_lastrecord_joined.csv")
surf = m[m.WM_AQUIFER_NAME.fillna("").str.contains("Surficial", case=False) | (m.TOTAL_DEPTH_MS.fillna(999) <= 50)].drop_duplicates("STATION_NO")
print("stations", len(surf), flush=True)
def fetch(row):
    out = OUT / f"{int(row.STATION_NO)}.csv.gz"
    if out.exists(): return row.STATION_NO, "cached", 0
    for attempt in range(4):
        try:
            r = requests.get(row.EXTERNALDATALINK + "&format=json", timeout=300); r.raise_for_status(); j = r.json()
            if not (isinstance(j, list) and j and j[0].get("data")): return row.STATION_NO, "empty", 0
            cols = j[0]["columns"].split(","); df = pd.DataFrame(j[0]["data"], columns=cols)[["Timestamp", "Value", "Quality Code"]]
            df.to_csv(out, index=False, compression="gzip"); return row.STATION_NO, f"{len(df)} rows {df.Timestamp.iloc[0][:10]}..{df.Timestamp.iloc[-1][:10]}", len(df)
        except Exception as e:
            err = e; time.sleep(5 * (attempt + 1))
    return row.STATION_NO, f"FAILED {err!r}", 0
t0 = time.time(); done = 0; total = 0
with ThreadPoolExecutor(max_workers=4) as ex:
    futs = [ex.submit(fetch, r) for r in surf.itertuples()]
    for f in as_completed(futs):
        s, msg, n = f.result(); done += 1; total += n
        if done % 25 == 0 or "FAILED" in msg: print(f"[{done}/{len(surf)}] {s}: {msg}  cum rows {total}  [{time.time()-t0:.0f}s]", flush=True)
print("ALL DONE", flush=True)
