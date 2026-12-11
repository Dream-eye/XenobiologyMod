#!/usr/bin/env python3
"""xeno_hex_clips.py - Phase 2.2: new clip set for the six-legged rigs (factory `hex`, 15 bones, and the
Cimexus `cimex` castes, 17-18 bones with mandibles / spore sac).

Every leg is driven by two-bone IK (femur + tibia, in the leg's own vertical plane, plus a turn about
vertical at the hip), so feet that are meant to be on the ground stay exactly where they were put.
Adds these clips (the factory's idle/walk/run/alert/attack/launch are kept):
    rest     (idleAnim)  feet planted while the body shifts its weight; a front-leg tap; head, abdomen and
                         mandibles alive
    threat   (alertAnim) rears up: body raised and pitched, front legs lifted and spread, waving;
                         mandibles flared and clacking
    stride   (moveAnim)  tripod gait, 60% stance, feet planted on the ground for the whole stance
    scuttle  (fleeAnim)  tripod gait, 45% stance, longer and higher steps
    strike   (attackAnim, species with ATTACK and no attack clip of their own) rear, lunge, slam the
                         front legs down, recover
moveAnimSpeed / fleeAnimSpeed are exact: stride length / stance time, in metres (model x MODEL scale).
The cycle time is chosen so the clip plays at 1x at the species' speed / fleeSpeed where it can.

Usage:  python xeno_hex_clips.py --gamedata <GameData> [--out <dir>] [--only a,b] [--write]
Prints the cfg values to use. With --write the .mu files are rewritten in place (originals copied to
XenobiologyDev/backup/hexapods_before_phase2/) and the MODEL blocks of the species are updated.
"""
import argparse, glob, json, math, os, re, shutil, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import xeno_clips as XC
import xeno_audit as XA

TWO_PI = 2 * math.pi
LEGS = ["L0", "L1", "L2", "R0", "R1", "R2"]
TRIPOD = {"L0": 0.0, "R1": 0.0, "L2": 0.0, "R0": 0.5, "L1": 0.5, "R2": 0.5}

# model stem -> species name(s) whose MODEL blocks use it, filled from the cfgs at run time
HEX_STEMS = ["mirecrawler", "stoneclaw", "dustbiter", "sandcloak", "tentacleshrimp", "grovestalker", "coralback",
             "tidestrider", "burrowshell", "basaltcrawler", "scuttler", "lanternbeetle", "ironhorn", "springhopper",
             "tidalcrawler", "cimexdrone", "cimexwarrior", "cimexguardian", "cimexmite", "cimexlauncher", "cimexdormant"]
NEW = dict(idleAnim="rest", alertAnim="threat", moveAnim="stride", fleeAnim="scuttle")

def ease(x): return 0.5 - 0.5 * math.cos(math.pi * min(1.0, max(0.0, x)))
def window(u, a, b, edge):
    return ease((u - a) / edge) * ease((b - u) / edge)

class Leg:
    def __init__(self, rig, s, tip):
        self.s = s; self.rig = rig
        self.P0 = rig.wpos("fem" + s); self.K = rig.wpos("tib" + s); self.T = tip
        up = rig.up
        h = self.T - self.P0; h = h - up * np.dot(h, up); self.u = h / np.linalg.norm(h)
        self.l1 = float(np.linalg.norm(self.K - self.P0)); self.l2 = float(np.linalg.norm(self.T - self.K))
        kr, ky = np.dot(self.K - self.P0, self.u), np.dot(self.K - self.P0, up)
        tr, ty = np.dot(self.T - self.P0, self.u), np.dot(self.T - self.P0, up)
        self.a1 = math.atan2(ky, kr); self.b2 = math.atan2(ty - ky, tr - kr)
        self.side = 1.0 if np.dot(self.P0, rig.right) > 0 else -1.0
        self.out = rig.right * self.side

    def solve(self, t):
        """Ops for fem and tib that put the foot tip on world point t (rest body frame)."""
        up = self.rig.up
        h = t - self.P0; hv = h - up * np.dot(h, up); r = float(np.linalg.norm(hv)); y = float(np.dot(h, up))
        hd = hv / (r + 1e-12)
        phi = math.atan2(float(np.dot(up, np.cross(self.u, hd))), float(np.dot(self.u, hd)))
        d = math.hypot(r, y); lo = abs(self.l1 - self.l2) + 1e-4; hi = self.l1 + self.l2 - 1e-4
        d = min(hi, max(lo, d))
        g = math.atan2(y, r)
        ca = (self.l1 ** 2 + d * d - self.l2 ** 2) / (2 * self.l1 * d); a = math.acos(max(-1.0, min(1.0, ca)))
        th1 = g + a                                               # knee-up solution
        kr, ky = self.l1 * math.cos(th1), self.l1 * math.sin(th1)
        tr, ty = d * math.cos(g), d * math.sin(g)
        th2 = math.atan2(ty - ky, tr - kr)
        d1 = math.degrees(th1 - self.a1); d2 = math.degrees((th2 - th1) - (self.b2 - self.a1))
        return [("lift", d1), ("yaw_up", math.degrees(phi))], [("lift", d2)]

