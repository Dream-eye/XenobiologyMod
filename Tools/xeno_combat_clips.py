#!/usr/bin/env python3
"""xeno_combat_clips.py - Phase 3.1/3.2: attack clips for the species that had ATTACK but no attackAnim,
plus roar and breathing idle for the Kaiju.

Attack clips are played once by CreatureRig (WrapMode.ClampForever), stretched to the ATTACK `duration`, and the
damage lands at `hitTime` (normalised). Every attack clip here is authored on a 0..1 timeline with the blow at that
species' hitTime and returns to the rest pose at the end.

    wolf            lunge  crouch, pounce with the forelegs reaching, head up then a snapping bite and a shake
    kaiju (3)       stomp  rear up on the hind legs (forelegs folded, middle legs tucked), slam down at hitTime,
                           head driven down on impact. Hind feet are held in place.
                    roar   half-rear, neck and head thrown up with a shudder, tail lashing (roarAnim)
                    breathe heavy idle: slow neck and head sway, tail sway, an occasional head shake (idleAnim)
    shasta, abyssaldrake   the Phase 2.3 fish set (hover/cruise/dart/startle) plus
                    bite   a two-beat burst forward, snout open, snap at hitTime, a head shake, glide back
    swan            wingbeat  wings thrown open and beating (taken from its own flap clip), neck drawn back and
                           struck forward at hitTime, a hop forward

Usage: python xeno_combat_clips.py --gamedata <GameData> [--out <dir>] [--only a,b] [--write]
"""
import argparse, glob, math, os, random, re, shutil, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import xeno_clips as XC
import xeno_audit as XA
import xeno_hex_clips as XH
import xeno_mammal_clips as XM
import xeno_fish_clips as XF

TWO_PI = 2 * math.pi
ease, window = XM.ease, XM.window
TARGETS = {"wolf": "wolf", "kaiju_forest": "kaiju", "kaiju_desert": "kaiju", "kaiju_tundra": "kaiju",
           "shasta": "biter", "abyssaldrake": "biter", "swan": "swan"}

def bump(u, a, b, c):
    """0 before a, eases to 1 at b, back to 0 at c"""
    return ease((u - a) / max(1e-6, b - a)) * (1 - ease((u - b) / max(1e-6, c - b)))

def attack_params(text, name):
    i = text.find("name = " + name)
    if i < 0: return 1.0, 0.4
    j = text.find("ATTACK", i); k = text.find("}", j)
    blk = text[j:k] if j > 0 and j - i < 6000 else ""
    g = lambda key, d: float((re.search(key + r"\s*=\s*([0-9.]+)", blk) or [None, d])[1])
    return g("duration", 1.0), g("hitTime", 0.4)


# ----------------------------------------------------------------------------------------------- quadrupeds
def wolf_clips(rig, hit):
    Mm = XM.Mammal(rig); R = Mm.R
    L = float(np.linalg.norm(rig.wpos("head") - rig.wpos("tail1"))); H = Mm.H
    def lunge(u):
        c = bump(u, 0.02, 0.22, hit - 0.08)                       # crouch
        l = ease((u - (hit - 0.12)) / 0.12) * (1 - ease((u - (hit + 0.15)) / (0.85 - hit)))   # pounce
        op = bump(u, hit - 0.14, hit - 0.04, hit)                 # head tips up (jaws open)
        bite = bump(u, hit - 0.03, hit, hit + 0.06)
        shake = 12 * math.sin(TWO_PI * 5 * u) * window(u, hit + 0.02, hit + 0.18, 0.04)
        neck_p = -14 * c + 6 * l
        absolute = {"body": R(pitch=-3 * c + 7 * l),
                    "neck": R(pitch=neck_p),
                    "head": R(pitch=neck_p + 4 * c + 16 * op - 12 * bite, roll=shake, yaw=0.4 * shake)}
        rel = {}
        for s in ("L", "R"):
            rel["upF" + s] = [("pitch", 34 * l - 10 * c)]
            rel["loF" + s] = [("pitch", -26 * l + 18 * c)]
            rel["ftF" + s] = [("pitch", -10 * l)]
        for i, b in enumerate(("tail1", "tail2", "tail3")):
            rel[b] = [("pitch", -14 * l + 6 * c), ("yaw", 4 * math.sin(TWO_PI * 3 * u) * c)]
        off = (0.0, -0.07 * H * c + 0.05 * H * l, -0.04 * L * c + 0.22 * L * l)
        return Mm.pose(absolute, rel), off
    return [("lunge", lunge, 1.0)]


