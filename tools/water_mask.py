"""지형 격자 칸마다 '물인지' 표시 → <지역>-water.json
지도 그림(© OpenStreetMap 기여자, ODbL)의 물 색(#AAD3DF)으로 판정. 깃허브 자동 작업이 실행 (지도 그림 약 60장, 1회)."""
import base64, io, json, math, os, sys, time, urllib.request
from PIL import Image
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def main(rid='clayton', z=14):
    D = json.load(open(os.path.join(ROOT, f'{rid}-dem.json'))); s, w, n, e = D['bbox']; nx, ny, st = D['nx'], D['ny'], D['step']
    N = 2 ** z; tx = lambda lon: (lon + 180) / 360 * N
    ty = lambda lat: (1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * N
    T = {}
    for x in range(int(tx(w)), int(tx(e)) + 1):
        for y in range(int(ty(n)), int(ty(s)) + 1):
            for k in range(3):
                try:
                    rq = urllib.request.Request(f'https://tile.openstreetmap.org/{z}/{x}/{y}.png', headers={'User-Agent': 'panama-map-dapsa/1.0 (github.com/FREEDOM96-coder/panama-map)'})
                    with urllib.request.urlopen(rq, timeout=60) as r: T[(x, y)] = Image.open(io.BytesIO(r.read())).convert('RGB').load(); break
                except Exception as ex: print('재시도', x, y, ex); time.sleep(3)
            time.sleep(0.3)
    my = 111320.0; mx = 111320.0 * math.cos(math.radians((s + n) / 2)); out = bytearray(nx * ny)
    def water(lat, lon):
        fx, fy = tx(lon), ty(lat); P = T.get((int(fx), int(fy)))
        if P is None: return 0
        r, g, b = P[min(255, int((fx % 1) * 256)), min(255, int((fy % 1) * 256))]
        return 1 if abs(r - 170) < 14 and abs(g - 211) < 14 and abs(b - 223) < 14 else 0
    for j in range(ny):
        for i in range(nx):
            lat = n - j * st / my; lon = w + i * st / mx; c = 0
            for a in (-0.3, 0, 0.3):
                for b in (-0.3, 0, 0.3): c += water(lat + a * st / my, lon + b * st / mx)
            out[j * nx + i] = c  # 0~9 (물 비율)
    json.dump({'v': 1, 'src': '물 위치: OpenStreetMap 기여자 (ODbL) 지도 그림의 물 색', 'made': time.strftime('%Y-%m-%d'), 'nx': nx, 'ny': ny,
               'w': base64.b64encode(bytes(out)).decode()}, open(os.path.join(ROOT, f'{rid}-water.json'), 'w'), separators=(',', ':'))
    print(rid, '지도 그림', len(T), '물 칸', sum(1 for v in out if v >= 5), '/', nx * ny)
if __name__ == '__main__':
    ids = sys.argv[1:] or [f[:-9] for f in sorted(os.listdir(ROOT)) if f.endswith('-dem.json')]
    for rid in ids:
        if os.path.exists(os.path.join(ROOT, f'{rid}-water.json')) and not sys.argv[1:]: continue
        main(rid)