def foot_tips(rig):
    W, idx, M = rig.W, rig.idx, rig.M
    tips = {}
    for sn in M.skins:
        names, mesh = sn.skin
        vw = (W[idx[id(sn)]] @ np.c_[mesh.verts, np.ones(len(mesh.verts))].T).T[:, :3]
        dom = mesh.windex[np.arange(len(vw)), mesh.weights.argmax(1)]
        for bi, n in enumerate(names):
            if n.startswith("tib"):
                v = vw[dom == bi]
                if len(v): tips[n[3:]] = v[v[:, 1].argmin()]
    return tips

class Hex:
    def __init__(self, rig, cfg_scale=1.0, speed=1.0, flee=3.0, cimex=False):
        self.rig = rig; self.scale = cfg_scale; self.cimex = cimex
        tips = foot_tips(rig)
        self.legs = {s: Leg(rig, s, tips[s]) for s in LEGS}
        self.Pb = rig.wpos(rig.root_bone)
        self.H = float(np.mean([np.dot(l.P0 - l.T, rig.up) for l in self.legs.values()]))   # hip height
        self.reach = float(np.mean([l.l1 + l.l2 for l in self.legs.values()]))
        self.speed, self.flee = max(0.05, speed), max(0.05, flee)
        self.has = lambda b: b in rig.bones

    def body_frame(self, body_ops, off):
        rig = self.rig
        Rb = rig.model_rot(rig.root_bone, body_ops)
        o = off[0] * rig.right + off[1] * rig.up + off[2] * rig.fwd
        return Rb, o

    def to_rest(self, t, Rb, o):
        return self.Pb + Rb.T @ (t - o - self.Pb)

    def pose(self, body_ops, off, targets, extra=None):
        """targets: leg -> world point (ground frame). Returns (pose dict, offset)."""
        Rb, o = self.body_frame(body_ops, off)
        P = {self.rig.root_bone: list(body_ops)}
        for s, t in targets.items():
            f, ti = self.legs[s].solve(self.to_rest(t, Rb, o))
            P["fem" + s] = f; P["tib" + s] = ti
        if extra: P.update(extra)
        return P, off

    # ------------------------------------------------------------- gaits
    def gait(self, duty, stride, lift, T):
        rig = self.rig; up, fwd = rig.up, rig.fwd
        def fn(u):
            tg = {}
            for s, leg in self.legs.items():
                q = (u + TRIPOD[s]) % 1.0
                if q < duty:
                    x = stride / 2 - stride * (q / duty); y = 0.0
                else:
                    w = (q - duty) / (1 - duty)
                    x = -stride / 2 + stride * ease(w); y = lift * math.sin(math.pi * w)
                tg[s] = leg.T + fwd * x + up * y
            bob = -0.025 * self.H * math.cos(2 * TWO_PI * u) * (stride / max(1e-6, 0.4 * self.reach))
            body = [("roll", 1.5 * math.sin(TWO_PI * u)), ("yaw", 2.0 * math.sin(TWO_PI * u))]
            ex = {}
            if self.has("head"): ex["head"] = [("yaw", -3 * math.sin(TWO_PI * u)), ("pitch", 2 * math.sin(2 * TWO_PI * u))]
            if self.has("abdomen"): ex["abdomen"] = [("yaw", 4 * math.sin(TWO_PI * u + 1)), ("lift", 2 * math.sin(2 * TWO_PI * u))]
            if self.has("mandL"):
                for m in ("mandL", "mandR"): ex[m] = [("out", 4 + 4 * math.sin(4 * TWO_PI * u))]
            if self.has("sac"): ex["sac"] = [("lift", 2 * math.sin(2 * TWO_PI * u))]
            return self.pose(body, (0.0, bob, 0.0), tg, ex)
        return fn

    def plan(self, speed, duty, kind):
        """Pick stride and cycle so the clip plays at ~1x at `speed` (m/s, world, incl. cfg scale).
        Strides are at least ~a fifth of the leg's reach (slow animals take slow, deliberate steps)
        and shrink only when the cycle would otherwise be longer than a natural maximum."""
        sc = self.scale
        Tpref = min(1.8, max(0.3, 0.55 * math.sqrt(self.H * sc))) * (1.0 if kind == "walk" else 0.6)
        smax = (0.42 if kind == "walk" else 0.55) * self.reach
        smin = (0.18 if kind == "walk" else 0.24) * self.reach
        big = math.sqrt(max(1e-6, self.H * sc))           # giants step slowly, tiny animals scurry
        lo, hi = (0.18, max(2.2, 1.0 * big)) if kind == "walk" else (0.1, max(1.2, 0.6 * big))
        s = min(smax, max(smin, duty * speed * Tpref / sc))
        T = s * sc / (duty * speed)
        if T > hi:
            T = hi; s = max(0.04 * self.reach, duty * speed * T / sc)
        if T < lo:
            T = lo
        native = s * sc / (duty * T)
        lift = (0.12 if kind == "walk" else 0.22) * self.H
        return s, T, native, lift

    # ------------------------------------------------------------- clips
    def rest(self):
        rig = self.rig; up, fwd = rig.up, rig.fwd; H = self.H
        L0 = self.legs["L0"]
        def fn(u):
            tg = {s: l.T.copy() for s, l in self.legs.items()}
            tap = window(u, 0.55, 0.72, 0.06)
            tg["L0"] = L0.T + up * (0.18 * H * tap) + fwd * (0.04 * self.reach * tap)
            off = (0.035 * H * math.sin(TWO_PI * u), 0.012 * H * math.sin(2 * TWO_PI * u), 0.025 * H * math.sin(TWO_PI * u + 1.2))
            body = [("roll", 1.5 * math.sin(TWO_PI * u)), ("pitch", 1.0 * math.sin(TWO_PI * u + 0.5))]
            ex = {}
            if self.has("head"): ex["head"] = [("yaw", 16 * math.sin(TWO_PI * u + 0.4)), ("pitch", -3 + 3 * math.sin(2 * TWO_PI * u))]
            if self.has("abdomen"): ex["abdomen"] = [("lift", 3 * math.sin(2 * TWO_PI * u)), ("yaw", 3 * math.sin(TWO_PI * u))]
            if self.has("mandL"):
                for m in ("mandL", "mandR"): ex[m] = [("out", 5 + 5 * max(0.0, math.sin(3 * TWO_PI * u)) ** 2)]
            if self.has("sac"): ex["sac"] = [("lift", 3 * math.sin(2 * TWO_PI * u))]
            return self.pose(body, off, tg, ex)
        return fn, 4.0

    def threat(self):
        rig = self.rig; up, fwd = rig.up, rig.fwd; H = self.H; R = self.reach
        rear = 1.0 if self.cimex else 0.75
        def fn(u):
            k = 1.0                                    # held pose, alive
            wave = math.sin(2 * TWO_PI * u)
            tg = {}
            for s, l in self.legs.items():
                if s[1] == "0":
                    tg[s] = (l.P0 + fwd * (0.45 * R) + up * ((0.55 + 0.12 * wave * (1 if s[0] == "L" else -1)) * H * rear)
                             + l.out * (0.35 * R))
                else:
                    tg[s] = l.T.copy()
            off = (0.0, 0.12 * H * rear + 0.01 * H * math.sin(4 * TWO_PI * u), -0.04 * R)
            body = [("pitch", 16 * rear), ("yaw", 3 * math.sin(TWO_PI * u))]
            ex = {}
            if self.has("head"): ex["head"] = [("pitch", -12 * rear), ("yaw", 8 * math.sin(TWO_PI * u))]
            if self.has("abdomen"): ex["abdomen"] = [("lift", 10 * rear + 3 * math.sin(2 * TWO_PI * u))]
            if self.has("mandL"):
                clack = max(0.0, math.sin(4 * TWO_PI * u)) ** 3
                for m in ("mandL", "mandR"): ex[m] = [("out", 22 - 18 * clack)]
            if self.has("sac"): ex["sac"] = [("lift", 6 + 4 * math.sin(4 * TWO_PI * u))]
            return self.pose(body, off, tg, ex)
        return fn, 2.0

    def strike(self):
        rig = self.rig; up, fwd = rig.up, rig.fwd; H = self.H; R = self.reach
        def fn(u):
            a = ease(u / 0.35)                                     # rear back
            b = ease((u - 0.35) / 0.15)                            # strike
            c = ease((u - 0.6) / 0.4)                              # recover
            raise_ = a * (1 - b); hit = b * (1 - c)
            tg = {}
            for s, l in self.legs.items():
                if s[1] == "0":
                    hi = l.P0 + fwd * (0.35 * R) + up * (0.7 * H) + l.out * (0.25 * R)
                    lo = l.T + fwd * (0.35 * R) - l.out * (0.1 * R)
                    tg[s] = l.T * (1 - raise_ - hit) + hi * raise_ + lo * hit
                else:
                    tg[s] = l.T.copy()
            off = (0.0, 0.14 * H * raise_ - 0.03 * H * hit, -0.08 * R * raise_ + 0.16 * R * hit)
            body = [("pitch", 20 * raise_ - 10 * hit)]
            ex = {}
            if self.has("head"): ex["head"] = [("pitch", -10 * raise_ + 8 * hit)]
            if self.has("abdomen"): ex["abdomen"] = [("lift", 12 * raise_ - 4 * hit)]
            if self.has("mandL"):
                for m in ("mandL", "mandR"): ex[m] = [("out", 25 * raise_ - 5 * hit)]
            return self.pose(body, off, tg, ex)
        return fn, 1.0

