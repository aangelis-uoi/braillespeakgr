# ============================================================
# app.py
# BrailleSpeakGR — Flask Server with Email OTP
# Author: Alexandros Angelis (ORCID: 0000-0003-2607-4844)
# ============================================================

import os
import io
import time
import base64
import random
import hmac
import hashlib
import sqlite3
import smtplib
from datetime import datetime
from email.mime.text import MIMEText
from flask import Flask, request, jsonify, render_template_string, session, redirect, url_for
from flask.json.provider import DefaultJSONProvider

class UTF8JSONProvider(DefaultJSONProvider):
    ensure_ascii = False

from ocr_module import ocr_image
from tts_module import synthesize_speech
from braille_engine import transcribe

app = Flask(__name__)
app.json_provider_class = UTF8JSONProvider
app.json = UTF8JSONProvider(app)
app.config['JSON_AS_ASCII'] = False
app.secret_key = os.environ.get('SECRET_KEY', 'braillespeakgr-secret-2024')

# ------------------------------------------------------------------
# SQLite Database — OTP Access Log
# ------------------------------------------------------------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get('DB_PATH', os.path.join(BASE_DIR, 'access_log.db'))

def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute('''
        CREATE TABLE IF NOT EXISTS access_log (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            name      TEXT    NOT NULL,
            otp       TEXT    NOT NULL,
            requested TEXT    NOT NULL,
            accessed  TEXT,
            status    TEXT    DEFAULT "pending"
        )
    ''')
    conn.commit()
    conn.close()

def log_otp_request(name, otp):
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        'INSERT INTO access_log (name, otp, requested) VALUES (?, ?, ?)',
        (name, otp, datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
    )
    conn.commit()
    conn.close()

def log_otp_access(otp):
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        'UPDATE access_log SET accessed=?, status="granted" WHERE otp=? AND status="pending"',
        (datetime.now().strftime('%Y-%m-%d %H:%M:%S'), otp)
    )
    conn.commit()
    conn.close()

init_db()

# ------------------------------------------------------------------
# Configuration
# ------------------------------------------------------------------
GOOGLE_API_KEY = os.environ.get('GOOGLE_API_KEY', 'YOUR_API_KEY_HERE')

# Email config
GMAIL_USER     = os.environ.get('GMAIL_USER', '')
GMAIL_APP_PASS = os.environ.get('GMAIL_APP_PASS', '')
NOTIFY_EMAIL   = os.environ.get('NOTIFY_EMAIL', '')  # Εσύ λαμβάνεις το OTP

# ------------------------------------------------------------------
# Bypass ngrok warning
# ------------------------------------------------------------------
@app.after_request
def add_ngrok_header(response):
    response.headers['ngrok-skip-browser-warning'] = 'true'
    return response

# ------------------------------------------------------------------
# OTP Helper
# ------------------------------------------------------------------
def generate_otp():
    return str(random.randint(100000, 999999))

def otp_hash(otp):
    """Keyed hash of the OTP. The session cookie and the log keep only this value,
    never the OTP itself (a Flask session cookie is readable by the client)."""
    return hmac.new(str(app.secret_key).encode('utf8'), str(otp).encode('utf8'), hashlib.sha256).hexdigest()

def otp_ttl_seconds():
    """How long an OTP can be used (default 24 hours; env OTP_TTL_SECONDS)."""
    try:
        return max(60, int(os.environ.get('OTP_TTL_SECONDS', '86400')))
    except ValueError:
        return 86400

def otp_ttl_label():
    ttl = otp_ttl_seconds()
    if ttl >= 3600:
        h = ttl // 3600
        return f'{h} ώρα' if h == 1 else f'{h} ώρες'
    return f'{ttl // 60} λεπτά'

MAX_OTP_TRIES = 10

