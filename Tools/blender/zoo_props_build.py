# Xenobiology — Xenozoo street furniture (Round 5). Set PROP = "lamp" | "bench" | "bin" | "kiosk" | "fountain" | "all"
# before exec'ing this file inside Blender. Output: GameData/Xenobiology/Zoo/Models/zoo_<prop>.mu (+ baked textures).
# Frame: Blender Z up, -Y = the front (Unity -Z). Origin on the ground. Units: metres.
# The kiosk carries an empty "panelAnchor" at the centre of its display; the plugin builds the panel itself there.
import bpy, bmesh, os, math
from mathutils import Vector, Matrix
TOOLS = os.path.join(r"C:\Program Files (x86)\Steam\steamapps\common\Kerbal Space Program\GameData\Xenobiology\Tools\blender")
_prop = globals().get("PROP", "all")
MODEL = "none"
exec(open(os.path.join(TOOLS, "zoo_build.py"), encoding="utf-8").read(), globals())   # palette, bake_zoo, helpers (builds nothing)
PROP = _prop
LAMP, IRON, WATERC = 16, 17, 18

def props_nodes(N):
    col, glow = zoo_nodes(N)
    iron = N.ramp(N.noise(2.0, 4), [(0.3, (0.07, 0.10, 0.09)), (0.7, (0.12, 0.16, 0.14))])
    water = N.ramp(N.noise(1.0, 4), [(0.3, (0.10, 0.28, 0.32)), (0.7, (0.18, 0.40, 0.44))])
    col = N.mix(col, iron, N.is_part(IRON)); col = N.mix(col, water, N.is_part(WATERC))
    col = N.mix(col, (1.0, 0.86, 0.55), N.is_part(LAMP))
    glow = N.mix(glow, (1.0, 0.8, 0.45), N.is_part(LAMP))
    glow = N.mix(glow, (0.03, 0.08, 0.09), N.is_part(WATERC))
    return col, glow

def bake_prop(obj, name, res=512):
    hard_normals(obj, 30)
    uv_unwrap(obj, margin=0.006)
    bake_and_material(obj, name, OUT, props_nodes, res=res, glow_res=128)

def finish_prop(b, NAME, res=512, cols=()):
    obj = b.finish(NAME + "_mesh")
    bake_prop(obj, NAME, res)
    root = link(bpy.data.objects.new(NAME, None)); obj.parent = root; obj.name = NAME + "_body"
    for c in cols: c(root)
    return root

def prev(name, cam, tgt, lens=40):
    return zoo_preview(name, cam, tgt, lens=lens, size=40.0)

R8 = Matrix.Rotation(math.pi / 8, 4, 'Z')
results = {}

def build_lamp():
    new_scene("Xenozoo_lamp"); NAME = "zoo_lamp"
    b = B(); b.use(IRON)
    b.lathe([(0.0, 0.0), (0.2, 0.0), (0.2, 0.08), (0.15, 0.14), (0.15, 0.36), (0.11, 0.44), (0.09, 0.6), (0.0, 0.6)], Matrix.Identity(4), 12)
    for i in range(8):   # fluting on the base
        a = i * math.tau / 8
        b.box((math.cos(a) * 0.15, math.sin(a) * 0.15, 0.25), (0.03, 0.03, 0.22))
    b.lathe([(0.055, 0.6), (0.045, 3.4), (0.0, 3.4)], Matrix.Identity(4), 10, False, False)
    b.lathe([(0.0, 3.38), (0.12, 3.4), (0.12, 3.46), (0.07, 3.52), (0.0, 3.52)], Matrix.Identity(4), 10)
    for i in range(4):   # scroll brackets
        a = i * math.tau / 4
        d = Vector((math.cos(a), math.sin(a), 0))
        b.tube(Vector((0, 0, 3.0)) + d * 0.05, Vector((0, 0, 3.42)) + d * 0.2, 0.018, 6)
    # lantern: tapered glass box with iron corners, a hipped cap and a finial
    b.use(LAMP); b.lathe([(0.13, 3.52), (0.2, 4.02), (0.0, 4.02)], R8 @ Matrix.Rotation(math.pi / 8, 4, 'Z'), 4, True, False)
    b.use(IRON)
    for i in range(4):
        a = math.pi / 4 + i * math.tau / 4
        b.tube(Vector((math.cos(a) * 0.185, math.sin(a) * 0.185, 3.52)), Vector((math.cos(a) * 0.285, math.sin(a) * 0.285, 4.02)), 0.018, 6)
    b.lathe([(0.0, 4.02), (0.32, 4.02), (0.3, 4.07), (0.12, 4.25), (0.04, 4.32), (0.04, 4.42), (0.07, 4.47), (0.0, 4.52)], R8 @ Matrix.Rotation(math.pi / 8, 4, 'Z'), 4)
    finish_prop(b, NAME, 256)
    return finish_export(NAME, bpy.data.objects[NAME])

