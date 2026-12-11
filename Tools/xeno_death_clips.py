#!/usr/bin/env python3
"""xeno_death_clips.py - Phase 3.4: `die` clips (MODEL dieAnim) for species with HEALTH.

The plugin (CreatureHealth.Die -> ModelRig.PlayDeath) plays dieAnim once over MODEL `dieTime` seconds and holds the
last frame; a model without dieAnim still freezes and rolls onto its side. These clips are one-shot (not looped):
the final key is the corpse pose.

    hexapod castes (Cimex drone, warrior, guardian, mite, launcher, dormant drone, sporewing)
        die   a spasm (rears, legs splay, mandibles flare), the body drops onto its belly while the legs curl in
              under it, the head droops, one last leg twitch, then still
    cimexcolossus   staggers, the four walking legs splay (IK), the body comes down on its belly, the neck and head
                    fall forward, the grasping arms go limp (3 s)
    vharrak         slumps onto its belly, legs sliding out front and back, wings falling to the ground, the neck
                    slumping until the head lies on the ground, jaw open (2 s)
    The Cimexus Queen's die clip is made by xeno_queen_clips.py.

Usage: python xeno_death_clips.py --gamedata <GameData> [--out <dir>] [--only a,b] [--write]
"""
import argparse, glob, math, os, shutil, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import xeno_clips as XC
import xeno_hex_clips as XH

TWO_PI = 2 * math.pi
ease = XH.ease
HEX = {"cimexdrone": 1.2, "cimexwarrior": 1.4, "cimexguardian": 1.8, "cimexmite": 1.0, "cimexlauncher": 1.6,
       "cimexdormant": 1.2, "cimexsporewing": 1.4}          # stem -> dieTime (s)

def bump(u, a, b, c):
    return ease((u - a) / max(1e-6, b - a)) * (1 - ease((u - b) / max(1e-6, c - b)))

def belly_height(rig, skip=("fem", "tib", "wing")):
    """height of the underside of the body above the ground, from the mesh near the midline"""
    W, idx = rig.W, rig.idx
    pts = []
    for sn in rig.M.skins:
        names, mesh = sn.skin
        vw = (W[idx[id(sn)]] @ np.c_[mesh.verts, np.ones(len(mesh.verts))].T).T[:, :3]
        dom = mesh.windex[np.arange(len(vw)), mesh.weights.argmax(1)]
        keep = np.array([not names[d].startswith(tuple(skip)) for d in dom])
        pts.append(vw[keep])
    v = np.concatenate(pts); allv = np.concatenate([(W[idx[id(sn)]] @ np.c_[sn.skin[1].verts, np.ones(len(sn.skin[1].verts))].T).T[:, :3] for sn in rig.M.skins])
    ground = float(allv[:, 1].min())
    lat = np.abs(v @ rig.right)
    core = v[lat < np.percentile(lat, 60)]
    return float(core[:, 1].min()) - ground


def hex_die(rig, stem):
    H = XH.Hex(rig, cimex=True)
    up, fwd = rig.up, rig.fwd
    belly = belly_height(rig)
    drop = max(0.0, belly - 0.03 * H.H)
    twitch_leg = "L0" if sum(map(ord, stem)) % 2 else "R0"
    def fn(u):
        sp = bump(u, 0.0, 0.1, 0.25)                         # spasm
        col = ease((u - 0.12) / 0.45)                        # collapse
        tw = bump(u, 0.62, 0.68, 0.78) * 0.6 + bump(u, 0.7, 0.74, 0.82) * 0.4
        tg = {}
        for s, l in H.legs.items():
            # splayed in the spasm, then curled in under the dropping body
            rest = l.T
            splay = rest + l.out * (0.15 * H.reach) + up * (0.08 * H.H)
            hip_low = l.P0 - up * drop                       # where the hip ends up
            curl = hip_low + l.out * (0.22 * H.reach) + fwd * (0.05 * H.reach * (1 if s[1] == "0" else -1 if s[1] == "2" else 0)) \
                   - up * (0.15 * H.H)
            t = rest + (splay - rest) * sp
            t = t + (curl - t) * col
            if s == twitch_leg: t = t + up * (0.25 * H.H) * tw + l.out * (0.1 * H.reach) * tw
            tg[s] = t
        off = (0.0, 0.06 * H.H * sp - drop * col, 0.0)
        body = [("pitch", 9 * sp - 3 * col), ("roll", 5 * col), ("yaw", 4 * col)]
        ex = {}
        if H.has("head"): ex["head"] = [("pitch", 10 * sp - 16 * col), ("yaw", 9 * col)]
        if H.has("abdomen"): ex["abdomen"] = [("lift", 8 * sp - 7 * col)]
        if H.has("mandL"):
            for m in ("mandL", "mandR"): ex[m] = [("out", 26 * sp + 10 * col)]
        if H.has("sac"): ex["sac"] = [("lift", 10 * sp - 8 * col)]
        for w in ("wingL0", "wingR0"):
            if H.has(w): ex[w] = [("lift", 25 * sp - 12 * col)]
        return H.pose(body, off, tg, ex)
    return fn, drop


