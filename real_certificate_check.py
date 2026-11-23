import json, sys
import numpy as np
from sklearn.metrics import precision_score, recall_score, f1_score, confusion_matrix

sys.path.insert(0, '/tmp/proto/BrailleSpeakGR_prototype')
from braille_engine import _greek_letter

d = json.load(open('edit_dataset.json'))
y = np.array([1 if x['impacted'] else 0 for x in d])

def certificate_predicts_impacted(x):
    gt, ocr = x['gt_span'], x['ocr_span']
    # Prop 2 only applies to single-character like-for-like substitutions
    if x['op'] != 'replace' or len(gt) != 1 or len(ocr) != 1:
        return 1  # not covered by the certificate -> must be treated as potentially impacted
    g1, g2 = _greek_letter(gt), _greek_letter(ocr)
    if g1 is None or g2 is None:
        return 1  # not a classified Greek letter on at least one side -> not covered, treat as at-risk
    return 0 if g1 == g2 else 1  # certified safe iff identical 4-tuple

preds = np.array([certificate_predicts_impacted(x) for x in d])
cm = confusion_matrix(y, preds, labels=[0,1])
p = precision_score(y, preds, zero_division=0)
r = recall_score(y, preds, zero_division=0)
f1 = f1_score(y, preds, zero_division=0)
print("--- Real Proposition-2 certificate (exact code, not proxy) ---")
print("confusion matrix [[TN FP][FN TP]]:\n", cm)
print(f"precision={p:.3f} recall={r:.3f} f1={f1:.3f}")
print("flagged as not-certified-safe (predicted impacted):", preds.sum(), "/", len(preds))
# sanity: show which true-impacted ones were caught
for x, pr in zip(d, preds):
    if x['impacted']:
        print(" TRUE IMPACTED:", x['gt_span'], '->', x['ocr_span'], 'op=', x['op'], 'predicted_impacted=', pr)