def send_otp_email(otp, name='Χρήστης', recipient_email=None):
    """Στέλνει τον OTP απευθείας στο email του χρήστη."""
    try:
        if not recipient_email or '@' not in recipient_email:
            print('Email error: missing or invalid recipient email')
            return False

        msg = MIMEText(f'''
Αγαπητέ/ή {name},

Ο προσωπικός σας κωδικός πρόσβασης για την εφαρμογή BrailleSpeakGR είναι:

{otp}

Ο κωδικός ισχύει για {otp_ttl_label()} και μόνο στη συσκευή και τον browser όπου τον ζητήσατε.

Αν δεν ζητήσατε εσείς αυτόν τον κωδικό, αγνοήστε το παρόν μήνυμα.

Με εκτίμηση,
BrailleSpeakGR
Αλέξανδρος Αγγέλης
        ''', 'plain', 'utf-8')

        msg['Subject'] = 'BrailleSpeakGR — Κωδικός πρόσβασης OTP'
        msg['From'] = GMAIL_USER
        msg['To'] = recipient_email
        msg['Reply-To'] = GMAIL_USER

        with smtplib.SMTP_SSL('smtp.gmail.com', 465) as server:
            server.login(GMAIL_USER, GMAIL_APP_PASS)
            server.send_message(msg)

            # Optional notification to the administrator (off by default: ADMIN_NOTIFY=1 turns it on).
            try:
                if os.environ.get('ADMIN_NOTIFY') != '1':
                    raise StopIteration
                admin_msg = MIMEText(f'''
Νέο OTP στάλθηκε αυτόματα σε χρήστη.

Όνομα: {name}
Email χρήστη: {recipient_email}
Ώρα: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
        ''', 'plain', 'utf-8')
                admin_msg['Subject'] = f'BrailleSpeakGR — OTP sent to user ({name})'
                admin_msg['From'] = GMAIL_USER
                admin_msg['To'] = NOTIFY_EMAIL
                server.send_message(admin_msg)
            except StopIteration:
                pass
            except Exception as admin_error:
                print(f'Admin notification error: {admin_error}')

        return True
    except Exception as e:
        print(f'Email error: {e}')
        return False

# ------------------------------------------------------------------
# HTML Pages
# ------------------------------------------------------------------
REQUEST_PAGE = """
<!DOCTYPE html>
<html lang="el">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="theme-color" content="#2E4057">
  <title>BrailleSpeakGR — Πρόσβαση</title>
  <style>
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
           background: #1a1a2e; color: #eee; min-height: 100vh;
           display: flex; flex-direction: column; align-items: center;
           justify-content: center; padding: 20px; }
    .card { background: #16213e; border-radius: 20px; padding: 36px 28px;
            width: 100%; max-width: 340px; border: 1px solid #2e4057; text-align: center; }
    h1 { font-size: 1.5rem; color: #7ec8e3; margin-bottom: 8px; }
    p  { font-size: 0.9rem; color: #aaa; margin-bottom: 28px; line-height: 1.5; }
    button { width: 100%; padding: 14px; font-size: 1rem; border-radius: 12px;
             background: #7ec8e3; color: #1a1a2e; border: none; cursor: pointer;
             font-weight: bold; margin-bottom: 12px; }
    button:active { background: #5bb3d0; }
    .info { font-size: 0.8rem; color: #666; margin-top: 12px; }
    {% if sent %}
    .success { color: #6bdb8f; font-size: 0.9rem; margin-bottom: 16px; }
    {% endif %}
  </style>
</head>
<body>
  <div class="card">
    <h1>⠃ BrailleSpeakGR</h1>
    <p>Εισάγετε το email και το ονοματεπώνυμό σας. Ο κωδικός OTP θα σταλεί αυτόματα στο email σας.</p>
    {% if sent %}
    <div class="success">✓ Ο κωδικός στάλθηκε στο email σας.</div>
    {% endif %}
    <form method="POST" action="/request-otp">
      <input type="email" name="email" placeholder="Email για αποστολή κωδικού"
             required autocomplete="email" aria-label="Email για αποστολή κωδικού OTP"
             style="width:100%;padding:12px;font-size:1rem;border-radius:12px;
             border:2px solid #2e4057;background:#0f1626;color:#eee;margin-bottom:12px;outline:none;">
      <input type="text" name="name" placeholder="Ονοματεπώνυμο"
             required autocomplete="name" aria-label="Ονοματεπώνυμο ή ψευδώνυμο"
             style="width:100%;padding:12px;font-size:1rem;border-radius:12px;
             border:2px solid #2e4057;background:#0f1626;color:#eee;margin-bottom:12px;outline:none;">
      <button type="submit">Αποστολή Κωδικού στο Email</button>
    </form>
    {% if sent %}
    <form method="GET" action="/enter-otp">
      <button type="submit" style="background: transparent; border: 2px solid #7ec8e3; color: #7ec8e3;">
        Έχω κωδικό →
      </button>
    </form>
    {% endif %}
    <div class="info">Ο κωδικός αποστέλλεται αυτόματα στο email που δηλώσατε</div>
  </div>
</body>
</html>
"""

