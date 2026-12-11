# Xenobiology — capture kit part models (Xenozoo Phase Z3): Tranquilizer Launcher, Bait Dispenser, CO-Z/A Aqua-Tank.
# Set CPART = "tranq" | "bait" | "aqua" | "all" before exec'ing inside Blender. Conventions as parts_build.py:
# Blender Z = Unity Y (along the vessel), Y = Unity Z. Radial parts mount on their -Y face at Y = 0; stack parts span Z = +-h/2.
import bpy, bmesh, os, math
from mathutils import Vector, Matrix
TOOLS = os.path.join(r"C:\Program Files (x86)\Steam\steamapps\common\Kerbal Space Program\GameData\Xenobiology\Tools\blender")
_cpart = globals().get("CPART", "all")
PART = "none"
exec(open(os.path.join(TOOLS, "parts_build.py"), encoding="utf-8").read(), globals())
CPART = _cpart
results = {}
def want(k): return CPART == "all" or CPART == k or (isinstance(CPART, (list, tuple)) and k in CPART)

# ======================================================================== Tranquilizer Launcher (radial pan/tilt turret)
def build_tranq():
    new_scene("XenoPart_tranq")
    NAME = "xeno_tranq"; OUT = os.path.join(XENO_DIR, "Parts", "TranqLauncher")
    b = B()
    Y = axis_m((0, 0, 0), (0, 1, 0))
    # base (grp 0)
    b.use(DARK, 0); b.box((0, 0.015, 0), (0.28, 0.03, 0.34))
    b.use(SHELL); b.lathe([(0.12, 0.03), (0.11, 0.06), (0.08, 0.08), (0.075, 0.13)], Y, 24, cap1=False)
    b.use(HAZARD); b.lathe([(0.0805, 0.085), (0.0805, 0.11)], Y, 24, False, False)
    # pan (grp 1): turntable + fork, pivot (0, 0.13, 0)
    b.use(DARK, 1); b.lathe([(0.0, 0.13), (0.09, 0.13), (0.09, 0.15), (0.0, 0.15)], Y, 24)
    b.use(SHELL); b.box((0, 0.165, 0), (0.22, 0.03, 0.09))
    for sx in (-1, 1): b.box((sx * 0.1, 0.23, 0), (0.024, 0.12, 0.07))
    # tilt (grp 2): receiver, barrel along +Z (Unity +Y), scope, gas bottle; pivot (0, 0.27, 0)
    b.use(SHELL, 2); b.box((0, 0.27, -0.02), (0.15, 0.09, 0.22))
    b.use(DARK)
    for sx in (-1, 1): b.lathe([(0.02, 0), (0.02, 0.03), (0.0, 0.03)], axis_m((sx * 0.075, 0.27, 0), (sx, 0, 0)), 12)
    Bz = axis_m((0, 0.27, 0.09), (0, 0, 1))
    b.lathe([(0.0, 0.0), (0.028, 0.0), (0.024, 0.02), (0.022, 0.38), (0.028, 0.40), (0.028, 0.44), (0.016, 0.44), (0.016, 0.42)], Bz, 20, cap1=False)
    b.use(HAZARD); b.lathe([(0.0225, 0.30), (0.0225, 0.33)], Bz, 20, False, False)
    b.use(DARK); S = axis_m((0, 0.335, -0.02), (0, 0, 1))
    b.lathe([(0.0, -0.06), (0.02, -0.06), (0.02, 0.12), (0.026, 0.14), (0.026, 0.17), (0.0, 0.17)], S, 16)
    b.use(GLASS); b.lathe([(0.0, 0.171), (0.022, 0.171)], S, 16, False, False)
    b.box((0, 0.335, -0.083), (0.03, 0.03, 0.004))
    b.use(SHELL); b.lathe([(0.0, 0), (0.03, 0.01), (0.03, 0.13), (0.015, 0.15), (0.0, 0.152)], axis_m((0.09, 0.25, -0.09), (0, 0, 1)), 16)   # CO2 bottle
    b.use(LED); b.box((-0.05, 0.316, -0.131), (0.014, 0.014, 0.004))
    b.use(DARK); b.box((0, 0.27, -0.135), (0.11, 0.07, 0.01))
    obj = b.finish(NAME + "_mesh")
    bake_obj(obj, NAME, OUT, 512, 2.0)
    root = link(bpy.data.objects.new(NAME, None))
    pan = empty("pan", root, (0, 0.13, 0)); tilt = empty("tilt", pan, (0, 0.14, 0))
    empty("muzzle", tilt, (0, 0, 0.55))
    split_groups(obj, {0: ("tranq_base", root, (0, 0, 0)), 1: ("tranq_fork", pan, (0, 0.13, 0)), 2: ("tranq_head", tilt, (0, 0.27, 0))})
    convex_collider("tranq_collider", root, lambda c: c.box((0, 0.17, 0.05), (0.3, 0.34, 0.5)))
    res = export_mu(NAME, os.path.join(OUT, NAME + ".mu"))
    tilt.rotation_euler = (math.radians(-20), 0, 0); pan.rotation_euler = (0, math.radians(30), 0)
    res["preview"] = preview("tranq", root, (0.8, 0.9, 0.65), (0, 0.2, 0.12))
    tilt.rotation_euler = (0, 0, 0); pan.rotation_euler = (0, 0, 0)
    return res

