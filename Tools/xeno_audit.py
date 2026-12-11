#!/usr/bin/env python3
"""xeno_audit.py - audit Xenobiology creature models against their configs.

Reads every XENO_LIFEFORM in the Xenobiology core and in packs (GameData/*/Xenobiology/*.cfg
and GameData/Xenobiology/Lifeforms/**), opens each MODEL's .mu with its own reader (no Blender),
and reports:
  * geometry: triangles, vertices, bones, bounding box, shaders, textures (PNG-only, blank glow)
  * clips: length, how many bones move, largest rotation, clips the cfg points at, missing clips
  * foot slide: forward kinematics of the feet in the move/flee clip -> natural ground speed
    (metres per second at 1x playback), compared with moveAnimSpeed/fleeAnimSpeed and the
    creature's speed/fleeSpeed (the plugin plays clips at speed/native, clamped to 0.3-2.5x)
  * template reuse: species sharing identical clip data
  * optional contact sheets: 8 skinned frames per clip, one PNG per model

Usage (from the KSP folder):
  python GameData/Xenobiology/Tools/xeno_audit.py                     # report only
  python GameData/Xenobiology/Tools/xeno_audit.py --sheets            # + contact sheets
  python GameData/Xenobiology/Tools/xeno_audit.py --only wolf,bear --sheets
Options: --gamedata DIR (default: ./GameData or the folder above this script's mod),
         --out DIR (default: XenobiologyDev/audit), --frames N (default 8)

Needs numpy; contact sheets also need Pillow. Output goes outside GameData so KSP never loads it.
"""
import argparse, glob, json, math, os, re, struct, sys, time
from collections import defaultdict

import numpy as np

# --------------------------------------------------------------------------- .mu reader
class _R:
    def __init__(self, data):
        self.d = data; self.p = 0
    def i(self, n=1):
        v = struct.unpack_from("<%di" % n, self.d, self.p); self.p += 4 * n
        return v[0] if n == 1 else v
    def f(self, n=1):
        v = struct.unpack_from("<%df" % n, self.d, self.p); self.p += 4 * n
        return v[0] if n == 1 else v
    def b(self):
        v = self.d[self.p]; self.p += 1; return v
    def s(self):
        n = 0; mult = 1
        while True:
            c = self.b(); n += (c & 127) * mult
            if c < 128: break
            mult *= 128
        v = self.d[self.p:self.p + n].decode("utf-8", "replace"); self.p += n
        return v
    def arr(self, fmt, count):
        a = np.frombuffer(self.d, dtype=fmt, count=count, offset=self.p).copy()
        self.p += a.nbytes
        return a
    def eof(self): return self.p >= len(self.d)

class Node:
    __slots__ = ("name", "pos", "rot", "scl", "kids", "parent", "mesh", "skin", "anim", "path")
    def __init__(self):
        self.kids = []; self.parent = None; self.mesh = None; self.skin = None; self.anim = None

class Mesh:
    def __init__(self):
        self.verts = None; self.tris = []; self.weights = None; self.windex = None; self.bind = None

class Curve:
    __slots__ = ("path", "prop", "t", "v", "tin", "tout", "type", "wrapMode", "mode")

class Clip:
    def __init__(self, name, wrap):
        self.name = name; self.wrap = wrap; self.curves = []; self.length = 0.0

def _read_mesh(r, keep):
    assert r.i() == 13, "mesh start"
    nv, _ = r.i(2)
    m = Mesh()
    while True:
        t = r.i()
        if t == 22: break
        if t == 14: m.verts = r.arr("<f4", 3 * nv).reshape(nv, 3)
        elif t in (15, 16): r.p += 8 * nv
        elif t == 17: r.p += 12 * nv
        elif t == 18: r.p += 16 * nv
        elif t == 20:
            bw = r.arr("<i4", 8 * nv).reshape(nv, 8)
            m.windex = bw[:, 0::2].copy()
            m.weights = bw[:, 1::2].copy().view(np.float32)
        elif t == 21:
            n = r.i(); m.bind = r.arr("<f4", 16 * n).reshape(n, 16)
        elif t == 19:
            n = r.i(); m.tris.append(r.arr("<i4", n).reshape(-1, 3))
        elif t == 32: r.p += 4 * nv
        else: raise ValueError("mesh entry %d" % t)
    return m

def _read_anim(r, M=None):
    start = r.p
    clips = []
    for _ in range(r.i()):
        c = Clip(r.s(), None); c.lbCenter = r.f(3); c.lbSize = r.f(3); c.wrap = r.i()
        for _ in range(r.i()):
            cu = Curve(); cu.path = r.s(); cu.prop = r.s(); typ = r.i(); w = r.i(2)
            cu.type = typ; cu.wrapMode = w
            nk = w[1] if typ == 8 else r.i()
            raw = r.arr("<u4", 5 * nk).reshape(nk, 5) if nk else np.zeros((0, 5), np.uint32)
            k = raw[:, :4].copy().view(np.float32)
            # each key: time, value, tanIn, tanOut, (int) tangentMode
            cu.t = k[:, 0].astype(np.float64); cu.v = k[:, 1].astype(np.float64)
            cu.tin = k[:, 2].astype(np.float64); cu.tout = k[:, 3].astype(np.float64)
            cu.mode = raw[:, 4].astype(np.int64)
            if nk: c.length = max(c.length, float(cu.t[-1]))
            c.curves.append(cu)
        clips.append(c)
    default = r.s(); autoplay = r.b()
    if M is not None:
        M.anim_span = (start, r.p); M.anim_default = default; M.anim_autoplay = autoplay
    return clips

