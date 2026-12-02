#!/usr/bin/env python3
"""
Held-out stress test of Algorithm 2 on the Iliad (Perseus, tlg0012.tlg001.perseus-grc2), a text that was not used
to derive or tune any criterion. A confusion model defined a priori in four families generates single-character
substitutions; the label of each edit is computed by the engine itself (cells and position map before/after).

Families (fixed before any result was seen):
  F1 marks   : a Greek letter -> another precomposed Greek letter with the same base letter and case, other marks
  F2 case    : a Greek letter -> the same letter in the other case
  F3 latin   : a Greek letter -> its Latin homoglyph (A, B, E, Z, H, I, K, M, N, O, P, T, Y, X, o, v, i, k, p, u)
  F4 symbols : a punctuation mark -> a visually similar mark (apostrophes, quotes, stops, dashes)
Output: heldout_results.json, heldout_edits.jsonl.gz (sampled edits with labels and certificate decision)
"""
import gzip, json, random, sys, time, unicodedata
from collections import Counter, defaultdict
sys.path.insert(0, '.')
import braille_engine as be
from braille_engine import _greek_letter, build_position_map
import prop2prime_check as pc

SEED, RATE = 20261201, 0.06
random.seed(SEED)
lines = json.load(open(sys.argv[1] if len(sys.argv) > 1 else 'iliad_lines.json'))
S, _ = pc.symbol_classes()

def base(ch):
    return ''.join(c for c in unicodedata.normalize('NFD', ch) if unicodedata.category(c) != 'Mn')

GREEK = [chr(c) for c in list(range(0x0370, 0x0400)) + list(range(0x1F00, 0x2000))
         if unicodedata.category(chr(c)) in ('Lu', 'Ll') and unicodedata.normalize('NFC', chr(c)) == chr(c)]
BY_BASE = defaultdict(list)
for g in GREEK:
    BY_BASE[(base(g), g.isupper())].append(g)
LATIN = dict(zip('ΑΒΕΖΗΙΚΜΝΟΡΤΥΧοιυνκρ', 'ABEZHIKMNOPTYXoiuvkp'))
SYM_FAMILIES = [["'", 'ʼ', '᾽', '’', '᾿'], ['«', '»', '“', '”', '"'], ['·', '.', ':', ';'], [',', '‚', '.'],
                ['-', '–', '—']]

def candidates(ch):
    out = []
    if _greek_letter(ch) is not None:
        out += [('F1', g) for g in BY_BASE[(base(ch), ch.isupper())] if g != ch]
        o = ch.lower() if ch.isupper() else ch.upper()
        if len(o) == 1 and o != ch and unicodedata.normalize('NFC', o) == o:
            out.append(('F2', o))
        b = base(ch)
        if b in LATIN:
            out.append(('F3', LATIN[b]))
    for fam in SYM_FAMILIES:
        if ch in fam:
            out += [('F4', x) for x in fam if x != ch]
    return out

def algorithm2(T, i, new):
    ch = T[i]
    g, g2 = _greek_letter(ch), _greek_letter(new)
    if g is not None and g == g2:
        return 'P2'
    if ch in S and new in S and be.PUNCT_CELL[ch] == be.PUNCT_CELL[new]:
        return "P2'"
    nxt = T[i + 1] if i + 1 < len(T) else ''
    if pc.lemma1_safe(ch, new, nxt):
        return 'L1'
    return None

def out(t):
    r = build_position_map(t)
    return r['cells'], r['pm_start'], r['pm_end']

rows, t_cert, n_cert_calls = [], 0.0, 0
for li, (book, T) in enumerate(lines):
    ref = out(T)
    for i, ch in enumerate(T):
        for fam, new in candidates(ch):
            if random.random() >= RATE:
                continue
            t0 = time.perf_counter(); rule = algorithm2(T, i, new); t_cert += time.perf_counter() - t0; n_cert_calls += 1
            alt = out(T[:i] + new + T[i + 1:])
            rows.append(dict(book=book, line=li, pos=i, gt=ch, ocr=new, fam=fam, rule=rule,
                             cells_changed=alt[0] != ref[0], map_changed=(alt[1], alt[2]) != (ref[1], ref[2]),
                             prev=T[i - 1] if i else '', nxt=T[i + 1] if i + 1 < len(T) else ''))

n = len(rows)
safe = [r for r in rows if not (r['cells_changed'] or r['map_changed'])]
cert = [r for r in rows if r['rule']]
false_cert = [r for r in cert if r['cells_changed'] or r['map_changed']]
by_fam = {}
for f in ['F1', 'F2', 'F3', 'F4']:
    R = [r for r in rows if r['fam'] == f]
    sf = [r for r in R if not (r['cells_changed'] or r['map_changed'])]
    cf = [r for r in R if r['rule']]
    by_fam[f] = dict(n=len(R), output_unchanged=len(sf), certified=len(cf),
                     coverage_of_unchanged=len(cf) / len(sf) if sf else None,
                     false_certifications=sum(1 for r in cf if r['cells_changed'] or r['map_changed']))

# timing: certificate vs re-transcribing the verse and a 2,000-character page
sample = random.sample(rows, 5000)
t0 = time.perf_counter()
for r in sample:
    T = lines[r['line']][1]; out(T[:r['pos']] + r['ocr'] + T[r['pos'] + 1:])
t_verse = (time.perf_counter() - t0) / len(sample)
page = ''
k = 0
while len(page) < 2000:
    page += lines[k][1] + '\n'; k += 1
t0 = time.perf_counter()
for _ in range(300):
    out(page)
t_page = (time.perf_counter() - t0) / 300
res = dict(seed=SEED, rate=RATE, verses=len(lines), characters=sum(len(t) for _, t in lines), edits=n,
           output_unchanged=len(safe), output_changed=n - len(safe),
           cells_changed=sum(r['cells_changed'] for r in rows),
           map_only_changed=sum(1 for r in rows if r['map_changed'] and not r['cells_changed']),
           certified=len(cert), by_rule=dict(Counter(r['rule'] for r in cert)),
           false_certifications=len(false_cert), coverage_of_unchanged=len(cert) / len(safe),
           by_family=by_fam,
           time_certificate_us=t_cert / n_cert_calls * 1e6, time_rescan_verse_us=t_verse * 1e6,
           time_rescan_page2000_us=t_page * 1e6, page_chars=len(page))
json.dump(res, open('heldout_results.json', 'w'), indent=1, ensure_ascii=False)
with gzip.open('heldout_edits.jsonl.gz', 'wt', encoding='utf-8') as f:
    for r in rows:
        f.write(json.dumps(r, ensure_ascii=False) + '\n')
print(json.dumps(res, indent=1, ensure_ascii=False))