def kaiju_clips(rig, hit, stem):
    Mm = XM.Mammal(rig); R = Mm.R
    rnd = random.Random(sum(ord(c) * (i + 5) for i, c in enumerate(stem)))
    H = Mm.H
    hip = 0.5 * (rig.wpos("upHL") + rig.wpos("upHR")) - rig.wpos("body")
    def hold_hips(theta):
        """root offset (right, up, fwd) that keeps the hind hips where they were when the body pitches"""
        d = R(pitch=theta) @ hip - hip
        return (-float(d @ rig.right), -float(d @ rig.up), -float(d @ rig.fwd))

    def stomp(u):
        rise = ease(u / (hit - 0.12)) * (1 - ease((u - (hit - 0.12)) / 0.12))      # up, then dropping by hit
        slam = bump(u, hit - 0.06, hit + 0.02, hit + 0.3)
        settle = 1 - ease((u - (hit + 0.1)) / (0.95 - hit - 0.1))
        theta = 24 * rise - 4 * slam
        neck_p = 26 * rise - 14 * slam
        absolute = {"body": R(pitch=theta), "neck": R(pitch=theta + neck_p),
                    "head": R(pitch=theta + neck_p + 14 * rise - 10 * slam,
                              roll=3 * math.sin(TWO_PI * 9 * u) * slam)}
        rel = {}
        for s in ("L", "R"):
            rel["upF" + s] = [("pitch", 42 * rise + 12 * slam * settle)]
            rel["loF" + s] = [("pitch", -72 * rise)]
            rel["ftF" + s] = [("pitch", -20 * rise)]
            rel["upM" + s] = [("pitch", 22 * rise)]
            rel["loM" + s] = [("pitch", -38 * rise)]
        for i, b in enumerate(("tail1", "tail2", "tail3")):
            rel[b] = [("pitch", -theta * (0.7 if i == 0 else 0.1)), ("yaw", 6 * math.sin(TWO_PI * 2 * u + i) * rise)]
        o = hold_hips(theta)
        return Mm.pose(absolute, rel), (o[0], o[1] - 0.025 * H * slam, o[2])

    def roar(u):
        r = bump(u, 0.05, 0.25, 0.85)
        shud = math.sin(TWO_PI * 22 * u) * window(u, 0.25, 0.7, 0.05)
        theta = 8 * r
        neck_p = 22 * r
        absolute = {"body": R(pitch=theta), "neck": R(pitch=theta + neck_p, yaw=3 * shud),
                    "head": R(pitch=theta + neck_p + 26 * r, roll=4 * shud, yaw=5 * shud)}
        rel = {}
        for s in ("L", "R"):
            rel["upF" + s] = [("pitch", 10 * r)]
            rel["loF" + s] = [("pitch", -14 * r)]
        lash = 26 * math.sin(TWO_PI * 3 * u) * r
        for i, b in enumerate(("tail1", "tail2", "tail3")):
            rel[b] = [("pitch", -theta * (0.8 if i == 0 else 0.0)), ("yaw", lash * (0.4 + 0.3 * i))]
        return Mm.pose(absolute, rel), hold_hips(theta)

    look = rnd.uniform(14, 22) * (1 if rnd.random() < 0.5 else -1)
    def breathe(u):
        br = math.sin(TWO_PI * 2 * u)                              # two slow breaths per loop
        sway = 6 * math.sin(TWO_PI * u)
        shake = 6 * math.sin(TWO_PI * 18 * u) * window(u, 0.62, 0.7, 0.03)
        turn = look * window(u, 0.3, 0.5, 0.08)
        neck_p = 3 * br - 2
        absolute = {"neck": R(pitch=neck_p, yaw=0.5 * (sway + turn)),
                    "head": R(pitch=neck_p - 2 * br, yaw=sway + turn, roll=shake)}
        rel = {}
        for i, b in enumerate(("tail1", "tail2", "tail3")):
            rel[b] = [("yaw", 7 * math.sin(TWO_PI * u - 0.6 * i) * (0.5 + 0.3 * i)), ("pitch", 1.5 * br)]
        return Mm.pose(absolute, rel), (0.0, 0.0, 0.0)
    return [("stomp", stomp, 2.0), ("roar", roar, 4.0), ("breathe", breathe, 8.0)]


