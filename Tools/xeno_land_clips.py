#!/usr/bin/env python3
"""xeno_land_clips.py - Phase 3.5: real `land` clips for flyers whose land clip was a copy of takeoff.

CreatureController enters Landing about 2 m above the ground and plays landAnim once over FLIGHT landTime. A land
clip has to start from the air pose and end on the idle pose the creature goes into next, so it is built by
blending the model's own clips:

    0.00-0.45   the air pose (glideAnim, or the flapping clip for insect wings) with a flare added on top:
                body pitched nose-up, wings cupped forward (gliders) or beating hard (insects), legs reaching down
    0.45-0.55   touchdown: the legs take the weight, a dip and a bounce, wings still half open
    0.55-1.00   the wings fold and the body settles into the first frame of idleAnim

    spiketail, tritail   wing-armed gliders (upperarm/forearm/hand + spars), two legs
    cimexsporewing       hexapod with insect wings (wingL0/L1); uses its `fly` clip for the flapping

Usage: python xeno_land_clips.py --gamedata <GameData> [--out <dir>] [--write]
"""
import argparse, glob, math, os, shutil, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import xeno_clips as XC
import xeno_audit as XA
import xeno_hex_clips as XH

TWO_PI = 2 * math.pi
ease = XH.ease
def bump(u, a, b, c):
    return ease((u - a) / max(1e-6, b - a)) * (1 - ease((u - b) / max(1e-6, c - b)))
TARGETS = {"spiketail": "glider", "tritail": "glider", "cimexsporewing": "insect"}


class Sampler:
    """local rotations and root position of an existing clip, as model-space deltas usable as ("matrix", R)"""
    def __init__(self, rig):
        self.rig = rig; self.M = rig.M; self.P = XA.Poser(rig.M)
        self.ch = {}
    def _ch(self, clip):
        if clip.name not in self.ch: self.ch[clip.name] = self.P.channels(clip)
        return self.ch[clip.name]
    def quat(self, clip, bone, t):
        n = self.M.byname[bone]; c = self._ch(clip).get(id(n), {})
        q = np.array([XA.eval_curve(c["m_LocalRotation." + a], t) if ("m_LocalRotation." + a) in c else n.rot[k]
                      for k, a in enumerate("xyzw")], float)
        return q / np.linalg.norm(q)
    def scales(self, clip, t):
        """bone -> local scale for every bone the clip scales"""
        out = {}
        for b in self.rig.bones:
            n = self.M.byname[b]; c = self._ch(clip).get(id(n), {})
            if "m_LocalScale.x" in c:
                out[b] = tuple(XA.eval_curve(c["m_LocalScale." + a], t) if ("m_LocalScale." + a) in c else n.scl[k] for k, a in enumerate("xyz"))
        return out
    def root_off(self, clip, t):
        rig = self.rig; n = self.M.byname[rig.root_bone]; c = self._ch(clip).get(id(n), {})
        p = np.array([XA.eval_curve(c["m_LocalPosition." + a], t) if ("m_LocalPosition." + a) in c else n.pos[k]
                      for k, a in enumerate("xyz")], float)
        Pm = rig.W[rig.idx[id(n.parent)]] if n.parent is not None else np.eye(4)
        d = Pm[:3, :3] @ (p - np.array(n.pos, float))
        return np.array([d @ rig.right, d @ rig.up, d @ rig.fwd])

def slerp(a, b, w):
    if np.dot(a, b) < 0: b = -b
    d = float(np.clip(np.dot(a, b), -1, 1))
    if d > 0.9995: q = a + w * (b - a); return q / np.linalg.norm(q)
    th = math.acos(d); s = math.sin(th)
    return (math.sin((1 - w) * th) * a + math.sin(w * th) * b) / s

def to_model(rig, bone, q):
    n = rig.M.byname[bone]
    D = XA.quat_mat(np.array(n.rot, float)).T @ XA.quat_mat(q)
    Rw = rig.wrot(bone)
    return Rw @ D @ Rw.T


