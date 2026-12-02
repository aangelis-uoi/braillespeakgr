#!/usr/bin/env python3
"""Statistical analysis and figures for the MTAP version (v51).
Inputs: edit_dataset.json, prop2prime_results.json, and the published Tables 3, 4, 6 of the paper.
Outputs: stats_results.json and figures fig4..fig7 (PNG, 300 dpi)."""
import json
import numpy as np
from scipy import stats
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 9, 'axes.spines.top': False,
                     'axes.spines.right': False, 'savefig.dpi': 300})
C_BLUE, C_ORANGE, C_GREY, C_GREEN, C_RED = '#2a6f97', '#e07a1f', '#9aa5b1', '#3a8d5c', '#b23a48'


def cp(k, n, a=0.05):
    lo = 0.0 if k == 0 else stats.beta.ppf(a / 2, k, n - k + 1)
    hi = 1.0 if k == n else stats.beta.ppf(1 - a / 2, k + 1, n - k)
    return lo, hi


R = {}
# --- 1. Character errors vs Braille-cell errors (Table 4, full resolution)
n_chars, k_chars = 4695, 46
n_cells, k_cells = 4541, 4
R['CER_strict'] = dict(k=k_chars, n=n_chars, rate=k_chars / n_chars, ci=cp(k_chars, n_chars))
R['BCER'] = dict(k=k_cells, n=n_cells, rate=k_cells / n_cells, ci=cp(k_cells, n_cells))
# share of character edits that reach the delivered Braille
R['edits_reaching_reader'] = dict(k=3, n=46, rate=3 / 46, ci=cp(3, 46),
                                  binom_p_vs_half=stats.binomtest(3, 46, 0.5, alternative='less').pvalue)
# --- 2. Certificate coverage (Prop 2 + Lemma 1 + Prop 2')
p2 = json.load(open('prop2prime_results.json'))
R['coverage'] = dict(k=p2['certified'], n=46, rate=p2['certified'] / 46, ci=cp(p2['certified'], 46),
                     false_cert=p2['false_certifications'], by_rule=p2['by_rule'])
# --- 3. Certificate vs learned classifiers (LOO predictions recomputed)
d = json.load(open('edit_dataset.json'))
y = np.array([int(e['impacted']) for e in d])
from sklearn.linear_model import LogisticRegression
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import LeaveOneOut
from sklearn.preprocessing import OneHotEncoder
cat = ['op', 'left_ctx_class', 'right_ctx_class', 'gt_span_class', 'ocr_span_class']
X = np.hstack([OneHotEncoder(sparse_output=False, handle_unknown='ignore').fit_transform([[e[f] for f in cat] for e in d]),
               np.array([[int(e['diacritic_only']), int(e['at_diphthong_boundary'])] for e in d]),
               np.array([[e['span_len_gt'], e['span_len_ocr']] for e in d], float)])


def loo(make):
    p = np.zeros(len(y), int)
    for tr, te in LeaveOneOut().split(X):
        m = make(); m.fit(X[tr], y[tr]); p[te] = m.predict(X[te])[0]
    return p


import subprocess, re
cert_flag = []  # 1 = not certified (treated as possibly reader-visible)
import sys; sys.path.insert(0, '.')
import prop2prime_check as pc
S, cls = pc.symbol_classes()
import braille_engine as be
gt_text = open('ground_truth.txt', encoding='utf-8').read()
for e in d:
    gt, oc = e['gt_span'], e['ocr_span']; ok = False
    if e['op'] == 'replace' and len(gt) == 1 and len(oc) == 1:
        g1, g2 = be._greek_letter(gt), be._greek_letter(oc)
        if g1 is not None and g1 == g2: ok = True
        elif gt in S and oc in S and be.PUNCT_CELL[gt] == be.PUNCT_CELL[oc]: ok = True
        else:
            occ = [i for i, c in enumerate(gt_text) if c == gt]
            ok = bool(occ) and all(pc.lemma1_safe(gt, oc, gt_text[i + 1] if i + 1 < len(gt_text) else '') for i in occ)
    cert_flag.append(0 if ok else 1)