# ======================================================================== Bait Dispenser (radial hopper)
def build_bait():
    new_scene("XenoPart_bait")
    NAME = "xeno_bait"; OUT = os.path.join(XENO_DIR, "Parts", "BaitDispenser")
    b = B()
    # mounting plate and hopper body (grp 0): a box 0.36 wide, 0.3 deep (out of the hull), 0.46 tall
    b.use(DARK, 0); b.box((0, 0.012, 0), (0.34, 0.024, 0.44))
    b.use(SHELL); b.box((0, 0.17, 0.04), (0.36, 0.30, 0.34))
    # tapered funnel toward -Z (Unity -Y, down the vessel) and the chute
    b.lathe([(0.0, 0.0), (0.12, 0.0), (0.05, 0.1), (0.035, 0.16)], axis_m((0, 0.17, -0.13), (0, 0, -1)), 16, cap1=False)
    b.use(DARK); b.lathe([(0.035, 0.0), (0.035, 0.1), (0.045, 0.12), (0.045, 0.14), (0.035, 0.14)], axis_m((0, 0.17, -0.29), (0, 0, -1)), 16, False, False)
    b.use(HAZARD); b.box((0, 0.321, 0.04), (0.36, 0.004, 0.06))
    b.use(GLASS); b.box((0, 0.322, 0.13), (0.22, 0.004, 0.08))                    # level window
    b.use(GEL); b.box((0, 0.3215, 0.11), (0.2, 0.003, 0.03))                      # bait level
    b.use(LED); b.box((0.14, 0.322, 0.13), (0.016, 0.004, 0.016))
    b.use(DARK); b.box((0, 0.17, 0.215), (0.36, 0.3, 0.012))
    for sx in (-1, 1): b.box((sx * 0.12, 0.04, 0.22), (0.05, 0.02, 0.03))          # hinge blocks at the back
    # lid (grp 1), hinged at the back top edge: pivot (0, 0.04, 0.225)
    b.use(SHELL, 1); b.box((0, 0.175, 0.235), (0.37, 0.29, 0.02))
    b.use(DARK); b.box((0, 0.31, 0.25), (0.08, 0.02, 0.012))
    obj = b.finish(NAME + "_mesh")
    bake_obj(obj, NAME, OUT, 512, 2.0)
    root = link(bpy.data.objects.new(NAME, None))
    lid = empty("lid", root, (0, 0.04, 0.225))
    split_groups(obj, {0: ("bait_body", root, (0, 0, 0)), 1: ("bait_lid", lid, (0, 0.04, 0.225))})
    convex_collider("bait_collider", root, lambda c: c.box((0, 0.17, 0.0), (0.37, 0.32, 0.52)))
    res = export_mu(NAME, os.path.join(OUT, NAME + ".mu"))
    lid.rotation_euler = (math.radians(60), 0, 0)
    res["preview"] = preview("bait", root, (0.75, 0.95, 0.5), (0, 0.15, 0.02))
    lid.rotation_euler = (0, 0, 0)
    return res

