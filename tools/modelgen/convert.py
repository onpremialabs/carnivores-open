"""Turns a high-poly textured mesh (e.g. from TRELLIS 2) into a Carnivores .CAR.

The engine needs low-poly models (at most 1024 vertices and faces), a 256 px
wide RGB555 texture and per-vertex animations. TRELLIS 2 makes static meshes,
so the animations are taken from an existing model (the template):

 * Dinosaurs: the new mesh is fitted into the template's rest pose and every
   new vertex follows its nearest template vertices (inverse distance weights),
   frame by frame. The template must have a similar body plan (biped/quadruped)
   and its AI is reused through "like" in _res.txt, which matches the animation
   order. Hit zones (sfMortal faces) are copied from the nearest template face.
 * Weapons: the template's hands (vertex groups 1..23 in every Carnivores 2
   weapon) are kept with their animations, and the template's gun is replaced by
   the new mesh, which follows the gun's rigid motion (best-fit rotation per frame).

Coordinates follow the .CAR file: y up, models lie along z, animation values
are 16 times the vertex units.
"""
import math
import struct

import numpy as np
import fast_simplification
from scipy.spatial import cKDTree

from .glb import Mesh

TEX_W = 256
MAX_FACES = 1000      # engine limit is 1024 (TModel::gFace)
MAX_VERTS = 1000      # engine limit is 1024 (TModel::gVertex)
ANI_SCALE = 16.0      # animation frames store 16 * vertex units
SF_MORTAL = 0x0010
HAND_OWNERS = 23      # weapon vertex groups 1..23 are the hunter's hands


# ---------------------------------------------------------------- mesh helpers

def weld(mesh, rel_tol=1e-5):
    """Merges vertices at the same position (glTF splits them at UV seams)."""
    v = mesh.vertices
    tol = max(np.ptp(v, axis=0).max() * rel_tol, 1e-12)
    keys = np.round(v / tol).astype(np.int64)
    _, first, inverse = np.unique(keys, axis=0, return_index=True, return_inverse=True)
    inverse = inverse.reshape(-1)
    nv = len(first)
    colors = np.zeros((nv, 3))
    np.add.at(colors, inverse, mesh.colors)
    colors /= np.bincount(inverse, minlength=nv)[:, None]
    faces = inverse[mesh.faces]
    good = (faces[:, 0] != faces[:, 1]) & (faces[:, 1] != faces[:, 2]) & (faces[:, 0] != faces[:, 2])
    return Mesh(v[first], faces[good], colors)


def compact(vertices, faces):
    """Drops unused vertices and degenerate faces."""
    faces = faces[(faces[:, 0] != faces[:, 1]) & (faces[:, 1] != faces[:, 2]) & (faces[:, 0] != faces[:, 2])]
    used = np.unique(faces)
    remap = -np.ones(len(vertices), dtype=np.int64)
    remap[used] = np.arange(len(used))
    return vertices[used], remap[faces]


def clean_mesh(mesh, iterations=4, min_share=0.02):
    """Drops floating specks and smooths the surface noise before decimation.

    TRELLIS meshes carry fine scale-like noise and small detached pieces; the quadric decimator wastes its
    few faces on them. Components under `min_share` of the faces are removed and a volume-preserving
    (Taubin) smoothing evens the surface, so the thin parts (legs, claws, tail) keep their shape.
    """
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    v, f = mesh.vertices, mesh.faces
    n = len(v)
    e = np.r_[f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]
    adj = coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(n, n)).tocsr()
    adj = ((adj + adj.T) > 0).astype(np.float64)
    _, label = connected_components(adj, directed=False)
    count = np.bincount(label[f[:, 0]], minlength=label.max() + 1)
    keep_face = count[label[f[:, 0]]] >= min_share * len(f)
    f = f[keep_face]
    used = np.unique(f)
    remap = -np.ones(n, dtype=np.int64)
    remap[used] = np.arange(len(used))
    v, colors, f = v[used], mesh.colors[used], remap[f]
    n = len(v)

    e = np.r_[f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]
    adj = coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(n, n)).tocsr()
    adj = ((adj + adj.T) > 0).astype(np.float64)
    deg = np.maximum(np.asarray(adj.sum(1)).ravel(), 1.0)[:, None]
    for lam in ([0.5, -0.53] * iterations):
        v = v + lam * (adj @ v / deg - v)
    return Mesh(v, f, colors)


