#!/usr/bin/env python3
"""xeno_mammal_clips.py - Phase 2.5: new idle and alert clips for the factory quadruped/mammal rig
(body -> spine -> neck -> head; body -> tail1-3; spine -> upF/loF/ftF; body -> upH/loH/ftH, 19-20 bones).
Walk and run are left alone (the in-game A/B kept the shipped gait speeds). The factory clips are kept.

    vigil  (alertAnim)  prey: neck up, head level, the head turning in quick snaps then holding (scan-and-freeze),
                        tail raised with sharp flicks, one forefoot stamp per loop, faster breathing
                        predators (wolf, thornjaw, squamea): head low and forward, a fixed stare that tracks
                        slowly, tail held out stiff with the tip twitching
    graze  (idleAnim)   herbivores: head lowered until the muzzle reaches the grass (solved per species from the
                        mesh; the neck stops at 60 deg below horizontal; species with an upright, giraffe-like
                        neck (Dumori, Velanth, Dune Strider) browse at chest height instead), cropping nibbles and a slow sweep, then the head comes up to chew and look round,
                        tail swishing. Species that do not graze keep the factory idle.

Legs and the body root are never rotated, so the feet stay exactly where they are. The rig has no ear bones,
so the ears move with the head.
Usage: python xeno_mammal_clips.py --gamedata <GameData> [--out <dir>] [--only a,b] [--write]
"""
import argparse, glob, math, os, random, shutil, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import xeno_clips as XC
import xeno_hex_clips as XH       # cfg helpers (cfg_species, edit_cfg_text)

TWO_PI = 2 * math.pi
GRAZERS = {"pebbleback", "sporeback", "dumori", "saliofur", "velanth", "tidehopper", "glimmerback", "rockstrider",
           "snortle", "bison", "horse", "dunestrider", "archelon", "shorestega", "tidestilt", "capybara",
           "tharrow"}                                            # tharrow: six-legged draft animal on the Kaiju rig
PREY = GRAZERS | {"wavesprinter"}
PREDATORS = {"wolf", "thornjaw", "squamea"}
SPECIES = PREY | PREDATORS
NEED = {"body", "spine", "neck", "head", "tail1", "tail2", "tail3", "upFL", "loFL", "ftFL", "upFR", "loFR", "ftFR"}

def ease(x): return 0.5 - 0.5 * math.cos(math.pi * min(1.0, max(0.0, x)))
def window(u, a, b, ramp):
    """1 inside [a, b] with eased ramps of length `ramp` on either side (no wrap)"""
    return ease((u - a) / ramp) * (1 - ease((u - b) / ramp))

class Mammal:
    def __init__(self, rig):
        self.rig = rig
        M = rig.M; W = rig.W
        allv = np.concatenate([(W[rig.idx[id(s)]] @ np.c_[s.skin[1].verts, np.ones(len(s.skin[1].verts))].T).T[:, :3]
                               for s in M.skins if s.skin[1].verts is not None])
        f = rig.fwd
        self.ground = float(allv[:, 1].min())
        self.H = float(np.ptp(allv[:, 1]))
        self.tip = allv[int(np.argmax(allv @ f))]                # the muzzle: the forward-most point of the mesh
        self.order = []                                           # bones parent-first
        def walk(n):
            if n.name in rig.bones: self.order.append(n.name)
            for k in n.kids: walk(k)
        roots = [b for b in rig.bones.values() if b.parent is None or b.parent.name not in rig.bones]
        for r in roots: walk(r)
        self.parent = {b: (rig.bones[b].parent.name if rig.bones[b].parent is not None and rig.bones[b].parent.name in rig.bones else None) for b in rig.bones}

    def R(self, yaw=0.0, pitch=0.0, roll=0.0):
        return self.rig.model_rot("body", [("roll", roll), ("pitch", pitch), ("yaw", yaw)])

    def pose(self, absolute, relative):
        """absolute: bone -> model-space rotation relative to rest (the bone's final orientation);
        relative: bone -> ops in the parent's moved frame. Every other bone keeps its rest orientation in model
        space, which pins the legs."""
        cum, P = {}, {}
        for b in self.order:
            par = self.parent[b]; C = cum[par] if par else np.eye(3)
            if b in absolute: Rm = C.T @ absolute[b]
            elif b in relative: Rm = self.rig.model_rot(b, relative[b])
            else: Rm = C.T                                        # hold the rest orientation in model space
            P[b] = [("matrix", Rm)]
            cum[b] = C @ Rm
        return P

    def graze_angles(self):
        """neck and head pitch (deg, absolute, negative = down) that put the muzzle near the ground"""
        r = self.rig
        N, Hd, T = r.wpos("neck"), r.wpos("head"), self.tip
        target = self.ground + 0.04 * self.H
        best = None
        # limits are on the final direction, not the change: the neck may point at most 60 deg below horizontal
        # and the muzzle at most 85 deg, so the neck never hangs straight down. Species whose neck is short for
        # their legs (dumori, tidestilt...) end up browsing low plants instead of reaching the ground.
        el = lambda v: math.degrees(math.asin(max(-1.0, min(1.0, float(v[1]) / (np.linalg.norm(v) + 1e-12)))))
        en, eh = el(Hd - N), el(T - Hd)
        floor = 10.0 if en > 55 else -60.0          # upright, giraffe-like necks browse at chest height
        self.browse = en > 55
        for n in range(0, 121):
            a = -float(n)
            if en + a < floor: break
            h = max(a - 25, -85.0 - eh)
            Rn = self.R(pitch=a); Rh = self.R(pitch=h)
            hd = N + Rn @ (Hd - N); t = hd + Rh @ (T - Hd)
            best = (a, h, float(t[1]))
            if t[1] <= target: break
        return best


