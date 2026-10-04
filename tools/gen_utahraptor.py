"""Generate HUNTDAT/UTAH.CAR (Utahraptor) from the Carnivores 2 Velociraptor.

The Utahraptor reuses VELO.CAR's mesh, animations and sound effects, so it
keeps the same animation order and is driven by the Velociraptor AI
(AnimateVelo, dispatched for AI_UTAH in Characters.cpp).
It is made distinct by:
  * a bulkier body (wider mesh, applied to the base pose and every frame),
  * a recoloured texture (slate blue-grey with stronger stripes),
  * deeper voice (sound effects resampled to a lower pitch).
Its in-game size comes from scale0/scaleA in HUNTDAT/_RES.TXT.

The game data is not in the repository, so pass the HUNTDAT folder:
    python tools/gen_utahraptor.py "C:/Games/Carnivores 2/HUNTDAT"
    python tools/gen_utahraptor.py HUNTDAT --src VELO.CAR --preview utah.png
"""
import argparse
import colorsys
import os

from carfile import CarFile, rgb555_to_rgb, rgb_to_rgb555, save_texture_png

WIDTH_SCALE = 1.25     # model X axis is the body width
PITCH_FACTOR = 1.3     # >1 lowers the pitch of the sound effects
BODY_HUE = 205 / 360.  # slate blue-grey


def recolour(c):
    if c == 0:
        return 0  # black is the transparent colour key
    r, g, b = rgb555_to_rgb(c)
    h, s, v = colorsys.rgb_to_hsv(r / 255., g / 255., b / 255.)
    # Only the brown/orange skin tones; leaves the red mouth and pale teeth/claws alone
    if 12 / 360. <= h <= 70 / 360. and s > 0.15:
        h = BODY_HUE
        s = min(1.0, s * 0.55)
        v = (v ** 1.2) * 0.9  # darken, with a bit more contrast on the stripes
    r, g, b = (int(x * 255) for x in colorsys.hsv_to_rgb(h, s, v))
    return rgb_to_rgb555(r, g, b) or 1  # never become the colour key by accident


def resample(pcm, factor):
    n = int(len(pcm) * factor)
    out = []
    for i in range(n):
        p = i / factor
        j = int(p)
        f = p - j
        a = pcm[j] if j < len(pcm) else 0
        b = pcm[j + 1] if j + 1 < len(pcm) else a
        out.append(int(a + (b - a) * f))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('huntdat', help='Carnivores 2 HUNTDAT folder')
    ap.add_argument('--src', default='VELO.CAR', help='source model inside HUNTDAT (default VELO.CAR)')
    ap.add_argument('--dst', default='UTAH.CAR', help='output model inside HUNTDAT (default UTAH.CAR)')
    ap.add_argument('--preview', help='also write the recoloured texture to this PNG')
    args = ap.parse_args()

    src = os.path.join(args.huntdat, args.src)
    dst = os.path.join(args.huntdat, args.dst)

    car = CarFile(src)
    car.name = b'Utahraptor'

    for v in car.verts:
        v[0] *= WIDTH_SCALE
    for anim in car.anims:
        data = anim[3]
        for i in range(0, len(data), 3):
            data[i] = max(-32768, min(32767, int(data[i] * WIDTH_SCALE)))

    car.texture = [recolour(c) for c in car.texture]

    for snd in car.sounds:
        snd[1] = resample(snd[1], PITCH_FACTOR)

    car.save(dst)
    print('Wrote', os.path.normpath(dst))
    if args.preview:
        save_texture_png(car.texture, args.preview)
        print('Wrote', os.path.normpath(args.preview))


if __name__ == '__main__':
    main()
