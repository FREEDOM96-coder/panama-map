"""블렌더로 푼타 파시피카 장면 렌더링 (깃허브 자동 작업에서 실행).
실행: blender -b --factory-startup --python render_punta.py -- preview|final
외부 소재 없음: 재질·하늘은 블렌더 기본 기능(절차적 재질, 물리 기반 하늘)으로만 만듦."""
import bpy, bmesh, gzip, json, math, os, sys, random
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
ARGS = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
Q = ARGS[0] if ARGS else 'preview'  # preview | final | video
VF0, VF1 = (int(ARGS[1]), int(ARGS[2])) if Q == 'video' and len(ARGS) >= 3 else (0, 0)
VN = 240  # 드론 영상 전체 장수 (24장/초 × 10초)
LAT0, LON0 = 8.9762, -79.5105
KX, KY = 111320 * math.cos(math.radians(LAT0)), 110574
def P(lat, lon): return ((lon - LON0) * KX, (lat - LAT0) * KY)

# ---------- 촬영 장면 (블렌더 좌표, 미터: 동쪽 x, 북쪽 y) ----------
SHOTS = {
  'sea':    dict(cam=(1450.0, -350.0, 85.0), aim=(300.0, -60.0, 95.0), lens=32, az=105.0, el=22.0),   # 동쪽 바다에서 타워 단지 (아침 햇빛)
  'street': dict(cam=(-40.0, 430.0, 45.0), aim=(330.0, -150.0, 60.0), lens=24, az=250.0, el=28.0),  # 불러바드 퍼시피카 위 낮은 드론 (오후 햇빛)
  'balboa': dict(cam=(*P(8.9615, -79.5195), 75.0), aim=(*P(8.9790, -79.5320), 95.0), lens=30, az=110.0, el=24.0),  # 바다에서 본 아베니다 발보아 (아침 햇빛)
}
CAMS = [Vector(s['cam'][:2]) for s in SHOTS.values()]
def cdist(x, y): return min((Vector((x, y)) - c).length for c in CAMS)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene

# ---------- 재질 도우미 ----------
def new_mat(name):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear(); return m, nt, nt.nodes, nt.links
def math_node(nodes, links, op, a, b=None):
    n = nodes.new('ShaderNodeMath'); n.operation = op
    for i, v in enumerate((a, b)):
        if v is None: continue
        if isinstance(v, (int, float)): n.inputs[i].default_value = v
        else: links.new(v, n.inputs[i])
    return n.outputs[0]
def principled(nodes, **kw):
    b = nodes.new('ShaderNodeBsdfPrincipled')
    for k, v in kw.items():
        if k in b.inputs: b.inputs[k].default_value = v
    return b
def ramp(nodes, src, links, stops):
    r = nodes.new('ShaderNodeValToRGB'); links.new(src, r.inputs[0])
    el = r.color_ramp.elements
    el[0].position, el[0].color = stops[0][0], stops[0][1] + (1,)
    el[1].position, el[1].color = stops[-1][0], stops[-1][1] + (1,)
    for p, c in stops[1:-1]:
        e = el.new(p); e.color = c + (1,)
    return r.outputs[0]
def uv_parts(nodes, links):
    uv = nodes.new('ShaderNodeUVMap'); uv.uv_map = 'UVMap'
    s = nodes.new('ShaderNodeSeparateXYZ'); links.new(uv.outputs[0], s.inputs[0]); return s.outputs[0], s.outputs[1]
def rnd(nodes):
    a = nodes.new('ShaderNodeAttribute'); a.attribute_type = 'GEOMETRY'; a.attribute_name = 'rnd'; return a.outputs['Fac']
def cell(nodes, links, coord, size):
    return math_node(nodes, links, 'FRACT', math_node(nodes, links, 'DIVIDE', coord, size))
def inrange(nodes, links, x, lo, hi):
    return math_node(nodes, links, 'MULTIPLY', math_node(nodes, links, 'GREATER_THAN', x, lo), math_node(nodes, links, 'LESS_THAN', x, hi))

def mat_glass():
    m, nt, N, L = new_mat('glass'); out = N.new('ShaderNodeOutputMaterial')
    u, v = uv_parts(N, L)
    mull = math_node(N, L, 'GREATER_THAN', cell(N, L, u, 1.5), 0.93)
    slab = math_node(N, L, 'GREATER_THAN', cell(N, L, v, 3.4), 0.86)
    mask = math_node(N, L, 'MAXIMUM', mull, slab)
    tint = ramp(N, rnd(N), L, [(0.0, (0.030, 0.080, 0.110)), (0.55, (0.035, 0.085, 0.070)), (0.8, (0.060, 0.055, 0.045)), (1.0, (0.10, 0.11, 0.12))])
    g = principled(N, **{'Roughness': 0.03, 'Metallic': 0.25, 'IOR': 1.52, 'Specular IOR Level': 0.7})
    L.new(tint, g.inputs['Base Color'])
    f = principled(N, **{'Base Color': (0.42, 0.44, 0.45, 1), 'Metallic': 0.85, 'Roughness': 0.32})
    mix = N.new('ShaderNodeMixShader'); L.new(mask, mix.inputs[0]); L.new(g.outputs[0], mix.inputs[1]); L.new(f.outputs[0], mix.inputs[2])
    L.new(mix.outputs[0], out.inputs[0]); return m

