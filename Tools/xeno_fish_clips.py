#!/usr/bin/env python3
"""xeno_fish_clips.py - Phase 2.3: new clip set for the small-fish rig (factory `fish`, 7 bones:
body, head, tail1, tail2, fin, pecL, pecR). The factory's idle/swim clips are kept.

    hover    (idleAnim)  holding station: pectoral fins scull alternately, a slow lazy tail wave, a gentle drift
    cruise   (moveAnim)  a travelling body wave, head to tail, timed to the fish's length; eel-bodied species
                         (anguilliform) bend the whole body, the rest (carangiform) swim with the rear third
    dart     (fleeAnim, leapAnim)  escape: fast, deep tail kicks with the fins folded flat
    startle  (alertAnim) a C-bend flinch, then hovering tensely with fins flicking and the head tracking
moveAnimSpeed = speed and fleeAnimSpeed = fleeSpeed, so cruise and dart play at 1x at the speeds they were made for.
Usage: python xeno_fish_clips.py --gamedata <GameData> [--out <dir>] [--only a,b] [--write]
"""
import argparse, glob, math, os, random, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import xeno_clips as XC
import xeno_hex_clips as XH       # cfg helpers (cfg_species, edit_cfg_text)

TWO_PI = 2 * math.pi
SPIN = {"screwtail"}          # factory feature `screw`: the tail fin is a rotor turning whole revolutions
FISH = {"glassfin": "carangi", "silverfin": "carangi", "nebcrest": "carangi", "reefgrazer": "carangi",
        "shellrunner": "carangi", "screwtail": "anguilli", "voidmaw": "anguilli"}

def ease(x): return 0.5 - 0.5 * math.cos(math.pi * min(1.0, max(0.0, x)))

