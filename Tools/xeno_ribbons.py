#!/usr/bin/env python3
"""
xeno_ribbons.py - draw Final Frontier ribbons (120 x 32 PNG) for every XENO_RIBBON node in a cfg file.

    python xeno_ribbons.py ../Ribbons/XenoRibbons.cfg --gamedata "C:/.../GameData" [--sheet sheet.png]

Each ribbon is a woven service ribbon with a metal device pinned to the centre, in the style of
Final Frontier's own ribbons:
  * fabric  - a symmetric stripe pattern per category, always carrying the Xenobiology bioluminescent
              pinstripe, with a woven texture, a slight convex sheen and a bevelled edge
  * device  - a cast-metal emblem with outline, highlight and drop shadow
  * tier    - artTier 1/2/3 adds a pair of bronze / silver / gold stars beside the device
  * first   - artFirst = true makes the device gold and wraps it in a laurel (world-first ribbons)

cfg keys read (all optional except artField / artEmblem):
  artField   discovery | sampling | lab | panspermia | fossil | lair | interaction | combat | xenocide | misadventure | zoo
  artEmblem  eye | vial | microscope | tree | seed | ammonite | skull | cave | cyclops | saddle | speech | claws | paw
  artTier    0-3
  artFirst   true / false
  artStripe  #rrggbb outer stripe colour (per-body ribbons)
  artMetal   gold | silver | bronze | steel  (override the device metal)
"""
import argparse
import math
import os
import random
import re
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFilter

W, H = 120, 32          # Final Frontier ribbon size
S = 8                   # supersampling for the vector work
GLOW = (64, 236, 196)   # the shared Xenobiology pinstripe

# per category: outer, accent, field, extra-pattern
FIELDS = {
    "discovery":    dict(outer=(12, 64, 72),   accent=(176, 238, 226), field=(24, 124, 132)),
    "sampling":     dict(outer=(24, 64, 34),   accent=(214, 236, 150), field=(52, 128, 66)),
    "lab":          dict(outer=(44, 30, 84),   accent=(214, 196, 255), field=(98, 70, 160)),
    "panspermia":   dict(outer=(10, 14, 40),   accent=(250, 206, 120), field=(30, 44, 104), stars=True),
    "fossil":       dict(outer=(84, 54, 22),   accent=(244, 222, 170), field=(160, 116, 56), strata=True),
    "lair":         dict(outer=(30, 34, 40),   accent=(196, 204, 214), field=(78, 86, 98)),
    "interaction":  dict(outer=(96, 56, 10),   accent=(255, 228, 160), field=(184, 120, 30)),
    "combat":       dict(outer=(64, 10, 14),   accent=(236, 186, 160), field=(146, 30, 36)),
    "xenocide":     dict(outer=(6, 6, 8),      accent=(132, 18, 22),   field=(20, 20, 24)),
    "misadventure": dict(outer=(70, 70, 20),   accent=(244, 240, 170), field=(130, 128, 44)),
    "zoo":          dict(outer=(30, 60, 30),   accent=(232, 214, 160), field=(150, 104, 46)),
}

METALS = {  # top, middle, bottom of the cast gradient
    "gold":   ((255, 240, 168), (226, 176, 58), (128, 84, 18)),
    "silver": ((250, 252, 255), (188, 196, 208), (96, 104, 118)),
    "bronze": ((244, 196, 146), (184, 116, 60), (96, 54, 24)),
    "steel":  ((214, 224, 232), (130, 142, 154), (58, 66, 76)),
}
TIER_METAL = [None, "bronze", "silver", "gold"]
OUTLINE = (34, 24, 12)


# ----------------------------------------------------------------------------------------------- cfg

def parse_cfg(path):
    text = open(path, encoding="utf-8").read()
    text = re.sub(r"//[^\n]*", "", text)
    out = []
    for m in re.finditer(r"XENO_RIBBON\s*\{(.*?)\}", text, re.S):
        d = {}
        for line in m.group(1).splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                d[k.strip()] = v.strip()
        if "code" in d and "texture" in d:
            out.append(d)
    return out