def mat_wall(name, cw, ch, wx, wy, palette, balcony):
    m, nt, N, L = new_mat(name); out = N.new('ShaderNodeOutputMaterial')
    u, v = uv_parts(N, L)
    cu, cv_ = cell(N, L, u, cw), cell(N, L, v, ch)
    win = math_node(N, L, 'MULTIPLY', inrange(N, L, cu, wx[0], wx[1]), inrange(N, L, cv_, wy[0], wy[1]))
    win = math_node(N, L, 'MULTIPLY', win, math_node(N, L, 'GREATER_THAN', v, 3.0))
    wall_c = ramp(N, rnd(N), L, palette)
    noise = N.new('ShaderNodeTexNoise'); noise.inputs['Scale'].default_value = 6.0
    wall = principled(N, **{'Roughness': 0.85})
    mixc = N.new('ShaderNodeMix'); mixc.data_type = 'RGBA'; mixc.blend_type = 'MULTIPLY'; mixc.inputs[0].default_value = 0.15
    L.new(wall_c, mixc.inputs[6]); L.new(noise.outputs['Color'], mixc.inputs[7])
    if balcony:
        band = math_node(N, L, 'LESS_THAN', cv_, 0.09)
        dark = N.new('ShaderNodeMix'); dark.data_type = 'RGBA'; dark.blend_type = 'MULTIPLY'
        L.new(band, dark.inputs[0]); L.new(mixc.outputs[2], dark.inputs[6]); dark.inputs[7].default_value = (0.7, 0.7, 0.7, 1)
        L.new(dark.outputs[2], wall.inputs['Base Color'])
    else:
        L.new(mixc.outputs[2], wall.inputs['Base Color'])
    glass = principled(N, **{'Base Color': (0.025, 0.035, 0.045, 1), 'Roughness': 0.05, 'IOR': 1.5, 'Specular IOR Level': 0.6})
    bump = N.new('ShaderNodeBump'); bump.inputs['Strength'].default_value = 0.6; bump.inputs['Distance'].default_value = 0.12
    L.new(math_node(N, L, 'SUBTRACT', 1.0, win), bump.inputs['Height'])
    L.new(bump.outputs[0], wall.inputs['Normal']); L.new(bump.outputs[0], glass.inputs['Normal'])
    mix = N.new('ShaderNodeMixShader'); L.new(win, mix.inputs[0]); L.new(wall.outputs[0], mix.inputs[1]); L.new(glass.outputs[0], mix.inputs[2])
    L.new(mix.outputs[0], out.inputs[0]); return m

def mat_roof():
    m, nt, N, L = new_mat('roof'); out = N.new('ShaderNodeOutputMaterial')
    noise = N.new('ShaderNodeTexNoise'); noise.inputs['Scale'].default_value = 3.0
    c = ramp(N, noise.outputs['Fac'], L, [(0.3, (0.20, 0.20, 0.19)), (0.7, (0.33, 0.32, 0.30))])
    b = principled(N, **{'Roughness': 0.9}); L.new(c, b.inputs['Base Color']); L.new(b.outputs[0], out.inputs[0]); return m

def water_bsdf(N, L):
    tc = N.new('ShaderNodeTexCoord')
    n1 = N.new('ShaderNodeTexNoise'); n1.inputs['Scale'].default_value = 0.06; n1.inputs['Detail'].default_value = 6
    n2 = N.new('ShaderNodeTexNoise'); n2.inputs['Scale'].default_value = 0.9; n2.inputs['Detail'].default_value = 4
    L.new(tc.outputs['Object'], n1.inputs['Vector']); L.new(tc.outputs['Object'], n2.inputs['Vector'])
    hsum = math_node(N, L, 'ADD', n1.outputs['Fac'], math_node(N, L, 'MULTIPLY', n2.outputs['Fac'], 0.35))
    bump = N.new('ShaderNodeBump'); bump.inputs['Strength'].default_value = 0.55; bump.inputs['Distance'].default_value = 1.0
    L.new(hsum, bump.inputs['Height'])
    w = principled(N, **{'Base Color': (0.028, 0.050, 0.040, 1), 'Roughness': 0.16, 'IOR': 1.33, 'Specular IOR Level': 0.45})
    L.new(bump.outputs[0], w.inputs['Normal']); return w