def make(rig, kind):
    S = Sampler(rig); M = rig.M
    idle = M.clipmap["idle"]
    air = M.clipmap.get("glide") if kind == "glider" else M.clipmap.get("fly")
    bones = list(rig.bones)
    has = lambda b: b in rig.bones

    def flare_ops(u):
        f = bump(u, 0.0, 0.35, 0.6)                    # flare builds, peaks before touchdown, released after
        td = bump(u, 0.42, 0.5, 0.62)                  # touchdown compression
        legs = bump(u, 0.1, 0.4, 0.75)                 # legs reach down, then fold into the idle stance
        ops = {}
        if kind == "glider":
            ops[rig.root_bone] = [("pitch", 12 * f - 4 * td)]
            for s in ("L", "R"):
                ops["upperarm" + s] = [("sweep", 18 * f), ("lift", 14 * f)]
                ops["forearm" + s] = [("lift", -10 * f)]
                ops["hand" + s] = [("lift", -12 * f)]
                ops["thigh" + s] = [("pitch", 30 * legs - 12 * td)]
                ops["shin" + s] = [("pitch", -20 * legs + 25 * td)]
                ops["foot" + s] = [("pitch", 15 * legs)]
            for i in range(1, 6):
                if has("tail%d" % i): ops["tail%d" % i] = [("pitch", -4 * f)]
            if has("neck1"): ops["neck1"] = [("pitch", -10 * f)]
            if has("head"): ops["head"] = [("pitch", -8 * f + 6 * td)]
        else:
            ops[rig.root_bone] = [("pitch", 16 * f - 4 * td)]
            for s in ("L", "R"):
                for k in "012":
                    if has("fem%s%s" % (s, k)): ops["fem%s%s" % (s, k)] = [("lift", -18 * legs + 10 * td)]
                    if has("tib%s%s" % (s, k)): ops["tib%s%s" % (s, k)] = [("lift", -15 * legs)]
            if has("abdomen"): ops["abdomen"] = [("lift", -10 * f)]
        return ops

    def land(u):
        w_air = 1 - ease((u - 0.45) / 0.5)           # air pose fades out after touchdown
        ta = (u * 3.0 % 1.0) * air.length if kind == "insect" else min(u, 0.5) * air.length * 0.5
        add = flare_ops(u)
        P = {}
        for b in bones:
            q = slerp(S.quat(idle, b, 0.0), S.quat(air, b, ta), w_air)
            R = to_model(rig, b, q)
            if b in add: R = rig.model_rot(b, add[b]) @ R
            P[b] = [("matrix", R)]
        off = w_air * S.root_off(air, ta) + (1 - w_air) * S.root_off(idle, 0.0)
        td = bump(u, 0.42, 0.5, 0.62)
        h = max(0.0, float(np.ptp([rig.wpos(b)[1] for b in bones])))
        off = off + np.array([0.0, -0.06 * h * td, 0.0])
        return P, tuple(off)
    return land


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gamedata", required=True); ap.add_argument("--out", default=None)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    for f in sorted(glob.glob(os.path.join(a.gamedata, "**", "*.mu"), recursive=True)):
        st = os.path.splitext(os.path.basename(f))[0]
        if st not in TARGETS or os.sep + "Models" + os.sep not in f: continue
        rig = XC.Rig(f)
        L = rig.M.clipmap["land"].length
        rig.add_clip("land", make(rig, TARGETS[st]), L, samples_per_sec=60, loop=False)
        print("%-15s land %.1fs rebuilt (%s)" % (st, L, TARGETS[st]))
        if a.out:
            dst = os.path.join(a.out, os.path.relpath(f, a.gamedata)); os.makedirs(os.path.dirname(dst), exist_ok=True)
            rig.save(dst, backup=False)
        elif a.write:
            ksp = os.path.dirname(os.path.normpath(a.gamedata))
            bdir = os.path.join(ksp, "XenobiologyDev", "backup", "land_before_phase3"); os.makedirs(bdir, exist_ok=True)
            bk = os.path.join(bdir, os.path.basename(f))
            if not os.path.exists(bk): shutil.copy2(f, bk)
            rig.save(f, backup=False)

if __name__ == "__main__":
    main()
