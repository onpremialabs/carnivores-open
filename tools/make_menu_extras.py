"""Genera las imagenes y fichas del menu original para las criaturas de Carnivores 1/2 anadidas
(casillas 11..20 de la lista ANIMALS): HUNTDAT/MENU/PICS/DinoNN.TGA y HUNTDAT/MENU/TXT/DINONN.TXU/.TXM.

Las imagenes con formato del menu (TGA ARGB1555 de 357x208) salen de HUNTDAT/MENU/EXTRA/<modelo>.TGA o,
si no existe, de un render del modelo (tools/render_car.py).
"""
import os
import re
import struct
import sys

from PIL import Image

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, here)
import render_car

game = os.path.dirname(here)
menu = os.path.join(game, 'HUNTDAT', 'MENU')
W, H = 357, 208

# (casilla, modelo, puntos, aviso)
SPECIES = [(11, 'UTAH', 18, 'Extremely dangerous!'), (12, 'ALLO', 12, 'Extremely dangerous!'),
           (13, 'VELO2', 16, 'Extremely dangerous!'), (14, 'TIREX', 40, 'Extremely dangerous!'),
           (15, 'STEGO', 8, 'Not dangerous.'), (16, 'TRICER', 12, 'Dangerous if wounded.'),
           (17, 'PAR2', 6, 'Not dangerous.'), (18, 'PACH', 8, 'Not dangerous.'),
           (19, 'GALL', 5, 'Not dangerous.'), (20, 'MOSH', 4, 'Not dangerous.'),
           (21, 'OBSIDIAN', 10000, 'Extremely dangerous! Leaps 20 m, flees and calls raptors.'),
           (22, 'SPINO', 45, 'Extremely dangerous!'),
           (23, 'TITAN', 80, 'Extremely dangerous! Very tough.')]

footer = open(os.path.join(menu, 'PICS', 'Dino1.TGA'), 'rb').read()[-26:]


def write_tga(im, path):
    im = im.convert('RGBA')
    out = bytearray(bytes.fromhex('000002000000000000000000') + struct.pack('<HHBB', W, H, 16, 1))
    px = im.load()
    for y in range(H - 1, -1, -1):                  # filas de abajo a arriba, como los originales
        for x in range(W):
            r, g, b, a = px[x, y]
            out += struct.pack('<H', 0x8000 | ((r >> 3) << 10) | ((g >> 3) << 5) | (b >> 3))
    out += footer
    open(path, 'wb').write(out)


def cover(im):
    s = max(W / im.width, H / im.height)
    im = im.resize((int(im.width * s + 0.5), int(im.height * s + 0.5)), Image.LANCZOS)
    x, y = (im.width - W) // 2, (im.height - H) // 2
    return im.crop((x, y, x + W, y + H))


def metric(text):
    def ft(m):
        a = [round(int(v) * 0.3048) for v in m.group(1).split('-')]
        return 'length %s meters' % '-'.join(str(v) for v in a)
    text = re.sub(r'length ([\d-]+) ft', ft, text)
    text = re.sub(r'up to ([\d.]+) tons', lambda m: 'up to %g tonns' % round(float(m.group(1)) * 0.9, 1), text)
    text = re.sub(r'up to (\d+) lb', lambda m: 'up to %d kg' % round(int(m.group(1)) * 0.45), text)
    return text


for slot, stem, points, warn in SPECIES:
    extra = os.path.join(menu, 'EXTRA', stem + '.TGA')
    if os.path.exists(extra):
        bg = Image.new('RGBA', (1, 1))
        im = Image.open(extra).convert('RGBA')
        flat = Image.new('RGBA', im.size, (0, 0, 0, 255))
        flat.alpha_composite(im)
        im = flat.convert('RGB')
    else:
        im = render_car.render(os.path.join(game, 'HUNTDAT', stem + '.CAR'))
    pic = cover(im)
    write_tga(pic, os.path.join(menu, 'PICS', 'Dino%d.TGA' % slot))
    if slot == 21:
        # The hunt menu shows "dino<N>no.tga" while that (bonus) creature is still too expensive:
        # the same picture with the animal reduced to a faint relief silhouette
        from PIL import ImageFilter, ImageChops
        empty = render_car.background(W, H)
        diff = ImageChops.difference(pic, empty).convert('L').point(lambda v: 255 if v > 14 else 0)
        diff = diff.filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.GaussianBlur(1.2))
        light = ImageChops.add(empty, Image.new('RGB', (W, H), (26, 34, 40)))
        dark = ImageChops.subtract(empty, Image.new('RGB', (W, H), (14, 18, 20)))
        shifted = ImageChops.offset(diff, 2, 2)
        no = Image.composite(light, empty, diff)
        no = Image.composite(dark, no, ImageChops.subtract(shifted, diff))
        write_tga(no, os.path.join(menu, 'PICS', 'Dino%dno.TGA' % slot))

    src = open(os.path.join(menu, 'EXTRA', stem + '.TXT'), 'r', errors='replace').read().replace('\r', '').strip('\n')
    lines = [l for l in src.split('\n') if not l.startswith(' ') and l.strip()]
    lines = [re.sub(r'^Points : .*$', 'Points : %d' % points, l) for l in lines]
    lines = [l for l in lines if not l.startswith('Points')] + ['Points : %d' % points]
    # Name, Size, Weight, Diet, Points, linea en blanco, aviso
    order = {k: next((l for l in lines if l.startswith(k)), None) for k in ('Name', 'Size', 'Weight', 'Diet', 'Points')}
    body = '\r\n'.join(order[k] for k in ('Name', 'Size', 'Weight', 'Diet', 'Points') if order[k]) + '\r\n\r\n ' + warn + '\r\n'
    open(os.path.join(menu, 'TXT', 'DINO%d.TXU' % slot), 'w', newline='').write(body)
    open(os.path.join(menu, 'TXT', 'DINO%d.TXM' % slot), 'w', newline='').write(metric(body))
    print('casilla', slot, stem)
