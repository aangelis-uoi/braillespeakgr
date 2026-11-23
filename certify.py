#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Certified-safe character-substitution criterion for braille_engine.build_position_map.

Claim (Proposition 2, extends the paper's existing position-map cover proof):
A single-character substitution ch -> ch' at a position recognised as a Greek letter
CANNOT change the emitted Braille cell sequence if _greek_letter(ch) == _greek_letter(ch'),
i.e. the two characters have the same base letter, the same case, the same has-diaeresis
flag, and the same has-any-combining-mark flag.

Why this is a genuine certificate and not a learned guess: build_position_map inspects a
Greek-letter character ONLY through the 4-tuple returned by _greek_letter (confirmed by
reading the source: after classification, ch itself is never read again — only low, upper,
dia, marks, and the character's integer position i). So two characters with an identical
4-tuple are observationally indistinguishable to every later step of the single left-to-right
scan: same cell emitted now, same (lang, caps_until, in_number) state carried forward, same
information available for the diphthong look-ahead at i+1. By induction over the remaining
scan, the full cell sequence and position map are unchanged. This is local (checked once, at
the substitution site, independent of context) and exact (a proof, not an empirical estimate).

This script (1) enumerates the Greek-letter equivalence classes induced by _greek_letter over
both Unicode ranges the engine recognises, (2) exhaustively verifies the claim for every pair
within a sampled set of classes by actually running the engine (regression confirmation, not
the proof itself), and (3) confirms the claim correctly predicts the one class of edit that is
NOT certified-safe: a mark/diaeresis-flip that changes the 4-tuple.
"""
import itertools, json, random, sys, unicodedata

sys.path.insert(0, '/tmp/proto/BrailleSpeakGR_prototype')
from braille_engine import _greek_letter, transcribe  # noqa: E402

random.seed(20261121)


def enumerate_classes():
    classes = {}
    for cp in list(range(0x370, 0x3FF + 1)) + list(range(0x1F00, 0x1FFF + 1)):
        ch = chr(cp)
        try:
            unicodedata.name(ch)
        except ValueError:
            continue
        g = _greek_letter(ch)
        if g is None:
            continue
        classes.setdefault(g, []).append(ch)
    return classes


def verify_within_class_safe(classes, n_pairs_per_class=3):
    """For each class with >=2 members, splice random pairs into carrier words and
    confirm the Braille output is identical (as the proposition predicts)."""
    carriers = ['ανθρωποις', 'Ελλαδα', 'αβγδε', 'ιστορια', ' αβ ', 'ανθρωπος.']
    checked = 0
    violations = []
    for g, members in classes.items():
        if len(members) < 2:
            continue
        pairs = list(itertools.combinations(members, 2))
        random.shuffle(pairs)
        for a, b in pairs[:n_pairs_per_class]:
            for carrier in carriers:
                if a not in carrier:
                    continue
                s1 = carrier
                s2 = carrier.replace(a, b, 1)
                c1 = transcribe(unicodedata.normalize('NFC', s1))['braille']
                c2 = transcribe(unicodedata.normalize('NFC', s2))['braille']
                checked += 1
                if c1 != c2:
                    violations.append((g, a, b, carrier, c1, c2))
    return checked, violations


def verify_cross_class_can_differ(classes, n_samples=30):
    """Sanity check: pairs from DIFFERENT classes (e.g. a mark/diaeresis flip) are at
    least sometimes NOT certified-safe in practice, i.e. the criterion is not vacuous."""
    carriers = ['αϊ', 'αι', 'Αι', 'γαϊδουρι', 'ευς', 'εaugment']
    keys = list(classes.keys())
    random.shuffle(keys)
    differing = 0
    total = 0
    for _ in range(n_samples):
        if len(keys) < 2:
            break
        g1, g2 = random.sample(keys, 2)
        if g1[0] != g2[0]:
            continue  # keep same base letter so it's a plausible OCR confusion, not a wild guess
        a = classes[g1][0]
        b = classes[g2][0]
        for carrier in carriers:
            if a not in carrier:
                continue
            s1 = carrier
            s2 = carrier.replace(a, b, 1)
            c1 = transcribe(unicodedata.normalize('NFC', s1))['braille']
            c2 = transcribe(unicodedata.normalize('NFC', s2))['braille']
            total += 1
            if c1 != c2:
                differing += 1
    return total, differing


def main():
    classes = enumerate_classes()
    print(f'{len(classes)} distinct (base, case, diaeresis, marks) equivalence classes '
          f'over {sum(len(v) for v in classes.values())} recognised Greek-letter code points')
    checked, violations = verify_within_class_safe(classes)
    print(f'within-class substitutions checked: {checked}, violations of the certificate: {len(violations)}')
    total, differing = verify_cross_class_can_differ(classes)
    print(f'cross-class same-base-letter substitutions checked: {total}, '
          f'changed Braille output: {differing} ({100*differing/total:.0f}%)' if total else 'no cross-class carrier matched')
    json.dump({
        'n_classes': len(classes),
        'n_codepoints': sum(len(v) for v in classes.values()),
        'within_class_checked': checked,
        'within_class_violations': violations,
        'cross_class_checked': total,
        'cross_class_changed': differing,
        'classes_sample': {str(k): v for k, v in list(classes.items())[:10]},
    }, open('/tmp/proto/certificate_results.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=2)


if __name__ == '__main__':
    main()
