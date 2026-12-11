#!/usr/bin/env python3
"""xeno_giant_clips.py - Phase 4.4: slow, large motion for the giants (clips only; meshes untouched).

The audit found the giants barely moving (at most 6 deg on the gas bags). Every clip here is layered on top of the
factory clip, which keeps running underneath in whole cycles, so the factory pose and its small motions stay.

Bloatfloater and SkyReef (gas bag + 8 hanging tendrils of 4 segments, bones body/fore/aft/dome/cI_J):
    hang   (idleAnim)   tendrils sway on two axes as a wave running down each one (about 20 deg at the tip, each
                        tendril on its own phase), the bag breathes (dome swells and settles), slow body roll
    drift  (moveAnim)   the same, with the tendrils trailing behind and the bag tipped into the drift
    pulse  (fleeAnim)   the bag squeezes every few seconds; the tendrils bunch in on the squeeze, flare as it
                        refills, and stream out behind
    recoil (alertAnim)  tendrils drawn up and in, twitching; the bag tight and shivering
Sky Leviathan (head, tailb, a horseshoe canopy of 17 ribs rI_0..2 open at the head, 8 hanging tendrils cI_0..3):
    drift  (idleAnim)   a slow ripple running round the canopy rim, tendrils swaying, gentle roll and head nod
    row    (moveAnim)   the canopy rows: a lift-and-press wave runs from the front of the rim to the back
                        (about 16 deg at the rib tips, on top of the factory move), tendrils trailing
    surge  (fleeAnim)   deeper, faster strokes, tendrils streaming
    flare  (alertAnim)  the canopy lifts and spreads and trembles, head raised, tendrils drawn in
Tidewalker (8 walking legs LI_0..3, 18 feeding fronds FI_0..2, two long arms AL/AR_0..3, head, snout1/2):
    threat (alertAnim)  arms reared up and spread with the tips hooked, fronds flared and rippling, head and
                        snout raised and swinging; legs and body untouched so the feet stay planted
    run    (fleeAnim)   the factory walk at 1.43x cadence with 1.3x the joint swing (bigger strides), with
                        fleeAnimSpeed set so the feet slip no more than they do in the shipped walk

Usage: python xeno_giant_clips.py --gamedata <GameData> [--out <dir>] [--only a,b] [--write]
"""
import argparse, glob, math, os, random, re, shutil, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import xeno_clips as XC
import xeno_hex_clips as XH
import xeno_land_clips as XL

TWO_PI = 2 * math.pi
X = np.array([1.0, 0, 0]); Y = np.array([0, 1.0, 0]); Z = np.array([0, 0, 1.0])
AX = XC.axis_angle
TARGETS = {"bloatfloater": "floater", "skyreef": "floater", "skyleviathan": "canopy", "tidewalker": "walker"}
SPS = {"floater": 6, "canopy": 5, "walker": 15}                 # keys per second: slow clips need few
TW_RUN = dict(cadence=10.0 / 7.0, swing=1.3)


def ease(x):
    x = min(1.0, max(0.0, x)); return x * x * (3 - 2 * x)


def chains(rig, prefix):
    out = {}
    for b in rig.bones:
        m = re.fullmatch(prefix + r"(\d+)_(\d+)", b)
        if m: out.setdefault(int(m.group(1)), []).append((int(m.group(2)), b))
    return [[b for _, b in sorted(v)] for _, v in sorted(out.items())]


def radial(rig, b):
    p = rig.wpos(b).copy(); p[1] = 0.0
    n = np.linalg.norm(p)
    return p / n if n > 1e-6 else X.copy()


def flare_axis(rig, b):
    """rotating a hanging bone about this axis by +deg swings its tip outward (away from the centre line)"""
    k = np.cross(-Y, radial(rig, b)); return k / (np.linalg.norm(k) + 1e-12)