# ======================================================================== CO-Z/A Aqua-Tank (1.25 m stack, 1.2 m tall)
def build_aqua():
    new_scene("XenoPart_aqua")
    NAME = "xeno_coz_aqua"; OUT = os.path.join(XENO_DIR, "Parts", "COZAqua")
    b = B(); I = Matrix.Identity(4); R = 0.6; Hh = 0.6
    b.use(DARK, 0); b.lathe([(0.0, -Hh), (0.6, -Hh), (0.625, -Hh + 0.02), (0.625, -Hh + 0.08), (0.605, -Hh + 0.09)], I, 48, cap1=False)
    b.lathe([(0.605, Hh - 0.09), (0.625, Hh - 0.08), (0.625, Hh - 0.02), (0.6, Hh), (0.0, Hh)], I, 48, cap0=False)
    b.use(SHELL); b.lathe([(0.605, -Hh + 0.09), (R, -Hh + 0.1), (R, -0.42), (0.605, -0.41)], I, 48, False, False)
    b.lathe([(0.605, 0.41), (R, 0.42), (R, Hh - 0.1), (0.605, Hh - 0.09)], I, 48, False, False)
    b.use(HAZARD); b.lathe([(0.603, 0.43), (0.603, 0.47)], I, 48, False, False); b.lathe([(0.603, -0.47), (0.603, -0.43)], I, 48, False, False)
    # the water band: a full ring of glass with blue water behind it, four frame ribs
    b.use(GEL); b.lathe([(R - 0.004, -0.41), (R - 0.004, 0.41)], I, 48, False, False)
    b.use(DARK)
    for k in range(4):
        a = math.radians(45 + 90 * k)
        b.box((math.cos(a) * (R + 0.008), math.sin(a) * (R + 0.008), 0), (0.05, 0.05, 0.84), Matrix.Translation((math.cos(a) * (R + 0.008), math.sin(a) * (R + 0.008), 0)) @ Matrix.Rotation(a, 4, 'Z') @ Matrix.Translation((-math.cos(a) * (R + 0.008), -math.sin(a) * (R + 0.008), 0)))
    for z in (-0.41, 0.41): b.lathe([(R - 0.01, z - 0.012), (R + 0.02, z - 0.012), (R + 0.02, z + 0.012), (R - 0.01, z + 0.012)], I, 48, False, False)
    # intake scoops and filter canisters on the top band
    for k in range(3):
        a = math.radians(120 * k + 30); d = Vector((math.cos(a), math.sin(a), 0))
        b.use(DARK); b.lathe([(0.0, 0.0), (0.05, 0.0), (0.05, 0.12), (0.035, 0.14), (0.0, 0.14)], axis_m(d * (R + 0.04) + Vector((0, 0, 0.47)), (0, 0, -1)), 12)
        b.use(SHELL); b.box(d * (R + 0.02) + Vector((0, 0, 0.5)), (0.06, 0.06, 0.06))
    b.use(LED)
    for k in range(3): b.box((R + 0.022, -0.05 + k * 0.05, 0.5), (0.006, 0.025, 0.02))
    obj = b.finish(NAME + "_mesh")
    # water: re-use the GEL slot with a blue palette
    def aqua_nodes(scale):
        base = part_nodes(scale)
        def build(N):
            col, glow = base(N)
            water = N.ramp(N.m('ADD', N.m('MULTIPLY', N.voronoi(5.0, 'F1'), 0.6), N.m('MULTIPLY', N.noise(3.0, 3), 0.4)),
                           [(0.0, (0.55, 0.85, 0.95)), (0.4, (0.15, 0.5, 0.75)), (0.9, (0.03, 0.18, 0.35))])
            col = N.mix(col, water, N.is_part(GEL))
            glow = N.mix(glow, N.mul(water, 0.35), N.is_part(GEL))
            return col, glow
        return build
    hard_normals(obj); uv_unwrap(obj, margin=0.02)
    bake_and_material(obj, NAME, OUT, aqua_nodes(1.0), res=1024, glow_res=512)
    root = link(bpy.data.objects.new(NAME, None))
    split_groups(obj, {0: ("aqua_body", root, (0, 0, 0))})
    convex_collider("aqua_collider", root, lambda c: c.lathe([(0.625, -Hh), (0.625, Hh)], Matrix.Identity(4), 20))
    for nm, z in (("node_top", Hh), ("node_bottom", -Hh)): empty(nm, root, (0, 0, z))
    res = export_mu(NAME, os.path.join(OUT, NAME + ".mu"))
    res["preview"] = preview("aqua", root, (2.3, -1.6, 1.0), (0, 0, 0), lens=45)
    return res