# ----------------------------------------------------------------------------------------------- fish biters
def biter_clips(rig, hit, stem, size):
    clips, Tb = XF.make(rig, stem, "carangi", size)
    L = rig.length
    A = dict(body=2.5, tail1=7, tail2=14, fin=18)
    def bite(u):
        P = {}
        burst = 1 - ease((u - (hit - 0.05)) / 0.2)                # two hard tail beats up to the strike
        ph = TWO_PI * 2 * min(u, hit) / hit
        for i, b in enumerate(("body", "tail1", "tail2", "fin")):
            P[b] = [("yaw", 1.3 * A[b] * burst * math.sin(ph - 0.7 * i))]
        op = bump(u, hit - 0.2, hit - 0.05, hit)
        snap = bump(u, hit - 0.03, hit, hit + 0.08)
        shake = 9 * math.sin(TWO_PI * 6 * u) * window(u, hit + 0.02, hit + 0.2, 0.04)
        P["head"] = [("yaw", shake), ("pitch", 6 * op - 3 * snap)]
        P["beak"] = [("pitch", 14 * op - 4 * snap)]
        for s in ("pecL", "pecR"):
            P[s] = [("sweep", -40 * burst * ease(u / 0.1))]
        surge = ease(u / hit) * (1 - ease((u - hit - 0.05) / (0.95 - hit)))
        return P, (0.0, 0.0, 0.25 * L * surge)
    clips.append(("bite", bite, 1.0))
    return clips, Tb


