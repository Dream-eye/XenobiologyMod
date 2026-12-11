#!/usr/bin/env python3
"""xeno_serpent_clips.py - Phase 2.4: new clip set for the factory `serpent` rig
(body -> head, body -> seg0 -> seg1 -> ... -> segN, the chain running tail-ward from `body`).
The factory's idle/move/alert clips are kept; these are added alongside them.

    rest    (idleAnim)   ground: a lazy S held on the ground, slow shifts, head raised and scanning
                         water:  holding station with a slow, low wave
    slither (moveAnim)   ground: serpentine travelling wave with no slip, so the wave speed equals the
                         ground speed (moveAnimSpeed is computed, not guessed)
                         water:  anguilliform wave, amplitude growing toward the tail, wave speed = speed / slip
                         lobed:  (Anomalocaris, Rakeclaw) a gentle body wave plus a rolling wave that runs
                         the side lobes down the body
    bolt    (fleeAnim)   the same, faster and deeper, timed to fleeSpeed
    rear    (alertAnim)  ground: the front third lifts into a raised S, head level and tracking, tail stays down
                         water:  front cocked back into an S, lobes flared on the lobed species
    strike  (attackAnim) cocked S, lunge with the front straightening, recoil (only species with ATTACK)

All clips are authored as absolute angles along the body (yaw, pitch, roll at each bone) and converted to
per-bone rotations, with a root offset that keeps the body's centre of mass in place and, on the ground,
keeps the lowest point of the body on the ground.
Usage: python xeno_serpent_clips.py --gamedata <GameData> [--out <dir>] [--only a,b] [--write]
"""
import argparse, glob, math, os, random, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import xeno_clips as XC
import xeno_hex_clips as XH       # cfg helpers (cfg_species, edit_cfg_text)

TWO_PI = 2 * math.pi
# kind: ground (serpentine), worm (short fat burrower: serpentine plus a hump wave), eel (anguilliform),
# lobed (serpent rig carrying side lobes). Skyserpent and the Sagen Sea Serpent are left for Phase 4.
SERPENTS = {"ribbonsnake": "ground", "anaconda": "ground", "fleshburrower": "worm",
            "slimeeel": "eel", "explodiumeel": "eel", "ribboneel": "eel", "screwlarva": "eel", "trifin": "eel",
            "anomalocaris": "lobed", "rakeclaw": "lobed"}
SLIP = {"eel": 0.7, "lobed": 0.5}
TMIN, TMAX = 0.35, 6.0

def ease(x): return 0.5 - 0.5 * math.cos(math.pi * min(1.0, max(0.0, x)))
def deg(x): return math.degrees(x)

class Chain:
    def __init__(self, rig):
        self.rig = rig
        segs = sorted([b for b in rig.bones if b.startswith("seg")], key=lambda s: int(s[3:]))
        self.segs = segs
        pts = [rig.wpos(s) for s in segs]
        ls = [float(((pts[i + 1] - pts[i]) ** 2).sum() ** 0.5) for i in range(len(pts) - 1)]
        ls.append(ls[-1] if ls else 0.1)
        self.ls = ls
        self.L = sum(ls)
        s, mid = 0.0, []
        for l in ls: mid.append(s + l / 2); s += l
        self.mid = mid                       # arc length from body origin (s0) to each segment's midpoint
        self.n = len(segs)
        self.rest_c = self._centroid([0.0] * self.n, [0.0] * self.n)

    def _points(self, yaw, pitch):
        x = y = z = 0.0; out = []
        for i in range(self.n):
            a, p, l = math.radians(yaw[i]), math.radians(pitch[i]), self.ls[i]
            dx, dy, dz = math.sin(a) * math.cos(p), -math.cos(a) * math.cos(p), -math.sin(p)
            out.append((x + dx * l / 2, y + dy * l / 2, z + dz * l / 2, l))
            x += dx * l; y += dy * l; z += dz * l
        out.append((x, y, z, 0.0))
        return out

    def _centroid(self, yaw, pitch):
        pts = self._points(yaw, pitch)
        w = sum(p[3] for p in pts)
        return tuple(sum(p[k] * p[3] for p in pts) / w for k in range(3))

    def pose(self, body, segs, head=(0, 0, 0), ground=True, extra=(0, 0, 0)):
        """body=(yaw,pitch,roll) absolute for the body bone; segs=list of absolute (yaw,pitch,roll);
        head = local (yaw,pitch,roll). Returns (pose dict, root offset (right, up, fwd))."""
        # absolute orientation of each bone = yaw . pitch . roll (model axes); a child's own rotation is
        # parent_abs^-1 . child_abs, so the chain lands exactly on the authored absolute angles
        A = lambda t: self.rig.model_rot("body", [("roll", t[2]), ("pitch", t[1]), ("yaw", t[0])])
        Ab = A(body)
        P = {"body": [("matrix", Ab)]}
        P["head"] = [("yaw", head[0]), ("pitch", head[1]), ("roll", head[2])]
        prev = Ab
        for i, s in enumerate(self.segs):
            Ai = A(segs[i])
            P[s] = [("matrix", prev.T @ Ai)]
            prev = Ai
        yaw = [a[0] for a in segs]; pitch = [a[1] for a in segs]
        c = self._centroid(yaw, pitch); r = self.rest_c
        off_r, off_f = r[0] - c[0], r[1] - c[1]
        if ground:
            zs = [p[2] for p in self._points(yaw, pitch)]
            off_u = max(0.0, -min(zs))
        else:
            off_u = r[2] - c[2]
        return P, (off_r + extra[0], off_u + extra[1], off_f + extra[2])