# ======================================================================== Net Launcher (radial pan/tilt mortar)
def build_net():
    new_scene("XenoPart_net")
    NAME = "xeno_netgun"; OUT = os.path.join(XENO_DIR, "Parts", "NetLauncher")
    b = B()
    Y = axis_m((0, 0, 0), (0, 1, 0))
    b.use(DARK, 0); b.box((0, 0.015, 0), (0.30, 0.03, 0.36))
    b.use(SHELL); b.lathe([(0.13, 0.03), (0.12, 0.06), (0.09, 0.08), (0.085, 0.13)], Y, 24, cap1=False)
    b.use(HAZARD); b.lathe([(0.0905, 0.085), (0.0905, 0.11)], Y, 24, False, False)
    b.use(DARK, 1); b.lathe([(0.0, 0.13), (0.1, 0.13), (0.1, 0.15), (0.0, 0.15)], Y, 24)
    b.use(SHELL); b.box((0, 0.165, 0), (0.26, 0.03, 0.1))
    for sx in (-1, 1): b.box((sx * 0.118, 0.24, 0), (0.026, 0.13, 0.08))
    # tilt (grp 2): the mortar tube along +Z, pivot (0, 0.28, 0)
    M = axis_m((0, 0.28, -0.12), (0, 0, 1))
    b.use(SHELL, 2); b.lathe([(0.0, 0.0), (0.07, 0.0), (0.075, 0.05), (0.075, 0.30)], M, 24, cap1=False)
    b.use(DARK); b.lathe([(0.075, 0.30), (0.1, 0.33), (0.1, 0.40), (0.088, 0.40), (0.088, 0.31)], M, 24, False, False)
    b.use(GEL); b.lathe([(0.088, 0.36), (0.0, 0.34)], M, 24, False, False)                      # the packed net
    b.use(DARK)
    for k in range(4):
        a = k * math.tau / 4 + math.pi / 4
        c = Vector((math.cos(a) * 0.1, 0.28 + math.sin(a) * 0.1, 0.27))
        b.lathe([(0.0, 0.0), (0.022, 0.0), (0.022, 0.05), (0.0, 0.06)], axis_m(c, (0, 0, 1)), 10)   # weights
    b.use(HAZARD); b.lathe([(0.0755, 0.12), (0.0755, 0.16)], M, 24, False, False)
    for sx in (-1, 1): b.use(DARK); b.lathe([(0.022, 0), (0.022, 0.03), (0.0, 0.03)], axis_m((sx * 0.08, 0.28, 0), (sx, 0, 0)), 12)
    obj = b.finish(NAME + "_mesh")
    bake_obj(obj, NAME, OUT, 512, 2.0)
    root = link(bpy.data.objects.new(NAME, None))
    pan = empty("pan", root, (0, 0.13, 0)); tilt = empty("tilt", pan, (0, 0.15, 0))
    empty("muzzle", tilt, (0, 0, 0.30))
    split_groups(obj, {0: ("net_base", root, (0, 0, 0)), 1: ("net_fork", pan, (0, 0.13, 0)), 2: ("net_tube", tilt, (0, 0.28, 0))})
    convex_collider("net_collider", root, lambda c: c.box((0, 0.2, 0.05), (0.32, 0.4, 0.5)))
    res = export_mu(NAME, os.path.join(OUT, NAME + ".mu"))
    tilt.rotation_euler = (math.radians(-25), 0, 0); pan.rotation_euler = (0, math.radians(-30), 0)
    res["preview"] = preview("netgun", root, (0.85, 0.95, 0.6), (0, 0.2, 0.1))
    tilt.rotation_euler = (0, 0, 0); pan.rotation_euler = (0, 0, 0)
    return res