def cfg_species(gamedata):
    """stem -> list of dicts {cfg file, species name, scale, speed, fleeSpeed, attack, anims}"""
    out = {}
    for c in XA.find_cfgs(gamedata):
        root = XA.parse_cfg(open(c, encoding="utf-8", errors="replace").read())
        for n in root["_k"]:
            if n["_n"] != "XENO_LIFEFORM": continue
            v = n["_v"]
            for k in n["_k"]:
                if k["_n"] != "MODEL": continue
                stem = k["_v"].get("path", "").split("/")[-1]
                out.setdefault(stem, []).append(dict(cfg=c, name=v.get("name"), scale=XA.fnum(k["_v"].get("scale"), 1.0),
                    speed=XA.fnum(v.get("speed"), 1.0), flee=XA.fnum(v.get("fleeSpeed"), 3.0),
                    attack=any(x["_n"] == "ATTACK" for x in n["_k"]), anims={a: b for a, b in k["_v"].items() if a.endswith("Anim")}))
    return out

def build(gamedata, stems, write=False, out=None, verbose=True):
    sp = cfg_species(gamedata)
    files = {}
    for f in glob.glob(os.path.join(gamedata, "**", "*.mu"), recursive=True):
        st = os.path.splitext(os.path.basename(f))[0]
        if st in stems and os.sep + "Models" + os.sep in f: files[st] = f
    results = {}
    for st in stems:
        if st not in files: print("%-15s not found" % st); continue
        if st not in sp: print("%-15s no cfg uses it" % st); continue
        e = sp[st][0]
        rig = XC.Rig(files[st])
        need = ["fem" + s for s in LEGS] + ["tib" + s for s in LEGS]
        if any(b not in rig.bones for b in need): print("%-15s skipped: not a hexapod rig" % st); continue
        hx = Hex(rig, e["scale"] * float(rig.M.root.scl[0]) / max(1e-9, float(rig.M.root.scl[0])), e["speed"], e["flee"], cimex=st.startswith("cimex"))
        sc = e["scale"]
        sw, Tw, nw, lw = hx.plan(e["speed"], 0.6, "walk")
        sr, Tr, nr, lr = hx.plan(e["flee"], 0.45, "run")
        clips = [("rest",) + hx.rest(), ("threat",) + hx.threat(),
                 ("stride", hx.gait(0.6, sw, lw, Tw), Tw), ("scuttle", hx.gait(0.45, sr, lr, Tr), Tr)]
        want_strike = e["attack"] and not any(c.name in ("attack", "strike") for c in rig.M.clips)
        if want_strike: clips.append(("strike",) + hx.strike())
        for name, fn, L in clips:
            sps = max(30, min(120, 24.0 / L))
            rig.add_clip(name, fn, L, samples_per_sec=sps)
        anims = dict(NEW)
        if want_strike: anims["attackAnim"] = "strike"
        speeds = dict(moveAnimSpeed=round(nw, 2), fleeAnimSpeed=round(nr, 2))
        results[st] = dict(file=files[st], species=[x["name"] for x in sp[st]], anims=anims, speeds=speeds,
                           walk=dict(stride=round(sw * sc, 3), T=round(Tw, 3), play=round(e["speed"] / nw, 2)),
                           run=dict(stride=round(sr * sc, 3), T=round(Tr, 3), play=round(e["flee"] / nr, 2)), rig=rig)
        if verbose:
            print("%-15s walk %.2fm/%.2fs -> %.2f m/s (plays %.2fx)  run %.2fm/%.2fs -> %.2f m/s (plays %.2fx)%s" % (
                st, sw * sc, Tw, nw, e["speed"] / nw, sr * sc, Tr, nr, e["flee"] / nr, "  +strike" if want_strike else ""))
        if write or out:
            if out:
                dst = os.path.join(out, os.path.relpath(files[st], gamedata)); os.makedirs(os.path.dirname(dst), exist_ok=True)
                rig.save(dst, backup=False)
            else:
                ksp = os.path.dirname(os.path.normpath(gamedata))
                bdir = os.path.join(ksp, "XenobiologyDev", "backup", "hexapods_before_phase2"); os.makedirs(bdir, exist_ok=True)
                bk = os.path.join(bdir, os.path.basename(files[st]))
                if not os.path.exists(bk): shutil.copy2(files[st], bk)
                rig.save(files[st], backup=False)
    return results

