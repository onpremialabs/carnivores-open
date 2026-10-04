"""The game folder: species and weapons in HUNTDAT\\_RES.TXT, areas, test runs.

_RES.TXT is edited as text so the rest of the file keeps its layout. Blocks
are written without blank lines or comments: the engine's parser stops the
game on a block line without '='. The first edit keeps a copy as _RES.TXT.orig.
"""
import glob
import os
import re
import shutil
import subprocess

FIRST_NEW_AI = 20   # 10..19 are the hunt menu species (TargetDino bits)
LAST_AI = 31        # AI_to_CIndex has 32 entries


def find_project(start):
    """Folder with HUNTDAT and the renderers, searching upwards from start."""
    d = os.path.abspath(start)
    for _ in range(6):
        if os.path.isdir(os.path.join(d, 'HUNTDAT')) or os.path.exists(os.path.join(d, 'build.ps1')):
            return d
        d = os.path.dirname(d)
    return None


def _find(folder, name):
    """Case-insensitive file lookup (game data mixes upper and lower case)."""
    for f in os.listdir(folder) if os.path.isdir(folder) else []:
        if f.lower() == name.lower():
            return os.path.join(folder, f)
    return os.path.join(folder, name)


class Project:
    def __init__(self, root):
        self.root = os.path.abspath(root)
        self.huntdat = os.path.join(self.root, 'HUNTDAT')
        self.weapons_dir = os.path.join(self.huntdat, 'WEAPONS')
        self.res_path = _find(self.huntdat, '_RES.TXT')
        self.models_dir = os.path.join(self.root, 'models')

    # ------------------------------------------------------------ reading
    def _lines(self):
        return open(self.res_path, 'r', encoding='latin-1').read().splitlines()

    def _sections(self, lines):
        """{'weapons'|'characters': (open_line, close_line, [(start, end, {key: value})])}"""
        out, i = {}, 0
        while i < len(lines):
            low = lines[i].strip().lower()
            sect = 'weapons' if low.startswith('weapons') else 'characters' if low.startswith('characters') else None
            if sect and '{' in low:
                blocks, j = [], i + 1
                while j < len(lines) and '}' not in lines[j]:
                    if '{' in lines[j]:
                        start, values = j, {}
                        j += 1
                        while j < len(lines) and '}' not in lines[j]:
                            if '=' in lines[j]:
                                k, v = lines[j].split('=', 1)
                                values[k.strip()] = v.strip().strip("'")
                            j += 1
                        blocks.append((start, j, values))
                    j += 1
                out[sect] = (i, j, blocks)
                i = j
            i += 1
        return out

    def species(self):
        """Characters in _RES.TXT order (the index is the engine's CType)."""
        return [b[2] for b in self._sections(self._lines()).get('characters', (0, 0, []))[2]]

    def weapons(self):
        return [b[2] for b in self._sections(self._lines()).get('weapons', (0, 0, []))[2]]

    def areas(self):
        maps = glob.glob(os.path.join(self.huntdat, 'AREAS', '*.map')) + glob.glob(os.path.join(self.huntdat, 'AREAS', '*.MAP'))
        names = sorted({os.path.splitext(os.path.basename(m))[0] for m in maps}, key=str.lower)
        return [n for n in names if n.lower() != 'trophy']

    def renderers(self):
        return [r for r in ('v_d3d.ren', 'v_soft.ren') if os.path.exists(os.path.join(self.root, r))]

    def template_path(self, species):
        return _find(self.huntdat, species['file'])

    def weapon_template_path(self, weapon):
        return _find(self.weapons_dir, weapon['file'])

    def behaviour_ai(self, species):
        """The AI a species really uses (its "like" if it has one)."""
        return int(species.get('like') or species.get('ai') or 0)

    # ------------------------------------------------------------ writing
    def _write_block(self, section, block_lines, name):
        lines = self._lines()
        sect = self._sections(lines)
        if section not in sect:
            raise ValueError('_RES.TXT no tiene seccion "%s"' % section)
        orig = self.res_path + '.orig'
        if not os.path.exists(orig):
            shutil.copyfile(self.res_path, orig)

        _, close, blocks = sect[section]
        index = len(blocks)
        for n, (start, end, values) in enumerate(blocks):
            if values.get('name', '').lower() == name.lower():  # same name: replace it in place
                lines[start:end + 1] = block_lines
                index = n
                break
        else:
            lines[close:close] = block_lines
        open(self.res_path, 'w', encoding='latin-1', newline='\r\n').write('\n'.join(lines) + '\n')
        return index

    def free_ai(self, name):
        """AI number for a new species (keeps the one it had if it already exists)."""
        used = {}
        for s in self.species():
            used[int(s.get('ai', 0))] = s.get('name', '')
        for ai, n in used.items():
            if n.lower() == name.lower() and ai >= FIRST_NEW_AI:
                return ai
        for ai in range(FIRST_NEW_AI, LAST_AI + 1):
            if ai not in used:
                return ai
        raise ValueError('No quedan numeros de IA libres (20..31): borra alguna especie nueva de _RES.TXT')

    def add_species(self, name, car_file, like, stats):
        """Adds (or replaces) a species. Returns its index (CType, used by test=)."""
        if len(self.species()) >= 32 and name.lower() not in [s.get('name', '').lower() for s in self.species()]:
            raise ValueError('El motor admite como maximo 32 especies')
        ai = self.free_ai(name)
        block = ['{',
                 " name = '%s'" % name,
                 " file = '%s'" % car_file,
                 ' ai = %d' % ai,
                 ' like = %d' % like]
        for key in ('mass', 'length', 'radius', 'health', 'basescore', 'smell', 'hear', 'look',
                    'shipdelta', 'scale0', 'scaleA', 'wild'):
            if stats.get(key) not in (None, ''):
                block.append(' %s = %s' % (key, stats[key]))
        if stats.get('danger'):
            block.append(' danger = TRUE')
        block.append('}')
        return self._write_block('characters', block, name)

    def add_weapon(self, name, car_file, pic, stats):
        """Adds (or replaces) a weapon. Returns its index (bit in wep=)."""
        if len(self.weapons()) >= 8 and name.lower() not in [w.get('name', '').lower() for w in self.weapons()]:
            raise ValueError('El motor admite como maximo 8 armas')
        block = ['{', " name = '%s'" % name, " file = '%s'" % car_file, " pic = '%s'" % pic]
        for key in ('power', 'prec', 'loud', 'rate', 'shots', 'reload', 'trace', 'optic', 'fall'):
            if stats.get(key) not in (None, ''):
                block.append(' %s = %s' % (key, stats[key]))
        block.append('}')
        return self._write_block('weapons', block, name)

    def unique_file(self, folder, name, ext='.CAR'):
        """Short upper-case file name from the species name, not used by another model."""
        base = re.sub(r'[^A-Za-z0-9]', '', name).upper()[:8] or 'MODEL'
        return base + ext

    def model_folder(self, name):
        d = os.path.join(self.models_dir, re.sub(r'[^A-Za-z0-9_-]+', '_', name).strip('_') or 'model')
        os.makedirs(d, exist_ok=True)
        return d

    # ------------------------------------------------------------ testing
    def test(self, renderer='v_d3d.ren', area=None, species_index=None, weapon_index=None):
        """Starts a hunt without the menu, with the new species next to the hunter
        (test=<index>) or with only the new weapon (wep=<bit>)."""
        ren = os.path.join(self.root, renderer)
        if not os.path.exists(ren):
            raise FileNotFoundError('No existe %s: compila con build.ps1' % ren)
        area = area or (self.areas() or ['AREA1'])[0]
        n_weapons = max(1, len(self.weapons()))
        wep = (1 << weapon_index) if weapon_index is not None else (1 << n_weapons) - 1
        args = [ren, 'prj=HUNTDAT\\AREAS\\%s' % area, 'din=1', 'wep=%d' % wep]
        if species_index is not None:
            args.append('test=%d' % species_index)
        # Not through the shell: it does not run .ren files, CreateProcess does
        return subprocess.Popen(args, cwd=self.root)
