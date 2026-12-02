# BrailleSpeakGR — release v1.3 additions (MTAP manuscript)

These files reproduce the certified-safety results, Algorithm 2 and the statistical analysis of the manuscript
"BrailleSpeakGR: A Certified-Safe Mobile Multimedia Pipeline from Camera Images to Greek Braille and Speech".
Place them in the repository root, next to `braille_engine.py`.

| File | Reproduces |
|---|---|
| `certificate_v51.py` | Algorithm 2 on the 46 real OCR edits: 43 certified (Prop. 2: 2, Lemma 1: 2, Prop. 2′: 39), 3 not certified, 0 false certifications |
| `exhaustive_check_symbol_classes.py` | Exhaustive verification of Proposition 2′ (51,300 checks, 0 violations) |
| `prop2prime_check.py` | Independent re-check of Proposition 2′ and of the combined certificate |
| `stats_and_figures.py` | Section 8.5 and Table 7 (exact CIs, McNemar, binomial test, latency regression) and Figs. 4–7 |
| `edit_dataset.json` | The 46 real character-level OCR edits of Section 8.3 |
| `ground_truth.txt` | Ground truth of the six test pages |
| `heldout_iliad.py` | Section 8.6: 318,784 held-out substitutions over the Iliad (seed 20261201); 0 false certifications, 95.4% coverage, timings |
| `ml_heldout.py` | Section 8.6 and Table 8: four classifiers trained on Books 1–12, tested on Books 13–24 and on the 46 real edits |
| `heldout_stats_fig.py` | Exact statistics of Section 8.6 (McNemar, CIs) and Fig. 8 |
| `iliad_lines.json` | The Iliad verses (Monro & Allen, Oxford; Perseus Digital Library tlg0012.tlg001.perseus-grc2, CC BY-SA 4.0) |
| `heldout_edits.jsonl.gz` | All sampled held-out edits with their labels and the decision of Algorithm 2 |
| `fig2_decision.png`, `fig3_methodology.png`, `fig8_heldout.png` | Figs. 2, 3 and 8 |

Requirements: Python 3.10+, numpy, scipy, scikit-learn, matplotlib.

```
python certificate_v51.py
python exhaustive_check_symbol_classes.py
python prop2prime_check.py
python stats_and_figures.py
python heldout_iliad.py iliad_lines.json
python ml_heldout.py
python heldout_stats_fig.py
```

No credentials, API keys or server logs are included.
