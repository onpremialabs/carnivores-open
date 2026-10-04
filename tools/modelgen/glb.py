"""Minimal glTF binary (.glb) reader: triangles, positions and a colour per vertex.

Enough for the meshes TRELLIS 2 exports (one or more textured primitives,
textures as PNG, JPEG or WebP through EXT_texture_webp), without trimesh.
"""
import io
import json
import struct

import numpy as np
from PIL import Image

_COMPONENTS = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}
_DTYPES = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
_NORMALIZE = {5120: 127.0, 5121: 255.0, 5122: 32767.0, 5123: 65535.0}


class Mesh:
    """Triangle mesh: vertices (N,3) float, faces (M,3) int, colors (N,3) float 0..1."""

    def __init__(self, vertices, faces, colors):
        self.vertices = np.asarray(vertices, dtype=np.float64)
        self.faces = np.asarray(faces, dtype=np.int64)
        self.colors = np.asarray(colors, dtype=np.float64)


def _read_accessor(gltf, binary, index):
    acc = gltf['accessors'][index]
    view = gltf['bufferViews'][acc['bufferView']]
    dtype = np.dtype(_DTYPES[acc['componentType']])
    ncomp = _COMPONENTS[acc['type']]
    offset = view.get('byteOffset', 0) + acc.get('byteOffset', 0)
    stride = view.get('byteStride', 0) or dtype.itemsize * ncomp
    count = acc['count']
    if stride == dtype.itemsize * ncomp:
        data = np.frombuffer(binary, dtype=dtype, count=count * ncomp, offset=offset).reshape(count, ncomp)
    else:
        raw = np.frombuffer(binary, dtype=np.uint8, count=stride * (count - 1) + dtype.itemsize * ncomp, offset=offset)
        data = np.stack([np.frombuffer(raw[i * stride:i * stride + dtype.itemsize * ncomp].tobytes(), dtype=dtype)
                         for i in range(count)])
    data = data.astype(np.float64)
    if acc.get('normalized') and acc['componentType'] in _NORMALIZE:
        data /= _NORMALIZE[acc['componentType']]
    return data