def mat_ground(img_path):
    m, nt, N, L = new_mat('ground_' + os.path.basename(img_path)); out = N.new('ShaderNodeOutputMaterial')
    tex = N.new('ShaderNodeTexImage'); tex.image = bpy.data.images.load(img_path); tex.image.colorspace_settings.name = 'Non-Color'
    tex.interpolation = 'Cubic'; tex.extension = 'EXTEND'
    sep = N.new('ShaderNodeSeparateColor'); L.new(tex.outputs['Color'], sep.inputs[0])
    tc = N.new('ShaderNodeTexCoord'); nz = N.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 0.05; L.new(tc.outputs['Object'], nz.inputs['Vector'])
    land = ramp(N, nz.outputs['Fac'], L, [(0.3, (0.17, 0.165, 0.15)), (0.55, (0.25, 0.24, 0.22)), (0.75, (0.20, 0.19, 0.16))])
    grass = ramp(N, nz.outputs['Fac'], L, [(0.35, (0.035, 0.07, 0.018)), (0.65, (0.07, 0.11, 0.03))])
    c1 = N.new('ShaderNodeMix'); c1.data_type = 'RGBA'; L.new(sep.outputs[1], c1.inputs[0]); L.new(land, c1.inputs[6]); c1.inputs[7].default_value = (0.15, 0.145, 0.135, 1)
    c2 = N.new('ShaderNodeMix'); c2.data_type = 'RGBA'; L.new(sep.outputs[2], c2.inputs[0]); L.new(c1.outputs[2], c2.inputs[6]); L.new(grass, c2.inputs[7])
    g = principled(N, **{'Roughness': 0.92}); L.new(c2.outputs[2], g.inputs['Base Color'])
    w = water_bsdf(N, L)
    mix = N.new('ShaderNodeMixShader'); L.new(sep.outputs[0], mix.inputs[0]); L.new(g.outputs[0], mix.inputs[1]); L.new(w.outputs[0], mix.inputs[2])
    L.new(mix.outputs[0], out.inputs[0]); return m

def mat_sea():
    m, nt, N, L = new_mat('sea'); out = N.new('ShaderNodeOutputMaterial'); w = water_bsdf(N, L); L.new(w.outputs[0], out.inputs[0]); return m

def mat_tile():
    m, nt, N, L = new_mat('roof_tile'); out = N.new('ShaderNodeOutputMaterial')
    c = ramp(N, rnd(N), L, [(0.0, (0.30, 0.09, 0.04)), (0.5, (0.38, 0.14, 0.06)), (1.0, (0.26, 0.11, 0.06))])
    nz = N.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 8.0
    bump = N.new('ShaderNodeBump'); bump.inputs['Strength'].default_value = 0.4; L.new(nz.outputs['Fac'], bump.inputs['Height'])
    b = principled(N, **{'Roughness': 0.8}); L.new(c, b.inputs['Base Color']); L.new(bump.outputs[0], b.inputs['Normal']); L.new(b.outputs[0], out.inputs[0]); return m
MATS = [mat_glass(),
        mat_wall('mid', 3.0, 3.2, (0.18, 0.82), (0.28, 0.86), [(0.0, (0.62, 0.60, 0.55)), (0.5, (0.70, 0.68, 0.62)), (0.85, (0.66, 0.63, 0.56)), (1.0, (0.55, 0.60, 0.64))], True),
        mat_wall('low', 3.5, 3.0, (0.30, 0.70), (0.30, 0.75), [(0.0, (0.72, 0.60, 0.42)), (0.3, (0.74, 0.70, 0.62)), (0.55, (0.55, 0.62, 0.64)), (0.8, (0.78, 0.66, 0.50)), (1.0, (0.62, 0.68, 0.58))], False),
        mat_roof(), mat_tile()]

