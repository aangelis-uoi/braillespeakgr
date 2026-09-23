# ============================================================
# braille_engine.py  (v2)
# BrailleSpeakGR — Greek Braille engine with a position map that is
# produced by the SAME pass that produces the Braille cells.
#
# Changes from v1 (see CHANGES.md):
#   * Letter, diphthong and capital cells follow the desktop
#     (Mdl_Transliterate1) engine; the two engines are compared by
#     test_braille_engine.py.
#   * Polytonic Greek is transcribed (accents, breathings, iota
#     subscript are folded to the base letter, as in the desktop engine).
#   * Input is normalised to NFC; the normalised text is the coordinate
#     system of the position map and is returned as result['source'].
#   * A diaeresis blocks a diphthong (αϊ = α + ϊ).  The desktop engine
#     does not do this; this is an intentional difference.
#   * Every entry of result['cells'] is exactly one character, so
#     ''.join(cells) == braille and cell_count == len(cells).
#   * Indicator cells (capital, number, language) have zero width:
#     pm_start == pm_end == offset of the character they precede.
#   * Number state and language state are separate (v1 mixed them).
#
# NOT verified against the official Greek Braille specification:
#   Latin letters/indicators, punctuation cells.  Keep these out of
#   published claims until they are checked.
# ============================================================
import unicodedata
from bisect import bisect_left

# ---- indicators -------------------------------------------------
GREEK_CAPITAL      = '⠨'        # desktop '.'  (single capital)
GREEK_CAPITAL_WORD = ('⠨', '⠨')  # desktop '..' (all-capitals word)
NUMBER_INDICATOR   = '⠼'
GREEK_INDICATOR    = ('⠈', '⠈')  # unverified (kept from v1)
ENGLISH_INDICATOR  = ('⠰', '⠰')  # unverified (kept from v1)
LATIN_CAPITAL      = '⠐'        # unverified (kept from v1)

# ---- cells (generated from the desktop engine, see test) ---------
LETTER_CELL = {
    'α': '⠁', 'β': '⠃', 'γ': '⠛', 'δ': '⠙', 'ε': '⠑', 'ζ': '⠵',
    'η': '⠜', 'θ': '⠹', 'ι': '⠊', 'κ': '⠅', 'λ': '⠇', 'μ': '⠍',
    'ν': '⠝', 'ξ': '⠭', 'ο': '⠕', 'π': '⠏', 'ρ': '⠗', 'σ': '⠎',
    'τ': '⠞', 'υ': '⠽', 'φ': '⠋', 'χ': '⠓', 'ψ': '⠯', 'ω': '⠚',
    # obsolete letters (table supplied by the author, a qualified Braille teacher)
    '\u03db': '\u2809',   # stigma ϛ        dots 14
    '\u03e1': '\u282e',   # sampi ϡ         dots 2346
    '\u0373': '\u282e',   # archaic sampi ͳ dots 2346
    '\u03dd': '\u2827',   # digamma ϝ       dots 1236
    '\u03d9': '\u281f',   # koppa ϙ         dots 12345
    '\u03df': '\u281f',   # koppa ϟ         dots 12345
}
DIPHTHONG_CELL = {
    ('α', 'ι'): '⠣', ('α', 'υ'): '⠡', ('ε', 'ι'): '⠩', ('ε', 'υ'): '⠱',
    ('η', 'υ'): '⠳', ('ο', 'ι'): '⠪', ('ο', 'υ'): '⠥', ('υ', 'ι'): '⠻',
}
# variant letterforms -> base letter
VARIANT = {'ς': 'σ', 'ϲ': 'σ', 'ϑ': 'θ', 'ϕ': 'φ', 'ϖ': 'π', 'ϱ': 'ρ', 'ϐ': 'β'}

LATIN_CELL = {
    'a': '⠁', 'b': '⠃', 'c': '⠉', 'd': '⠙', 'e': '⠑', 'f': '⠋', 'g': '⠛',
    'h': '⠓', 'i': '⠊', 'j': '⠚', 'k': '⠅', 'l': '⠇', 'm': '⠍', 'n': '⠝',
    'o': '⠕', 'p': '⠏', 'q': '⠟', 'r': '⠗', 's': '⠎', 't': '⠞', 'u': '⠥',
    'v': '⠧', 'w': '⠺', 'x': '⠭', 'y': '⠽', 'z': '⠵',
}
DIGIT_CELL = {'0': '⠚', '1': '⠁', '2': '⠃', '3': '⠉', '4': '⠙',
              '5': '⠑', '6': '⠋', '7': '⠛', '8': '⠓', '9': '⠊'}