def decimate(vertices, faces, max_faces, max_verts=MAX_VERTS):
    """Quadric decimation down to the engine limits."""
    v, f = np.asarray(vertices, np.float64), np.asarray(faces, np.int64)
    target = max_faces
    for _ in range(8):
        if len(f) > target:
            v, f = fast_simplification.simplify(v, f, target_count=target, agg=6)
            v, f = compact(np.asarray(v, np.float64), np.asarray(f, np.int64))
        if len(f) <= max_faces and len(v) <= max_verts:
            return v, f
        target = int(min(len(f), target) * 0.9)
    raise ValueError('No se pudo reducir el modelo a %d caras / %d vertices' % (max_faces, max_verts))


def color_lookup(mesh):
    """Function giving the source mesh colour at arbitrary points (nearest vertices)."""
    tree = cKDTree(mesh.vertices)

    def lookup(points):
        d, i = tree.query(points, k=4)
        w = 1.0 / np.maximum(d, 1e-9) ** 2
        return (mesh.colors[i] * w[..., None]).sum(1) / w.sum(1)[:, None]
    return lookup


def reference_colors(path):
    """Colours of the animal in the source picture (RGB 0..1): uses its alpha channel, or drops a plain
    light/dark background found around the border."""
    from PIL import Image
    im = np.asarray(Image.open(path).convert('RGBA'), dtype=np.float64) / 255.0
    rgb, alpha = im[..., :3], im[..., 3]
    if alpha.min() < 0.5:
        keep = alpha > 0.5
    else:
        border = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
        bg = np.median(border, axis=0)
        keep = np.abs(rgb - bg).max(-1) > 0.08
    return rgb[keep] if keep.sum() > 500 else rgb.reshape(-1, 3)


def luminance(c):
    return c[..., 0] * 0.299 + c[..., 1] * 0.587 + c[..., 2] * 0.114


def tone_map(colors, reference):
    """Function that gives `colors` the brightness distribution of `reference` (keeps each colour's hue).

    TRELLIS often returns textures much darker than the picture they came from, which looks even
    darker under the engine's lighting; matching the luminance histogram brings the colours back.
    """
    q = np.linspace(0, 100, 257)
    src = np.percentile(luminance(colors), q)
    ref = np.percentile(luminance(reference), q)
    src = np.maximum.accumulate(src + np.arange(len(src)) * 1e-9)

    def fn(c):
        y = np.maximum(luminance(c), 1e-3)
        y2 = np.interp(y, src, ref)
        gain = np.clip(y2 / y, 0.0, 8.0)[..., None]
        out = c * gain
        # colours pushed over 1 by the gain keep their hue by desaturating towards white
        over = np.maximum(out.max(-1, keepdims=True), 1.0)
        return np.clip(out / over, 0.0, 1.0)
    return fn


def face_normals(v, f):
    return np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])


def outward_ratio(v, f):
    """Share of faces whose normal points away from the model centre."""
    n = face_normals(v, f)
    c = v[f].mean(1) - v.mean(0)
    return float(((n * c).sum(1) > 0).mean())


# ---------------------------------------------------------------- texture

