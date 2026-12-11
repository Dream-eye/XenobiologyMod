#!/usr/bin/env python3
"""xeno_phase4_clips.py - Phase 4 clip-only items (no new mesh or rig needed).

4.5 Perching birds (Bluejeb, Ridgetail Hawk, Hollow Owl, Lake Swan, Shore Pelican), whose idle moved 2 bones:
    perch  (idleAnim)   the head looks round in quick saccades (snap, hold, snap; the owl swivels its head
                        up to 150 deg), a head tilt, a preen into the shoulder, a wing shuffle and a tail flick,
                        a little breathing. Legs and body root never move, so the feet stay on the perch.
    wary   (alertAnim)  neck stretched up, head flicking between bearings, wings loosened from the body ready to
                        go, tail flicking
4.2 Skyserpent (serpent rig, habitat Air), which used the ground serpent's idle/move/alert:
    drift  (idleAnim)   a slow helical wave down the body (lateral and vertical out of phase), a rolling ripple
                        along the ridge, head steady and scanning
    soar   (moveAnim)   the same helix travelling tail-ward at speed / 0.6 (animSpeed computed)
    streak (fleeAnim)   deeper, faster, timed to fleeSpeed
    coil   (alertAnim)  the front third cocked back into an S, head tracking, the rest still undulating
    (The banking turn comes from the plugin's flight banking; it is not a clip.)

Usage: python xeno_phase4_clips.py --gamedata <GameData> [--out <dir>] [--only a,b] [--write]
"""
import argparse, glob, math, os, random, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import xeno_clips as XC
import xeno_hex_clips as XH
import xeno_serpent_clips as XS
import xeno_land_clips as XL           # Sampler: layer new motion on top of the factory pose

TWO_PI = 2 * math.pi
ease = XS.ease
def bump(u, a, b, c):
    return ease((u - a) / max(1e-6, b - a)) * (1 - ease((u - b) / max(1e-6, c - b)))
BIRDS = {"bluejeb": 1.0, "hawk": 1.0, "owl": 1.0, "swan": 0.7, "pelican": 0.7}   # stem -> neck speed (long necks slower)
TARGETS = set(BIRDS) | {"skyserpent"}


def saccade(u, holds, bearings, snap=0.03):
    k = 0
    for i, h in enumerate(holds):
        if u >= h: k = i
    prev = bearings[k - 1] if k > 0 else bearings[-1]
    return prev + (bearings[k] - prev) * ease((u - holds[k]) / snap)


def bird_clips(rig, stem):
    rnd = random.Random(sum(ord(c) * (i + 13) for i, c in enumerate(stem)))
    j = lambda a, b: rnd.uniform(a, b)
    necks = [b for b in ("neck1", "neck2", "neck3") if b in rig.bones]
    owl = stem == "owl"
    span = 150 if owl else 55
    def head_turn(P, yaw, pitch=0.0, roll=0.0):
        # spread the turn down the neck, the head taking the most
        share = [0.25, 0.2, 0.15][:len(necks)]
        rest = 1 - sum(share)
        for b, s in zip(necks, share): P[b] = P.get(b, []) + [("yaw", yaw * s), ("pitch", pitch * s)]
        P["head"] = P.get("head", []) + [("yaw", yaw * rest), ("pitch", pitch * rest), ("roll", roll)]

    hold_t = sorted([0.0] + [j(0.05, 0.95) for _ in range(6)])
    bear = [j(-span, span) for _ in hold_t]
    pside = 1 if rnd.random() < 0.5 else -1
    def perch(u):
        P = {}
        br = math.sin(TWO_PI * 4 * u)
        preen = bump(u, 0.55, 0.62, 0.78)
        look = saccade(u, hold_t, bear) * (1 - preen)
        tilt = 14 * bump(u, 0.3, 0.33, 0.42) * (1 if look > 0 else -1)
        head_turn(P, look + pside * 115 * preen, pitch=-35 * preen + 2 * br, roll=tilt + pside * 20 * preen)
        shuffle = bump(u, 0.82, 0.85, 0.9)
        for s in ("L", "R"):
            P["wing1" + s] = [("lift", 4 * shuffle + 3 * preen * (1 if (s == "L") == (pside > 0) else 0))]
            P["fold" + s] = [("lift", 3 * shuffle)]
        flick = bump(u, 0.88, 0.9, 0.95) - 0.6 * bump(u, 0.15, 0.17, 0.21)
        P["tail"] = [("pitch", -14 * flick), ("yaw", 6 * math.sin(TWO_PI * 2 * u) * 0.3)]
        return P, (0.0, 0.0, 0.0)

    hold_a = [0.0, 0.18, 0.35, 0.5, 0.68, 0.85]
    bear_a = [j(-span, span) * 0.7 for _ in hold_a]
    def wary(u):
        P = {}
        look = saccade(u, hold_a, bear_a, snap=0.02)
        for b in necks: P[b] = [("pitch", 14 / len(necks))]       # neck stretched up
        head_turn(P, look, pitch=-6)
        for s in ("L", "R"):
            P["wing1" + s] = [("lift", 3 + 1.5 * math.sin(TWO_PI * 3 * u))]
            P["fold" + s] = [("lift", 2)]
        P["tail"] = [("pitch", -10 * max(0.0, math.sin(TWO_PI * 4 * u)) ** 6 - 4)]
        return P, (0.0, 0.0, 0.0)
    # layered on the factory clip (the owl and hawk stand upright and the wings are folded by the factory pose);
    # the factory clip keeps running underneath in whole cycles
    S = XL.Sampler(rig); M = rig.M
    def layered(fn, base, Lc):
        def g(u):
            add, _ = fn(u)
            t = ((u * Lc / base.length) % 1.0) * base.length
            P = {}
            for bn in rig.bones:
                R = XL.to_model(rig, bn, S.quat(base, bn, t))
                if bn in add: R = rig.model_rot(bn, add[bn]) @ R
                P[bn] = [("matrix", R)]
            P["__scale__"] = S.scales(base, t)                     # keep the factory wing/folded-wing swap
            return P, tuple(S.root_off(base, t))
        return g
    idle, alert = M.clipmap["idle"], M.clipmap["alert"]
    Lp = idle.length * max(1, round(8.0 * j(0.9, 1.15) / idle.length))
    La = alert.length
    return [("perch", layered(perch, idle, Lp), Lp), ("wary", layered(wary, alert, La), La)], \
           dict(idleAnim="perch", alertAnim="wary"), {}