# ---------- 건물 ----------
scene = json.load(gzip.open(os.path.join(HERE, 'scene-punta.json.gz'), 'rt', encoding='utf-8'))
PB = (8.9695, -79.5195, 8.9830, -79.5020)  # 푼타 지역 범위 (주변 지역 중복 제거용)
bm = bmesh.new(); uvl = bm.loops.layers.uv.new('UVMap'); rl = bm.faces.layers.float.new('rnd')
n_b = 0; random.seed(7)
for rid, blds in scene['regions'].items():
    for b in blds:
        ring = b['r'][0]
        if len(ring) < 3: continue
        la = sum(p[0] for p in ring) / len(ring); lo = sum(p[1] for p in ring) / len(ring)
        if rid != 'punta-pacifica' and PB[0] <= la <= PB[2] and PB[1] <= lo <= PB[3]: continue
        pts = [P(p[0], p[1]) for p in ring]
        if pts[0] == pts[-1]: pts = pts[:-1]
        c = Vector((sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)))
        d = cdist(c.x, c.y); h = max(3.0, b['h'])
        if d > 7000 or (d > 2600 and h < 12) or (d > 4500 and h < 40): continue
        mt = b['m']; rv = random.random()
        try:
            bot = [bm.verts.new((x, y, 0.0)) for x, y in pts]; top = [bm.verts.new((x, y, h)) for x, y in pts]
            u = 0.0
            for k in range(len(pts)):
                k2 = (k + 1) % len(pts); seg = (Vector(pts[k2]) - Vector(pts[k])).length
                if seg < 0.05: continue
                f = bm.faces.new((bot[k], bot[k2], top[k2], top[k])); f.material_index = mt; f[rl] = rv
                for lp, uvv in zip(f.loops, ((u, 0), (u + seg, 0), (u + seg, h), (u, h))): lp[uvl].uv = uvv
                u += seg
            area = abs(sum(pts[k][0] * pts[(k + 1) % len(pts)][1] - pts[(k + 1) % len(pts)][0] * pts[k][1] for k in range(len(pts)))) / 2
            f = bm.faces.new(top); f.material_index = 4 if (mt == 2 and rv > 0.35 and area < 350) else 3; f[rl] = rv
            for lp in f.loops: lp[uvl].uv = (lp.vert.co.x * 0.1, lp.vert.co.y * 0.1)
            n_b += 1
        except ValueError:
            continue
me = bpy.data.meshes.new('city'); bm.to_mesh(me); bm.free()
ob = bpy.data.objects.new('city', me); sc.collection.objects.link(ob)
for m in MATS: me.materials.append(m)
print('건물', n_b, '동')

# ---------- 바닥 ----------
G = json.load(open(os.path.join(HERE, 'ground', 'ground.json')))
def plane(name, x0, x1, y0, y1, z, mat):
    bm = bmesh.new(); uvl = bm.loops.layers.uv.new('UVMap')
    vs = [bm.verts.new((x0, y0, z)), bm.verts.new((x1, y0, z)), bm.verts.new((x1, y1, z)), bm.verts.new((x0, y1, z))]
    f = bm.faces.new(vs)
    for lp, uvv in zip(f.loops, ((0, 0), (1, 0), (1, 1), (0, 1))): lp[uvl].uv = uvv
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free(); me.materials.append(mat)
    o = bpy.data.objects.new(name, me); sc.collection.objects.link(o); return o
for nm, z in (('near', 0.0), ('far', -0.25)):
    g = G[nm]; plane(nm, g['x0'], g['x1'], g['y0'], g['y1'], z, mat_ground(os.path.join(HERE, 'ground', nm + '.png')))
plane('sea', -30000, 30000, -30000, 30000, -0.5, mat_sea())

# ---------- 나무 ----------
def mat_leaf():
    m, nt, N, L = new_mat('leaf'); out = N.new('ShaderNodeOutputMaterial')
    c = ramp(N, rnd(N), L, [(0.0, (0.036, 0.100, 0.022)), (0.5, (0.080, 0.150, 0.036)), (1.0, (0.130, 0.170, 0.050))])
    nz = N.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 2.5
    bump = N.new('ShaderNodeBump'); bump.inputs['Strength'].default_value = 0.8; L.new(nz.outputs['Fac'], bump.inputs['Height'])
    b = principled(N, **{'Roughness': 0.75}); L.new(c, b.inputs['Base Color']); L.new(bump.outputs[0], b.inputs['Normal']); L.new(b.outputs[0], out.inputs[0]); return m
def mat_trunk():
    m, nt, N, L = new_mat('trunk'); out = N.new('ShaderNodeOutputMaterial'); b = principled(N, **{'Base Color': (0.06, 0.045, 0.03, 1), 'Roughness': 0.9}); L.new(b.outputs[0], out.inputs[0]); return m
