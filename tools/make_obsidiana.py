"""Builds the Obsidiana, an original hybrid predator, from the T-Rex model: same skeleton and animations,
a heavier body, blue black skin with amber flank stripes and a crest of bone plates along the back.

Usage: python tools/make_obsidiana.py   (from the project folder)
Writes HUNTDAT/OBSIDIAN.CAR.
"""
import math
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from carfile import CarFile, rgb555_to_rgb, rgb_to_rgb555
from make_spinosaurus import FACE, basis, free_rect

SCALE = np.array([1.14, 1.02, 1.0])             # x (width), y (height), z (length)
CREST_FROM, CREST_TO, PLATES = -185.0, 250.0, 11
PLATE_H, PLATE_SWEEP = 62.0, 20.0               # height of the tallest plate, how far its tip leans back


def body_map(faces, rest, rows):
    """rest pose position of the body under every texel of the skin (NaN where no face uses it)"""
    pos = np.full((rows, 256, 3), np.nan)
    gx, gy = np.meshgrid(np.arange(256), np.arange(rows))
    for f in faces:
        us, vs = np.array(f[3:6], float), np.array(f[6:9], float)
        den = (vs[1] - vs[2]) * (us[0] - us[2]) + (us[2] - us[1]) * (vs[0] - vs[2])
        if abs(den) < 1e-9:
            continue
        l1 = ((vs[1] - vs[2]) * (gx - us[2]) + (us[2] - us[1]) * (gy - vs[2])) / den
        l2 = ((vs[2] - vs[0]) * (gx - us[2]) + (us[0] - us[2]) * (gy - vs[2])) / den
        l3 = 1 - l1 - l2
        m = (l1 >= -0.05) & (l2 >= -0.05) & (l3 >= -0.05)
        pos[m] = np.outer(l1[m], rest[f[0]]) + np.outer(l2[m], rest[f[1]]) + np.outer(l3[m], rest[f[2]])
    return pos


def skin(c, at):
    """blue black stone with jagged amber stripes down the flanks and tail; the mouth stays red"""
    r, g, b = rgb555_to_rgb(c & 0x7FFF)
    if (r > 90 and r > g * 1.7 and r > b * 1.7) or not c & 0x7FFF:
        return c
    lum = (0.30 * r + 0.59 * g + 0.11 * b)
    stripe = False
    if not np.isnan(at[2]):
        y, z = at[1], at[2]
        zigzag = z + 14.0 * math.asin(math.sin(y / 17.0))
        stripe = -110 < z < 330 and y > 150 and (zigzag % 62.0) < 13.0
    if stripe:
        k = min(1.0, 0.45 + lum / 150.0)
        rgb = (232 * k, 132 * k, 24 * k)
    else:
        rgb = (8 + lum * 0.30, 10 + lum * 0.33, 18 + lum * 0.45)
    return (c & 0x8000) | rgb_to_rgb555(*[min(255, max(8, int(v))) for v in rgb])


def bone(x, y, height):
    """ivory plate, darker toward the root, with growth lines"""
    h = y / max(1, height - 1)
    k = (1.0 - 0.45 * h) * (0.86 if (x + y // 2) % 6 == 0 else 1.0)
    return rgb_to_rgb555(int(226 * k), int(214 * k), int(180 * k))


def main():
    car = CarFile(os.path.join('HUNTDAT', 'TIREX.CAR'))
    car.name = b'Obsidiana'
    n = car.vcount
    rest = np.array([v[:3] for v in car.verts], float)
    faces = [struct.unpack_from(FACE, car.faces, i * 64) for i in range(car.fcount)]
    where = body_map(faces, rest, len(car.texture) // 256).reshape(-1, 3)
    car.texture = [skin(c, where[i]) for i, c in enumerate(car.texture)]

    # each plate stands on a vertex of the middle line of the back
    base = []
    for s in range(PLATES + 1):
        z = CREST_FROM + (CREST_TO - CREST_FROM) * s / PLATES
        near = [i for i in range(n) if abs(rest[i, 2] - z) < 22 and abs(rest[i, 0]) < 22]
        if near:
            best = max(near, key=lambda i: rest[i, 1])
            if best not in base:
                base.append(best)
    base.sort(key=lambda i: rest[i, 2])
    plates = []
    for k in range(len(base) - 1):
        i, j = base[k], base[k + 1]
        side = min((v for v in range(n) if rest[v, 0] > 12), key=lambda v: np.linalg.norm(rest[v] - rest[i]))
        h = PLATE_H * (0.35 + 0.65 * math.sin(math.pi * (k + 0.7) / len(base))) * (1.0 if k % 2 == 0 else 0.68)
        tri = (i, j, side)
        tip = (rest[i] + rest[j]) / 2 + np.array([0.0, h, PLATE_SWEEP])
        plates.append((i, j, tri, basis(rest, *tri) @ (tip - rest[i])))

    def reshape(p):
        """p: (n, 3) vertices of one pose; returns them heavier, followed by the plate tips"""
        tips = [p[i] + basis(p, *tri).T @ local for i, _, tri, local in plates]
        return np.vstack([p, tips]) * SCALE

    posed = reshape(rest)
    for i in range(n):
        car.verts[i][:3] = [float(c) for c in posed[i]]
    for k, (i, _, _, _) in enumerate(plates):
        car.verts.append([float(c) for c in posed[n + k]] + car.verts[i][3:5])
    car.vcount = len(car.verts)

    for an in car.anims:
        data = np.array(an[3], float).reshape(an[2], n, 3) / 8.0
        new = np.array([reshape(f) for f in data])
        an[3] = [int(v) for v in np.clip(np.rint(new * 8.0), -32768, 32767).ravel()]

    sx, sy, sw, sh = free_rect(faces, len(car.texture) // 256)
    for y in range(sh):
        for x in range(sw):
            car.texture[(sy + y) * 256 + sx + x] = bone(x, y, sh)

    extra = bytearray()
    for k, (i, j, _, _) in enumerate(plates):
        tri = ((i, sx + 1, sy + sh - 2), (j, sx + sw - 2, sy + sh - 2), (n + k, sx + sw // 2, sy + 1))
        for t in (tri, tri[::-1]):              # both sides
            extra += struct.pack(FACE, *[v[0] for v in t], *[v[1] for v in t], *[v[2] for v in t], bytes(28))
    car.faces = car.faces + bytes(extra)
    car.fcount += len(plates) * 2

    out = os.path.join('HUNTDAT', 'OBSIDIAN.CAR')
    car.save(out)
    print('wrote', out, 'vertices', car.vcount, 'faces', car.fcount, 'plates', len(plates))


if __name__ == '__main__':
    main()
