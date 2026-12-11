#!/usr/bin/env python3
"""xeno_flier_clips.py - Phase 2.1: new clip set for the small-flier template (11-bone avian glider rig).

Adds four clips to each model, keeping the existing glide/flap clips:
    hover  (idleAnim)   insects: figure-8 hovering stroke, body tilted up, abdomen and head alive
                        gliders: kiting - a few gentle flaps, then holding, head scanning
    cruise (moveAnim)   insects: steady flight with bank sway;  gliders: flap-glide cycle (3 flaps, glide)
    dart   (fleeAnim)   faster, deeper strokes, wings swept back, body pitched into the dash
    jink   (alertAnim)  evasive banking left-right with a burst of flaps at each reversal
Beat timing comes from each species' existing flap clip, so a wasp still buzzes and a kite still rows.
A per-species seed varies amplitudes and phases, so no two species share identical data.

Usage:  python xeno_flier_clips.py --gamedata <GameData> [--out <dir>] [--only a,b] [--write]
Without --write it only reports. With --write it rewrites each .mu in place (a copy of the original
goes to XenobiologyDev/backup/fliers_before_phase2/) - or into --out when given.
Re-run it after any factory rebuild of these species (the factory only makes glide/flap).
"""
import argparse, math, os, random, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import xeno_clips as XC

TWO_PI = 2 * math.pi

# model file stem -> (kind, sub)   kind: insect | glider;  sub tweaks the insect stroke
SPECIES = {
    # insects
    "glintwing": ("insect", "fly"), "duskmoth": ("insect", "moth"), "moth": ("insect", "moth"),
    "crestfly": ("insect", "fly"), "thrumwing": ("insect", "fly"),
    "glowfly": ("insect", "fly"), "lanternfly": ("insect", "moth"), "airnymph": ("insect", "damsel"),
    "stormmoth": ("insect", "moth"), "volansacus": ("insect", "fly"), "pulsewasp": ("insect", "fly"),
    "parasitewasp": ("insect", "fly"),
    # membrane gliders
    "acidkite": ("glider", ""), "skimwing": ("glider", ""), "gyrewing": ("glider", ""),
    "peakglider": ("glider", ""), "geyserkite": ("glider", ""), "skullkite": ("glider", ""),
    # draconymph: rebuilt on its own four-legged arch (Phase 4.3), no longer a small flier
    "riftskimmer": ("glider", ""), "nightglider": ("glider", ""),
}
NEW_ANIMS = dict(idleAnim="hover", moveAnim="cruise", fleeAnim="dart", alertAnim="jink")

def smooth_window(u, a, b, edge=0.06):
    """1 inside [a, b], 0 outside, with smooth cosine edges of width `edge` (u in [0,1))."""
    def ramp(x): return 0.0 if x <= 0 else 1.0 if x >= 1 else 0.5 - 0.5 * math.cos(math.pi * x)
    return ramp((u - a) / edge) * ramp((b - u) / edge)

def cycles(length, period):
    return max(1, int(round(length / period)))

def params(stem, kind, sub, Tb):
    rnd = random.Random(sum(ord(c) * (i + 7) for i, c in enumerate(stem)))
    j = lambda lo, hi: rnd.uniform(lo, hi)
    if kind == "insect":
        A = {"fly": 52, "moth": 58, "damsel": 46}[sub] * j(0.9, 1.1)
        return dict(A=A, Tb=Tb, bend=(0.12 if sub != "moth" else 0.22), twist=j(20, 30), fig8=j(0.25, 0.4),
                    hoverPitch={"fly": 20, "moth": 10, "damsel": 14}[sub] * j(0.85, 1.15),
                    flutter=(0.25 if sub == "moth" else 0.0), headPh=j(0, TWO_PI), driftPh=j(0, TWO_PI),
                    abd=j(6, 12), jinkRoll=j(24, 34), jinkYaw=j(12, 20))
    return dict(A=28 * j(0.9, 1.1), Tb=Tb, bend=1.0, twist=j(6, 10), dihedral=j(6, 10), headPh=j(0, TWO_PI),
                driftPh=j(0, TWO_PI), tailSway=j(5, 9), jinkRoll=j(26, 36), jinkYaw=j(10, 16))

