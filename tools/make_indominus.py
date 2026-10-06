"""Builds the Indominus Rex model from the T-Rex one: same body and animations, white skin.

Usage: python tools/make_indominus.py   (from the project folder)
Writes HUNTDAT/INDOMINU.CAR and models/Indominus_Rex/INDOMINU.CAR.
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from carfile import CarFile, rgb555_to_rgb, rgb_to_rgb555


# proportions: slimmer, taller and a little longer than the T-Rex, so it does not read as one
SCALE = (0.84, 1.14, 1.07)    # x (width), y (height), z (length)


def stripe(i):
    """dark plated bands across the skin (i = texel index; the texture is 256 wide)"""
    x, y = i % 256, i // 256
    band = (math.sin((x + 0.6 * y) * 0.55) + math.sin(y * 0.9 + x * 0.12)) * 0.5
    return 0.18 * max(0.0, band - 0.15)


def whiten(c, i=0):
    r, g, b = rgb555_to_rgb(c & 0x7FFF)
    lum = (0.30 * r + 0.59 * g + 0.11 * b) / 255.0
    if r > 90 and r > g * 1.7 and r > b * 1.7:      # mouth and tongue stay red
        return c
    v = 0.55 + 0.45 * min(1.0, lum * 1.5) ** 0.6   # bright white, the scales still show
    v = min(v, 1.0)
    # a cold white with a hint of pink in the shadows
    rr = min(255, int(v * 255 * 1.00))
    gg = min(255, int(v * 255 * 0.98 - (1 - v) * 6))
    bb = min(255, int(v * 255 * 0.96 - (1 - v) * 4))
    k = 1.0 - stripe(i)
    return (c & 0x8000) | rgb_to_rgb555(int(rr * k), int(gg * k * 0.99), int(bb * k * 0.97))


def main():
    car = CarFile(os.path.join('HUNTDAT', 'TIREX.CAR'))
    car.name = b'Indominus'
    car.texture = [whiten(c, i) for i, c in enumerate(car.texture)]
    for v in car.verts:
        for k in range(3):
            v[k] *= SCALE[k]
    for an in car.anims:
        data = an[3]
        for k in range(3):
            data[k::3] = [int(round(d * SCALE[k])) for d in data[k::3]]
    for out in (os.path.join('HUNTDAT', 'INDOMINU.CAR'), os.path.join('models', 'Indominus_Rex', 'INDOMINU.CAR')):
        car.save(out)
        print('wrote', out)


if __name__ == '__main__':
    main()
