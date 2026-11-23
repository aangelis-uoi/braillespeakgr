#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Build a labelled dataset of real OCR character-level edits (ground truth vs the
actually-recognised text of the 6 E3 test pages) and whether each edit, in isolation,
changes the Braille cell sequence produced by braille_engine.transcribe.

Label is computed by a controlled counterfactual: take the ground-truth string,
splice in ONLY the OCR's replacement text at that one edit span (leaving every other
character as ground truth), and compare the resulting Braille cells to the Braille
cells of the untouched ground truth. This isolates the effect of exactly one edit.
"""
import difflib, json, os, re, sys, unicodedata

ROOT = '/tmp/proto/BrailleSpeakGR_prototype'
sys.path.insert(0, ROOT)
from braille_engine import transcribe  # noqa: E402

RESULTS_DIR = os.path.join(ROOT, 'measurements', 'results_e3_v5_full', 'ocr_texts')
TRUTH_PATH = os.path.join(ROOT, 'measurements', 'ground_truth.txt')


def norm(s):
    return re.sub(r'\s+', ' ', unicodedata.normalize('NFC', s)).strip()


def parse_truth(path):
    txt = open(path, encoding='utf-8-sig').read()
    parts = re.split(r'^=== (.+?) ===\s*$', txt, flags=re.M)
    return {parts[i]: parts[i + 1].strip('\n') for i in range(1, len(parts) - 1, 2)}


def cells(text):
    return transcribe(norm(text))['braille']


def char_class(ch):
    if ch == '':
        return 'none'
    cat = unicodedata.category(ch)
    if cat == 'Mn':
        return 'combining_mark'
    if ch.isspace():
        return 'space'
    if ch.isdigit():
        return 'digit'
    if 'GREEK' in (unicodedata.name(ch, '') or ''):
        return 'greek_letter'
    return 'other'


def is_diacritic_only_pair(a, b):
    """True if a and b strip to the identical base letter via NFD-minus-Mn."""
    def base(s):
        return ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn')
    return base(a) == base(b) and base(a) != ''


def main():
    truth = parse_truth(TRUTH_PATH)
    rows = []
    for fn in sorted(os.listdir(RESULTS_DIR)):
        if not fn.endswith('.txt'):
            continue
        name = fn[:-4]
        if name not in truth:
            print('skip (no truth):', name)
            continue
        gt = norm(truth[name])
        ocr = norm(open(os.path.join(RESULTS_DIR, fn), encoding='utf-8').read())
        gt_cells = cells(gt)
        sm = difflib.SequenceMatcher(None, gt, ocr, autojunk=False)
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == 'equal':
                continue
            a_span, b_span = gt[i1:i2], ocr[j1:j2]
            # counterfactual splice: replace only this span in the ground truth
            spliced = gt[:i1] + b_span + gt[i2:]
            impacted = cells(spliced) != gt_cells
            left_ctx = gt[max(0, i1 - 1):i1]
            right_ctx = gt[i2:i2 + 1]
            rows.append({
                'page': name,
                'op': tag,
                'gt_span': a_span,
                'ocr_span': b_span,
                'span_len_gt': i2 - i1,
                'span_len_ocr': j2 - j1,
                'left_ctx_class': char_class(left_ctx[-1] if left_ctx else ''),
                'right_ctx_class': char_class(right_ctx[0] if right_ctx else ''),
                'gt_span_class': char_class(a_span[0] if a_span else ''),
                'ocr_span_class': char_class(b_span[0] if b_span else ''),
                'diacritic_only': any(is_diacritic_only_pair(x, y) for x in (a_span or ' ') for y in (b_span or ' ')) if a_span and b_span else False,
                'at_diphthong_boundary': bool(a_span) and left_ctx and _greek(left_ctx) and _greek(a_span[0:1]),
                'impacted': impacted,
            })
    print(f'{len(rows)} edits extracted from {len(truth)} pages ground truth')
    n_imp = sum(r['impacted'] for r in rows)
    print(f'{n_imp} impact Braille output ({100*n_imp/len(rows):.1f}%), {len(rows)-n_imp} do not')
    json.dump(rows, open('/tmp/proto/edit_dataset.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=2)


def _greek(s):
    return bool(s) and 'GREEK' in (unicodedata.name(s[0], '') or '')


if __name__ == '__main__':
    main()