class Model:
    pass

def read_mu(path):
    data = open(path, "rb").read()
    r = _R(data)
    magic, ver = r.i(2)
    if magic != 76543: raise ValueError("not a .mu file")
    r.s()
    M = Model(); M.shaders = []; M.textures = []; M.colliders = 0; M.lights = 0; M.data = data; M.version = ver
    M.nodes = []; M.clips = []

    def obj(parent):
        n = Node(); n.name = r.s(); n.pos = r.f(3); n.rot = r.f(4); n.scl = r.f(3)
        n.parent = parent
        if parent: parent.kids.append(n)
        M.nodes.append(n)
        while not r.eof():
            t = r.i()
            if t == 0: obj(n)
            elif t == 1: break
            elif t == 24: r.s(); r.i()
            elif t in (3, 25):
                if t == 25: r.b()
                r.b(); _read_mesh(r, False); M.colliders += 1
            elif t in (4, 26):
                if t == 26: r.b()
                r.f(); r.f(3); M.colliders += 1
            elif t in (5, 27):
                if t == 27: r.b()
                r.f(); r.f(); r.i(); r.f(3); M.colliders += 1
            elif t in (6, 28):
                if t == 28: r.b()
                r.f(3); r.f(3); M.colliders += 1
            elif t == 29: r.f(3); r.f(3); r.f(3); r.f(5); r.f(5)
            elif t == 7: n.mesh = _read_mesh(r, True)
            elif t == 8:
                if ver > 0: r.b(); r.b()
                k = r.i(); r.i(k) if k else None
            elif t == 9:
                k = r.i(); r.i(k) if k else None
                r.f(3); r.f(3); r.i(); r.b()
                nb = r.i(); bones = [r.s() for _ in range(nb)]
                n.skin = (bones, _read_mesh(r, True))
            elif t == 2: n.anim = _read_anim(r, M); M.clips.extend(n.anim)
            elif t == 30: r.i(); r.f(4); r.i(); r.b(); r.f(4)
            elif t == 23:
                r.i(); r.f(2); r.f(4); r.i()
                if ver > 1: r.f()
                M.lights += 1
            elif t == 31: raise ValueError("particle emitters are not supported")
            elif t in (10, 12): r.p -= 4; return
            else: raise ValueError("entry %d at byte %d" % (t, r.p))
    M.root = None
    obj(None); M.root = M.nodes[0]
    while not r.eof():
        t = r.i()
        if t == 10:
            for _ in range(r.i()):
                r.s(); M.shaders.append(r.s())
                for _ in range(r.i()):
                    r.s(); pt = r.i()
                    if pt in (0, 1): r.f(4)
                    elif pt in (2, 3): r.f()
                    elif pt == 4: r.i(); r.f(4)
        elif t == 12:
            for _ in range(r.i()): M.textures.append(r.s()); r.i()
        else: break
    # paths relative to the root (Animation lives on the root in factory exports)
    def setpath(n, prefix):
        n.path = prefix
        for k in n.kids: setpath(k, (prefix + "/" if prefix else "") + k.name)
    setpath(M.root, "")
    M.byname = {}
    for n in M.nodes: M.byname.setdefault(n.name, n)
    M.bypath = {n.path: n for n in M.nodes}
    M.anim_owner = next((n for n in M.nodes if n.anim), M.root)
    M.skins = [n for n in M.nodes if n.skin]
    M.meshes = [n for n in M.nodes if n.mesh is not None]
    M.clipmap = {c.name: c for c in M.clips}
    return M

# --------------------------------------------------------------------------- maths
def quat_mat(q):
    x, y, z, w = q
    n = math.sqrt(x*x + y*y + z*z + w*w) or 1.0
    x, y, z, w = x/n, y/n, z/n, w/n
    return np.array([[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)],
                     [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)],
                     [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]])

def trs(p, q, s):
    m = np.eye(4); m[:3, :3] = quat_mat(q) * np.array(s); m[:3, 3] = p
    return m

def eval_curve(cu, t):
    """Unity Hermite evaluation; infinite tangents mean a stepped key."""
    T = cu.t; n = len(T)
    if n == 0: return None
    if n == 1 or t <= T[0]: return cu.v[0]
    if t >= T[-1]: return cu.v[-1]
    i = int(np.searchsorted(T, t, side="right")) - 1
    t0, t1 = T[i], T[i + 1]; dt = t1 - t0
    if dt <= 0: return cu.v[i + 1]
    m0, m1 = cu.tout[i], cu.tin[i + 1]
    if not (math.isfinite(m0) and math.isfinite(m1)): return cu.v[i]
    s = (t - t0) / dt; s2 = s * s; s3 = s2 * s
    return ((2*s3 - 3*s2 + 1) * cu.v[i] + (s3 - 2*s2 + s) * m0 * dt
            + (-2*s3 + 3*s2) * cu.v[i + 1] + (s3 - s2) * m1 * dt)

