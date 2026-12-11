#!/usr/bin/env python3
"""xeno_queen_clips.py - Phase 3.3: clips for the Cimexus Queen (body -> head -> forcL/forcR, body -> seg0..seg15).

    brood  (idleAnim)   slow breathing along the body, a lazy drifting S, the head scanning, the forcipules flexing,
                        and twice a loop the abdomen tip curls down and pulses (laying)
    roar   (roarAnim)   the front third rears into a raised S, head thrown back, forcipules spread, a shudder
                        runs down the body, the tail lashes; held, then lowered (ROAR duration 3 s)
    bite   (attackAnim) rears and cocks back, then drives forward and down, forcipules snapping shut at hitTime
    die    (dieAnim)    a convulsion with the front thrown up, then the body collapses onto the ground and curls into
                        a slack C, head and forcipules dropping; one-shot, held on the last frame

The body is posed with absolute angles along the chain (xeno_serpent_clips.Chain), which keeps the tail on the
ground while the front rises.
Usage: python xeno_queen_clips.py --gamedata <GameData> [--out <dir>] [--write]
"""
import argparse, glob, math, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import xeno_clips as XC
import xeno_hex_clips as XH
import xeno_serpent_clips as XS

TWO_PI = 2 * math.pi
ease = XS.ease
def bump(u, a, b, c):
    return ease((u - a) / max(1e-6, b - a)) * (1 - ease((u - b) / max(1e-6, c - b)))
STEM = "cimexqueen"
DIE_TIME = 3.0

