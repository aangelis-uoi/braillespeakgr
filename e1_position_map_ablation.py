#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
E1 - position-map ablation (no API, no human participants).

Question: how well does each method tell, for a source character, which Braille
cell it produced?  (This is what synchronised highlighting needs.)

Systems (all give, per source character j, a range [begin, end) of Braille cells):
  GUI  the author's production method from ocr_gui.py (OCRApp.build_position_map:
       line-by-line PROPORTIONAL alignment of OCR text to Braille text).  The
       function is extracted from ocr_gui.py with ast and run unchanged.
  B0   one cell per character                      -> [j, j+1)
  B2   pmStart/pmEnd, v2 engine (single-pass map)  -> [c, c+1), c from the engine

Reference ("gold"): the position map of the desktop engine (Mdl_Transliterate1 port,
P19 package): an independent implementation of the alignment that shares the
transcription rules with v2.  E1 therefore measures (a) the failure of proportional
and one-to-one alignment and (b) agreement of two implementations.  It is NOT accuracy
against human-annotated alignments.

Units: 'word' (distinct lower-case NFC tokens) and 'line' (verses of the corpus, the
granularity at which the GUI method actually runs).  Units are kept only if the reference
map is internally consistent and has the same cell count as the v2 engine; units with a
diaeresis-marked vowel are excluded (the two engines differ there by design).

Metrics per character:  exact = range equals the gold cell;  hit = gold cell inside the range;
width = number of cells highlighted (1 is ideal).  Proportions have Wilson 95% intervals.

Usage (one line):
  py e1_position_map_ablation.py --engine braille_engine.py --gui ..\\ocr_gui.py
     --oracle ..\\Article19_STAGE2_FULL_ODYSSEY_RESULTS\\braille_engine.py
     --corpus ..\\Article19_STAGE2_FULL_ODYSSEY_RESULTS\\corpus_ancient_polytonic_full.txt
     --out results_e1