def _node_matrix(node):
    if 'matrix' in node:
        return np.array(node['matrix'], dtype=np.float64).reshape(4, 4).T
    t = np.array(node.get('translation', [0, 0, 0]), dtype=np.float64)
    x, y, z, w = node.get('rotation', [0, 0, 0, 1])
    s = np.array(node.get('scale', [1, 1, 1]), dtype=np.float64)
    r = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                  [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                  [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    m = np.eye(4)
    m[:3, :3] = r * s
    m[:3, 3] = t
    return m


def _load_image(gltf, binary, texture_index):
    tex = gltf['textures'][texture_index]
    source = tex.get('source')
    for ext in ('EXT_texture_webp', 'KHR_texture_basisu', 'MSFT_texture_dds'):
        if source is None and ext in tex.get('extensions', {}):
            source = tex['extensions'][ext]['source']
    if source is None:
        return None
    img = gltf['images'][source]
    if 'bufferView' not in img:
        return None  # external file, not used by TRELLIS 2
    view = gltf['bufferViews'][img['bufferView']]
    start = view.get('byteOffset', 0)
    return Image.open(io.BytesIO(binary[start:start + view['byteLength']])).convert('RGB')


def _sample(image, uv):
    """Bilinear-free nearest sample of image at uv (N,2), glTF uv origin top-left, repeat wrap."""
    arr = np.asarray(image, dtype=np.float64) / 255.0
    h, w = arr.shape[:2]
    u = np.mod(uv[:, 0], 1.0)
    v = np.mod(uv[:, 1], 1.0)
    x = np.clip((u * w).astype(np.int64), 0, w - 1)
    y = np.clip((v * h).astype(np.int64), 0, h - 1)
    return arr[y, x]


def load_glb(path):
    """Returns a Mesh with all triangle primitives of the default scene, in world space."""
    data = open(path, 'rb').read()
    magic, version, length = struct.unpack_from('<4sII', data, 0)
    if magic != b'glTF':
        raise ValueError('%s no es un archivo .glb' % path)
    offset = 12
    gltf, binary = None, b''
    while offset < length:
        chunk_len, chunk_type = struct.unpack_from('<I4s', data, offset)
        chunk = data[offset + 8:offset + 8 + chunk_len]
        if chunk_type == b'JSON':
            gltf = json.loads(chunk.decode('utf-8'))
        elif chunk_type == b'BIN\x00':
            binary = chunk
        offset += 8 + chunk_len

    images = {}
    verts, faces, colors = [], [], []
    base = 0

    def visit(node_index, parent):
        nonlocal base
        node = gltf['nodes'][node_index]
        matrix = parent @ _node_matrix(node)
        if 'mesh' in node:
            for prim in gltf['meshes'][node['mesh']]['primitives']:
                if prim.get('mode', 4) != 4:
                    continue  # only triangle lists
                attrs = prim['attributes']
                pos = _read_accessor(gltf, binary, attrs['POSITION'])
                pos = (np.c_[pos, np.ones(len(pos))] @ matrix.T)[:, :3]
                if 'indices' in prim:
                    idx = _read_accessor(gltf, binary, prim['indices']).astype(np.int64).reshape(-1, 3)
                else:
                    idx = np.arange(len(pos)).reshape(-1, 3)

                col = np.ones((len(pos), 3))
                mat = gltf['materials'][prim['material']] if 'material' in prim else {}
                pbr = mat.get('pbrMetallicRoughness', {})
                factor = np.array(pbr.get('baseColorFactor', [1, 1, 1, 1])[:3])
                if 'COLOR_0' in attrs:
                    col = _read_accessor(gltf, binary, attrs['COLOR_0'])[:, :3]
                tex_info = pbr.get('baseColorTexture')
                if tex_info is not None:
                    uv_attr = 'TEXCOORD_%d' % tex_info.get('texCoord', 0)
                    if uv_attr in attrs:
                        key = tex_info['index']
                        if key not in images:
                            images[key] = _load_image(gltf, binary, key)
                        if images[key] is not None:
                            col = col * _sample(images[key], _read_accessor(gltf, binary, attrs[uv_attr]))
                verts.append(pos)
                faces.append(idx + base)
                colors.append(np.clip(col * factor, 0, 1))
                base += len(pos)
        for child in node.get('children', []):
            visit(child, matrix)

    scene = gltf['scenes'][gltf.get('scene', 0)] if 'scenes' in gltf else {'nodes': list(range(len(gltf['nodes'])))}
    for n in scene['nodes']:
        visit(n, np.eye(4))
    if not verts:
        raise ValueError('%s no contiene triangulos' % path)
    return Mesh(np.vstack(verts), np.vstack(faces), np.vstack(colors))


def save_glb(path, vertices, faces, colors):
    """Writes a vertex-coloured mesh (for previews and tests)."""
    v = np.asarray(vertices, dtype=np.float32)
    f = np.asarray(faces, dtype=np.uint32).reshape(-1)
    c = np.clip(np.asarray(colors, dtype=np.float32), 0, 1)
    blobs = [v.tobytes(), c.tobytes(), f.tobytes()]
    offsets, pos = [], 0
    for b in blobs:
        offsets.append(pos)
        pos += (len(b) + 3) // 4 * 4
    binary = b''.join(b + b'\0' * ((4 - len(b) % 4) % 4) for b in blobs)
    gltf = {
        'asset': {'version': '2.0', 'generator': 'carnivores modelgen'},
        'scene': 0, 'scenes': [{'nodes': [0]}], 'nodes': [{'mesh': 0}],
        'meshes': [{'primitives': [{'attributes': {'POSITION': 0, 'COLOR_0': 1}, 'indices': 2}]}],
        'buffers': [{'byteLength': len(binary)}],
        'bufferViews': [{'buffer': 0, 'byteOffset': offsets[0], 'byteLength': len(blobs[0])},
                        {'buffer': 0, 'byteOffset': offsets[1], 'byteLength': len(blobs[1])},
                        {'buffer': 0, 'byteOffset': offsets[2], 'byteLength': len(blobs[2])}],
        'accessors': [
            {'bufferView': 0, 'componentType': 5126, 'count': len(v), 'type': 'VEC3',
             'min': v.min(0).tolist(), 'max': v.max(0).tolist()},
            {'bufferView': 1, 'componentType': 5126, 'count': len(c), 'type': 'VEC3'},
            {'bufferView': 2, 'componentType': 5125, 'count': len(f), 'type': 'SCALAR'}],
    }
    js = json.dumps(gltf).encode('utf-8')
    js += b' ' * ((4 - len(js) % 4) % 4)
    out = struct.pack('<4sII', b'glTF', 2, 12 + 8 + len(js) + 8 + len(binary))
    out += struct.pack('<I4s', len(js), b'JSON') + js + struct.pack('<I4s', len(binary), b'BIN\x00') + binary
    open(path, 'wb').write(out)
