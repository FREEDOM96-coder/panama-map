"""구글 공개 건물 자료(Open Buildings v3)에서 지역별 건물 외곽선을 받아 답사용 파일로 저장.
라이선스: Google Open Buildings는 CC BY 4.0과 ODbL 1.0 중 선택 가능 — 오픈스트리트맵 높이·이름과 합치므로 ODbL 1.0으로 사용.
출력: google-<지역파일>.json (형식은 오픈스트리트맵 파일과 같음: v1, b=[[id,name,levels,height,btype,rings]])"""
import csv, gzip, io, json, math, os, re, sys, time, urllib.request
import s2sphere

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
BASE = 'https://storage.googleapis.com/open-buildings-data/v3/polygons_s2_level_4_gzip/'
MIN_CONF = 0.70
csv.field_size_limit(10**8)

def tokens(bbox):
    s, w, n, e = bbox; out = set()
    for la in (s, (s+n)/2, n):
        for lo in (w, (w+e)/2, e):
            out.add(s2sphere.CellId.from_lat_lng(s2sphere.LatLng.from_degrees(la, lo)).parent(4).to_token())
    return out

def parse_wkt(g):
    """POLYGON((lon lat, ...),(...)) → [[[lat,lon],...],...]  (첫 고리만 바깥선)"""
    rings = []
    for part in re.findall(r'\(([^()]+)\)', g):
        pts = []
        for pair in part.split(','):
            lo, la = pair.split()[:2]; pts.append([round(float(la), 7), round(float(lo), 7)])
        if len(pts) >= 4: rings.append(pts[:-1] if pts[0] == pts[-1] else pts)
    return rings[:1]

def inpoly(y, x, ring):
    c = False; j = len(ring) - 1
    for i in range(len(ring)):
        yi, xi = ring[i]; yj, xj = ring[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi: c = not c
        j = i
    return c

class OSMIndex:
    """오픈스트리트맵 건물(높이·층수·이름)을 격자로 찾기"""
    def __init__(self, b):
        self.g = {}; self.b = b
        for i, x in enumerate(b):
            r = x[5][0]; las = [p[0] for p in r]; los = [p[1] for p in r]
            for gy in range(int(min(las)*2000), int(max(las)*2000)+1):
                for gx in range(int(min(los)*2000), int(max(los)*2000)+1):
                    self.g.setdefault((gy, gx), []).append(i)
    def find(self, la, lo):
        for i in self.g.get((int(la*2000), int(lo*2000)), []):
            if inpoly(la, lo, self.b[i][5][0]): return self.b[i]
        return None

def stream_rows(token):
    url = BASE + token + '_buildings.csv.gz'
    for k in range(3):
        try:
            resp = urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'panama-map-dapsa/1.0'}), timeout=120)
            yield from csv.DictReader(io.TextIOWrapper(gzip.GzipFile(fileobj=resp), encoding='utf-8'))
            return
        except urllib.error.HTTPError as e:
            if e.code == 404: print('  자료 없음:', token); return
            print('  다시 시도', token, e); time.sleep(10)
        except Exception as e:
            print('  다시 시도', token, e); time.sleep(10)
    raise SystemExit('구글 자료를 받지 못했어요: ' + token)

def main():
    regions = json.load(open(os.path.join(HERE, 'regions.json')))
    need = {}
    for rid, r in regions.items():
        for t in tokens(r['bbox']): need.setdefault(t, []).append(rid)
    out = {rid: [] for rid in regions}
    for t, rids in need.items():
        print('셀', t, '→', rids); n = 0
        for row in stream_rows(t):
            n += 1
            la = float(row['latitude']); lo = float(row['longitude'])
            for rid in rids:
                s, w, nn, e = regions[rid]['bbox']
                if s <= la <= nn and w <= lo <= e and float(row['confidence']) >= MIN_CONF:
                    out[rid].append((la, lo, row['geometry'], float(row['confidence'])))
        print('  읽은 건물', n)
    made = time.strftime('%Y-%m-%d')
    for rid, rows in out.items():
        f = regions[rid]['file']; osm = json.load(open(os.path.join(ROOT, f)))['b']; idx = OSMIndex(osm)
        b = []; used = set(); hit = 0
        for k, (la, lo, g, c) in enumerate(rows):
            rings = parse_wkt(g)
            if not rings: continue
            o = idx.find(la, lo); name = lev = h = None; bt = 'yes'
            if o is not None:
                hit += 1; bt = o[4] or 'yes'; lev, h = o[2], o[3]
                if o[0] not in used: name = o[1]; used.add(o[0])   # 이름표는 한 번만
            b.append([-(k+1), name, lev, h, bt, rings] + ([o[0]] if o is not None else []))
        doc = {'v': 1, 'src': 'Google Open Buildings v3 (ODbL 1.0) + 높이·이름: OpenStreetMap 기여자 (ODbL)', 'made': made,
               'bbox': regions[rid]['bbox'], 'lic': 'ODbL-1.0', 'b': b}
        json.dump(doc, open(os.path.join(ROOT, 'google-' + f), 'w'), ensure_ascii=False, separators=(',', ':'))
        print(rid, '구글 건물', len(b), '오픈스트리트맵과 겹침', hit)

if __name__ == '__main__':
    main()
