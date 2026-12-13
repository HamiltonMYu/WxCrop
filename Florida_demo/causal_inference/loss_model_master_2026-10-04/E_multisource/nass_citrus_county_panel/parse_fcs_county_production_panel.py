#!/usr/bin/env python3
"""County x season citrus production panel from Florida Citrus Statistics PDFs (2008-09 .. 2023-24).
Parses the first page of 'Citrus Production by County [and Production Area], by Type' (1,000 boxes):
columns = all_citrus, orange_nonvalencia, orange_valencia, orange_all, grapefruit_white, grapefruit_red, grapefruit_all
(+ tangerine_tangelo in 2020-21 and later). Stops at the first 'Total' row; production-area rows are ignored."""
import re, json, hashlib, glob
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
warnings: list[str] = []
TOKEN = re.compile(r"\(D\)|(?<![\w.])-(?![\w])|\d[\d,]*(?:\.\d+)?")
BASE = ["all_citrus_kbox", "orange_nonvalencia_kbox", "orange_valencia_kbox", "orange_all_kbox", "grapefruit_white_kbox", "grapefruit_red_kbox", "grapefruit_all_kbox"]
NEW = ["all_citrus_kbox", "orange_nonvalencia_kbox", "orange_valencia_kbox", "orange_all_kbox", "grapefruit_red_kbox", "grapefruit_white_kbox", "grapefruit_all_kbox", "tangerine_tangelo_kbox"]
def norm(label):
    label = re.sub(r"\s*\d+\s*$", "", label.strip()); label = re.sub(r"(Other)\s*\d*.*", "Other", label)
    return label.replace("St. Lucie", "StLucie").replace("Indian River", "IndianRiver").replace("Palm Beach", "PalmBeach").replace("Other Counties", "Other").replace("De Soto", "DeSoto")
def parse(txt: Path):
    text = txt.read_text(encoding="utf-8")
    m = re.search(r"^\s*Citrus Production,? by County(?: and Production Area)?,? by Type .*?(\d{4})-(\d{4})\s*$", text, flags=re.M | re.I)
    if not m: raise ValueError(f"title not found in {txt.name}")
    season = f"{m.group(1)}-{m.group(2)[2:]}"
    body = text[m.end():]
    tot = re.search(r"^\s*Total\s*\.{3,}.*$", body, flags=re.M); body = body[: tot.end()]
    rows = []
    lines = body.splitlines()
    for li, line in enumerate(lines):
        mm = re.match(r"^\s*([A-Za-z][A-Za-z .]*?\d?)\s*\.{3,}\s*(.*)$", line)
        if not mm: continue
        toks = TOKEN.findall(mm.group(2))
        if len(toks) == 0:
            for nxt in lines[li + 1: li + 4]:
                if re.match(r"^\s*[A-Za-z]", nxt): break
                t2 = TOKEN.findall(nxt)
                if len(t2) >= 7: toks = t2; warnings.append(f"{txt.name}: row {mm.group(1)!r} values taken from following line"); break
            if len(toks) == 0: warnings.append(f"{txt.name}: row {mm.group(1)!r} had no numeric tokens; skipped"); continue
        cols = NEW if len(toks) == 8 else BASE if len(toks) == 7 else None
        if cols is None: raise ValueError(f"{txt.name} {mm.group(1)!r}: {len(toks)} tokens {toks}")
        rec = {"season": season, "county": norm(mm.group(1)), "source": txt.stem}
        for c, t in zip(cols, toks):
            rec[c] = np.nan if t == "(D)" else 0.0 if t == "-" else float(t.replace(",", ""))
        rows.append(rec)
    df = pd.DataFrame(rows); assert "Total" in set(df.county), txt.name
    body_df = df[df.county != "Total"]; tot_row = df[df.county == "Total"].iloc[0]
    gap = tot_row.orange_all_kbox - body_df.orange_all_kbox.sum(skipna=True)
    return df.assign(orange_total_gap_kbox=gap)
frames = [parse(Path(t)) for t in sorted([f for f in glob.glob(str(HERE / "sources/*.txt")) if Path(f).stem.lower().startswith("fcs")])]
P = pd.concat(frames, ignore_index=True)
P["season_end_year"] = P.season.str[:4].astype(int) + 1
P.to_csv(HERE / "fcs_county_citrus_production_panel.csv", index=False)
chk = P[P.county == "Total"][["season", "orange_all_kbox", "all_citrus_kbox", "orange_total_gap_kbox"]].sort_values("season")
wide = P[P.county != "Total"].pivot_table(index="county", columns="season", values="orange_all_kbox")
wide.to_csv(HERE / "county_orange_kbox_by_season_wide.csv")
json.dump({"warnings": warnings, "seasons": sorted(P.season.unique().tolist()), "counties": sorted(P.county.unique().tolist()), "sha256": {Path(f).name: hashlib.sha256(Path(f).read_bytes()).hexdigest()[:16] for f in glob.glob(str(HERE / "sources/*.pdf"))}}, open(HERE / "panel_summary.json", "w"), indent=2)
print(chk.to_string(index=False)); print(wide.round(0).to_string())
