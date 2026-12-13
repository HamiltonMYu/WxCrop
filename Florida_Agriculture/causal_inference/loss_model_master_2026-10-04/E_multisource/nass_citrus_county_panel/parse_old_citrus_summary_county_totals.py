#!/usr/bin/env python3
"""County ALL-CITRUS production (1,000 boxes) from the older 'Citrus Summary' editions 1998-99 .. 2007-08
(inside-front-cover 'CITRUS PRODUCTION BY COUNTY' list; no type split in these editions)."""
import re, glob, json
from pathlib import Path
import pandas as pd
HERE = Path(__file__).resolve().parent
FILES = {"cs9899": "1998-99", "cs9900": "1999-00", "cs0001": "2000-01", "cs0102": "2001-02", "cs0203": "2002-03",
         "cs0304all": "2003-04", "cs0405all": "2004-05", "CS0506all": "2005-06", "cs0607all": "2006-07", "cs0708all": "2007-08"}
def norm(l):
    l = re.sub(r"\s*\d/\s*$", "", l.strip()); l = l.replace("St. Lucie", "StLucie").replace("Indian River", "IndianRiver").replace("Palm Beach", "PalmBeach").replace("De Soto", "DeSoto")
    return "Other" if l.startswith("Other") else l
rows, notes = [], {}
for stem, season in FILES.items():
    text = Path(HERE / f"sources/{stem}.txt").read_text(encoding="utf-8")
    body = None
    for m in re.finditer(r"CITRUS PRODUCTION BY COUNTY", text, flags=re.I):
        cand = text[m.end(): m.end() + 9000]
        ends = [x.end() for x in [re.search(r"^\s*Total\b.*$", cand, flags=re.M | re.I)] if x]
        ends += [x.start() for pat in (r"^\s*1/\s*$", r"^NOTE", r"Cover photograph") for x in [re.search(pat, cand, flags=re.M)] if x]
        if not ends: continue
        cut = cand[: min(ends)]
        if len(re.findall(r"^\s*[A-Za-z][A-Za-z. ]+\s{2,}[\d,]{3,}", cut, flags=re.M)) >= 15:
            body = cut; break
    if body is None: raise ValueError(f"county list not found in {stem}")
    got = {}
    for line in body.splitlines():
        mm = re.match(r"^\s*([A-Za-z][A-Za-z. ]*?(?:\s\d/)?)\s{2,}([\d,]{2,})\b", line)
        if not mm: continue
        name = norm(mm.group(1)); val = float(mm.group(2).replace(",", ""))
        if name.lower().startswith("production") or name.lower().startswith("thousand"): continue
        got[name] = val
    total = got.pop("Total", None)
    s = sum(got.values())
    notes[season] = {"counties": len(got), "sum_counties": s, "printed_total": total, "gap": None if total is None else total - s}
    for k, v in got.items(): rows.append({"season": season, "county": k, "all_citrus_kbox": v, "source": stem})
P = pd.DataFrame(rows); P.to_csv(HERE / "old_citrus_summary_county_all_citrus_1998_2008.csv", index=False)
json.dump(notes, open(HERE / "old_editions_summary.json", "w"), indent=2)
print(json.dumps(notes, indent=1))
print(P.pivot_table(index="county", columns="season", values="all_citrus_kbox").round(0).to_string())