# ======================================================================== Specimen Grapple (radial telescoping arm)
def build_grapple():
    new_scene("XenoPart_grapple")
    NAME = "xeno_grapple"; OUT = os.path.join(XENO_DIR, "Parts", "SpecimenGrapple")
    b = B()
    Y = axis_m((0, 0, 0), (0, 1, 0))
    # base and outer sleeve (grp 0) pointing out of the hull (+Y)
    b.use(DARK, 0); b.box((0, 0.02, 0), (0.36, 0.04, 0.36))
    b.use(SHELL); b.lathe([(0.14, 0.04), (0.12, 0.10), (0.0, 0.10)], Y, 24, False, False)
    b.box((0, 0.36, 0), (0.14, 0.52, 0.14))
    b.use(HAZARD); b.box((0, 0.58, 0), (0.145, 0.06, 0.145))
    b.use(DARK)
    for sx in (-1, 1): b.tube(Vector((sx * 0.08, 0.1, 0.0)), Vector((sx * 0.075, 0.55, 0.0)), 0.018, 8)   # hydraulic lines
    # inner boom (grp 1) slides along +Y; pivot (0, 0.62, 0)
    b.use(SHELL, 1); b.box((0, 0.55, 0), (0.1, 0.5, 0.1))
    b.use(DARK); b.box((0, 0.81, 0), (0.16, 0.04, 0.16))
    # claw (grp 2): three curved soft fingers round +Y, pivot (0, 0.84, 0)
    b.use(DARK, 2); b.lathe([(0.0, 0.0), (0.07, 0.0), (0.07, 0.05), (0.0, 0.05)], axis_m((0, 0.83, 0), (0, 1, 0)), 16)
    for k in range(3):
        a = k * math.tau / 3
        d = Vector((math.cos(a), 0, math.sin(a)))
        p0 = Vector((0, 0.86, 0)) + d * 0.05; p1 = p0 + d * 0.1 + Vector((0, 0.1, 0)); p2 = p1 + Vector((0, 0.12, 0)) - d * 0.05
        b.use(SHELL); b.tube(p0, p1, 0.022, 8); b.tube(p1, p2, 0.02, 8)
        b.use(GEL); b.lathe([(0.0, 0.0), (0.03, 0.0), (0.03, 0.03), (0.0, 0.04)], axis_m(p2, (p2 - p1)), 8)   # soft pads
    obj = b.finish(NAME + "_mesh")
    bake_obj(obj, NAME, OUT, 512, 2.0)
    root = link(bpy.data.objects.new(NAME, None))
    boom = empty("boom", root, (0, 0.62, 0)); claw = empty("claw", boom, (0, 0.22, 0))
    split_groups(obj, {0: ("grapple_base", root, (0, 0, 0)), 1: ("grapple_boom", boom, (0, 0.62, 0)), 2: ("grapple_claw", claw, (0, 0.84, 0))})
    convex_collider("grapple_collider", root, lambda c: c.box((0, 0.5, 0), (0.36, 1.0, 0.36)))
    res = export_mu(NAME, os.path.join(OUT, NAME + ".mu"))
    res["preview"] = preview("grapple", root, (1.3, 1.2, 0.9), (0, 0.5, 0))
    return res