def edit_cfg_text(text, stem, anims, speeds):
    """Set keys in every MODEL block whose path ends with /stem. Keeps line endings and comments."""
    nl = "\r\n" if "\r\n" in text else "\n"
    vals = dict(anims); vals.update({k: ("%g" % v) for k, v in speeds.items()})
    out = []; i = 0; n = 0
    for m in re.finditer(r"(\r?\n[ \t]*MODEL[ \t]*\r?\n[ \t]*\{)(.*?)(\r?\n[ \t]*\})", text, re.S):
        body = m.group(2); pm = re.search(r"path\s*=\s*(\S+)", body)
        if not pm or pm.group(1).split("/")[-1] != stem: continue
        nb = body
        for k, v in vals.items():
            if re.search(r"\n[ \t]*%s\s*=" % k, nb):
                nb = re.sub(r"(\n[ \t]*%s\s*=[ \t]*)([^\s/]+)" % k, lambda mm: mm.group(1) + v, nb, count=1)
            else:
                ind = re.search(r"\n([ \t]*)path", nb).group(1)
                line = re.search(r"[^\n]*path\s*=[^\r\n]*", nb).group(0)
                nb = nb.replace(line, line + nl + ind + "%s = %s" % (k, v), 1)
        out.append(text[i:m.start(2)]); out.append(nb); i = m.end(2); n += 1
    out.append(text[i:])
    return "".join(out), n

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gamedata", required=True); ap.add_argument("--out", default=None)
    ap.add_argument("--only", default=""); ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    stems = [s for s in HEX_STEMS if not a.only or s in set(a.only.split(","))]
    res = build(a.gamedata, stems, write=a.write, out=a.out)
    if a.write:
        for st, r in res.items():
            for c in set(x["cfg"] for x in cfg_species(a.gamedata).get(st, [])):
                t = open(c, encoding="utf-8", newline="").read()
                nt, n = edit_cfg_text(t, st, r["anims"], r["speeds"])
                if n: open(c, "w", encoding="utf-8", newline="").write(nt); print("  cfg %s: %d MODEL block(s)" % (os.path.relpath(c, a.gamedata), n))

if __name__ == "__main__":
    main()
