#!/usr/bin/env python3
"""
Learned filters trained at scale versus Algorithm 2.
Train: Iliad books 1-12 (held-out edits of heldout_iliad.py). Test: Iliad books 13-24 and the 46 real OCR edits.
Two feature sets: 'generic' (the character-class features of the real-edit dataset) and 'rich' (generic plus the
identities of both characters and base-letter/case agreement flags). The key safety metric is the number of
false-safe decisions: edits predicted not to change the Braille that do change it. Algorithm 2 has none by proof.
"""
import gzip, json, sys, unicodedata
import numpy as np
from scipy import stats
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import RandomForestClassifier, HistGradientBoostingClassifier
sys.path.insert(0, '.')
import braille_engine as be
import prop2prime_check as pc

def char_class(ch):
    if ch == '':
        return 'none'
    if unicodedata.category(ch) == 'Mn':
        return 'combining_mark'
    if ch.isspace():
        return 'space'
    if ch.isdigit():
        return 'digit'
    if 'GREEK' in (unicodedata.name(ch, '') or ''):
        return 'greek_letter'
    return 'other'

def base(s):
    return ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn')

def feats(op, gt, ocr, prev, nxt, rich):
    f = {'op=' + op: 1, 'lc=' + char_class(prev): 1, 'rc=' + char_class(nxt): 1,
         'gc=' + char_class(gt[:1]): 1, 'oc=' + char_class(ocr[:1]): 1,
         'diacritic_only': int(bool(gt and ocr and base(gt) == base(ocr) and base(gt) != '')),
         'at_diph': int(bool(prev and gt and 'GREEK' in unicodedata.name(prev, '') and 'GREEK' in unicodedata.name(gt[0], ''))),
         'len_gt': len(gt), 'len_ocr': len(ocr)}
    if rich:
        f['g=' + gt] = 1; f['o=' + ocr] = 1
        f['same_base'] = int(base(gt).lower() == base(ocr).lower() and base(gt) != '')
        f['same_case'] = int(gt.isupper() == ocr.isupper())
    return f

rows = [json.loads(l) for l in gzip.open('heldout_edits.jsonl.gz', 'rt', encoding='utf-8')]
tr = [r for r in rows if r['book'] <= 12]; te = [r for r in rows if r['book'] > 12]
real = json.load(open('edit_dataset.json'))
gt_text = open('ground_truth.txt', encoding='utf-8').read()
S, _ = pc.symbol_classes()

def cert_real(e):
    gt, oc = e['gt_span'], e['ocr_span']
    if e['op'] != 'replace' or len(gt) != 1 or len(oc) != 1:
        return False
    g1, g2 = be._greek_letter(gt), be._greek_letter(oc)
    if g1 is not None and g1 == g2:
        return True
    if gt in S and oc in S and be.PUNCT_CELL[gt] == be.PUNCT_CELL[oc]:
        return True
    occ = [i for i, c in enumerate(gt_text) if c == gt]
    return bool(occ) and all(pc.lemma1_safe(gt, oc, gt_text[i + 1] if i + 1 < len(gt_text) else '') for i in occ)

def real_feats(e, rich):
    # the real dataset stores only the classes of the neighbours; use a representative character of that class
    rep = {'greek_letter': 'α', 'space': ' ', 'other': ',', 'digit': '1', 'none': '', 'combining_mark': '́'}
    return feats(e['op'], e['gt_span'], e['ocr_span'], rep[e['left_ctx_class']], rep[e['right_ctx_class']], rich)

def summary(y, p):
    tp = int(((p == 1) & (y == 1)).sum()); fp = int(((p == 1) & (y == 0)).sum())
    fn = int(((p == 0) & (y == 1)).sum()); tn = int(((p == 0) & (y == 0)).sum())
    prec = tp / (tp + fp) if tp + fp else 0.0; rec = tp / (tp + fn) if tp + fn else 0.0
    return dict(tp=tp, fp=fp, fn_false_safe=fn, tn=tn, precision=prec, recall=rec,
                f1=2 * prec * rec / (prec + rec) if prec + rec else 0.0, accuracy=(tp + tn) / len(y))

MODELS = {
    'Logistic regression': lambda: LogisticRegression(max_iter=2000, class_weight='balanced'),
    'Decision tree': lambda: DecisionTreeClassifier(class_weight='balanced', random_state=0),
    'Random forest': lambda: RandomForestClassifier(n_estimators=200, class_weight='balanced', n_jobs=-1, random_state=0),
    'Gradient boosting': lambda: HistGradientBoostingClassifier(class_weight='balanced', random_state=0),
}
res = {'n_train': len(tr), 'n_test_heldout': len(te), 'n_real': len(real),
       'train_positive_rate': float(np.mean([r['cells_changed'] for r in tr]))}
y_te = np.array([int(r['cells_changed']) for r in te]); y_re = np.array([int(e['impacted']) for e in real])
for rich in (False, True):
    dv = DictVectorizer(sparse=False)
    Xtr = dv.fit_transform([feats('replace', r['gt'], r['ocr'], r['prev'], r['nxt'], rich) for r in tr])
    Xte = dv.transform([feats('replace', r['gt'], r['ocr'], r['prev'], r['nxt'], rich) for r in te])
    Xre = dv.transform([real_feats(e, rich) for e in real])
    ytr = np.array([int(r['cells_changed']) for r in tr])
    for name, mk in MODELS.items():
        m = mk().fit(Xtr, ytr)
        key = f"{name} ({'rich' if rich else 'generic'})"
        res[key] = {'heldout': summary(y_te, m.predict(Xte)), 'real46': summary(y_re, m.predict(Xre))}
        print(key, res[key]['heldout']['fn_false_safe'], round(res[key]['heldout']['accuracy'], 4),
              '| real', res[key]['real46'])
p_cert_te = np.array([0 if r['rule'] else 1 for r in te])
p_cert_re = np.array([0 if cert_real(e) else 1 for e in real])
res['Algorithm 2'] = {'heldout': summary(y_te, p_cert_te), 'real46': summary(y_re, p_cert_re)}
print('Algorithm 2', res['Algorithm 2'])
# exact McNemar on the real edits: Algorithm 2 vs the best rich model
best = max((k for k in res if k.endswith('(rich)')), key=lambda k: res[k]['real46']['accuracy'])
res['best_rich_on_real'] = best
json.dump(res, open('ml_heldout_results.json', 'w'), indent=1)
