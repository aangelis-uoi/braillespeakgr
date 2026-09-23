import shutil
p = 'app.py'
s = open(p, encoding='utf-8-sig').read()
shutil.copy(p, 'app.py.bak3')

# 1) chunking helper, placed before the /process route
old_a = "def bench_ok():"
new_a = '''def split_for_speech(text, first=300, rest=700):
    """Split the recognised text into chunks for speech synthesis: a short first chunk so that
    the audio can start early, then longer chunks. Cuts at sentence ends, then at line breaks,
    then at spaces; joining the chunks with a space gives back the text."""
    import re as _re
    text = ' '.join(str(text).split())
    if not text:
        return []
    parts = _re.split(r'(?<=[.;!?\\u00b7\\u0387\\u037e\\u2026])\\s+', text)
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


def bench_ok():'''
assert s.count(old_a) == 1, 'bench_ok not found (apply patch_bench.py first)'
s = s.replace(old_a, new_a)

# 2) /process: optional audio
old_b = "    t_total_start = time.time()\n    timing = {}\n\n    if 'image' not in request.files:"
new_b = "    t_total_start = time.time()\n    timing = {}\n    want_audio = request.args.get('audio', '1') != '0'      # audio=0: text and Braille only\n\n    if 'image' not in request.files:"
assert s.count(old_b) == 1, 'process() start not found'
s = s.replace(old_b, new_b)

old_c = """    t_tts_start = time.time()
    tts_result = synthesize_speech(greek_text, GOOGLE_API_KEY)
    timing['tts_seconds'] = round(time.time() - t_tts_start, 3)

    if not tts_result['success']:
        return jsonify({'success': False, 'error': f'TTS failed: {tts_result["error"]}',
                        'greek_text': greek_text, 'braille': braille_result['braille'], 'timing': timing}), 500

    audio_b64 = base64.b64encode(tts_result['audio_bytes']).decode('utf-8')
    timing['total_seconds'] = round(time.time() - t_total_start, 3)
"""
new_c = """    audio_b64, voice_used = None, None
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
"""
assert s.count(old_c) == 1, 'TTS block not found'
s = s.replace(old_c, new_c)

old_d = "        'audio_b64': audio_b64,\n        'voice_used': tts_result['voice_used'],"
new_d = "        'audio_b64': audio_b64,\n        'voice_used': voice_used,\n        'speech_chunks': split_for_speech(braille_result['source']),"
assert s.count(old_d) == 1, 'response block not found'
s = s.replace(old_d, new_d)

# 3) /speak: audio for one chunk
old_e = "@app.route('/health')"
new_e = '''@app.route('/speak', methods=['POST'])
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

@app.route('/health')'''
assert s.count(old_e) == 1, 'health route not found'
s = s.replace(old_e, new_e)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('done - app.py updated, backup saved as app.py.bak3')
