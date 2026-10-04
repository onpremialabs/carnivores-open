"""Small software renderer (PIL) for model previews: flat shaded, painter's algorithm."""
import math

import numpy as np
from PIL import Image, ImageDraw


def render(vertices, faces, face_colors, size=(480, 360), yaw=0.6, pitch=0.35,
           background=(32, 36, 44), light=(0.4, 0.8, 0.45)):
    """Image of the mesh seen from (yaw, pitch) radians, fitted to the image."""
    w, h = size
    img = Image.new('RGB', size, background)
    v = np.asarray(vertices, dtype=np.float64)
    f = np.asarray(faces, dtype=np.int64)
    if len(f) == 0:
        return img
    v = v - (v.min(0) + v.max(0)) / 2

    cy, sy, cp, sp = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch)
    ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    rx = np.array([[1, 0, 0], [0, cp, -sp], [0, sp, cp]])
    p = v @ (rx @ ry).T

    extent = max(np.ptp(p[:, 0]), np.ptp(p[:, 1]) * w / h, 1e-9)
    scale = 0.9 * w / extent
    sx = w / 2 + p[:, 0] * scale
    sy_ = h / 2 - p[:, 1] * scale

    tri = p[f]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    l = np.asarray(light) / np.linalg.norm(light)
    shade = 0.35 + 0.65 * np.abs(n @ l)  # two-sided: models may use either winding
    cols = np.clip(np.asarray(face_colors) * shade[:, None] * 255, 0, 255).astype(np.uint8)

    order = np.argsort(tri[:, :, 2].mean(1))  # far (low z) first
    draw = ImageDraw.Draw(img)
    for i in order:
        a, b, c = f[i]
        draw.polygon([(sx[a], sy_[a]), (sx[b], sy_[b]), (sx[c], sy_[c])], fill=tuple(cols[i]))
    return img


def preview_mesh(mesh, max_faces=6000):
    """Simplified copy of a high-poly Mesh for fast previews: (vertices, faces, face colours)."""
    from .convert import weld, decimate, color_lookup
    src = weld(mesh)
    if len(src.faces) <= max_faces:
        return src.vertices, src.faces, src.colors[src.faces].mean(1)
    v, f = decimate(src.vertices, src.faces, max_faces, max_verts=10 ** 9)
    return v, f, color_lookup(src)(v[f].mean(1))