cert_flag = np.array(cert_flag)
methods = {
    'Logistic regression': loo(lambda: LogisticRegression(max_iter=1000, class_weight='balanced')),
    'Decision tree (depth 3)': loo(lambda: DecisionTreeClassifier(max_depth=3, class_weight='balanced', random_state=0)),
    'Random forest (100 trees)': loo(lambda: RandomForestClassifier(n_estimators=100, class_weight='balanced', random_state=0)),
    'Flag every edit': np.ones(len(y), int),
    'Certificate (Prop. 2 + Lemma 1 + Prop. 2′)': cert_flag,
}
R['methods'] = {}
for name, p in methods.items():
    tp = int(((p == 1) & (y == 1)).sum()); fp = int(((p == 1) & (y == 0)).sum())
    fn = int(((p == 0) & (y == 1)).sum()); tn = int(((p == 0) & (y == 0)).sum())
    prec = tp / (tp + fp) if tp + fp else 0.0; rec = tp / (tp + fn)
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    acc = (tp + tn) / len(y)
    R['methods'][name] = dict(tp=tp, fp=fp, fn=fn, tn=tn, precision=prec, recall=rec, f1=f1,
                              accuracy=acc, recall_ci=cp(tp, tp + fn), acc_ci=cp(tp + tn, len(y)))
# exact McNemar: certificate vs random forest (correct/incorrect per edit)
cc = methods['Certificate (Prop. 2 + Lemma 1 + Prop. 2′)'] == y
rc = methods['Random forest (100 trees)'] == y
b = int((cc & ~rc).sum()); c = int((~cc & rc).sum())
R['mcnemar_cert_vs_rf'] = dict(cert_only_correct=b, rf_only_correct=c,
                               p_exact=stats.binomtest(b, b + c, 0.5).pvalue if b + c else 1.0)
# --- 4. E1 alignment (Table 3, verses with a merged pair): v2 100% vs GUI 60.6%, 144,504 chars
n_e1 = 144504; gui_ok = round(0.606 * n_e1)
R['E1'] = dict(n=n_e1, gui_correct=gui_ok, gui_ci=cp(gui_ok, n_e1), v2_correct=n_e1, v2_ci=cp(n_e1, n_e1),
               mcnemar_discordant=n_e1 - gui_ok, mcnemar_p='< 1e-300 (exact binomial on discordant pairs)')
# --- 5. Latency vs page length (Table 6, server medians, full-size images)
chars = np.array([64, 322, 1625, 265, 455, 1963]); server = np.array([0.82, 1.01, 4.15, 1.31, 1.47, 5.38])
client = np.array([1.89, 2.96, 8.91, 3.20, 3.88, 11.35]); tts = np.array([0.66, 0.80, 3.83, 1.09, 1.24, 5.01])
lr = stats.linregress(chars, server); tcrit = stats.t.ppf(0.975, len(chars) - 2)
rho = stats.spearmanr(chars, server)
R['latency_fit'] = dict(slope_s_per_1000chars=lr.slope * 1000,
                        slope_ci=[(lr.slope - tcrit * lr.stderr) * 1000, (lr.slope + tcrit * lr.stderr) * 1000],
                        intercept_s=lr.intercept, r2=lr.rvalue ** 2, p=lr.pvalue,
                        spearman_rho=rho.statistic, spearman_p=rho.pvalue, tts_share=[float(x) for x in tts / server])
json.dump(R, open('stats_results.json', 'w'), indent=1, default=float)

# ================= FIGURES =================
pages = ['Label', 'Paragraph', 'Full page', 'Symbols\n& digits', 'Polytonic\nparagraph', 'Polytonic\npage']
cer = [0.00, 0.00, 0.00, 0.38, 1.32, 1.99]; bcer = [0.00, 0.00, 0.00, 0.35, 0.00, 0.16]
fig, ax = plt.subplots(figsize=(6.3, 2.9))
x = np.arange(6); w = 0.38
ax.bar(x - w / 2, cer, w, color=C_ORANGE, label='Character error rate (strict)')
ax.bar(x + w / 2, bcer, w, color=C_BLUE, label='Braille-cell error rate (delivered)')
for i in range(6):
    ax.text(x[i] - w / 2, cer[i] + 0.03, f'{cer[i]:.2f}', ha='center', fontsize=7)
    ax.text(x[i] + w / 2, bcer[i] + 0.03, f'{bcer[i]:.2f}', ha='center', fontsize=7)
ax.set_xticks(x, pages); ax.set_ylabel('Error rate (%)'); ax.set_ylim(0, 2.3)
a, bb = R['CER_strict'], R['BCER']
ax.set_title(f'All pages: CER {100*a["rate"]:.2f}% [95% CI {100*a["ci"][0]:.2f}–{100*a["ci"][1]:.2f}]  vs  '
             f'Braille-cell error {100*bb["rate"]:.2f}% [{100*bb["ci"][0]:.2f}–{100*bb["ci"][1]:.2f}]', fontsize=8)
ax.legend(frameon=False, fontsize=8, loc='upper left')
fig.tight_layout(); fig.savefig('fig4_cer_vs_bcer.png'); plt.close(fig)