def hexcol(s):
    s = s.lstrip("#")
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def scale(c, k):
    return tuple(max(0, min(255, int(round(v * k)))) for v in c)


# ----------------------------------------------------------------------------------------------- fabric

def stripe_pattern(f, outer):
    """Half pattern from the edge to the centre: (width px, colour). Mirrored for the right half."""
    o, a, fl = outer, f["accent"], f["field"]
    deep = mix(fl, o, 0.3)
    return [
        (3, o), (1, GLOW), (2, o), (2, mix(o, fl, 0.5)),
        (2, a), (1, fl), (1, a), (3, deep), (6, fl),
        (1, mix(fl, a, 0.45)), (2, fl), (1, mix(fl, a, 0.45)), (35, fl),
    ]


def draw_fabric(d, rng):
    f = FIELDS.get(d.get("artField", "discovery"), FIELDS["discovery"])
    outer = hexcol(d["artStripe"]) if d.get("artStripe") else f["outer"]
    img = Image.new("RGB", (W, H), f["field"])
    px = img.load()

    cols = []
    for w, c in stripe_pattern(f, outer):
        cols += [c] * w
    cols = (cols + [f["field"]] * W)[:W // 2]
    cols = cols + cols[::-1]

    for x in range(W):
        for y in range(H):
            c = cols[x]
            # woven texture: alternating warp threads, a fine weft rib, a little slub noise
            k = 1.0
            k += 0.035 if x % 2 == 0 else -0.035
            k += 0.025 if (y + (x // 2)) % 2 == 0 else -0.015
            k += rng.uniform(-0.025, 0.025)
            # convex sheen: brightest a little above centre, falling off to top and bottom
            t = (y + 0.5) / H
            k *= 0.84 + 0.26 * math.exp(-((t - 0.38) ** 2) / 0.06)
            px[x, y] = scale(c, k)

    if f.get("stars"):  # panspermia: a sparse starfield woven into the centre field
        for _ in range(14):
            x, y = rng.randint(30, W - 31), rng.randint(4, H - 5)
            if abs(x - W / 2) < 15:
                continue
            px[x, y] = mix(px[x, y], (255, 236, 190), rng.uniform(0.35, 0.7))
            if rng.random() < 0.3:   # a few brighter stars with a soft cross
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    px[x + dx, y + dy] = mix(px[x + dx, y + dy], (255, 236, 190), 0.22)
    if f.get("strata"):  # fossil: faint sediment bands across the centre field
        for y, k in ((7, 0.95), (8, 1.04), (22, 0.95), (23, 1.04), (26, 0.96)):
            for x in range(22, W - 22):
                px[x, y] = scale(px[x, y], k)

    # bevel: light from the top left, as on Final Frontier's ribbons
    for x in range(W):
        px[x, 0] = mix(px[x, 0], (255, 255, 255), 0.45)
        px[x, 1] = mix(px[x, 1], (255, 255, 255), 0.12)
        px[x, H - 1] = mix(px[x, H - 1], (0, 0, 0), 0.6)
        px[x, H - 2] = mix(px[x, H - 2], (0, 0, 0), 0.2)
    for y in range(H):
        px[0, y] = mix(px[0, y], (255, 255, 255), 0.3)
        px[W - 1, y] = mix(px[W - 1, y], (0, 0, 0), 0.5)
    return img


# ----------------------------------------------------------------------------------------------- emblem masks
# Every emblem is drawn as a white silhouette on a black L-mode canvas of size (W*S, H*S), centred on
# (cx, cy) with "radius" r. Black (0) cuts holes. Silhouettes, not line art: they have to read at 24 px.

def _poly_ellipse(cx, cy, rx, ry, n=64, a0=0, a1=2 * math.pi):
    return [(cx + rx * math.cos(a0 + (a1 - a0) * i / n), cy + ry * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + 1)]


def _thick(dr, pts, w, fill=255):
    dr.line(pts, fill=fill, width=int(w), joint="curve")
    for p in (pts[0], pts[-1]):
        dr.ellipse([p[0] - w / 2, p[1] - w / 2, p[0] + w / 2, p[1] + w / 2], fill=fill)


def m_eye(dr, cx, cy, r):
    # almond eye with a slit pupil and three sensory tendrils: unmistakably alien
    top = [(cx - r, cy)] + [(cx + r * math.cos(a), cy - r * 0.62 * math.sin(a)) for a in [math.pi - i * math.pi / 40 for i in range(41)]]
    bot = [(cx + r * math.cos(a), cy + r * 0.52 * math.sin(a)) for a in [i * math.pi / 40 for i in range(41)]]
    dr.polygon(top + bot, fill=255)
    dr.ellipse([cx - r * 0.47, cy - r * 0.47, cx + r * 0.47, cy + r * 0.47], fill=0)
    dr.ellipse([cx - r * 0.36, cy - r * 0.36, cx + r * 0.36, cy + r * 0.36], fill=255)
    dr.polygon([(cx, cy - r * 0.42), (cx + r * 0.1, cy), (cx, cy + r * 0.42), (cx - r * 0.1, cy)], fill=0)
    for sx, h in ((-0.5, 0.95), (0.0, 1.05), (0.5, 0.95)):
        x0 = cx + sx * r
        _thick(dr, [(x0, cy - r * 0.5), (x0 + sx * r * 0.25, cy - r * h * 0.85)], r * 0.12)
        dr.ellipse([x0 + sx * r * 0.25 - r * 0.11, cy - r * h * 0.85 - r * 0.11, x0 + sx * r * 0.25 + r * 0.11, cy - r * h * 0.85 + r * 0.11], fill=255)


def m_vial(dr, cx, cy, r):
    w = r * 0.42
    dr.rounded_rectangle([cx - w * 1.35, cy - r * 0.98, cx + w * 1.35, cy - r * 0.78], radius=r * 0.08, fill=255)   # rim
    dr.rounded_rectangle([cx - w, cy - r * 0.86, cx + w, cy + r * 0.98], radius=w, fill=255)                        # tube
    dr.rounded_rectangle([cx - w * 0.62, cy - r * 0.72, cx + w * 0.62, cy + r * 0.84], radius=w * 0.6, fill=0)      # glass
    dr.rounded_rectangle([cx - w * 0.62, cy - r * 0.05, cx + w * 0.62, cy + r * 0.84], radius=w * 0.6, fill=255)    # specimen fluid
    dr.rectangle([cx - w * 0.62, cy - r * 0.05, cx + w * 0.62, cy + r * 0.12], fill=255)
    for bx, by, br in ((-0.12, 0.32, 0.09), (0.14, 0.55, 0.07), (0.0, 0.18, 0.05)):
        dr.ellipse([cx + bx * r - br * r, cy + by * r - br * r, cx + bx * r + br * r, cy + by * r + br * r], fill=0)
    # a tiny creature silhouette floating in it
    dr.ellipse([cx - r * 0.13, cy - r * 0.42, cx + r * 0.13, cy - r * 0.22], fill=255)


def m_microscope(dr, cx, cy, r):
    dr.rounded_rectangle([cx - r * 0.85, cy + r * 0.72, cx + r * 0.75, cy + r * 0.98], radius=r * 0.1, fill=255)   # base
    _thick(dr, [(cx + r * 0.35, cy + r * 0.78), (cx + r * 0.5, cy + r * 0.3), (cx + r * 0.42, cy - r * 0.15), (cx + r * 0.1, cy - r * 0.45)], r * 0.26)  # arm
    dr.rectangle([cx - r * 0.55, cy + r * 0.28, cx + r * 0.42, cy + r * 0.42], fill=255)                             # stage
    ang = math.radians(-28)
    def rot(px_, py_):
        return (cx - r * 0.18 + px_ * math.cos(ang) - py_ * math.sin(ang), cy - r * 0.2 + px_ * math.sin(ang) + py_ * math.cos(ang))
    tube = [rot(-r * 0.17, -r * 0.8), rot(r * 0.17, -r * 0.8), rot(r * 0.14, r * 0.38), rot(-r * 0.14, r * 0.38)]
    dr.polygon(tube, fill=255)
    eye = [rot(-r * 0.24, -r * 0.98), rot(r * 0.24, -r * 0.98), rot(r * 0.24, -r * 0.82), rot(-r * 0.24, -r * 0.82)]
    dr.polygon(eye, fill=255)
    obj = [rot(-r * 0.08, r * 0.38), rot(r * 0.08, r * 0.38), rot(r * 0.06, r * 0.56), rot(-r * 0.06, r * 0.56)]
    dr.polygon(obj, fill=255)


def m_tree(dr, cx, cy, r):
    # the tree of life: round canopy with its branching cut into it, on a rooted trunk
    for ox, oy, rad in ((0, -0.42, 0.5), (-0.45, -0.18, 0.4), (0.45, -0.18, 0.4), (-0.25, -0.6, 0.36), (0.25, -0.6, 0.36), (0, -0.05, 0.38)):
        dr.ellipse([cx + (ox - rad) * r, cy + (oy - rad) * r, cx + (ox + rad) * r, cy + (oy + rad) * r], fill=255)
    _thick(dr, [(cx, cy + r * 0.7), (cx, cy - r * 0.05)], r * 0.26)
    cut = max(2, int(r * 0.075))
    def branch(x, y, ang, length, depth):
        x2, y2 = x + length * math.cos(ang), y - length * math.sin(ang)
        dr.line([(x, y), (x2, y2)], fill=0, width=cut)
        if depth:
            for da in (-0.55, 0.55):
                branch(x2, y2, ang + da, length * 0.62, depth - 1)
    branch(cx, cy + r * 0.12, math.pi / 2, r * 0.38, 2)
    for sx in (-1, 1):  # roots
        _thick(dr, [(cx, cy + r * 0.6), (cx + sx * r * 0.3, cy + r * 0.84), (cx + sx * r * 0.6, cy + r * 0.94)], r * 0.15)


def m_paw(dr, cx, cy, r):
    # the Xenozoo: a paw print - a broad pad and four toes - with a single alien extra toe-claw
    dr.polygon(_poly_ellipse(cx, cy + r * 0.32, r * 0.58, r * 0.46, 32), fill=255)
    for dx, dy, rx, ry in ((-0.78, -0.18, 0.2, 0.26), (-0.3, -0.62, 0.21, 0.28), (0.3, -0.62, 0.21, 0.28), (0.78, -0.18, 0.2, 0.26)):
        dr.polygon(_poly_ellipse(cx + r * dx, cy + r * dy, r * rx, r * ry, 24), fill=255)
    dr.polygon(_poly_ellipse(cx, cy - r * 0.98, r * 0.11, r * 0.16, 16), fill=255)


def m_seed(dr, cx, cy, r):
    # panspermia: a seed riding a comet, sprouting as it falls
    hx, hy = cx + r * 0.3, cy + r * 0.25
    tail = [(hx - r * 0.05, hy - r * 0.32), (cx - r * 1.0, cy - r * 0.85), (cx - r * 0.55, cy - r * 0.35), (cx - r * 1.0, cy - r * 0.35),
            (cx - r * 0.4, cy + r * 0.05), (cx - r * 0.9, cy + r * 0.2), (hx - r * 0.25, hy + r * 0.3)]
    dr.polygon(tail, fill=255)
    dr.ellipse([hx - r * 0.42, hy - r * 0.42, hx + r * 0.42, hy + r * 0.42], fill=255)
    dr.ellipse([hx - r * 0.27, hy - r * 0.27, hx + r * 0.27, hy + r * 0.27], fill=0)
    dr.ellipse([hx - r * 0.17, hy - r * 0.17, hx + r * 0.17, hy + r * 0.17], fill=255)   # the seed core
    # sprout with two leaves
    _thick(dr, [(hx + r * 0.25, hy - r * 0.3), (hx + r * 0.45, hy - r * 0.62), (hx + r * 0.42, hy - r * 0.95)], r * 0.1)
    dr.polygon(_poly_ellipse(hx + r * 0.65, hy - r * 0.7, r * 0.2, r * 0.1, 24), fill=255)
    dr.polygon(_poly_ellipse(hx + r * 0.22, hy - r * 0.82, r * 0.18, r * 0.09, 24), fill=255)


def m_ammonite(dr, cx, cy, r):
    # coiled shell: a disc with a bold spiral suture cut into it, opening at the rim
    rr = r * 0.97
    dr.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=255)
    turns, a0 = 2.35, -0.6
    pts = []
    for i in range(200):
        t = i / 199
        ang = a0 + t * turns * 2 * math.pi
        rad = rr * (0.06 + 0.94 * t)
        pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    dr.line(pts, fill=0, width=int(r * 0.15), joint="curve")
    # a few ribs on the outer whorl
    for k in range(7):
        ang = a0 + turns * 2 * math.pi - 0.5 - k * 0.62
        t = (ang - a0) / (turns * 2 * math.pi)
        ro, ri = rr * (0.06 + 0.94 * t), rr * (0.06 + 0.94 * max(0.0, t - 1 / turns))
        r_out, r_in = min(rr * 0.9, ro * 0.95), ri + (ro - ri) * 0.4
        if r_out - r_in > r * 0.1:
            dr.line([(cx + r_in * math.cos(ang), cy + r_in * math.sin(ang)), (cx + r_out * math.cos(ang + 0.1), cy + r_out * math.sin(ang + 0.1))],
                    fill=0, width=max(2, int(r * 0.07)))


def m_skull(dr, cx, cy, r):
    # the Fallen Titan: a horned megafauna skull
    dr.ellipse([cx - r * 0.62, cy - r * 0.72, cx + r * 0.62, cy + r * 0.38], fill=255)
    dr.rounded_rectangle([cx - r * 0.42, cy + r * 0.05, cx + r * 0.42, cy + r * 0.9], radius=r * 0.18, fill=255)
    for sx in (-1, 1):
        horn = [(cx + sx * r * 0.45, cy - r * 0.35), (cx + sx * r * 0.95, cy - r * 0.55), (cx + sx * r * 1.05, cy - r * 0.95),
                (cx + sx * r * 0.82, cy - r * 0.62), (cx + sx * r * 0.42, cy - r * 0.6)]
        dr.polygon(horn, fill=255)
        dr.ellipse([cx + sx * r * 0.27 - r * 0.2, cy - r * 0.32, cx + sx * r * 0.27 + r * 0.2, cy + r * 0.04], fill=0)
    dr.polygon([(cx, cy + r * 0.12), (cx - r * 0.1, cy + r * 0.34), (cx + r * 0.1, cy + r * 0.34)], fill=0)
    for i in range(-2, 3):
        dr.rectangle([cx + i * r * 0.15 - r * 0.035, cy + r * 0.55, cx + i * r * 0.15 + r * 0.035, cy + r * 0.86], fill=0)


def _cave_mouth(dr, cx, cy, r):
    # a rugged rock dome with a dark arched mouth
    rng = random.Random(7)
    dome = []
    for i in range(29):
        a = math.pi + i * math.pi / 28
        k = 1.0 + (rng.uniform(-0.07, 0.07) if 0 < i < 28 else 0)
        dome.append((cx + r * 1.08 * k * math.cos(a), cy + r * 0.96 + r * 1.85 * k * math.sin(a)))
    dr.polygon(dome, fill=255)
    mouth = _poly_ellipse(cx, cy + r * 0.97, r * 0.56, r * 1.02, 40, math.pi, 2 * math.pi)
    dr.polygon(mouth, fill=0)
    for x0, y0, x1, y1 in ((-0.85, -0.2, -0.62, 0.15), (0.7, -0.35, 0.86, 0.05), (-0.25, -0.62, 0.05, -0.72)):   # cracks
        dr.line([(cx + x0 * r, cy + y0 * r), (cx + x1 * r, cy + y1 * r)], fill=0, width=max(2, int(r * 0.06)))
    return mouth


def m_cave(dr, cx, cy, r):
    _cave_mouth(dr, cx, cy, r)
    for sx, l in ((-0.3, 0.32), (-0.08, 0.45), (0.16, 0.36), (0.36, 0.22)):   # stalactites
        x = cx + sx * r
        top = cy + r * 0.97 - r * 1.02 * math.sqrt(max(0.0, 1 - (sx / 0.56) ** 2))
        dr.polygon([(x - r * 0.09, top - r * 0.04), (x + r * 0.09, top - r * 0.04), (x, top + r * l)], fill=255)


def m_cyclops(dr, cx, cy, r):
    _cave_mouth(dr, cx, cy, r)
    ey = cy + r * 0.4
    dr.polygon(_poly_ellipse(cx, ey, r * 0.46, r * 0.3, 40), fill=255)
    dr.ellipse([cx - r * 0.2, ey - r * 0.2, cx + r * 0.2, ey + r * 0.2], fill=0)
    dr.polygon([(cx, ey - r * 0.18), (cx + r * 0.06, ey), (cx, ey + r * 0.18), (cx - r * 0.06, ey)], fill=255)


def m_saddle(dr, cx, cy, r):
    dr.polygon(_poly_ellipse(cx, cy - r * 0.1, r * 0.95, r * 0.55, 48, math.pi * 1.05, math.pi * 1.95) + [(cx + r * 0.6, cy + r * 0.05), (cx - r * 0.6, cy + r * 0.05)], fill=255)
    _thick(dr, [(cx, cy), (cx, cy + r * 0.62)], r * 0.12)
    dr.ellipse([cx - r * 0.26, cy + r * 0.56, cx + r * 0.26, cy + r * 0.98], fill=255)
    dr.ellipse([cx - r * 0.14, cy + r * 0.68, cx + r * 0.14, cy + r * 0.86], fill=0)


def m_speech(dr, cx, cy, r):
    dr.rounded_rectangle([cx - r * 0.95, cy - r * 0.8, cx + r * 0.95, cy + r * 0.45], radius=r * 0.35, fill=255)
    dr.polygon([(cx - r * 0.45, cy + r * 0.35), (cx - r * 0.7, cy + r * 0.98), (cx - r * 0.05, cy + r * 0.4)], fill=255)
    # alien glyphs: a ring, a crescent, a dotted bar
    g = r * 0.2
    dr.ellipse([cx - r * 0.55 - g, cy - r * 0.18 - g, cx - r * 0.55 + g, cy - r * 0.18 + g], outline=0, width=int(r * 0.08))
    dr.arc([cx - g, cy - r * 0.18 - g, cx + g, cy - r * 0.18 + g], 200, 520, fill=0, width=int(r * 0.09))
    dr.line([(cx + r * 0.42, cy - r * 0.38), (cx + r * 0.42, cy + r * 0.02)], fill=0, width=int(r * 0.08))
    dr.ellipse([cx + r * 0.6 - r * 0.06, cy - r * 0.24, cx + r * 0.6 + r * 0.06, cy - r * 0.12], fill=0)


def m_claws(dr, cx, cy, r):
    # three curved, tapering claw slashes
    for i in range(-1, 2):
        ox = cx + i * r * 0.42
        pts_l, pts_r = [], []
        for k in range(21):
            t = k / 20
            x = ox - r * 0.35 + r * 0.7 * t + r * 0.25 * math.sin(t * math.pi)
            y = cy - r * 0.95 + r * 1.9 * t
            w = r * 0.14 * math.sin(t * math.pi) + r * 0.01
            pts_l.append((x - w, y)); pts_r.append((x + w, y))
        dr.polygon(pts_l + pts_r[::-1], fill=255)


EMBLEMS = dict(paw=m_paw, eye=m_eye, vial=m_vial, microscope=m_microscope, tree=m_tree, seed=m_seed, ammonite=m_ammonite, skull=m_skull,
               cave=m_cave, cyclops=m_cyclops, saddle=m_saddle, speech=m_speech, claws=m_claws)


def m_star(dr, cx, cy, r):
    dr.polygon([(cx + (r if i % 2 == 0 else r * 0.42) * math.cos(-math.pi / 2 + i * math.pi / 5),
                 cy + (r if i % 2 == 0 else r * 0.42) * math.sin(-math.pi / 2 + i * math.pi / 5)) for i in range(10)], fill=255)


def m_laurel(dr, cx, cy, r):
    # two laurel branches cupping the device from below, leaves pointing up the stem
    for sx in (-1, 1):
        pts = []
        for i in range(25):
            a = math.radians(100 + i * 5.2)          # from just right of bottom, round to upper left
            x, y = cx + r * 1.15 * math.cos(a), cy + r * 0.92 * math.sin(a)
            pts.append((cx - (x - cx) if sx > 0 else x, y))
        dr.line(pts, fill=255, width=max(2, int(r * 0.07)), joint="curve")
        for j in range(2, len(pts) - 1, 3):
            (x0, y0), (x1, y1) = pts[j - 1], pts[j + 1]
            ang = math.atan2(y1 - y0, x1 - x0)     # stem direction, towards the tip
            for side in (-1, 1):
                la = ang + side * 0.75
                lx, ly = pts[j][0] + r * 0.15 * math.cos(la), pts[j][1] + r * 0.15 * math.sin(la)
                leaf = [(lx + r * 0.17 * math.cos(la) * math.cos(t) - r * 0.065 * math.sin(la) * math.sin(t),
                         ly + r * 0.17 * math.sin(la) * math.cos(t) + r * 0.065 * math.cos(la) * math.sin(t))
                        for t in [k * math.pi / 10 for k in range(21)]]
                dr.polygon(leaf, fill=255)
        tx, ty = pts[-1]
        dr.ellipse([tx - r * 0.07, ty - r * 0.07, tx + r * 0.07, ty + r * 0.07], fill=255)


# ----------------------------------------------------------------------------------------------- metal casting

def cast(mask, metal):
    """Turn a supersampled L mask into an RGBA metal device: gradient, rim light, outline, shadow."""
    top, mid, bot = METALS[metal]
    w, h = mask.size
    bbox = mask.getbbox()
    if not bbox:
        return Image.new("RGBA", (w, h), (0, 0, 0, 0))
    y0, y1 = bbox[1], bbox[3]
    grad = Image.new("RGB", (1, h))
    for y in range(h):
        t = min(1.0, max(0.0, (y - y0) / max(1, y1 - y0)))
        grad.putpixel((0, y), mix(top, mid, t / 0.45) if t < 0.45 else mix(mid, bot, (t - 0.45) / 0.55))
    metal_img = grad.resize((w, h))

    # rim light on upper edges, darker lower edges: reads as raised metal
    up = ImageChops.subtract(mask, ImageChops.offset(mask, 0, S))
    down = ImageChops.subtract(mask, ImageChops.offset(mask, 0, -S))
    metal_img = Image.composite(Image.new("RGB", (w, h), mix(top, (255, 255, 255), 0.5)), metal_img, up.point(lambda v: v * 0.8))
    metal_img = Image.composite(Image.new("RGB", (w, h), scale(bot, 0.6)), metal_img, down.point(lambda v: v * 0.7))

    outline = mask.filter(ImageFilter.MaxFilter(2 * (S // 2) + 1))
    shadow = ImageChops.offset(outline, S, S).filter(ImageFilter.GaussianBlur(S * 0.8))

    out = Image.new("RGBA", (w, h), OUTLINE + (0,))
    out.paste(Image.new("RGBA", (w, h), (0, 0, 0, 150)), (0, 0), shadow.point(lambda v: v * 0.55))
    out.paste(Image.new("RGBA", (w, h), OUTLINE + (235,)), (0, 0), outline)
    out.paste(metal_img.convert("RGBA"), (0, 0), mask)
    return out


def draw_device(d):
    w, h = W * S, H * S
    cx, cy, r = w / 2, h / 2 + S * 0.45, h * 0.385
    first = d.get("artFirst", "false").lower() == "true"
    tier = int(d.get("artTier", "0") or 0)
    metal = d.get("artMetal") or ("gold" if first else "silver")

    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))

    if first:
        m = Image.new("L", (w, h), 0)
        m_laurel(ImageDraw.Draw(m), cx, cy + r * 0.05, r * 1.02)
        layer = Image.alpha_composite(layer, cast(m, "gold"))

    m = Image.new("L", (w, h), 0)
    EMBLEMS.get(d.get("artEmblem", "eye"), m_eye)(ImageDraw.Draw(m), cx, cy, r)
    layer = Image.alpha_composite(layer, cast(m, metal))

    if 1 <= tier <= 3:
        m = Image.new("L", (w, h), 0)
        dr = ImageDraw.Draw(m)
        off = r * (2.05 if first else 1.6)
        for sx in (-1, 1):
            m_star(dr, cx + sx * off, cy, r * 0.42)
            if tier >= 2:
                m_star(dr, cx + sx * (off + r * 0.85), cy, r * 0.34)
        layer = Image.alpha_composite(layer, cast(m, TIER_METAL[tier]))
    return layer.resize((W, H), Image.LANCZOS)


def draw_ribbon(d):
    rng = random.Random(d["code"])          # stable texture per ribbon
    img = draw_fabric(d, rng).convert("RGBA")
    img = Image.alpha_composite(img, draw_device(d))
    img = img.convert("RGB").filter(ImageFilter.UnsharpMask(radius=0.5, percent=35, threshold=1))
    return img


# ----------------------------------------------------------------------------------------------- main

def contact_sheet(imgs, path):
    cols, pad, zoom = 3, 14, 3
    cw, ch = W * zoom + pad, H * zoom + H + 30
    rows = (len(imgs) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * cw + pad, rows * ch + pad), (28, 30, 34))
    sd = ImageDraw.Draw(sheet)
    for i, (d, img) in enumerate(imgs):
        x, y = pad + (i % cols) * cw, pad + (i // cols) * ch
        sheet.paste(img.resize((W * zoom, H * zoom), Image.NEAREST), (x, y))
        sheet.paste(img, (x, y + H * zoom + 6))                                # true in-game size
        sd.text((x + W + 10, y + H * zoom + 8), d.get("name", d["code"]), fill=(225, 225, 225))
        sd.text((x + W + 10, y + H * zoom + 22), d["code"], fill=(140, 146, 156))
    sheet.save(path)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cfg")
    ap.add_argument("--gamedata", required=True, help="GameData folder the texture paths are relative to")
    ap.add_argument("--sheet", help="also write a contact sheet (3x zoom plus true size)")
    a = ap.parse_args()
    ribbons = parse_cfg(a.cfg)
    if not ribbons:
        sys.exit("no XENO_RIBBON nodes in " + a.cfg)
    imgs = []
    for d in ribbons:
        out = os.path.join(a.gamedata, d["texture"] + ".png")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        img = draw_ribbon(d)
        img.save(out, optimize=True)
        imgs.append((d, img))
        print("wrote", out)
    if a.sheet:
        contact_sheet(imgs, a.sheet)
        print("wrote", a.sheet)


if __name__ == "__main__":
    main()
