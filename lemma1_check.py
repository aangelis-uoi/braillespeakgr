"""
Verify a context-conditional refinement of Proposition 2 (call it Lemma 1):

Reading build_position_map's letter-handling branch (braille_engine.py, lines ~160-184)
character by character:

  - At position i, the CURRENT character ch is read through (low, upper, marks) only
    for its own processing: `upper` drives the capital-indicator branch; `marks` gates
    whether a diphthong look-ahead is even attempted; if attempted and it fails (or is
    not attempted), the emitted cell is LETTER_CELL[low] -- `dia` of the CURRENT
    character is unpacked but never read again.
  - Position i's character is read through (low, dia) only, when it is itself the
    LOOK-AHEAD TARGET consulted by position i-1's diphthong check (`g2[0]`, `g2[2]`);
    `upper` and `marks` of position i are irrelevant to that check.

Lemma 1 (context-conditional safety for marks-mismatched substitutions). Let ch, ch'
have the same low and the same upper, but possibly different marks. Substituting ch
for ch' at position i is still certified safe (beyond Proposition 2's scope, which
requires identical marks too) if, for whichever of ch/ch' has marks=False, the
diphthong look-ahead at position i (into the ACTUAL text at i+1) would fail anyway --
i.e. text[i+1] is not a Greek letter, or it has a diaeresis, or (low, next_low) is not
a diphthong pair.

This script verifies Lemma 1 (a) against the real dataset's 2 remaining unexplained
edits, and (b) that it introduces zero false certifications when checked against all
46 real edits (not just the 2 it targets).
"""
import json, sys
sys.path.insert(0, '/tmp/proto/BrailleSpeakGR_prototype')
from braille_engine import _greek_letter, DIPHTHONG_CELL, transcribe

def diphthong_would_fire(low, next_char):
    if next_char is None:
        return False
    g2 = _greek_letter(next_char)
    if g2 is None:
        return False
    next_low, _, next_dia, _ = g2
    return (not next_dia) and (low, next_low) in DIPHTHONG_CELL

def lemma1_certifies(gt_char, ocr_char, next_char):
    g1, g2 = _greek_letter(gt_char), _greek_letter(ocr_char)
    if g1 is None or g2 is None:
        return False
    low1, up1, dia1, marks1 = g1
    low2, up2, dia2, marks2 = g2
    if low1 != low2 or up1 != up2:
        return False
    if marks1 == marks2:
        return True  # already Proposition 2's case (dia irrelevant to current role)
    # marks differ: safe iff the marks=False side's diphthong attempt would fail anyway
    low_false = low1 if not marks1 else low2
    return not diphthong_would_fire(low_false, next_char)

d = json.load(open('/tmp/proto/edit_dataset.json'))

# we need the actual next character from context; the dataset doesn't store it directly,
# so re-derive it for the two target edits using the known ground-truth page text.
import glob
ground_truth = open('/tmp/proto/BrailleSpeakGR_prototype/measurements/ground_truth.txt', encoding='utf-8').read()

targets = [x for x in d if x['gt_span'] in ('ᾈ'.lower(), ) or x['gt_span'] in ('Ἠ', 'Ἀ')]
# the two known cases by their recorded spans:
targets = [x for x in d if x['gt_span'] in ('Ἠ', 'Ἀ')]  # Ἠ=1F28, Ἀ=1F08
print(f"targets found: {len(targets)}")
for x in targets:
    print(' ', x['page'], repr(x['gt_span']), '->', repr(x['ocr_span']), 'impacted=', x['impacted'])

# locate each occurrence in the ground truth text to get the true next character
all_certified_ok = True
for x in targets:
    gt_char = x['gt_span']
    idx = ground_truth.find(gt_char)
    found_any = False
    while idx != -1:
        nxt = ground_truth[idx+1] if idx+1 < len(ground_truth) else None
        cert = lemma1_certifies(gt_char, x['ocr_span'], nxt)
        print(f"   occurrence at {idx}: next={nxt!r} lemma1_certifies={cert}")
        found_any = True
        idx = ground_truth.find(gt_char, idx+1)
    if not found_any:
        print("   (no occurrence found verbatim -- page text may differ from this ground_truth.txt)")

# soundness sweep: zero false certifications across ALL 46 edits (using recorded context classes
# as a conservative stand-in where exact next-char text isn't stored: treat right_ctx_class
# 'greek_letter' as "could matter", 'space'/'other' as "diphthong cannot fire")
print()
print("--- soundness sweep over all 46 edits (context approximated by right_ctx_class) ---")
false_certs = 0
new_certs = 0
for x in d:
    g1, g2 = _greek_letter(x['gt_span']) if len(x['gt_span']) == 1 else None, \
             _greek_letter(x['ocr_span']) if len(x['ocr_span']) == 1 else None
    if g1 is None or g2 is None:
        continue
    low1, up1, dia1, marks1 = g1
    low2, up2, dia2, marks2 = g2
    if low1 != low2 or up1 != up2:
        continue
    if marks1 == marks2:
        continue  # already Prop 2 territory
    # approximate: if right context isn't a greek letter at all, diphthong cannot fire -> safe
    if x['right_ctx_class'] != 'greek_letter':
        is_new_cert = True
    else:
        is_new_cert = None  # cannot decide from stored fields alone; skip (handled by exact check above)
    if is_new_cert:
        new_certs += 1
        if x['impacted']:
            false_certs += 1
            print("  FALSE CERTIFICATION on:", x)
print(f"approximate new certifications (right_ctx != greek_letter): {new_certs}, false among them: {false_certs}")
