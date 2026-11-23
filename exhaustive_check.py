import sys, unicodedata, itertools
from collections import defaultdict
sys.path.insert(0, '/tmp/proto/BrailleSpeakGR_prototype')
from braille_engine import _greek_letter, transcribe, DIPHTHONG_CELL, LETTER_CELL

# ---- Stage 1: enumerate ALL recognised Greek letter code points -----------
all_chars = []
for cp in list(range(0x370, 0x3FF+1)) + list(range(0x1F00, 0x1FFF+1)):
    ch = chr(cp)
    try: unicodedata.name(ch)
    except ValueError: continue
    g = _greek_letter(ch)
    if g is not None:
        all_chars.append((ch, g))
print("Stage 1: recognised Greek-letter code points:", len(all_chars))

by_tuple = defaultdict(list)
for ch, g in all_chars:
    by_tuple[g].append(ch)

# ---- Stage 2a: Proposition 2 domain -- EVERY pair within EVERY exact-tuple class ----
# both Braille cells AND position map must match.
prop2_pairs_checked = 0
prop2_violations = 0
right_contexts = ['υ','ι','ε','ο','α','η','τ','σ','κ','ρ', None, ' ', '.', '1', 'a']
for tup, members in by_tuple.items():
    if len(members) < 2: continue
    for ch_a, ch_b in itertools.combinations(members, 2):
        for nxt in right_contexts:
            suffix = (nxt or '') + 'λ'
            s1 = 'β' + ch_a + suffix
            s2 = 'β' + ch_b + suffix
            r1 = transcribe(s1)
            r2 = transcribe(s2)
            prop2_pairs_checked += 1
            if r1['cells'] != r2['cells'] or r1['pm_start'] != r2['pm_start'] or r1['pm_end'] != r2['pm_end']:
                prop2_violations += 1
                print("PROP2 VIOLATION:", repr(ch_a), repr(ch_b), "next=", repr(nxt))
print(f"Stage 2a (Proposition 2, exhaustive pairs within {sum(1 for m in by_tuple.values() if len(m)>1)} multi-member classes): "
      f"{prop2_pairs_checked} checks, {prop2_violations} violations")

# ---- Stage 2b: Lemma 1 domain -- EVERY pair sharing (low, upper, dia) but differing marks,
#      across EVERY (low,upper,dia) class, with EVERY right context AND EVERY left (preceding) vowel
#      that could plausibly pair with `low` in a diphthong. Cells AND position map checked.
by_ludia = defaultdict(lambda: defaultdict(list))  # (low,upper,dia) -> marks -> [chars]
for ch, g in all_chars:
    low, upper, dia, marks = g
    by_ludia[(low, upper, dia)][marks].append(ch)

def lemma1_certifies(ch, ch2, next_char):
    g1, g2 = _greek_letter(ch), _greek_letter(ch2)
    low1,up1,dia1,marks1 = g1; low2,up2,dia2,marks2 = g2
    if low1!=low2 or up1!=up2 or dia1!=dia2: return False
    if marks1 == marks2: return True
    low_false = low1 if not marks1 else low2
    if next_char is None: fires = False
    else:
        g3 = _greek_letter(next_char)
        fires = g3 is not None and (not g3[2]) and (low_false, g3[0]) in DIPHTHONG_CELL
    return not fires

left_vowels = ['α','ε','η','ι','ο','υ','ω']  # every plain Greek vowel as preceding context
lemma1_checked = lemma1_violations = lemma1_confirmed_safe = lemma1_correctly_unsafe = 0
for key, bym in by_ludia.items():
    low, upper, dia = key
    if True not in bym or False not in bym: continue
    for ch_t in bym[True]:
        for ch_f in bym[False]:
            for nxt in right_contexts:
                pred = lemma1_certifies(ch_t, ch_f, nxt)
                for prev in left_vowels:
                    suffix = (nxt or '') + 'λ'
                    s1 = prev + ch_t + suffix
                    s2 = prev + ch_f + suffix
                    r1 = transcribe(s1); r2 = transcribe(s2)
                    same = (r1['cells']==r2['cells'] and r1['pm_start']==r2['pm_start'] and r1['pm_end']==r2['pm_end'])
                    lemma1_checked += 1
                    if pred:
                        lemma1_confirmed_safe += 1
                        if not same:
                            lemma1_violations += 1
                            print("LEMMA1 VIOLATION:", repr(ch_t), repr(ch_f), "prev=",repr(prev),"next=",repr(nxt))
                    elif not same:
                        lemma1_correctly_unsafe += 1
print(f"Stage 2b (Lemma 1, exhaustive pairs x {len(right_contexts)} right-contexts x {len(left_vowels)} left-contexts): "
      f"{lemma1_checked} checks, {lemma1_violations} violations, "
      f"{lemma1_confirmed_safe} predicted-safe, {lemma1_correctly_unsafe} correctly-flagged-unsafe-and-differed")

# ---- Stage 4: all-caps word scan -- does a certified-safe substitution ever change caps_until? ----
caps_checked = caps_violations = 0
for tup, members in by_tuple.items():
    if len(members) < 2: continue
    for ch_a, ch_b in itertools.combinations(members, 2):
        for word in ['ΑΒΓ', 'ΑΛΦΑ', 'Α', 'ΑΑ']:
            for pos in range(len(word)):
                # splice ch_a/ch_b in place of an uppercase letter inside an all-caps word
                s1 = word[:pos] + ch_a + word[pos+1:]
                s2 = word[:pos] + ch_b + word[pos+1:]
                r1 = transcribe(s1); r2 = transcribe(s2)
                caps_checked += 1
                if r1['cells'] != r2['cells'] or r1['pm_start'] != r2['pm_start'] or r1['pm_end'] != r2['pm_end']:
                    caps_violations += 1
                    print("CAPS VIOLATION:", repr(s1), repr(s2))
print(f"Stage 4 (all-caps word scan, Proposition-2 classes spliced into caps words): {caps_checked} checks, {caps_violations} violations")

# ---- Stage 5a: NFC normalisation -- precomposed vs decomposed forms recognised consistently? ----
nfc_mismatches = 0
for ch, g in all_chars:
    decomposed = unicodedata.normalize('NFD', ch)
    if decomposed != ch:
        recomposed = unicodedata.normalize('NFC', decomposed)
        g2 = _greek_letter(recomposed)
        if g2 != g:
            nfc_mismatches += 1
print(f"Stage 5a (NFC round-trip stability of classification): {nfc_mismatches} mismatches out of {len(all_chars)}")

# does the engine itself normalise before classifying, or does a decomposed-form OCR output
# risk being unrecognised entirely (silently falling through to Latin/punct/unknown)?
decomposed_recognised = 0
decomposed_total = 0
for ch, g in all_chars:
    d = unicodedata.normalize('NFD', ch)
    if d != ch and len(d) > 1:
        decomposed_total += 1
        if _greek_letter(d[0]) is not None or _greek_letter(d) is not None:
            decomposed_recognised += 1
print(f"Stage 5b (decomposed-form inputs still classified as Greek letters): {decomposed_recognised}/{decomposed_total}")