# Punctuation cells.  Source: the desktop engine (Mdl_Transliterate1), read as
# ASCII-Braille and converted to Unicode Braille.  Not checked against the official code.
# Comma = dot 2: confirmed by the author (qualified Braille teacher). The desktop engine
# writes ',' in its ASCII notation, which is not the dot pattern (a notation difference).
PUNCT_CELL = {
    '.': '\u2832',            # dots 256   (desktop '4')
    ',': '\u2802',            # dot 2      (confirmed)
    ':': '\u2812',            # dots 25    (confirmed by the author; ano teleia '\u00b7' is dots 23)
    '!': '\u2816',            # dots 235   (desktop '6')
    ';': '\u2822',            # dots 26    (desktop '5'; Greek question mark)
    '?': '\u2822',            # dots 26    (desktop '5')
    '\u037e': '\u2822',       # Greek question mark
    '(': '\u2836', ')': '\u2836',   # dots 2356 (desktop '7')
    '-': '\u2824',            # dots 36    (desktop '-')
    '\u00ab': '\u2826', '\u201c': '\u2826',   # opening quote, dots 236 (desktop '8')
    '\u00bb': '\u2834', '\u201d': '\u2834',   # closing quote, dots 356 (desktop '0')
    '\u0387': '\u2806', '\u00b7': '\u2806',   # ano teleia, dots 23 (desktop '2')
    "'": '\u2804', '\u1fbd': '\u2804', '\u1fbf': '\u2804',
    '\u02bc': '\u2804', '\u2019': '\u2804',    # elision / koronis, dot 3 (desktop "'")
    '"': '\u2810',            # dot 5 (kept from v1, unverified)
    # operators (table of operators supplied by the author; same cells as the desktop engine)
    '+': '\u282e',            # dots 2346
    '\u2212': '\u2824',       # minus sign, dots 36 (same as hyphen)
    '*': '\u2821',            # dots 16
    '/': '\u280c',            # dots 34
    '=': '\u282d',            # dots 1346
    # computer symbols not defined in the Greek code: Unified English Braille (ICEB symbol list)
    '|': '\u2838',            # vertical bar (ASCII pipe), dots 456
}
WORD_END = ' .,\r\n'   # same separators as the desktop engine


def _greek_letter(ch):
    """Return (base_lowercase_letter, is_upper, has_diaeresis, has_marks)
    for a Greek letter, or None if ch is not a Greek letter."""
    if not ch or ord(ch) < 0x370:
        return None
    if not (0x370 <= ord(ch) <= 0x3FF or 0x1F00 <= ord(ch) <= 0x1FFF):
        return None
    d = unicodedata.normalize('NFD', ch)
    base, marks = d[0], d[1:]
    if not unicodedata.category(base).startswith('L'):
        return None
    upper = base != base.lower()
    low = base.lower()
    low = VARIANT.get(low, low)
    if low not in LETTER_CELL:
        return None
    return low, upper, ('\u0308' in marks), bool(marks)


def _end_of_word(text, i):
    end = len(text)
    for sep in WORD_END:
        p = text.find(sep, i)
        if p != -1 and p < end:
            end = p
    return end


