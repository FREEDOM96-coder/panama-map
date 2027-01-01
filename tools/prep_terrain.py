"""지형 다듬기 → <지역>-terrain.json (답사 화면용)
입력: <지역>-dem.json(원래 높이), <지역>-water.json(물 칸), <지역>-canal.json(갑문·문짝·선로)
하는 일: ① 물 칸을 실제 수면 높이로 평평하게(가툰 26m · 미라플로레스 호수 16.5m · 바다 0.5m)
        ② 코콜리 갑문 칸은 칸마다 다른 높이 ③ 미라플로레스·페드로미겔 갑문 둘레는 갑문 벽 높이로
        ④ 땅은 나무·건물 높이로 생긴 울퉁불퉁함을 부드럽게 ⑤ 갑문 길·문짝·선로·배 위치 정리
배의 종류·위치·갑문 칸 물 높이는 분위기를 보여 주는 예시(실시간 아님)."""
import base64, heapq, json, math, os, struct, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEA, MIRA, GATUN = 0.5, 16.5, 26.0
DATUM = 19.5  # 화면의 높이 0 = 미라플로레스 갑문 벽 윗면(해발 약 19.5m)


def main(rid='clayton'):
    D = json.load(open(os.path.join(ROOT, f'{rid}-dem.json')))
    Wj = json.load(open(os.path.join(ROOT, f'{rid}-water.json')))
    C = json.load(open(os.path.join(ROOT, f'{rid}-canal.json')))
    s, w, n, e = D['bbox']; nx, ny, st = D['nx'], D['ny'], D['step']
    H = [v / 10 for v in struct.unpack('<%dh' % (nx * ny), base64.b64decode(D['h']))]
    WF = base64.b64decode(Wj['w']); WAT = [v >= 5 for v in WF]
    # 물 위에 그려진 경계선·뱃길 점선 때문에 생긴 틈 메우기
    for _ in range(3):
        W2 = WAT[:]
        for j in range(1, ny - 1):
            for i in range(1, nx - 1):
                k = j * nx + i
                if WAT[k]: continue
                c = sum(WAT[(j + b_) * nx + i + a_] for a_ in (-1, 0, 1) for b_ in (-1, 0, 1) if a_ or b_)
                if c >= 5 or (c >= 3 and WF[k] >= 2): W2[k] = True
        WAT = W2
    my = 111320.0; mx = 111320.0 * math.cos(math.radians((s + n) / 2))
    ij = lambda lat, lon: ((lon - w) * mx / st, (n - lat) * my / st)
    ll = lambda i, j: (n - j * st / my, w + i * st / mx)
    M = lambda a, b: math.hypot((a[0] - b[0]) * 111320.0, (a[1] - b[1]) * mx)  # 두 점 거리(m)
    idx = lambda i, j: j * nx + i

    # ---- 갑문 길(lock=yes) 잇기 ----
    segs = [p for t, p in C['lines'] if t.get('lock') == 'yes' and t.get('waterway') == 'canal']
    chains = []
    pool = [[tuple(q) for q in p] for p in segs]
    while pool:
        ch = [pool.pop(0)]; grow = True
        while grow:
            grow = False
            for k, p in enumerate(pool):
                if p[0] == ch[-1][-1]: ch.append(p)
                elif p[-1] == ch[0][0]: ch.insert(0, p)
                elif p[-1] == ch[-1][-1]: ch.append(p[::-1])
                elif p[0] == ch[0][0]: ch.insert(0, p[::-1])
                else: continue
                pool.pop(k); grow = True; break
        if ch[0][0][0] < ch[-1][-1][0]: ch = [p[::-1] for p in ch[::-1]]  # 북→남
        chains.append(ch)
    locks = {}
    for ch in chains:
        lat = sum(p[0][0] for p in ch) / len(ch); key = 'PM' if lat > 9.01 else 'MF'
        locks.setdefault(key, []).append(ch)
    LOCKS = []
    for key, chs in locks.items():
        chs.sort(key=lambda c: -sum(q[1] for p in c for q in p) / sum(len(p) for p in c))  # 동쪽 길이 0번
        top = 29.0 if key == 'PM' else DATUM; up, dn = (GATUN, MIRA) if key == 'PM' else (MIRA, SEA)
        lanes = []
        for li, ch in enumerate(chs):
            if key == 'PM': lv = [GATUN] if li == 0 else [MIRA]
            else: lv = [MIRA, 8.3] if li == 0 else [8.3, SEA]
            pts = [list(ch[0][0])]; cuts = []; L = 0.0; k = 0; segl = []
            for p in ch:
                l = sum(M(p[i], p[i + 1]) for i in range(len(p) - 1)); segl.append((L, L + l)); L += l
                pts += [list(q) for q in p[1:]]
            out = []; ci = 0
            for (a, b) in segl:
                if b - a > 150: out.append([round(a, 1), round(b, 1), lv[min(ci, len(lv) - 1)]]); ci += 1
                else: out.append([round(a, 1), round(b, 1), None])
            for q, sg in enumerate(out):  # 짧은 칸(문짝 사이) = 다음 칸 높이, 끝이면 아래쪽 물
                if sg[2] is None:
                    nxt = next((o[2] for o in out[q + 1:] if o[2] is not None), dn)
                    prv = next((o[2] for o in out[:q][::-1] if o[2] is not None), up)
                    sg[2] = nxt if any(o[2] is not None for o in out[:q]) else prv
            lanes.append({'pts': [[round(a, 6), round(b, 6)] for a, b in pts], 'segs': out, 'len': round(L, 1)})
        LOCKS.append({'id': key, 'name': '페드로 미겔 갑문' if key == 'PM' else '미라플로레스 갑문', 'top': top, 'up': up, 'dn': dn, 'lanes': lanes})

    # 코콜리 신 갑문(2016): 문짝 네 곳을 이어 길 한 줄, 칸 3개(폭 55m)
    cg = [q for t, q in C['lines'] if t.get('waterway') == 'lock_gate' and q[0][0] < 8.988 and -79.595 < q[0][1] < -79.580]
    if cg:
        mids = sorted([[(q[0][0] + q[-1][0]) / 2, (q[0][1] + q[-1][1]) / 2] for q in cg], key=lambda m: -m[0]); grp = []
        for m in mids:
            if grp and M(grp[-1][-1], m) < 60: grp[-1].append(m)
            else: grp.append([m])
        P = [[sum(x[0] for x in g) / len(g), sum(x[1] for x in g) / len(g)] for g in grp]
        segs_ = []; acc = 0.0
        for k in range(len(P) - 1):
            l = M(P[k], P[k + 1]); segs_.append([round(acc, 1), round(acc + l, 1), None]); acc += l
        n_ = len(segs_)
        for k, sg in enumerate(segs_): sg[2] = round(GATUN - (GATUN - SEA) * k / n_, 1)
        LOCKS.append({'id': 'CC', 'name': '코콜리 갑문', 'top': 31.0, 'up': GATUN, 'dn': SEA, 'w': 27.5, 'gt': 8.0,
                      'lanes': [{'pts': [[round(a_, 6), round(b_, 6)] for a_, b_ in P], 'segs': segs_, 'len': round(acc, 1)}]})
    def dseg(p, a, b):
        ax, az = (a[1] - p[1]) * mx, (a[0] - p[0]) * 111320.0; bx, bz = (b[1] - p[1]) * mx, (b[0] - p[0]) * 111320.0
        dx, dz = bx - ax, bz - az; L2 = dx * dx + dz * dz or 1; t = max(0, min(1, -(ax * dx + az * dz) / L2))
        return math.hypot(ax + dx * t, az + dz * t)
    def dline(p, pts): return min(dseg(p, pts[i], pts[i + 1]) for i in range(len(pts) - 1))

    # ---- 물 높이: 알려진 점에서 물길 따라 번지기 ----
    seeds = []
    for t, p in C['lines']:
        if t.get('waterway') != 'canal' or t.get('lock') == 'yes': continue
        for q in p:
            la, lo = q
            if la < 8.9935 and lo > -79.5895 and lo < -79.55: seeds.append((la, lo, SEA))
            elif la > 8.9990 and la < 9.0155 and lo > -79.612: seeds.append((la, lo, MIRA))
            elif la > 9.0180: seeds.append((la, lo, GATUN))
            elif lo < -79.596 and la > 8.9875: seeds.append((la, lo, GATUN))  # 새 접근 수로(코콜리 위쪽)
            elif la < 8.975: seeds.append((la, lo, SEA))
    seeds += [(8.950, -79.566, SEA), (8.970, -79.578, SEA), (9.006, -79.5995, MIRA)]
    LV = [None] * (nx * ny); pq = []
    for la, lo, v in seeds:
        fi, fj = ij(la, lo); best = None
        for dj in range(-3, 4):
            for di in range(-3, 4):
                i, j = int(round(fi)) + di, int(round(fj)) + dj
                if 0 <= i < nx and 0 <= j < ny and WAT[idx(i, j)]:
                    d = di * di + dj * dj
                    if best is None or d < best[0]: best = (d, i, j)
        if best: heapq.heappush(pq, (0.0, best[1], best[2], v))
    while pq:
        d, i, j, v = heapq.heappop(pq); k = idx(i, j)
        if LV[k] is not None: continue
        LV[k] = v
        for di, dj, c in ((1, 0, 1), (-1, 0, 1), (0, 1, 1), (0, -1, 1), (1, 1, 1.41), (1, -1, 1.41), (-1, 1, 1.41), (-1, -1, 1.41)):
            a, b = i + di, j + dj
            if 0 <= a < nx and 0 <= b < ny and WAT[idx(a, b)] and LV[idx(a, b)] is None: heapq.heappush(pq, (d + c, a, b, v))
    # 이어지지 않은 물(연못·작은 강): 둘레 땅 높이로 평평하게
    seen = [False] * (nx * ny)
    for k0 in range(nx * ny):
        if not WAT[k0] or LV[k0] is not None or seen[k0]: continue
        comp = []; stck = [k0]; seen[k0] = True
        while stck:
            k = stck.pop(); comp.append(k); i, j = k % nx, k // nx
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    a, b = i + di, j + dj
                    if 0 <= a < nx and 0 <= b < ny:
                        q = idx(a, b)
                        if WAT[q] and LV[q] is None and not seen[q]: seen[q] = True; stck.append(q)
        vals = sorted(H[k] for k in comp); lvl = max(0.3, vals[len(vals) // 10] - 1.5)
        for k in comp: LV[k] = lvl
    # 코콜리 갑문 칸(신 갑문, 2016 개통): 칸마다 다른 높이
    def inpoly(la, lo, ring):
        c = False; m = len(ring)
        for a in range(m):
            p, q = ring[a], ring[(a + 1) % m]
            if (p[1] > lo) != (q[1] > lo) and la < (q[0] - p[0]) * (lo - p[1]) / (q[1] - p[1] + 1e-12) + p[0]: c = not c
        return c
    def cocoli(la): return GATUN if la > 8.9860 else 17.5 if la > 8.9825 else 9.0 if la > 8.9792 else 1.5 if la > 8.9759 else SEA
    polys = []
    for t, o, hh in C['areas']:
        if t.get('water') == 'lock' and 'Cocol' in t.get('name', ''): polys.append((o, 'lock'))
        elif t.get('water') == 'basin' and -79.594 < sum(p[1] for p in o) / len(o) < -79.582 and sum(p[0] for p in o) / len(o) < 8.988: polys.append((o, 'basin'))
    FIX = [False] * (nx * ny)
    for o, kind in polys:
        la0, la1 = min(p[0] for p in o), max(p[0] for p in o); lo0, lo1 = min(p[1] for p in o), max(p[1] for p in o)
        i0, j1 = ij(la0, lo0); i1, j0 = ij(la1, lo1)
        cla = sum(p[0] for p in o) / len(o)
        for j in range(max(0, int(j0) - 1), min(ny, int(j1) + 2)):
            for i in range(max(0, int(i0) - 1), min(nx, int(i1) + 2)):
                la, lo = ll(i, j)
                if inpoly(la, lo, o):
                    k = idx(i, j); WAT[k] = True; LV[k] = cocoli(la) if kind == 'lock' else (cocoli(cla) - 3.5 if cocoli(cla) > 5 else 4.0)
    # ---- 높이 만들기 ----
    Z = H[:]
    for k in range(nx * ny):
        if WAT[k]: Z[k] = LV[k]; FIX[k] = True
    # 갑문 둘레(길 가운데서 46m 안)는 갑문 벽 윗면 높이
    for Lk in LOCKS:
        for ln in Lk['lanes']:
            P = ln['pts']
            for a in range(len(P) - 1):
                la0, la1 = min(P[a][0], P[a + 1][0]) - 0.0006, max(P[a][0], P[a + 1][0]) + 0.0006
                lo0, lo1 = min(P[a][1], P[a + 1][1]) - 0.0006, max(P[a][1], P[a + 1][1]) + 0.0006
                i0, j1 = ij(la0, lo0); i1, j0 = ij(la1, lo1)
                for j in range(max(0, int(j0)), min(ny, int(j1) + 2)):
                    for i in range(max(0, int(i0)), min(nx, int(i1) + 2)):
                        if dseg(ll(i, j), P[a], P[a + 1]) < Lk.get('w', 16.75) + 29: k = idx(i, j); Z[k] = Lk['top']; FIX[k] = True; WAT[k] = False
    # 땅 부드럽게 (나무·건물 때문에 생긴 울퉁불퉁함 줄이기)
    for _ in range(3):
        Z2 = Z[:]
        for j in range(1, ny - 1):
            for i in range(1, nx - 1):
                k = idx(i, j)
                if FIX[k]: continue
                Z2[k] = sum(Z[idx(i + a, j + b)] for a in (-1, 0, 1) for b in (-1, 0, 1)) / 9
        Z = Z2
    # 물가 땅: 물보다 너무 높으면 물가가 기울어 보이므로 낮춤
    for j in range(1, ny - 1):
        for i in range(1, nx - 1):
            k = idx(i, j)
            if WAT[k] or FIX[k]: continue
            near = [LV[idx(i + a, j + b)] for a in (-1, 0, 1) for b in (-1, 0, 1) if WAT[idx(i + a, j + b)]]
            if near: Z[k] = max(max(near) + 0.6, min(Z[k], max(near) + 3.0))

    # ---- 문짝·선로·등대 ----
    allp = [(Lk, ln) for Lk in LOCKS for ln in Lk['lanes']]
    def lane_at(p):
        best = None
        for Lk, ln in allp:
            d = dline(p, ln['pts'])
            if best is None or d < best[0]: best = (d, Lk, ln)
        return best
    gates = []
    for t, p in C['lines']:
        if t.get('waterway') != 'lock_gate': continue
        mid = p[len(p) // 2]; b = lane_at(mid)
        if not b or b[0] > 30: continue
        gates.append({'lock': b[1]['id'], 'pts': p})
    rails = []
    for t, p in C['lines']:
        if not t.get('railway'): continue
        m = 'main' if t.get('usage') == 'main' else 'mule'
        if m == 'mule':
            b = lane_at(p[len(p) // 2])
            if not b or b[0] > 70: continue
        rails.append({'k': m, 'pts': p})
    lights = [[q[1], q[2]] for q in C['nodes'] if q[0].get('man_made') == 'lighthouse']

    # ---- 배 (예시) ----
    def at_s(P, sv):
        acc = 0.0
        for a in range(len(P) - 1):
            l = M(P[a], P[a + 1])
            if acc + l >= sv or a == len(P) - 2:
                t = (sv - acc) / (l or 1); t = max(0, min(1, t))
                return [P[a][0] + (P[a + 1][0] - P[a][0]) * t, P[a][1] + (P[a + 1][1] - P[a][1]) * t], [P[a + 1][0] - P[a][0], P[a + 1][1] - P[a][1]]
            acc += l
    ships = []
    def add_lock_ship(lid, lane, seg, typ, Ls, Bs, south, seed):
        Lk = next(x for x in LOCKS if x['id'] == lid); ln = Lk['lanes'][lane]
        cand = [sg for sg in ln['segs'] if sg[1] - sg[0] > 150]; sg = cand[seg]
        p, d = at_s(ln['pts'], (sg[0] + sg[1]) / 2)
        if not south: d = [-d[0], -d[1]]
        ships.append({'t': typ, 'p': [round(p[0], 6), round(p[1], 6)], 'd': [d[0], d[1] * mx / 111320.0], 'L': Ls, 'B': Bs, 'lv': sg[2], 'seed': seed})
    if 'MF' in [x['id'] for x in LOCKS]:
        add_lock_ship('MF', 0, 0, 'container', 286, 32.2, False, 11)
        add_lock_ship('MF', 1, 0, 'bulk', 225, 32.2, True, 23)
        add_lock_ship('MF', 1, 1, 'carcarrier', 199, 32.2, True, 37)
    if 'PM' in [x['id'] for x in LOCKS]: add_lock_ship('PM', 0, 0, 'tanker', 228, 32.2, True, 41)
    if 'CC' in [x['id'] for x in LOCKS]: add_lock_ship('CC', 0, 1, 'container', 360, 49, True, 83)
    def chan_ship(pts, frac, typ, Ls, Bs, south, seed):
        tot = sum(M(pts[a], pts[a + 1]) for a in range(len(pts) - 1)); p, d = at_s(pts, tot * frac)
        if not south: d = [-d[0], -d[1]]
        fi, fj = ij(p[0], p[1]); k = idx(int(round(fi)), int(round(fj)))
        if not WAT[k] or LV[k] is None: return
        ships.append({'t': typ, 'p': [round(p[0], 6), round(p[1], 6)], 'd': [d[0], d[1] * mx / 111320.0], 'L': Ls, 'B': Bs, 'lv': LV[k], 'seed': seed})
    for t, p in C['lines']:
        if t.get('waterway') != 'canal' or t.get('lock') == 'yes': continue
        if abs(p[0][0] - 8.99033) < 1e-4 and p[-1][0] < 8.95: chan_ship(p, 0.13, 'container', 294, 32.3, True, 53)
        if abs(p[0][0] - 9.01148) < 1e-4 and abs(p[-1][0] - 9.00326) < 1e-4: chan_ship(p, 0.55, 'bulk', 190, 30, True, 61)
        if max(q[0] for q in p) > 9.028 and min(q[0] for q in p) < 8.97:
            pn = p if p[0][0] > p[-1][0] else p[::-1]; chan_ship(pn, 0.40, 'container', 366, 49, True, 71)  # 새 갑문용 큰 배
    out = os.path.join(ROOT, f'{rid}-terrain.json')
    vals = [max(-32000, min(32000, int(round(z * 10)))) for z in Z]
    json.dump({'v': 1, 'made': time.strftime('%Y-%m-%d'),
               'src': '지형 높이: AWS Terrain Tiles(Mapzen) — SRTM·GMTED2010, 미국 지질조사국(USGS) 제공, 퍼블릭 도메인 · 물 위치·갑문: OpenStreetMap 기여자 (ODbL)',
               'note': '갑문 칸 물 높이·배 종류와 위치는 분위기를 보여 주는 예시(실시간 아님)',
               'bbox': D['bbox'], 'nx': nx, 'ny': ny, 'step': st, 'datum': DATUM, 'h': base64.b64encode(struct.pack('<%dh' % len(vals), *vals)).decode(),
               'locks': LOCKS, 'gates': gates, 'rails': rails, 'lights': lights, 'ships': ships}, open(out, 'w'), ensure_ascii=False, separators=(',', ':'))
    print('갑문', [(x['id'], len(x['lanes']), [[sg[2] for sg in ln['segs']] for ln in x['lanes']]) for x in LOCKS])
    print('문짝', len(gates), '선로', len(rails), '등대', len(lights), '배', [(s_['t'], s_['lv']) for s_ in ships])
    print('물 칸', sum(WAT), '높이 범위', min(Z), max(Z))


if __name__ == '__main__': main(*sys.argv[1:])
