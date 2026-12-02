#!/usr/bin/env python3
"""
Proposition 2' (certified-safe substitution within a symbol class) and the combined
certificate (Proposition 2 + Lemma 1 + Proposition 2') on the 46 real OCR edits.

Proposition 2'. Let S be the set of characters that (a) are NFC-stable, (b) are not
whitespace, digits, ASCII Latin letters, '_' or the two accent signs of the elision rule,
(c) are not classified as Greek letters (_greek_letter(s) is None), (d) are not word
separators of the all-capitals scan (WORD_END), and (e) are keys of PUNCT_CELL.
Algorithm 1 reads a character of S only through PUNCT_CELL[s] when it is at the scan
position, and only through _greek_letter(.) (= None) or membership in WORD_END (= False)
when it is a neighbour or is passed over by the capitals scan. Hence, for s, s' in S with
PUNCT_CELL[s] == PUNCT_CELL[s'], substituting one for the other at one position leaves the
cells and the position map unchanged (Theorem 1 with phi'(s) = PUNCT_CELL[s]).

This script (1) builds S and its classes from the engine itself, (2) checks every pair in
every multi-member class exhaustively against left/right contexts and inside all-capitals
words, and (3) applies the combined certificate to the 46 real edits.
"""
import itertools, json, sys, unicodedata
sys.path.insert(0, '.')
import braille_engine as be
from braille_engine import _greek_letter, build_position_map

EXCLUDE = set(' \n\t\r') | set(be.DIGIT_CELL) | {'_', '´', '΄'} | set(be.WORD_END)


def symbol_classes():
    S = []
    for s in be.PUNCT_CELL:
        if s in EXCLUDE or (s.isascii() and s.lower() in be.LATIN_CELL):
            continue
        if _greek_letter(s) is not None or unicodedata.normalize('NFC', s) != s:
            continue
        S.append(s)
    cls = {}
    for s in S:
        cls.setdefault(be.PUNCT_CELL[s], []).append(s)
    return S, cls


def out(t):
    r = build_position_map(t)
    return r['cells'], r['pm_start'], r['pm_end']


LEFT = ['', 'α', 'Α', 'ά', 'ε', 'ΑΒ', 'ab', '3', ' ', '.', ',', '_', '«', 'λόγ', 'ΛΟΓ', 'ἀλλ']
RIGHT = ['', 'α', 'ι', 'υ', 'Α', 'ϊ', ' ', '.', ',', '3', 'b', '_', '»', '\n', 'ου', 'ΟΥ']


def exhaustive(cls):
    checks = viol = caps = 0
    for cell, members in cls.items():
        for a, b in itertools.permutations(members, 2):
            for L in LEFT:
                for R in RIGHT:
                    checks += 1
                    if out(L + a + R) != out(L + b + R):
                        viol += 1
            # inside an all-capitals word (capitals scan passes over the symbol)
            for w in ['ΑΒ{}ΓΔ', 'ΛΟΓ{}ΟΣ ΑΒ', 'ΕΛΛΑΣ{}', 'Α{}Β.']:
                caps += 1
                if out(w.format(a)) != out(w.format(b)):
                    viol += 1
    return checks, caps, viol


def lemma1_safe(gt, oc, nxt):
    g1, g2 = _greek_letter(gt), _greek_letter(oc)
    if g1 is None or g2 is None or g1[:3] != g2[:3]:
        return False
    # the character with marks=False must fail its own diphthong look-ahead at i+1
    g3 = _greek_letter(nxt) if nxt else None
    return g3 is None or g3[2] or (g1[0], g3[0]) not in be.DIPHTHONG_CELL


def main():
    S, cls = symbol_classes()
    multi = {k: v for k, v in cls.items() if len(v) > 1}
    checks, caps, viol = exhaustive(multi)
    print('symbol set S:', len(S), 'code points;', len(cls), 'classes;', len(multi), 'multi-member')
    for k, v in multi.items():
        print('  class', k, [f'U+{ord(c):04X}' for c in v])
    print(f'Prop 2\' exhaustive: {checks} context checks + {caps} capitals-scan checks, violations: {viol}')

    d = json.load(open('edit_dataset.json'))
    gt_text = open('ground_truth.txt', encoding='utf-8').read()
    rows = []
    for e in d:
        gt, oc = e['gt_span'], e['ocr_span']
        rule = None
        if e['op'] == 'replace' and len(gt) == 1 and len(oc) == 1:
            g1, g2 = _greek_letter(gt), _greek_letter(oc)
            if g1 is not None and g1 == g2:
                rule = 'Prop2'
            elif gt in S and oc in S and be.PUNCT_CELL[gt] == be.PUNCT_CELL[oc]:
                rule = "Prop2'"
            else:
                # Lemma 1 needs the actual next character in the source: check every occurrence of gt
                occ = [i for i, c in enumerate(gt_text) if c == gt]
                if occ and all(lemma1_safe(gt, oc, gt_text[i + 1] if i + 1 < len(gt_text) else '') for i in occ):
                    rule = 'Lemma1'
        rows.append((e, rule))
    from collections import Counter
    c = Counter(r for _, r in rows)
    certified = sum(1 for _, r in rows if r)
    false_cert = sum(1 for e, r in rows if r and e['impacted'])
    uncert_impacted = sum(1 for e, r in rows if not r and e['impacted'])
    print('certified by rule:', dict(c))
    print(f'certified {certified}/46, false certifications {false_cert}, uncertified {46 - certified} '
          f'of which impacted {uncert_impacted}')
    json.dump({'S_size': len(S), 'classes': {k: v for k, v in cls.items()},
               'exhaustive_context_checks': checks, 'capitals_checks': caps, 'violations': viol,
               'by_rule': dict(c), 'certified': certified, 'false_certifications': false_cert,
               'uncertified': 46 - certified, 'uncertified_impacted': uncert_impacted},
              open('prop2prime_results.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
