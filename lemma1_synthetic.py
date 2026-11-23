import sys, itertools, unicodedata
sys.path.insert(0, '/tmp/proto/BrailleSpeakGR_prototype')
from braille_engine import _greek_letter, transcribe, DIPHTHONG_CELL

def diphthong_would_fire(low, next_char):
    if next_char is None:
        return False
    g2 = _greek_letter(next_char)
    if g2 is None:
        return False
    next_low, _, next_dia, _ = g2
    return (not next_dia) and (low, next_low) in DIPHTHONG_CELL

def lemma1_certifies(ch, ch2, next_char):
    g1, g2 = _greek_letter(ch), _greek_letter(ch2)
    if g1 is None or g2 is None:
        return False
    low1, up1, dia1, marks1 = g1
    low2, up2, dia2, marks2 = g2
    if low1 != low2 or up1 != up2:
        return False
    if marks1 == marks2:
        return True
    low_false = low1 if not marks1 else low2
    return not diphthong_would_fire(low_false, next_char)

# Build marks=True / marks=False pairs with the same (low, upper) from the real
# recognised ranges, by scanning both unicode blocks (same approach as certify.py).
pairs = []
for cp in list(range(0x370, 0x3FF + 1)) + list(range(0x1F00, 0x1FFF + 1)):
    ch = chr(cp)
    try:
        unicodedata.name(ch)
    except ValueError:
        continue
    g = _greek_letter(ch)
    if g is None:
        continue
    low, upper, dia, marks = g
    pairs.append((ch, low, upper, dia, marks))

# group by (low, upper); for each group collect a marks=True rep and a marks=False rep
from collections import defaultdict
groups = defaultdict(list)
for ch, low, upper, dia, marks in pairs:
    groups[(low, upper)].append((ch, dia, marks))

checked = 0
violations = 0
new_safe_confirmed = 0
correctly_flagged_unsafe = 0

carriers_next = {
    'diphthong_fires': 'υ',   # upsilon -> likely to pair in DIPHTHONG_CELL with many vowels
    'no_fire_consonant': 'τ', # tau -> consonant, cannot form a vowel diphthong
    'end_of_string': None,
}

for (low, upper), members in groups.items():
    marks_true = [m for m in members if m[2] is True]
    marks_false = [m for m in members if m[2] is False]
    if not marks_true or not marks_false:
        continue
    ch_t = marks_true[0][0]
    ch_f = marks_false[0][0]
    for label, nxt in carriers_next.items():
        predicted_safe = lemma1_certifies(ch_t, ch_f, nxt)
        # build two carrier strings: base letter + the (marks=True / marks=False) char + nxt (+ filler)
        filler = 'λ'  # lambda, inert filler
        suffix = (nxt or '') + filler
        s1 = 'α ' + ch_t + suffix   # leading space so it's not word-initial-caps-ambiguous in all cases
        s2 = 'α ' + ch_f + suffix
        r1 = transcribe(s1)['cells']
        r2 = transcribe(s2)['cells']
        same = (r1 == r2)
        checked += 1
        if predicted_safe:
            new_safe_confirmed += 1
            if not same:
                violations += 1
                print("VIOLATION (predicted safe, but differs):", repr(ch_t), repr(ch_f), 'next=', repr(nxt), r1, r2)
        else:
            if same:
                # predicted unsafe but happened to match anyway -- not a violation of soundness,
                # just a case where the conservative flag wasn't needed; fine.
                pass
            else:
                correctly_flagged_unsafe += 1

print(f"checked={checked} predicted_safe_and_confirmed={new_safe_confirmed} violations={violations} correctly_flagged_unsafe_and_differed={correctly_flagged_unsafe}")
