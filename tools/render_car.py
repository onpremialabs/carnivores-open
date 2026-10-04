"""Renderiza un modelo .CAR de lado (primer fotograma) sobre un fondo azul verdoso: sirve para las
imagenes de criatura del menu cuando no existe una (357x208, como las de Ice Age).

Uso: python tools/render_car.py HUNTDAT/X.CAR salida.tga [--tint R,G,B]
"""
import math
import struct
import sys

import numpy as np
from PIL import Image

from carfile import CarFile

W, H = 357, 208
SS = 3


def background(w, h):
    bg = Image.new('RGB', (w, h))
    bpx = bg.load()
    for y in range(h):
        for x in range(w):
            g = y / h
            bpx[x, y] = (int(52 + 30 * (1 - g)), int(88 + 40 * (1 - g)), int(100 + 28 * (1 - g)))
    return bg


def render(path, tint=None, anim=0, frame=0):
    car = CarFile(path)
    n = car.vcount
    anim = car.anims[anim]
    data = np.array(anim[3][frame * n * 3:(frame + 1) * n * 3], dtype=np.float64).reshape(n, 3) / 8.0
    owner = np.zeros(n)
    tex = np.array(car.texture, dtype=np.uint16)
    th = len(tex) // 256
    tex = tex.reshape(th, 256)
    px = np.zeros((th, 256, 3), np.float64)
    px[..., 0] = ((tex >> 10) & 31) * 8.2
    px[..., 1] = ((tex >> 5) & 31) * 8.2
    px[..., 2] = (tex & 31) * 8.2
    if tint is not None:
        px = np.clip(px * np.array(tint) / 128.0, 0, 255)
    faces = []
    for i in range(car.fcount):
        f = struct.unpack_from('<3i6i2H3i12s', car.faces, i * 64)
        faces.append(f)
    # vista lateral: cabeza (z negativa) a la izquierda
    sx, sy, sz = data[:, 2], -data[:, 1], data[:, 0]
    x0, x1, y0, y1 = sx.min(), sx.max(), sy.min(), sy.max()
    scale = min((W * SS * 0.86) / (x1 - x0), (H * SS * 0.86) / (y1 - y0))
    ox = (W * SS - (x1 - x0) * scale) / 2 - x0 * scale
    oy = (H * SS - (y1 - y0) * scale) / 2 - y0 * scale
    X, Y = sx * scale + ox, sy * scale + oy
    img = np.zeros((H * SS, W * SS, 4), np.float64)
    zb = np.full((H * SS, W * SS), 1e9)
    for f in faces:
        a, b, c = f[0], f[1], f[2]
        uv = [(f[3], f[6]), (f[4], f[7]), (f[5], f[8])]
        pts = [(X[a], Y[a], sz[a]), (X[b], Y[b], sz[b]), (X[c], Y[c], sz[c])]
        minx = int(max(0, math.floor(min(p[0] for p in pts))))
        maxx = int(min(W * SS - 1, math.ceil(max(p[0] for p in pts))))
        miny = int(max(0, math.floor(min(p[1] for p in pts))))
        maxy = int(min(H * SS - 1, math.ceil(max(p[1] for p in pts))))
        if maxx < minx or maxy < miny:
            continue
        (xa, ya, za), (xb, yb, zb_), (xc, yc, zc) = pts
        den = (yb - yc) * (xa - xc) + (xc - xb) * (ya - yc)
        if abs(den) < 1e-9:
            continue
        gx, gy = np.meshgrid(np.arange(minx, maxx + 1) + 0.5, np.arange(miny, maxy + 1) + 0.5)
        l1 = ((yb - yc) * (gx - xc) + (xc - xb) * (gy - yc)) / den
        l2 = ((yc - ya) * (gx - xc) + (xa - xc) * (gy - yc)) / den
        l3 = 1 - l1 - l2
        m = (l1 >= -1e-6) & (l2 >= -1e-6) & (l3 >= -1e-6)
        if not m.any():
            continue
        z = l1 * za + l2 * zb_ + l3 * zc
        u = l1 * uv[0][0] + l2 * uv[1][0] + l3 * uv[2][0]
        v = l1 * uv[0][1] + l2 * uv[1][1] + l3 * uv[2][1]
        ui = np.clip(u.astype(int), 0, 255)
        vi = np.clip(v.astype(int), 0, th - 1)
        col = px[vi, ui]
        t = tex[vi, ui]
        sub = zb[miny:maxy + 1, minx:maxx + 1]
        ok = m & (z < sub) & (t != 0)
        sub[ok] = z[ok]
        img[miny:maxy + 1, minx:maxx + 1][ok, :3] = col[ok]
        img[miny:maxy + 1, minx:maxx + 1][ok, 3] = 255
    rgba = Image.fromarray(img.astype(np.uint8), 'RGBA').resize((W, H), Image.LANCZOS)
    bg = background(W, H).convert('RGBA')
    bg.alpha_composite(rgba)
    return bg.convert('RGB')


if __name__ == '__main__':
    tint = None
    if '--tint' in sys.argv:
        tint = [float(x) for x in sys.argv[sys.argv.index('--tint') + 1].split(',')]
    render(sys.argv[1], tint).save(sys.argv[2])
