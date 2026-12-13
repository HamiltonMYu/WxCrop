#!/usr/bin/env python3
"""Print the markdown tables of the README v2 section from eval_dryheat_forecast_v2.json (no computation)."""
import json
from pathlib import Path
d = json.load(open(Path(__file__).resolve().parent / "eval_dryheat_forecast_v2.json")); N = {"nbm_fill": "NBM fill", "persistence": "persistence"}; LE = ("1", "3", "5", "7"); SR = ("nbm_fill", "persistence")
ci = lambda v: f"[{v[0]:.3f}, {v[1]:.3f}]"
print("| L (days) | Source | Between-county rank correlation (daily median, v1) | elevated count ratio [95%] | likely count ratio | severe count (source/reference) | hits / misses / false alarms | POD | FAR | CSI [95%] | Union same tier | Union within one tier |\n|---|---|---|---|---|---|---|---|---|---|---|---|")
for L in LE:
    for s in SR:
        b = d["by_lead"][L][s]; t = b["tiers"]; f = t["frequency"]; e = t["county_date_elevated"]; u = t["union_at_or_above_elevated"]
        print(f"| {L} | {N[s]} | {b['v1_index']['spearman_by_date']['median']:.3f} | {f['elevated']['ratio']:.3f} {ci(f['elevated']['ratio_ci95'])} | {f['likely']['ratio']:.3f} | {f['severe']['n_source']}/{f['severe']['n_reference']} | {e['hits']} / {e['misses']} / {e['false_alarms']} | {e['POD']:.3f} | {e['FAR']:.3f} | {e['CSI']:.3f} {ci(e['CSI_ci95'])} | {u['same_tier']:.3f} | {u['within_one_tier']:.3f} |")
print("\n| L (days) | Source | elevated: hits / misses / false alarms | likely: hits / misses / false alarms | severe: hits / misses / false alarms | Share of dates with the same top state tier |\n|---|---|---|---|---|---|")
for L in LE:
    for s in SR:
        st = d["by_lead"][L][s]["tiers"]["state_level"]; g = lambda k: f"{st[k]['hits']} / {st[k]['misses']} / {st[k]['false_alarms']}"
        print(f"| {L} | {N[s]} | {g('elevated')} | {g('likely')} | {g('severe')} | {st['top_tier_same_share']:.3f} |")
print("\n| L (days) | Source | Loss ratio (liability-weighted) [95%] | Loss ratio (unweighted) | Rank correlation of S over county×crop groups (daily median, minimum) | Weighted mean \\|ΔS\\| (percentage points) | Weighted mean ΔS (percentage points) | \\|ΔS\\| 99th percentile / maximum (percentage points) |\n|---|---|---|---|---|---|---|---|")
for L in LE:
    for s in SR:
        l = d["by_lead"][L][s]["loss"]; r = l["spearman_by_date_insured_pairs"]; c = l["change_pp"]
        print(f"| {L} | {N[s]} | {l['loss_ratio_liability_weighted']:.4f} [{l['loss_ratio_ci95'][0]:.4f}, {l['loss_ratio_ci95'][1]:.4f}] | {l['loss_ratio_unweighted_all_pairs']:.4f} | {r['median']:.4f}, {r['min']:.3f} | {c['liability_weighted_mean_abs']:.3f} | {c['liability_weighted_mean_signed']:+.3f} | {c['p99_abs_insured_pairs']:.2f} / {c['max_abs_insured_pairs']:.2f} |")
print("\n| L (days) | Source | " + " | ".join(d["groups"]) + " |\n|---|---|" + "---|" * len(d["groups"]))
for L in LE:
    for s in SR:
        g = d["by_lead"][L][s]["loss"]["loss_ratio_by_group"]; print(f"| {L} | {N[s]} | " + " | ".join(f"{g[k]:.3f}" for k in d["groups"]) + " |")
e = d["season_value_vs_insured_losses_2021_2024"]; ch = e["change_caused_by_the_fill"]
print("\n| Season-end value source | Spearman with recorded d | Σ S·liability / Σ d·liability | Spearman with fully observed S | Season-end Dz max / mean change | Season-end S max / mean change (percentage points) |\n|---|---|---|---|---|---|")
lab = {"table": "study table", "reference": "fully observed (recomputed)"}
for k, v in e["sources"].items():
    if k in lab: print(f"| {lab[k]} | {v['spearman_exposed']:.4f} | {v['ratio_exposed']:.4f} | {e['spearman_S_source_vs_S_reference_panel_rows'].get(k, 1.0):.5f} | – | – |"); continue
    s, L = k.rsplit("_L", 1); c = ch[s][L]
    print(f"| {N[s]} L={L} | {v['spearman_exposed']:.4f} | {v['ratio_exposed']:.4f} | {e['spearman_S_source_vs_S_reference_panel_rows'][k]:.5f} | {c['season_end_Dz_max_abs']:.3f} / {c['season_end_Dz_mean_abs']:.4f} | {c['season_end_S_max_abs_pp_panel_rows']:.2f} / {c['season_end_S_mean_abs_pp_panel_rows']:.3f} |")