def make(rig, stem, e):
    rnd = random.Random(sum(ord(c) * (i + 11) for i, c in enumerate(stem)))
    j = lambda a, b: rnd.uniform(a, b)
    Mm = Mammal(rig); R = Mm.R
    pred = stem in PREDATORS
    clips = []

    def tail(P, yaw_deg, raise_deg, flick=0.0, phase=0.0):
        for i, b in enumerate(("tail1", "tail2", "tail3")):
            P[b] = [("yaw", yaw_deg * (0.5 + 0.35 * i) + flick * (i + 1) * 0.6), ("pitch", -raise_deg * (1.0 - 0.3 * i))]

    # ------------------------------------------------------------- vigil (alert)
    Lv = 4.0 * j(0.9, 1.1)
    if not pred:
        # scan-and-freeze: the head snaps between bearings and holds each
        bearings = [j(18, 30), j(-8, 4), -j(18, 30), j(-6, 6)]
        holds = [0.0, 0.27, 0.52, 0.78]
        stamp_side = "L" if rnd.random() < 0.5 else "R"
        def vigil(u):
            k = 0
            for i, h in enumerate(holds):
                if u >= h: k = i
            prev = bearings[k - 1] if k > 0 else bearings[-1]
            yaw = prev + (bearings[k] - prev) * ease((u - holds[k]) / 0.05)
            br = math.sin(TWO_PI * 5 * u)                       # quick breathing
            neck_p = 24 + 1.5 * br; head_p = -10 - 1.0 * br     # neck up, head brought back toward level
            absolute = {"neck": R(yaw=yaw * 0.45, pitch=neck_p), "head": R(yaw=yaw, pitch=neck_p + head_p)}
            rel = {}
            # tail up, two sharp flicks per loop
            fl = 22 * (math.exp(-((u - 0.15) / 0.025) ** 2) - math.exp(-((u - 0.62) / 0.025) ** 2))
            tail(rel, 0.0, 16, flick=fl)
            # one forefoot stamp: lift 0.40-0.48, strike down by 0.52
            s = window(u, 0.42, 0.46, 0.04)
            rel["upF" + stamp_side] = [("pitch", 22 * s)]
            rel["loF" + stamp_side] = [("pitch", -48 * s)]
            rel["ftF" + stamp_side] = [("pitch", -18 * s)]
            # the stamped leg's parent (spine) is not moving, so relative ops keep the other legs pinned
            P = Mm.pose(absolute, rel)
            return P, (0.0, 0.002 * Mm.H * br, 0.0)
    else:
        def vigil(u):
            track = 14 * math.sin(TWO_PI * u) + 4 * math.sin(TWO_PI * 2 * u + 0.7)
            neck_p = -10 + 1.5 * math.sin(TWO_PI * 3 * u)
            absolute = {"neck": R(yaw=track * 0.5, pitch=neck_p), "head": R(yaw=track, pitch=neck_p + 6)}
            rel = {}
            tw = 10 * max(0.0, math.sin(TWO_PI * 4 * u)) ** 8
            for i, b in enumerate(("tail1", "tail2", "tail3")):
                rel[b] = [("pitch", -6 if i == 0 else 0), ("yaw", tw if i == 2 else 0)]
            return Mm.pose(absolute, rel), (0.0, 0.0, 0.0)
    clips.append(("vigil", vigil, Lv))

    # ------------------------------------------------------------- graze (idle) for herbivores
    if stem in GRAZERS:
        neck_d, head_d, tip_y = Mm.graze_angles()
        Lg = 12.0 * j(0.9, 1.15)
        look = j(15, 28) * (1 if rnd.random() < 0.5 else -1)
        def graze(u):
            down = window(u, 0.12, 0.58, 0.08)              # lower 0.04-0.12, crop to 0.58, raise by 0.66
            nib = (math.sin(TWO_PI * 22 * u) * 0.5 + 0.5) ** 2  # cropping nibbles while down
            sweep = 10 * math.sin(TWO_PI * 2 * u)
            chew = math.sin(TWO_PI * 14 * u) * (1 - down)
            scan = look * window(u, 0.72, 0.9, 0.05)
            n_p = neck_d * down + (1 - down) * (4 + 0.8 * chew)
            h_p = head_d * down + (1 - down) * (-2 + 1.2 * chew) + 5 * nib * down
            yaw = sweep * down + scan
            absolute = {"neck": R(yaw=yaw * 0.5, pitch=n_p), "head": R(yaw=yaw, pitch=h_p)}
            rel = {}
            sw = 18 * math.sin(TWO_PI * 3 * u) + 12 * math.exp(-((u - 0.35) / 0.02) ** 2)
            for i, b in enumerate(("tail1", "tail2", "tail3")):
                rel[b] = [("yaw", sw * (0.4 + 0.3 * i) * math.cos(-i * 0.5))]
            return Mm.pose(absolute, rel), (0.0, 0.0015 * Mm.H * math.sin(TWO_PI * 3 * u), 0.0)
        clips.append(("graze", graze, Lg))
        info = "%s neck %.0f head %.0f muzzle %.2f m above ground (H %.2f)" % ("browse" if Mm.browse else "graze", neck_d, head_d, tip_y - Mm.ground, Mm.H)
    else:
        info = "no graze (%s)" % ("predator" if pred else "not a grazer")
    return clips, info


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gamedata", required=True); ap.add_argument("--out", default=None)
    ap.add_argument("--only", default=""); ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    only = set(x for x in a.only.split(",") if x)
    sp = XH.cfg_species(a.gamedata)
    files = {}
    for f in glob.glob(os.path.join(a.gamedata, "**", "*.mu"), recursive=True):
        st = os.path.splitext(os.path.basename(f))[0]
        if st in SPECIES and os.sep + "Models" + os.sep in f and (not only or st in only): files[st] = f
    ksp = os.path.dirname(os.path.normpath(a.gamedata))
    for st, f in sorted(files.items()):
        rig = XC.Rig(f)
        if not NEED <= set(rig.bones):
            print("%-12s skipped: not the mammal rig" % st); continue
        e = sp.get(st, [{}])[0]
        clips, info = make(rig, st, e)
        for name, fn, L in clips:
            rig.add_clip(name, fn, L, samples_per_sec=30)
        anims = dict(alertAnim="vigil")
        if any(c[0] == "graze" for c in clips): anims["idleAnim"] = "graze"
        print("%-12s %s  %s" % (st, ", ".join("%s %.1fs" % (n, L) for n, _, L in clips), info))
        if a.out:
            dst = os.path.join(a.out, os.path.relpath(f, a.gamedata)); os.makedirs(os.path.dirname(dst), exist_ok=True)
            rig.save(dst, backup=False)
        elif a.write:
            bdir = os.path.join(ksp, "XenobiologyDev", "backup", "mammals_before_phase2"); os.makedirs(bdir, exist_ok=True)
            bk = os.path.join(bdir, os.path.basename(f))
            if not os.path.exists(bk): shutil.copy2(f, bk)
            rig.save(f, backup=False)
            for c in set(x["cfg"] for x in sp.get(st, [])):
                t = open(c, encoding="utf-8", newline="").read()
                nt, k = XH.edit_cfg_text(t, st, anims, {})
                if k: open(c, "w", encoding="utf-8", newline="").write(nt)
    return 0

if __name__ == "__main__":
    main()