OTP_PAGE = """
<!DOCTYPE html>
<html lang="el">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="theme-color" content="#2E4057">
  <title>BrailleSpeakGR — Κωδικός</title>
  <style>
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
           background: #1a1a2e; color: #eee; min-height: 100vh;
           display: flex; flex-direction: column; align-items: center;
           justify-content: center; padding: 20px; }
    .card { background: #16213e; border-radius: 20px; padding: 36px 28px;
            width: 100%; max-width: 340px; border: 1px solid #2e4057; text-align: center; }
    h1 { font-size: 1.5rem; color: #7ec8e3; margin-bottom: 8px; }
    p  { font-size: 0.9rem; color: #aaa; margin-bottom: 28px; }
    input { width: 100%; padding: 14px; font-size: 1.8rem; text-align: center;
            letter-spacing: 6px; border-radius: 12px; border: 2px solid #2e4057;
            background: #0f1626; color: #eee; margin-bottom: 16px; outline: none; }
    input:focus { border-color: #7ec8e3; }
    button { width: 100%; padding: 14px; font-size: 1rem; border-radius: 12px;
             background: #7ec8e3; color: #1a1a2e; border: none; cursor: pointer;
             font-weight: bold; }
    .error { color: #f07070; font-size: 0.9rem; margin-top: 12px; }
    .back { font-size: 0.85rem; color: #7ec8e3; margin-top: 16px; display: block; }
  </style>
</head>
<body>
  <div class="card">
    <h1>⠃ BrailleSpeakGR</h1>
    <p>Εισάγετε τον 6-ψήφιο κωδικό που λάβατε</p>
    <form method="POST" action="/verify-otp">
      <input type="number" name="otp" placeholder="000000"
             maxlength="6" autofocus inputmode="numeric">
      <button type="submit">Είσοδος</button>
    </form>
    {% if message %}
    <div class="error">⚠ {{ message }}</div>
    {% elif error %}
    <div class="error">⚠ Λάθος ή ληγμένος κωδικός.</div>
    {% endif %}
    <a href="/" class="back">← Επιστροφή</a>
  </div>
</body>
</html>
"""

# ------------------------------------------------------------------
# Routes
# ------------------------------------------------------------------
def load_frontend():
    frontend_path = os.path.join(os.path.dirname(__file__), 'index.html')
    with open(frontend_path, 'r', encoding='utf-8') as f:
        return f.read()

@app.route('/')
def index():
    if not session.get('authenticated'):
        return render_template_string(REQUEST_PAGE, sent=False)
    html = load_frontend()
    return render_template_string(html)

@app.route('/request-otp', methods=['POST'])
def request_otp():
    email = request.form.get('email', '').strip()
    name = request.form.get('name', 'Άγνωστος').strip() or 'Άγνωστος'

    if not email or '@' not in email:
        return render_template_string(REQUEST_PAGE, sent=False)

    otp = generate_otp()
    session['otp_h'] = otp_hash(otp)
    session['otp_tries'] = 0
    session['otp_time'] = time.time()
    session['otp_name'] = name
    session['otp_email'] = email
    session['authenticated'] = False

    log_otp_request(f'{name} <{email}>', otp_hash(otp))

    sent = send_otp_email(otp, name, email)
    print(f'OTP requested for {name} <{email}> — email sent to user: {sent}')
    return render_template_string(REQUEST_PAGE, sent=sent)

@app.route('/enter-otp', methods=['GET'])
def enter_otp():
    return render_template_string(OTP_PAGE, error=False)

