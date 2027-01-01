"""도시 지역 지형 다듬기 → <지역>-terrain.json (높이 0 = 바다 수면)
① 물 칸: 바다와 이어진 물은 0.5m, 따로 떨어진 연못·호수는 둘레 높이로 평평하게
② 위성 측량 높이에 섞인 건물·나무 높이를 '최소값 걸러내기(열림 연산)'로 줄이고 부드럽게
③ 물가가 기울어 보이지 않게 정리. 자료: SRTM·GMTED2010(미국 지질조사국, 퍼블릭 도메인), 물 위치 © OpenStreetMap 기여자"""
import base64, json, os, struct, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def main(rid):
    D = json.load(open(os.path.join(ROOT, f'{rid}-dem.json'))); Wj = json.load(open(os.path.join(ROOT, f'{rid}-water.json')))
    nx, ny = D['nx'], D['ny']; N = nx * ny; idx = lambda i, j: j * nx + i
    H = [v / 10 for v in struct.unpack('<%dh' % N, base64.b64decode(D['h']))]; WF = base64.b64decode(Wj['w']); WAT = [v >= 5 for v in WF]
    for _ in range(3):
        W2 = WAT[:]
        for j in range(1, ny - 1):
            for i in range(1, nx - 1):
                k = idx(i, j)
                if WAT[k]: continue
                c = sum(WAT[idx(i + a, j + b)] for a in (-1, 0, 1) for b in (-1, 0, 1) if a or b)
                if c >= 5 or (c >= 3 and WF[k] >= 2): W2[k] = True
        WAT = W2
    LV = [None] * N; seen = [False] * N
    for k0 in range(N):
        if not WAT[k0] or seen[k0]: continue
        comp = []; st = [k0]; seen[k0] = True; edge = False
        while st:
            k = st.pop(); comp.append(k); i, j = k % nx, k // nx
            if i == 0 or j == 0 or i == nx - 1 or j == ny - 1: edge = True
            for a in (-1, 0, 1):
                for b in (-1, 0, 1):
                    p, q = i + a, j + b
                    if 0 <= p < nx and 0 <= q < ny and WAT[idx(p, q)] and not seen[idx(p, q)]: seen[idx(p, q)] = True; st.append(idx(p, q))
        if edge or len(comp) > N * 0.05: lv = 0.5
        else: vals = sorted(H[k] for k in comp); lv = max(0.5, vals[len(vals) // 10] - 1.5)
        for k in comp: LV[k] = lv
    Z = H[:]
    def filt(Z, r, f):
        O = Z[:]
        for j in range(ny):
            for i in range(nx):
                k = idx(i, j)
                if WAT[k]: continue
                vals = [Z[idx(p, q)] for q in range(max(0, j - r), min(ny, j + r + 1)) for p in range(max(0, i - r), min(nx, i + r + 1)) if not WAT[idx(p, q)]]
                if vals: O[k] = f(vals)
        return O
    Z = filt(filt(Z, 1, min), 1, max)  # 열림(반경 45m): 한두 칸짜리 솟음만 제거 — 2000년 측량이라 고층 타워 영향은 작음
    for k in range(N):
        if WAT[k]: Z[k] = LV[k]
    for _ in range(3):
        Z2 = Z[:]
        for j in range(1, ny - 1):
            for i in range(1, nx - 1):
                k = idx(i, j)
                if WAT[k]: continue
                Z2[k] = sum(Z[idx(i + a, j + b)] for a in (-1, 0, 1) for b in (-1, 0, 1)) / 9
        Z = Z2
    for j in range(1, ny - 1):
        for i in range(1, nx - 1):
            k = idx(i, j)
            if WAT[k]: continue
            near = [LV[idx(i + a, j + b)] for a in (-1, 0, 1) for b in (-1, 0, 1) if WAT[idx(i + a, j + b)]]
            if near: Z[k] = max(max(near) + 0.6, min(Z[k], max(near) + 3.0))
            Z[k] = max(Z[k], 0.8)
    vals = [max(-32000, min(32000, int(round(z * 10)))) for z in Z]
    json.dump({'v': 1, 'made': time.strftime('%Y-%m-%d'), 'src': '지형 높이: AWS Terrain Tiles(Mapzen) — SRTM·GMTED2010, 미국 지질조사국(USGS) 제공, 퍼블릭 도메인 · 물 위치: OpenStreetMap 기여자 (ODbL)',
               'bbox': D['bbox'], 'nx': nx, 'ny': ny, 'step': D['step'], 'datum': 0.0, 'h': base64.b64encode(struct.pack('<%dh' % N, *vals)).decode()},
              open(os.path.join(ROOT, f'{rid}-terrain.json'), 'w'), separators=(',', ':'))
    print(rid, '물 칸', sum(WAT), '땅 높이 범위', round(min(z for z, w in zip(Z, WAT) if not w), 1), round(max(Z), 1))
if __name__ == '__main__':
    for rid in sys.argv[1:]: main(rid)
