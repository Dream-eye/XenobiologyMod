# Xenobiology — Xenozoo hero structures (Round 2). Set MODEL = "pavilion" | "gate" | "aviary" | "geodome" | "all"
# before exec'ing this file inside Blender. Output: GameData/Xenobiology/Zoo/Models/<name>.mu (+ baked textures).
# Frame: Blender Z up, -Y = the front (Unity -Z, toward the zoo's main walk). Units: metres.
# Colliders: objects named floor_* are floors creatures may stand on; every other collider (col_*, deck_*) is for
# kerbals and vessels only (the plugin adds them to Geo.ProbeIgnore).
import bpy, bmesh, os, math
from mathutils import Vector, Matrix
TOOLS = os.path.join(r"C:\Program Files (x86)\Steam\steamapps\common\Kerbal Space Program\GameData\Xenobiology\Tools\blender")
_model = globals().get("MODEL", "all")
PART = "none"
exec(open(os.path.join(TOOLS, "parts_build.py"), encoding="utf-8").read(), globals())   # B builder, helpers (builds nothing)
MODEL = _model
OUT = os.path.join(XENO_DIR, "Zoo", "Models")

STUCCO, TRIM, COPPER, GOLD, STONE, DGLASS, FLOOR, WOOD, STEEL, RED, GRASS, SAND, CONCRETE, MOON, FUNGUS, BASALT = range(16)

def zoo_nodes(N):
    n1 = N.noise(0.35, 5); n2 = N.noise(2.5, 4)
    stucco = N.ramp(n1, [(0.3, (0.86, 0.80, 0.62)), (0.7, (0.93, 0.88, 0.70))])            # Schonbrunn yellow
    trim = N.ramp(n2, [(0.3, (0.90, 0.89, 0.86)), (0.7, (0.97, 0.96, 0.93))])
    copper = N.ramp(N.m('ADD', N.m('MULTIPLY', n1, 0.6), N.m('MULTIPLY', N.noise(6.0, 3), 0.4)),
                    [(0.25, (0.20, 0.42, 0.36)), (0.55, (0.33, 0.58, 0.50)), (0.8, (0.45, 0.38, 0.22))])
    gold = N.ramp(n2, [(0.3, (0.75, 0.56, 0.18)), (0.7, (0.95, 0.78, 0.32))])
    stone = N.ramp(N.noise(0.9, 6), [(0.3, (0.48, 0.47, 0.44)), (0.7, (0.62, 0.61, 0.57))])
    stone = N.mix(stone, (0.30, 0.30, 0.28), N.m('MULTIPLY', N.m('LESS_THAN', N.voronoi(0.6, 'DISTANCE_TO_EDGE', rand=0.3), 0.03), 0.6))
    dglass = N.ramp(N.up01(), [(0.0, (0.05, 0.07, 0.09)), (1.0, (0.16, 0.24, 0.30))])
    tiles = N.m('LESS_THAN', N.voronoi(0.8, 'DISTANCE_TO_EDGE', rand=0.0), 0.025)
    floor = N.mix(N.ramp(N.noise(1.5, 5), [(0.3, (0.78, 0.76, 0.72)), (0.7, (0.90, 0.88, 0.84))]), (0.35, 0.33, 0.30), tiles)
    wood = N.ramp(N.wave(3.0, 'BANDS', 'X', 6.0), [(0.2, (0.33, 0.22, 0.13)), (0.8, (0.50, 0.35, 0.21))])
    steel = N.ramp(n2, [(0.3, (0.34, 0.36, 0.38)), (0.7, (0.46, 0.48, 0.50))])
    red = N.ramp(n2, [(0.3, (0.55, 0.12, 0.08)), (0.7, (0.70, 0.18, 0.11))])
    grass = N.ramp(N.noise(0.5, 6), [(0.3, (0.26, 0.38, 0.17)), (0.7, (0.38, 0.50, 0.22))])
    sand = N.ramp(N.noise(0.6, 6), [(0.3, (0.66, 0.56, 0.40)), (0.7, (0.80, 0.70, 0.52))])
    concrete = N.ramp(N.noise(1.2, 6), [(0.3, (0.56, 0.55, 0.52)), (0.7, (0.68, 0.67, 0.64))])
    moon = (0.45, 0.6, 1.0)
    fungus = N.ramp(N.voronoi(3.0, 'F1'), [(0.0, (0.75, 1.0, 0.6)), (0.5, (0.25, 0.8, 0.45)), (1.0, (0.08, 0.3, 0.2))])
    basalt = N.ramp(N.noise(1.4, 6), [(0.3, (0.13, 0.13, 0.15)), (0.7, (0.24, 0.23, 0.26))])
    col = stucco
    for i, c in ((TRIM, trim), (COPPER, copper), (GOLD, gold), (STONE, stone), (DGLASS, dglass), (FLOOR, floor), (WOOD, wood),
                 (STEEL, steel), (RED, red), (GRASS, grass), (SAND, sand), (CONCRETE, concrete), (MOON, moon), (FUNGUS, fungus), (BASALT, basalt)):
        col = N.mix(col, c, N.is_part(i))
    glow = N.mix((0, 0, 0), (0.55, 0.45, 0.25), N.m('MULTIPLY', N.is_part(DGLASS), 0.35))   # warm interior light in the windows
    glow = N.mix(glow, moon, N.is_part(MOON))
    glow = N.mix(glow, N.mul(fungus, 0.8), N.is_part(FUNGUS))
    return col, glow