# ----------------------------------------------------------------------------------------------- swan
def swan_clips(rig, hit):
    M = rig.M; P0 = XA.Poser(M)
    flap = M.clipmap.get("flap")
    wings = [b for b in rig.bones if b.startswith(("wing", "fold"))]
    ch = P0.channels(flap) if flap else {}
    def local_at(name, t):
        n = M.byname[name]; c = ch.get(id(n), {})
        q = [XA.eval_curve(c["m_LocalRotation." + a], t) if ("m_LocalRotation." + a) in c else n.rot[k]
             for k, a in enumerate("xyzw")]
        return np.array(q, float)
    def delta_from_local(name, q):
        n = M.byname[name]; Lr = XA.quat_mat(np.array(n.rot, float)); Lq = XA.quat_mat(q / np.linalg.norm(q))
        D = Lr.T @ Lq; Rw = rig.wrot(name)
        return Rw @ D @ Rw.T
    def slerp_mat(Rm, w):
        q = XC.mat_quat(Rm); q = q if q[3] >= 0 else -q
        ang = 2 * math.acos(min(1.0, q[3])); s = math.sin(ang / 2)
        if s < 1e-9: return np.eye(3)
        ax = q[:3] / s
        return XA.quat_mat(np.r_[ax * math.sin(ang * w / 2), math.cos(ang * w / 2)])
    L = float(np.linalg.norm(rig.wpos("head") - rig.wpos("tail")))
    def wingbeat(u):
        w = window(u, 0.1, 0.72, 0.08)
        P = {}
        if flap:
            t = (((u - 0.06) / 0.6) * 2.0 % 1.0) * flap.length     # two wingbeats
            for b in wings:
                P[b] = [("matrix", slerp_mat(delta_from_local(b, local_at(b, t)), w))]
        back = bump(u, 0.02, hit - 0.12, hit - 0.02)
        strike = bump(u, hit - 0.06, hit, hit + 0.2)
        for i, b in enumerate(("neck1", "neck2", "neck3")):
            P[b] = [("pitch", 10 * back * (1 if i else 0.5) - 16 * strike * (1.2 if i == 0 else 0.8))]
        P["head"] = [("pitch", 12 * strike - 6 * back), ("yaw", 6 * math.sin(TWO_PI * 7 * u) * strike)]
        P["body"] = [("pitch", 8 * w - 6 * strike)]
        P["tail"] = [("pitch", -10 * w)]
        # the factory bird swaps meshes by scale: open wings (wing1) while they beat, folded wings (fold) otherwise
        out = w > 0.02
        P["__scale__"] = {}
        for s in ("L", "R"):
            if "wing1" + s in rig.bones: P["__scale__"]["wing1" + s] = 1.0 if out else 0.02
            if "fold" + s in rig.bones: P["__scale__"]["fold" + s] = 0.02 if out else 1.0
        hop = math.sin(math.pi * min(1.0, max(0.0, (u - 0.15) / 0.55)))
        return P, (0.0, 0.08 * L * hop, 0.2 * L * strike - 0.05 * L * back)
    return [("wingbeat", wingbeat, 1.0)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gamedata", required=True); ap.add_argument("--out", default=None)
    ap.add_argument("--only", default=""); ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    only = set(x for x in a.only.split(",") if x)
    sp = XH.cfg_species(a.gamedata)
    cfgtext = {}
    files = {}
    for f in glob.glob(os.path.join(a.gamedata, "**", "*.mu"), recursive=True):
        st = os.path.splitext(os.path.basename(f))[0]
        if st in TARGETS and os.sep + "Models" + os.sep in f and (not only or st in only): files[st] = f
    ksp = os.path.dirname(os.path.normpath(a.gamedata))
    for st, f in sorted(files.items()):
        kind = TARGETS[st]
        rig = XC.Rig(f)
        e = sp.get(st, [{}])[0]
        cfg = e.get("cfg")
        if cfg and cfg not in cfgtext: cfgtext[cfg] = open(cfg, encoding="utf-8", newline="").read()
        dur, hit = attack_params(cfgtext.get(cfg, ""), e.get("name", ""))
        speeds = {}
        if kind == "wolf":
            clips = wolf_clips(rig, hit); anims = dict(attackAnim="lunge")
        elif kind == "kaiju":
            clips = kaiju_clips(rig, hit, st); anims = dict(attackAnim="stomp", roarAnim="roar", idleAnim="breathe")
        elif kind == "biter":
            size = rig.length * e.get("scale", 1.0)
            clips, Tb = biter_clips(rig, hit, st, size)
            anims = dict(idleAnim="hover", moveAnim="cruise", fleeAnim="dart", alertAnim="startle", attackAnim="bite")
            if "leapAnim" in e.get("anims", {}): anims["leapAnim"] = "dart"
            speeds = dict(moveAnimSpeed=round(e.get("speed", 1.0), 2), fleeAnimSpeed=round(e.get("flee", 3.0), 2))
        else:
            clips = swan_clips(rig, hit); anims = dict(attackAnim="wingbeat")
        for name, fn, L in clips:
            rig.add_clip(name, fn, L, samples_per_sec=(60 if L <= 2.0 else 30))
        print("%-14s %-6s ATTACK %.1fs hit %.2f  %s  %s" % (st, kind, dur, hit, ", ".join(n for n, _, _ in clips), anims))
        if a.out:
            dst = os.path.join(a.out, os.path.relpath(f, a.gamedata)); os.makedirs(os.path.dirname(dst), exist_ok=True)
            rig.save(dst, backup=False)
        elif a.write:
            bdir = os.path.join(ksp, "XenobiologyDev", "backup", "combat_before_phase3"); os.makedirs(bdir, exist_ok=True)
            bk = os.path.join(bdir, os.path.basename(f))
            if not os.path.exists(bk): shutil.copy2(f, bk)
            rig.save(f, backup=False)
            for c in set(x["cfg"] for x in sp.get(st, [])):
                t = open(c, encoding="utf-8", newline="").read()
                nt, k = XH.edit_cfg_text(t, st, anims, speeds)
                if k: open(c, "w", encoding="utf-8", newline="").write(nt)
    return 0

if __name__ == "__main__":
    main()
