"""Minimal reader/writer for Carnivores .CAR character files (same layout in C1 and C2).

Layout (little endian):
  char[32] name; int32 AniCount, SfxCount, VCount, FCount, TextureSize
  TFace[FCount]        (64 bytes each)
  TPoint3d[VCount]     (float x, y, z; int16 owner, hide)
  uint16 texture[TextureSize / 2]   (256 px wide, RGB555)
  AniCount x { char[32] name; int32 kps, frames; int16 xyz[frames][VCount][3] }
  SfxCount x { char[32] name; int32 length; int16 pcm[length / 2] }
  int32 anifx[64]
"""
import struct
import zlib


class CarFile:
    def __init__(self, path):
        d = open(path, 'rb').read()
        self.name = d[:32]
        ani, sfx, self.vcount, self.fcount, ts = struct.unpack_from('<5i', d, 32)
        off = 52
        self.faces = d[off:off + self.fcount * 64]
        off += self.fcount * 64
        self.verts = [list(struct.unpack_from('<3fhh', d, off + i * 16)) for i in range(self.vcount)]
        off += self.vcount * 16
        self.texture = list(struct.unpack_from('<%dH' % (ts // 2), d, off))
        off += ts
        self.anims = []
        for _ in range(ani):
            name = d[off:off + 32]
            kps, frames = struct.unpack_from('<2i', d, off + 32)
            off += 40
            n = self.vcount * 3 * frames
            data = list(struct.unpack_from('<%dh' % n, d, off))
            off += n * 2
            self.anims.append([name, kps, frames, data])
        self.sounds = []
        for _ in range(sfx):
            name = d[off:off + 32]
            length, = struct.unpack_from('<i', d, off + 32)
            pcm = list(struct.unpack_from('<%dh' % (length // 2), d, off + 36))
            off += 36 + length
            self.sounds.append([name, pcm])
        self.anifx = d[off:off + 256]
        off += 256
        if off != len(d):
            raise ValueError('%s: unexpected trailing data (%d != %d)' % (path, off, len(d)))

    def copy(self):
        """Independent copy (lists of vertices, animations and sounds included)."""
        import copy
        return copy.deepcopy(self)

    def save(self, path):
        out = [self.name.ljust(32, b'\0')[:32],
               struct.pack('<5i', len(self.anims), len(self.sounds), self.vcount, self.fcount, len(self.texture) * 2),
               self.faces]
        out += [struct.pack('<3fhh', *v) for v in self.verts]
        out.append(struct.pack('<%dH' % len(self.texture), *self.texture))
        for name, kps, frames, data in self.anims:
            out.append(name.ljust(32, b'\0')[:32])
            out.append(struct.pack('<2i', kps, frames))
            out.append(struct.pack('<%dh' % len(data), *data))
        for name, pcm in self.sounds:
            out.append(name.ljust(32, b'\0')[:32])
            out.append(struct.pack('<i', len(pcm) * 2))
            out.append(struct.pack('<%dh' % len(pcm), *pcm))
        out.append(self.anifx)
        open(path, 'wb').write(b''.join(out))


def rgb555_to_rgb(c):
    return (((c >> 10) & 31) * 255 // 31, ((c >> 5) & 31) * 255 // 31, (c & 31) * 255 // 31)


def rgb_to_rgb555(r, g, b):
    return ((r * 31 // 255) << 10) | ((g * 31 // 255) << 5) | (b * 31 // 255)


def save_texture_png(texture, path, width=256):
    """Write an RGB555 texture as a PNG (stdlib only), for previewing."""
    height = len(texture) // width
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        for x in range(width):
            raw.extend(rgb555_to_rgb(texture[y * width + x]))

    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff)

    png = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>2I5B', width, height, 8, 2, 0, 0, 0))
    png += chunk(b'IDAT', zlib.compress(bytes(raw), 9)) + chunk(b'IEND', b'')
    open(path, 'wb').write(png)