def bake_zoo(obj, name, res=1024):
    hard_normals(obj, 30)
    uv_unwrap(obj, margin=0.004)
    bake_and_material(obj, name, OUT, zoo_nodes, res=res, glow_res=256)

def white_tex():
    img = bpy.data.images.get("zoo_white")
    if img is None:
        img = bpy.data.images.new("zoo_white", 8, 8, alpha=True)
        img.pixels = [1.0] * (8 * 8 * 4)
    os.makedirs(OUT, exist_ok=True)
    img.filepath_raw = os.path.join(OUT, "zoo_white.png"); img.file_format = 'PNG'; img.save()
    return img

def translucent(obj, name, rgba):
    """KSP/Alpha/Translucent material (glass, nets): colour + alpha from _Color, white texture."""
    img = white_tex()
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True; t = m.node_tree; t.nodes.clear()
    bsdf = t.nodes.new('ShaderNodeBsdfPrincipled'); o = t.nodes.new('ShaderNodeOutputMaterial'); t.links.new(bsdf.outputs[0], o.inputs['Surface'])
    bsdf.inputs['Base Color'].default_value = (rgba[0], rgba[1], rgba[2], 1); bsdf.inputs['Alpha'].default_value = rgba[3]
    try: m.surface_render_method = 'BLENDED'
    except Exception: pass
    obj.data.materials.clear(); obj.data.materials.append(m)
    mp = m.mumatprop; mp.shaderName = "KSP/Alpha/Translucent"
    for coll in (mp.color.properties, mp.texture.properties, mp.float2.properties, mp.float3.properties, mp.vector.properties): coll.clear()
    c = mp.color.properties.add(); c.name = "_Color"; c.value = rgba
    tx = mp.texture.properties.add(); tx.name = "_MainTex"; tx.tex = img.name
    if not obj.data.uv_layers: obj.data.uv_layers.new(name="UVMap")
    return m

def box_col(name, parent, c, s, M=None):
    return convex_collider(name, parent, lambda b: b.box(c, s, M))

def oct_ring(b, r, z0, z1, segs=8, rot=math.pi / 8):
    """octagonal prism wall (outer surface only) radius r (circumradius) from z0 to z1"""
    b.lathe([(r, z0), (r, z1)], Matrix.Rotation(rot, 4, 'Z'), segs, False, False)

def side_frame(k, R, rot=math.pi / 8):
    """centre of octagon side k (between corners k and k+1), its outward normal and tangent"""
    a0 = rot + k * math.tau / 8; a1 = rot + (k + 1) * math.tau / 8
    p0 = Vector((math.cos(a0) * R, math.sin(a0) * R, 0)); p1 = Vector((math.cos(a1) * R, math.sin(a1) * R, 0))
    mid = (p0 + p1) * 0.5; t = (p1 - p0).normalized(); n = Vector((mid.x, mid.y, 0)).normalized()
    return mid, n, t, (p1 - p0).length

def frame_m(origin, n, t):
    """matrix: local X = tangent, local Y = outward normal, local Z = up"""
    return Matrix(((t.x, n.x, 0, origin.x), (t.y, n.y, 0, origin.y), (0, 0, 1, origin.z), (0, 0, 0, 1)))

def finish_export(name, root):
    res = export_mu(name, os.path.join(OUT, name + ".mu"))
    return res

def zoo_preview(name, cam_pos, target, lens=35, size=600.0):
    cam, g = stage_setup(ground=True, sky=(0.55, 0.68, 0.85), ground_col=(0.33, 0.42, 0.22), ground_size=size)
    cam.data.type = 'PERSP'; cam.data.lens = lens; cam.data.clip_end = 2000
    look_at(cam, cam_pos, target)
    return render(os.path.join(PREVIEW_DIR, "zoo_" + name + ".png"), res=(1280, 800))

results = {}

