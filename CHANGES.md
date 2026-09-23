# BrailleSpeakGR v2 – engine and position-map consumer

Changed: `braille_engine.py` (rewritten), `app.py` (only the success response of `/process`),
`index.html` (cross-highlighting), `test_braille_engine.py` (new).
Unchanged: `ocr_module.py`, `tts_module.py`, `Dockerfile`, `requirements.txt` (rebuild and redeploy as before).

## Why
1. v1 computed `pm_start`/`pm_end` but never returned or used them; TTS receives the OCR text.
2. v1 `CHAR_BRL` disagreed with the desktop engine (`Mdl_Transliterate1`) on 11 of 30 letter/diphthong cells
   (η υ χ ψ ω and all six diphthongs); `ει` had the same cell as `ε`.
3. v1 passed polytonic characters through untouched.

## What v2 does
- One pass produces the cells and the map: `pm_start[k]`, `pm_end[k]` = source interval of cell k.
  Indicator cells (capital, number, language) have zero width. Every `cells[k]` is one character, so
  `''.join(cells) == braille` and `cell_count == len(cells)`.
- Cells for letters, diphthongs (αι αυ ει ευ ηυ ου οι υι) and the capital signs (⠨ single, ⠨⠨ all-capitals word)
  follow the desktop engine.
- Polytonic letters are folded to the base letter (accents, breathings, iota subscript), as in the desktop engine.
- Input is normalised to NFC; the normalised text is returned as `greek_text` and is the coordinate system of the map.
- A diaeresis blocks a diphthong (αϊ = α + ϊ). **Intentional difference** from the desktop engine.
- Number state and language state are separate (v1 inserted ⠈⠈ in `3α`).
- API: `/process` now also returns `cells`, `pm_start`, `pm_end`, `char_cells` (char -> first/last cell incl.
  indicators), `cell_chars` (cell -> source span), `unmapped`.
- `index.html`: tap a character to highlight its Braille cells and vice versa (falls back to plain text if the
  server does not send the map).

## Verification (run here)
- `python test_braille_engine.py`: 20,000 random strings (polytonic, capitals, digits, Latin, punctuation) satisfy:
  contiguous cover of the source, widths in {0,1,2}, zero width only for indicator cells, JSON-serialisable;
  plus unit tests (NFC/NFD equivalence, diaeresis, capitals, numbers, lookups).
- Differential test against the desktop engine on the NFC Odyssey corpus (elision-mark tokens excluded):
  16,492 distinct words, 16,292 identical, 200 differ. All 200 are explained:
  99 diaeresis (intentional); 95 capital + polytonic second letter (`Αἰ`, `Εὐ`, `Οὐ`: desktop does not form the diphthong);
  5 polytonic capitals the desktop engine does not mark (`Ῥ…`); 1 polytonic iota code missing from its tables.
  **The 101 non-diaeresis cases follow my reading of the rules; confirm them against the Greek Braille code.**
- `/process` tested with Flask's test client (OCR/TTS stubbed): map fields present and consistent; unauthenticated
  requests still get 401.
- Front-end logic tested in jsdom (every char and every cell click); **not tested on a real phone browser**.

## Not verified / not changed – do not claim
- Latin letters, English/Greek language indicators, Latin capital sign, punctuation cells, Greek question mark,
  elision marks (passed through and listed in `unmapped`).
- A letter a–j directly after a number is ambiguous (`3α` -> ⠼⠉⠁), as in the desktop engine.
- The map does **not** change the speech: TTS still receives the OCR text. Cross-highlighting is its consumer.
- The cells are checked against the desktop engine, not against the official specification.

## Before publishing any of this folder
`app.py` contains a personal e-mail address and a default `SECRET_KEY`; `/admin/logs` shows names and OTPs;
the original archive contains `access_log.db` (names of evaluators). Do not publish them; rotate keys if shared.
