"""렌더 사진 오른쪽 아래에 출처 표시 넣기"""
import sys
from PIL import Image, ImageDraw, ImageFont
p = sys.argv[1]; im = Image.open(p).convert('RGB'); W, H = im.size
t = 'Buildings: Google Open Buildings, OpenStreetMap contributors (ODbL) | Map data (c) OpenStreetMap contributors | Rendered with Blender'
try: f = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', max(12, H // 90))
except Exception: f = ImageFont.load_default()
d = ImageDraw.Draw(im, 'RGBA'); x0, y0, x1, y1 = d.textbbox((0, 0), t, font=f); pad = H // 200 + 4
w, h = x1 - x0, y1 - y0; X, Y = W - w - pad * 3, H - h - pad * 3
d.rectangle((X - pad, Y - pad, X + w + pad, Y + h + pad * 1.6), fill=(0, 0, 0, 110)); d.text((X, Y), t, font=f, fill=(255, 255, 255, 230))
im.save(p, quality=92); print('출처 표시 완료', p)
