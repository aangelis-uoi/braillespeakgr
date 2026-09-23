# -*- coding: utf-8 -*-
"""Tests for braille_engine.py (v2).

Run:  python test_braille_engine.py
Optional differential test against the desktop engine:
      python test_braille_engine.py --oracle path/to/desktop/braille_engine.py [--corpus corpus.txt]
"""
import importlib.util, json, random, re, sys, unicodedata, collections
import braille_engine as be

INDICATORS = set('⠨⠼⠈⠰⠐')


def check_invariants(text):
    r = be.transcribe(text)
    cells, ps, pe, src = r['cells'], r['pm_start'], r['pm_end'], r['source']
    k = len(cells)
    assert r['cell_count'] == k and ''.join(cells) == r['braille']
    assert all(len(c) == 1 for c in cells)
    if k:
        assert ps[0] == 0 and pe[-1] == len(src)
        assert all(ps[i + 1] == pe[i] for i in range(k - 1)), text      # contiguous
    else:
        assert src == ''
    for i in range(k):
        w = pe[i] - ps[i]
        assert w in (0, 1, 2), (text, i, w)
        if w == 0:
            assert cells[i] in INDICATORS, (text, i, cells[i])          # zero width => indicator
        if w == 2:
            assert unicodedata.normalize('NFC', src[ps[i]:pe[i]]).lower() != '' 
    # every source character is covered and maps back to a range containing a cell of its own
    for j in range(len(src)):
        cc = r['char_cells'][j]
        assert cc is not None and cc[0] <= cc[1], (text, j)
        s, e = r['cell_chars'][cc[1]]
        assert s <= j < e, (text, j)
    json.dumps(r)                                                        # API-serialisable
    return r


def test_invariants_random():
    rnd = random.Random(1)
    alphabet = list('αβγδεζηθικλμνξοπρσςτυφχψωάέήίόύώϊΐϋΰΑΒΓΔΕΖΗΘΙΚΛΜΝΞΟΠΡΣΤΥΦΧΨΩΆΈΉΊΌΎΏ'
                    'ἀἁᾳᾶἐὲἰὶὀὐὑῥῶῳᾄἈἉὈὙῬ') + list('abcXYZ0123456789 \n.,;:!?()"\'«»')
    for _ in range(20000):
        t = ''.join(rnd.choice(alphabet) for _ in range(rnd.randint(0, 14)))
        check_invariants(t)


def test_no_polytonic_passthrough():
    for w in ['ἀνήρ', 'Ὀδυσσεύς', 'μοῦσα', 'ᾄδω', 'ῥέω']:
        r = be.transcribe(w)
        assert not r['unmapped'], (w, r['unmapped'])
        assert all(ord(c) >= 0x2800 for c in r['braille']), (w, r['braille'])


def test_diaeresis_blocks_diphthong():
    r = be.transcribe('γαϊδούρι')
    assert r['braille'][:3] == '⠛⠁⠊'                 # α + ϊ, not αι
    assert be.transcribe('παιδί')['braille'][:2] == '⠏⠣'   # αι is one cell


def test_nfc_normalisation():
    for w in ['αίμα', 'ἀνήρ', 'γαϊδούρι', 'Ὀδυσσεύς']:
        a = be.transcribe(unicodedata.normalize('NFC', w))
        b = be.transcribe(unicodedata.normalize('NFD', w))
        assert a['braille'] == b['braille'] and a['source'] == b['source']


def test_capitals_and_numbers():
    assert be.transcribe('Ελλάδα')['braille'] == '⠨⠑⠇⠇⠁⠙⠁'
    assert be.transcribe('ΕΛΛΑΔΑ')['braille'] == '⠨⠨⠑⠇⠇⠁⠙⠁'
    assert be.transcribe('Αιγαίο')['braille'] == '⠨⠣⠛⠣⠕'
    assert be.transcribe('2026')['braille'] == '⠼⠃⠚⠃⠋'
    assert be.transcribe('3α')['braille'] == '⠼⠉⠁'       # no spurious language indicator


def test_punctuation_cells():
    # cells taken from the desktop engine (not checked against the official code)
    exp = {'.': '⠲', ':': '⠒', '!': '⠖', ';': '⠢', '?': '⠢', '(': '⠶', ')': '⠶', '-': '⠤',
           '«': '⠦', '»': '⠴', '\u0387': '⠆', '\u00b7': '⠆', '\u1fbd': '⠄', '\u02bc': '⠄', '\u2019': '⠄',
           '+': '⠮', '\u2212': '⠤', '*': '⠡', '/': '⠌', '=': '⠭', '|': '⠸'}
    for ch, cell in exp.items():
        r = be.transcribe('α' + ch + 'β')
        assert r['braille'] == '⠁' + cell + '⠃' and not r['unmapped'], (repr(ch), r['braille'])


