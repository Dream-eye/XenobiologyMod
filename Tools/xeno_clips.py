#!/usr/bin/env python3
"""xeno_clips.py - author animation clips straight into an existing creature .mu.

The mesh, skin, textures and every other byte of the model stay exactly as they are; only
the Animation block is rewritten (existing clips kept, new or replaced clips appended).
Clips are written in model space ("lift the left wing 30 degrees", "pitch the body nose-down"),
using each bone's rest pose from the .mu, so no Blender is needed.

Used by the Model & Animation Polish roadmap (Phase 2 templates). Library use:
    import xeno_clips as XC
    rig = XC.Rig("path/to/model.mu")
    def hover(t): ...return {"wing1L": [("lift", 30)], "body": [("pitch", 8)]}, (0, 0.02, 0)
    rig.add_clip("hover", hover, length=2.0, samples_per_sec=30)
    rig.save("path/to/model.mu")       # writes a .bak next to it first unless backup=False

Pose dictionary: bone -> list of (op, degrees), applied in order, about the bone's pivot:
    lift   raise the bone's tip (wings, tails, legs)         sweep  move the tip backward
    twist  roll about the bone's own length (leading edge up) pitch  nose up (model axis)
    yaw    turn toward the creature's left (model up axis)    roll   bank right side down
    out    swing the tip away from the midline (mandibles)    yaw_up raw right-hand turn about +Y (IK)
plus an optional body offset in metres (right, up, forward) applied to the root bone's position.
"""
import math, os, shutil, struct, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import xeno_audit as XA

# --------------------------------------------------------------------------- binary writing
def _s(txt):
    b = txt.encode("utf-8"); n = len(b); out = bytearray()
    while True:
        c = n & 127; n >>= 7
        out.append(c | (128 if n else 0))
        if not n: break
    return bytes(out) + b

def write_anim_block(clips, default, autoplay):
    """Serialise an Animation component body (everything after the entry-type int)."""
    out = [struct.pack("<i", len(clips))]
    for c in clips:
        out.append(_s(c.name)); out.append(struct.pack("<3f", *c.lbCenter)); out.append(struct.pack("<3f", *c.lbSize))
        out.append(struct.pack("<i", c.wrap)); out.append(struct.pack("<i", len(c.curves)))
        for cu in c.curves:
            out.append(_s(cu.path)); out.append(_s(cu.prop))
            out.append(struct.pack("<i", cu.type)); out.append(struct.pack("<2i", *cu.wrapMode))
            n = len(cu.t)
            out.append(struct.pack("<i", n))
            k = np.zeros((n, 5), np.uint32)
            k[:, :4] = np.stack([cu.t, cu.v, cu.tin, cu.tout], 1).astype(np.float32).view(np.uint32)
            k[:, 4] = np.asarray(cu.mode, np.int64).astype(np.uint32)
            out.append(k.astype("<u4").tobytes())
    out.append(_s(default)); out.append(struct.pack("<B", autoplay))
    return b"".join(out)

# --------------------------------------------------------------------------- maths
def axis_angle(k, deg):
    k = np.asarray(k, float); k = k / (np.linalg.norm(k) + 1e-12); a = math.radians(deg)
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + math.sin(a) * K + (1 - math.cos(a)) * K @ K

def mat_quat(m):
    t = m[0, 0] + m[1, 1] + m[2, 2]
    if t > 0:
        s = math.sqrt(t + 1.0) * 2; w = 0.25 * s
        x = (m[2, 1] - m[1, 2]) / s; y = (m[0, 2] - m[2, 0]) / s; z = (m[1, 0] - m[0, 1]) / s
    elif m[0, 0] > m[1, 1] and m[0, 0] > m[2, 2]:
        s = math.sqrt(1.0 + m[0, 0] - m[1, 1] - m[2, 2]) * 2; w = (m[2, 1] - m[1, 2]) / s
        x = 0.25 * s; y = (m[0, 1] + m[1, 0]) / s; z = (m[0, 2] + m[2, 0]) / s
    elif m[1, 1] > m[2, 2]:
        s = math.sqrt(1.0 + m[1, 1] - m[0, 0] - m[2, 2]) * 2; w = (m[0, 2] - m[2, 0]) / s
        x = (m[0, 1] + m[1, 0]) / s; y = 0.25 * s; z = (m[1, 2] + m[2, 1]) / s
    else:
        s = math.sqrt(1.0 + m[2, 2] - m[0, 0] - m[1, 1]) * 2; w = (m[1, 0] - m[0, 1]) / s
        x = (m[0, 2] + m[2, 0]) / s; y = (m[1, 2] + m[2, 1]) / s; z = 0.25 * s
    q = np.array([x, y, z, w]); return q / np.linalg.norm(q)

def rot_only(m3):
    return m3 / np.linalg.norm(m3, axis=0, keepdims=True)

