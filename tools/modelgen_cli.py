"""Command line version of the Model Studio (same steps, for scripts).

  python tools/modelgen_cli.py dino   --name "Carnotaurus" --image carno.png --like "Canis Dirus" [--test]
  python tools/modelgen_cli.py dino   --name "Carnotaurus" --glb carno.glb  --like "Canis Dirus"
  python tools/modelgen_cli.py weapon --name "Lever Rifle" --image rifle.png --template Rifle [--test]
  python tools/modelgen_cli.py list   (species, weapons and areas of the game)

--image runs TRELLIS 2 (--source: Space id or URL of your own TRELLIS 2 app,
--token or HF_TOKEN: Hugging Face token). --glb uses a model made elsewhere.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modelgen import pipeline, trellis  # noqa: E402
from modelgen.project import Project, find_project  # noqa: E402


def pick(items, name, what):
    for it in items:
        if it.get('name', '').lower() == name.lower():
            return it
    raise SystemExit('No existe %s "%s". Opciones: %s' % (what, name, ', '.join(i.get('name', '') for i in items)))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('kind', choices=['dino', 'weapon', 'list'])
    ap.add_argument('--game', help='carpeta del juego (por defecto, la de este proyecto)')
    ap.add_argument('--name')
    src = ap.add_mutually_exclusive_group()
    src.add_argument('--image', help='imagen para TRELLIS 2')
    src.add_argument('--glb', help='modelo .glb ya generado')
    ap.add_argument('--source', default=trellis.DEFAULT_SOURCE)
    ap.add_argument('--token', default=os.environ.get('HF_TOKEN'))
    ap.add_argument('--seed', type=int, default=0)
    ap.add_argument('--like', help='dino: especie cuyo comportamiento y animaciones usa')
    ap.add_argument('--template', help='arma: arma cuyas manos y animaciones usa')
    ap.add_argument('--size', type=float, default=100, help='tamano en %% de la plantilla')
    ap.add_argument('--turn', action='store_true', help='dino: girar 180 grados (cabeza y cola al reves)')
    ap.add_argument('--health', type=int)
    ap.add_argument('--score', type=int)
    ap.add_argument('--wild', type=int, help='dino: cuantos aparecen libres en cada partida (2)')
    ap.add_argument('--test', action='store_true', help='abrir una partida de prueba al terminar')
    ap.add_argument('--area', help='zona para --test')
    ap.add_argument('--renderer', default='v_d3d.ren')
    a = ap.parse_args()

    root = a.game or find_project(os.path.dirname(os.path.abspath(__file__)))
    project = Project(root)

    if a.kind == 'list':
        print('Especies:', ', '.join('%s (IA %d)' % (s['name'], project.behaviour_ai(s)) for s in project.species()))
        print('Armas:   ', ', '.join(w['name'] for w in project.weapons()))
        print('Zonas:   ', ', '.join(project.areas()))
        return
    if not a.name or not (a.image or a.glb):
        ap.error('hacen falta --name y --image o --glb')

    glb_path = (pipeline.image_to_glb(project, a.name, a.image, a.source, a.token, a.seed) if a.image
                else pipeline.import_glb(project, a.name, a.glb))

    if a.kind == 'dino':
        t = pick(project.species(), a.like or 'Canis Dirus', 'la especie')
        car = pipeline.build_dino(project, a.name, glb_path, t, size=a.size / 100, turn=2 if a.turn else 0)
        stats = pipeline.species_stats(t, health=a.health, basescore=a.score, wild=a.wild)
        idx = pipeline.install_dino(project, a.name, car, t, stats)
        print('Especie n.%d "%s" guardada (se comporta como %s).' % (idx, a.name, t['name']))
        if a.test:
            project.test(a.renderer, a.area, species_index=idx)
    else:
        t = pick(project.weapons(), a.template or 'Rifle', 'el arma')
        car = pipeline.build_weapon(project, a.name, glb_path, t, size=a.size / 100)
        idx = pipeline.install_weapon(project, a.name, car, t, pipeline.weapon_stats(t))
        print('Arma n.%d "%s" guardada.' % (idx, a.name))
        if a.test:
            project.test(a.renderer, a.area, weapon_index=idx)


if __name__ == '__main__':
    main()