def bake_texture(vertices, faces, color_fn, height=256, y0=0, rows_total=256):
    """Packs every face into a texture atlas and paints it from color_fn.

    Faces are paired into square cells (each one a right triangle). Returns the
    RGB texture (rows_total, 256, 3) region filled from row y0 on, and the
    per-face integer texture coordinates (F, 3, 2) as the .CAR stores them.
    """
    nf = len(faces)
    cells = (nf + 1) // 2
    cols = max(1, int(math.ceil(math.sqrt(cells * TEX_W / height))))
    rows = int(math.ceil(cells / cols))
    s = min(TEX_W // cols, height // rows)
    if s < 3:
        raise ValueError('Demasiadas caras para la textura')

    uv = np.zeros((nf, 3, 2), dtype=np.int64)
    k = np.arange(nf)
    cell = k // 2
    cx = (cell % cols) * s
    cy = y0 + (cell // cols) * s
    upper = (k % 2) == 0
    # Corner pixels of the two halves of a cell
    uv[upper, 0] = np.c_[cx, cy][upper]
    uv[upper, 1] = np.c_[cx + s - 2, cy][upper]
    uv[upper, 2] = np.c_[cx, cy + s - 2][upper]
    low = ~upper
    uv[low, 0] = np.c_[cx + s - 1, cy + s - 1][low]
    uv[low, 1] = np.c_[cx + 1, cy + s - 1][low]
    uv[low, 2] = np.c_[cx + s - 1, cy + 1][low]

    # Every texel of a used cell belongs to the half its position falls in
    tex = np.zeros((rows_total, TEX_W, 3))
    ys, xs = np.mgrid[y0:y0 + rows * s, 0:cols * s]
    xs, ys = xs.reshape(-1), ys.reshape(-1)
    lx, ly = xs % s, (ys - y0) % s
    cell_t = ((ys - y0) // s) * cols + xs // s
    face_t = cell_t * 2 + ((lx + ly) > s - 1)
    ok = face_t < nf
    xs, ys, face_t = xs[ok], ys[ok], face_t[ok]

    a, b, c = (uv[face_t, i].astype(np.float64) for i in range(3))
    p = np.c_[xs, ys].astype(np.float64)
    v0, v1, v2 = b - a, c - a, p - a
    den = v0[:, 0] * v1[:, 1] - v1[:, 0] * v0[:, 1]
    wb = (v2[:, 0] * v1[:, 1] - v1[:, 0] * v2[:, 1]) / den
    wc = (v0[:, 0] * v2[:, 1] - v2[:, 0] * v0[:, 1]) / den
    bary = np.clip(np.c_[1 - wb - wc, wb, wc], 0, 1)
    bary /= bary.sum(1, keepdims=True)
    pts = (vertices[faces[face_t]] * bary[:, :, None]).sum(1)
    tex[ys, xs] = color_fn(pts)
    return tex, uv


def bake_texture_atlas(vertices, faces, color_fn, size=256, padding=2, log=print):
    """Texture atlas from a real UV unwrap (xatlas): neighbouring faces share charts, so far more of the
    256 x 256 texture holds colour than with one cell per face (about half of each cell was wasted).

    The .CAR stores integer texel coordinates per face, so the unwrap is rounded to texels first and the
    texture is painted from those rounded coordinates. Returns (texture, uv) like bake_texture.
    """
    import xatlas
    v32, f32 = np.asarray(vertices, np.float32), np.asarray(faces, np.uint32)

    def unwrap(texels_per_unit):
        atlas = xatlas.Atlas()
        atlas.add_mesh(v32, f32)
        co = xatlas.ChartOptions()
        co.max_iterations = 2
        po = xatlas.PackOptions()
        po.texels_per_unit = texels_per_unit
        po.padding = padding
        po.bilinear = False
        po.rotate_charts_to_axis = True
        atlas.generate(co, po, verbose=False)
        return atlas

    # texel density that makes the atlas exactly fill 256 x 256: xatlas grows the atlas to fit instead
    lo, hi = 1e-3, 1e4
    best = None
    for _ in range(14):
        mid = math.sqrt(lo * hi)
        at = unwrap(mid)
        if max(at.width, at.height) <= size:
            lo, best = mid, at
        else:
            hi = mid
    atlas = best or unwrap(lo)
    vmapping, indices, uvs = atlas[0]
    w, h = atlas.width, atlas.height
    if w == 0 or h == 0:
        raise ValueError('xatlas no pudo desenvolver el modelo')
    uv = np.round(np.asarray(uvs, np.float64)[np.asarray(indices, np.int64)].reshape(-1, 3, 2) * np.array([w, h])).astype(np.int64)
    uv[..., 0] = np.clip(uv[..., 0], 0, TEX_W - 1)
    uv[..., 1] = np.clip(uv[..., 1], 0, size - 1)
    tex = np.zeros((size, TEX_W, 3))
    filled = np.zeros((size, TEX_W), dtype=bool)
    px_x, px_y, px_f, px_b = [], [], [], []
    for fi in range(len(faces)):
        p = uv[fi].astype(np.float64)
        x0, x1 = int(p[:, 0].min()), int(p[:, 0].max())
        y0, y1 = int(p[:, 1].min()), int(p[:, 1].max())
        den = (p[1, 1] - p[2, 1]) * (p[0, 0] - p[2, 0]) + (p[2, 0] - p[1, 0]) * (p[0, 1] - p[2, 1])
        if abs(den) < 1e-9:
            continue
        gx, gy = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1))
        sx, sy = gx + 0.5, gy + 0.5
        l1 = ((p[1, 1] - p[2, 1]) * (sx - p[2, 0]) + (p[2, 0] - p[1, 0]) * (sy - p[2, 1])) / den
        l2 = ((p[2, 1] - p[0, 1]) * (sx - p[2, 0]) + (p[0, 0] - p[2, 0]) * (sy - p[2, 1])) / den
        l3 = 1 - l1 - l2
        m = (l1 >= -0.02) & (l2 >= -0.02) & (l3 >= -0.02)
        if not m.any():
            # sliver thinner than a texel: paint the texel under its centre
            cx, cy = int(p[:, 0].mean()), int(p[:, 1].mean())
            px_x.append(np.array([cx])); px_y.append(np.array([cy])); px_f.append(np.array([fi]))
            px_b.append(np.array([[1 / 3, 1 / 3, 1 / 3]]))
            continue
        b = np.stack([l1[m], l2[m], l3[m]], 1)
        b = np.clip(b, 0, 1)
        b /= b.sum(1, keepdims=True)
        px_x.append(gx[m]); px_y.append(gy[m]); px_f.append(np.full(m.sum(), fi)); px_b.append(b)
    xs, ys = np.concatenate(px_x), np.concatenate(px_y)
    fs, bs = np.concatenate(px_f), np.concatenate(px_b)
    pts = (vertices[faces[fs]] * bs[:, :, None]).sum(1)
    tex[ys, xs] = color_fn(pts)
    filled[ys, xs] = True
    used = filled.mean()
    # bleed the colours outwards so linear filtering and rounding never pick up empty texels
    for _ in range(padding + 1):
        grown = filled.copy()
        acc = np.zeros_like(tex)
        cnt = np.zeros(filled.shape)
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            sh = np.roll(np.roll(tex, dy, 0), dx, 1)
            sf = np.roll(np.roll(filled, dy, 0), dx, 1)
            acc += sh * sf[..., None]
            cnt += sf
        new = (~filled) & (cnt > 0)
        tex[new] = acc[new] / cnt[new][:, None]
        filled = filled | new
    log('Textura: %d x %d, %d%% con color (atlas xatlas)' % (w, h, round(used * 100)))
    return tex, uv


def to_rgb555(rgb):
    """float RGB 0..1 -> uint16 RGB555; never 0, which the engine treats as transparent."""
    q = np.clip(np.round(np.asarray(rgb) * 31), 0, 31).astype(np.uint16)
    c = (q[..., 0] << 10) | (q[..., 1] << 5) | q[..., 2]
    c[c == 0] = 1
    return c


def from_rgb555(c):
    c = np.asarray(c, dtype=np.uint16)
    return np.stack([(c >> 10) & 31, (c >> 5) & 31, c & 31], -1).astype(np.float64) / 31.0


# ---------------------------------------------------------------- alignment

def _rotation_y(k):
    a = k * math.pi / 2
    return np.array([[math.cos(a), 0, math.sin(a)], [0, 1, 0], [-math.sin(a), 0, math.cos(a)]])


def _cube_rotations():
    mats = []
    for perm in ((0, 1, 2), (0, 2, 1), (1, 0, 2), (1, 2, 0), (2, 0, 1), (2, 1, 0)):
        for sx in (1, -1):
            for sy in (1, -1):
                for sz in (1, -1):
                    m = np.zeros((3, 3))
                    m[0, perm[0]], m[1, perm[1]], m[2, perm[2]] = sx, sy, sz
                    if np.linalg.det(m) > 0:
                        mats.append(m)
    return mats


def _fit_box(p, tmin, tmax):
    pmin, pmax = p.min(0), p.max(0)
    return tmin + (p - pmin) / np.maximum(pmax - pmin, 1e-9) * (tmax - tmin)


def best_rotation(points, template, candidates, sample=4000):
    """The candidate rotation that makes points look most like template (box-normalised chamfer)."""
    rng = np.random.default_rng(0)
    pts = points if len(points) <= sample else points[rng.choice(len(points), sample, replace=False)]
    tmin, tmax = template.min(0), template.max(0)
    ttree = cKDTree(template)
    best, best_d = None, None
    for r in candidates:
        q = _fit_box(pts @ r.T, tmin, tmax)
        d = ttree.query(q)[0].mean() + cKDTree(q).query(template)[0].mean()
        if best_d is None or d < best_d:
            best, best_d = r, d
    return best


def _end_features(p, part=0.2):
    """How the -z end differs from the +z end: (height difference, thickness difference), normalised.

    Every Carnivores model has its head at -z. Which end is higher or thicker
    depends on the body plan (a T-Rex holds its tail higher than its head, a
    mammal's rump is wider than its head), so these are compared with a template
    of a similar animal rather than with fixed rules.
    """
    z0, z1 = p[:, 2].min(), p[:, 2].max()
    cut = (z1 - z0) * part
    ends = []
    for s in (p[p[:, 2] <= z0 + cut], p[p[:, 2] >= z1 - cut]):
        if len(s) < 3:
            ends.append((0.0, 0.0))
        else:
            ends.append((s[:, 1].mean(), np.ptp(s[:, 0]) * np.ptp(s[:, 1])))
    (y0, a0), (y1, a1) = ends
    return np.array([(y0 - y1) / max(np.ptp(p[:, 1]), 1e-9), (a0 - a1) / max(a0 + a1, 1e-9)])


def footprint_spread(p, low=0.12):
    """Length covered by the feet along z, as a share of the body length: ~0.1-0.3 for a biped
    (feet under the hips), 0.45+ for a quadruped (front and rear feet)."""
    y0, y1 = p[:, 1].min(), p[:, 1].max()
    feet = p[p[:, 1] < y0 + low * (y1 - y0)]
    return float(np.ptp(feet[:, 2]) / max(np.ptp(p[:, 2]), 1e-9)) if len(feet) > 1 else 0.5


def best_yaw(points, template):
    """Rotation about y (k * 90 deg) that lays the body along z with the head at -z.

    Bipeds (tail balances the body over the legs, so the ends look alike) are judged by how well the
    whole shape fits the template (chamfer distance, 93% right when tested on the game's own
    models); quadrupeds by comparing the ends of the body with the template's (92%).
    """
    trest = np.asarray(template, dtype=np.float64)
    tf = _end_features(trest)
    tmin, tmax = trest.min(0), trest.max(0)
    biped = footprint_spread(trest) < 0.35
    ttree = cKDTree(trest)
    scored = []
    for k in range(4):
        q = points @ _rotation_y(k).T
        along = np.ptp(q[:, 2]) >= np.ptp(q[:, 0])
        if biped:
            f = _fit_box(q, tmin, tmax)
            sc = ttree.query(f)[0].mean() + cKDTree(f).query(trest)[0].mean()
        else:
            sc = np.abs(_end_features(q) - tf).sum()
        scored.append((not along, sc, k))
    return _rotation_y(min(scored)[2])


def up_rotation(up):
    """Rotation that makes the given source axis point up (+y)."""
    if up == 'z':
        return np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], dtype=np.float64)
    if up == '-y':
        return np.diag([1.0, -1.0, -1.0])
    return np.eye(3)


