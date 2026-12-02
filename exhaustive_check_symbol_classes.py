"""Proposition 2' (symbol classes): exhaustive verification against braille_engine.transcribe.
Two symbols that PUNCT_CELL maps to the same cell are interchangeable at any position:
cells, pm_start and pm_end must be identical. Expected: 51,300 checks, 0 violations."""
import itertools, unicodedata
from collections import defaultdict
import _paths  # noqa: F401
import braille_engine as be
from braille_engine import _greek_letter, transcribe, PUNCT_CELL

def reaches_punct_branch(ch):
    # the engine NFC-normalises first, so a code point that NFC rewrites (U+037E -> U+003B, U+0387 -> U+00B7)
    # never reaches the scan as itself and is not a member of a class
    return (unicodedata.normalize('NFC', ch) == ch and ch in PUNCT_CELL and ch not in ' \n\t\r' and not ch.isdigit() and ch != '_'
            and _greek_letter(ch) is None
            and not (ch.lower() in be.LATIN_CELL and ch.isascii()))

by_cell = defaultdict(list)
for ch, cell in PUNCT_CELL.items():
    if reaches_punct_branch(ch):
        by_cell[cell].append(ch)
classes = {c: m for c, m in by_cell.items() if len(m) > 1}
members = [ch for m in classes.values() for ch in m]
print(f'PUNCT_CELL entries: {len(PUNCT_CELL)}; multi-member symbol classes: {len(classes)}; code points in them: {len(members)}')
for c, m in classes.items():
    print('  ', c, [f'U+{ord(x):04X}' for x in m])

# side conditions used in the proof of Proposition 2'
assert all(unicodedata.normalize('NFC', ch) == ch for ch in members), 'a member changes under NFC'
assert all(_greek_letter(ch) is None for ch in members), 'a member is classified as a Greek letter'
assert not any(ch in ' .,\r\n' for ch in members), 'a member is a word-end separator'
print('side conditions: NFC-stable, outside the domain of _greek_letter, not a word-end separator -> OK')

lefts = ['', 'α', 'Α', 'ΑΒ', 'ι', 'a', 'A', '1', '12', ' ', '_', 'υ', 'ο', 'ά', 'ὣ']
rights = ['', 'υ', 'ι', 'ε', 'α', 'τ', 'Σ', 'Β', 'a', 'A', '1', ' ', '.', ',', '\n', '(', "'", 'ʼ', '_']
tails = ['', 'λ', 'ΛΛ', 'λλ', ' λ', '1']
checked = viol = 0
for cell, m in classes.items():
    for a, b in itertools.permutations(m, 2):
        for L in lefts:
            for R in rights:
                for T in tails:
                    r1, r2 = transcribe(L + a + R + T), transcribe(L + b + R + T)
                    checked += 1
                    if not (r1['cells'] == r2['cells'] and r1['pm_start'] == r2['pm_start'] and r1['pm_end'] == r2['pm_end']):
                        viol += 1
                        print('VIOLATION', repr(L + a + R + T), repr(L + b + R + T))
print(f'Proposition 2\': {checked} checks, {viol} violations')