def layered(rig, add_fn, base, Lc):
    """fn(u) for build_clip: the factory clip `base` (looped in whole cycles) with add_fn(u)'s model-space
    rotations applied on top. add_fn returns ({bone: R}, scale dict, extra root offset)."""
    S = XL.Sampler(rig)
    def g(u):
        add, scl, off = add_fn(u)
        t = ((u * Lc / base.length) % 1.0) * base.length
        P = {}
        for bn in rig.bones:
            R = XL.to_model(rig, bn, S.quat(base, bn, t))
            if bn in add: R = add[bn] @ R
            P[bn] = [("matrix", R)]
        sc = S.scales(base, t); sc.update(scl or {})
        if sc: P["__scale__"] = sc
        o = S.root_off(base, t) + np.asarray(off, float)
        return P, tuple(o)
    return g


def tendril_sway(rig, tendrils, rnd, amp, c1, c2, k=0.9, trail=0.0, flare=0.0, w=(0.5, 0.8, 1.0, 1.1)):
    """per-bone rotation for hanging tendrils: a two-axis travelling wave down each one, plus a trailing bias
    (tips swing behind, -fwd) and a flare (tips out, negative = in). Angles are spread over the segments so the
    tip deflection is about amp * sum(w)."""
    ph = [(rnd.uniform(0, TWO_PI), rnd.uniform(0, TWO_PI)) for _ in tendrils]
    sw = sum(w[:4])
    def fn(u, trail_u=None, flare_u=None, amp_u=None):
        tr = trail if trail_u is None else trail_u; fl = flare if flare_u is None else flare_u
        a = amp if amp_u is None else amp_u
        R = {}
        for ch, (p1, p2) in zip(tendrils, ph):
            fa = flare_axis(rig, ch[0])
            for j, b in enumerate(ch):
                wj = w[min(j, len(w) - 1)]
                sx = a * wj * math.sin(TWO_PI * c1 * u - k * j + p1)
                sz = 0.8 * a * wj * math.sin(TWO_PI * c2 * u - k * j + p2)
                R[b] = AX(X, sx + tr * wj / sw) @ AX(Z, sz) @ AX(fa, fl * wj / sw)
        return R
    return fn


