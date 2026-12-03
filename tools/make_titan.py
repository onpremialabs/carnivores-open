"""Builds the Iron Titan (Titan de Hierro), an original creature, from the T-Rex model: same skeleton and
animations, a huge head armoured with rust coloured bosses, a wide low body, two rows of bone rivets on
the back, a tail club and iron grey skin with rust patches.

Usage: python tools/make_titan.py   (from the project folder)
Writes HUNTDAT/TITAN.CAR.
"""
import math
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from carfile import CarFile, rgb555_to_rgb, rgb_to_rgb555
from make_spinosaurus import FACE, basis, free_rect, smooth

NECK_Z, HEAD_SCALE = -170.0, 2.05
BODY = np.array([1.32, 0.95, 1.0])          # x (width), y (height), z (length)


def skin(c, i):
    """iron grey with blotches of rust; the mouth stays red"""
    r, g, b = rgb555_to_rgb(c & 0x7FFF)
    if (r > 90 and r > g * 1.7 and r > b * 1.7) or not c & 0x7FFF:
        return c
    x, y = i % 256, i // 256
    lum = (0.30 * r + 0.59 * g + 0.11 * b)
    n = math.sin(x * 0.13 + math.sin(y * 0.19) * 2) + math.sin(y * 0.11 - x * 0.07) + 0.5 * math.sin(x * 0.41 + y * 0.37)
    rust = min(1.0, max(0.0, (n - 0.7) * 1.6))
    iron = np.array([lum * 0.78 + 14, lum * 0.82 + 16, lum * 0.88 + 20])
    brown = np.array([lum * 1.25 + 34, lum * 0.66 + 12, lum * 0.30 + 4])
    rgb = iron * (1 - rust) + brown * rust
    return (c & 0x8000) | rgb_to_rgb555(*[min(255, max(8, int(v))) for v in rgb])


def plate(x, y, height):
    """rusty armour, lighter toward the tip, pitted"""
    h = 1.0 - y / max(1, height - 1)
    k = 0.62 + 0.5 * h
    if (x * 7 + y * 13) % 11 == 0:
        k *= 0.65
    return rgb_to_rgb555(min(255, int(150 * k)), int(82 * k), int(44 * k))