# ======================================================================== CO-Z/XL Megacage (2.5 m stack, 2.2 m tall)
def build_xl():
    new_scene("XenoPart_xl")
    NAME = "xeno_coz_xl"; OUT = os.path.join(XENO_DIR, "Parts", "COZXL")
    b = B(); I = Matrix.Identity(4); R = 1.22; Hh = 1.1
    b.use(DARK, 0); b.lathe([(0.0, -Hh), (1.2, -Hh), (1.25, -Hh + 0.04), (1.25, -Hh + 0.16), (1.21, -Hh + 0.18)], I, 64, cap1=False)
    b.lathe([(1.21, Hh - 0.18), (1.25, Hh - 0.16), (1.25, Hh - 0.04), (1.2, Hh), (0.0, Hh)], I, 64, cap0=False)
    b.use(SHELL); b.lathe([(1.21, -Hh + 0.18), (R, -Hh + 0.2), (R, -0.72), (1.21, -0.7)], I, 64, False, False)
    b.lathe([(1.21, 0.7), (R, 0.72), (R, Hh - 0.2), (1.21, Hh - 0.18)], I, 64, False, False)
    b.use(GEL); b.lathe([(R - 0.02, -0.7), (R - 0.02, 0.7)], I, 64, False, False)                 # gel band behind the bars
    b.use(DARK)
    for k in range(32):                                                                       # bars
        a = k * math.tau / 32
        b.tube(Vector((math.cos(a) * (R + 0.02), math.sin(a) * (R + 0.02), -0.72)), Vector((math.cos(a) * (R + 0.02), math.sin(a) * (R + 0.02), 0.72)), 0.018, 6)
    for z in (-0.72, -0.24, 0.24, 0.72): b.lathe([(R - 0.01, z - 0.02), (R + 0.05, z - 0.02), (R + 0.05, z + 0.02), (R - 0.01, z + 0.02)], I, 64, False, False)
    b.use(HAZARD)
    for z0, z1 in ((0.8, 0.88), (-0.88, -0.8)): b.lathe([(1.215, z0), (1.215, z1)], I, 64, False, False)
    # big double loading door on +X (a raised frame over the bars)
    b.use(SHELL); b.box((R + 0.06, 0, 0), (0.06, 0.9, 1.3))
    b.use(DARK); b.box((R + 0.1, 0, 0), (0.03, 0.04, 1.25)); b.box((R + 0.1, 0, 0.55), (0.03, 0.85, 0.06)); b.box((R + 0.1, 0, -0.55), (0.03, 0.85, 0.06))
    b.use(LED)
    for k in range(3): b.box((R + 0.1, -0.3 + k * 0.3, 0.75), (0.01, 0.05, 0.03))
    obj = b.finish(NAME + "_mesh")
    bake_obj(obj, NAME, OUT, 1024, 0.6)
    root = link(bpy.data.objects.new(NAME, None))
    split_groups(obj, {0: ("xl_body", root, (0, 0, 0))})
    convex_collider("xl_collider", root, lambda c: c.lathe([(1.25, -Hh), (1.25, Hh)], Matrix.Identity(4), 24))
    for nm, z in (("node_top", Hh), ("node_bottom", -Hh)): empty(nm, root, (0, 0, z))
    res = export_mu(NAME, os.path.join(OUT, NAME + ".mu"))
    res["preview"] = preview("coz_xl", root, (4.4, -3.2, 2.0), (0, 0, 0), lens=45)
    return res