# ======================================================================== Founders' Pavilion (Schonbrunn's Kaiserpavillon)
def build_pavilion():
    new_scene("Xenozoo_pavilion")
    NAME = "zoo_pavilion"
    b = B(); I = Matrix.Identity(4)
    R = 8.0                     # circumradius of the octagon
    # three-step plinth
    b.use(STONE, 0)
    for i, (r, z) in enumerate(((9.6, 0.2), (9.1, 0.4), (8.6, 0.6))):
        z0 = z - 0.2
        b.lathe([(r, z0), (r, z), (0.0, z)], Matrix.Rotation(math.pi / 8, 4, 'Z'), 8, False, True)
    b.use(FLOOR); b.lathe([(8.55, 0.601), (0.0, 0.601)], Matrix.Rotation(math.pi / 8, 4, 'Z'), 8, False, False)
    # eight sides: piers either side of a tall arched opening, lintel and arch above
    H0, H1 = 0.6, 7.6
    for k in range(8):
        mid, n, t, L = side_frame(k, R - 0.4)
        M = frame_m(mid, n, t)
        ow = 3.0; pier = (L - ow) * 0.5
        b.use(STUCCO)
        for s in (-1, 1): b.box((s * (ow * 0.5 + pier * 0.5), 0, (H0 + H1) * 0.5), (pier, 0.7, H1 - H0), M)
        b.box((0, 0, (5.6 + H1) * 0.5), (ow, 0.7, H1 - 5.6), M)                       # wall over the arch
        b.use(TRIM)
        # arch ring (semicircle) on the outside face
        A = M @ Matrix.Translation((0, 0.36, 4.1)) @ Matrix.Rotation(math.pi / 2, 4, 'X')
        prof = [(1.5, -0.08), (1.75, -0.08), (1.75, 0.08), (1.5, 0.08), (1.5, -0.08)]
        b.lathe(prof, A, 16, False, False, 0.0, math.pi)
        b.box((0, 0.37, H0 + 0.3), (L, 0.06, 0.6), M)                                # dado band
        b.use(TRIM)
        for s in (-1, 1): b.box((s * (L * 0.5 - 0.15), 0.38, (H0 + H1) * 0.5), (0.36, 0.12, H1 - H0), M)   # corner pilaster
    # entablature, cornice
    b.use(TRIM); oct_ring(b, R + 0.05, 7.6, 8.1); b.lathe([(R + 0.05, 8.1), (R + 0.45, 8.25), (R + 0.45, 8.45), (0.0, 8.45)], Matrix.Rotation(math.pi / 8, 4, 'Z'), 8, False, False)
    b.use(GOLD); oct_ring(b, R + 0.07, 7.75, 7.9)
    # copper dome (octagonal), lantern, finial
    b.use(COPPER)
    b.lathe([(R + 0.3, 8.45), (R + 0.1, 8.9), (7.4, 9.9), (6.2, 11.0), (4.6, 11.9), (2.8, 12.5), (1.4, 12.75)], Matrix.Rotation(math.pi / 8, 4, 'Z'), 8, False, False)
    b.use(TRIM); oct_ring(b, 1.4, 12.75, 14.0)
    b.use(DGLASS)
    for k in range(8):
        mid, n, t, L = side_frame(k, 1.41); b.box((0, 0.0, 13.35), (0.6, 0.04, 0.8), frame_m(mid, n, t))
    b.use(COPPER); b.lathe([(1.6, 14.0), (1.2, 14.6), (0.5, 15.0), (0.0, 15.15)], Matrix.Rotation(math.pi / 8, 4, 'Z'), 8, False, False)
    b.use(GOLD); b.lathe([(0.0, 15.1), (0.18, 15.3), (0.22, 15.6), (0.0, 15.9), (0.08, 16.3), (0.0, 16.6)], I, 12, False, False)
    # inside: ceiling disc and the centrepiece, a Kerbin globe on a pedestal
    b.use(TRIM); b.lathe([(0.0, 7.55), (R - 0.8, 7.55)], Matrix.Rotation(math.pi / 8, 4, 'Z'), 8, False, False)
    b.use(STONE); b.lathe([(0.9, 0.6), (0.9, 0.8), (0.55, 0.9), (0.45, 1.8), (0.7, 2.0), (0.0, 2.0)], I, 24, False, False)
    b.use(COPPER); b.lathe([(0.0, 2.0), (0.6, 2.15), (0.95, 2.6), (1.0, 3.0), (0.95, 3.4), (0.6, 3.85), (0.0, 4.0)], I, 24, False, False)
    b.use(GOLD); b.lathe([(1.08, 2.95), (1.12, 3.0), (1.08, 3.05), (1.04, 3.0), (1.08, 2.95)], I, 24, False, False)
    obj = b.finish(NAME + "_mesh")
    bake_zoo(obj, NAME, 2048)
    root = link(bpy.data.objects.new(NAME, None))
    obj.parent = root; obj.name = NAME + "_body"
    # colliders: the plinth is a floor; piers keep kerbals out of the walls
    for i, (r, z) in enumerate(((9.6, 0.2), (9.1, 0.4), (8.6, 0.6))):          # three steps a kerbal can climb
        convex_collider("floor_step%d" % i, root, lambda c, r=r, z=z: c.lathe([(r, 0.0), (r, z), (0.0, z)], Matrix.Rotation(math.pi / 8, 4, 'Z'), 8, False, True))
    for k in range(8):
        mid, n, t, L = side_frame(k, R - 0.4); M = frame_m(mid, n, t); pier = (L - 3.0) * 0.5
        for s in (-1, 1): box_col("col_pier_%d_%d" % (k, s), root, (s * (1.5 + pier * 0.5), 0, 4.1), (pier, 0.7, 7.0), M)
    box_col("col_pedestal", root, (0, 0, 2.3), (1.8, 1.8, 3.4))
    box_col("col_roof", root, (0, 0, 8.0), (16.0, 16.0, 0.9))
    res = finish_export(NAME, root)
    res["preview"] = zoo_preview("pavilion", (24, -26, 10), (0, 0, 6))
    res["preview_in"] = zoo_preview("pavilion_inside", (0, -6.5, 2.0), (0, 2, 3.2), lens=20)
    return res