# ------------------------------------------------------------------ gas bags (Bloatfloater, SkyReef)
def floater_clips(rig, stem):
    rnd = random.Random(sum(ord(c) * (i + 7) for i, c in enumerate(stem)))
    M = rig.M; idle = M.clipmap["idle"]; drift = M.clipmap["drift"]
    T = chains(rig, "c")
    dome0 = np.array(M.byname["dome"].scl, float)
    big = stem == "skyreef"                      # 200 m tendrils: slower waves
    Li = 2 * idle.length                         # 32 s (Bloatfloater) / 40 s (SkyReef)
    sway = tendril_sway(rig, T, rnd, 6.0, 3, 4, k=0.8 if big else 0.9)
    def body(u, roll, pitch, c_r=2, c_p=3):
        r = roll * math.sin(TWO_PI * c_r * u); p = pitch * math.sin(TWO_PI * c_p * u + 1.1)
        return AX(Z, r) @ AX(X, p)
    def hang(u):
        R = sway(u)
        R["body"] = body(u, 3.5, 2.0)
        br = 0.035 * math.sin(TWO_PI * 4 * u)
        R["fore"] = AX(X, 2.5 * math.sin(TWO_PI * 4 * u + 0.6)); R["aft"] = AX(X, -2.5 * math.sin(TWO_PI * 4 * u + 0.6))
        return R, {"dome": tuple(dome0 * (1 + br))}, (0, 0, 0)
    Ld = 2 * drift.length
    sway_d = tendril_sway(rig, T, rnd, 5.0, 4, 5, k=1.0)
    def drift_fn(u):
        R = sway_d(u, trail_u=16.0)
        R["body"] = AX(X, 4.0) @ body(u, 2.5, 1.5)          # tipped into the drift
        br = 0.03 * math.sin(TWO_PI * 4 * u)
        return R, {"dome": tuple(dome0 * (1 + br))}, (0, 0, 0)
    # pulse: squeeze strokes; the clip is one factory drift long, 4 strokes
    Lp = drift.length; strokes = 4
    sway_p = tendril_sway(rig, T, rnd, 4.0, 8, 8, k=1.2)
    def stroke(u):
        x = (u * strokes) % 1.0                              # 0..1 within a stroke
        return ease(x / 0.25) * (1 - ease((x - 0.25) / 0.75))   # quick squeeze, slow refill
    def pulse(u):
        s = stroke(u)
        R = sway_p(u, trail_u=24.0 + 6 * s, flare_u=-14 * s + 8 * (1 - s))
        R["body"] = AX(X, 6.0 - 3 * s)
        R["fore"] = AX(X, 4 * s); R["aft"] = AX(X, -4 * s)
        return R, {"dome": tuple(dome0 * np.array([1 - 0.07 * s, 1 + 0.05 * s, 1 - 0.07 * s]))}, (0, 0, 0)
    La = idle.length                                         # 16 s / 20 s
    sway_a = tendril_sway(rig, T, rnd, 2.5, 6, 7, k=1.4)
    def recoil(u):
        tw = sum(math.sin(TWO_PI * f * u + p) for f, p in ((9, 0.3), (14, 1.7))) * 0.5
        R = sway_a(u, flare_u=-20.0, trail_u=0.0)
        for ch in T:                                          # curl the lower segments up as well
            for j, b in enumerate(ch[1:], 1):
                R[b] = AX(flare_axis(rig, ch[0]), -4.0 * j / 3 + 1.5 * tw) @ R[b]
        R["body"] = AX(Z, 1.2 * math.sin(TWO_PI * 11 * u)) @ AX(X, 0.8 * math.sin(TWO_PI * 7 * u))
        return R, {"dome": tuple(dome0 * (0.96 + 0.01 * math.sin(TWO_PI * 12 * u)))}, (0, 0, 0)
    clips = [("hang", layered(rig, hang, idle, Li), Li), ("drift", layered(rig, drift_fn, drift, Ld), Ld),
             ("pulse", layered(rig, pulse, drift, Lp), Lp), ("recoil", layered(rig, recoil, idle, La), La)]
    return clips, dict(idleAnim="hang", moveAnim="drift", fleeAnim="pulse", alertAnim="recoil"), {}


