"""블렌더 바닥용 지도 만들기: 오픈스트리트맵 지도 그림을 받아 바다·도로·잔디·땅으로 나눈 그림을 만듦.
출처: © OpenStreetMap 기여자 (ODbL). 깃허브 자동 작업에서만 실행 (한 번에 60장 남짓)."""
import io, json, math, os, sys, time, urllib.request
import numpy as np
from PIL import Image, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'ground'); os.makedirs(OUT, exist_ok=True)
UA = 'panama-map-dapsa/1.0 (github.com/FREEDOM96-coder/panama-map)'
LAT0, LON0 = 8.9762, -79.5105
KX, KY = 111320 * math.cos(math.radians(LAT0)), 110574

LAYERS = {  # 이름: (확대 단계, 남, 서, 북, 동)
    'near': (17, 8.9665, -79.5205, 8.9875, -79.4985),
    'far':  (15, 8.9480, -79.5560, 9.0150, -79.4700),
}

def tx(lon, z): return (lon + 180) / 360 * 2 ** z
def ty(lat, z):
    r = math.radians(lat); return (1 - math.log(math.tan(r) + 1 / math.cos(r)) / math.pi) / 2 * 2 ** z
def tlon(x, z): return x / 2 ** z * 360 - 180
def tlat(y, z): return math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / 2 ** z))))

def get(z, x, y):
    url = f'https://tile.openstreetmap.org/{z}/{x}/{y}.png'
    for k in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=30) as r:
                return Image.open(io.BytesIO(r.read())).convert('RGB')
        except Exception as e:
            print('  다시 시도', url, e); time.sleep(3 + 3 * k)
    raise SystemExit('지도 그림을 받지 못했어요: ' + url)

def near(a, c, d): return (np.abs(a - np.array(c, dtype=np.int16)).sum(axis=2) <= d)

def classify(img):
    a = np.asarray(img).astype(np.int16)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    water = near(a, (170, 211, 223), 30)
    green = (~water) & (g - r > 10) & (g >= b - 4)
    road = (~water) & ((a.min(axis=2) > 246) | near(a, (252, 214, 164), 24) | near(a, (247, 250, 191), 24) |
                       near(a, (249, 178, 156), 24) | near(a, (232, 146, 162), 24))
    cls = np.zeros(r.shape, np.uint8)            # 0 땅, 1 바다, 2 도로, 3 잔디
    cls[road] = 2; cls[green] = 3; cls[water] = 1
    c = Image.fromarray(cls).filter(ImageFilter.ModeFilter(5))   # 글자·작은 점 지우기
    cls = np.asarray(c)
    rgb = np.zeros(cls.shape + (3,), np.uint8)
    rgb[..., 0] = (cls == 1) * 255; rgb[..., 1] = (cls == 2) * 255; rgb[..., 2] = (cls == 3) * 255
    return Image.fromarray(rgb).filter(ImageFilter.GaussianBlur(0.7))

meta = {}
for name, (z, s, w, n, e) in LAYERS.items():
    x0, x1 = int(tx(w, z)), int(tx(e, z)); y0, y1 = int(ty(n, z)), int(ty(s, z))
    print(name, '지도 그림', (x1 - x0 + 1) * (y1 - y0 + 1), '장')
    mos = Image.new('RGB', ((x1 - x0 + 1) * 256, (y1 - y0 + 1) * 256))
    for x in range(x0, x1 + 1):
        for y in range(y0, y1 + 1):
            mos.paste(get(z, x, y), ((x - x0) * 256, (y - y0) * 256)); time.sleep(0.15)
    classify(mos).save(os.path.join(OUT, name + '.png'))
    W, S, E, N = tlon(x0, z), tlat(y1 + 1, z), tlon(x1 + 1, z), tlat(y0, z)
    meta[name] = {'x0': (W - LON0) * KX, 'x1': (E - LON0) * KX, 'y0': (S - LAT0) * KY, 'y1': (N - LAT0) * KY}
json.dump(meta, open(os.path.join(OUT, 'ground.json'), 'w'))
print(meta)