@app.route('/verify-otp', methods=['POST'])
def verify_otp():
    entered = request.form.get('otp', '').strip()
    stored_h = session.get('otp_h')
    otp_time = session.get('otp_time', 0)

    # no active code in this browser / expiry / limit on wrong attempts per code
    if not stored_h:
        return render_template_string(OTP_PAGE, error=True,
            message='Δεν υπάρχει ενεργός κωδικός σε αυτόν τον browser. Ζητήστε νέο κωδικό από την αρχική σελίδα.')
    if time.time() - otp_time > otp_ttl_seconds():
        return render_template_string(OTP_PAGE, error=True,
            message='Ο κωδικός έχει λήξει. Ζητήστε νέο κωδικό από την αρχική σελίδα.')
    if session.get('otp_tries', 0) >= MAX_OTP_TRIES:
        return render_template_string(OTP_PAGE, error=True,
            message='Έχετε υπερβεί τις επιτρεπτές προσπάθειες. Ζητήστε νέο κωδικό από την αρχική σελίδα.')

    if hmac.compare_digest(otp_hash(entered), stored_h):
        session['authenticated'] = True
        log_otp_access(stored_h)
        session.pop('otp_h', None)
        return redirect(url_for('index'))
    else:
        tries = session.get('otp_tries', 0) + 1
        session['otp_tries'] = tries
        left = MAX_OTP_TRIES - tries
        if left > 1:
            msg = f'Λάθος κωδικός. Απομένουν {left} προσπάθειες.'
        elif left == 1:
            msg = 'Λάθος κωδικός. Απομένει 1 προσπάθεια.'
        else:
            msg = 'Λάθος κωδικός. Έχετε υπερβεί τις επιτρεπτές προσπάθειες. Ζητήστε νέο κωδικό από την αρχική σελίδα.'
        return render_template_string(OTP_PAGE, error=True, message=msg)

@app.route('/admin/logs')
def admin_logs():
    token = os.environ.get('ADMIN_TOKEN', '')
    if not token or not hmac.compare_digest(request.args.get('token', ''), token):
        return ('Not found', 404)
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute('SELECT * FROM access_log ORDER BY id DESC').fetchall()
    conn.close()
    html = '''<!DOCTYPE html>
<html lang="el"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>BrailleSpeakGR — Logs</title>
<style>
body{font-family:sans-serif;background:#1a1a2e;color:#eee;padding:20px}
h1{color:#7ec8e3;margin-bottom:16px}
table{width:100%;border-collapse:collapse;font-size:0.85rem}
th{background:#2e4057;padding:8px;text-align:left}
td{padding:8px;border-bottom:1px solid #2e4057}
.granted{color:#6bdb8f}.pending{color:#f0c040}
</style></head><body>
<h1>⠃ BrailleSpeakGR — Access Log</h1>
<table><tr><th>#</th><th>Όνομα</th><th>OTP</th><th>Αίτηση</th><th>Πρόσβαση</th><th>Status</th></tr>'''
    for r in rows:
        status_class = 'granted' if r[5] == 'granted' else 'pending'
        html += f'<tr><td>{r[0]}</td><td>{r[1]}</td><td>{r[2]}</td><td>{r[3]}</td><td>{r[4] or "-"}</td><td class="{status_class}">{r[5]}</td></tr>'
    html += '</table></body></html>'
    return html

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

def split_for_speech(text, first=300, rest=700):
    """Split the recognised text into chunks for speech synthesis: a short first chunk so that
    the audio can start early, then longer chunks. Cuts at sentence ends, then at line breaks,
    then at spaces; joining the chunks with a space gives back the text."""
    import re as _re
    text = ' '.join(str(text).split())
    if not text:
        return []
    parts = _re.split(r'(?<=[.;!?\u00b7\u0387\u037e\u2026])\s+', text)
    chunks, cur, limit = [], '', first
    for part in parts:
        while len(part) > limit:                         # a very long sentence: cut at a space
            cut = part.rfind(' ', 0, limit)
            cut = cut if cut > limit // 2 else limit
            piece, part = part[:cut].strip(), part[cut:].strip()
            if cur:
                chunks.append(cur); cur = ''; limit = rest
            chunks.append(piece); limit = rest
        if cur and len(cur) + 1 + len(part) > limit:
            chunks.append(cur); cur = part; limit = rest
        else:
            cur = (cur + ' ' + part).strip()
    if cur:
        chunks.append(cur)
    return chunks


def bench_ok():
    """Measurement access: header X-Bench-Token equal to the environment variable BENCH_TOKEN.
    Disabled (always False) when BENCH_TOKEN is not set."""
    token = os.environ.get('BENCH_TOKEN', '')
    return bool(token) and hmac.compare_digest(request.headers.get('X-Bench-Token', ''), token)

