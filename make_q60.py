# make_q60.py
# Creates measurements\images_1280_q60 from the images in measurements\images:
# same size as measurements\images_1280 (906 x 1280), JPEG quality 60.
# Run it from the BrailleSpeakGR_prototype folder:   py make_q60.py
import os
from PIL import Image

src = os.path.join('measurements', 'images')
ref = os.path.join('measurements', 'images_1280')
dst = os.path.join('measurements', 'images_1280_q60')
os.makedirs(dst, exist_ok=True)

for name in sorted(os.listdir(src)):
    if not name.lower().endswith('.jpg'):
        continue
    im = Image.open(os.path.join(src, name)).convert('RGB')
    size = Image.open(os.path.join(ref, name)).size
    if im.size != size:
        im = im.resize(size, Image.LANCZOS)
    out = os.path.join(dst, name)
    im.save(out, 'JPEG', quality=60)
    print(name, size, os.path.getsize(out), 'bytes')

print('done:', len([n for n in os.listdir(dst) if n.lower().endswith('.jpg')]), 'files in', dst)