def make(rig, hit=0.45):
    C = XS.Chain(rig); L = C.L; n = C.n
    front = 0.36 * L
    def fronts(rise, s_amp, sway=0.0):
        segs = []
        for i in range(n):
            f = min(1.0, C.mid[i] / front)
            p = rise * (1 - ease(f))
            y = s_amp * math.sin(TWO_PI * f) * (1 - f) * 1.5 + sway * (1 - f)
            segs.append([y, p, 0.0])
        return segs
    def forc(open_deg):
        return {"forcL": [("out", open_deg)], "forcR": [("out", open_deg)]}

    def brood(u):
        br = math.sin(TWO_PI * 3 * u)
        segs = []
        for i in range(n):
            s = C.mid[i] / L
            y = 7 * math.sin(TWO_PI * (0.9 * s + 0.12 * math.sin(TWO_PI * u)))
            p = 0.8 * br * math.sin(TWO_PI * 2 * s)
            segs.append([y, p, 0.0])
        lay = bump(u, 0.2, 0.28, 0.42) + bump(u, 0.65, 0.73, 0.87)
        pulse = math.sin(TWO_PI * 12 * u) * lay
        for i in range(n - 4, n):                               # the abdomen tip curls down and pulses
            k = (i - (n - 4) + 1) / 4.0
            segs[i][1] += (6 + 2 * pulse) * lay * k
        body = (y0 := 7 * math.sin(TWO_PI * 0.12 * math.sin(TWO_PI * u)), 3.0 + 0.6 * br, 0.0)
        head = (-0.6 * y0 + 18 * math.sin(TWO_PI * u) + 6 * math.sin(TWO_PI * 3 * u), 4 + 2 * br, 3 * math.sin(TWO_PI * 2 * u))
        P, off = C.pose(body, [tuple(x) for x in segs], head, ground=True)
        P.update(forc(10 + 6 * math.sin(TWO_PI * 5 * u)))
        return P, off

    def roar(u):
        a = bump(u, 0.0, 0.2, 0.92)
        sh = math.sin(TWO_PI * 30 * u) * bump(u, 0.18, 0.3, 0.75)
        segs = fronts(52 * a, 18 * a, sway=2.5 * sh)
        lash = 22 * math.sin(TWO_PI * 2.5 * u) * a
        for i in range(n):
            s = C.mid[i] / L
            if s > 0.5: segs[i][0] += lash * (s - 0.5) * 2
            segs[i][2] += 3 * sh * (1 - s)
        body = (2.5 * sh, 58 * a, 0.0)
        head = (3 * sh, -40 * a + 30 * a * bump(u, 0.15, 0.3, 0.8), 4 * sh)
        P, off = C.pose(body, [tuple(x) for x in segs], head, ground=True)
        P.update(forc(10 + 32 * a))
        return P, off

    def bite(u):
        cock = bump(u, 0.0, hit - 0.12, hit)
        strike = bump(u, hit - 0.08, hit, 0.9)
        rise = 44 * cock + 8 * strike
        segs = fronts(rise, 20 * cock - 8 * strike)
        body = (0.0, 48 * cock - 8 * strike, 0.0)
        head = (0.0, -30 * cock - 14 * strike, 0.0)
        P, off = C.pose(body, [tuple(x) for x in segs], head, ground=True, extra=(0, 0, (0.08 * strike - 0.03 * cock) * L))
        snap = bump(u, hit - 0.04, hit, hit + 0.15)
        P.update(forc(40 * cock * (1 - snap) - 8 * snap))
        return P, off

    side = 1
    def die(u):
        cv = bump(u, 0.0, 0.15, 0.4)                            # convulsion
        col = ease((u - 0.25) / 0.5)                            # collapse and curl
        tw = math.sin(TWO_PI * 9 * u) * bump(u, 0.05, 0.2, 0.45)
        segs = fronts(50 * cv, 14 * cv, sway=4 * tw)
        for i in range(n):
            s = C.mid[i] / L
            segs[i][0] += side * 40 * col * math.sin(math.pi * s) * 1.0   # curls into a C
            segs[i][2] += side * 10 * col * s                              # rolls a little toward the tail
        body = (side * 18 * col + 4 * tw, 55 * cv, -side * 8 * col)
        head = (side * 22 * col, -12 * cv - 22 * col, side * 14 * col)
        P, off = C.pose(body, [tuple(x) for x in segs], head, ground=True)
        P.update(forc(36 * cv + 26 * col))
        return P, off

    return [("brood", brood, 8.0, True), ("roar", roar, 3.0, True), ("bite", bite, 1.6, True), ("die", die, DIE_TIME, False)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gamedata", required=True); ap.add_argument("--out", default=None)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    f = [x for x in glob.glob(os.path.join(a.gamedata, "**", STEM + ".mu"), recursive=True) if os.sep + "Models" + os.sep in x][0]
    sp = XH.cfg_species(a.gamedata)
    rig = XC.Rig(f)
    for name, fn, L, loop in make(rig):
        rig.add_clip(name, fn, L, samples_per_sec=(60 if L <= 3 else 30), loop=loop)
    anims = dict(idleAnim="brood", roarAnim="roar", attackAnim="bite", dieAnim="die")
    print("cimexqueen: brood, roar, bite, die", anims)
    if a.out:
        dst = os.path.join(a.out, os.path.relpath(f, a.gamedata)); os.makedirs(os.path.dirname(dst), exist_ok=True)
        rig.save(dst, backup=False)
    elif a.write:
        ksp = os.path.dirname(os.path.normpath(a.gamedata))
        bdir = os.path.join(ksp, "XenobiologyDev", "backup", "queen_before_phase3"); os.makedirs(bdir, exist_ok=True)
        bk = os.path.join(bdir, os.path.basename(f))
        if not os.path.exists(bk): shutil.copy2(f, bk)
        rig.save(f, backup=False)
        for c in set(x["cfg"] for x in sp.get(STEM, [])):
            t = open(c, encoding="utf-8", newline="").read()
            nt, k = XH.edit_cfg_text(t, STEM, anims, dict(dieTime=DIE_TIME))
            if k: open(c, "w", encoding="utf-8", newline="").write(nt)

if __name__ == "__main__":
    main()
