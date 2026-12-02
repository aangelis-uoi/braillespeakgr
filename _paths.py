"""Locate braille_engine.py and the measurement files relative to this script (or via BRAILLESPEAKGR_DIR)."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE_DIR = None
for cand in (os.environ.get('BRAILLESPEAKGR_DIR'), HERE,
             os.path.join(HERE, 'BrailleSpeakGR_prototype'), os.path.dirname(HERE)):
    if cand and os.path.exists(os.path.join(cand, 'braille_engine.py')):
        ENGINE_DIR = cand
        break
if ENGINE_DIR is None:
    raise SystemExit('braille_engine.py not found: set BRAILLESPEAKGR_DIR to the folder that contains it.')
sys.path.insert(0, ENGINE_DIR)
GROUND_TRUTH = None
for cand in (os.path.join(ENGINE_DIR, 'measurements', 'ground_truth.txt'), os.path.join(HERE, 'ground_truth.txt')):
    if os.path.exists(cand):
        GROUND_TRUTH = cand
        break