# Fig 4: certification coverage of the 46 real edits
br = p2['by_rule']
parts = [('Proposition 2 (same letter class)', br.get('Prop2', 0), C_BLUE),
         ('Lemma 1 (context-conditional)', br.get('Lemma1', 0), C_GREEN),
         ('Proposition 2′ (same symbol class)', br.get("Prop2'", 0), '#7fb3d5'),
         ('Not certified (all 3 change the Braille)', 46 - p2['certified'], C_RED)]
fig, ax = plt.subplots(figsize=(6.3, 1.9))
left = 0
for lab, v, col in parts:
    ax.barh(0, v, left=left, color=col, label=f'{lab}: {v}', edgecolor='white')
    if v >= 2: ax.text(left + v / 2, 0, str(v), ha='center', va='center', color='white', fontsize=9, fontweight='bold')
    left += v
cv = R['coverage']
ax.set_xlim(0, 46); ax.set_yticks([]); ax.set_xlabel('Real character-level OCR edits (n = 46)')
ax.set_title(f'Certified safe: {cv["k"]}/46 = {100*cv["rate"]:.1f}% '
             f'[95% CI {100*cv["ci"][0]:.1f}–{100*cv["ci"][1]:.1f}], false certifications: {cv["false_cert"]}', fontsize=8)
ax.legend(frameon=False, fontsize=7, ncol=2, loc='upper center', bbox_to_anchor=(0.5, -0.95))
fig.tight_layout(); fig.savefig('fig5_certificate_coverage.png', bbox_inches='tight'); plt.close(fig)

# Fig 5: certificate vs learned classifiers
names = list(R['methods']); short = ['Logistic\nregression', 'Decision\ntree', 'Random\nforest', 'Flag\nall', 'Certi-\nficate']
fig, axs = plt.subplots(1, 2, figsize=(6.6, 2.8))
xx = np.arange(len(names)); w = 0.26
for j, (key, col) in enumerate([('precision', C_GREY), ('recall', C_BLUE), ('f1', C_ORANGE)]):
    vals = [R['methods'][n][key] for n in names]
    axs[0].bar(xx + (j - 1) * w, vals, w, color=col, label={'f1': 'F1'}.get(key, key.capitalize()))
axs[0].set_xticks(xx, short, fontsize=7); axs[0].set_ylim(0, 1.12); axs[0].set_ylabel('Score')
axs[0].legend(frameon=False, fontsize=7, ncol=3, loc='upper left'); axs[0].set_title('(a) Precision, recall, F1 (LOO)', fontsize=8)
acc = [R['methods'][n]['accuracy'] for n in names]
lo = [acc[i] - R['methods'][n]['acc_ci'][0] for i, n in enumerate(names)]
hi = [R['methods'][n]['acc_ci'][1] - acc[i] for i, n in enumerate(names)]
axs[1].bar(xx, acc, 0.55, color=[C_GREY] * 4 + [C_BLUE], yerr=[lo, hi], capsize=3)
axs[1].set_xticks(xx, short, fontsize=7); axs[1].set_ylim(0, 1.12); axs[1].set_ylabel('Accuracy (95% CI)')
axs[1].set_title('(b) Accuracy on the 46 edits', fontsize=8)
fig.tight_layout(); fig.savefig('fig6_certificate_vs_ml.png'); plt.close(fig)

# Fig 6: latency vs page length
fig, ax = plt.subplots(figsize=(5.2, 3.0))
xs = np.linspace(0, 2050, 100)
yhat = lr.intercept + lr.slope * xs
n = len(chars); xm = chars.mean(); sxx = ((chars - xm) ** 2).sum()
resid = server - (lr.intercept + lr.slope * chars); s = np.sqrt((resid ** 2).sum() / (n - 2))
band = tcrit * s * np.sqrt(1 / n + (xs - xm) ** 2 / sxx)
ax.fill_between(xs, yhat - band, yhat + band, color=C_BLUE, alpha=0.15, label='95% CI of the fit')
ax.plot(xs, yhat, color=C_BLUE, lw=1.2, label=f'Server fit, R² = {lr.rvalue**2:.3f}')
ax.scatter(chars, server, color=C_BLUE, zorder=3, s=18, label='Server total (median)')
ax.scatter(chars, client, color=C_ORANGE, marker='s', zorder=3, s=18, label='Client round trip (median)')
ax.scatter(chars, tts, color=C_GREEN, marker='^', zorder=3, s=18, label='Speech synthesis (median)')
ax.set_xlabel('Characters on the page'); ax.set_ylabel('Latency (s)')
ax.legend(frameon=False, fontsize=7)
fig.tight_layout(); fig.savefig('fig7_latency_vs_length.png'); plt.close(fig)
print(json.dumps(R, indent=1, default=float))