# ---------------------------------------------------------------- .CAR output

def _pack_faces(faces, uv, flags):
    out = []
    for f, t, fl in zip(faces, uv, flags):
        out.append(struct.pack('<3i6iHH3i12s', int(f[0]), int(f[1]), int(f[2]),
                               int(t[0, 0]), int(t[1, 0]), int(t[2, 0]),
                               int(t[0, 1]), int(t[1, 1]), int(t[2, 1]),
                               int(fl), 0, 0, 0, 0, b'\0' * 12))
    return b''.join(out)


def _faces_of(car):
    """(F,3) vertex indices, (F,3,2) texture coords and (F,) flags of a CarFile."""
    f = np.zeros((car.fcount, 3), np.int64)
    uv = np.zeros((car.fcount, 3, 2), np.int64)
    flags = np.zeros(car.fcount, np.int64)
    for i in range(car.fcount):
        r = struct.unpack_from('<3i6iHH', car.faces, i * 64)
        f[i] = r[0:3]
        uv[i, :, 0] = r[3:6]
        uv[i, :, 1] = r[6:9]
        flags[i] = r[9]
    return f, uv, flags


def _frames(car, anim):
    return np.asarray(anim[3], dtype=np.float64).reshape(anim[2], car.vcount, 3) / ANI_SCALE


