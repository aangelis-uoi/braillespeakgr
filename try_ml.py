import json
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import LeaveOneOut
from sklearn.metrics import precision_score, recall_score, f1_score, confusion_matrix
from sklearn.preprocessing import OneHotEncoder

d = json.load(open('edit_dataset.json'))
y = np.array([1 if x['impacted'] else 0 for x in d])
print("n =", len(d), " positives =", y.sum())

cat_feats = ['op','left_ctx_class','right_ctx_class','gt_span_class','ocr_span_class']
bool_feats = ['diacritic_only','at_diphthong_boundary']
num_feats = ['span_len_gt','span_len_ocr']

cat_rows = [[x[f] for f in cat_feats] for x in d]
enc = OneHotEncoder(sparse_output=False, handle_unknown='ignore')
X_cat = enc.fit_transform(cat_rows)
X_bool = np.array([[int(x[f]) for f in bool_feats] for x in d])
X_num = np.array([[x[f] for f in num_feats] for x in d], dtype=float)
X = np.hstack([X_cat, X_bool, X_num])
print("feature dim:", X.shape)

loo = LeaveOneOut()

def eval_model(name, make_model):
    preds = np.zeros(len(y), dtype=int)
    for tr, te in loo.split(X):
        if y[tr].sum() == 0:
            # can't train a classifier with a single class present in training fold in general case; model will just predict majority
            preds[te] = 0
            continue
        m = make_model()
        try:
            m.fit(X[tr], y[tr])
            preds[te] = m.predict(X[te])[0]
        except Exception as e:
            preds[te] = 0
    cm = confusion_matrix(y, preds, labels=[0,1])
    p = precision_score(y, preds, zero_division=0)
    r = recall_score(y, preds, zero_division=0)
    f1 = f1_score(y, preds, zero_division=0)
    print(f"--- {name} ---")
    print("confusion matrix [ [TN FP] [FN TP] ]:\n", cm)
    print(f"precision={p:.3f} recall={r:.3f} f1={f1:.3f}")
    return preds

p1 = eval_model("Logistic Regression (balanced)", lambda: LogisticRegression(max_iter=1000, class_weight='balanced'))
p2 = eval_model("Decision Tree (depth=3, balanced)", lambda: DecisionTreeClassifier(max_depth=3, class_weight='balanced', random_state=0))
p3 = eval_model("Random Forest (balanced)", lambda: RandomForestClassifier(n_estimators=100, class_weight='balanced', random_state=0))

# Baseline: the deterministic certificate itself (Proposition 2 logic approximated via at_diphthong_boundary / diacritic_only / class-change features)
# A char substitution is "certified safe" (NOT impacted) iff gt_span_class == ocr_span_class AND NOT diacritic_only-affecting AND NOT at_diphthong_boundary-crossing in the specific sense used in certify.py
# As a simple proxy rule from the available fields: impacted iff (gt_span_class != ocr_span_class) OR diacritic_only OR at_diphthong_boundary OR op=='delete'
rule_preds = np.array([
    1 if (x['gt_span_class'] != x['ocr_span_class'] or x['diacritic_only'] or x['at_diphthong_boundary'] or x['op']=='delete') else 0
    for x in d
])
cm = confusion_matrix(y, rule_preds, labels=[0,1])
p = precision_score(y, rule_preds, zero_division=0)
r = recall_score(y, rule_preds, zero_division=0)
f1 = f1_score(y, rule_preds, zero_division=0)
print("--- Deterministic rule-based proxy (no learning) ---")
print("confusion matrix:\n", cm)
print(f"precision={p:.3f} recall={r:.3f} f1={f1:.3f}")
print("rule positives:", rule_preds.sum())
