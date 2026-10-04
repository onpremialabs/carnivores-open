"""High-level steps shared by the Studio app (studio.py) and the command line (modelgen_cli.py)."""
import os
import shutil

from carfile import CarFile

from . import convert, glb, preview, trellis
from .project import Project


def image_to_glb(project, name, image_path, source=trellis.DEFAULT_SOURCE, token=None, seed=0, log=print):
    """Runs TRELLIS 2 on the image; keeps image and .glb in models/<name>/. Returns the .glb path."""
    folder = project.model_folder(name)
    ext = os.path.splitext(image_path)[1].lower() or '.png'
    kept = os.path.join(folder, 'source' + ext)
    if os.path.abspath(image_path) != os.path.abspath(kept):
        shutil.copyfile(image_path, kept)
    return trellis.generate(kept, os.path.join(folder, 'trellis.glb'), source=source, token=token,
                            seed=seed, log=log)


def import_glb(project, name, glb_path):
    """Copies an existing .glb into models/<name>/. Returns the copy's path."""
    folder = project.model_folder(name)
    dst = os.path.join(folder, 'trellis.glb')
    if os.path.abspath(glb_path) != os.path.abspath(dst):
        shutil.copyfile(glb_path, dst)
    return dst


def build_dino(project, name, glb_path, template, size=1.0, up="y", turn=0, log=print):
    """.glb -> CarFile animated like template (a species dict from Project.species())."""
    mesh = glb.load_glb(glb_path)
    tcar = CarFile(project.template_path(template))
    folder = os.path.dirname(os.path.abspath(glb_path))
    reference = next((os.path.join(folder, f) for f in sorted(os.listdir(folder))
                      if f.lower().startswith('source.') and f.lower().endswith(('.png', '.jpg', '.jpeg', '.webp'))), None)
    return convert.make_dino(mesh, tcar, name, size=size, up=up, turn=turn, reference=reference, log=log)


def build_weapon(project, name, glb_path, template, size=1.0, log=print):
    """.glb -> weapon CarFile with the hands and animations of template (a weapon dict)."""
    mesh = glb.load_glb(glb_path)
    tcar = CarFile(project.weapon_template_path(template))
    return convert.make_weapon(mesh, tcar, name, size=size, log=log)


def install_dino(project, name, car, template, stats):
    """Saves the .CAR in HUNTDAT and the species in _RES.TXT. Returns the species index."""
    fname = project.unique_file(project.huntdat, name)
    car.save(os.path.join(project.huntdat, fname))
    car.save(os.path.join(project.model_folder(name), fname))
    return project.add_species(name, fname, project.behaviour_ai(template), stats)


def install_weapon(project, name, car, template, stats):
    """Saves the .CAR in HUNTDAT\\WEAPONS and the weapon in _RES.TXT. Returns the weapon index."""
    fname = project.unique_file(project.weapons_dir, name)
    car.save(os.path.join(project.weapons_dir, fname))
    car.save(os.path.join(project.model_folder(name), fname))
    return project.add_weapon(name, fname, template.get('pic', 'BULLET1.TGA'), stats)


def species_stats(template, **overrides):
    """Starting stats for a new species: the template's, with overrides."""
    keys = ('mass', 'length', 'radius', 'health', 'basescore', 'smell', 'hear', 'look', 'shipdelta',
            'scale0', 'scaleA')
    stats = {k: template[k] for k in keys if k in template}
    stats['danger'] = 'danger' in template
    stats['wild'] = 2
    stats.update({k: v for k, v in overrides.items() if v is not None})
    return stats


def weapon_stats(template, **overrides):
    keys = ('power', 'prec', 'loud', 'rate', 'shots', 'reload', 'trace', 'optic', 'fall')
    stats = {k: template[k] for k in keys if k in template}
    stats.update({k: v for k, v in overrides.items() if v is not None})
    return stats


def car_preview(car, anim=None, frame=0, **kw):
    v, f, c = convert.car_to_mesh(car, anim, frame)
    return preview.render(v, f, c, **kw)