def make(rig, stem, kind, e):
    rnd = random.Random(sum(ord(c) * (i + 7) for i, c in enumerate(stem)))
    j = lambda a, b: rnd.uniform(a, b)
    C = Chain(rig); L = C.L; n = C.n
    scale = e.get("scale", 1.0) if e else 1.0
    speed = e.get("speed", 1.0) if e else 1.0
    flee = e.get("flee", 3.0) if e else 3.0
    ground = kind in ("ground", "worm")
    clips, speeds = [], {}

    def wave_timing(v, k):
        """clip period and the animSpeed that makes the wave consistent with the motion"""
        lam = L * scale / k
        c = v / SLIP.get(kind, 1.0)          # body-wave speed
        T_exact = lam / max(0.05, c)
        T = min(TMAX, max(TMIN, T_exact))
        return T, round(SLIP.get(kind, 1.0) * lam / T, 3)

    # ------------------------------------------------------------- travelling wave (move/flee)
    if kind == "ground":   K = dict(slither=(1.3, 30), bolt=(1.05, 38))
    elif kind == "worm":   K = dict(slither=(1.0, 14), bolt=(1.0, 20))
    elif kind == "eel":    K = dict(slither=(0.95, 24), bolt=(0.85, 32))
    else:                  K = dict(slither=(0.7, 7), bolt=(0.7, 10))
    K = {k: (a * j(0.95, 1.05), th * j(0.92, 1.08)) for k, (a, th) in K.items()}

    def travel(k, theta, roll_amp=0.0, hump=0.0):
        def fn(u):
            segs = []
            for i in range(n):
                s = C.mid[i] / L
                env = 1.0 if kind in ("ground", "worm") else (0.3 + 0.7 * s)
                ph = TWO_PI * (k * s - u)
                y = theta * env * math.sin(ph)
                p = hump * math.sin(TWO_PI * (2 * s + u)) if hump else 0.0      # worm: humps run head-ward
                r = roll_amp * math.sin(TWO_PI * (1.6 * s - 2 * u)) if roll_amp else 0.0
                segs.append((y, p, r))
            env0 = 1.0 if kind in ("ground", "worm") else 0.3
            b = theta * env0 * math.sin(TWO_PI * (-u))
            body = (b, 0.0, 0.0)
            head = (-0.65 * b, (6.0 if ground else 0.0), 0.0)
            return C.pose(body, segs, head, ground=ground)
        return fn

    for name, v in (("slither", speed), ("bolt", flee)):
        k, th = K[name]
        T, aspd = wave_timing(v, k)
        roll = (18 if name == "slither" else 24) if kind == "lobed" else 0.0
        hump = (5 if name == "slither" else 7) if kind == "worm" else 0.0
        clips.append((name, travel(k, th, roll, hump), T))
        speeds["moveAnimSpeed" if name == "slither" else "fleeAnimSpeed"] = aspd

    # ------------------------------------------------------------- rest (idle)
    Lr = 6.0
    side = 1 if rnd.random() < 0.5 else -1
    def rest(u):
        segs = []
        drift = 0.08 * math.sin(TWO_PI * u)
        for i in range(n):
            s = C.mid[i] / L
            if ground:
                y = side * 32 * math.sin(TWO_PI * (1.0 * s + 0.15 + drift)) * (0.6 + 0.4 * s)
                p = 0.0
                r = 0.0
            else:
                env = 0.3 + 0.7 * s
                y = 8 * env * math.sin(TWO_PI * (0.8 * s - u))
                p = 3 * math.sin(TWO_PI * (s - u))
                r = 10 * math.sin(TWO_PI * (1.6 * s - 3 * u)) if kind == "lobed" else 0.0
            segs.append((y, p, r))
        b0 = side * 32 * math.sin(TWO_PI * (0.15 + drift)) * 0.6 if ground else 3 * math.sin(TWO_PI * u)
        scan = 22 * math.sin(TWO_PI * u) + 8 * math.sin(TWO_PI * 3 * u + 1)
        tilt = 6 * max(0.0, math.sin(TWO_PI * 2 * u)) ** 6
        lift = 14 if ground else 2
        body = (b0, 4.0 if ground else 2 * math.sin(TWO_PI * u), 0.0)
        head = (scan - 0.6 * b0, lift + tilt, 5 * math.sin(TWO_PI * u + 2))
        extra = (0, 0.01 * L * math.sin(TWO_PI * u), 0) if not ground else (0, 0, 0)
        return C.pose(body, segs, head, ground=ground, extra=extra)
    clips.append(("rest", rest, Lr))

    # ------------------------------------------------------------- rear (alert) and strike
    front = 0.38 * L
    def cocked(amt, s_amp, rise, sway=0.0):
        """the raised, S-bent front: rise = absolute pitch at the front (deg), s_amp = lateral S (deg)"""
        segs = []
        for i in range(n):
            s = C.mid[i]
            f = min(1.0, s / front)
            p = rise * amt * (1 - ease(f))
            y = s_amp * amt * math.sin(TWO_PI * f) * (1 - f) * 1.6 + sway * (1 - f)
            r = 0.0
            segs.append((y, p, r))
        body = (sway, rise * amt * 1.1, 0.0)
        head = (-sway * 0.8, -rise * amt * 0.9, 0.0)
        return segs, body, head

    Lal = 3.0
    rise_g = 46 if kind == "ground" else (34 if kind == "worm" else 18)
    def rear(u):
        a = 1.0 + 0.06 * math.sin(TWO_PI * u)                # held up (the plugin cross-fades into it), breathing
        sway = 7 * math.sin(TWO_PI * 2 * u) * a
        segs, body, head = cocked(a, 28, rise_g, sway)
        if kind == "lobed":
            segs = [(y, p, 22 * a + 10 * a * math.sin(TWO_PI * (1.6 * C.mid[i] / L - 6 * u))) for i, (y, p, r) in enumerate(segs)]
        head = (head[0] + 10 * a * math.sin(TWO_PI * u + 1), head[1], head[2])
        return C.pose(body, segs, head, ground=ground)
    clips.append(("rear", rear, Lal))

    if e and e.get("attack"):
        Ls = 1.8
        def strike(u):
            # played once, stretched to ATTACK duration; the blow lands at hitTime (default 0.42 normalised):
            # 0-0.28 cock back harder, 0.28-0.40 lunge, 0.40-0.50 hold, 0.50-1.0 recoil to the cocked pose
            cock = ease(u / 0.28) * (1 - ease((u - 0.28) / 0.1))
            lunge = ease((u - 0.28) / 0.12) * (1 - ease((u - 0.5) / 0.5))
            s_amp = 28 + 14 * cock - 26 * lunge
            rise = rise_g * (1 + 0.15 * cock - 0.65 * lunge)
            segs, body, head = cocked(1.0, s_amp, rise)
            head = (head[0], head[1] - 18 * lunge + 10 * cock, head[2])
            fwd = (0.18 * lunge - 0.05 * cock) * L
            return C.pose(body, segs, head, ground=ground, extra=(0, 0, fwd))
        clips.append(("strike", strike, Ls))
    return clips, speeds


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
        if st in SERPENTS and os.sep + "Models" + os.sep in f and (not only or st in only): files[st] = f
    ksp = os.path.dirname(os.path.normpath(a.gamedata))
    for st, f in sorted(files.items()):
        rig = XC.Rig(f)
        if "body" not in rig.bones or "head" not in rig.bones or "seg0" not in rig.bones:
            print("%-14s skipped: not the serpent rig" % st); continue
        e = sp.get(st, [{}])[0]
        clips, speeds = make(rig, st, SERPENTS[st], e)
        for name, fn, L in clips:
            rig.add_clip(name, fn, L, samples_per_sec=max(30, min(90, 30.0 / L)))
        anims = dict(idleAnim="rest", moveAnim="slither", fleeAnim="bolt", alertAnim="rear")
        if any(c[0] == "strike" for c in clips): anims["attackAnim"] = "strike"
        print("%-14s %-6s %s  %s" % (st, SERPENTS[st], ", ".join("%s %.2fs" % (n, L) for n, _, L in clips), speeds))
        if a.out:
            dst = os.path.join(a.out, os.path.relpath(f, a.gamedata)); os.makedirs(os.path.dirname(dst), exist_ok=True)
            rig.save(dst, backup=False)
        elif a.write:
            bdir = os.path.join(ksp, "XenobiologyDev", "backup", "serpents_before_phase2"); os.makedirs(bdir, exist_ok=True)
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