def build_position_map(text):
    """Single pass: emit cells and, for every cell, the half-open source
    interval [pm_start, pm_end) it came from (NFC-normalised text)."""
    text = unicodedata.normalize('NFC', text)
    n = len(text)
    cells, ps, pe = [], [], []
    unmapped = []
    lang = 'greek'
    in_number = False
    caps_until = -1          # inside an all-capitals word until this offset

    def emit(cell, s, e):
        cells.append(cell); ps.append(s); pe.append(e)

    i = 0
    while i < n:
        ch = text[i]

        # -- whitespace ------------------------------------------------
        if ch in ' \n\t\r':
            in_number = False
            emit(' ' if ch in ' \t' else ch, i, i + 1)
            i += 1
            continue

        # -- digits ----------------------------------------------------
        if ch in DIGIT_CELL:
            if not in_number:
                emit(NUMBER_INDICATOR, i, i)
                in_number = True
            emit(DIGIT_CELL[ch], i, i + 1)
            i += 1
            continue
        in_number = False

        # -- Greek letters ---------------------------------------------
        g = _greek_letter(ch)
        if g is not None:
            low, upper, dia, marks = g
            if lang != 'greek':
                for c in GREEK_INDICATOR:
                    emit(c, i, i)
                lang = 'greek'
            in_caps_word = i < caps_until
            if upper and not in_caps_word:
                nxt = _greek_letter(text[i + 1]) if i + 1 < n else None
                if nxt is not None and nxt[1]:                # ΑΒ… : capitals word
                    for c in GREEK_CAPITAL_WORD:
                        emit(c, i, i)
                    caps_until = _end_of_word(text, i)
                else:
                    emit(GREEK_CAPITAL, i, i)
            # diphthong: first letter plain, second letter without diaeresis
            if i + 1 < n and not marks:
                g2 = _greek_letter(text[i + 1])
                if g2 is not None and not g2[2] and (low, g2[0]) in DIPHTHONG_CELL:
                    emit(DIPHTHONG_CELL[(low, g2[0])], i, i + 2)
                    i += 2
                    continue
            emit(LETTER_CELL[low], i, i + 1)
            i += 1
            continue

        # -- Latin letters (unverified rules, kept from v1) ------------
        if ch.lower() in LATIN_CELL and ch.isascii():
            if lang != 'english':
                for c in ENGLISH_INDICATOR:
                    emit(c, i, i)
                lang = 'english'
            if ch.isupper():
                emit(LATIN_CAPITAL, i, i)
            emit(LATIN_CELL[ch.lower()], i, i + 1)
            i += 1
            continue

        # -- underscore: two cells, dots 46 + 36 (UEB); the first cell is a prefix -------
        if ch == '_':
            emit('\u2828', i, i)
            emit('\u2824', i, i + 1)
            i += 1
            continue

        # -- an acute accent or grave accent sign standing right after a Greek letter at the end of a word is an
        #    elision mark that the OCR has read as an accent (seen in the tests): written as the elision cell
        if ch in ('\u00b4', '\u0384') and i > 0 and _greek_letter(text[i - 1]) \
                and not (i + 1 < n and _greek_letter(text[i + 1])):
            emit('\u2804', i, i + 1)
            i += 1
            continue

        # -- punctuation -------------------------------------------------
        if ch in PUNCT_CELL:
            emit(PUNCT_CELL[ch], i, i + 1)
            i += 1
            continue

        # -- anything else: pass through and report -----------------------
        emit(ch, i, i + 1)
        if ch not in unmapped:
            unmapped.append(ch)
        i += 1

    return _finish(text, cells, ps, pe, unmapped)


def _finish(text, cells, ps, pe, unmapped):
    n = len(text)
    # char_cells[j] = (first_cell, last_cell) that render source char j,
    # including the zero-width indicator cells in front of it.
    char_cells = [None] * n
    cell_chars = [None] * len(cells)
    pending = []
    for k, (s, e) in enumerate(zip(ps, pe)):
        if e == s:
            pending.append(k)
            continue
        first = pending[0] if pending else k
        for j in range(s, e):
            char_cells[j] = (first, k)
        for q in pending:
            cell_chars[q] = (s, e)
        cell_chars[k] = (s, e)
        pending = []
    return {
        'source': text,
        'braille': ''.join(cells),
        'cells': cells,
        'pm_start': ps,
        'pm_end': pe,
        'cell_count': len(cells),
        'char_cells': char_cells,     # source char -> (first_cell, last_cell)
        'cell_chars': cell_chars,     # cell -> (src_start, src_end) incl. indicators' target
        'unmapped': unmapped,
    }


# ---- lookups ------------------------------------------------------
def get_greek_segment(pm, cell_index):
    """cell -> source segment (O(1)); zero-width indicators return ''."""
    if not 0 <= cell_index < pm['cell_count']:
        return ''
    return pm['source'][pm['pm_start'][cell_index]:pm['pm_end'][cell_index]]


def cells_for_char(pm, j):
    """source offset -> (first_cell, last_cell) (O(1))."""
    return pm['char_cells'][j] if 0 <= j < len(pm['char_cells']) else None


def cell_at_source_offset(pm, j):
    """source offset -> index of the width>0 cell that covers it, by
    binary search on pm_start (O(log k))."""
    ps = pm['pm_start']
    k = bisect_left(ps, j + 1) - 1
    while k >= 0 and pm['pm_end'][k] <= j:
        k -= 1
    return k if k >= 0 else None


def transcribe(text):
    return build_position_map(text)


if __name__ == '__main__':
    for t in ['αυτοκίνητο', 'Ελλάδα', 'ΕΛΛΑΔΑ', 'Αιγαίο', 'ἀνήρ', 'γαϊδούρι', 'κεφ. 1']:
        r = transcribe(t)
        print(f"{t!r:14} -> {r['braille']!r}  cells={r['cell_count']}")
