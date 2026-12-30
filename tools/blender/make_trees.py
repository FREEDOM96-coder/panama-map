"""바닥 지도의 잔디(녹지) 칸에 나무 위치 뽑기 → ground/trees.json"""
import json, os, random
import numpy as np
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__)); G = os.path.join(HERE, 'ground')
meta = json.load(open(os.path.join(G, 'ground.json')))['near']
a = np.asarray(Image.open(os.path.join(G, 'near.png')).convert('RGB'))
H, W = a.shape[:2]; random.seed(11)
green = (a[..., 2] > 150) & (a[..., 0] < 60) & (a[..., 1] < 60)
road = a[..., 1] > 150
pts = []; occ = set(); sx = (meta['x1'] - meta['x0']) / W; sy = (meta['y1'] - meta['y0']) / H
ys, xs = np.nonzero(green)
idx = list(range(len(xs))); random.shuffle(idx)
for i in idx:
    x = meta['x0'] + (xs[i] + random.random()) * sx; y = meta['y1'] - (ys[i] + random.random()) * sy
    k = (int(x // 9), int(y // 9))
    if k in occ: continue
    occ.add(k); pts.append([round(x, 1), round(y, 1), round(random.uniform(0.7, 1.35), 2)])
    if len(pts) >= 3500: break
# 길가 나무 (도로 가장자리, 드문드문)
edge = road & ~np.roll(road, 3, axis=0)
ys, xs = np.nonzero(edge); idx = list(range(len(xs))); random.shuffle(idx); n = 0
for i in idx:
    x = meta['x0'] + xs[i] * sx; y = meta['y1'] - ys[i] * sy; k = (int(x // 14), int(y // 14))
    if k in occ: continue
    occ.add(k); pts.append([round(x, 1), round(y, 1), round(random.uniform(0.6, 1.0), 2)]); n += 1
    if n >= 0: break  # 길가 나무는 블렌더 스크립트가 실제 보도 위에 심음
json.dump(pts, open(os.path.join(G, 'trees.json'), 'w')); print('나무', len(pts))