def wings(P, pose, stroke_ph, A, bias=0.0, sweep=0.0, fig8=0.0, twist=0.0, bend=1.0, extra2=0.0, d2=0.55, d3=0.5):
    """Stroke both wings. stroke_ph in radians; wing2/wing3 lag behind wing1 like a flexing membrane."""
    s = math.sin(stroke_ph)
    for side in "LR":
        pose["wing1" + side] = [("lift", A * s + bias), ("sweep", sweep + fig8 * A * math.sin(2 * stroke_ph)),
                                ("twist", twist * math.cos(stroke_ph))]
        pose["wing2" + side] = [("lift", bend * d2 * A * math.sin(stroke_ph - 0.6) + extra2)]
        pose["wing3" + side] = [("lift", bend * d3 * A * math.sin(stroke_ph - 1.1)),
                                ("twist", -0.5 * twist * math.cos(stroke_ph - 1.1))]

def make_clips(rig, stem):
    kind, sub = SPECIES[stem]
    flap = rig.M.clipmap.get("flap")
    Tb = max(0.066, flap.length if flap else 0.4)
    p = params(stem, kind, sub, Tb)
    Lc = rig.length
    has = lambda b: b in rig.bones
    clips = []

    if kind == "insect":
        A = p["A"]
        def stroke(ph): return ph + p["flutter"] * math.sin(2 * ph)       # moths: uneven, fluttery beat
        # ---- hover
        L = cycles(2.0, Tb) * Tb; k = L / Tb
        def hover(u):
            ph = stroke(TWO_PI * k * u); P = {}
            wings(P, P, ph, A, bias=0.35 * A, fig8=p["fig8"], twist=p["twist"], bend=p["bend"])
            P["body"] = [("pitch", p["hoverPitch"] + 3 * math.sin(TWO_PI * 2 * u)), ("yaw", 8 * math.sin(TWO_PI * u + p["driftPh"]))]
            if has("tail1"): P["tail1"] = [("lift", -p["abd"] + 4 * math.sin(TWO_PI * 2 * u))]
            if has("tail2"): P["tail2"] = [("lift", -0.5 * p["abd"] + 3 * math.sin(TWO_PI * 2 * u - 0.7))]
            if has("head"): P["head"] = [("yaw", 20 * math.sin(TWO_PI * u + p["headPh"])), ("pitch", -8)]
            if has("neck"): P["neck"] = [("pitch", -4)]
            off = (0.03 * Lc * math.sin(TWO_PI * u + p["driftPh"]),
                   0.04 * Lc * math.sin(TWO_PI * 2 * u) + 0.012 * Lc * math.sin(TWO_PI * k * u), 0.0)
            return P, off
        clips.append(("hover", hover, L))
        # ---- cruise
        L = cycles(2.0, Tb) * Tb; k = L / Tb
        def cruise(u):
            ph = stroke(TWO_PI * k * u); P = {}
            wings(P, P, ph, 0.85 * A, bias=0.3 * A, fig8=0.4 * p["fig8"], twist=0.8 * p["twist"], bend=p["bend"])
            P["body"] = [("pitch", -6 + 2 * math.sin(TWO_PI * 2 * u)), ("roll", 6 * math.sin(TWO_PI * u + p["driftPh"]))]
            if has("tail1"): P["tail1"] = [("lift", -3 + 2 * math.sin(TWO_PI * 2 * u))]
            if has("head"): P["head"] = [("pitch", -4), ("yaw", 6 * math.sin(TWO_PI * u + p["headPh"]))]
            return P, (0.0, 0.015 * Lc * math.sin(TWO_PI * k * u), 0.0)
        clips.append(("cruise", cruise, L))
        # ---- dart
        L = cycles(1.0, 0.8 * Tb) * 0.8 * Tb; k = L / (0.8 * Tb)
        def dart(u):
            ph = stroke(TWO_PI * k * u); P = {}
            wings(P, P, ph, min(66, 1.1 * A), bias=0.3 * A, sweep=12, twist=p["twist"], bend=p["bend"])
            P["body"] = [("pitch", -18), ("roll", 10 * math.sin(TWO_PI * 2 * u))]
            if has("tail1"): P["tail1"] = [("lift", 6)]
            if has("tail2"): P["tail2"] = [("lift", 3)]
            if has("head"): P["head"] = [("pitch", 6)]
            return P, (0.0, 0.02 * Lc * math.sin(TWO_PI * k * u), 0.0)
        clips.append(("dart", dart, L))
        # ---- jink
        L = cycles(1.2, Tb) * Tb; k = L / Tb
        def jink(u):
            ph = stroke(TWO_PI * k * u); P = {}
            sw = math.sin(TWO_PI * u); sharp = math.copysign(abs(sw) ** 0.6, sw)
            wings(P, P, ph, A, bias=0.32 * A, fig8=0.5 * p["fig8"], twist=p["twist"], bend=p["bend"])
            P["body"] = [("roll", p["jinkRoll"] * sharp), ("yaw", p["jinkYaw"] * math.sin(TWO_PI * u + 0.3)),
                         ("pitch", 5 * math.sin(2 * TWO_PI * u))]
            if has("tail1"): P["tail1"] = [("lift", -4 + 6 * math.sin(2 * TWO_PI * u))]
            if has("head"): P["head"] = [("yaw", -12 * sw)]
            return P, (0.12 * Lc * sharp, 0.05 * Lc * math.sin(2 * TWO_PI * u), 0.0)
        clips.append(("jink", jink, L))

    else:   # membrane gliders
        A = p["A"]
        # ---- hover / kiting: two gentle flaps, then hold into the wind
        L = 4.0; k = cycles(L, 1.2 * Tb)
        def hover(u):
            e = smooth_window(u, 0.02, 0.02 + 2.0 / k, edge=0.05)   # two beats of the loop flap
            P = {}
            wings(P, P, TWO_PI * k * u, 0.5 * A * e, bias=p["dihedral"] + 3 * math.sin(TWO_PI * u),
                  twist=p["twist"] * e, bend=p["bend"], d2=0.35, d3=0.28)
            P["body"] = [("roll", 4 * math.sin(TWO_PI * u + p["driftPh"])), ("yaw", 3 * math.sin(TWO_PI * u + 1.0)),
                         ("pitch", 4 + 2 * math.sin(TWO_PI * 2 * u))]
            if has("tail1"): P["tail1"] = [("yaw", p["tailSway"] * math.sin(TWO_PI * 2 * u))]
            if has("tail2"): P["tail2"] = [("yaw", p["tailSway"] * math.sin(TWO_PI * 2 * u - 0.6))]
            if has("head"): P["head"] = [("yaw", 25 * math.sin(TWO_PI * u + p["headPh"])), ("pitch", -10)]
            return P, (0.0, 0.03 * Lc * math.sin(TWO_PI * 2 * u) + 0.02 * Lc * e * math.sin(TWO_PI * k * u), 0.0)
        clips.append(("hover", hover, L))
        # ---- cruise: flap-glide cycle (3 flaps, then a glide)
        L = 3 * Tb + 2.5; k = L / Tb
        fe = 3 * Tb / L
        def cruise(u):
            w = smooth_window(u, 0.0, fe, edge=0.04) if u < 0.5 else smooth_window(u - 1.0, 0.0, fe, edge=0.04)
            P = {}
            wings(P, P, TWO_PI * k * u, A * w, bias=w * 9 + (1 - w) * p["dihedral"], sweep=-6 * w * math.cos(TWO_PI * k * u),
                  twist=p["twist"] * w, bend=p["bend"], extra2=(1 - w) * (-2 + 2 * math.sin(TWO_PI * u)), d2=0.35, d3=0.28)
            P["body"] = [("pitch", -4 * w + 2 * (1 - w)), ("roll", 3 * math.sin(TWO_PI * u + p["driftPh"]))]
            if has("tail1"): P["tail1"] = [("yaw", 0.6 * p["tailSway"] * math.sin(TWO_PI * u))]
            if has("head"): P["head"] = [("yaw", 10 * math.sin(TWO_PI * u + p["headPh"])), ("pitch", -6)]
            return P, (0.0, 0.025 * Lc * w * math.sin(TWO_PI * k * u) - 0.01 * Lc * (1 - w), 0.0)
        clips.append(("cruise", cruise, L))
        # ---- dart: hard rowing strokes, wings folding back on the upstroke
        L = cycles(1.0, 0.8 * Tb) * 0.8 * Tb; k = L / (0.8 * Tb)
        def dart(u):
            ph = TWO_PI * k * u; P = {}
            wings(P, P, ph, min(40, 1.2 * A), bias=11, sweep=10 + 10 * math.cos(ph + math.pi / 2), twist=p["twist"], bend=p["bend"], d2=0.35, d3=0.28)
            P["body"] = [("pitch", -10 + 3 * math.sin(ph))]
            if has("tail1"): P["tail1"] = [("lift", 4)]
            if has("head"): P["head"] = [("pitch", 8)]
            return P, (0.0, 0.03 * Lc * math.sin(ph), 0.0)
        clips.append(("dart", dart, L))
        # ---- jink: bank left, bank right, a burst of flaps at each reversal
        L = 2.4; k = cycles(L, Tb)
        def jink(u):
            sw = math.sin(TWO_PI * u)
            e = max(0.0, math.cos(2 * TWO_PI * u)) ** 4          # flap bursts at u = 0, 0.5 (reversals)
            P = {}
            wings(P, P, TWO_PI * k * u, 0.8 * A * e, bias=p["dihedral"] - 2, twist=p["twist"] * e, bend=p["bend"], d2=0.35, d3=0.28)
            P["body"] = [("roll", p["jinkRoll"] * sw), ("yaw", p["jinkYaw"] * math.sin(TWO_PI * u - 0.4))]
            if has("tail1"): P["tail1"] = [("yaw", -12 * sw)]
            if has("tail2"): P["tail2"] = [("yaw", -8 * sw)]
            if has("head"): P["head"] = [("yaw", 20 * sw), ("pitch", -6)]
            return P, (0.05 * Lc * sw, 0.03 * Lc * e, 0.0)
        clips.append(("jink", jink, L))
    sps = max(30, min(90, 6.0 / Tb))
    return clips, sps, p

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gamedata", required=True)
    ap.add_argument("--out", default=None, help="write models here instead of in place")
    ap.add_argument("--only", default="")
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    import glob
    only = set(x.strip() for x in a.only.split(",") if x.strip())
    files = {}
    for f in glob.glob(os.path.join(a.gamedata, "**", "*.mu"), recursive=True):
        stem = os.path.splitext(os.path.basename(f))[0]
        if stem in SPECIES and "Models" in f and (not only or stem in only): files[stem] = f
    missing = sorted(set(SPECIES) - set(files) - (set(SPECIES) - only if only else set()))
    if missing: print("not found:", ", ".join(missing))
    ksp = os.path.dirname(os.path.normpath(a.gamedata))
    bdir = os.path.join(ksp, "XenobiologyDev", "backup", "fliers_before_phase2")
    for stem, f in sorted(files.items()):
        rig = XC.Rig(f)
        if len(rig.bones) != 11 or "wing1L" not in rig.bones:
            print("%-14s skipped: not the 11-bone avian rig" % stem); continue
        clips, sps, p = make_clips(rig, stem)
        for name, fn, L in clips: rig.add_clip(name, fn, L, samples_per_sec=sps)
        info = ", ".join("%s %.2fs" % (n, L) for n, _, L in clips)
        if a.write or a.out:
            if a.out:
                dst = os.path.join(a.out, os.path.relpath(f, a.gamedata)); os.makedirs(os.path.dirname(dst), exist_ok=True)
                n = rig.save(dst, backup=False)
            else:
                os.makedirs(bdir, exist_ok=True)
                bk = os.path.join(bdir, os.path.basename(f))
                if not os.path.exists(bk): shutil.copy2(f, bk)
                n = rig.save(f, backup=False)
            print("%-14s %-6s beat %.3fs  %s  -> %d bytes" % (stem, SPECIES[stem][0], p["Tb"], info, n))
        else:
            print("%-14s %-6s beat %.3fs  %s" % (stem, SPECIES[stem][0], p["Tb"], info))

if __name__ == "__main__":
    main()