TP = os.path.join(HERE, 'ground', 'trees.json')
def LUMP(c, ph): return 0.86 + 0.14 * math.sin(c.x * 5.1 + ph) * math.sin(c.y * 4.3 - ph) + 0.05 * math.sin(c.z * 7.0 + ph * 2)
pb = bmesh.new(); bmesh.ops.create_icosphere(pb, subdivisions=2, radius=1.0); CAN = ([v.co.copy() for v in pb.verts], [[v.index for v in f.verts] for f in pb.faces]); pb.free()
if os.path.exists(TP):
    pb = bmesh.new(); bmesh.ops.create_cone(pb, cap_ends=False, segments=6, radius1=1.0, radius2=0.7, depth=1.0); TRK = ([v.co.copy() for v in pb.verts], [[v.index for v in f.verts] for f in pb.faces]); pb.free()
    bm = bmesh.new(); rl = bm.faces.layers.float.new('rnd'); nt_ = 0
    for x, y, s in json.load(open(TP)):
        if cdist(x, y) > 2600: continue
        hgt = 7.0 * s; rad = 3.2 * s; rv = random.random(); ax, ay = random.uniform(0.85, 1.15), random.uniform(0.85, 1.15)
        ph = random.uniform(0, 6.28); vs = [bm.verts.new((c.x * rad * ax * LUMP(c, ph) + x, c.y * rad * ay * LUMP(c, ph) + y, c.z * rad * 0.75 * LUMP(c, ph) + hgt)) for c in CAN[0]]
        for fi in CAN[1]:
            f = bm.faces.new([vs[k] for k in fi]); f[rl] = rv; f.material_index = 0
        vs = [bm.verts.new((c.x * 0.25 * s + x, c.y * 0.25 * s + y, (c.z + 0.5) * hgt)) for c in TRK[0]]
        for fi in TRK[1]:
            f = bm.faces.new([vs[k] for k in fi]); f.material_index = 1
        nt_ += 1
    tme = bpy.data.meshes.new('trees'); bm.to_mesh(tme); bm.free(); tme.materials.append(mat_leaf()); tme.materials.append(mat_trunk())
    for p in tme.polygons: p.use_smooth = True
    tob = bpy.data.objects.new('trees', tme); sc.collection.objects.link(tob); print('나무', nt_, '그루')

# ---------- 도로·보도 ----------
RW = {'motorway': 11, 'trunk': 10, 'primary': 10, 'secondary': 8, 'tertiary': 7, 'residential': 6, 'unclassified': 6, 'living_street': 5,
      'service': 4, 'motorway_link': 6, 'trunk_link': 6, 'primary_link': 6, 'secondary_link': 5.5, 'tertiary_link': 5,
      'pedestrian': 4, 'footway': 2, 'path': 1.6, 'cycleway': 2}
RANK = {'motorway': 9, 'trunk': 8, 'primary': 7, 'secondary': 6, 'tertiary': 5, 'motorway_link': 6, 'trunk_link': 6, 'primary_link': 5,
        'secondary_link': 4, 'tertiary_link': 4, 'residential': 3, 'unclassified': 3, 'living_street': 2, 'service': 1}
SIDEW = {'trunk', 'primary', 'secondary', 'tertiary', 'residential', 'unclassified', 'living_street', 'primary_link', 'secondary_link', 'tertiary_link'}
FOOT = {'pedestrian', 'footway', 'path', 'cycleway'}
def perp(v): return Vector((-v.y, v.x))
def offset_line(pts, d):
    out = []; n = len(pts)
    for i in range(n):
        if i == 0: m = perp((pts[1] - pts[0]).normalized()); k = 1.0
        elif i == n - 1: m = perp((pts[-1] - pts[-2]).normalized()); k = 1.0
        else:
            n1 = perp((pts[i] - pts[i - 1]).normalized()); n2 = perp((pts[i + 1] - pts[i]).normalized()); m = (n1 + n2)
            m = m.normalized() if m.length > 1e-6 else n1; k = 1.0 / max(0.4, m.dot(n1))
        out.append(pts[i] + m * d * k)
    return out
def strip(bm, uvl, wl, ml, pts, a, b, z, mat, w, mk, cum):
    A = [bm.verts.new((p.x, p.y, z)) for p in offset_line(pts, a)]; Bv = [bm.verts.new((p.x, p.y, z)) for p in offset_line(pts, b)]
    for i in range(len(pts) - 1):
        f = bm.faces.new((A[i], A[i + 1], Bv[i + 1], Bv[i])); f.material_index = mat; f[wl] = w; f[ml] = mk
        for lp, uvv in zip(f.loops, ((cum[i], a), (cum[i + 1], a), (cum[i + 1], b), (cum[i], b))): lp[uvl].uv = uvv