# --------------------------------------------------------------------------- rig
class Rig:
    def __init__(self, path):
        self.path = path
        self.M = M = XA.read_mu(path)
        if not hasattr(M, "anim_span"): raise ValueError("model has no Animation component")
        self.poser = XA.Poser(M)
        W = self.poser.world(None, 0.0)
        self.idx = {id(n): k for k, n in enumerate(M.nodes)}
        self.W = W
        self.bones = {b.name: b for b in XA.bone_nodes(M)}
        owner = M.anim_owner
        self.owner = owner
        self.template = M.clips[0] if M.clips else None
        # model-space frame: up = +Y; forward = from the body/root toward the head, horizontal
        def wpos(name): return W[self.idx[id(M.byname[name])]][:3, 3]
        head = next((n for n in ("head", "neck") if n in self.bones), None)
        tailb = next((n for n in ("tail2", "tail1", "abdomen") if n in self.bones), None)
        root = next(iter(self.bones.values()))
        self.root_bone = "body" if "body" in self.bones else root.name
        up = np.array([0.0, 1.0, 0.0])
        if head and tailb: f = wpos(head) - wpos(tailb)
        elif head: f = wpos(head) - wpos(self.root_bone)
        else: f = np.array([0.0, 0.0, 1.0])
        f[1] = 0; f = f / (np.linalg.norm(f) + 1e-12)
        self.up, self.fwd = up, f
        self.right = np.cross(f, up)            # whichever handedness: "right" is fwd x up in this frame
        # length of the creature along fwd, for scaling offsets
        allv = np.concatenate([(W[self.idx[id(s)]] @ np.c_[s.skin[1].verts, np.ones(len(s.skin[1].verts))].T).T[:, :3]
                               for s in M.skins if s.skin[1].verts is not None])
        self.length = float(np.ptp(allv @ f)); self.span = float(np.ptp(allv @ self.right))
        self.height = float(np.ptp(allv[:, 1]))

    def wrot(self, name): return rot_only(self.W[self.idx[id(self.M.byname[name])]][:3, :3])
    def wpos(self, name): return self.W[self.idx[id(self.M.byname[name])]][:3, 3]

    def bone_dir(self, name):
        b = self.M.byname[name]
        kids = [k for k in b.kids if k.name in self.bones]
        if kids: d = self.wpos(kids[0].name) - self.wpos(name)
        elif b.parent is not None and b.parent.name in self.bones: d = self.wpos(name) - self.wpos(b.parent.name)
        else: d = self.fwd
        return d / (np.linalg.norm(d) + 1e-12)

    def model_rot(self, name, ops):
        """Model-space rotation matrix for a list of (op, degrees) about this bone."""
        R = np.eye(3); d = self.bone_dir(name)
        for op, deg in ops:
            if op == "matrix":                                                 # a ready-made model-space rotation
                R = np.asarray(deg, float) @ R; continue
            if not deg: continue
            if op == "lift": k = np.cross(d, self.up)
            elif op == "sweep": k = np.cross(d, -self.fwd)
            elif op == "twist":
                s = np.sign(np.dot(np.cross(d, self.fwd), self.up)) or 1.0; k = s * d
            elif op == "pitch": k = np.cross(self.fwd, self.up)          # (fwd x up) x fwd = up: nose rises
            elif op == "yaw": k = self.up if np.dot(np.cross(self.up, self.fwd), -self.right) > 0 else -self.up
            elif op == "roll": k = self.fwd if np.dot(np.cross(self.fwd, self.right), -self.up) > 0 else -self.fwd
            elif op == "yaw_up": k = self.up                                   # raw: right-hand turn about +Y
            elif op == "out":                                                  # swing the tip away from the midline
                side = np.sign(np.dot(self.wpos(name), self.right)) or 1.0
                k = self.up if np.dot(np.cross(self.up, d), side * self.right) > 0 else -self.up
            else: raise ValueError(op)
            if np.linalg.norm(k) < 1e-6: continue
            R = axis_angle(k, deg) @ R
        return R

    def local_quat(self, name, ops):
        n = self.M.byname[name]
        q_rest = np.array(n.rot, float)
        Rw = self.wrot(name)
        D = Rw.T @ self.model_rot(name, ops) @ Rw
        Lr = XA.quat_mat(q_rest)
        return mat_quat(Lr @ D)

    def root_position(self, offset):
        """Rest local position of the root bone plus a model-space offset (right, up, forward)."""
        n = self.M.byname[self.root_bone]
        off = offset[0] * self.right + offset[1] * self.up + offset[2] * self.fwd
        P = self.W[self.idx[id(n.parent)]] if n.parent is not None else np.eye(4)
        return np.array(n.pos, float) + np.linalg.inv(P[:3, :3]) @ off

    def build_clip(self, name, fn, length, samples_per_sec=30, template=None, loop=True):
        """fn(u) with u in [0,1) -> (pose dict, offset). Loops: the last key repeats the first.
        pose may carry "__scale__": {bone: scalar or (x, y, z)} to key local scale on those bones.
        loop=False (one-shot clips held on their last frame, e.g. dieAnim): the last key is fn(1.0) and the end
        tangents are one-sided."""
        tmpl = template or self.template
        n = max(4, int(round(length * samples_per_sec)))
        ts = np.linspace(0.0, length, n + 1)
        bones = list(self.bones)
        owner_path = self.owner.path
        def rel(b):
            p = self.M.byname[b].path
            return p[len(owner_path) + 1:] if owner_path and p.startswith(owner_path + "/") else p
        Q = {b: np.zeros((n + 1, 4)) for b in bones}
        POS = np.zeros((n + 1, 3))
        SCL = {}                                              # bone -> (n+1, 3), only for bones the pose scales
        for i, t in enumerate(ts):
            u = ((t / length) % 1.0 if i < n else 0.0) if loop else t / length    # exact loop closure
            pose, off = fn(u)
            sc = pose.get("__scale__") or {}
            for b, v in sc.items():
                if b not in SCL: SCL[b] = np.tile(np.array(self.M.byname[b].scl, float), (n + 1, 1))
                SCL[b][i] = np.broadcast_to(np.asarray(v, float), (3,))
            for b in bones:
                q = self.local_quat(b, pose.get(b, []))
                if i and np.dot(q, Q[b][i - 1]) < 0: q = -q    # keep quaternions continuous
                Q[b][i] = q
            POS[i] = self.root_position(off or (0, 0, 0))
        # hemisphere fix at the loop seam: last key equals the first exactly
        if loop:
            for b in bones: Q[b][n] = Q[b][0] if np.dot(Q[b][0], Q[b][n - 1]) >= 0 else Q[b][0]
        c = XA.Clip(name, tmpl.wrap); c.lbCenter = tmpl.lbCenter; c.lbSize = tmpl.lbSize; c.length = length
        def curve(path, prop, vals):
            cu = XA.Curve(); cu.path = path; cu.prop = prop; cu.type = 0; cu.wrapMode = (8, 8)
            cu.t = ts.copy(); cu.v = np.asarray(vals, float)
            # smooth tangents: central differences, wrapping across the loop
            dv = np.zeros_like(cu.v); h = length / n
            core = cu.v[:-1]
            if loop:
                nxt = np.roll(core, -1); prv = np.roll(core, 1)
                dv[:-1] = (nxt - prv) / (2 * h); dv[-1] = dv[0]
            else:
                dv[1:-1] = (cu.v[2:] - cu.v[:-2]) / (2 * h)
                dv[0] = (cu.v[1] - cu.v[0]) / h; dv[-1] = (cu.v[-1] - cu.v[-2]) / h
            cu.tin = dv.copy(); cu.tout = dv.copy(); cu.mode = np.zeros(n + 1, np.int64)
            return cu
        for b in bones:
            p = rel(b)
            for j, ax in enumerate("xyzw"):
                c.curves.append(curve(p, "m_LocalRotation." + ax, Q[b][:, j]))
            if b == self.root_bone:
                for j, ax in enumerate("xyz"):
                    c.curves.append(curve(p, "m_LocalPosition." + ax, POS[:, j]))
            if b in SCL:                                      # e.g. the factory birds swap wing and folded-wing meshes by scale
                for j, ax in enumerate("xyz"):
                    c.curves.append(curve(p, "m_LocalScale." + ax, SCL[b][:, j]))
        return c

    def add_clip(self, name, fn, length, samples_per_sec=30, replace=True, loop=True):
        c = self.build_clip(name, fn, length, samples_per_sec, loop=loop)
        clips = [x for x in self.M.clips if not (replace and x.name == name)]
        clips.append(c); self.M.clips = clips; self.M.clipmap = {x.name: x for x in clips}
        return c

    def to_bytes(self):
        a, b = self.M.anim_span
        body = write_anim_block(self.M.clips, self.M.anim_default, self.M.anim_autoplay)
        return self.M.data[:a] + body + self.M.data[b:]

    def save(self, out=None, backup=True):
        out = out or self.path
        if backup and os.path.isfile(out) and out == self.path:
            shutil.copy2(out, out + ".bak")
        data = self.to_bytes()
        with open(out, "wb") as fh: fh.write(data)
        return len(data)

def roundtrip_ok(path):
    """True if re-serialising the untouched clips reproduces the file byte for byte."""
    M = XA.read_mu(path); a, b = M.anim_span
    return M.data[a:b] == write_anim_block(M.clips, M.anim_default, M.anim_autoplay)

if __name__ == "__main__":
    for p in sys.argv[1:]:
        print(p, "round-trip", "OK" if roundtrip_ok(p) else "MISMATCH")