def build_bench():
    new_scene("Xenozoo_bench"); NAME = "zoo_bench"
    b = B()
    b.use(IRON)
    for x in (-0.82, 0.82):   # cast-iron ends: front leg, back leg rising into the back support, arm rest
        b.tube(Vector((x, -0.22, 0.0)), Vector((x, -0.2, 0.44)), 0.03, 8)
        b.tube(Vector((x, 0.2, 0.0)), Vector((x, 0.16, 0.44)), 0.03, 8)
        b.tube(Vector((x, 0.16, 0.44)), Vector((x, 0.26, 0.92)), 0.028, 8)
        b.tube(Vector((x, -0.24, 0.44)), Vector((x, 0.2, 0.44)), 0.025, 6)
        b.tube(Vector((x, -0.26, 0.64)), Vector((x, 0.18, 0.66)), 0.03, 8)
        b.tube(Vector((x, -0.26, 0.64)), Vector((x, -0.2, 0.44)), 0.025, 6)
        b.lathe([(0.0, 0.0), (0.05, 0.0), (0.05, 0.02), (0.0, 0.02)], Matrix.Translation((x, -0.22, 0)), 8)
    b.use(WOOD)
    for i in range(5): b.box((0, -0.24 + i * 0.1, 0.46), (1.8, 0.075, 0.035))
    for i in range(3):
        M = Matrix.Translation((0, 0.2 + i * 0.022, 0.6 + i * 0.12)) @ Matrix.Rotation(-0.2, 4, 'X')
        b.box((0, 0, 0), (1.8, 0.03, 0.09), M)
    finish_prop(b, NAME, 256)
    return finish_export(NAME, bpy.data.objects[NAME])

def build_bin():
    new_scene("Xenozoo_bin"); NAME = "zoo_bin"
    b = B(); b.use(IRON)
    b.lathe([(0.0, 0.0), (0.2, 0.0), (0.24, 0.06), (0.24, 0.8), (0.27, 0.82), (0.27, 0.86), (0.0, 0.86)], Matrix.Identity(4), 16)
    b.use(GOLD)
    for z in (0.2, 0.62): b.lathe([(0.245, z), (0.245, z + 0.04)], Matrix.Identity(4), 16, False, False)
    b.use(IRON); b.lathe([(0.0, 0.86), (0.22, 0.86), (0.1, 0.98), (0.0, 1.0)], Matrix.Identity(4), 16)
    finish_prop(b, NAME, 128)
    return finish_export(NAME, bpy.data.objects[NAME])

def build_kiosk():
    """Interpretive panel housing: a stone plinth, oak posts, a lintel with a lamp bar, and a copper gable roof.
    The panel itself (1.6 x 1.0 m, tilted back 12 degrees, centred on panelAnchor) is built by the plugin."""
    new_scene("Xenozoo_kiosk"); NAME = "zoo_kiosk"
    b = B()
    b.use(STONE); b.box((0, 0.05, 0.3), (2.0, 0.55, 0.6))
    b.use(TRIM); b.box((0, 0.05, 0.63), (2.12, 0.64, 0.06)); b.box((0, 0.05, 0.03), (2.1, 0.62, 0.06))
    b.use(GOLD); b.box((0, -0.23, 0.42), (1.6, 0.02, 0.06))
    b.use(WOOD)
    for x in (-0.94, 0.94):
        b.box((x, 0.14, 1.5), (0.15, 0.15, 1.75))
        b.box((x, 0.14, 0.7), (0.22, 0.22, 0.12))
        for z in (1.0, 2.0):   # braces
            b.tube(Vector((x, 0.14, z)), Vector((x * 0.82, 0.14, z + 0.18)), 0.035, 6)
    b.box((0, 0.14, 2.42), (2.1, 0.16, 0.14))
    b.use(LAMP); b.box((0, -0.06, 2.33), (1.7, 0.05, 0.04))
    b.use(COPPER)
    for s in (-1, 1):
        M = Matrix.Translation((0, 0.14 + s * 0.32, 2.66)) @ Matrix.Rotation(s * -0.5, 4, 'X')
        b.box((0, 0, 0), (2.36, 0.78, 0.06), M)
    b.use(GOLD); b.box((0, 0.14, 2.86), (2.4, 0.08, 0.08))
    for x in (-1.2, 1.2): b.lathe([(0.0, 0.0), (0.06, 0.0), (0.0, 0.18)], Matrix.Translation((x, 0.14, 2.86)), 8)
    def extras(root):
        a = empty("panelAnchor", root, (0, 0.06, 1.5))
    finish_prop(b, NAME, 512, (extras,))
    res = finish_export(NAME, bpy.data.objects[NAME])
    res["preview"] = prev("kiosk", (2.4, -4.2, 2.0), (0, 0, 1.5))
    return res

