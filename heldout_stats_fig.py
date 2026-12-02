#!/usr/bin/env python3
"""Exact statistics and Fig. 8 for the held-out Iliad experiment (Section 8.6)."""
import gzip, json, sys, unicodedata
import numpy as np
from scipy import stats
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from sklearn.feature_extraction import DictVectorizer
from sklearn.ensemble import RandomForestClassifier
sys.path.insert(0, '.')
from ml_heldout import feats  # noqa: E402  (re-uses the feature definitions)

def cp(k, n, a=0.05):
    lo = 0.0 if k == 0 else stats.beta.ppf(a / 2, k, n - k + 1)
    hi = 1.0 if k == n else stats.beta.ppf(1 - a / 2, k + 1, n - k)
    return lo, hi

H = json.load(open('heldout_results.json')); M = json.load(open('ml_heldout_results.json'))
rows = [json.loads(l) for l in gzip.open('heldout_edits.jsonl.gz', 'rt', encoding='utf-8')]
tr = [r for r in rows if r['book'] <= 12]; te = [r for r in rows if r['book'] > 12]
dv = DictVectorizer(sparse=False)
Xtr = dv.fit_transform([feats('replace', r['gt'], r['ocr'], r['prev'], r['nxt'], True) for r in tr])
Xte = dv.transform([feats('replace', r['gt'], r['ocr'], r['prev'], r['nxt'], True) for r in te])
rf = RandomForestClassifier(n_estimators=200, class_weight='balanced', n_jobs=-1, random_state=0)
rf.fit(Xtr, np.array([int(r['cells_changed']) for r in tr]))
y = np.array([int(r['cells_changed']) for r in te]); p_rf = rf.predict(Xte)
p_a2 = np.array([0 if r['rule'] else 1 for r in te])
a2c, rfc = p_a2 == y, p_rf == y
b, c = int((a2c & ~rfc).sum()), int((~a2c & rfc).sum())
# exact McNemar via binomial on discordant pairs; normal approximation of the log for display
p_mc = stats.binomtest(b, b + c, 0.5).pvalue
pos = int(y.sum())
R = dict(
    certified=H['certified'], unchanged=H['output_unchanged'], coverage=H['coverage_of_unchanged'],
    coverage_ci=cp(H['certified'], H['output_unchanged']),
    false_cert=H['false_certifications'], certified_n=H['certified'],
    false_cert_rate_upper95=cp(0, H['certified'])[1],
    heldout_test_n=len(te), heldout_positives=pos,
    a2_false_safe=int(((p_a2 == 0) & (y == 1)).sum()), rf_false_safe=int(((p_rf == 0) & (y == 1)).sum()),
    rf_false_safe_rate=float(((p_rf == 0) & (y == 1)).sum() / pos),
    rf_false_safe_ci=cp(int(((p_rf == 0) & (y == 1)).sum()), pos),
    a2_accuracy=float(a2c.mean()), rf_accuracy=float(rfc.mean()),
    mcnemar_b_a2_only=b, mcnemar_c_rf_only=c, mcnemar_p=p_mc,
    speedup_verse=H['time_rescan_verse_us'] / H['time_certificate_us'],
    speedup_page=H['time_rescan_page2000_us'] / H['time_certificate_us'])
json.dump(R, open('heldout_stats.json', 'w'), indent=1, default=float)
print(json.dumps(R, indent=1, default=float))

plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 9, 'axes.spines.top': False,
                     'axes.spines.right': False, 'savefig.dpi': 300})
fig, axs = plt.subplots(1, 2, figsize=(6.8, 2.9), gridspec_kw={'width_ratios': [1.15, 1]})
fam = H['by_family']; names = ['F1 marks', 'F2 case', 'F3 Latin', 'F4 symbols']; keys = ['F1', 'F2', 'F3', 'F4']
unch = [fam[k]['output_unchanged'] for k in keys]; cert = [fam[k]['certified'] for k in keys]
chg = [fam[k]['n'] - fam[k]['output_unchanged'] for k in keys]
x = np.arange(4); w = 0.27
axs[0].bar(x - w, chg, w, color='#b23a48', label='Braille changes')
axs[0].bar(x, unch, w, color='#9aa5b1', label='Braille unchanged')
axs[0].bar(x + w, cert, w, color='#2a6f97', label='Certified safe')
axs[0].set_yscale('log'); axs[0].set_xticks(x, names, fontsize=8); axs[0].set_ylabel('Edits (log scale)')
axs[0].legend(frameon=False, fontsize=7, loc='upper right')
axs[0].set_title(f'(a) {H["edits"]:,} held-out Iliad edits: 0 false certifications', fontsize=8)
labs = ['Logistic\nregression', 'Decision\ntree', 'Random\nforest', 'Gradient\nboosting', 'Algo-\nrithm 2']
vals = [M[f'{n} (rich)']['heldout']['fn_false_safe'] for n in ['Logistic regression', 'Decision tree', 'Random forest', 'Gradient boosting']] + [0]
bars = axs[1].bar(range(5), vals, color=['#9aa5b1'] * 4 + ['#2a6f97'])
for i, v in enumerate(vals):
    axs[1].text(i, v + 15, str(v), ha='center', fontsize=8)
axs[1].set_xticks(range(5), labs, fontsize=7); axs[1].set_ylabel('False-safe decisions')
axs[1].set_title(f'(b) Books 13–24 ({pos:,} Braille-changing edits)', fontsize=8)
fig.tight_layout(); fig.savefig('fig8_heldout_iliad.png'); plt.close(fig)