def mat_asphalt():
    m, nt, N, L = new_mat('asphalt'); out = N.new('ShaderNodeOutputMaterial')
    u, v = uv_parts(N, L)
    aw = N.new('ShaderNodeAttribute'); aw.attribute_type = 'GEOMETRY'; aw.attribute_name = 'rw'; w = aw.outputs['Fac']
    am = N.new('ShaderNodeAttribute'); am.attribute_type = 'GEOMETRY'; am.attribute_name = 'mk'; mk = am.outputs['Fac']
    half = math_node(N, L, 'MULTIPLY', w, 0.5); av = math_node(N, L, 'ABSOLUTE', v)
    def dash(per, duty): return math_node(N, L, 'LESS_THAN', cell(N, L, u, per), duty)
    is1 = inrange(N, L, mk, 0.5, 1.5); is2 = math_node(N, L, 'GREATER_THAN', mk, 1.5); any_ = math_node(N, L, 'GREATER_THAN', mk, 0.5)
    center = math_node(N, L, 'MULTIPLY', math_node(N, L, 'MULTIPLY', math_node(N, L, 'LESS_THAN', av, 0.075), is1), dash(9.0, 0.45))
    q = math_node(N, L, 'DIVIDE', math_node(N, L, 'ADD', v, half), 3.3)
    dl = math_node(N, L, 'LESS_THAN', math_node(N, L, 'MULTIPLY', math_node(N, L, 'ABSOLUTE', math_node(N, L, 'SUBTRACT', math_node(N, L, 'FRACT', math_node(N, L, 'ADD', q, 0.5)), 0.5)), 3.3), 0.075)
    inner = math_node(N, L, 'LESS_THAN', av, math_node(N, L, 'SUBTRACT', half, 1.0))
    lane = math_node(N, L, 'MULTIPLY', math_node(N, L, 'MULTIPLY', math_node(N, L, 'MULTIPLY', dl, inner), is2), dash(12.0, 0.4))
    edge = math_node(N, L, 'MULTIPLY', math_node(N, L, 'MULTIPLY', math_node(N, L, 'GREATER_THAN', av, math_node(N, L, 'SUBTRACT', half, 0.45)),
                     math_node(N, L, 'LESS_THAN', av, math_node(N, L, 'SUBTRACT', half, 0.3))), any_)
    mark = math_node(N, L, 'MAXIMUM', math_node(N, L, 'MAXIMUM', center, lane), edge)
    tc = N.new('ShaderNodeTexCoord'); nz = N.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 0.4; L.new(tc.outputs['Object'], nz.inputs['Vector'])
    base = ramp(N, nz.outputs['Fac'], L, [(0.3, (0.030, 0.031, 0.033)), (0.7, (0.060, 0.060, 0.062))])
    col = N.new('ShaderNodeMix'); col.data_type = 'RGBA'; L.new(mark, col.inputs[0]); L.new(base, col.inputs[6]); col.inputs[7].default_value = (0.62, 0.62, 0.60, 1)
    b = principled(N, **{'Roughness': 0.82}); L.new(col.outputs[2], b.inputs['Base Color']); L.new(b.outputs[0], out.inputs[0]); return m
def mat_paving(name, c0, c1, tile):
    m, nt, N, L = new_mat(name); out = N.new('ShaderNodeOutputMaterial')
    u, v = uv_parts(N, L)
    g = math_node(N, L, 'MAXIMUM', math_node(N, L, 'LESS_THAN', cell(N, L, u, tile), 0.05), math_node(N, L, 'LESS_THAN', cell(N, L, math_node(N, L, 'ABSOLUTE', v), tile), 0.05))
    tc = N.new('ShaderNodeTexCoord'); nz = N.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 1.5; L.new(tc.outputs['Object'], nz.inputs['Vector'])
    base = ramp(N, nz.outputs['Fac'], L, [(0.3, c0), (0.7, c1)])
    col = N.new('ShaderNodeMix'); col.data_type = 'RGBA'; L.new(g, col.inputs[0]); L.new(base, col.inputs[6]); col.inputs[7].default_value = (0.10, 0.10, 0.10, 1)
    b = principled(N, **{'Roughness': 0.9}); L.new(col.outputs[2], b.inputs['Base Color']); L.new(b.outputs[0], out.inputs[0]); return m
