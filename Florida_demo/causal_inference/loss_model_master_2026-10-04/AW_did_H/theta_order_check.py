"""Post-hoc check (2026-11-09): do the fitted susceptibilities theta_g (paper values,
AU fit) come out in the same order as the per-group DiD effects beta_g (AW, line H>=2)?
Spearman rank correlation over the eight crop groups, plus the position of the
groups whose beta_g interval contains zero."""
import json
from scipy.stats import spearmanr
beta = json.load(open('did_H_results.json'))['ATT_by_group']
theta = {'T_citrus':0.064,'T_cotton':0.116,'T_tobacco':0.085,'T_vegetable':0.066,
         'T_peanut':0.051,'T_other_fruit':0.022,'T_grain_oilseed':0.012,'T_sugarcane':0.001}
g = list(theta)
b = [beta[k]['beta'] for k in g]; t = [theta[k] for k in g]
rho, p = spearmanr(b, t)
zero = [k for k in g if beta[k]['ci'][0] <= 0 <= beta[k]['ci'][1]]
order_t = sorted(g, key=lambda k: -theta[k]); order_b = sorted(g, key=lambda k: -beta[k]['beta'])
out = {'spearman_theta_vs_beta_g': round(rho,3), 'p': round(p,3), 'n_groups': len(g),
       'order_theta_desc': order_t, 'order_beta_desc': order_b,
       'groups_with_zero_in_ci': zero,
       'rank_of_zero_groups_in_theta': {k: order_t.index(k)+1 for k in zero}}
json.dump(out, open('theta_order_check.json','w'), indent=1, ensure_ascii=False)
print(json.dumps(out, indent=1))