# ======================================================================== Cryo-Stasis Pod (1.25 m stack, 1.2 m tall)
def build_cryo():
    new_scene("XenoPart_cryo")
    NAME = "xeno_cryo"; OUT = os.path.join(XENO_DIR, "Parts", "CryoPod")
    b = B(); I = Matrix.Identity(4); R = 0.6; Hh = 0.6
    b.use(DARK, 0); b.lathe([(0.0, -Hh), (0.6, -Hh), (0.625, -Hh + 0.03), (0.625, -Hh + 0.08), (0.6, -Hh + 0.09)], I, 48, cap1=False)
    b.lathe([(0.6, Hh - 0.09), (0.625, Hh - 0.08), (0.625, Hh - 0.03), (0.6, Hh), (0.0, Hh)], I, 48, cap0=False)
    b.use(SHELL); b.lathe([(0.6, -Hh + 0.09), (R, -Hh + 0.1), (R, Hh - 0.1), (0.6, Hh - 0.09)], I, 48, False, False)
    # three tall frosted capsule windows
    for w in range(3):
        mid = math.radians(120 * w + 60)
        d = Vector((math.cos(mid), math.sin(mid), 0)); t = Vector((-d.y, d.x, 0))
        M = Matrix(((t.x, d.x, 0, d.x * (R + 0.005)), (t.y, d.y, 0, d.y * (R + 0.005)), (0, 0, 1, 0), (0, 0, 0, 1)))
        b.use(DARK); b.box((0, 0.0, 0), (0.34, 0.02, 0.86), M)
        b.use(GEL); b.box((0, 0.012, 0), (0.28, 0.01, 0.78), M)
        b.use(LED); b.box((0, 0.015, 0.41), (0.2, 0.01, 0.015), M)
    # coolant manifold and vents between the windows
    b.use(DARK)
    for k in range(3):
        a = math.radians(120 * k); d = Vector((math.cos(a), math.sin(a), 0))
        b.tube(d * (R + 0.03) + Vector((0, 0, -0.42)), d * (R + 0.03) + Vector((0, 0, 0.42)), 0.03, 10)
        for z in (-0.3, 0.0, 0.3): b.lathe([(0.045, -0.02), (0.045, 0.02)], axis_m(d * (R + 0.03) + Vector((0, 0, z)), (0, 0, 1)), 10)
    b.use(HAZARD); b.lathe([(0.603, 0.44), (0.603, 0.48)], I, 48, False, False)
    obj = b.finish(NAME + "_mesh")
    def cryo_nodes(scale):
        base = part_nodes(scale)
        def build(N):
            col, glow = base(N)
            ice = N.ramp(N.m('ADD', N.m('MULTIPLY', N.voronoi(7.0, 'DISTANCE_TO_EDGE'), 3.0), N.m('MULTIPLY', N.noise(5.0, 4), 0.5)),
                         [(0.0, (0.9, 0.97, 1.0)), (0.35, (0.55, 0.8, 0.95)), (0.9, (0.25, 0.45, 0.7))])
            col = N.mix(col, ice, N.is_part(GEL))
            glow = N.mix(glow, N.mul(ice, 0.5), N.is_part(GEL))
            glow = N.mix(glow, (0.4, 0.75, 1.0), N.is_part(LED))
            return col, glow
        return build
    hard_normals(obj); uv_unwrap(obj, margin=0.02)
    bake_and_material(obj, NAME, OUT, cryo_nodes(1.0), res=1024, glow_res=512)
    root = link(bpy.data.objects.new(NAME, None))
    split_groups(obj, {0: ("cryo_body", root, (0, 0, 0))})
    convex_collider("cryo_collider", root, lambda c: c.lathe([(0.625, -Hh), (0.625, Hh)], Matrix.Identity(4), 20))
    for nm, z in (("node_top", Hh), ("node_bottom", -Hh)): empty(nm, root, (0, 0, z))
    res = export_mu(NAME, os.path.join(OUT, NAME + ".mu"))
    res["preview"] = preview("cryo", root, (2.3, -1.6, 1.0), (0, 0, 0), lens=45)
    return res

