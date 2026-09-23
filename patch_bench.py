import shutil
p = 'app.py'
s = open(p, encoding='utf-8-sig').read()
shutil.copy(p, 'app.py.bak2')

old = "@app.route('/process', methods=['POST'])\ndef process():\n    if not session.get('authenticated'):"
new = '''def bench_ok():
    """Measurement access: header X-Bench-Token equal to the environment variable BENCH_TOKEN.
    Disabled (always False) when BENCH_TOKEN is not set."""
    token = os.environ.get('BENCH_TOKEN', '')
    return bool(token) and hmac.compare_digest(request.headers.get('X-Bench-Token', ''), token)

@app.route('/process', methods=['POST'])
def process():
    if not (session.get('authenticated') or bench_ok()):'''
assert s.count(old) == 1, 'process() block not found'
s = s.replace(old, new)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('done - app.py updated, backup saved as app.py.bak2')
