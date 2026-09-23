# ============================================================
# tts_module.py
# BrailleSpeakGR — TTS Module
# Google Cloud Text-to-Speech: el-GR WaveNet Neural Voice
# Author: Alexandros Angelis (ORCID: 0000-0003-2607-4844)
# ============================================================

import os
import json
import base64
import urllib.request
import urllib.error


# Available Greek WaveNet voices
VOICE_OPTIONS = {
    'female': 'el-GR-Wavenet-A',   # Primary — female WaveNet
    'male':   'el-GR-Standard-B',  # Fallback — male Standard
}


def synthesize_speech(text: str, api_key: str, voice: str = 'female') -> dict:
    """
    Convert Greek text to speech using Google Cloud TTS.

    Args:
        text:    Greek text string to synthesize
        api_key: Google Cloud TTS API key
        voice:   'female' (WaveNet) or 'male' (Standard)

    Returns dict with keys:
        'success':      bool
        'audio_bytes':  bytes  — MP3 audio data
        'error':        str    — error message if success=False
        'voice_used':   str    — voice name used
    """
    voice_name = VOICE_OPTIONS.get(voice, VOICE_OPTIONS['female'])
    url = f'https://texttospeech.googleapis.com/v1/text:synthesize?key={api_key}'

    payload = {
        "input": {
            "text": text
        },
        "voice": {
            "languageCode": "el-GR",
            "name": voice_name,
            "ssmlGender": "FEMALE" if voice == 'female' else "MALE"
        },
        "audioConfig": {
            "audioEncoding": "MP3",
            "speakingRate": 0.95,     # Slightly slower for clarity
            "pitch": 0.0,
            "volumeGainDb": 0.0
        }
    }

    data = json.dumps(payload).encode('utf-8')
    req = urllib.request.Request(
        url,
        data=data,
        headers={'Content-Type': 'application/json'},
        method='POST'
    )

    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            result = json.loads(response.read().decode('utf-8'))

        audio_content = result.get('audioContent', '')
        if not audio_content:
            return {
                'success': False,
                'audio_bytes': b'',
                'error': 'No audio content in response',
                'voice_used': voice_name
            }

        audio_bytes = base64.b64decode(audio_content)
        return {
            'success': True,
            'audio_bytes': audio_bytes,
            'error': '',
            'voice_used': voice_name
        }

    except urllib.error.HTTPError as e:
        body = e.read().decode('utf-8', errors='ignore')
        # Fallback: try Standard voice if WaveNet fails
        if 'WaveNet' in voice_name and e.code == 400:
            return synthesize_speech(text, api_key, voice='male')
        return {
            'success': False,
            'audio_bytes': b'',
            'error': f'HTTP {e.code}: {body[:200]}',
            'voice_used': voice_name
        }
    except urllib.error.URLError as e:
        return {
            'success': False,
            'audio_bytes': b'',
            'error': f'Network error: {e.reason}',
            'voice_used': voice_name
        }
    except Exception as e:
        return {
            'success': False,
            'audio_bytes': b'',
            'error': str(e),
            'voice_used': voice_name
        }


def synthesize_to_file(text: str, api_key: str, output_path: str = '/tmp/output.mp3') -> dict:
    """Convenience wrapper: synthesize → save to MP3 file."""
    result = synthesize_speech(text, api_key)
    if result['success']:
        try:
            with open(output_path, 'wb') as f:
                f.write(result['audio_bytes'])
            result['output_path'] = output_path
        except Exception as e:
            result['success'] = False
            result['error'] = f'File write error: {e}'
    return result


# ------------------------------------------------------------------
# Quick test (run: python tts_module.py)
# Requires: GOOGLE_API_KEY environment variable
# ------------------------------------------------------------------
if __name__ == '__main__':
    api_key = os.environ.get('GOOGLE_API_KEY', '')
    if not api_key:
        print('⚠  Set GOOGLE_API_KEY environment variable to test.')
        print('   Example: export GOOGLE_API_KEY=your_key_here')
    else:
        test_text = 'Αυτοκίνητο στον ουρανό. Ευρώπη και Ελλάδα.'
        print(f'Testing TTS with: "{test_text}"')
        result = synthesize_to_file(test_text, api_key, '/tmp/test_tts.mp3')
        if result['success']:
            size = len(result['audio_bytes'])
            print(f'✓ TTS success | Voice: {result["voice_used"]} | Size: {size} bytes')
            print(f'  Saved to: {result.get("output_path", "N/A")}')
        else:
            print(f'✗ TTS failed: {result["error"]}')