ROADS = json.load(open(os.path.join(HERE, 'ground', 'roads.json')))
bm = bmesh.new(); uvl = bm.loops.layers.uv.new('UVMap'); wl = bm.faces.layers.float.new('rw'); ml = bm.faces.layers.float.new('mk')
street_pts = []; nr = 0
for rd in ROADS:
    t = rd['t']; 
    if t not in RW: continue
    pts = []
    for p in rd['p']:
        q = Vector(p)
        if not pts or (q - pts[-1]).length > 0.3: pts.append(q)
    if len(pts) < 2 or min(cdist(p.x, p.y) for p in pts[::max(1, len(pts) // 6)]) > 3500: continue
    w = float(RW[t])
    try:
        if rd.get('l'): w = max(w * 0.6, min(18.0, float(str(rd['l']).split(';')[0]) * 3.3 + 0.8))
    except ValueError: pass
    cum = [0.0]
    for i in range(1, len(pts)): cum.append(cum[-1] + (pts[i] - pts[i - 1]).length)
    if t in FOOT:
        strip(bm, uvl, wl, ml, pts, -w / 2, w / 2, 0.12, 2, w, 0, cum); nr += 1; continue
    mk = 0 if t in ('service', 'living_street') else (2 if (rd.get('o') or RANK.get(t, 0) >= 7) else 1)
    strip(bm, uvl, wl, ml, pts, -w / 2, w / 2, 0.14 + RANK.get(t, 0) * 0.003, 0, w, mk, cum)
    if t in SIDEW and not rd.get('b'):
        strip(bm, uvl, wl, ml, pts, w / 2, w / 2 + 2.6, 0.10, 1, w, 0, cum); strip(bm, uvl, wl, ml, pts, -w / 2 - 2.6, -w / 2, 0.10, 1, w, 0, cum)
        if t in ('trunk', 'primary', 'secondary', 'tertiary') and cdist(pts[0].x, pts[0].y) < 1800:
            gap = 13.0 if t != 'tertiary' else 17.0
            for side in (1, -1):
                line = offset_line(pts, side * (w / 2 + 1.3)); acc = random.uniform(0, gap)
                for i in range(len(line) - 1):
                    seg = line[i + 1] - line[i]; L_ = seg.length
                    while acc < L_:
                        pp = line[i] + seg * (acc / L_); street_pts.append((pp.x, pp.y, t != 'tertiary')); acc += gap
                    acc -= L_
    nr += 1
rme = bpy.data.meshes.new('roads'); bm.to_mesh(rme); bm.free()
for mtl in (mat_asphalt(), mat_paving('sidewalk', (0.24, 0.23, 0.21), (0.33, 0.32, 0.29), 1.5), mat_paving('footway', (0.30, 0.27, 0.22), (0.38, 0.34, 0.28), 0.6)): rme.materials.append(mtl)
rob = bpy.data.objects.new('roads', rme); sc.collection.objects.link(rob); print('도로', nr, '개, 길가 나무 자리', len(street_pts))
# 야자수 (길가)
if street_pts:
    bm = bmesh.new(); rl = bm.faces.layers.float.new('rnd'); npalm = 0
    for x, y, palm in street_pts:
        rv = random.random(); H = random.uniform(8.0, 12.0) if palm else random.uniform(5.5, 8.0)
        tv = []
        for k in range(7):
            a = k / 7 * math.tau
            tv.append(bm.verts.new((x + math.cos(a) * 0.22, y + math.sin(a) * 0.22, 0.1))); tv.append(bm.verts.new((x + math.cos(a) * 0.16, y + math.sin(a) * 0.16, H)))
        for k in range(7):
            k2 = (k + 1) % 7; f = bm.faces.new((tv[2 * k], tv[2 * k2], tv[2 * k2 + 1], tv[2 * k + 1])); f.material_index = 1
        if palm:
            for j in range(9):
                a = j / 9 * math.tau + rv; d = Vector((math.cos(a), math.sin(a), 0)); sdir = Vector((-d.y, d.x, 0)); prev = None
                for s_ in range(5):
                    r_ = s_ * 1.05; c = Vector((x, y, H)) + d * r_ + Vector((0, 0, 0.5 * s_ - 0.22 * s_ * s_)); hw = 0.55 * (1 - s_ / 5) + 0.06
                    pair = (bm.verts.new(c + sdir * hw), bm.verts.new(c - sdir * hw))
                    if prev:
                        f = bm.faces.new((prev[0], prev[1], pair[1], pair[0])); f.material_index = 0; f[rl] = rv
                    prev = pair
        else:
            ph = random.uniform(0, 6.28); vs = [bm.verts.new((c.x * 2.6 * LUMP(c, ph) + x, c.y * 2.6 * LUMP(c, ph) + y, c.z * 2.0 * LUMP(c, ph) + H)) for c in CAN[0]]
            for fi in CAN[1]:
                f = bm.faces.new([vs[k] for k in fi]); f.material_index = 0; f[rl] = rv
        npalm += 1
    pme = bpy.data.meshes.new('street_trees'); bm.to_mesh(pme); bm.free(); pme.materials.append(mat_leaf()); pme.materials.append(mat_trunk())
    for p_ in pme.polygons: p_.use_smooth = True
    pob = bpy.data.objects.new('street_trees', pme); sc.collection.objects.link(pob); print('길가 나무', npalm, '그루')

# ---------- 하늘·해 ----------
w = bpy.data.worlds.new('sky'); sc.world = w; w.use_nodes = True; N = w.node_tree.nodes; L = w.node_tree.links; N.clear()
sky = N.new('ShaderNodeTexSky'); sky.sky_type = 'NISHITA'; sky.sun_disc = False
sky.sun_elevation = math.radians(22); sky.sun_rotation = math.radians(105); sky.altitude = 50; sky.air_density = 1.0; sky.dust_density = 0.7
bg = N.new('ShaderNodeBackground'); bg.inputs['Strength'].default_value = 0.26
ow = N.new('ShaderNodeOutputWorld'); L.new(sky.outputs[0], bg.inputs[0]); L.new(bg.outputs[0], ow.inputs[0])
w.mist_settings.start = 250; w.mist_settings.depth = 9000; w.mist_settings.falloff = 'LINEAR'
sun = bpy.data.lights.new('sun', 'SUN'); sun.energy = 4.3; sun.angle = math.radians(0.6); sun.color = (1.0, 0.92, 0.80)
so = bpy.data.objects.new('sun', sun); sc.collection.objects.link(so)
cd = bpy.data.cameras.new('cam'); cd.sensor_width = 36; cd.clip_end = 40000
co = bpy.data.objects.new('cam', cd); sc.collection.objects.link(co); sc.camera = co

# ---------- 렌더 설정 ----------
sc.render.engine = 'CYCLES'; cy = sc.cycles; cy.device = 'CPU'
final = Q == 'final'
sc.render.resolution_x, sc.render.resolution_y = (3840, 2160) if final else (1280, 720)
video = Q == 'video'
sc.render.resolution_percentage = 100
cy.samples = 96 if final else (20 if video else 32); cy.use_adaptive_sampling = True; cy.adaptive_threshold = 0.02 if final else 0.05
cy.use_denoising = True
try: cy.denoiser = 'OPENIMAGEDENOISE'
except Exception: pass
cy.max_bounces = 6; cy.diffuse_bounces = 3; cy.glossy_bounces = 4; cy.transmission_bounces = 4; cy.caustics_reflective = False; cy.caustics_refractive = False
sc.view_settings.view_transform = 'AgX'
try: sc.view_settings.look = 'AgX - Medium High Contrast'
except Exception: pass
sc.view_layers[0].use_pass_mist = True
# 공기 원근감(멀수록 뿌옇게): 하늘(안개값 1)은 그대로 둠
sc.use_nodes = True; ct = sc.node_tree; ct.nodes.clear()
rl_ = ct.nodes.new('CompositorNodeRLayers'); comp = ct.nodes.new('CompositorNodeComposite')
rp = ct.nodes.new('CompositorNodeValToRGB'); e = rp.color_ramp.elements
e[0].position, e[0].color = 0.0, (0, 0, 0, 1); e[1].position, e[1].color = 0.985, (0, 0, 0, 1)
e2 = e.new(0.97); e2.color = (0.55, 0.55, 0.55, 1)
ct.links.new(rl_.outputs['Mist'], rp.inputs[0])
mx = ct.nodes.new('CompositorNodeMixRGB'); mx.inputs[2].default_value = (0.70, 0.76, 0.84, 1)
ct.links.new(rp.outputs[0], mx.inputs[0]); ct.links.new(rl_.outputs['Image'], mx.inputs[1]); ct.links.new(mx.outputs[0], comp.inputs[0])
sc.render.image_settings.file_format = 'JPEG'; sc.render.image_settings.quality = 92
os.makedirs(os.path.join(ROOT, 'renders'), exist_ok=True)
def smooth(t): return t * t * (3 - 2 * t)
if video:  # 드론 영상: 바다 위에서 옆으로 미끄러지며 푼타 파시피카 스카이라인을 지나감 (예시 경로)
    s = SHOTS['sea']; sky.sun_elevation = math.radians(s['el']); sky.sun_rotation = math.radians(s['az'])
    so.rotation_euler = (math.radians(90 - s['el']), 0, math.radians(180 - s['az'])); cd.lens = 30
    c0, a0 = Vector(s['cam']), Vector(s['aim']); d = (a0 - c0); d.z = 0; d.normalize(); side = Vector((-d.y, d.x, 0))
    os.makedirs(os.path.join(ROOT, 'renders', 'frames'), exist_ok=True)
    for f in range(VF0, min(VF1, VN)):
        t = smooth(f / (VN - 1)); co.location = c0 + side * (-450 + 900 * t) + Vector((0, 0, 40 * t)) - d * (120 * t)
        aim = a0 + side * (-260 + 520 * t); co.rotation_euler = (aim - co.location).to_track_quat('-Z', 'Y').to_euler()
        sc.render.image_settings.file_format = 'PNG'; sc.render.filepath = os.path.join(ROOT, 'renders', 'frames', f'f_{f:04d}.png')
        bpy.ops.render.render(write_still=True); print('장면', f)
    SHOTS = {}
for name, s in SHOTS.items():
    sky.sun_elevation = math.radians(s['el']); sky.sun_rotation = math.radians(s['az'])
    so.rotation_euler = (math.radians(90 - s['el']), 0, math.radians(180 - s['az']))
    cd.lens = s['lens']; co.location = s['cam']; co.rotation_euler = (Vector(s['aim']) - Vector(s['cam'])).to_track_quat('-Z', 'Y').to_euler()
    sc.render.filepath = os.path.join(ROOT, 'renders', f"punta-{name}-{'4k' if final else 'preview'}.jpg")
    bpy.ops.render.render(write_still=True)
    print('저장:', sc.render.filepath)
