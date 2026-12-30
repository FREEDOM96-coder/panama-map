"""오픈스트리트맵 도로 선 받기 → ground/roads.json (블렌더 좌표, 미터) + 위에서 본 확인용 지도 roads_map.png
자료: © OpenStreetMap 기여자 (ODbL)"""
import gzip, json, math, os, sys
from PIL import Image, ImageDraw, ImageFont
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
from fetch_osm import MIRRORS
import time, urllib.parse, urllib.request
LAT0, LON0 = 8.9762, -79.5105
KX, KY = 111320 * math.cos(math.radians(LAT0)), 110574
P = lambda la, lo: ((lo - LON0) * KX, (la - LAT0) * KY)
BB = (8.9640, -79.5230, 8.9900, -79.4960)
q = f'[out:json][timeout:90];way["highway"]({BB[0]},{BB[1]},{BB[2]},{BB[3]});out tags geom;'
data = urllib.parse.urlencode({'data': q}).encode(); j = None
for url in MIRRORS:
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers={'User-Agent': 'panama-map-dapsa/1.0'}), timeout=120) as r:
            j = json.load(r)
        if j.get('elements'): break
    except Exception as e: print('다시 시도', url, e); time.sleep(5)
if not j or not j.get('elements'): raise SystemExit('도로 자료를 받지 못했어요')
roads = []
for e in j['elements']:
    t = e.get('tags', {}); hw = t.get('highway'); g = e.get('geometry')
    if not g or hw in (None, 'proposed', 'construction', 'steps', 'elevator', 'platform'): continue
    pts = [[round(c, 2) for c in P(p['lat'], p['lon'])] for p in g]
    roads.append({'t': hw, 'l': t.get('lanes'), 'o': t.get('oneway') == 'yes', 'b': t.get('bridge') == 'yes', 'n': t.get('name'), 'p': pts})
out = os.path.join(HERE, 'ground'); os.makedirs(out, exist_ok=True)
json.dump(roads, open(os.path.join(out, 'roads.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
print('도로', len(roads), '개')
# 확인용 지도 (1px = 1.2m, 가운데가 원점)
S = 1.2; X0, Y1 = -1500, 1500; W = H = int(3000 / S)
im = Image.new('RGB', (W, H), (235, 238, 242)); d = ImageDraw.Draw(im)
px = lambda x, y: ((x - X0) / S, (Y1 - y) / S)
sc = json.load(gzip.open(os.path.join(HERE, 'scene-punta.json.gz'), 'rt', encoding='utf-8'))
for rid, bl in sc['regions'].items():
    for b in bl:
        r = [px(*P(a, o)) for a, o in b['r'][0]]
        if len(r) < 3: continue
        h = b['h']; c = (120, 120, 120) if h < 30 else ((70, 110, 200) if h < 100 else (200, 60, 60))
        d.polygon(r, fill=c)
WID = {'motorway': 7, 'trunk': 7, 'primary': 6, 'secondary': 5, 'tertiary': 4, 'residential': 3, 'unclassified': 3, 'service': 2}
for rd in roads:
    d.line([px(*p) for p in rd['p']], fill=(30, 30, 30) if rd['t'] in WID else (150, 150, 150), width=WID.get(rd['t'], 1))
try: f = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 18)
except Exception: f = ImageFont.load_default()
for v in range(-1400, 1500, 200):
    d.line([px(v, -1500), px(v, 1500)], fill=(0, 150, 0), width=1); d.line([px(-1500, v), px(1500, v)], fill=(0, 150, 0), width=1)
    d.text(px(v + 4, 1490), str(v), fill=(0, 110, 0), font=f); d.text(px(-1490, v + 30), str(v), fill=(0, 110, 0), font=f)
for rd in roads:
    if rd['n'] and rd['t'] in ('primary', 'secondary', 'tertiary', 'trunk') and len(rd['p']) > 2:
        m = rd['p'][len(rd['p']) // 2]; d.text(px(*m), rd['n'][:28], fill=(160, 0, 160), font=f)
im.save(os.path.join(out, 'roads_map.png')); print('지도 저장')