@app.route('/process', methods=['POST'])
def process():
    if not (session.get('authenticated') or bench_ok()):
        return jsonify({'success': False, 'error': 'Unauthorized'}), 401

    t_total_start = time.time()
    timing = {}
    want_audio = request.args.get('audio', '1') != '0'      # audio=0: text and Braille only

    if 'image' not in request.files:
        return jsonify({'success': False, 'error': 'No image provided'}), 400

    image_file = request.files['image']
    image_bytes = image_file.read()

    if len(image_bytes) == 0:
        return jsonify({'success': False, 'error': 'Empty image'}), 400

    t_ocr_start = time.time()
    ocr_result = ocr_image(image_bytes, GOOGLE_API_KEY)
    timing['ocr_seconds'] = round(time.time() - t_ocr_start, 3)

    if not ocr_result['success']:
        return jsonify({'success': False, 'error': f'OCR failed: {ocr_result["error"]}', 'timing': timing}), 500

    greek_text = ocr_result['text']
    if not greek_text.strip():
        return jsonify({'success': False, 'error': 'No text detected in image', 'timing': timing}), 200

    t_braille_start = time.time()
    braille_result = transcribe(greek_text)
    timing['braille_ms'] = round((time.time() - t_braille_start) * 1000, 2)

    audio_b64, voice_used = None, None
    if want_audio:
        t_tts_start = time.time()
        tts_result = synthesize_speech(greek_text, GOOGLE_API_KEY)
        timing['tts_seconds'] = round(time.time() - t_tts_start, 3)

        if not tts_result['success']:
            return jsonify({'success': False, 'error': f'TTS failed: {tts_result["error"]}',
                            'greek_text': greek_text, 'braille': braille_result['braille'], 'timing': timing}), 500

        audio_b64 = base64.b64encode(tts_result['audio_bytes']).decode('utf-8')
        voice_used = tts_result['voice_used']
    timing['total_seconds'] = round(time.time() - t_total_start, 3)

    return jsonify({
        'success': True,
        'greek_text': braille_result['source'],      # NFC text = coordinate system of the map
        'braille': braille_result['braille'],
        'cell_count': braille_result['cell_count'],
        # position map (v2): consumed by index.html for text <-> Braille cross-highlighting
        'cells': braille_result['cells'],
        'pm_start': braille_result['pm_start'],
        'pm_end': braille_result['pm_end'],
        'char_cells': braille_result['char_cells'],
        'cell_chars': braille_result['cell_chars'],
        'unmapped': braille_result['unmapped'],
        'audio_b64': audio_b64,
        'voice_used': voice_used,
        'speech_chunks': split_for_speech(braille_result['source']),
        'language_detected': ocr_result['language'],
        'timing': timing,
        'error': ''
    })

@app.route('/speak', methods=['POST'])
def speak():
    """Speech for one chunk of text (the browser asks for the chunks one after the other)."""
    if not (session.get('authenticated') or bench_ok()):
        return jsonify({'success': False, 'error': 'Unauthorized'}), 401
    data = request.get_json(silent=True) or {}
    text = str(data.get('text', '')).strip()
    if not text:
        return jsonify({'success': False, 'error': 'No text'}), 400
    if len(text) > 1500:
        return jsonify({'success': False, 'error': 'Text too long'}), 400
    t0 = time.time()
    tts_result = synthesize_speech(text, GOOGLE_API_KEY)
    timing = {'tts_seconds': round(time.time() - t0, 3)}
    if not tts_result['success']:
        return jsonify({'success': False, 'error': f'TTS failed: {tts_result["error"]}', 'timing': timing}), 500
    return jsonify({'success': True, 'audio_b64': base64.b64encode(tts_result['audio_bytes']).decode('utf-8'),
                    'voice_used': tts_result['voice_used'], 'timing': timing, 'error': ''})

@app.route('/health')
def health():
    return jsonify({'status': 'ok', 'service': 'BrailleSpeakGR',
                    'api_key_set': GOOGLE_API_KEY != 'YOUR_API_KEY_HERE'})

if __name__ == '__main__':
    print('=' * 50)
    print('  BrailleSpeakGR — Flask Server + Email OTP')
    print('=' * 50)
    if GOOGLE_API_KEY == 'YOUR_API_KEY_HERE':
        print('⚠  WARNING: Set GOOGLE_API_KEY before use!')
    else:
        print(f'✓  API key loaded ({GOOGLE_API_KEY[:8]}...)')
    print(f'✓  Email OTP: {GMAIL_USER}')

    import socket
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(('8.8.8.8', 80))
        local_ip = s.getsockname()[0]
        s.close()
    except Exception:
        local_ip = '127.0.0.1'

    print(f'✓  Server starting...')
    print(f'   Desktop : http://localhost:5000')
    print(f'   Mobile  : http://{local_ip}:5000')
    print('=' * 50)

    app.run(host='0.0.0.0', port=5000, debug=False)