# ======================================================================== editor icons (Parts/@thumbs/<part>_icon.png)
# ======================================================================== Tranquilizer Dart Pack (cargo item, 12 darts)
def build_dartpack():
    """A rugged field case, 0.34 x 0.12 x 0.22 m, carried in EVA or cargo inventories. Origin at its centre."""
    new_scene("XenoPart_dartpack")
    NAME = "xeno_dartpack"; OUT = os.path.join(XENO_DIR, "Parts", "DartPack")
    b = B()
    b.use(SHELL); b.box((0, 0, 0), (0.34, 0.12, 0.2))                           # the case (Z up = Unity Y)
    b.use(DARK)
    b.box((0, 0, 0.102), (0.35, 0.125, 0.012)); b.box((0, 0, -0.102), (0.35, 0.125, 0.012))   # rims
    for sx in (-1, 1):
        b.box((sx * 0.172, 0, 0), (0.012, 0.13, 0.21))                          # corner bumpers
        b.box((sx * 0.1, -0.064, 0.05), (0.04, 0.012, 0.05))                     # latches
    b.use(HAZARD); b.box((0, -0.0605, -0.07), (0.34, 0.003, 0.035))               # hazard band
    b.use(GLASS); b.box((0, -0.0605, 0.02), (0.22, 0.003, 0.08))                  # window
    b.use(GEL)
    for i in range(6): b.box((-0.09 + i * 0.036, -0.0595, 0.02), (0.012, 0.002, 0.06))   # dart tips behind the glass
    b.use(DARK)                                                                   # carrying handle on top
    b.tube(Vector((-0.07, 0, 0.11)), Vector((-0.07, 0, 0.15)), 0.01, 8)
    b.tube(Vector((0.07, 0, 0.11)), Vector((0.07, 0, 0.15)), 0.01, 8)
    b.tube(Vector((-0.07, 0, 0.15)), Vector((0.07, 0, 0.15)), 0.014, 8)
    b.use(LED); b.box((0.13, -0.0605, -0.02), (0.016, 0.003, 0.016))
    obj = b.finish(NAME + "_mesh")
    bake_obj(obj, NAME, OUT, 256, 2.0)
    root = link(bpy.data.objects.new(NAME, None))
    obj.parent = root; obj.name = "dartpack_body"
    convex_collider("dartpack_collider", root, lambda c: c.box((0, 0, 0.01), (0.36, 0.13, 0.24)))
    res = export_mu(NAME, os.path.join(OUT, NAME + ".mu"))
    res["preview"] = preview("dartpack", root, (0.55, -0.75, 0.4), (0, 0, 0.0))
    return res

def icon(scene, part_name, cam_dir=(1.0, -0.8, 0.55)):
    bpy.context.window.scene = bpy.data.scenes[scene]
    scn = bpy.context.scene
    objs = [o for o in scn.objects if o.type == 'MESH' and not o.hide_render and "collider" not in o.name]
    pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    ctr = (lo + hi) * 0.5; rad = (hi - lo).length * 0.5
    cam, g = stage_setup(ground=False, sky=(0.42, 0.47, 0.52))
    cam.data.type = 'ORTHO'; cam.data.ortho_scale = rad * 2.25
    look_at(cam, ctr + Vector(cam_dir).normalized() * rad * 6, ctr)
    cam.data.clip_end = rad * 20
    path = os.path.join(XENO_DIR, "Parts", "@thumbs", part_name + "_icon.png")
    render(path, res=(256, 256), transparent=True)
    return path

if want("tranq"): results["tranq"] = build_tranq()
if want("bait"): results["bait"] = build_bait()
if want("aqua"): results["aqua"] = build_aqua()
if want("net"): results["net"] = build_net()
if want("grapple"): results["grapple"] = build_grapple()
if want("xl"): results["xl"] = build_xl()
if want("cryo"): results["cryo"] = build_cryo()
if want("dartpack"): results["dartpack"] = build_dartpack()
if want("icons"):
    ic = {}
    for scene, pn in (("XenoPart_tranq", "xenoTranqLauncher"), ("XenoPart_bait", "xenoBaitDispenser"), ("XenoPart_aqua", "xenoCOZAqua"),
                      ("XenoPart_net", "xenoNetLauncher"), ("XenoPart_grapple", "xenoSpecimenGrapple"), ("XenoPart_xl", "xenoCOZXL"), ("XenoPart_cryo", "xenoCryoPod"), ("XenoPart_dartpack", "xenoDartPack")):
        if scene in bpy.data.scenes: ic[pn] = icon(scene, pn)
    results["icons"] = ic
result = results