def _set_frames(anim, frames):
    anim[3] = np.clip(np.round(frames * ANI_SCALE), -32768, 32767).astype(np.int64).reshape(-1).tolist()


def _orient_faces(v, f, reference_ratio):
    """Flips the winding if it disagrees with the template's."""
    if (outward_ratio(v, f) > 0.5) != (reference_ratio > 0.5):
        f = f[:, [0, 2, 1]]
    return f


def make_dino(mesh, template, name, size=1.0, up='y', turn=0, max_faces=1000, reference=None, log=print):
    """New dinosaur .CAR from `mesh`, animated with the template CarFile. Returns a CarFile.

    turn: extra rotation in quarter turns about the vertical axis, if the
    automatic orientation got the head and tail the wrong way round (turn=2).
    reference: picture the mesh was generated from; the texture is given its brightness.
    """
    car = template.copy()
    trest = np.array([v[:3] for v in template.verts], dtype=np.float64)
    tf, _, tflags = _faces_of(template)

    log('Uniendo vertices y reduciendo %d caras a %d...' % (len(mesh.faces), max_faces))
    src = clean_mesh(weld(mesh))
    colors = color_lookup(src)
    if reference:
        log('Ajustando el brillo de los colores a la imagen original...')
        tone = tone_map(src.colors, reference_colors(reference))
        base_colors = colors
        colors = lambda p: tone(base_colors(p))
    v, f = decimate(src.vertices, src.faces, max_faces)

    log('Orientando el modelo como la plantilla...')
    r0 = up_rotation(up)
    rot = _rotation_y(turn % 4) @ best_yaw(src.vertices @ r0.T, trest) @ r0
    vr = v @ rot.T

    # Same length as the template (the game scales it with scale0/scaleA), feet on the ground
    tmin, tmax = trest.min(0), trest.max(0)
    k = (tmax[2] - tmin[2]) / max(np.ptp(vr[:, 2]), 1e-9) * size
    vr = vr * k
    vmin, vmax = vr.min(0), vr.max(0)
    vr += np.array([(tmin[0] + tmax[0]) / 2 - (vmin[0] + vmax[0]) / 2,
                    tmin[1] - vmin[1],
                    (tmin[2] + tmax[2]) / 2 - (vmin[2] + vmax[2]) / 2])
    f = _orient_faces(vr, f, outward_ratio(trest, tf))

    log('Transfiriendo %d animaciones de %s...' % (len(template.anims), template.name.split(b'\0')[0].decode('latin-1')))
    vmin, vmax = vr.min(0), vr.max(0)
    q = _fit_box(vr, tmin, tmax)  # new vertices in template space
    ratio = (vmax - vmin) / np.maximum(tmax - tmin, 1e-9)
    tree = cKDTree(trest)
    d, idx = tree.query(q, k=8)
    # Follow mostly the template vertices of the same body part (its vertex group = bone): a plain nearest-
    # neighbour blend mixed the vertices of both legs and the tail, which tore the limbs apart in motion
    t_owner = np.array([v[3] for v in template.verts])
    same = t_owner[idx] == t_owner[idx[:, :1]]
    w = 1.0 / np.maximum(d, 1e-6) ** 2 * np.where(same, 1.0, 0.04)
    keep = np.argsort(-w, axis=1)[:, :4]
    idx, w = np.take_along_axis(idx, keep, 1), np.take_along_axis(w, keep, 1)
    w /= w.sum(1, keepdims=True)
    owner_nb = t_owner[idx]                                   # (N, K) bone of each neighbour
    bones = [b for b in np.unique(t_owner) if (t_owner == b).sum() >= 4]
    for anim in car.anims:
        frames = _frames(template, anim)                      # (F, Vt, 3)
        disp_nb = (frames - trest[None])[:, idx]              # (F, N, K, 3): the neighbour's own motion
        # Rigid motion of every body part: a new vertex rotates with its bone about the bone's centre
        # instead of just being translated like its neighbours (that stretched thick legs and necks)
        for b in bones:
            ii, kk = np.nonzero(owner_nb == b)
            if len(ii) == 0:
                continue
            m = np.flatnonzero(t_owner == b)
            c0 = trest[m].mean(0)
            a0 = trest[m] - c0
            pq = q[ii] - c0
            for fi in range(len(frames)):
                cf = frames[fi, m].mean(0)
                u, _, vt = np.linalg.svd(a0.T @ (frames[fi, m] - cf))
                r = vt.T @ np.diag([1, 1, np.sign(np.linalg.det(vt.T @ u.T)) or 1.0]) @ u.T
                disp_nb[fi, ii, kk] = pq @ r.T + cf - q[ii]
        moved = vr[None] + (disp_nb * w[None, :, :, None]).sum(2) * ratio
        _set_frames(anim, moved)

    # Hit zones and vertex groups from the closest template parts
    tcent = trest[tf].mean(1)
    near_face = cKDTree(tcent).query(q[f].mean(1))[1]
    flags = tflags[near_face] & SF_MORTAL
    owners = np.array([template.verts[i][3] for i in idx[:, 0]])

    log('Horneando la textura 256x256...')
    # Colours are looked up in the source mesh space: undo the placement for the lookup
    inv = np.linalg.inv(rot)
    offset = vr.mean(0) - (v @ rot.T * k).mean(0)
    lookup = lambda p: colors(((p - offset) / k) @ inv.T)
    try:
        tex, uv = bake_texture_atlas(vr, f, lookup, log=log)
    except Exception as e:     # no xatlas / unwrap failed: one cell per face
        log('Atlas no disponible (%s); una celda por cara.' % e)
        tex, uv = bake_texture(vr, f, lookup)

    car.name = name.encode('latin-1', 'replace')[:31]
    car.vcount, car.fcount = len(vr), len(f)
    car.verts = [[float(p[0]), float(p[1]), float(p[2]), int(o), 0] for p, o in zip(vr, owners)]
    car.faces = _pack_faces(f, uv, flags)
    car.texture = to_rgb555(tex).reshape(-1).tolist()
    log('Listo: %d vertices, %d caras, %d con impacto critico.' % (car.vcount, car.fcount, int((flags != 0).sum())))
    return car


