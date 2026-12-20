"""오픈스트리트맵(Overpass)에서 지역별 건물 외곽선을 받아 답사 페이지용 자료 파일로 저장한다.
깃허브 Actions가 실행한다. 자료: © OpenStreetMap contributors (ODbL)."""
import json, sys, time, urllib.parse, urllib.request, pathlib

MIRRORS = ["https://overpass-api.de/api/interpreter",
           "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
           "https://overpass.kumi.systems/api/interpreter"]
ROOT = pathlib.Path(__file__).resolve().parent.parent


def fetch(bbox):
    bb = ",".join(str(v) for v in bbox)
    q = f'[out:json][timeout:90];(way["building"]({bb});relation["building"]({bb}););out tags geom;'
    data = urllib.parse.urlencode({"data": q}).encode()
    last = None
    for url in MIRRORS:
        for attempt in range(2):
            try:
                req = urllib.request.Request(url, data=data, headers={"User-Agent": "panama-map-dapsa/1.0"})
                with urllib.request.urlopen(req, timeout=120) as r:
                    j = json.load(r)
                if j.get("elements"):
                    return j
                last = "빈 응답"
            except Exception as e:  # noqa: BLE001
                last = repr(e)
            time.sleep(5)
    raise RuntimeError(f"모든 서버 실패: {last}")


def num(v):
    try:
        return float(str(v).replace(",", ".").replace("m", "").strip())
    except (TypeError, ValueError):
        return None


def compact(j, bbox):
    out = []
    for el in j.get("elements", []):
        t = el.get("tags", {})
        if el.get("type") == "way" and el.get("geometry"):
            rings = [el["geometry"]]
        elif el.get("type") == "relation" and el.get("members"):
            rings = [m["geometry"] for m in el["members"] if m.get("role") == "outer" and m.get("geometry")]
        else:
            continue
        rings = [[[round(p["lat"], 6), round(p["lon"], 6)] for p in g if p] for g in rings]
        rings = [g for g in rings if len(g) >= 3]
        if not rings:
            continue
        out.append([el["id"], t.get("name", ""), num(t.get("building:levels")), num(t.get("height")), t.get("building", "yes"), rings])
    s, w, n, e = bbox
    return {"v": 1, "src": "© OpenStreetMap contributors (ODbL)",
            "made": j.get("osm3s", {}).get("timestamp_osm_base", ""),
            "bbox": {"s": s, "w": w, "n": n, "e": e}, "b": out}


def main():
    regions = json.loads((ROOT / "tools" / "regions.json").read_text())
    only = set(sys.argv[1:])
    for rid, cfg in regions.items():
        if only and rid not in only:
            continue
        target = ROOT / cfg["file"]
        print(f"[{rid}] 받는 중…", flush=True)
        d = compact(fetch(cfg["bbox"]), cfg["bbox"])
        target.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")))
        print(f"[{rid}] 건물 {len(d['b'])}동 → {cfg['file']}", flush=True)
        time.sleep(10)


if __name__ == "__main__":
    main()