def build_fountain():
    """A Victorian tiered fountain: an octagonal stone basin with a moulded lip, a pedestal, two bowls and a gilt
    finial (the plugin adds the moving water jets). Basin radius 3 m."""
    new_scene("Xenozoo_fountain"); NAME = "zoo_fountain"
    b = B()
    b.use(STONE); b.lathe([(3.0, 0.0), (3.0, 0.55), (0.0, 0.55)], R8, 8, False, False)
    b.lathe([(2.65, 0.55), (2.65, 0.15), (0.0, 0.15)], R8, 8, False, True)
    b.use(TRIM); b.lathe([(2.6, 0.55), (3.1, 0.55), (3.15, 0.62), (3.1, 0.68), (2.6, 0.68), (2.6, 0.55)], R8, 8, False, False)
    b.use(WATERC); b.lathe([(2.64, 0.3), (2.64, 0.48), (0.0, 0.48)], R8, 8, False, False)
    b.use(STONE)
    b.lathe([(0.0, 0.15), (0.55, 0.15), (0.45, 0.35), (0.3, 0.5), (0.24, 1.2), (0.34, 1.35), (0.0, 1.35)], Matrix.Identity(4), 16)
    b.use(TRIM); b.lathe([(0.3, 1.35), (1.1, 1.45), (1.2, 1.58), (1.0, 1.6), (0.0, 1.6)], Matrix.Identity(4), 24)
    b.use(WATERC); b.lathe([(1.04, 1.5), (1.04, 1.585), (0.0, 1.585)], Matrix.Identity(4), 24, False, False)
    b.use(STONE); b.lathe([(0.0, 1.6), (0.16, 1.6), (0.12, 2.1), (0.2, 2.2), (0.0, 2.2)], Matrix.Identity(4), 12)
    b.use(TRIM); b.lathe([(0.18, 2.2), (0.55, 2.26), (0.6, 2.34), (0.0, 2.36)], Matrix.Identity(4), 16)
    b.use(GOLD); b.lathe([(0.0, 2.36), (0.08, 2.36), (0.12, 2.5), (0.06, 2.62), (0.03, 2.75), (0.0, 2.8)], Matrix.Identity(4), 10)
    def cols(root):
        convex_collider("col_basin", root, lambda bb: bb.lathe([(3.1, 0.0), (3.1, 0.7), (0.0, 0.7)], R8, 8, True, True))
        convex_collider("col_column", root, lambda bb: bb.lathe([(0.5, 0.0), (0.5, 2.4), (0.0, 2.4)], Matrix.Identity(4), 8, True, True))
    finish_prop(b, NAME, 512, (cols,))
    res = finish_export(NAME, bpy.data.objects[NAME])
    res["preview"] = prev("fountain", (6.5, -7.5, 4.5), (0, 0, 1.0))
    return res

for nm, fn in (("lamp", build_lamp), ("bench", build_bench), ("bin", build_bin), ("kiosk", build_kiosk), ("fountain", build_fountain)):
    if PROP in (nm, "all"):
        try: results[nm] = fn()
        except Exception as e:
            import traceback; results[nm] = {"error": traceback.format_exc()[-1500:]}
result = results