def test_underscore_two_cells():
    r = be.transcribe('α_β')
    assert r['braille'] == '⠁⠨⠤⠃' and not r['unmapped'], r['braille']
    assert r['pm_start'][1:3] == [1, 1] and r['pm_end'][1:3] == [1, 2]     # prefix has width 0
    check_invariants('α_β')


def test_acute_sign_after_letter_is_elision():
    r = be.transcribe('\u1f14\u03c0\u03b5\u00b4 \u03b1')            # ἔπε´ α
    assert r['braille'].endswith('\u2804 \u2801') and not r['unmapped'], r
    r2 = be.transcribe('\u00b4')                                       # standing alone: still reported as unmapped
    assert r2['unmapped'] == ['\u00b4'], r2
    r3 = be.transcribe('\u03b1\u00b4\u03b2')                          # inside a word: not an elision
    assert r3['unmapped'] == ['\u00b4'], r3
    check_invariants('\u1f14\u03c0\u03b5\u00b4 \u03b1')


def test_obsolete_letters():
    exp = {'\u03db': '⠉', '\u03e1': '⠮', '\u0373': '⠮', '\u03dd': '⠧', '\u03d9': '⠟', '\u03df': '⠟'}
    for ch, cell in exp.items():
        for c in (ch, ch.upper()):
            r = be.transcribe(c)
            assert not r['unmapped'] and r['braille'].endswith(cell), (repr(c), r['braille'])


def test_lookups():
    r = be.transcribe('Αιγαίο')
    assert be.get_greek_segment(r, 1) == 'Αι'
    assert be.get_greek_segment(r, 0) == ''                # capital sign: zero width
    assert be.cells_for_char(r, 0) == (0, 1) and be.cells_for_char(r, 1) == (0, 1)
    assert be.cell_at_source_offset(r, 1) == 1


TESTS = [test_invariants_random, test_no_polytonic_passthrough, test_diaeresis_blocks_diphthong,
         test_nfc_normalisation, test_capitals_and_numbers, test_punctuation_cells, test_underscore_two_cells, test_acute_sign_after_letter_is_elision, test_obsolete_letters, test_lookups]


# ---------------- optional differential test -------------------------
NABCC = " A1B'K2L@CIF/MSP\"E3H9O6R^DJG>NTQ,*5<-U8V.%[$+X!&;:4\\0Z7(_?W]#Y)="
def _uni(s):
    return ''.join(chr(0x2800 + NABCC.index(c.upper())) if c.upper() in NABCC else c for c in s)

def differential(oracle_path, corpus_path=None):
    spec = importlib.util.spec_from_file_location('oracle', oracle_path)
    old = importlib.util.module_from_spec(spec); spec.loader.exec_module(old)
    words = ['αίμα', 'ουρανός', 'Ελλάδα', 'ΕΛΛΑΔΑ', 'παιδί', 'ευχαριστώ', 'Αιγαίο', 'ΑΙΓΑΙΟ',
             'υιός', 'ηύρα', 'ΕΥΡΩΠΗ', 'αυτός', 'λόγος', 'Ουρανός', 'ἀνήρ', 'Ὀδυσσεύς', 'μοῦσα']
    if corpus_path:
        txt = unicodedata.normalize('NFC', open(corpus_path, encoding='utf8').read())
        c = collections.Counter(w for w in re.findall(r'[^\W\d_]+', txt)
                                if not re.search('[ʼ’\u1fbd\u1fbf\u02bc]', w))
        words = list(c)
    diffs = [(w, be.transcribe(w)['braille'], _uni(old.mdl_transliterate1(w))) for w in words]
    diffs = [d for d in diffs if d[1] != d[2]]
    print(f'{len(words)} distinct words compared, {len(diffs)} differ from the desktop engine')
    for w, a, b in diffs[:20]:
        print('  ', w, a, b)
    return diffs


if __name__ == '__main__':
    if '--oracle' in sys.argv:
        o = sys.argv[sys.argv.index('--oracle') + 1]
        c = sys.argv[sys.argv.index('--corpus') + 1] if '--corpus' in sys.argv else None
        differential(o, c)
    else:
        for t in TESTS:
            t(); print('ok ', t.__name__)
        print('all tests passed')