# ------------------------------------------------------------------ Sky Leviathan
def canopy_clips(rig, stem):
    rnd = random.Random(4242)
    M = rig.M; idle = M.clipmap["idle"]; move = M.clipmap["move"]
    T = chains(rig, "c"); RIBS = chains(rig, "r")
    n = len(RIBS); mid = (n - 1) / 2.0
    back = [abs(i - mid) / mid for i in range(n)]            # 1 at the front tips (by the head), 0 at the back
    back = [1 - b for b in back]                             # 0 at the front tips, 1 at the back
    side = [(-1 if i < mid else 1) for i in range(n)]
    def ribs(u, amps, cycles, lag=0.75, lift0=0.0, spread=0.0):
        R = {}
        for i, ch in enumerate(RIBS):
            ph = TWO_PI * (cycles * u) - TWO_PI * lag * back[i]
            for j, b in enumerate(ch):
                a = amps[min(j, len(amps) - 1)]
                ang = a * math.sin(ph - 0.5 * j) + (lift0 if j == 0 else lift0 * 0.4)
                ops = [("lift", ang)]
                if spread and j == 0: ops.append(("out", spread))
                R[b] = rig.model_rot(b, ops)
        return R
    def body(u, roll, pitch, c_r=1, c_p=2):
        return AX(Z, roll * math.sin(TWO_PI * c_r * u)) @ AX(X, pitch * math.sin(TWO_PI * c_p * u + 0.7))
    Li = idle.length                                         # 30 s
    sway = tendril_sway(rig, T, rnd, 5.5, 2, 3, k=0.7)
    def drift(u):
        R = ribs(u, (3, 6, 8), 2, lag=1.0)
        R.update(sway(u))
        R["body"] = body(u, 2.5, 1.5)
        R["head"] = AX(X, -3 * math.sin(TWO_PI * 2 * u + 2.0))
        R["tailb"] = AX(Z, 4 * math.sin(TWO_PI * u + 0.4))
        return R, {}, (0, 0, 0)
    Lm = move.length
    sway_m = tendril_sway(rig, T, rnd, 4.5, 3, 4, k=0.9)
    def row(u):
        R = ribs(u, (3.5, 6, 7), 3, lag=0.8)
        R.update(sway_m(u, trail_u=14.0))
        R["body"] = AX(X, 2.5) @ body(u, 1.5, 1.0, c_p=3)
        R["head"] = AX(X, -2 * math.sin(TWO_PI * 3 * u + 0.5))
        R["tailb"] = AX(X, 4 * math.sin(TWO_PI * 3 * u - 1.2))
        return R, {}, (0, 0, 0)
    Ls = move.length                                         # 30 s, 6 strokes
    sway_s = tendril_sway(rig, T, rnd, 4.0, 6, 6, k=1.1)
    def surge(u):
        R = ribs(u, (4.5, 7, 8), 6, lag=0.7)
        R.update(sway_s(u, trail_u=22.0))
        R["body"] = AX(X, 4.0) @ body(u, 1.0, 1.5, c_p=6)
        R["head"] = AX(X, -3 * math.sin(TWO_PI * 6 * u + 0.5))
        R["tailb"] = AX(X, 6 * math.sin(TWO_PI * 6 * u - 1.2))
        return R, {}, (0, 0, 0)
    La = idle.length                                         # 30 s (the tremble repeats inside it)
    sway_a = tendril_sway(rig, T, rnd, 2.0, 15, 21, k=1.2)
    def flare(u):
        rise = 0.7 + 0.3 * math.sin(TWO_PI * 3 * u)              # never fully relaxes while alert
        R = ribs(u, (1.0, 1.5, 2.0), 27, lag=2.0, lift0=10.0 * rise, spread=4.0 * rise)
        R.update(sway_a(u, flare_u=-12.0))
        R["body"] = AX(Z, 0.8 * math.sin(TWO_PI * 15 * u))
        R["head"] = AX(X, -6.0 - 2 * math.sin(TWO_PI * 6 * u))
        R["tailb"] = AX(X, -5.0)
        return R, {}, (0, 0, 0)
    clips = [("drift", layered(rig, drift, idle, Li), Li), ("row", layered(rig, row, move, Lm), Lm),
             ("surge", layered(rig, surge, move, Ls), Ls), ("flare", layered(rig, flare, idle, La), La)]
    return clips, dict(idleAnim="drift", moveAnim="row", fleeAnim="surge", alertAnim="flare"), {}


