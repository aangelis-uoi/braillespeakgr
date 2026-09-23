#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
E4b - latency of the text-first pipeline with chunked speech (no human participants).

Emulates the browser: POST /process?audio=0 (text, Braille, position map, list of speech chunks),
then POST /speak for the chunks one after the other.  Per request it records
  t_text        time until the text and Braille response has been read completely
  t_first_audio time until the first speech chunk has been received (playback can start)
  t_all_audio   time until the last chunk has been received
and the server times.  Images are sent in shuffled order after discarded warm-up calls.
Access uses the header X-Bench-Token (environment variable BENCH_TOKEN); it is never printed.

Usage (one line):
  py e4_latency_split.py --url https://SERVICE.run.app --images measurements\\images_1280 --reps 10
      --network "..." --label "..." --out measurements\\results_e4_split
"""
import argparse, csv, glob, json, mimetypes, os, platform, random, statistics, sys, time, uuid
import urllib.request, urllib.error


def percentile(xs, q):
    xs = sorted(xs)
    if not xs:
        return float('nan')
    if len(xs) == 1:
        return xs[0]
    pos = (len(xs) - 1) * q; lo = int(pos); hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)


def multipart(field, filename, data, ctype):
    b = uuid.uuid4().hex
    head = (f'--{b}\r\nContent-Disposition: form-data; name="{field}"; filename="{filename}"\r\n'
            f'Content-Type: {ctype}\r\n\r\n').encode('utf-8')
    return head + data + f'\r\n--{b}--\r\n'.encode('utf-8'), f'multipart/form-data; boundary={b}'


def post(url, body, headers, timeout=90):
    req = urllib.request.Request(url, data=body, method='POST', headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read(); status = r.status
    except urllib.error.HTTPError as e:
        raw = e.read(); status = e.code
    return status, raw


def run_once(base, token, path):
    data = open(path, 'rb').read()
    body, ct = multipart('image', os.path.basename(path), data, mimetypes.guess_type(path)[0] or 'image/jpeg')
    out = {'status': 0, 'ok': False, 'error': '', 'up_bytes': len(body)}
    t0 = time.perf_counter()
    try:
        status, raw = post(base + '/process?audio=0', body, {'Content-Type': ct, 'X-Bench-Token': token})
    except Exception as e:
        out['error'] = str(e)[:80]; return out
    out['t_text_s'] = time.perf_counter() - t0; out['status'] = status; out['down_text_bytes'] = len(raw)
    try:
        j = json.loads(raw.decode('utf-8'))
    except Exception:
        out['error'] = 'non-JSON response (check the token and the URL)'; return out
    if not j.get('success'):
        out['error'] = str(j.get('error', ''))[:80]; return out
    t = j.get('timing', {})
    out.update(ocr_s=t.get('ocr_seconds'), braille_ms=t.get('braille_ms'), server_text_s=t.get('total_seconds'),
               chars=len(j.get('greek_text', '')), cells=j.get('cell_count'))
    chunks = j.get('speech_chunks') or []
    out['chunks'] = len(chunks); out['down_audio_bytes'] = 0; tts_first = tts_all = 0.0
    for i, c in enumerate(chunks):
        try:
            st, r2 = post(base + '/speak', json.dumps({'text': c}).encode('utf-8'),
                          {'Content-Type': 'application/json', 'X-Bench-Token': token})
            d = json.loads(r2.decode('utf-8'))
        except Exception as e:
            out['error'] = 'speak: ' + str(e)[:60]; return out
        if not d.get('success'):
            out['error'] = 'speak: ' + str(d.get('error', ''))[:60]; return out
        out['down_audio_bytes'] += len(r2)
        ts = (d.get('timing') or {}).get('tts_seconds') or 0.0
        tts_all += ts
        if i == 0:
            out['t_first_audio_s'] = time.perf_counter() - t0; tts_first = ts
    out['t_all_audio_s'] = time.perf_counter() - t0
    out.update(tts_first_s=tts_first, tts_all_s=tts_all, ok=True)
    return out


def summarise(rows, keys):
    res = {'n': len(rows)}
    for k in keys:
        xs = [r[k] for r in rows if r.get(k) is not None]
        if xs:
            res[k] = {'median': statistics.median(xs), 'p95': percentile(xs, 0.95), 'min': min(xs), 'max': max(xs)}
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--url', required=True); ap.add_argument('--images', required=True)
    ap.add_argument('--reps', type=int, default=10); ap.add_argument('--warmup', type=int, default=3)
    ap.add_argument('--seed', type=int, default=13); ap.add_argument('--pause', type=float, default=0.5)
    ap.add_argument('--network', default='(not stated)'); ap.add_argument('--label', default='')
    ap.add_argument('--out', default='results_e4_split')
    a = ap.parse_args()
    token = os.environ.get('BENCH_TOKEN', '')
    if not token:
        sys.exit('Set the environment variable BENCH_TOKEN first.')
    base = a.url.rstrip('/')
    paths = sorted(p for ext in ('*.jpg', '*.jpeg', '*.png', '*.webp') for p in glob.glob(os.path.join(a.images, ext)))
    if not paths:
        sys.exit('No images found in ' + a.images)
    print(f'{len(paths)} images, {a.reps} repetitions each, {a.warmup} warm-up calls (discarded)')
    for i in range(a.warmup):
        r = run_once(base, token, paths[i % len(paths)])
        print(f'  warm-up {i + 1}: ok={r["ok"]} text {r.get("t_text_s", 0):.2f}s  all audio {r.get("t_all_audio_s", 0):.2f}s {r["error"]}')
    plan = [(p, k) for p in paths for k in range(a.reps)]
    random.Random(a.seed).shuffle(plan)
    rows = []
    for n, (p, k) in enumerate(plan, 1):
        r = run_once(base, token, p); r.update(image=os.path.basename(p), rep=k, when=time.strftime('%Y-%m-%d %H:%M:%S'))
        rows.append(r)
        if n % 10 == 0 or n == len(plan):
            print(f'  {n}/{len(plan)} calls')
        time.sleep(a.pause)
    os.makedirs(a.out, exist_ok=True)
    cols = ['image', 'rep', 'when', 'ok', 'error', 't_text_s', 't_first_audio_s', 't_all_audio_s', 'ocr_s', 'braille_ms',
            'server_text_s', 'tts_first_s', 'tts_all_s', 'chunks', 'chars', 'cells', 'up_bytes', 'down_text_bytes', 'down_audio_bytes']
    with open(os.path.join(a.out, 'latency_split_raw.csv'), 'w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction='ignore'); w.writeheader(); w.writerows(rows)
    good = [r for r in rows if r.get('ok')]
    keys = ['t_text_s', 't_first_audio_s', 't_all_audio_s', 'ocr_s', 'braille_ms', 'server_text_s', 'tts_first_s', 'tts_all_s']
    res = {'meta': {'url': a.url, 'label': a.label, 'network': a.network, 'reps': a.reps, 'warmup': a.warmup, 'seed': a.seed,
                    'started': rows[0]['when'], 'finished': rows[-1]['when'], 'python': platform.python_version(),
                    'machine': platform.platform(), 'images': [os.path.basename(p) for p in paths]},
           'calls': len(rows), 'successful': len(good), 'overall': summarise(good, keys), 'per_image': {}}
    lines = [f'# E4b latency, text first and chunked speech - {a.label}', f'Network: {a.network}. Calls: {len(rows)} (successful {len(good)}). Seconds unless stated.', '',
             '| image | chars | chunks | text median | text P95 | first audio median | first audio P95 | all audio median | all audio P95 |', '|---|---|---|---|---|---|---|---|---|']
    for p in paths:
        name = os.path.basename(p); sub = [r for r in good if r['image'] == name]
        d = summarise(sub, keys)
        if sub:
            d['chars'] = sub[0].get('chars'); d['chunks'] = sub[0].get('chunks')
            lines.append(f"| {name} | {d['chars']} | {d['chunks']} | {d['t_text_s']['median']:.2f} | {d['t_text_s']['p95']:.2f} | "
                         f"{d['t_first_audio_s']['median']:.2f} | {d['t_first_audio_s']['p95']:.2f} | {d['t_all_audio_s']['median']:.2f} | {d['t_all_audio_s']['p95']:.2f} |")
        res['per_image'][name] = d
    json.dump(res, open(os.path.join(a.out, 'latency_split_summary.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    open(os.path.join(a.out, 'latency_split_summary.md'), 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
    print('\n'.join(lines)); print('\nwritten to', a.out)


if __name__ == '__main__':
    main()