class Poser:
    """Poses the node hierarchy for a clip at a time, returning world matrices."""
    def __init__(self, M):
        self.M = M
        self.order = M.nodes  # parents precede children (read order)
        self.index = {id(n): k for k, n in enumerate(M.nodes)}
        base = M.anim_owner.path
        self.base = base
    def channels(self, clip):
        ch = defaultdict(dict)
        for cu in clip.curves:
            path = cu.path
            full = (self.base + "/" + path if self.base and path else (path or self.base))
            node = self.M.bypath.get(full) or self.M.bypath.get(path)
            if node is None:
                node = self.M.byname.get(path.split("/")[-1]) if path else self.M.anim_owner
            if node is None: continue
            ch[id(node)][cu.prop] = cu
        return ch
    def world(self, clip_channels, t):
        W = [None] * len(self.order)
        for k, n in enumerate(self.order):
            p = list(n.pos); q = list(n.rot); s = list(n.scl)
            c = clip_channels.get(id(n)) if clip_channels else None
            if c:
                for ax, j in (("x", 0), ("y", 1), ("z", 2)):
                    cu = c.get("m_LocalPosition." + ax)
                    if cu is not None: p[j] = eval_curve(cu, t)
                    cu = c.get("m_LocalScale." + ax)
                    if cu is not None: s[j] = eval_curve(cu, t)
                for ax, j in (("x", 0), ("y", 1), ("z", 2), ("w", 3)):
                    cu = c.get("m_LocalRotation." + ax)
                    if cu is not None: q[j] = eval_curve(cu, t)
            L = trs(p, q, s)
            W[k] = L if n.parent is None else W[self.index[id(n.parent)]] @ L
        return W

def bind_matrices(M, skin_node, W_rest):
    """Bind poses as 4x4; pick the memory order that matches the rest pose."""
    bones, mesh = skin_node.skin
    if mesh.bind is None: return None, bones
    rows = mesh.bind.reshape(-1, 4, 4)
    cols = np.transpose(rows, (0, 2, 1))
    mw = W_rest[M.nodes.index(skin_node)]
    def err(B):
        e = 0.0
        for bi, name in enumerate(bones[:len(B)]):
            bn = M.byname.get(name)
            if bn is None: continue
            e += np.abs(W_rest[M.nodes.index(bn)] @ B[bi] - mw).sum()
        return e
    return (rows if err(rows) <= err(cols) else cols), bones

# --------------------------------------------------------------------------- config parsing
def parse_cfg(text):
    text = re.sub(r"//[^\n]*", "", text)
    root = {"_n": "root", "_k": [], "_v": {}}
    stack = [root]; pending = None
    for t in re.findall(r"\{|\}|[^\n{}]+", text):
        t = t.strip()
        if not t: continue
        if t == "{":
            node = {"_n": pending or "", "_k": [], "_v": {}}
            stack[-1]["_k"].append(node); stack.append(node); pending = None
        elif t == "}":
            if len(stack) > 1: stack.pop()
        elif "=" in t:
            k, v = t.split("=", 1); stack[-1]["_v"].setdefault(k.strip(), v.strip())
        else:
            pending = t
    return root

def find_cfgs(gd):
    out = []
    for pat in ("Xenobiology/Lifeforms/**/*.cfg", "*/Xenobiology/*.cfg"):
        out += glob.glob(os.path.join(gd, pat), recursive=True)
    return sorted(set(p for p in out if os.sep + "Test" + os.sep not in p))

def fnum(v, d=None):
    try: return float(str(v).split(",")[0])
    except Exception: return d