def colossus_die(rig):
    """four two-bone walking legs (femL1/tibL1...), grasping forelimbs, a tall neck: it buckles, the legs splay,
    the body comes down onto its belly, the neck and head fall forward to the ground, the abdomen sags"""
    tips = XH.foot_tips(rig)
    legs = {s: XH.Leg(rig, s, tips[s]) for s in ("L1", "L2", "R1", "R2") if s in tips}
    up, fwd = rig.up, rig.fwd
    Pb = rig.wpos(rig.root_bone)
    belly = belly_height(rig, skip=("fem", "tib", "cox", "grasp", "foot"))
    drop = max(0.0, belly - 1.0)
    reach = float(np.mean([l.l1 + l.l2 for l in legs.values()]))
    def fn(u):
        stag = math.sin(TWO_PI * 2 * u) * bump(u, 0.0, 0.15, 0.4)        # staggers
        col = ease((u - 0.1) / 0.55)
        thud = bump(u, 0.6, 0.66, 0.8)
        body = [("roll", 4 * stag + 6 * col), ("pitch", -3 * col)]
        Rb = rig.model_rot(rig.root_bone, body)
        o = up * (-drop * col + 0.01 * drop * thud)
        P = {rig.root_bone: body}
        for s, l in legs.items():
            t = l.T + l.out * (0.35 * reach * col) + fwd * (0.08 * reach * col * (1 if s[1] == "1" else -1))
            f, ti = l.solve(Pb + Rb.T @ (t - o - Pb))
            P["fem" + s] = f; P["tib" + s] = ti
        for s in ("L", "R"):
            P["cox" + s] = [("lift", -25 * col)]
            P["femF" + s] = [("lift", -30 * col)]
            P["tibF" + s] = [("lift", -40 * col)]
        P["pro"] = [("pitch", -14 * col + 4 * stag)]
        P["neck"] = [("pitch", -48 * col)]
        P["head"] = [("pitch", -10 * col), ("roll", 14 * col)]
        for m in ("mandL", "mandR"): P[m] = [("out", 18 * col)]
        for i, b in enumerate(("abd1", "abd2", "abd3")): P[b] = [("pitch", 6 * col * (1 + i))]
        return P, (0.0, -drop * col + 0.01 * drop * thud, 0.0)
    return fn, drop


def vharrak_die(rig):
    """quadruped with spread wings: it slumps onto its belly, the forelegs slide forward and the hind legs back,
    the wings fall to the ground, the neck slumps until the head lies on the ground, the jaw falls open"""
    belly = belly_height(rig, skip=("up", "lo", "ft", "wing"))
    drop = max(0.0, belly - 0.15)
    def fn(u):
        sp = bump(u, 0.0, 0.12, 0.3)
        col = ease((u - 0.12) / 0.55)
        P = {"body": [("pitch", 6 * sp - 2 * col), ("roll", 5 * col)]}
        for s in ("L", "R"):
            P["upF" + s] = [("pitch", 55 * col)]
            P["loF" + s] = [("pitch", -25 * col)]
            P["ftF" + s] = [("pitch", 20 * col)]
            P["upH" + s] = [("pitch", -50 * col)]
            P["loH" + s] = [("pitch", 35 * col)]
            P["ftH" + s] = [("pitch", 15 * col)]
            P["wing1" + s] = [("lift", 30 * sp - 18 * col)]
            P["wing2" + s] = [("lift", 5 * col)]
            P["wing3" + s] = [("lift", 9 * col)]
        for i, b in enumerate(("neck1", "neck2", "neck3")):
            P[b] = [("pitch", 10 * sp - (34, 18, 10)[i] * col), ("yaw", 8 * col)]
        P["head"] = [("pitch", 12 * sp + 14 * col), ("roll", 18 * col)]
        if "jaw" in rig.bones: P["jaw"] = [("pitch", -14 * sp - 10 * col)]
        for i in range(1, 6):
            b = "tail%d" % i
            if b in rig.bones: P[b] = [("yaw", 5 * col * i * 0.5), ("pitch", 2 * col)]
        return P, (0.0, 0.03 * drop * sp - drop * col, 0.0)
    return fn, drop

OTHER = {"cimexcolossus": (colossus_die, 3.0), "vharrak": (vharrak_die, 2.0)}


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
        if (st in HEX or st in OTHER) and os.sep + "Models" + os.sep in f and (not only or st in only): files[st] = f
    ksp = os.path.dirname(os.path.normpath(a.gamedata))
    for st, f in sorted(files.items()):
        rig = XC.Rig(f)
        if st in HEX: fn, drop = hex_die(rig, st); L = HEX[st]
        else: fn, drop = OTHER[st][0](rig); L = OTHER[st][1]
        rig.add_clip("die", fn, L, samples_per_sec=60, loop=False)
        anims = dict(dieAnim="die"); extra = dict(dieTime=L)
        print("%-15s die %.1fs, body drops %.2f m" % (st, L, drop))
        if a.out:
            dst = os.path.join(a.out, os.path.relpath(f, a.gamedata)); os.makedirs(os.path.dirname(dst), exist_ok=True)
            rig.save(dst, backup=False)
        elif a.write:
            bdir = os.path.join(ksp, "XenobiologyDev", "backup", "death_before_phase3"); os.makedirs(bdir, exist_ok=True)
            bk = os.path.join(bdir, os.path.basename(f))
            if not os.path.exists(bk): shutil.copy2(f, bk)
            rig.save(f, backup=False)
            for c in set(x["cfg"] for x in sp.get(st, [])):
                t = open(c, encoding="utf-8", newline="").read()
                nt, k = XH.edit_cfg_text(t, st, anims, extra)
                if k: open(c, "w", encoding="utf-8", newline="").write(nt)
    return 0

if __name__ == "__main__":
    main()
