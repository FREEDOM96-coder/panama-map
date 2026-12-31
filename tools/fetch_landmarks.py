"""명소 자료(다리) 받기 → landmarks.json · © OpenStreetMap 기여자 (ODbL) · 깃허브 자동 작업이 실행"""
import json, os, sys, time, urllib.parse, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, HERE)
from fetch_osm import MIRRORS
Q = ('[out:json][timeout:120];(way["bridge"]["highway"]["name"~"Am[eé]ricas|Centenario",i](8.90,-79.68,9.07,-79.54);'
     'way["man_made"="bridge"]["name"~"Am[eé]ricas|Centenario",i](8.90,-79.68,9.07,-79.54););out tags geom;')
def main():
    data = urllib.parse.urlencode({'data': Q}).encode(); j = None
    for url in MIRRORS:
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=data, headers={'User-Agent': 'panama-map-dapsa/1.0'}), timeout=150) as r: j = json.load(r)
            if j.get('elements'): break
        except Exception as e: print('재시도', url, e); time.sleep(6)
    out = []
    for el in (j or {}).get('elements', []):
        t = el.get('tags', {}); g = el.get('geometry')
        if not g: continue
        out.append({'name': t.get('name', ''), 'hw': t.get('highway', ''), 'mm': t.get('man_made', ''), 'layer': t.get('layer', ''), 'lanes': t.get('lanes', ''),
                    'pts': [[round(p['lat'], 6), round(p['lon'], 6)] for p in g]})
    json.dump({'v': 1, 'src': 'OpenStreetMap 기여자 (ODbL)', 'made': time.strftime('%Y-%m-%d'), 'bridges': out}, open(os.path.join(ROOT, 'landmarks-raw.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
    print('다리 조각', len(out), sorted(set(o['name'] for o in out)))
if __name__ == '__main__': main()