# --------------------------------------------------------------------------- textures
def dds_info(path):
    """(width, height, fourcc, max_rgb565_endpoint_brightness 0..1) for DXT1/DXT5 top mip."""
    with open(path, "rb") as fh: d = fh.read()
    if d[:4] != b"DDS ": return None
    h, w = struct.unpack_from("<II", d, 12)
    fourcc = d[84:88].decode("ascii", "replace")
    if fourcc not in ("DXT1", "DXT5"): return (w, h, fourcc, None)
    bs = 8 if fourcc == "DXT1" else 16; off = 128 + (8 if fourcc == "DXT5" else 0)
    nb = max(1, (w + 3) // 4) * max(1, (h + 3) // 4)
    blocks = np.frombuffer(d, dtype=np.uint8, count=nb * bs, offset=128).reshape(nb, bs)
    c = blocks[:, off - 128:off - 128 + 4].copy().view("<u2").reshape(nb, 2)
    r5 = (c >> 11) & 31; g6 = (c >> 5) & 63; b5 = c & 31
    lum = np.maximum.reduce([r5 / 31.0, g6 / 63.0, b5 / 31.0])
    return (w, h, fourcc, float(lum.max()))

def png_info(path):
    with open(path, "rb") as fh: d = fh.read(33)
    if d[:8] != b"\x89PNG\r\n\x1a\n": return None
    w, h = struct.unpack(">II", d[16:24]); bright = None
    try:
        from PIL import Image
        im = Image.open(path).convert("RGB"); bright = max(mx for _, mx in im.getextrema()) / 255.0
    except Exception:
        pass
    return (w, h, "PNG", bright)

# --------------------------------------------------------------------------- analysis
def clip_stats(M, clip):
    rot = defaultdict(float); paths = set()
    for cu in clip.curves:
        paths.add(cu.path)
        if len(cu.v) and cu.prop.startswith("m_LocalRotation"):
            rot[cu.path] = max(rot[cu.path], float(cu.v.max() - cu.v.min()))
    moving = sum(1 for a in rot.values() if a > 0.02)
    maxdeg = max([2 * math.degrees(math.asin(min(1.0, a))) for a in rot.values()] or [0.0])
    keys = sum(len(cu.t) for cu in clip.curves)
    return {"length": round(clip.length, 3), "moving_bones": moving, "max_deg": round(maxdeg, 1),
            "curves": len(clip.curves), "keys": keys, "wrap": clip.wrap}

def bone_nodes(M):
    names = set()
    for n in M.skins: names.update(n.skin[0])
    return [n for n in M.nodes if n.name in names]

def find_feet(M, W_rest, bones):
    """Feet = leaf bones whose lowest strongly-weighted vertex (the foot tip) sits in the lowest
    15% of the model at rest. Returns [(bone, tracked point in bone space)]. A short foot bone is
    tracked at its ankle (a toe that rolls would read as skating); a long leaf bone (a shin that
    ends in a claw, as on the hexapods) is tracked at its tip."""
    if not bones: return [], None
    bset = set(id(b) for b in bones)
    idx = {id(n): k for k, n in enumerate(M.nodes)}
    tips = {}
    for sn in M.skins:
        names, mesh = sn.skin
        if mesh.verts is None or mesh.weights is None: continue
        vw = (W_rest[idx[id(sn)]] @ np.c_[mesh.verts, np.ones(len(mesh.verts))].T).T[:, :3]
        dom = mesh.windex[np.arange(len(vw)), mesh.weights.argmax(1)]
        strong = mesh.weights.max(1) > 0.5
        for bi, name in enumerate(names):
            b = M.byname.get(name)
            if b is None or id(b) not in bset or any(id(k) in bset for k in b.kids): continue
            sel = strong & (dom == bi)
            if not sel.any(): continue
            low = vw[sel][vw[sel][:, 1].argmin()]
            if id(b) not in tips or low[1] < tips[id(b)][1][1]: tips[id(b)] = (b, low)
    if not tips: return [], None
    ally = np.concatenate([(W_rest[idx[id(s)]] @ np.c_[s.skin[1].verts, np.ones(len(s.skin[1].verts))].T).T[:, 1]
                           for s in M.skins if s.skin[1].verts is not None])
    lo, hi = ally.min(), ally.max(); span = max(hi - lo, 1e-6)
    feet = []
    for b, tip in tips.values():
        if tip[1] - lo > 0.15 * span: continue
        origin = W_rest[idx[id(b)]][:3, 3]
        if np.linalg.norm(tip - origin) > 0.25 * span:
            local = np.linalg.inv(W_rest[idx[id(b)]]) @ np.r_[tip, 1.0]
        else:
            local = np.array([0.0, 0.0, 0.0, 1.0])
        feet.append((b, local))
    return feet, span

def natural_speed(M, poser, clip, feet, root_scale, samples=60):
    """Ground speed (m/s at 1x playback) implied by the stance phase of the feet.
    Stance = frames where the tracked point is in the lowest 30% of its own lift and moving
    backward. speed = mean backward speed in stance (median over feet).
    skate = spread of the stance speed: near 0 = a clean plant; above ~0.3 the foot slides
    whatever animSpeed is set to. Ankle tracking can read up to ~20% low on long hooves."""
    if not feet or clip.length <= 0: return None
    ch = poser.channels(clip)
    idx = {id(n): k for k, n in enumerate(M.nodes)}
    ts = np.linspace(0, clip.length, samples, endpoint=False)
    P = np.zeros((len(feet), samples, 3))
    for s, t in enumerate(ts):
        W = poser.world(ch, t)
        for f, (b, local) in enumerate(feet): P[f, s] = (W[idx[id(b)]] @ local)[:3]
    dt = clip.length / samples
    V = (np.roll(P, -1, axis=1) - P) / dt
    y = P[:, :, 1]
    ymin = y.min(axis=1, keepdims=True); yrng = np.maximum(y.max(axis=1, keepdims=True) - ymin, 1e-6)
    low = (y - ymin) <= 0.30 * yrng
    sweep = [float(np.ptp(P[:, :, ax], axis=1).mean()) for ax in (0, 2)]
    ax = 0 if sweep[0] > sweep[1] else 2
    sw = V[:, :, ax][~low]
    sign = 1.0 if (len(sw) == 0 or np.median(sw) >= 0) else -1.0   # swing goes forward
    speeds = []; skates = []
    for f in range(len(feet)):
        st = low[f] & (sign * V[f, :, ax] < 0)
        if st.sum() < 3: continue
        v = -sign * V[f, st, ax]
        speeds.append(float(v.mean())); skates.append(float(v.std() / (v.mean() + 1e-6)))
    if not speeds: return None
    return {"speed": round(float(np.median(speeds)) * root_scale, 3), "axis": "xz"[ax // 2],
            "skate": round(float(np.median(skates)), 2),
            "lift": round(float(yrng.mean()) * root_scale, 3), "feet": len(speeds)}

# --------------------------------------------------------------------------- contact sheets
def skin_frames(M, poser, clip, times, max_tris=40000):
    """Return list of (verts Nx3, tris Kx3) in model-root space for each time."""
    out = []
    idx = {id(n): k for k, n in enumerate(M.nodes)}
    W_rest = poser.world(None, 0.0)
    prep = []
    for sn in M.skins:
        B, bones = bind_matrices(M, sn, W_rest)
        bones_, mesh = sn.skin
        tris = np.concatenate(mesh.tris) if mesh.tris else np.zeros((0, 3), int)
        prep.append(("skin", sn, B, bones, mesh, tris))
    for mn in M.meshes:
        if mn.skin: continue
        tris = np.concatenate(mn.mesh.tris) if mn.mesh.tris else np.zeros((0, 3), int)
        prep.append(("rigid", mn, None, None, mn.mesh, tris))
    total = sum(len(p[5]) for p in prep) or 1
    keep = min(1.0, max_tris / total)
    rng = np.random.default_rng(1)
    sel = [np.sort(rng.choice(len(p[5]), max(1, int(len(p[5]) * keep)), replace=False)) if len(p[5]) else None
           for p in prep]
    ch = poser.channels(clip) if clip else None
    for t in times:
        W = poser.world(ch, t)
        allv = []; allt = []; base = 0
        for (kind, node, B, bones, mesh, tris), s in zip(prep, sel):
            if mesh.verts is None or s is None: continue
            v = np.c_[mesh.verts, np.ones(len(mesh.verts))]
            if kind == "skin" and B is not None and mesh.weights is not None:
                mats = np.stack([W[idx[id(M.byname[b])]] @ B[i] if b in M.byname else W[idx[id(node)]]
                                 for i, b in enumerate(bones)])
                acc = np.zeros((len(v), 4))
                for j in range(4):
                    wi = mesh.windex[:, j].clip(0, len(mats) - 1); ww = mesh.weights[:, j][:, None]
                    acc += ww * np.einsum("nij,nj->ni", mats[wi], v)
                pv = acc[:, :3]
            else:
                pv = (W[idx[id(node)]] @ v.T).T[:, :3]
            tt = tris[s]
            allv.append(pv); allt.append(tt + base); base += len(pv)
        out.append((np.concatenate(allv) if allv else np.zeros((0, 3)),
                    np.concatenate(allt) if allt else np.zeros((0, 3), int)))
    return out

def render_sheet(M, poser, clips_info, path, frames=8, cell=150, title="", view=(35, 18)):
    from PIL import Image, ImageDraw
    names = list(clips_info)
    if not names: names = [None]
    yaw, pitch = math.radians(view[0]), math.radians(view[1])
    Ry = np.array([[math.cos(yaw), 0, math.sin(yaw)], [0, 1, 0], [-math.sin(yaw), 0, math.cos(yaw)]])
    Rx = np.array([[1, 0, 0], [0, math.cos(pitch), -math.sin(pitch)], [0, math.sin(pitch), math.cos(pitch)]])
    R = Rx @ Ry
    light = np.array([0.4, 0.8, -0.45]); light /= np.linalg.norm(light)
    rows = []
    for cn in names:
        clip = M.clipmap.get(cn) if cn else None
        L = clip.length if clip else 0
        times = [L * k / frames for k in range(frames)] if L > 0 else [0.0] * (1 if not clip else frames)
        rows.append((cn, skin_frames(M, poser, clip, times)))
    pts = np.concatenate([fv @ R.T for _, fr in rows for fv, _ in fr if len(fv)] or [np.zeros((1, 3))])
    mn, mx = pts.min(0), pts.max(0)
    span = max(mx[0] - mn[0], mx[1] - mn[1], 1e-6)
    sc = (cell - 16) / span
    label_w = 120; head = 26
    img = Image.new("RGB", (label_w + cell * frames, head + cell * len(rows)), (28, 30, 34))
    dr = ImageDraw.Draw(img)
    dr.text((6, 6), title, fill=(230, 230, 230))
    for r_i, (cn, fr) in enumerate(rows):
        y0 = head + r_i * cell
        info = clips_info.get(cn, {}) if cn else {}
        dr.text((6, y0 + 6), str(cn), fill=(240, 220, 150))
        for li, line in enumerate(info.get("label", [])):
            dr.text((6, y0 + 22 + 13 * li), line, fill=(180, 180, 190))
        for c_i, (v, t) in enumerate(fr):
            x0 = label_w + c_i * cell
            dr.rectangle([x0, y0, x0 + cell - 1, y0 + cell - 1], outline=(50, 52, 58))
            if not len(t): continue
            pv = v @ R.T
            a, b, c = pv[t[:, 0]], pv[t[:, 1]], pv[t[:, 2]]
            nrm = np.cross(b - a, c - a); ln = np.linalg.norm(nrm, axis=1) + 1e-12
            shade = np.abs((nrm / ln[:, None]) @ light)
            depth = (a[:, 2] + b[:, 2] + c[:, 2])
            order = np.argsort(-depth)
            # ground line at the model's rest base
            gy = y0 + cell - 8 - (mn[1] - mn[1]) * sc
            dr.line([x0 + 4, gy, x0 + cell - 4, gy], fill=(70, 74, 80))
            for k in order:
                tri = [(x0 + 8 + (p[0] - mn[0]) * sc + (cell - 16 - (mx[0] - mn[0]) * sc) / 2,
                        y0 + cell - 8 - (p[1] - mn[1]) * sc) for p in (a[k], b[k], c[k])]
                g = int(60 + 170 * shade[k])
                dr.polygon(tri, fill=(g, int(g * 0.97), int(g * 0.9)))
            dr.text((x0 + 4, y0 + 3), "%d" % c_i, fill=(110, 110, 120))
    img.save(path)

# --------------------------------------------------------------------------- main
def main():
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gamedata", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--sheets", action="store_true")
    ap.add_argument("--frames", type=int, default=8)
    ap.add_argument("--only", default="", help="comma list of model names or species names")
    a = ap.parse_args()
    gd = a.gamedata
    if not gd:
        cand = [os.path.join(os.getcwd(), "GameData"), os.path.normpath(os.path.join(here, "..", ".."))]
        gd = next((c for c in cand if os.path.isdir(os.path.join(c, "Xenobiology"))), cand[0])
    ksp = os.path.dirname(os.path.normpath(gd))
    out = a.out or os.path.join(ksp, "XenobiologyDev", "audit")
    os.makedirs(out, exist_ok=True)
    if a.sheets: os.makedirs(os.path.join(out, "sheets"), exist_ok=True)
    only = set(x.strip().lower() for x in a.only.split(",") if x.strip())

    species = []
    for c in find_cfgs(gd):
        pack = os.path.relpath(c, gd).split(os.sep)[0]
        if pack == "Xenobiology": pack = "Core"
        root = parse_cfg(open(c, encoding="utf-8", errors="replace").read())
        for n in root["_k"]:
            if n["_n"] != "XENO_LIFEFORM": continue
            species.append((pack, os.path.relpath(c, gd), n))

    report = []; models_seen = {}; t0 = time.time()
    clip_sig = defaultdict(list)
    for pack, cfgrel, n in species:
        v = n["_v"]; kids = n["_k"]
        sname = v.get("name", "?")
        mods = [k for k in kids if k["_n"] == "MODEL"]
        has = lambda nm: any(k["_n"] == nm for k in kids)
        row = {"pack": pack, "cfg": cfgrel, "name": sname, "display": v.get("displayName", sname),
               "habitat": v.get("habitat", ""), "size": fnum(v.get("size")), "speed": fnum(v.get("speed")),
               "fleeSpeed": fnum(v.get("fleeSpeed")), "unique": v.get("unique", "false"),
               "sessile": v.get("sessile", "false"), "health": has("HEALTH"), "attack": has("ATTACK"),
               "flight": has("FLIGHT"), "models": [], "flags": []}
        if not mods: row["flags"].append("no MODEL (PROCEDURAL only)")
        for mk in mods:
            mv = mk["_v"]; mpath = mv.get("path", "")
            key = os.path.basename(mpath).lower()
            if only and key not in only and sname.lower() not in only: continue
            mfile = os.path.join(gd, *mpath.split("/")) + ".mu"
            mrow = {"path": mpath, "scale": fnum(mv.get("scale"), 1.0),
                    "anims": {k: x for k, x in mv.items() if k.endswith("Anim")},
                    "animSpeeds": {k: fnum(x) for k, x in mv.items() if k.endswith("AnimSpeed")}, "flags": []}
            row["models"].append(mrow)
            if not os.path.isfile(mfile):
                mrow["flags"].append("model file missing"); continue
            try:
                if mfile not in models_seen: models_seen[mfile] = read_mu(mfile)
                M = models_seen[mfile]
            except Exception as e:
                mrow["flags"].append("unreadable: %r" % e); continue
            scale = mrow["scale"] * float(M.root.scl[0])
            tris = sum(sum(len(t) for t in (s.skin[1].tris)) for s in M.skins) + \
                   sum(sum(len(t) for t in m.mesh.tris) for m in M.meshes)
            verts = [s.skin[1].verts for s in M.skins if s.skin[1].verts is not None] + \
                    [m.mesh.verts for m in M.meshes if m.mesh.verts is not None]
            allv = np.concatenate(verts) if verts else np.zeros((1, 3))
            bbox = (allv.max(0) - allv.min(0)) * scale
            bones = bone_nodes(M)
            mrow.update(tris=int(tris), verts=int(len(allv)), bones=len(bones),
                        bbox=[round(float(x), 2) for x in bbox], shaders=sorted(set(M.shaders)),
                        textures=M.textures, clips={})
            # textures next to the model
            mdir = os.path.dirname(mfile); tex = {}
            for tname in M.textures:
                dds = os.path.join(mdir, tname + ".dds"); png = os.path.join(mdir, tname + ".png")
                if os.path.isfile(dds): tex[tname] = dds_info(dds)
                elif os.path.isfile(png): tex[tname] = png_info(png)
                else: tex[tname] = None
            mrow["texinfo"] = {k: (list(x) if x else None) for k, x in tex.items()}
            for tname, ti in tex.items():
                if ti is None: mrow["flags"].append("texture %s not found" % tname)
                elif ti[2] == "PNG": mrow["flags"].append("PNG texture %s (no DDS)" % tname)
                elif tname.endswith("_glow") and ti[3] is not None and ti[3] < 0.05:
                    mrow["flags"].append("blank glow map %s" % tname)
                elif tname.endswith("_glow") and ti[3] is not None and ti[3] < 0.2:
                    mrow["flags"].append("dim glow map %s (brightest %d%%)" % (tname, round(ti[3] * 100)))
            # clips
            for c in M.clips:
                st = clip_stats(M, c); mrow["clips"][c.name] = st
                clip_sig[(c.name, st["keys"], st["max_deg"], st["length"], st["moving_bones"], len(bones))].append(key)
            missing = sorted(set(x for x in mrow["anims"].values() if x not in M.clipmap))
            if missing: mrow["flags"].append("missing clips: " + ", ".join(missing))
            an = mrow["anims"]
            air = row["habitat"] == "Air"; ground = row["habitat"] in ("Ground", "Shore", "Flyer")
            sessile = row["sessile"].lower() == "true"
            if not sessile:
                if an.get("fleeAnim") and an.get("fleeAnim") == an.get("moveAnim") and not air:
                    mrow["flags"].append("flee uses the move clip")
                if an.get("alertAnim") and an.get("alertAnim") == an.get("idleAnim"):
                    mrow["flags"].append("alert uses the idle clip")
            if row["attack"] and not an.get("attackAnim"):
                mrow["flags"].append("ATTACK but no attackAnim")
            elif row["attack"] and an.get("attackAnim") in (an.get("alertAnim"), an.get("idleAnim")):
                mrow["flags"].append("attackAnim is the %s clip" % an.get("attackAnim"))
            idle = mrow["clips"].get(an.get("idleAnim", ""))
            if idle and idle["moving_bones"] <= 2 and len(bones) > 3 and not sessile:
                mrow["flags"].append("near-static idle (%d bones move)" % idle["moving_bones"])
            if len(bones) <= 5 and not sessile: mrow["flags"].append("only %d bones" % len(bones))
            if tris > 25000: mrow["flags"].append("heavy: %dk tris" % (tris // 1000))
            if row["size"] and max(bbox) > 0 and not air and \
                    (max(bbox) / row["size"] > 2 or max(bbox) / row["size"] < 0.5):
                mrow["flags"].append("size %.1f m vs mesh %.1f m" % (row["size"], max(bbox)))
            # foot slide (ground walkers only)
            if ground and not sessile and bones:
                poser = Poser(M); W_rest = poser.world(None, 0.0)
                feet, _ = find_feet(M, W_rest, bones)
                mrow["feet"] = [f[0].name for f in feet]
                for animkey, speedkey, spd in (("moveAnim", "moveAnimSpeed", row["speed"]),
                                               ("fleeAnim", "fleeAnimSpeed", row["fleeSpeed"])):
                    cn = an.get(animkey)
                    if not cn or cn not in M.clipmap or len(feet) < 2: continue
                    if animkey == "fleeAnim" and cn == an.get("moveAnim"): continue
                    ns = natural_speed(M, poser, M.clipmap[cn], feet, scale)
                    if not ns or ns["speed"] < 0.01: continue
                    native = mrow["animSpeeds"].get(speedkey)
                    ns.update(clip=cn, cfg_native=native, creature_speed=spd)
                    ns["confidence"] = "low" if (ns["feet"] < len(feet) or ns["skate"] > 0.3) else "ok"
                    mrow.setdefault("footslide", {})[animkey] = ns
                    if ns["confidence"] == "low":
                        if native: ns["native_vs_measured"] = round(native / ns["speed"], 2)
                        mrow["flags"].append("%s: feet never plant cleanly (%d/%d feet, skate %.2f) - check in game"
                                             % (cn, ns["feet"], len(feet), ns["skate"]))
                    elif native:
                        err = native / ns["speed"]
                        ns["native_vs_measured"] = round(err, 2)
                        if err > 1.3 or err < 0.77:
                            mrow["flags"].append("%s %.2f vs measured %.2f m/s (%s)" % (speedkey, native, ns["speed"], cn))
                    else:
                        mrow["flags"].append("no %s (measured %.2f m/s for %s)" % (speedkey, ns["speed"], cn))
                    if spd and native:
                        play = spd / native
                        if play > 2.5 or play < 0.3:
                            mrow["flags"].append("%s plays clamped: speed %.1f / native %.2f = %.1fx" % (cn, spd, native, play))
            # contact sheet
            if a.sheets:
                try:
                    poser = Poser(M)
                    info = {}
                    for cn, st in mrow["clips"].items():
                        lab = ["%.2fs, %d/%d bones" % (st["length"], st["moving_bones"], len(bones)),
                               "max %.0f deg" % st["max_deg"]]
                        used = [k for k, x in an.items() if x == cn]
                        if used: lab.append(", ".join(u.replace("Anim", "") for u in used))
                        fs = mrow.get("footslide", {})
                        for k2, ns in fs.items():
                            if ns["clip"] == cn: lab.append("feet %.2f m/s" % ns["speed"])
                        info[cn] = {"label": lab}
                    sheet = os.path.join(out, "sheets", key + ".png")
                    if key not in [os.path.basename(x)[:-4] for x in glob.glob(os.path.join(out, "sheets", "*.png"))] or True:
                        render_sheet(M, poser, info, sheet, frames=a.frames,
                                     title="%s  (%s)  %s tris, %d bones, %.1f m" % (row["display"], key, tris, len(bones), max(bbox)))
                    mrow["sheet"] = os.path.relpath(sheet, out)
                except Exception as e:
                    mrow["flags"].append("contact sheet failed: %r" % e)
        if only and not row["models"]: continue
        report.append(row)
        pass
    print()
    # template reuse
    shared = {k: sorted(set(v)) for k, v in clip_sig.items() if len(set(v)) > 2}
    for row in report:
        for m in row["models"]:
            key = os.path.basename(m["path"]).lower()
            for cn, st in m.get("clips", {}).items():
                sig = (cn, st["keys"], st["max_deg"], st["length"], st["moving_bones"], m.get("bones"))
                if sig in shared: st["shared_with"] = len(shared[sig])
    json.dump(report, open(os.path.join(out, "audit.json"), "w"), indent=1)
    write_md(report, shared, os.path.join(out, "audit.md"))
    print("wrote %s (%.0f s)" % (out, time.time() - t0))

def write_md(report, shared, path):
    L = ["# Xenobiology model audit", "",
         "Generated by `xeno_audit.py` on %s. Re-run after every rebuild." % time.strftime("%Y-%m-%d %H:%M"), ""]
    n_models = sum(len(r["models"]) for r in report)
    L += ["%d species, %d MODEL blocks." % (len(report), n_models), ""]
    L += ["## Flags by species", "", "| Species | Pack | Model | Tris | Bones | Flags |", "|---|---|---|---|---|---|"]
    for r in report:
        flags = list(r["flags"])
        for m in r["models"]:
            f = flags + m["flags"]
            if not f: continue
            L.append("| %s | %s | %s | %s | %s | %s |" % (r["display"], r["pack"], os.path.basename(m["path"]),
                     "{:,}".format(m.get("tris", 0)), m.get("bones", ""), "; ".join(f)))
            flags = []
        if flags: L.append("| %s | %s | - | - | - | %s |" % (r["display"], r["pack"], "; ".join(flags)))
    L += ["", "## Foot slide (ground walkers)", "",
          "**Advisory only.** In the Nov 15 in-game A/B test the shipped Stoneclaw speeds looked better than the measured ones, so "
          "these numbers are hints for the in-game check, not values to copy into configs. Hexapods are tracked at the claw tip, "
          "which reads low.", "",
          "`measured` is the ground speed the feet imply at 1x playback. The plugin plays a clip at "
          "speed / animSpeed (clamped 0.3-2.5x), so animSpeed should match `measured`.", "",
          "`skate` is the spread of the foot speed during stance: near 0 is a clean plant, above 0.3 the foot "
          "keeps sliding whatever animSpeed is set to.", "",
          "| Species | Clip | cfg animSpeed | measured m/s | cfg/measured | creature speed | skate |", "|---|---|---|---|---|---|---|"]
    for r in report:
        for m in r["models"]:
            for k, ns in m.get("footslide", {}).items():
                L.append("| %s | %s (%s) | %s | %.2f%s | %s | %s | %.2f |" % (
                    r["display"], ns["clip"], k.replace("Anim", ""), ns.get("cfg_native") or "-", ns["speed"],
                    " (low confidence)" if ns.get("confidence") == "low" else "",
                    ns.get("native_vs_measured", "-"), ns.get("creature_speed") or "-", ns["skate"]))
    L += ["", "## Clips shared by more than two models (identical data)", "",
          "| Clip | Length | Moving bones | Models |", "|---|---|---|---|"]
    for (cn, keys, deg, length, moving, nb), models in sorted(shared.items(), key=lambda x: -len(x[1])):
        L.append("| %s | %.2f s | %d / %d | %d: %s |" % (cn, length, moving, nb, len(models), ", ".join(models)))
    open(path, "w", encoding="utf-8").write("\n".join(L) + "\n")

if __name__ == "__main__":
    main()