def skyserpent_clips(rig, e):
    C = XS.Chain(rig); L = C.L; n = C.n
    scale = e.get("scale", 1.0); speed = e.get("speed", 9.0); flee = e.get("flee", 16.0)
    slip = 0.6
    def timing(v, k):
        lam = L * scale / k
        T_exact = lam / max(0.05, v / slip)
        T = min(6.0, max(0.6, T_exact))
        return T, round(slip * lam / T, 3)
    def helix(k, th_y, th_p, roll, cycles=1):
        def fn(u):
            segs = []
            for i in range(n):
                s = C.mid[i] / L
                env = 0.35 + 0.65 * s
                ph = TWO_PI * (k * s - cycles * u)
                segs.append((th_y * env * math.sin(ph), th_p * env * math.sin(ph - math.pi / 2),
                             roll * math.sin(TWO_PI * (1.4 * s - 2 * cycles * u))))
            b = (th_y * 0.35 * math.sin(-TWO_PI * cycles * u), th_p * 0.35 * math.sin(-TWO_PI * cycles * u - math.pi / 2), 0.0)
            head = (-0.7 * b[0], -0.7 * b[1], 0.0)
            return C.pose(b, segs, head, ground=False)
        return fn
    T1, a1 = timing(speed, 0.9); T2, a2 = timing(flee, 0.8)
    clips = [("soar", helix(0.9, 16, 9, 8), T1), ("streak", helix(0.8, 22, 12, 10), T2)]
    def drift(u):
        P, off = helix(0.7, 9, 6, 6, cycles=1)(u)
        scan = 20 * math.sin(TWO_PI * u) + 6 * math.sin(TWO_PI * 3 * u)
        P["head"] = P["head"] + [("yaw", scan)]
        return P, off
    clips.append(("drift", drift, 7.0))
    front = 0.3 * L
    def coil(u):
        segs = []
        for i in range(n):
            s = C.mid[i]; sn = s / L; f = min(1.0, s / front)
            y = 26 * math.sin(TWO_PI * f) * (1 - f) * 1.4 + (6 * (0.35 + 0.65 * sn) * math.sin(TWO_PI * (0.7 * sn - u)) if f >= 1 else 0)
            p = 22 * (1 - ease(f))
            segs.append((y, p, 0.0))
        track = 15 * math.sin(TWO_PI * u)
        P, off = C.pose((track * 0.3, 24.0, 0.0), segs, (track, -18.0, 0.0), ground=False)
        return P, off
    clips.append(("coil", coil, 3.0))
    return clips, dict(idleAnim="drift", moveAnim="soar", fleeAnim="streak", alertAnim="coil"), dict(moveAnimSpeed=a1, fleeAnimSpeed=a2)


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
        rig = XC.Rig(f); e = sp.get(st, [{}])[0]
        clips, anims, speeds = skyserpent_clips(rig, e) if st == "skyserpent" else bird_clips(rig, st)
        for name, fn, L in clips:
            rig.add_clip(name, fn, L, samples_per_sec=(60 if L <= 1.5 else 30))
        print("%-11s %s  %s %s" % (st, ", ".join("%s %.1fs" % (n_, L) for n_, _, L in clips), anims, speeds))
        if a.out:
            dst = os.path.join(a.out, os.path.relpath(f, a.gamedata)); os.makedirs(os.path.dirname(dst), exist_ok=True)
            rig.save(dst, backup=False)
        elif a.write:
            bdir = os.path.join(ksp, "XenobiologyDev", "backup", "phase4_clips"); os.makedirs(bdir, exist_ok=True)
            bk = os.path.join(bdir, os.path.basename(f))
            if not os.path.exists(bk): shutil.copy2(f, bk)
            rig.save(f, backup=False)
            for c in set(x["cfg"] for x in sp.get(st, [])):
                t = open(c, encoding="utf-8", newline="").read()
                nt, k = XH.edit_cfg_text(t, st, anims, speeds)
                if k: open(c, "w", encoding="utf-8", newline="").write(nt)

if __name__ == "__main__":
    main()
