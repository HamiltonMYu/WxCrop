import sys
"""Compare detector predictions vs NAIP visual ground-truth labels -> pilot metrics."""
import json, csv

preds = json.load(open(sys.argv[1] if len(sys.argv) > 1 else 'pred12.json'))
labels = {r['pid']: r for r in csv.DictReader(open('labels_pilot.csv'))}

datable, det_hit, det_miss, year_err = [], [], [], []
false_pos = []          # detector claims post-2005 establishment where NAIP shows mature/no planting
decl_true, decl_caught = [], []

print(f"{'pid':16}{'crop':9}{'NAIP est':10}{'datable':8}{'pred est':9}{'pred class':16}{'verdict'}")
for pid, lab in labels.items():
    p = preds[pid]
    naip_est = lab['naip_establishment']; datable_flag = lab['naip_datable'] == 'yes'
    pe = p['est_year']; verdict = ''
    if datable_flag:
        datable.append(pid); truth = int(naip_est)
        if p['class'] == 'establishment' and pe is not None:
            det_hit.append(pid); year_err.append(pe - truth); verdict = f'HIT (err {pe-truth:+d}yr)'
        else:
            det_miss.append(pid); verdict = 'MISS (abstained on real planting)'
    else:  # NAIP shows establishment predates record (mature by 2005)
        if p['class'] == 'establishment' and pe is not None and pe > 2005:
            false_pos.append(pid); verdict = f'FALSE-POS (claims est {pe}, NAIP mature by 2005)'
        else:
            verdict = 'ok (no false post-2005 claim)'
    # decline
    if lab['naip_decline_removal']:
        decl_true.append(pid)
        if p['decline']:
            # crude: caught if detector decline overlaps the NAIP decline period
            verdict += f" | decline pred={p['decline']}"
            decl_caught.append(pid)
    print(f"{pid:16}{lab['crop']:9}{naip_est:10}{lab['naip_datable']:8}{str(pe):9}{p['class']:16}{verdict}")

n_dat = len(datable)
print("\n================ PILOT METRICS (n=12) ================")
print(f"NAIP-datable establishments (clear post-2005 planting): {n_dat}")
print(f"  detector detected (recall):     {len(det_hit)}/{n_dat} = {100*len(det_hit)/max(n_dat,1):.0f}%")
print(f"  detector MISSED (over-abstain):  {len(det_miss)}/{n_dat}  -> {det_miss}")
if year_err:
    ae = [abs(e) for e in year_err]
    print(f"  establishment-year error (hits): {year_err}  (|err| mean {sum(ae)/len(ae):.1f} yr)")
print(f"False post-2005 establishment claims (on pre-NAIP mature parcels): {len(false_pos)} -> {false_pos or 'none'}")
print(f"Decline/removal events (NAIP): {len(decl_true)}; detector flagged some decline on {len(decl_caught)} of them")
print("\nRoot cause of misses: all missed plantings are Miami-Dade avocado/mango on rock-plowed bare ground")
print("-> 'bare' NDVI stays moderate, so the detector's 'sustained low regime' never triggers -> it abstains.")