# ======================================================================== Guardian Gate (Berlin Zoo's Elephant Gate)
def beast(b, base, facing, s=1.0):
    """A seated stone guardian: an original xeno-beast (six-legged, crested), sitting upright on its haunches."""
    M = Matrix.Translation(base) @ Matrix.Rotation(math.atan2(facing.x, -facing.y), 4, 'Z') @ Matrix.Scale(s, 4)
    def ell(c, r, sc, seg=16):
        E = M @ Matrix.Translation(c) @ Matrix.Diagonal((sc[0], sc[1], sc[2], 1))
        b.lathe([(0.0, -r), (r * 0.5, -r * 0.87), (r * 0.87, -r * 0.5), (r, 0.0), (r * 0.87, r * 0.5), (r * 0.5, r * 0.87), (0.0, r)], E, seg, False, False)
    b.use(STONE)
    b.box((0, 0, 0.35), (2.0, 2.6, 0.7), M)                                     # plinth
    b.use(TRIM); b.box((0, 0, 0.74), (2.2, 2.8, 0.08), M)
    b.use(STONE)
    ell((0, 0.35, 1.55), 0.8, (0.85, 1.1, 1.05))                                 # haunches
    ell((0, -0.15, 2.35), 0.62, (0.8, 0.8, 1.25))                                # chest, upright
    ell((0, -0.55, 3.25), 0.42, (0.85, 1.25, 0.8))                               # head, looking out
    ell((0, -0.98, 3.12), 0.2, (0.9, 1.0, 0.7))                                  # snout
    for sx in (-1, 1):
        b.tube(M @ Vector((sx * 0.42, -0.35, 1.9)), M @ Vector((sx * 0.48, -0.55, 0.78)), 0.17, 10)   # forelegs
        b.tube(M @ Vector((sx * 0.55, -0.1, 2.05)), M @ Vector((sx * 0.75, -0.45, 1.5)), 0.12, 8)     # mid limbs, folded
        ell((sx * 0.62, 0.5, 1.0), 0.32, (0.9, 1.6, 0.6))                                          # hind feet
        b.tube(M @ Vector((sx * 0.18, -0.6, 3.55)), M @ Vector((sx * 0.45, -0.25, 4.25)), 0.07, 8)     # horn sweeps
    for k in range(5):                                                           # dorsal crest
        z = 3.55 - k * 0.28; y = -0.35 + k * 0.22
        b.box((0, y, z), (0.08, 0.22, 0.32), M @ Matrix.Translation((0, y, z)) @ Matrix.Rotation(-0.6, 4, 'X') @ Matrix.Translation((0, -y, -z)))
    b.tube(M @ Vector((0, 0.95, 1.1)), M @ Vector((0.6, 1.1, 0.8)), 0.14, 8)      # tail curled round the plinth
    b.tube(M @ Vector((0.6, 1.1, 0.8)), M @ Vector((0.9, 0.4, 0.78)), 0.1, 8)

def hip_roof(b, cx, cy, z0, hw, hd, rise, ridge, up=0.45, pid=COPPER):
    """a curved-eave pagoda roof tier: eave rectangle (hw, hd) at z0 rising to a ridge of half-length `ridge`"""
    b.use(pid)
    rows = 5
    def pt(u, side, t):
        # t = 0 eave .. 1 ridge; u = -1..1 along the side; side 0 front(-y) 1 right 2 back 3 left
        k = t
        x_e, y_e = (u * hw, -hd) if side == 0 else (hw, u * hd) if side == 1 else (-u * hw, hd) if side == 2 else (-hw, -u * hd)
        x_r, y_r = (u * ridge, 0) if side in (0, 2) else ((ridge, 0) if side == 1 else (-ridge, 0))
        if side == 2: x_r = -u * ridge
        x = x_e + (x_r - x_e) * k; y = y_e + (y_r - y_e) * k
        curve = (1 - k) ** 2 * up * (abs(u) ** 3)                    # corners sweep up
        z = z0 + rise * (1 - (1 - k) ** 1.6) + curve
        return Vector((cx + x, cy + y, z))
    ctr = Vector((cx, cy, z0))
    def oriented(q, want):
        n = (q[1].co - q[0].co).cross(q[2].co - q[0].co)
        if n.dot(want(q)) < 0: q = q[::-1]
        b.face(q)
    for side in range(4):
        grid = [[b.v(pt(-1 + 2 * i / 6, side, j / rows)) for i in range(7)] for j in range(rows + 1)]
        for j in range(rows):
            for i in range(6): oriented([grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]], lambda q: Vector((0, 0, 1)))
        # underside (soffit), seen from below
        soff = [[b.v(pt(-1 + 2 * i / 6, side, j / rows) - Vector((0, 0, 0.12))) for i in range(7)] for j in range(2)]
        for i in range(6): oriented([soff[0][i], soff[0][i + 1], soff[1][i + 1], soff[1][i]], lambda q: Vector((0, 0, -1)))
        under = [b.v(pt(-1 + 2 * i / 6, side, 0) - Vector((0, 0, 0.25))) for i in range(7)]
        for i in range(6):
            q = [under[i + 1], under[i], grid[0][i], grid[0][i + 1]]
            oriented(q, lambda q: Vector(((q[0].co.x + q[1].co.x) * 0.5 - ctr.x, (q[0].co.y + q[1].co.y) * 0.5 - ctr.y, 0)))   # fascia board faces out
    b.use(GOLD); b.box((cx, cy, z0 + rise + 0.05), (ridge * 2 + 0.5, 0.25, 0.3))

