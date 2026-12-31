"""지역별 도로·녹지·나무 자료 받기 → <지역>-extras.json (답사 화면용, 형식 v1)
자료: © OpenStreetMap 기여자 (ODbL). 깃허브 자동 작업이 실행."""
import json, os, sys, time, urllib.parse, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from fetch_osm import MIRRORS
GREEN_LEISURE = {'park', 'garden', 'pitch', 'golf_course', 'playground', 'recreation_ground'}
GREEN_LANDUSE = {'grass', 'recreation_ground', 'village_green', 'forest', 'meadow', 'cemetery'}
GREEN_NATURAL = {'wood', 'scrub', 'grassland', 'wetland'}
def q(bb):
    s = f'{bb[0]},{bb[1]},{bb[2]},{bb[3]}'
    return (f'[out:json][timeout:150];(way["highway"]({s});way["leisure"]({s});way["landuse"]({s});way["natural"]({s});'
            f'node["natural"="tree"]({s});way["aeroway"]({s}););out tags geom;')
def fetch(bb):
    data = urllib.parse.urlencode({'data': q(bb)}).encode(); last = None
    for url in MIRRORS:
        for k in range(2):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, data=data, headers={'User-Agent': 'panama-map-dapsa/1.0'}), timeout=180) as r:
                    j = json.load(r)
                if j.get('elements'): return j
                last = '빈 응답'
            except Exception as e: last = repr(e)
            time.sleep(8)
    raise RuntimeError('모든 서버 실패: ' + str(last))
R = lambda v: round(v, 6)
def main():
    regions = json.load(open(os.path.join(HERE, 'regions.json')))
    only = sys.argv[1:]
    for rid, r in regions.items():
        if only and rid not in only: continue
        s, w, n, e = r['bbox']; pad = 0.002
        j = fetch((s - pad, w - pad, n + pad, e + pad))
        roads, green, trees, aero = [], [], [], []
        for el in j['elements']:
            t = el.get('tags', {})
            if el['type'] == 'node':
                trees.append([R(el['lat']), R(el['lon'])]); continue
            g = el.get('geometry')
            if not g: continue
            pts = [[R(p['lat']), R(p['lon'])] for p in g]
            ae = t.get('aeroway')
            if ae in ('runway', 'taxiway', 'apron', 'terminal', 'hangar', 'helipad', 'stopway', 'taxilane', 'parking_position', 'control_tower', 'tower'):
                aero.append([ae, t.get('ref', ''), t.get('width', ''), pts]); continue
            hw = t.get('highway')
            if hw and hw not in ('proposed', 'construction', 'steps', 'elevator', 'platform', 'bus_stop'):
                roads.append([hw, t.get('lanes'), 1 if t.get('oneway') == 'yes' else 0, 1 if t.get('bridge') == 'yes' else 0, int(t.get('layer', '0') or 0) if str(t.get('layer', '0')).lstrip('-').isdigit() else 0, pts])
            elif (t.get('leisure') in GREEN_LEISURE or t.get('landuse') in GREEN_LANDUSE or t.get('natural') in GREEN_NATURAL) and len(pts) >= 4 and pts[0] == pts[-1]:
                kind = 'wood' if (t.get('natural') in ('wood', 'scrub') or t.get('landuse') == 'forest') else ('pitch' if t.get('leisure') == 'pitch' else 'grass')
                green.append([kind, pts[:-1]])
        out = os.path.join(ROOT, r['file'].replace('-buildings.json', '-extras.json'))
        json.dump({'v': 1, 'src': 'OpenStreetMap 기여자 (ODbL)', 'made': time.strftime('%Y-%m-%d'), 'roads': roads, 'green': green, 'trees': trees, 'aero': aero},
                  open(out, 'w'), ensure_ascii=False, separators=(',', ':'))
        print(rid, '도로', len(roads), '녹지', len(green), '나무', len(trees), '공항', len(aero)); time.sleep(5)
if __name__ == '__main__': main()
