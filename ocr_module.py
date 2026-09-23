import os, base64, json, urllib.request, urllib.error

def ocr_image(image_bytes, api_key):
    image_b64 = base64.b64encode(image_bytes).decode('utf-8')
    url = f'https://vision.googleapis.com/v1/images:annotate?key={api_key}'
    payload = {"requests": [{"image": {"content": image_b64}, "features": [{"type": "TEXT_DETECTION", "maxResults": 1}], "imageContext": {"languageHints": ["el"]}}]}
    data = json.dumps(payload, ensure_ascii=False).encode('utf-8')
    req = urllib.request.Request(url, data=data, headers={'Content-Type': 'application/json; charset=utf-8'}, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            result = json.loads(response.read().decode('utf-8'))
        r = result.get('responses', [{}])[0]
        if 'error' in r:
            return {'success': False, 'text': '', 'error': r['error'].get('message', 'error'), 'language': ''}
        full_text = r.get('fullTextAnnotation', {}).get('text', '')
        if not full_text:
            ann = r.get('textAnnotations', [])
            full_text = ann[0].get('description', '') if ann else ''
        return {'success': True, 'text': full_text.strip(), 'error': '', 'language': 'el'}
    except Exception as e:
        return {'success': False, 'text': '', 'error': str(e), 'language': ''}