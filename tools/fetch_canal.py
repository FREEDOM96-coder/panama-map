"""운하(물길·갑문·문짝·선로) + 주변 지형 높이 자료 받기 → <지역>-canal.json, <지역>-dem.json
자료: 운하 = © OpenStreetMap 기여자 (ODbL)
      지형 = AWS Terrain Tiles(Mapzen) — 파나마 지역 원자료 SRTM·GMTED2010(미국 지질조사국, 퍼블릭 도메인)
깃허브 자동 작업이 실행."""
import base64, io, json, math, os, struct, sys, time, urllib.parse, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from fetch_osm import MIRRORS

# 지역별: 운하 자료 범위(남,서,북,동), 지형 범위(남,서,북,동)
ZONES = {
    'clayton': {'canal': (8.968, -79.628, 9.032, -79.572), 'dem': (8.925, -79.680, 9.075, -79.495)},
}
# 나머지 도시 지역: 지역 범위 ± 0.045도 지형만 (운하 자료 없음)
_R = json.load(open(os.path.join(HERE, 'regions.json')))
for _id, _r in _R.items():
    if _id in ZONES or _id == 'tocumen': continue
    _s, _w, _n, _e = _r['bbox']; ZONES[_id] = {'dem': (_s - 0.045, _w - 0.045, _n + 0.045, _e + 0.045)}
R = lambda v: round(v, 6)


def q(bb):
    s = f'{bb[0]},{bb[1]},{bb[2]},{bb[3]}'
    return ('[out:json][timeout:180];('
            f'way["natural"="water"]({s});relation["natural"="water"]({s});'
            f'way["waterway"~"^(canal|riverbank|dock|lock_gate|weir|dam|river)$"]({s});relation["waterway"="riverbank"]({s});'
            f'way["landuse"~"^(basin|reservoir)$"]({s});relation["landuse"~"^(basin|reservoir)$"]({s});'
            f'node["waterway"="lock_gate"]({s});way["lock"="yes"]({s});'
            f'way["railway"]({s});way["man_made"~"^(pier|quay|breakwater|groyne|bridge|embankment)$"]({s});'
            f'way["barrier"="retaining_wall"]({s});node["man_made"~"^(tower|lighthouse|crane)$"]({s});'
            ');out tags geom;')


def fetch(bb):
    data = urllib.parse.urlencode({'data': q(bb)}).encode(); last = None
    for url in MIRRORS:
        for k in range(2):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, data=data, headers={'User-Agent': 'panama-map-dapsa/1.0'}), timeout=200) as r:
                    j = json.load(r)
                if j.get('elements'): return j
                last = '빈 응답'
            except Exception as e: last = repr(e)
            time.sleep(8)
    raise RuntimeError('모든 서버 실패: ' + str(last))


KEEP = ('name', 'natural', 'water', 'waterway', 'lock', 'landuse', 'railway', 'usage', 'service', 'gauge', 'man_made',
        'bridge', 'layer', 'barrier', 'ele', 'tunnel', 'electrified', 'level', 'lock_name', 'lock_ref')


def tags(t): return {k: t[k] for k in KEEP if k in t}


def join_rings(segs):
    """관계(relation)의 바깥/안쪽 선 조각을 이어 닫힌 고리로"""
    segs = [s[:] for s in segs if len(s) >= 2]; rings = []
    while segs:
        cur = segs.pop(0)
        changed = True
        while cur[0] != cur[-1] and changed:
            changed = False
            for i, s in enumerate(segs):
                if s[0] == cur[-1]: cur += s[1:]
                elif s[-1] == cur[-1]: cur += s[::-1][1:]
                elif s[-1] == cur[0]: cur = s + cur[1:]
                elif s[0] == cur[0]: cur = s[::-1] + cur[1:]
                else: continue
                segs.pop(i); changed = True; break
        if len(cur) >= 4 and cur[0] == cur[-1]: rings.append(cur[:-1])
    return rings


def canal(rid, bb):
    j = fetch(bb)
    areas, lines, nodes = [], [], []
    for el in j['elements']:
        t = el.get('tags', {})
        if el['type'] == 'node':
            nodes.append([tags(t), R(el['lat']), R(el['lon'])]); continue
        if el['type'] == 'way':
            g = el.get('geometry')
            if not g: continue
            pts = [[R(p['lat']), R(p['lon'])] for p in g]
            closed = len(pts) >= 4 and pts[0] == pts[-1]
            areaish = t.get('natural') == 'water' or t.get('landuse') in ('basin', 'reservoir') or t.get('waterway') in ('riverbank', 'dock')
            if closed and areaish: areas.append([tags(t), pts[:-1], []])
            else: lines.append([tags(t), pts])
        elif el['type'] == 'relation':
            outer, inner = [], []
            for m in el.get('members', []):
                if m.get('type') != 'way' or not m.get('geometry'): continue
                pts = [[R(p['lat']), R(p['lon'])] for p in m['geometry']]
                (inner if m.get('role') == 'inner' else outer).append(pts)
            for o in join_rings(outer):
                areas.append([tags(t), o, join_rings(inner)])
    out = os.path.join(ROOT, f'{rid}-canal.json')
    json.dump({'v': 1, 'src': 'OpenStreetMap 기여자 (ODbL)', 'made': time.strftime('%Y-%m-%d'), 'bbox': bb,
               'areas': areas, 'lines': lines, 'nodes': nodes}, open(out, 'w'), ensure_ascii=False, separators=(',', ':'))
    print(rid, '물 면', len(areas), '선', len(lines), '점', len(nodes))