def _kabsch(a, b):
    """Rotation r and translation t with b ~= a @ r.T + t."""
    ca, cb = a.mean(0), b.mean(0)
    h = (a - ca).T @ (b - cb)
    u, _, vt = np.linalg.svd(h)
    dsign = np.sign(np.linalg.det(vt.T @ u.T)) or 1.0
    r = vt.T @ np.diag([1, 1, dsign]) @ u.T
    return r, cb - ca @ r.T


def make_weapon(mesh, template, name, size=1.0, max_faces=None, hand_owners=HAND_OWNERS, log=print):
    """New weapon .CAR: the template's hands with `mesh` as the gun. Returns a CarFile."""
    car = template.copy()
    trest = np.array([v[:3] for v in template.verts], dtype=np.float64)
    owners = np.array([v[3] for v in template.verts])
    hands = owners <= hand_owners
    gun = ~hands
    if not hands.any() or not gun.any():
        raise ValueError('La plantilla no tiene manos (grupos 1..%d) y arma separadas' % hand_owners)
    tf, tuv, tflags = _faces_of(template)
    hand_faces = hands[tf].all(1)
    budget = min(MAX_FACES - int(hand_faces.sum()), max_faces or 600)

    log('Uniendo vertices y reduciendo %d caras a %d...' % (len(mesh.faces), budget))
    src = weld(mesh)
    colors = color_lookup(src)
    v, f = decimate(src.vertices, src.faces, budget, MAX_VERTS - int(hands.sum()))

    log('Orientando el arma como la de la plantilla...')
    gr = trest[gun]
    rot = best_rotation(src.vertices, gr, _cube_rotations())
    vr = v @ rot.T
    gmin, gmax = gr.min(0), gr.max(0)
    k = np.ptp(gr, axis=0).max() / max(np.ptp(vr, axis=0).max(), 1e-9) * size
    vr = vr * k
    vr += (gmin + gmax) / 2 - (vr.min(0) + vr.max(0)) / 2
    f = _orient_faces(vr, f, outward_ratio(trest, tf))

    log('Siguiendo el movimiento del arma de la plantilla en %d animaciones...' % len(template.anims))
    hand_idx = np.nonzero(hands)[0]
    for anim in car.anims:
        frames = _frames(template, anim)
        out = []
        for fr in frames:
            r, t = _kabsch(gr, fr[gun])
            out.append(np.vstack([fr[hand_idx], vr @ r.T + t]))
        _set_frames(anim, np.stack(out))

    log('Horneando la textura (manos arriba, arma abajo)...')
    # Hands: the template texture squeezed into the top half
    th = len(template.texture) // TEX_W
    ttex = from_rgb555(np.asarray(template.texture, dtype=np.uint16).reshape(th, TEX_W))
    rows = (np.arange(128) * th // 128)
    tex = np.zeros((256, TEX_W, 3))
    tex[:128] = ttex[rows]
    inv = np.linalg.inv(rot)
    offset = vr.mean(0) - (v @ rot.T * k).mean(0)
    lookup = lambda p: colors(((p - offset) / k) @ inv.T)
    gtex, guv = bake_texture(vr, f, lookup, height=128, y0=128)
    tex[128:] = gtex[128:]

    remap = -np.ones(template.vcount, np.int64)
    remap[hand_idx] = np.arange(len(hand_idx))
    hf = remap[tf[hand_faces]]
    huv = tuv[hand_faces].copy()
    huv[:, :, 1] = huv[:, :, 1] * 128 // max(th, 1)
    all_faces = np.vstack([hf, f + len(hand_idx)])
    all_uv = np.vstack([huv, guv])
    all_flags = np.r_[tflags[hand_faces], np.zeros(len(f), np.int64)]

    gun_owner = int(np.bincount(owners[gun]).argmax())
    verts = [[*map(float, trest[i]), int(owners[i]), 0] for i in hand_idx]
    verts += [[float(p[0]), float(p[1]), float(p[2]), gun_owner, 0] for p in vr]

    car.name = name.encode('latin-1', 'replace')[:31]
    car.vcount, car.fcount = len(verts), len(all_faces)
    car.verts = verts
    car.faces = _pack_faces(all_faces, all_uv, all_flags)
    car.texture = to_rgb555(tex).reshape(-1).tolist()
    log('Listo: %d vertices, %d caras (%d de las manos).' % (car.vcount, car.fcount, len(hf)))
    return car


def car_to_mesh(car, anim=None, frame=0):
    """Vertices (rest pose or an animation frame), faces and per-face colours, for previews."""
    if anim is None:
        v = np.array([p[:3] for p in car.verts], dtype=np.float64)
    else:
        v = _frames(car, car.anims[anim])[frame % car.anims[anim][2]]
    f, uv, _ = _faces_of(car)
    th = max(len(car.texture) // TEX_W, 1)
    tex = from_rgb555(np.asarray(car.texture, dtype=np.uint16).reshape(th, TEX_W))
    c = uv.mean(1).astype(np.int64)
    colors = tex[np.clip(c[:, 1], 0, th - 1), np.clip(c[:, 0], 0, TEX_W - 1)]
    return v, f, colors
