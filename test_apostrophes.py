import sys
sys.path.insert(0, '/tmp/proto/BrailleSpeakGR_prototype')
from braille_engine import transcribe, _greek_letter

tests = {
    "U+02BC (ground truth)": chr(0x02BC),
    "U+1FBD (OCR, 32x)": chr(0x1FBD),
    "U+0027 (OCR, 7x)": chr(0x0027),
    "U+2019 (already mapped)": chr(0x2019),
}
for name, ch in tests.items():
    r = transcribe(chr(0x03B1) + ch + chr(0x03BB))  # alpha + ch + lambda
    print(name, 'codepoint=U+%04X' % ord(ch), '-> braille cells:', r['cells'], 'greek_letter()=', _greek_letter(ch))