def make(rig, stem, kind, size):
    rnd = random.Random(sum(ord(c) * (i + 3) for i, c in enumerate(stem)))
    j = lambda a, b: rnd.uniform(a, b)
    L = rig.length
    Tb = min(1.4, max(0.35, 0.45 * math.sqrt(max(0.05, size)) + 0.2)) * j(0.9, 1.1)      # cruise tail-beat period
    eel = kind == "anguilli"
    # amplitude along the body (degrees of yaw per bone) and phase lag between bones
    # cumulative down the chain: the tail tip reaches ~35-40 deg in cruise (sum of the four)
    A = dict(body=(5 if eel else 2), tail1=(9 if eel else 5), tail2=(12 if eel else 11), fin=(13 if eel else 15))
    A = {k: v * j(0.9, 1.15) for k, v in A.items()}
    lag = 0.9 if eel else 0.7
    has = lambda b: b in rig.bones

    def wave(P, ph, amp=1.0, head=0.3):
        for i, b in enumerate(("body", "tail1", "tail2", "fin")):
            if has(b): P.setdefault(b, []).append(("yaw", amp * A[b] * math.sin(ph - i * lag)))
        if has("head"): P.setdefault("head", []).append(("yaw", -head * amp * A["body"] * math.sin(ph)))

    def pecs(P, sweep, flap):
        for s, sg in (("pecL", 1), ("pecR", -1)):
            if has(s): P[s] = [("sweep", sweep), ("lift", flap * sg if isinstance(flap, float) and False else flap)]

    clips = []
    # ---- hover
    Lh = 3.0
    def hover(u):
        P = {}
        ph = TWO_PI * 2 * u
        wave(P, TWO_PI * u * 1, amp=0.35)
        for s, off in (("pecL", 0.0), ("pecR", math.pi)):
            if has(s): P[s] = [("sweep", 10 + 18 * math.sin(TWO_PI * 3 * u + off)), ("lift", 12 * math.sin(TWO_PI * 3 * u + off + 0.8))]
        P["body"] = P.get("body", []) + [("pitch", 2 * math.sin(TWO_PI * u)), ("roll", 2 * math.sin(TWO_PI * u + 1))]
        return P, (0.01 * L * math.sin(TWO_PI * u), 0.02 * L * math.sin(ph), 0.01 * L * math.sin(TWO_PI * u + 2))
    clips.append(("hover", hover, Lh))
    # ---- cruise: two beats per loop, slight amplitude variation between them
    Lc = 2 * Tb
    def cruise(u):
        P = {}
        amp = 1.0 + 0.08 * math.sin(TWO_PI * u)
        wave(P, TWO_PI * 2 * u, amp=amp)
        for s in ("pecL", "pecR"):
            if has(s): P[s] = [("sweep", 30), ("lift", 4 * math.sin(TWO_PI * 2 * u))]
        return P, (0.015 * L * math.sin(TWO_PI * 2 * u), 0.0, 0.0)
    clips.append(("cruise", cruise, Lc))
    # ---- dart: fast deep kicks, fins folded; 4 beats per loop
    Td = Tb * 0.45; Ld = 4 * Td
    def dart(u):
        P = {}
        amp = 1.25 + 0.1 * math.sin(TWO_PI * u)
        wave(P, TWO_PI * 4 * u, amp=amp, head=0.15)
        for s in ("pecL", "pecR"):
            if has(s): P[s] = [("sweep", 55)]
        P["body"] = P.get("body", []) + [("pitch", -3)]
        return P, (0.03 * L * math.sin(TWO_PI * 4 * u), 0.0, 0.0)
    clips.append(("dart", dart, Ld))
    # ---- startle: C-bend flinch (first 15%), snap back, then tense hovering with fin flicks
    Ls = 2.4
    side = 1 if rnd.random() < 0.5 else -1
    def startle(u):
        P = {}
        c = ease(u / 0.06) * (1 - ease((u - 0.08) / 0.12))          # C-bend in, release
        snap = ease((u - 0.08) / 0.05) * (1 - ease((u - 0.14) / 0.12))
        k = side * (c * 1.0 - snap * 0.6)
        for b, deg in (("head", 22), ("body", 14), ("tail1", 26), ("tail2", 30), ("fin", 28)):
            if has(b): P[b] = [("yaw", k * deg)]
        calm = ease((u - 0.25) / 0.2)
        wave(P, TWO_PI * 3 * u, amp=0.25 * calm)
        flick = max(0.0, math.sin(TWO_PI * 5 * u)) ** 4 * calm
        for s, sg in (("pecL", 1), ("pecR", -1)):
            if has(s): P[s] = [("sweep", 15 - 10 * flick), ("lift", 20 * flick)]
        if has("head"): P["head"] = P.get("head", []) + [("yaw", calm * 10 * math.sin(TWO_PI * u))]
        return P, (side * 0.05 * L * c, 0.0, -0.04 * L * c)
    clips.append(("startle", startle, Ls))
    if stem in SPIN:
        turns = {"hover": 3, "cruise": 4, "dart": 8, "startle": 3}
        def spun(name, fn):
            def g(u):
                P, off = fn(u)
                P["fin"] = [("twist", 360.0 * turns[name] * u)]
                if "tail2" in P: P["tail2"] = [(op, v * 0.3) for op, v in P["tail2"]]
                return P, off
            return g
        clips = [(n, spun(n, f), L) for n, f, L in clips]
    return clips, Tb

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
        if st in FISH and os.sep + "Models" + os.sep in f and (not only or st in only): files[st] = f
    ksp = os.path.dirname(os.path.normpath(a.gamedata))
    for st, f in sorted(files.items()):
        rig = XC.Rig(f)
        if set(rig.bones) != {"body", "head", "tail1", "tail2", "fin", "pecL", "pecR"}:
            print("%-12s skipped: not the 7-bone fish rig" % st); continue
        e = sp.get(st, [{}])[0]
        size = XH.XA.fnum(None, 0) if not e else None
        size = rig.length * e.get("scale", 1.0) if e else rig.length
        clips, Tb = make(rig, st, FISH[st], size)
        for name, fn, L in clips:
            sps = 90 if st in SPIN else max(30, min(90, 16.0 / min(L, Tb)))
            rig.add_clip(name, fn, L, samples_per_sec=sps)
        anims = dict(idleAnim="hover", moveAnim="cruise", fleeAnim="dart", alertAnim="startle")
        if e and "leapAnim" in e.get("anims", {}): anims["leapAnim"] = "dart"
        speeds = dict(moveAnimSpeed=round(e.get("speed", 1.0), 2), fleeAnimSpeed=round(e.get("flee", 3.0), 2)) if e else {}
        print("%-12s %-8s beat %.2fs  %s  %s" % (st, FISH[st], Tb, ", ".join("%s %.2fs" % (n, L) for n, _, L in clips), speeds))
        if a.out:
            dst = os.path.join(a.out, os.path.relpath(f, a.gamedata)); os.makedirs(os.path.dirname(dst), exist_ok=True)
            rig.save(dst, backup=False)
        elif a.write:
            bdir = os.path.join(ksp, "XenobiologyDev", "backup", "fish_before_phase2"); os.makedirs(bdir, exist_ok=True)
            bk = os.path.join(bdir, os.path.basename(f))
            if not os.path.exists(bk): shutil.copy2(f, bk)
            rig.save(f, backup=False)
            for c in set(x["cfg"] for x in sp.get(st, [])):
                t = open(c, encoding="utf-8", newline="").read()
                nt, n = XH.edit_cfg_text(t, st, anims, speeds)
                if n: open(c, "w", encoding="utf-8", newline="").write(nt)
    return 0

if __name__ == "__main__":
    main()