# ------------------------------------------------------------------ Tidewalker
def walker_clips(rig, stem, e):
    rig.fwd = Z.copy(); rig.right = np.cross(rig.fwd, rig.up)   # head is level with the body: set the frame by hand
    M = rig.M; idle = M.clipmap["idle"]; walk = M.clipmap["walk"]
    S = XL.Sampler(rig)
    FR = chains(rig, "F")
    arms = {"AL": 1, "AR": -1}
    Lt = idle.length                                         # 12 s
    rnd = random.Random(77)
    fph = [rnd.uniform(0, TWO_PI) for _ in FR]
    def threat(u):
        R = {}
        sw = math.sin(TWO_PI * u); sw2 = math.sin(TWO_PI * 2 * u + 0.8)
        for a, s in arms.items():
            R[a + "_0"] = rig.model_rot(a + "_0", [("lift", 28 + 4 * sw2), ("out", 10 + 5 * s * sw)])
            R[a + "_1"] = rig.model_rot(a + "_1", [("lift", 18 + 3 * sw2)])
            R[a + "_2"] = rig.model_rot(a + "_2", [("lift", -22 + 6 * math.sin(TWO_PI * 3 * u + s))])
            R[a + "_3"] = rig.model_rot(a + "_3", [("lift", -18 + 8 * math.sin(TWO_PI * 3 * u + s + 0.6))])
        for ch, p in zip(FR, fph):
            fa = flare_axis(rig, ch[0])
            for j, b in enumerate(ch):
                rip = 7 * math.sin(TWO_PI * 4 * u - 1.1 * j + p)
                R[b] = AX(fa, (16 if j == 0 else 4) + rip)
        R["head"] = AX(X, -7 - 2 * sw2) @ AX(Y, 8 * sw)
        R["snout1"] = rig.model_rot("snout1", [("lift", 16 + 5 * math.sin(TWO_PI * 3 * u))])
        R["snout2"] = rig.model_rot("snout2", [("lift", 10 + 8 * math.sin(TWO_PI * 3 * u + 0.9))])
        return R, {}, (0, 0, 0)
    # run: the factory walk faster, with every joint's swing (from the clip's mean pose) amplified
    cad, amp = TW_RUN["cadence"], TW_RUN["swing"]
    Lr = walk.length / cad
    ts = np.linspace(0, walk.length, 61)[:-1]
    mean = {}
    for b in rig.bones:
        qs = np.array([S.quat(walk, b, t) for t in ts])
        qs[np.dot(qs, qs[0]) < 0] *= -1
        q = qs.mean(0); mean[b] = q / np.linalg.norm(q)
    root_mean = np.mean([S.root_off(walk, t) for t in ts], axis=0)
    def run(u):
        t = u * walk.length
        P = {}
        for b in rig.bones:
            q = XL.slerp(mean[b], S.quat(walk, b, t), amp)
            P[b] = [("matrix", XL.to_model(rig, b, q))]
        off = root_mean + amp * (S.root_off(walk, t) - root_mean)
        return P, tuple(off)
    speed = float(e.get("speed", 3)); mas = float(e.get("moveAnimSpeed", speed))
    fas = round(mas * cad * amp, 2)                          # same foot-slip ratio as the shipped walk
    clips = [("threat", layered(rig, threat, idle, Lt), Lt), ("run", run, Lr)]
    return clips, dict(alertAnim="threat", fleeAnim="run"), dict(fleeAnimSpeed=fas)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gamedata", required=True); ap.add_argument("--out", default=None)
    ap.add_argument("--only", default=""); ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    only = set(x for x in a.only.split(",") if x)
    sp = XH.cfg_species(a.gamedata)
    ksp = os.path.dirname(os.path.normpath(a.gamedata))
    for f in sorted(glob.glob(os.path.join(a.gamedata, "**", "*.mu"), recursive=True)):
        st = os.path.splitext(os.path.basename(f))[0]
        if st not in TARGETS or os.sep + "Models" + os.sep not in f or (only and st not in only): continue
        kind = TARGETS[st]
        rig = XC.Rig(f); e = sp.get(st, [{}])[0]
        if kind == "floater": clips, anims, speeds = floater_clips(rig, st)
        elif kind == "canopy": clips, anims, speeds = canopy_clips(rig, st)
        else: clips, anims, speeds = walker_clips(rig, st, e)
        for name, fn, L in clips:
            rig.add_clip(name, fn, L, samples_per_sec=SPS[kind])
        print("%-12s %s  %s %s" % (st, ", ".join("%s %.1fs" % (n_, L) for n_, _, L in clips), anims, speeds))
        if a.out:
            dst = os.path.join(a.out, os.path.relpath(f, a.gamedata)); os.makedirs(os.path.dirname(dst), exist_ok=True)
            rig.save(dst, backup=False)
        elif a.write:
            bdir = os.path.join(ksp, "XenobiologyDev", "backup", "giants_before_phase4_20261115"); os.makedirs(bdir, exist_ok=True)
            bk = os.path.join(bdir, os.path.basename(f))
            if not os.path.exists(bk): shutil.copy2(f, bk)
            rig.save(f, backup=False)
            for c in set(x["cfg"] for x in sp.get(st, [])):
                t = open(c, encoding="utf-8", newline="").read()
                nt, k = XH.edit_cfg_text(t, st, anims, speeds)
                if k: open(c, "w", encoding="utf-8", newline="").write(nt)

if __name__ == "__main__":
    main()