"""
import argparse, ast, csv, hashlib, importlib.util, json, math, os, re, textwrap, unicodedata, collections

TOKEN_RE = re.compile(r"[\u0370-\u03FF\u1F00-\u1FFF\u0300-\u036F]+")


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def load_gui_method(gui_path):
    """Extract OCRApp.build_position_map unchanged (no tkinter import, no GUI)."""
    src = open(gui_path, encoding='utf8').read()
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.ClassDef) and node.name == 'OCRApp':
            for f in node.body:
                if isinstance(f, ast.FunctionDef) and f.name == 'build_position_map':
                    code = textwrap.dedent(ast.get_source_segment(src, f))
                    print('GUI method sha256 (LF-normalised source):', hashlib.sha256(code.encode('utf8')).hexdigest())
                    ns = {}; exec(code, ns)
                    fn = ns['build_position_map']
                    class _Self: pass
                    def run(ocr_text, braille_text):
                        s = _Self(); fn(s, ocr_text, braille_text); return s._position_map
                    return run
    raise SystemExit('OCRApp.build_position_map not found in ' + gui_path)


def wilson(k, n, z=1.96):
    if n == 0:
        return [float('nan'), float('nan')]
    p = k / n; d = 1 + z * z / n; c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return [(c - h) / d, (c + h) / d]


def has_diaeresis(s):
    return any('\u0308' in unicodedata.normalize('NFD', c)[1:] for c in s)


def evaluate(units, label, eng, old, gui, excl):
    rows = []
    for u, freq in units:
        if has_diaeresis(u):
            excl['diaeresis'] += 1; continue
        b = old.mdl_transliterate1(u); pm = old.build_position_map(u)
        if len(pm) != len(u) or not pm or pm[-1][1] != len(b):
            excl['reference map inconsistent'] += 1; continue
        r = eng.transcribe(u)
        if r['cell_count'] != len(b):
            excl['cell count differs from reference'] += 1; continue
        gold = [s for s, _ in pm]
        n = len(u)
        preds = {
            'GUI': gui(u, b),
            'B0': [(j, j + 1) for j in range(n)],
            'B2': [(r['char_cells'][j][1], r['char_cells'][j][1] + 1) for j in range(n)],
        }
        row = {'unit': u, 'freq': freq, 'n_chars': n, 'n_cells': len(b), 'merges': n - len(b)}
        for name, p in preds.items():
            row[name + '_exact'] = sum(1 for (bs, be), g in zip(p, gold) if bs == g and be == g + 1)
            row[name + '_hit'] = sum(1 for (bs, be), g in zip(p, gold) if bs <= g < be)
            row[name + '_width'] = sum(be - bs for bs, be in p)
            row[name + '_unit_exact'] = int(row[name + '_exact'] == n)
        rows.append(row)
    return rows


def summarise(rows):
    out = {'units': len(rows), 'chars': sum(r['n_chars'] for r in rows)}
    for name in ('GUI', 'B0', 'B2'):
        ch = out['chars']; un = out['units']
        e = sum(r[name + '_exact'] for r in rows); h = sum(r[name + '_hit'] for r in rows)
        ue = sum(r[name + '_unit_exact'] for r in rows)
        out[name] = {'char_exact': e / ch if ch else None, 'char_exact_ci95': wilson(e, ch),
                     'char_hit': h / ch if ch else None,
                     'mean_cells_highlighted_per_char': sum(r[name + '_width'] for r in rows) / ch if ch else None,
                     'unit_all_chars_exact': ue / un if un else None, 'unit_all_chars_exact_ci95': wilson(ue, un)}
    return out


def main():
    ap = argparse.ArgumentParser()
    for k in ('engine', 'gui', 'oracle', 'corpus'):
        ap.add_argument('--' + k, required=True)
    ap.add_argument('--out', default='results_e1')
    ap.add_argument('--map-punct', action='store_true',
                    help="map U+00B7 -> U+0387 (ano teleia) and U+02BC/U+2019 -> U+1FBD (koronis), the code points the desktop engine handles")
    a = ap.parse_args()

    eng = load(a.engine, 'eng'); old = load(a.oracle, 'old'); gui = load_gui_method(a.gui)
    raw = open(a.corpus, encoding='utf8').read()
    norm = unicodedata.normalize('NFC', unicodedata.normalize('NFC', raw).lower())
    if a.map_punct:
        norm = norm.replace('\u00b7', '\u0387').replace('\u02bc', '\u1fbd').replace('\u2019', '\u1fbd')
    toks = [w for w in TOKEN_RE.findall(norm) if all(unicodedata.category(c)[0] in 'LM' for c in w)]
    wc = collections.Counter(toks)
    lines = collections.Counter(l.strip() for l in norm.split('\n') if l.strip())

    os.makedirs(a.out, exist_ok=True)
    res = {'settings': dict({k: os.path.basename(getattr(a, k)) for k in ('engine', 'gui', 'oracle', 'corpus')}, map_punct=a.map_punct)}
    for label, units in (('word', sorted(wc.items())), ('line', sorted(lines.items()))):
        excl = collections.Counter()
        rows = evaluate(units, label, eng, old, gui, excl)
        with open(os.path.join(a.out, f'e1_per_{label}.csv'), 'w', encoding='utf8', newline='') as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
        res[label] = {'in_scope': len(units), 'excluded': dict(excl),
                      'all': summarise(rows),
                      'no_merge': summarise([r for r in rows if r['merges'] == 0]),
                      'with_merge': summarise([r for r in rows if r['merges'] > 0])}
        print(f"\n=== unit: {label} | in scope {len(units)} | analysed {len(rows)} | excluded {dict(excl)}")
        for stratum in ('all', 'no_merge', 'with_merge'):
            s = res[label][stratum]
            print(f"  [{stratum}] units={s['units']} chars={s['chars']}")
            for name in ('GUI', 'B0', 'B2'):
                m = s[name]
                if m['char_exact'] is None:
                    continue
                print(f"    {name:3}: char exact {m['char_exact']:.4f}  hit {m['char_hit']:.4f}  "
                      f"cells/char {m['mean_cells_highlighted_per_char']:.3f}  unit exact {m['unit_all_chars_exact']:.4f}")
    with open(os.path.join(a.out, 'e1_results.json'), 'w', encoding='utf8') as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    print('\nwritten:', os.path.join(a.out, 'e1_results.json'))


if __name__ == '__main__':
    main()
