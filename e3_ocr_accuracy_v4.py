#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
E3 - OCR error rate of the deployed pipeline (no human participants).

Sends each image of a folder to /process (header X-Bench-Token, environment variable
BENCH_TOKEN), takes the recognised text the service returns ('greek_text', NFC) and
compares it with the ground truth of ground_truth.txt (sections '=== name ===' with the
same name as the image file without extension).

Metrics per image (whitespace and line breaks collapsed to single spaces, NFC):
  CER       character error rate = Levenshtein distance / number of ground-truth characters
  CER_base  the same after removing combining marks (accents, breathings) - shows how much of
            the error is in diacritics
  CER_fold  the same with all apostrophe-like marks (U+02BC, U+1FBD, U+1FBF, U+2019, ') treated as one symbol:
            the elision mark of Greek text has several look-alike code points, and a difference between
            them is not a reading error
  CER_fold_base  apostrophes folded and diacritics removed: what matters when accents and breathings
            are not written in the Braille output
  BER       Braille cell error rate: the ground truth and the recognised text are both transcribed with the project's Braille
            engine (braille_engine.py in the folder above this script) and the two cell sequences are compared; this is the
            error that reaches the reader of the Braille output (look-alike apostrophes give the same cell; an accent or
            breathing matters only where it decides diphthong or hiatus)
  WER       word error rate on space-separated words
  WER_fold  the same with the apostrophes folded
The overall value is micro-averaged (total edits / total ground-truth units).  The recognised
texts are saved so that the errors can be inspected.  Use --reps > 1 to check that the OCR
output is stable (the worst repetition is reported).

Usage (one line):
  py e3_ocr_accuracy.py --url https://SERVICE.run.app --images measurements\\images
      --truth measurements\\ground_truth.txt --out measurements\\results_e3_rendered
"""
import argparse, collections, csv, difflib, glob, json, mimetypes, os, re, sys, unicodedata, uuid
import urllib.request, urllib.error


def norm(s):
    return re.sub(r'\s+', ' ', unicodedata.normalize('NFC', s)).strip()


def strip_marks(s):
    return unicodedata.normalize('NFC', ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn'))


APOS = {'\u02bc', '\u1fbd', '\u1fbf', '\u2019', "'"}


def fold(s):
    return ''.join("'" if c in APOS else c for c in s)


def lev(a, b):
    """Levenshtein distance between two sequences (two-row dynamic programming)."""
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def braille_cells(text):
    here = os.path.dirname(os.path.abspath(__file__))
    for d in (os.path.dirname(here), here, os.getcwd()):
        if os.path.exists(os.path.join(d, 'braille_engine.py')):
            sys.path.insert(0, d); break
    from braille_engine import transcribe
    return list(transcribe(unicodedata.normalize('NFC', norm(text)))['braille'])


def parse_truth(path):
    txt = open(path, encoding='utf-8-sig').read()
    parts = re.split(r'^=== (.+?) ===\s*$', txt, flags=re.M)
    return {parts[i]: parts[i + 1].strip('\n') for i in range(1, len(parts) - 1, 2)}


def multipart(field, filename, data, ctype):
    b = uuid.uuid4().hex
    head = (f'--{b}\r\nContent-Disposition: form-data; name="{field}"; filename="{filename}"\r\n'
            f'Content-Type: {ctype}\r\n\r\n').encode('utf-8')
    return head + data + f'\r\n--{b}--\r\n'.encode('utf-8'), f'multipart/form-data; boundary={b}'


def recognise(url, token, path):
    data = open(path, 'rb').read()
    body, ct = multipart('image', os.path.basename(path), data, mimetypes.guess_type(path)[0] or 'image/jpeg')
    req = urllib.request.Request(url.rstrip('/') + '/process?audio=0', data=body, method='POST',      # no speech is needed for the OCR test
                                 headers={'Content-Type': ct, 'X-Bench-Token': token})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            j = json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        raise SystemExit(f'HTTP {e.code} for {path} (check the token and the URL)')
    if not j.get('success'):
        raise SystemExit(f'service error for {path}: {j.get("error")}')
    return j.get('greek_text', '')


def score(gt, ocr):
    g, o = norm(gt), norm(ocr)
    gb, ob = strip_marks(g), strip_marks(o)
    gw, ow = g.split(' '), o.split(' ')
    return {'gt_chars': len(g), 'ocr_chars': len(o), 'char_edits': lev(g, o), 'base_edits': lev(gb, ob), 'fold_edits': lev(fold(g), fold(o)), 'foldbase_edits': lev(strip_marks(fold(g)), strip_marks(fold(o))),
            'wordfold_edits': lev(fold(g).split(' '), fold(o).split(' ')),
            'braille_cells': len(braille_cells(gt)), 'braille_edits': lev(braille_cells(gt), braille_cells(ocr)),
            'gt_words': len(gw), 'word_edits': lev(gw, ow)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--url', required=True); ap.add_argument('--images', required=True)
    ap.add_argument('--truth', required=True); ap.add_argument('--reps', type=int, default=1)
    ap.add_argument('--out', default='results_e3')
    a = ap.parse_args()
    token = os.environ.get('BENCH_TOKEN', '')
    if not token:
        sys.exit('Set the environment variable BENCH_TOKEN first.')
    truth = parse_truth(a.truth)
    paths = sorted(p for ext in ('*.jpg', '*.jpeg', '*.png', '*.webp') for p in glob.glob(os.path.join(a.images, ext)))
    os.makedirs(os.path.join(a.out, 'ocr_texts'), exist_ok=True)
    rows = []; confusions = collections.Counter()
    for p in paths:
        name = os.path.splitext(os.path.basename(p))[0]
        if name not in truth:
            print(f'  {name}: no ground truth section, skipped'); continue
        worst = None; texts = []
        for k in range(a.reps):
            t = recognise(a.url, token, p); texts.append(t)
            s = score(truth[name], t)
            if worst is None or s['char_edits'] > worst['char_edits']:
                worst = s; worst_text = t
        stable = len(set(norm(t) for t in texts)) == 1
        open(os.path.join(a.out, 'ocr_texts', name + '.txt'), 'w', encoding='utf-8').write(worst_text)
        r = dict(image=name, stable=stable, **worst)
        r['CER'] = r['char_edits'] / r['gt_chars']; r['CER_base'] = r['base_edits'] / r['gt_chars']; r['CER_fold'] = r['fold_edits'] / r['gt_chars']; r['CER_foldbase'] = r['foldbase_edits'] / r['gt_chars']; r['WER_fold'] = r['wordfold_edits'] / r['gt_words']; r['BER'] = r['braille_edits'] / r['braille_cells']
        r['WER'] = r['word_edits'] / r['gt_words']
        # first differences, for inspection
        g, o = norm(truth[name]), norm(worst_text)
        sm = difflib.SequenceMatcher(None, g, o, autojunk=False)
        ops = [(tag, g[i1:i2], o[j1:j2]) for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag != 'equal']
        r['first_differences'] = ' | '.join(f'{tag}: "{a_}" -> "{b_}"' for tag, a_, b_ in ops)[:1500]
        for tag, a_, b_ in ops:
            if len(a_) <= 3 and len(b_) <= 3:
                confusions[(a_, b_)] += 1
        rows.append(r); print(f'  {name}: CER {r["CER"]:.4f}  CER_fold {r["CER_fold"]:.4f}  CER_foldbase {r["CER_foldbase"]:.4f}  BER {r["BER"]:.4f}  WER {r["WER"]:.4f}  WER_fold {r["WER_fold"]:.4f}')
    if not rows:
        sys.exit('No image matched a ground-truth section.')
    tot = {k: sum(r[k] for r in rows) for k in ('gt_chars', 'char_edits', 'base_edits', 'fold_edits', 'foldbase_edits', 'gt_words', 'word_edits', 'wordfold_edits', 'braille_cells', 'braille_edits')}
    overall = {'CER': tot['char_edits'] / tot['gt_chars'], 'CER_fold': tot['fold_edits'] / tot['gt_chars'], 'CER_foldbase': tot['foldbase_edits'] / tot['gt_chars'], 'CER_base': tot['base_edits'] / tot['gt_chars'], 'WER': tot['word_edits'] / tot['gt_words'], 'WER_fold': tot['wordfold_edits'] / tot['gt_words'], 'BER': tot['braille_edits'] / tot['braille_cells']}
    cols = ['image', 'gt_chars', 'ocr_chars', 'char_edits', 'CER', 'fold_edits', 'CER_fold', 'foldbase_edits', 'CER_foldbase', 'braille_cells', 'braille_edits', 'BER', 'base_edits', 'CER_base', 'gt_words', 'word_edits', 'WER', 'wordfold_edits', 'WER_fold', 'stable', 'first_differences']
    with open(os.path.join(a.out, 'ocr_accuracy.csv'), 'w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction='ignore'); w.writeheader(); w.writerows(rows)
    json.dump({'url': a.url, 'reps': a.reps, 'overall_micro': overall, 'totals': tot, 'confusions': [[x, y, n] for (x, y), n in confusions.most_common()], 'per_image': rows}, open(os.path.join(a.out, 'ocr_accuracy.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    lines = ['# E3 OCR error rates', '', '| image | chars | CER strict | CER apostrophes folded | CER folded, no diacritics | Braille cell error rate | WER strict | WER apostrophes folded | stable |', '|---|---|---|---|---|---|---|---|---|']
    for r in rows:
        lines.append(f"| {r['image']} | {r['gt_chars']} | {100*r['CER']:.2f}% | {100*r['CER_fold']:.2f}% | {100*r['CER_foldbase']:.2f}% | {100*r['BER']:.2f}% | {100*r['WER']:.2f}% | {100*r['WER_fold']:.2f}% | {r['stable']} |")
    lines.append(f"| ALL (micro-average) | {tot['gt_chars']} | {100*overall['CER']:.2f}% | {100*overall['CER_fold']:.2f}% | {100*overall['CER_foldbase']:.2f}% | {100*overall['BER']:.2f}% | {100*overall['WER']:.2f}% | {100*overall['WER_fold']:.2f}% | |")
    lines += ['', 'Most frequent differences (ground truth -> OCR):', '', '| ground truth | OCR | count | code points |', '|---|---|---|---|']
    cp = lambda t: ' '.join('U+%04X' % ord(c) for c in t) or '(none)'
    for (x, y), n in confusions.most_common(12):
        lines.append(f"| {x or '(none)'} | {y or '(none)'} | {n} | {cp(x)} -> {cp(y)} |")
    open(os.path.join(a.out, 'ocr_accuracy.md'), 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
    print('\n'.join(lines)); print('\nwritten to', a.out)


if __name__ == '__main__':
    main()
