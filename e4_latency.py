#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
E4 - latency of the deployed pipeline (no human participants).

Sends each image of a folder to the /process endpoint of the service r times, in a
shuffled order (fixed seed), after a few warm-up calls that are discarded.  For every
call it records the wall-clock time seen by the client and the stage timings reported
by the server (OCR, transcription, TTS, total).  Access uses the header X-Bench-Token
(environment variable BENCH_TOKEN on both sides); the token is never printed or stored.

Outputs (folder --out): latency_raw.csv, latency_summary.json, latency_summary.md.
Percentiles use linear interpolation between order statistics (like numpy's default).

Usage (one line):
  py e4_latency.py --url https://SERVICE.run.app --images measurements\\images --reps 30
      --network "Wi-Fi, about 40 Mbit/s" --label "revision braillespeakgr-test-00010" --out measurements\\results_e4
"""
import argparse, csv, glob, json, mimetypes, os, platform, random, statistics, sys, time, uuid
import urllib.request, urllib.error


def percentile(xs, q):
    xs = sorted(xs)
    if not xs:
        return float('nan')
    if len(xs) == 1:
        return xs[0]
    pos = (len(xs) - 1) * q
    lo = int(pos); hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)


def multipart(field, filename, data, ctype):
    b = uuid.uuid4().hex
    head = (f'--{b}\r\nContent-Disposition: form-data; name="{field}"; filename="{filename}"\r\n'
            f'Content-Type: {ctype}\r\n\r\n').encode('utf-8')
    tail = f'\r\n--{b}--\r\n'.encode('utf-8')
    return head + data + tail, f'multipart/form-data; boundary={b}'


def call(url, token, path):
    data = open(path, 'rb').read()
    ctype = mimetypes.guess_type(path)[0] or 'image/jpeg'
    body, ct = multipart('image', os.path.basename(path), data, ctype)
    req = urllib.request.Request(url.rstrip('/') + '/process', data=body, method='POST',
                                 headers={'Content-Type': ct, 'X-Bench-Token': token})
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            raw = r.read(); status = r.status
    except urllib.error.HTTPError as e:
        raw = e.read(); status = e.code
    except Exception as e:
        return {'status': 0, 'wall_s': time.perf_counter() - t0, 'error': str(e)[:80], 'up_bytes': len(body), 'down_bytes': 0}
    wall = time.perf_counter() - t0
    out = {'status': status, 'wall_s': wall, 'up_bytes': len(body), 'down_bytes': len(raw), 'error': ''}
    try:
        j = json.loads(raw.decode('utf-8'))
        t = j.get('timing', {})
        out.update(ok=bool(j.get('success')), ocr_s=t.get('ocr_seconds'), braille_ms=t.get('braille_ms'),
                   tts_s=t.get('tts_seconds'), server_total_s=t.get('total_seconds'),
                   chars=len(j.get('greek_text', '')), cells=j.get('cell_count'))
        if not j.get('success'):
            out['error'] = str(j.get('error', ''))[:80]
    except Exception:
        out['ok'] = False; out['error'] = 'non-JSON response (check the token and the URL)'
    return out


def summarise(rows, keys):
    res = {'n': len(rows)}
    for k in keys:
        xs = [r[k] for r in rows if r.get(k) is not None]
        if xs:
            res[k] = {'median': statistics.median(xs), 'p95': percentile(xs, 0.95), 'min': min(xs), 'max': max(xs),
                      'mean': statistics.fmean(xs)}
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--url', required=True); ap.add_argument('--images', required=True)
    ap.add_argument('--reps', type=int, default=30); ap.add_argument('--warmup', type=int, default=3)
    ap.add_argument('--seed', type=int, default=13); ap.add_argument('--pause', type=float, default=0.5)
    ap.add_argument('--network', default='(not stated)'); ap.add_argument('--label', default='')
    ap.add_argument('--out', default='results_e4')
    a = ap.parse_args()
    token = os.environ.get('BENCH_TOKEN', '')
    if not token:
        sys.exit('Set the environment variable BENCH_TOKEN first.')
    paths = sorted(p for ext in ('*.jpg', '*.jpeg', '*.png', '*.webp') for p in glob.glob(os.path.join(a.images, ext)))
    if not paths:
        sys.exit('No images found in ' + a.images)
    print(f'{len(paths)} images, {a.reps} repetitions each, {a.warmup} warm-up calls (discarded)')
    for i in range(a.warmup):
        r = call(a.url, token, paths[i % len(paths)])
        print(f'  warm-up {i + 1}: status {r["status"]} wall {r["wall_s"]:.2f}s {r.get("error", "")}')
    plan = [(p, k) for p in paths for k in range(a.reps)]
    random.Random(a.seed).shuffle(plan)
    rows = []
    for n, (p, k) in enumerate(plan, 1):
        r = call(a.url, token, p); r.update(image=os.path.basename(p), rep=k)
        r['when'] = time.strftime('%Y-%m-%d %H:%M:%S'); rows.append(r)
        if n % 10 == 0 or n == len(plan):
            print(f'  {n}/{len(plan)} calls')
        time.sleep(a.pause)
    os.makedirs(a.out, exist_ok=True)
    cols = ['image', 'rep', 'when', 'status', 'ok', 'error', 'wall_s', 'ocr_s', 'braille_ms', 'tts_s', 'server_total_s',
            'chars', 'cells', 'up_bytes', 'down_bytes']
    with open(os.path.join(a.out, 'latency_raw.csv'), 'w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction='ignore'); w.writeheader(); w.writerows(rows)
    good = [r for r in rows if r.get('ok')]
    for r in good:
        if r.get('server_total_s') is not None:
            r['overhead_s'] = r['wall_s'] - r['server_total_s']      # network + upload + download + cold effects
    keys = ['wall_s', 'server_total_s', 'ocr_s', 'braille_ms', 'tts_s', 'overhead_s']
    res = {'meta': {'url': a.url, 'label': a.label, 'network': a.network, 'reps': a.reps, 'warmup': a.warmup, 'seed': a.seed,
                    'started': rows[0]['when'], 'finished': rows[-1]['when'], 'python': platform.python_version(),
                    'machine': platform.platform(), 'images': [os.path.basename(p) for p in paths]},
           'calls': len(rows), 'successful': len(good), 'failed': len(rows) - len(good),
           'overall': summarise(good, keys), 'per_image': {}}
    for p in paths:
        name = os.path.basename(p); sub = [r for r in good if r['image'] == name]
        d = summarise(sub, keys)
        if sub:
            d['chars'] = sub[0].get('chars'); d['cells'] = sub[0].get('cells')
        res['per_image'][name] = d
    with open(os.path.join(a.out, 'latency_summary.json'), 'w', encoding='utf-8') as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    lines = [f'# E4 latency - {a.label}', f'Network: {a.network}. Calls: {len(rows)} (successful {len(good)}). Seconds unless stated.', '',
             '| image | chars | wall median | wall P95 | OCR median | Braille ms median | TTS median | server total median |', '|---|---|---|---|---|---|---|---|']
    for name, d in res['per_image'].items():
        if 'wall_s' in d:
            lines.append(f"| {name} | {d.get('chars')} | {d['wall_s']['median']:.2f} | {d['wall_s']['p95']:.2f} | {d['ocr_s']['median']:.2f} | "
                         f"{d['braille_ms']['median']:.2f} | {d['tts_s']['median']:.2f} | {d['server_total_s']['median']:.2f} |")
    o = res['overall']
    if 'wall_s' in o:
        lines.append(f"| ALL | | {o['wall_s']['median']:.2f} | {o['wall_s']['p95']:.2f} | {o['ocr_s']['median']:.2f} | "
                     f"{o['braille_ms']['median']:.2f} | {o['tts_s']['median']:.2f} | {o['server_total_s']['median']:.2f} |")
    open(os.path.join(a.out, 'latency_summary.md'), 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
    print('\n'.join(lines)); print('\nwritten to', a.out)


if __name__ == '__main__':
    main()
