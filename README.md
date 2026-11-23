# BrailleSpeakGR — code, evaluation scripts, and verification artifacts

Archive accompanying: "BrailleSpeakGR: A Deployed Mobile Pipeline for Greek
OCR-to-Braille Transcription with a Certified-Safety Criterion" (Alexandros
Angelis, submitted to *Pervasive and Mobile Computing*).

This archive contains everything the manuscript's "Data and code
availability" statement refers to. No credentials, API keys, or server logs
are included.

## code/
The deployed pipeline (client + server) and its test suite.
- `braille_engine.py` — the single-pass Greek Braille transcription engine
  that builds the position map in the same pass as the cells (Section 5).
- `app.py`, `ocr_module.py`, `tts_module.py`, `index.html`,
  `service-worker.js`, `manifest.json`, `Dockerfile`, `requirements.txt` —
  the rest of the deployed mobile web pipeline (Section 4).
- `test_braille_engine.py` — the automated unit test suite for the engine.
- `measurements/` — the scripts and raw/processed results for the
  participant-free evaluation in Section 8:
  - `e1_position_map_ablation.py` → Table 3 (§8.1, alignment).
  - `e3_ocr_accuracy*.py` → Tables 4–5 (§8.3, OCR error), with ground truth
    in `ground_truth.txt`, source test pages in `testmaterial/`, and
    per-resolution renders in `images/`, `images_1280/`, `images_1280_q60/`.
  - `e4_latency*.py` → latency measurements (§8.4, reported in full in the
    Supplementary Material).
  - `results_*/` — the corresponding raw CSV/JSON/MD outputs for each run.

## exhaustive_verification/
Scripts for the certified-safety criterion (Proposition 2, Lemma 1) and its
comparison against learned classifiers (§5.1, §8.3, Table 13).
- `exhaustive_check.py` — the full combinatorial verification: 29,400
  Proposition-2 checks, 25,305 Lemma-1 checks (including the
  backward-dependency cases), 19,600 all-caps-word-interaction checks, and
  the NFC-normalization stability checks (74,305 checks total, 0 soundness
  violations).
- `lemma1_check.py`, `lemma1_synthetic.py`, `certify.py`,
  `real_certificate_check.py`, `test_apostrophes.py` — supporting checks
  and the certificate implementation used by `exhaustive_check.py`.
- `build_dataset.py`, `edit_dataset.json` — construction of the 46 real
  single-character OCR edits used in §8.3/Table 13.
- `try_ml.py` — the leave-one-out cross-validation of the three supervised
  classifiers (logistic regression, decision tree, random forest) against
  the certified-safe criterion, reported in Table 13.
- `certificate_results.json` — the recorded output of the certificate run
  against the 46 real edits.

## supplementary_material/
`Supplementary_Material_FINAL.docx` — full session-by-session logs for
§8.4–§8.6 (server-side latency on full-size and application-resolution
images, the text-first flow with chunked speech, camera-photograph timings
on Wi-Fi, and the mobile-network (4G) run), referenced from the main text.

## Reproducing the headline figures
1. `code/braille_engine.py` has no external dependencies; run
   `code/test_braille_engine.py` to check the engine against its own unit
   tests.
2. `exhaustive_verification/exhaustive_check.py` reproduces the 74,305-check
   soundness verification reported in §5.1 (takes a few minutes on a
   laptop; no network access needed).
3. `code/measurements/*.py` reproduce the evaluation in §8; the OCR and
   latency scripts call external cloud services and will not reproduce
   byte-identical network timings, but will reproduce the engine-side
   figures (position-map/alignment correctness, Braille-cell error rate)
   from the archived `ground_truth.txt` and `images*/` material.