def build_gate():
    new_scene("Xenozoo_gate")
    NAME = "zoo_gate"
    b = B()
    # two pillars with stepped bases and capitals
    for sx in (-1, 1):
        x = sx * 4.6
        b.use(STONE, 0); b.box((x, 0, 0.4), (2.8, 2.8, 0.8))
        b.use(RED); b.box((x, 0, 3.9), (2.2, 2.2, 6.2))
        b.use(GOLD)
        for z in (1.2, 6.6): b.box((x, 0, z), (2.35, 2.35, 0.22))
        for k in range(4):                                                     # carved panels
            a = k * math.pi / 2; n = Vector((math.cos(a), math.sin(a), 0))
            b.use(TRIM); b.box((x + n.x * 1.11, n.y * 1.11, 4.0), (0.05 if abs(n.x) > 0.5 else 1.3, 0.05 if abs(n.y) > 0.5 else 1.3, 3.6))
        b.use(STONE); b.box((x, 0, 7.15), (2.6, 2.6, 0.5))
    # lintel beams with gold band
    b.use(RED); b.box((0, 0, 7.6), (13.0, 1.6, 0.7))
    b.use(GOLD); b.box((0, -0.82, 7.6), (13.0, 0.06, 0.3)); b.box((0, 0.82, 7.6), (13.0, 0.06, 0.3))
    b.use(WOOD)
    for k in range(-6, 7): b.box((k * 1.0, 0, 8.05), (0.28, 2.6, 0.22))      # rafter ends
    # two-tier roof with upswept eaves
    hip_roof(b, 0, 0, 8.15, 8.0, 3.2, 1.6, 4.5)
    b.use(RED); b.box((0, 0, 10.15), (6.0, 1.4, 0.8))
    hip_roof(b, 0, 0, 10.5, 4.6, 2.2, 1.3, 2.2)
    b.use(GOLD)
    for sx in (-1, 1): b.lathe([(0.0, 0), (0.35, 0.2), (0.25, 0.6), (0.0, 1.0)], Matrix.Translation((sx * 2.3, 0, 11.75)), 10, False, False)
    # name board (blank: the zoo's title is up to whoever runs it)
    b.use(DGLASS); b.box((0, -0.85, 9.25), (3.6, 0.08, 0.9))
    b.use(GOLD); b.box((0, -0.86, 9.25), (3.8, 0.05, 1.05))
    # the guardians, facing the visitors
    for sx in (-1, 1): beast(b, Vector((sx * 4.6, -3.4, 0)), Vector((0, -1, 0)))
    obj = b.finish(NAME + "_mesh")
    bake_zoo(obj, NAME, 2048)
    root = link(bpy.data.objects.new(NAME, None)); obj.parent = root; obj.name = NAME + "_body"
    for sx in (-1, 1):
        box_col("col_pillar_%d" % sx, root, (sx * 4.6, 0, 3.7), (2.8, 2.8, 7.4))
        box_col("col_beast_%d" % sx, root, (sx * 4.6, -3.4, 1.8), (2.2, 2.8, 3.6))
    res = finish_export(NAME, root)
    res["preview"] = zoo_preview("gate", (12, -24, 4), (0, 0, 5.5), lens=30)
    return res