def main():
    car = CarFile(os.path.join('HUNTDAT', 'TIREX.CAR'))
    car.name = b'Titan'
    n = car.vcount
    rest = np.array([v[:3] for v in car.verts], float)
    faces = [struct.unpack_from(FACE, car.faces, i * 64) for i in range(car.fcount)]
    car.texture = [skin(c, i) for i, c in enumerate(car.texture)]

    neck = [i for i in range(n) if NECK_Z - 12 <= rest[i, 2] < NECK_Z + 28]
    weight = np.array([smooth((NECK_Z - z) / 55.0) for z in rest[:, 2]])

    def grow_head(p):
        o = p[neck].mean(0)
        return o + (p - o) * (1 + (HEAD_SCALE - 1) * weight)[:, None]

    shaped = grow_head(rest) * BODY

    # armour: every addition hangs from a triangle of the skin, so it follows all the animations
    def normal(p, f):
        v = np.cross(p[f[1]] - p[f[0]], p[f[2]] - p[f[0]])
        return v / (np.linalg.norm(v) or 1)

    middle_y = {}

    def outward(f):
        """+1 or -1: the sense of the face normal that leaves the body (these faces are on its upper side)"""
        return 1.0 if normal(shaped, f)[1] >= 0 else -1.0

    def pick(z0, z1, count, gap, side_min):
        """upper faces between z0 and z1 (rest pose), the biggest first, kept apart"""
        found = []
        for f in faces:
            idx = list(f[:3])
            c = rest[idx].mean(0)
            if not (z0 <= c[2] <= z1) or abs(c[0]) < side_min or abs(normal(rest, f)[1]) < 0.55:
                continue
            same = rest[(np.abs(rest[:, 2] - c[2]) < 30)]
            if c[1] < same[:, 1].min() + 0.72 * (same[:, 1].max() - same[:, 1].min()):
                continue
            area = np.linalg.norm(np.cross(rest[idx[1]] - rest[idx[0]], rest[idx[2]] - rest[idx[0]]))
            found.append((area, c, idx))
        found.sort(key=lambda t: -t[0])
        chosen = []
        for _, c, idx in found:
            if len(chosen) < count and all(np.linalg.norm(c - other) > gap for other, _ in chosen):
                chosen.append((c, idx))
        return [idx for _, idx in chosen]

    additions = []      # (anchor triangle, [local offsets of new vertices], [triangles])

    def boss(idx, height, spread):
        """a pyramid on a face: broad for the skull shield, narrow and tall for a rivet"""
        a, b, c = shaped[idx]
        mid = (a + b + c) / 3
        base = [mid + (v - mid) * spread for v in (a, b, c)]
        apex = mid + normal(shaped, idx) * outward(idx) * height
        frame = basis(shaped, *idx)
        local = [frame @ (v - shaped[idx[0]]) for v in base + [apex]]
        additions.append((idx, local, [(0, 1, 3), (1, 2, 3), (2, 0, 3)]))

    skull = pick(-345, -195, 12, 22, 0)
    for idx in skull:
        boss(idx, 38.0, 1.3)
    back = pick(-140, 190, 14, 34, 6)
    for idx in back:
        boss(idx, 30.0, 0.75)

    # tail club: a spiked ball around the end of the tail
    order = np.argsort(rest[:, 2])[::-1]
    tip = int(order[0])
    near = sorted((i for i in range(n) if i != tip), key=lambda i: np.linalg.norm(rest[i] - rest[tip]))
    tri = [tip, near[0], near[1]]
    for j in near[1:]:
        tri = [tip, near[0], j]
        if np.linalg.norm(np.cross(shaped[tri[1]] - shaped[tip], shaped[j] - shaped[tip])) > 20:
            break
    centre = shaped[tip]
    ball = [centre + np.array(d, float) for d in ((48, 0, 0), (-48, 0, 0), (0, 44, 0), (0, -44, 0), (0, 0, 52), (0, 0, -52))]
    frame = basis(shaped, *tri)
    additions.append((tri, [frame @ (v - shaped[tri[0]]) for v in ball],
                      [(a, b, c) for a in (0, 1) for b in (2, 3) for c in (4, 5)]))

    def reshape(p):
        """p: (n, 3) vertices of one pose; returns them reshaped, followed by the armour vertices"""
        q = grow_head(p) * BODY
        out = [q]
        for idx, local, _ in additions:
            f = basis(q, *idx)
            out.append(np.array([q[idx[0]] + f.T @ v for v in local]))
        return np.vstack(out)

    posed = reshape(rest)
    for i in range(n):
        car.verts[i][:3] = [float(c) for c in posed[i]]
    k = n
    for idx, local, _ in additions:
        for _v in local:
            car.verts.append([float(c) for c in posed[k]] + car.verts[idx[0]][3:5])
            k += 1
    car.vcount = len(car.verts)

    for an in car.anims:
        data = np.array(an[3], float).reshape(an[2], n, 3) / 8.0
        new = np.array([reshape(f) for f in data])
        an[3] = [int(v) for v in np.clip(np.rint(new * 8.0), -32768, 32767).ravel()]

    sx, sy, sw, sh = free_rect(faces, len(car.texture) // 256)
    for y in range(sh):
        for x in range(sw):
            car.texture[(sy + y) * 256 + sx + x] = plate(x, y, sh)

    extra = bytearray()
    added = 0
    start = n
    uv = [(sx + 1, sy + sh - 2), (sx + sw - 2, sy + sh - 2), (sx + sw // 2, sy + 1)]
    for _, local, tris in additions:
        for t in tris:
            corners = [(start + v, uv[i][0], uv[i][1]) for i, v in enumerate(t)]
            for side in (corners, corners[::-1]):       # both sides
                extra += struct.pack(FACE, *[c[0] for c in side], *[c[1] for c in side], *[c[2] for c in side], bytes(28))
                added += 1
        start += len(local)
    car.faces = car.faces + bytes(extra)
    car.fcount += added
    if car.vcount > 1024 or car.fcount > 1024:
        raise SystemExit('model too big for the engine: %d vertices, %d faces' % (car.vcount, car.fcount))

    out = os.path.join('HUNTDAT', 'TITAN.CAR')
    car.save(out)
    print('wrote', out, 'vertices', car.vcount, 'faces', car.fcount, 'skull', len(skull), 'rivets', len(back))


if __name__ == '__main__':
    main()
