"""Builds a Spinosaurus from the T-Rex model: same skeleton and animations, with a long narrow snout,
a sail along the back and its own skin. Original design based on the real animal.

Usage: python tools/make_spinosaurus.py   (from the project folder)
Writes HUNTDAT/SPINO.CAR.
"""
import math
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from carfile import CarFile, rgb555_to_rgb, rgb_to_rgb555

NECK_Z, TIP_Z = -190.0, -341.0      # rest pose: where the snout starts and ends (head is at -z)
STRETCH, SLIM_X, SLIM_Y = 1.55, 0.62, 0.74
SAIL_FROM, SAIL_TO, SAIL_H = -125.0, 150.0, 150.0
FACE = '<9i28s'                     # 3 vertices, 3 u, 3 v, the rest of the 64 bytes


def smooth(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def skin(c, i):
    """olive brown, darker bands across, the red of the mouth kept"""
    r, g, b = rgb555_to_rgb(c & 0x7FFF)
    if (r > 90 and r > g * 1.7 and r > b * 1.7) or not c & 0x7FFF:
        return c
    x, y = i % 256, i // 256
    lum = (0.30 * r + 0.59 * g + 0.11 * b)
    band = max(0.0, math.sin(x * 0.19 + 1.6 * math.sin(y * 0.07)) - 0.45)
    k = 1.0 - 0.55 * band
    return (c & 0x8000) | rgb_to_rgb555(min(255, int(lum * 1.02 * k)), min(255, int(lum * 0.98 * k)),
                                        min(255, int(lum * 0.66 * k)))


def sail_texel(x, y, height):
    """rust red membrane with the spines showing, y = 0 at the top edge"""
    h = y / (height - 1)
    spine = 0.62 if x % 8 < 2 else 1.0
    edge = 0.55 if y < 2 else 1.0
    k = spine * edge
    return rgb_to_rgb555(int((168 - 70 * h) * k), int((70 + 14 * h) * k), int((38 + 16 * h) * k))


def free_rect(faces, rows):
    """the largest block of the skin that no face uses (x, y, width, height)"""
    used = np.zeros((rows, 256), bool)
    for f in faces:
        us, vs = np.array(f[3:6], float), np.array(f[6:9], float)
        gx, gy = np.meshgrid(np.arange(256), np.arange(rows))
        den = (vs[1] - vs[2]) * (us[0] - us[2]) + (us[2] - us[1]) * (vs[0] - vs[2])
        if abs(den) < 1e-9:
            continue
        l1 = ((vs[1] - vs[2]) * (gx - us[2]) + (us[2] - us[1]) * (gy - vs[2])) / den
        l2 = ((vs[2] - vs[0]) * (gx - us[2]) + (us[0] - us[2]) * (gy - vs[2])) / den
        used |= (l1 >= -0.08) & (l2 >= -0.08) & (1 - l1 - l2 >= -0.08)
    for w, h in ((64, 24), (48, 20), (32, 16), (24, 12), (16, 10), (12, 8), (8, 6)):
        for y in range(rows - h):
            for x in range(256 - w):
                if not used[y:y + h, x:x + w].any():
                    return x, y, w, h
    raise SystemExit('no free block in the skin for the sail')


def basis(p, a, b, c):
    """orthonormal frame that follows the triangle a, b, c"""
    e1 = p[b] - p[a]
    e1 /= np.linalg.norm(e1) or 1
    n = np.cross(e1, p[c] - p[a])
    n /= np.linalg.norm(n) or 1
    return np.array([e1, n, np.cross(n, e1)])


def main():
    car = CarFile(os.path.join('HUNTDAT', 'TIREX.CAR'))
    car.name = b'Spinosaurus'
    n = car.vcount
    rest = np.array([v[:3] for v in car.verts])
    faces = [struct.unpack_from(FACE, car.faces, i * 64) for i in range(car.fcount)]
    rows = len(car.texture) // 256

    car.texture = [skin(c, i) for i, c in enumerate(car.texture)]

    head = [i for i in range(n) if rest[i, 2] < NECK_Z]
    neck = [i for i in range(n) if NECK_Z <= rest[i, 2] < NECK_Z + 30]
    tip = [i for i in range(n) if rest[i, 2] < TIP_Z + 25]
    weight = {i: smooth((NECK_Z - rest[i, 2]) / 60.0) for i in head}

    # the sail stands on the highest vertex of the middle line in each slice of the back
    base = []
    steps = 10
    for s in range(steps + 1):
        z = SAIL_FROM + (SAIL_TO - SAIL_FROM) * s / steps
        near = [i for i in range(n) if abs(rest[i, 2] - z) < 24 and abs(rest[i, 0]) < 22]
        if near:
            best = max(near, key=lambda i: rest[i, 1])
            if best not in base:
                base.append(best)
    base.sort(key=lambda i: rest[i, 2])
    anchors = []
    for k, i in enumerate(base):
        j = base[k + 1] if k + 1 < len(base) else base[k - 1]
        side = min((v for v in range(n) if rest[v, 0] > 12), key=lambda v: np.linalg.norm(rest[v] - rest[i]))
        h = SAIL_H * (0.28 + 0.72 * math.sin(math.pi * (k + 0.6) / (len(base) + 0.2)))
        tri = (i, j, side)
        anchors.append((i, tri, basis(rest, *tri) @ np.array([0.0, h, 0.0])))

    def reshape(p):
        """p: (n, 3) vertex positions of one pose; returns them with the new snout and the sail tips"""
        out = p.copy()
        o = p[neck].mean(0)
        d = p[tip].mean(0) - o
        d /= np.linalg.norm(d)
        side = np.array([1.0, 0.0, 0.0]) - d * d[0]
        side /= np.linalg.norm(side)
        up = np.cross(d, side)
        for i in head:
            q = p[i] - o
            a, s, u = q @ d, q @ side, q @ up
            w = weight[i]
            new = o + d * a * (1 + (STRETCH - 1) * w) + side * s * (1 + (SLIM_X - 1) * w) + up * u * (1 + (SLIM_Y - 1) * w)
            out[i] = new
        tips = [p[i] + basis(p, *tri).T @ local for i, tri, local in anchors]
        return np.vstack([out, tips])

    posed = reshape(rest.astype(float))
    for i in range(n):
        car.verts[i][:3] = [float(c) for c in posed[i]]
    for k, (i, _, _) in enumerate(anchors):
        owner, hide = car.verts[i][3], car.verts[i][4]
        car.verts.append([float(c) for c in posed[n + k]] + [owner, hide])
    car.vcount = len(car.verts)

    for an in car.anims:
        frames = an[2]
        data = np.array(an[3], float).reshape(frames, n, 3) / 8.0
        new = np.array([reshape(f) for f in data])
        an[3] = [int(v) for v in np.clip(np.rint(new * 8.0), -32768, 32767).ravel()]

    sx, sy, sw, sh = free_rect(faces, rows)
    for y in range(sh):
        for x in range(sw):
            car.texture[(sy + y) * 256 + sx + x] = sail_texel(x, y, sh)
    print('sail skin at', sx, sy, sw, sh)

    template = faces[0][9]
    extra = bytearray()
    count = 0
    for k in range(len(anchors) - 1):
        a, b = anchors[k][0], anchors[k + 1][0]
        ta, tb = n + k, n + k + 1
        u0 = sx + 1 + (sw - 3) * k // (len(anchors) - 1)
        u1 = sx + 1 + (sw - 3) * (k + 1) // (len(anchors) - 1)
        top, bottom = sy + 1, sy + sh - 2
        quad = [((a, u0, bottom), (b, u1, bottom), (tb, u1, top)), ((a, u0, bottom), (tb, u1, top), (ta, u0, top))]
        for tri in quad:
            for t in (tri, tri[::-1]):              # both sides
                extra += struct.pack(FACE, *[v[0] for v in t], *[v[1] for v in t], *[v[2] for v in t],
                                     bytes(len(template)))
                count += 1
    car.faces = car.faces + bytes(extra)
    car.fcount += count

    out = os.path.join('HUNTDAT', 'SPINO.CAR')
    car.save(out)
    print('wrote', out, 'vertices', car.vcount, 'faces', car.fcount)


if __name__ == '__main__':
    main()