# ======================================================================== Great Aviary (London Zoo's Snowdon Aviary)
def build_aviary():
    new_scene("Xenozoo_aviary")
    NAME = "zoo_aviary"
    W, D = 25.0, 16.0                          # half extents
    b = B()
    # ground and kerb
    b.use(GRASS, 0); b.box((0, 0, 0.03), (W * 2, D * 2, 0.06))
    b.use(CONCRETE)
    for (c, s) in (((0, -D, 0.3), (W * 2 + 0.6, 0.6, 0.6)), ((0, D, 0.3), (W * 2 + 0.6, 0.6, 0.6)), ((-W, 0, 0.3), (0.6, D * 2, 0.6)), ((W, 0, 0.3), (0.6, D * 2, 0.6))):
        b.box(c, s)
    # tensegrity: two crossed tetrahedral frames whose struts never touch, held in tension by cables
    apex = [Vector((-10.5, 2.0, 19.0)), Vector((10.5, -2.0, 16.5))]
    anchors = []
    b.use(STEEL)
    for i, A in enumerate(apex):
        s = 1 if i == 0 else -1
        feet = [A + Vector((-8.5, -10.0, 0)), A + Vector((8.0, -9.0, 0)), A + Vector((-6.5, 11.0, 0)), A + Vector((7.5, 10.5, 0))]
        for k, f in enumerate(feet):
            f.z = 0.6; f.x = max(-W + 1, min(W - 1, f.x)); f.y = max(-D + 1, min(D - 1, f.y))
            top = A + Vector(((k % 2) * 1.6 - 0.8, (k // 2) * 1.6 - 0.8, -0.4 * k))     # strut ends offset: they don't meet
            b.tube(f, top, 0.22, 10)
            b.lathe([(0.45, 0.0), (0.45, 0.6), (0.0, 0.6)], Matrix.Translation(f - Vector((0, 0, 0.6))), 10)   # foot pad
            anchors.append(top)
        b.use(STEEL)
    # cables from strut ends to the kerb
    for t in anchors:
        for e in (Vector((t.x, -D, 0.6)), Vector((t.x, D, 0.6)), Vector((-W if t.x < 0 else W, t.y, 0.6))):
            b.tube(t, e, 0.04, 5)
    # Snowdon-style walkway through the cage: ramps up from both ends to a deck at 4 m
    b.use(WOOD)
    for sx in (-1, 1):
        b.box((sx * 17.0, 0, 2.1), (16.4, 2.6, 0.25), Matrix.Translation((sx * 17.0, 0, 2.1)) @ Matrix.Rotation(sx * math.atan2(3.8, 16.0), 4, 'Y') @ Matrix.Translation((-sx * 17.0, 0, -2.1)))
    b.box((0, 0, 4.0), (18.0, 2.6, 0.25))
    b.use(STEEL)
    for x in range(-24, 25, 3):
        z = 4.0 if abs(x) <= 9 else 4.0 - (abs(x) - 9) * 3.8 / 16.0
        for y in (-1.3, 1.3): b.tube(Vector((x, y, z)), Vector((x, y, z + 1.1)), 0.04, 5)
    for y in (-1.3, 1.3):
        b.tube(Vector((-25, y, 0.2 + 1.1)), Vector((-9, y, 4.0 + 1.1)), 0.05, 5); b.tube(Vector((-9, y, 5.1)), Vector((9, y, 5.1)), 0.05, 5)
        b.tube(Vector((9, y, 5.1)), Vector((25, y, 1.3)), 0.05, 5)
    for x in (-9, -3, 3, 9): b.tube(Vector((x, 0, 0.6)), Vector((x, 0, 3.9)), 0.15, 8)   # deck columns
    # perches
    b.use(WOOD)
    for (x, y, h) in ((-17, -9, 6), (-4, 10, 8), (6, -10, 5), (18, 8, 7), (-12, 8, 4)):
        b.tube(Vector((x, y, 0)), Vector((x, y, h)), 0.25, 8)
        b.tube(Vector((x - 2, y, h - 0.6)), Vector((x + 2.2, y + 0.5, h + 0.3)), 0.1, 6)
    obj = b.finish(NAME + "_mesh")
    bake_zoo(obj, NAME, 2048)
    root = link(bpy.data.objects.new(NAME, None)); obj.parent = root; obj.name = NAME + "_body"
    # the net: a tension surface hung from the strut ends, down to the kerb
    nx, ny = 34, 22
    bm = bmesh.new()
    heights = {}
    for j in range(ny + 1):
        for i in range(nx + 1):
            x = -W + 2 * W * i / nx; y = -D + 2 * D * j / ny
            edge = min(W - abs(x), D - abs(y))
            z = 0.6 + min(edge, 3.0) * 1.0
            for t in anchors: z = max(z, t.z - 0.3 - ((x - t.x) ** 2 + (y - t.y) ** 2) ** 0.5 * 0.72)
            if edge < 0.01: z = 0.6
            heights[(i, j)] = (x, y, z)
    for side in (0, 1):                                              # outside and inside faces need their own verts
        vs = {k: bm.verts.new(v) for k, v in heights.items()}
        for j in range(ny):
            for i in range(nx):
                q = (vs[(i, j)], vs[(i + 1, j)], vs[(i + 1, j + 1)], vs[(i, j + 1)])
                bm.faces.new(q if side == 0 else q[::-1])
    me = bpy.data.meshes.new(NAME + "_net"); bm.to_mesh(me); bm.free()
    net = link(bpy.data.objects.new(NAME + "_net", me)); net.parent = root
    translucent(net, "zoo_net", (0.12, 0.14, 0.13, 0.42))
    # colliders: deck and ramps (kerbals only), strut feet
    box_col("deck_bridge", root, (0, 0, 3.95), (18.0, 2.6, 0.3))
    for sx in (-1, 1):
        box_col("deck_ramp_%d" % sx, root, (sx * 17.0, 0, 2.05), (16.4, 2.6, 0.3),
                Matrix.Translation((sx * 17.0, 0, 2.05)) @ Matrix.Rotation(sx * math.atan2(3.8, 16.0), 4, 'Y') @ Matrix.Translation((-sx * 17.0, 0, -2.05)))
    res = finish_export(NAME, root)
    res["preview"] = zoo_preview("aviary", (40, -42, 18), (0, 0, 6), lens=30)
    res["preview_walk"] = zoo_preview("aviary_walk", (-20, 0, 5.8), (6, 1, 6.5), lens=22)
    return res

# ======================================================================== Desert Dome (Omaha's Henry Doorly Zoo)
def build_geodome():
    new_scene("Xenozoo_geodome")
    NAME = "zoo_geodome"
    R = 15.0; H = 13.0                         # radius, height (a slightly flattened hemisphere)
    ico = bmesh.new(); bmesh.ops.create_icosphere(ico, subdivisions=3, radius=1.0)
    ico.verts.ensure_lookup_table()
    pts = {}; edges = set(); tris = []
    for f in ico.faces:
        if min(v.co.z for v in f.verts) < -0.06: continue
        tris.append([v.index for v in f.verts])
        for e in f.edges:
            if min(v.co.z for v in e.verts) >= -0.06: edges.add(tuple(sorted(v.index for v in e.verts)))
    def P(i):
        c = ico.verts[i].co
        return Vector((c.x * R, c.y * R, max(0.0, c.z) * H + 1.0))
    b = B()
    b.use(CONCRETE, 0); b.lathe([(R + 0.6, 0.0), (R + 0.6, 1.0), (0.0, 1.0)], Matrix.Identity(4), 40, False, False)
    b.use(SAND); b.lathe([(R - 0.2, 1.02), (0.0, 1.02)], Matrix.Identity(4), 40, False, False)
    b.use(STEEL)
    for a, c in edges: b.tube(P(a), P(c), 0.09, 6)
    for i in set(i for e in edges for i in e):
        b.lathe([(0.0, -0.18), (0.2, -0.1), (0.2, 0.1), (0.0, 0.18)], Matrix.Translation(P(i)), 6, False, False)
    # airlock entrance on the front (-Y)
    b.use(CONCRETE); b.box((0, -R - 1.6, 1.8), (4.4, 3.6, 3.6))
    b.use(DGLASS); b.box((0, -R - 3.42, 1.6), (1.8, 0.06, 2.6))
    b.use(STEEL); b.box((0, -R - 3.44, 3.0), (2.0, 0.08, 0.2)); b.box((0, -R - 1.6, 3.65), (4.6, 3.8, 0.12))
    # dunes, rocks and cacti-like xeno-plants inside
    b.use(SAND)
    for (x, y, r, h) in ((-6, 4, 5, 1.6), (5, -3, 6, 1.2), (2, 8, 4, 2.0)):
        b.lathe([(r, 1.0), (r * 0.6, 1.0 + h * 0.6), (0.0, 1.0 + h)], Matrix.Translation((x, y, 0)), 16, False, False)
    b.use(STONE)
    for (x, y, s) in ((-9, -5, 1.6), (8, 6, 2.2), (-2, -9, 1.2)): b.box((x, y, 1.0 + s * 0.4), (s * 1.6, s, s * 0.9))
    b.use(GRASS)
    for (x, y, h) in ((-4, -2, 3.5), (6, 2, 2.6), (-8, 7, 3.0), (3, -7, 2.2)):
        b.tube(Vector((x, y, 1.0)), Vector((x, y, 1.0 + h)), 0.35, 10)
        b.tube(Vector((x, y, 1.0 + h * 0.5)), Vector((x + 0.9, y, 1.0 + h * 0.75)), 0.2, 8)
    obj = b.finish(NAME + "_mesh")
    bake_zoo(obj, NAME, 2048)
    root = link(bpy.data.objects.new(NAME, None)); obj.parent = root; obj.name = NAME + "_body"
    # glass panels: one translucent mesh
    bm = bmesh.new(); vmap = {}
    for side in (0, 1):
        vmap = {}
        for t in tris:
            vv = [vmap[i] if i in vmap else vmap.setdefault(i, bm.verts.new(P(i))) for i in t]
            n = (vv[1].co - vv[0].co).cross(vv[2].co - vv[0].co)
            outward = n.dot(Vector((vv[0].co.x, vv[0].co.y, vv[0].co.z - 1.0))) > 0
            if outward != (side == 0): vv = vv[::-1]
            try: bm.faces.new(vv)
            except ValueError: pass
    me = bpy.data.meshes.new(NAME + "_glass"); bm.to_mesh(me); bm.free()
    glass = link(bpy.data.objects.new(NAME + "_glass", me)); glass.parent = root
    translucent(glass, "zoo_domeglass", (0.78, 0.92, 0.95, 0.16))
    # colliders: the ring wall (with the airlock gap) and the airlock
    for k in range(20):
        a = (k + 0.5) / 20 * math.tau
        if abs(math.atan2(math.sin(a + math.pi / 2), math.cos(a + math.pi / 2))) < 0.25: continue   # the entrance (-Y)
        c = Vector((math.cos(a) * R, math.sin(a) * R, 0.5))
        box_col("col_wall_%d" % k, root, c, (R * math.tau / 20 + 0.3, 1.2, 1.0), Matrix.Translation(c) @ Matrix.Rotation(a + math.pi / 2, 4, 'Z') @ Matrix.Translation(-c))
    res = finish_export(NAME, root)
    res["preview"] = zoo_preview("geodome", (30, -34, 12), (0, 0, 6), lens=32)
    res["preview_in"] = zoo_preview("geodome_inside", (0, -12, 2.6), (0, 4, 5), lens=20)
    return res

# ======================================================================== Night House (Bronx World of Darkness / Night Safari)
def build_nighthouse():
    new_scene("Xenozoo_nighthouse")
    NAME = "zoo_nighthouse"
    W, D, H = 20.0, 8.0, 6.0               # half width (x), half depth (y), wall height
    T = 0.5                                # wall thickness
    GY = -4.0                              # the glass line: corridor in front (y < GY), three bays behind
    b = B()
    # floor: corridor and bays (render only: the plateau is the real floor)
    b.use(FLOOR, 0); b.box((0, (-D + GY) * 0.5, 0.03), (W * 2 - T, GY + D - T * 0.5, 0.06))
    b.use(SAND); b.box((0, (GY + D) * 0.5, 0.03), (W * 2 - T, D - GY - T * 0.5, 0.06))
    # outer walls (dark basalt), a doorway at the corridor in the west wall
    b.use(BASALT)
    b.box((0, -D, H * 0.5), (W * 2 + T, T, H)); b.box((0, D, H * 0.5), (W * 2 + T, T, H)); b.box((W, 0, H * 0.5), (T, D * 2, H))
    door0, door1 = -7.6, -4.4
    b.box((-W, (door1 + D) * 0.5, H * 0.5), (T, D - door1, H)); b.box((-W, (door0 - D) * 0.5, H * 0.5), (T, door0 + D, H))
    b.box((-W, (door0 + door1) * 0.5, (3.0 + H) * 0.5), (T, door1 - door0, H - 3.0))
    # entrance canopy and a crescent moon over the door
    b.use(STEEL); b.box((-W - 1.2, (door0 + door1) * 0.5, 3.2), (2.4, 4.4, 0.15))
    b.use(GOLD); b.lathe([(0.55, -0.06), (0.75, -0.06), (0.75, 0.06), (0.55, 0.06), (0.55, -0.06)],
                         Matrix.Translation((-W - 0.28, (door0 + door1) * 0.5, 4.5)) @ Matrix.Rotation(math.pi / 2, 4, 'Y') @ Matrix.Rotation(-0.6, 4, 'Z'), 16, False, False, 0.0, math.pi * 1.2)
    # roof slab with a turf mound (earth-sheltered)
    b.use(CONCRETE); b.box((0, 0, H + 0.25), (W * 2 + T, D * 2 + T, 0.5))
    b.use(GRASS)
    b.lathe([(1.0, 0.0), (0.92, 0.55), (0.7, 0.95), (0.0, 1.1)], Matrix.Translation((0, 0, H + 0.5)) @ Matrix.Diagonal((W + 0.2, D + 0.2, 1.6, 1)), 24, False, False)
    # bay dividers and the glass frame
    b.use(BASALT)
    for x in (-6.65, 6.65): b.box((x, (GY + D) * 0.5, H * 0.5), (0.4, D - GY, H))
    b.use(STEEL)
    for x in (-19.75, -13.3, -6.65, 0.0, 6.65, 13.3, 19.75): b.box((x, GY, H * 0.5 - 0.5), (0.12, 0.12, H - 1.0))
    b.box((0, GY, H - 1.0), (W * 2, 0.3, 0.2)); b.box((0, GY, 0.15), (W * 2, 0.3, 0.3))
    # moonlight: strips along the corridor floor and lamps over each bay
    b.use(MOON)
    b.box((0, -D + T * 0.5 + 0.05, 0.12), (W * 2 - 1, 0.06, 0.06)); b.box((0, GY - 0.2, 0.32), (W * 2 - 1, 0.04, 0.04))
    for x in (-13.3, 0.0, 13.3): b.lathe([(0.0, 0.0), (0.9, 0.0), (0.7, 0.12), (0.0, 0.14)], Matrix.Translation((x, 2.0, H - 0.05)) @ Matrix.Rotation(math.pi, 4, 'X'), 16)
    # bay furniture: rocks, a fallen log, glowing fungus, a hollow tree
    for x in (-13.3, 0.0, 13.3):
        b.use(STONE); b.box((x - 3.0, 5.5, 0.6), (2.6, 1.8, 1.2)); b.box((x + 3.5, 6.2, 0.9), (2.0, 1.4, 1.8))
        b.use(WOOD); b.tube(Vector((x - 4.5, 1.5, 0.35)), Vector((x + 2.5, 3.5, 0.6)), 0.35, 10)
        b.tube(Vector((x + 4.5, 2.0, 0.0)), Vector((x + 4.5, 2.0, 4.2)), 0.55, 10)
        b.use(FUNGUS)
        for k in range(5):
            fx, fy = x - 3.6 + k * 0.4, 4.4 + (k % 2) * 0.25
            b.lathe([(0.0, 0.0), (0.05, 0.0), (0.05, 0.12), (0.18, 0.14), (0.0, 0.2)], Matrix.Translation((fx, fy, 0.06)), 10)
    obj = b.finish(NAME + "_mesh")
    bake_zoo(obj, NAME, 2048)
    root = link(bpy.data.objects.new(NAME, None)); obj.parent = root; obj.name = NAME + "_body"
    # the viewing glass
    bm = bmesh.new()
    for side in (0, 1):
        vv = [bm.verts.new(v) for v in ((-W + 0.25, GY, 0.3), (W - 0.25, GY, 0.3), (W - 0.25, GY, H - 1.1), (-W + 0.25, GY, H - 1.1))]
        bm.faces.new(vv if side == 0 else vv[::-1])
    me = bpy.data.meshes.new(NAME + "_glass"); bm.to_mesh(me); bm.free()
    gl = link(bpy.data.objects.new(NAME + "_glass", me)); gl.parent = root
    translucent(gl, "zoo_nightglass", (0.35, 0.45, 0.65, 0.18))
    # colliders: walls (the doorway stays open), glass, dividers, roof
    box_col("col_south", root, (0, -D, H * 0.5), (W * 2 + T, T, H)); box_col("col_north", root, (0, D, H * 0.5), (W * 2 + T, T, H))
    box_col("col_east", root, (W, 0, H * 0.5), (T, D * 2, H))
    box_col("col_west_a", root, (-W, (door1 + D) * 0.5, H * 0.5), (T, D - door1, H)); box_col("col_west_b", root, (-W, (door0 - D) * 0.5, H * 0.5), (T, door0 + D, H))
    box_col("col_west_c", root, (-W, (door0 + door1) * 0.5, (3.0 + H) * 0.5), (T, door1 - door0, H - 3.0))
    box_col("col_glass", root, (0, GY, H * 0.5), (W * 2, 0.2, H))
    for x in (-6.65, 6.65): box_col("col_divider_%d" % int(x), root, (x, (GY + D) * 0.5, H * 0.5), (0.4, D - GY, H))
    box_col("col_roof", root, (0, 0, H + 0.25), (W * 2 + T, D * 2 + T, 0.5))
    res = finish_export(NAME, root)
    res["preview"] = zoo_preview("nighthouse", (-36, -30, 14), (0, 0, 3), lens=30)
    res["preview_in"] = zoo_preview("nighthouse_inside", (-17, -6.2, 1.7), (-4, 1, 1.6), lens=20)
    return res

if MODEL in ("nighthouse", "all"): results["nighthouse"] = build_nighthouse()
if MODEL in ("pavilion", "all"): results["pavilion"] = build_pavilion()
if MODEL in ("gate", "all"): results["gate"] = build_gate()
if MODEL in ("aviary", "all"): results["aviary"] = build_aviary()
if MODEL in ("geodome", "all"): results["geodome"] = build_geodome()
result = results