# ---- 지형: Terrarium PNG (높이 = R*256 + G + B/256 - 32768) ----
def png_rgb(b):
    import zlib
    assert b[:8] == b'\x89PNG\r\n\x1a\n'; i = 8; idat = b''; w = h = 0; ct = 0
    while i < len(b):
        n = struct.unpack('>I', b[i:i + 4])[0]; typ = b[i + 4:i + 8]; d = b[i + 8:i + 8 + n]; i += 12 + n
        if typ == b'IHDR': w, h, bd, ct = struct.unpack('>IIBB', d[:10])
        elif typ == b'IDAT': idat += d
    raw = zlib.decompress(idat); bpp = 4 if ct == 6 else 3; st = w * bpp; out = bytearray(h * st); prev = bytearray(st); p = 0
    for y in range(h):
        f = raw[p]; line = bytearray(raw[p + 1:p + 1 + st]); p += 1 + st
        for x in range(st):
            a = line[x - bpp] if x >= bpp else 0; c = prev[x - bpp] if x >= bpp else 0; up = prev[x]
            if f == 1: line[x] = (line[x] + a) & 255
            elif f == 2: line[x] = (line[x] + up) & 255
            elif f == 3: line[x] = (line[x] + ((a + up) >> 1)) & 255
            elif f == 4:
                pp = a + up - c; pa, pb, pc = abs(pp - a), abs(pp - up), abs(pp - c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else (up if pb <= pc else c))) & 255
        out[y * st:(y + 1) * st] = line; prev = line
    return w, h, bpp, out


def dem(rid, bb, z=13, step=45.0):
    s, w, n, e = bb; N = 2 ** z
    tx = lambda lon: (lon + 180) / 360 * N
    ty = lambda lat: (1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * N
    tiles = {}
    for x in range(int(tx(w)), int(tx(e)) + 1):
        for y in range(int(ty(n)), int(ty(s)) + 1):
            url = f'https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png'
            for k in range(3):
                try:
                    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'panama-map-dapsa/1.0'}), timeout=60) as r:
                        tiles[(x, y)] = png_rgb(r.read()); break
                except Exception as ex:
                    print('재시도', url, ex); time.sleep(3)
    def H(lat, lon):
        fx, fy = tx(lon), ty(lat); x, y = int(fx), int(fy); T = tiles.get((x, y))
        if not T: return 0.0
        tw, th, bpp, px = T; u = min(tw - 1, int((fx - x) * tw)); v = min(th - 1, int((fy - y) * th)); o = (v * tw + u) * bpp
        return px[o] * 256 + px[o + 1] + px[o + 2] / 256 - 32768
    lat0 = (s + n) / 2; my = 111320.0; mx = 111320.0 * math.cos(math.radians(lat0))
    nx = int((e - w) * mx / step) + 1; ny = int((n - s) * my / step) + 1
    vals = []
    for j in range(ny):
        lat = n - j * step / my
        for i in range(nx):
            lon = w + i * step / mx
            vals.append(max(-32000, min(32000, int(round(H(lat, lon) * 10)))))
    b64 = base64.b64encode(struct.pack('<%dh' % len(vals), *vals)).decode()
    out = os.path.join(ROOT, f'{rid}-dem.json')
    json.dump({'v': 1, 'src': '지형 높이: AWS Terrain Tiles(Mapzen) — SRTM·GMTED2010, 미국 지질조사국(USGS) 제공, 퍼블릭 도메인',
               'made': time.strftime('%Y-%m-%d'), 'bbox': bb, 'nx': nx, 'ny': ny, 'step': step, 'unit': 'dm', 'order': 'north-to-south rows, west-to-east',
               'h': b64}, open(out, 'w'), separators=(',', ':'))
    print(rid, '지형', nx, 'x', ny, '타일', len(tiles), '최고', max(vals) / 10, '최저', min(vals) / 10)


def main():
    only = sys.argv[1:]
    for rid, zz in ZONES.items():
        if only and rid not in only: continue
        if os.path.exists(os.path.join(ROOT, f'{rid}-dem.json')) and rid == 'clayton' and not only: continue
        dem(rid, zz['dem'])
        if 'canal' in zz: canal(rid, zz['canal'])


if __name__ == '__main__': main()
