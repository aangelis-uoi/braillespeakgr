"""Combined certificate for v51: Proposition 2 (letters) + Proposition 2' (symbol classes) + Lemma 1 (context)."""
import json, os, sys, unicodedata
import _paths
import numpy as np
from sklearn.metrics import precision_score, recall_score, f1_score, confusion_matrix
import braille_engine as be
from braille_engine import _greek_letter, DIPHTHONG_CELL, PUNCT_CELL

def symbol_class(ch):
    """phi' : defined only for characters that (a) reach the PUNCT_CELL branch and (b) share their cell with another such character."""
    if ch not in PUNCT_CELL or ch in ' \n\t\r' or ch.isdigit() or ch == '_': return None
    if _greek_letter(ch) is not None or (ch.lower() in be.LATIN_CELL and ch.isascii()): return None
    cell = PUNCT_CELL[ch]
    members = [c for c in PUNCT_CELL if c not in ' \n\t\r' and not c.isdigit() and c != '_'
               and _greek_letter(c) is None and not (c.lower() in be.LATIN_CELL and c.isascii())
               and PUNCT_CELL[c] == cell]
    return cell if len(members) > 1 else None

def diphthong_would_fire(low, nxt):
    if nxt is None: return False
    g = _greek_letter(nxt)
    return g is not None and (not g[2]) and (low, g[0]) in DIPHTHONG_CELL

gt = open(_paths.GROUND_TRUTH, encoding='utf-8').read()

def lemma1_all_occurrences(a, b):
    g1, g2 = _greek_letter(a), _greek_letter(b)
    if g1 is None or g2 is None: return False
    if g1[0] != g2[0] or g1[1] != g2[1] or g1[2] != g2[2] or g1[3] == g2[3]: return False
    low_false = g1[0]  # same base letter; the marks=False side
    idxs = [i for i in range(len(gt)) if gt[i] == a]
    if not idxs: return False
    return all(not diphthong_would_fire(low_false, gt[i+1] if i+1 < len(gt) else None) for i in idxs)

def classify(x):
    a, b = x['gt_span'], x['ocr_span']
    if x['op'] != 'replace' or len(a) != 1 or len(b) != 1: return None
    g1, g2 = _greek_letter(a), _greek_letter(b)
    if g1 is not None and g1 == g2: return 'P2'
    s1, s2 = symbol_class(a), symbol_class(b)
    if s1 is not None and s1 == s2: return "P2'"
    if lemma1_all_occurrences(a, b): return 'L1'
    return None

d = json.load(open(os.path.join(_paths.HERE, 'edit_dataset.json')))
y = np.array([1 if x['impacted'] else 0 for x in d])
labels = [classify(x) for x in d]
cert = np.array([l is not None for l in labels])
from collections import Counter
print('by rule:', Counter(labels))
print('certified:', cert.sum(), '/', len(d), f'({100*cert.sum()/len(d):.1f}%)', ' false certifications:', int((cert & (y==1)).sum()))
pred_impacted = (~cert).astype(int)
print('confusion [[TN FP][FN TP]]:\n', confusion_matrix(y, pred_impacted, labels=[0,1]))
print('precision %.3f recall %.3f f1 %.3f' % (precision_score(y,pred_impacted), recall_score(y,pred_impacted), f1_score(y,pred_impacted)))
# per-type coverage
ty = {}
for x, l in zip(d, labels):
    ty.setdefault((x['gt_span'], x['ocr_span']), [0, 0, l]); ty[(x['gt_span'], x['ocr_span'])][0] += 1; ty[(x['gt_span'], x['ocr_span'])][1] += (l is not None)
print('types:', len(ty), 'certified types:', sum(1 for v in ty.values() if v[1]))
for t, v in ty.items(): print(' ', [f"U+{ord(s):04X}" if s else '-' for s in t], v)
# Prop 2 only / without L1, without P2' for reference
print('without Prop 2\':', sum(1 for l in labels if l in ('P2','L1')))
