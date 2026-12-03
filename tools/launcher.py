"""Menu de Carnivores Ice Age con el aspecto del lanzador original (IceAge.exe, 2000).

Usa los mismos graficos de HUNTDAT\\MENU (pantalla principal, pantalla de caza con LOCATIONS /
ANIMALS / WEAPONS / EQUIPMENT, opciones, creditos y salir). La diferencia: el panel ANIMALS no esta
limitado a 10 criaturas. Lee HUNTDAT\\_RES.TXT y lista todas (AI 10..31), con scroll.

Abre el juego (v_soft.ren o v_d3d.ren) con los mismos parametros que el lanzador original
(prj=, reg=, din=, wep=, dtm=, flags) mas ext= para las criaturas a partir de la AI 20.
Se empaqueta como CarnivoresMenu.exe (tools\\build_launcher.ps1) y busca el juego subiendo
desde su propia ubicacion hasta encontrar la carpeta HUNTDAT.
"""
import os
import re
import struct
import subprocess
import sys
import tkinter as tk
from tkinter import messagebox

from PIL import Image, ImageTk

W, H = 800, 600
TEXT = '#9fcbe0'
TEXT_DIM = '#6f93a6'
TEXT_SEL = '#ffffff'
TEXT_HEAD = '#d8ecf6'
FONT = ('Segoe UI', 9)
FONT_B = ('Segoe UI', 10, 'bold')

# zonas pulsables (x0, x1, y0, y1) de los mapas M*_MAP.RAW del juego original
MAIN_BTN = {1: (22, 304, 214, 282), 2: (22, 304, 284, 352), 3: (22, 304, 354, 422),
            4: (22, 304, 424, 492), 5: (22, 304, 494, 562)}
HUNT_BTN = {1: (0, 68, 288, 322), 2: (70, 130, 288, 322), 3: (132, 200, 288, 322),
            5: (402, 600, 288, 322), 6: (602, 798, 288, 322), 7: (0, 106, 552, 590), 8: (684, 798, 552, 590)}
QUIT_BTN = {1: (270, 400, 344, 378), 2: (402, 528, 344, 378)}
OPT_BTN = {4: (0, 128, 550, 592)}

PANES = {'loc': (8, 195), 'ani': (207, 395), 'wep': (407, 595), 'equ': (607, 795)}
ROWS, ROW0, ROWH = 10, 374, 17.3


def find_game_dir():
    start = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, 'frozen', False) else __file__))
    d = start
    for _ in range(5):
        if os.path.isdir(os.path.join(d, 'HUNTDAT')):
            return d
        d = os.path.dirname(d)
    return None


def read_res(path):
    """Devuelve (criaturas, armas) de _RES.TXT: listas de dicts clave -> valor."""
    sections = {'characters': [], 'weapons': []}
    current = None
    block = None
    for line in open(path, 'r', errors='replace'):
        s = line.strip()
        if block is None:
            m = re.match(r'(\w+)\s*\{', s)
            if m and m.group(1) in sections:
                current = m.group(1)
            elif s.startswith('{') and current:
                block = {}
            elif s.startswith('}'):
                current = None
            continue
        if s.startswith('}'):
            sections[current].append(block)
            block = None
            continue
        if '=' in s:
            k, v = s.split('=', 1)
            block[k.strip().lower()] = v.strip().strip("'")
    return sections['characters'], sections['weapons']


def hit(table, x, y):
    for k, (x0, x1, y0, y1) in table.items():
        if x0 <= x <= x1 + 1 and y0 <= y <= y1 + 1:
            return k
    return None


class App(tk.Tk):
    def __init__(self, game):
        super().__init__()
        self.game = game
        self.menu = os.path.join(game, 'HUNTDAT', 'MENU')
        self.title('Carnivores Ice Age')
        self.resizable(False, False)
        ico = os.path.join(game, 'action.ico')
        if os.path.exists(ico):
            try:
                self.iconbitmap(ico)
            except tk.TclError:
                pass
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry('%dx%d+%d+%d' % (W, H, (sw - W) // 2, max(0, (sh - H) // 2 - 20)))
        self.canvas = tk.Canvas(self, width=W, height=H, highlightthickness=0, bg='black')
        self.canvas.pack()
        self.cache = {}
        self.keep = []
        self.screen = 'main'
        self.hover = None
        self.account, self.score = self.read_account()

        chars, weapons = read_res(os.path.join(game, 'HUNTDAT', '_RES.TXT'))
        self.species = sorted((c | {'ai': int(c['ai'])} for c in chars
                               if c.get('ai', '').isdigit() and 10 <= int(c['ai']) <= 31),
                              key=lambda c: c['ai'])
        self.weapons = weapons
        areas_dir = os.path.join(game, 'HUNTDAT', 'AREAS')
        self.areas = sorted(f[:-4] for f in os.listdir(areas_dir) if re.fullmatch(r'area\d+\.map', f, re.I))
        self.equip = [('Camouflage', 'CAMOFLAG.NFO', 1), ('Radar', 'RADAR.NFO', 2),
                      ('Cover scent', 'SCENT.NFO', 3), ('Double ammo', 'DOUBLE.NFO', 4)]

        # estado de la caza
        self.sel_area = 0
        self.sel_ani = {self.species[0]['ai']} if self.species else set()
        self.sel_wep = {0} if weapons else set()
        self.sel_equ = set()
        self.time = 1            # 0 amanecer, 1 dia, 2 noche
        self.tranq = False
        self.observ = False
        self.video = 'soft'
        self.scroll = 0
        self.info_item = None
        self.msg = ''

        self.canvas.bind('<Motion>', self.on_motion)
        self.canvas.bind('<Button-1>', self.on_click)
        self.canvas.bind('<MouseWheel>', self.on_wheel)
        self.bind('<Escape>', lambda e: self.go('main') if self.screen != 'main' else self.go('quit'))
        self.go('main')

    # ---------- recursos ----------
    def read_account(self):
        p = os.path.join(self.game, 'trophy00.sav')
        try:
            d = open(p, 'rb').read(140)
            name = d[:128].split(b'\0')[0].decode('latin-1')
            return (name or 'Hunter'), struct.unpack_from('<i', d, 132)[0]
        except OSError:
            return 'Hunter', 0

    def img(self, name):
        """Imagen de HUNTDAT\\MENU (nombre sin distinguir mayusculas) como PIL RGB."""
        if name not in self.cache:
            path = None
            for base in (self.menu, os.path.join(self.menu, 'PICS'), os.path.join(self.menu, 'EXTRA')):
                if os.path.isdir(base):
                    for f in os.listdir(base):
                        if f.lower() == name.lower():
                            path = os.path.join(base, f)
            if not path:
                return None
            im = Image.open(path).convert('RGBA')
            if im.getchannel('A').getextrema() == (0, 0):
                self.cache[name] = im.convert('RGB')    # 16-bit TGA with the attribute bit unused: opaque
            else:
                bg = Image.new('RGBA', im.size, (0, 0, 0, 255))
                bg.alpha_composite(im)
                self.cache[name] = bg.convert('RGB')
        return self.cache[name]

    def compose(self, off, on, lit, table):
        """Pantalla `off` con las zonas de `lit` tomadas de la imagen `on`."""
        key = (off, on, tuple(sorted(lit)))
        if key not in self.cache:
            im = self.img(off).copy()
            src = self.img(on)
            for k in lit:
                if k in table:
                    x0, x1, y0, y1 = table[k]
                    box = (x0, y0, min(W, x1 + 2), min(H, y1 + 2))
                    im.paste(src.crop(box), box[:2])
            self.cache[key] = im
        return self.cache[key]

    def photo(self, im):
        p = ImageTk.PhotoImage(im)
        self.keep.append(p)
        if len(self.keep) > 40:
            self.keep = self.keep[-20:]
        return p

    def text_of(self, *names):
        for n in names:
            p = os.path.join(self.menu, 'TXT', n)
            if os.path.exists(p):
                return open(p, 'r', errors='replace').read().strip('\r\n')
            p = os.path.join(self.menu, 'EXTRA', n)
            if os.path.exists(p):
                return open(p, 'r', errors='replace').read().strip('\r\n')
        return ''

    # ---------- pantallas ----------
    def go(self, screen):
        self.screen = screen
        self.hover = None
        self.info_item = None
        self.msg = ''
        self.draw()

    def draw(self):
        c = self.canvas
        c.delete('all')
        s = self.screen
        if s in ('main', 'quit'):
            lit = [self.hover] if (self.hover and s == 'main') else []
            bg = self.compose('Menum.TGA', 'Menum_on.TGA', lit, MAIN_BTN)
            c.create_image(0, 0, anchor='nw', image=self.photo(bg))
            c.create_text(78, 10, text=self.account, fill=TEXT_HEAD, font=FONT_B, anchor='w')
            c.create_text(470, 10, text=str(self.score), fill=TEXT_HEAD, font=FONT_B, anchor='w')
            if s == 'quit':
                q = self.compose('Menuq.TGA', 'Menuq_on.TGA', [self.hover] if self.hover else [], QUIT_BTN)
                c.create_image(0, 0, anchor='nw', image=self.photo(q))
        elif s == 'hunt':
            self.draw_hunt()
        elif s == 'options':
            self.draw_options()
        elif s == 'credits':
            c.create_image(0, 0, anchor='nw', image=self.photo(self.img('CREDITS.TGA')))

    def draw_hunt(self):
        c = self.canvas
        lit = {1 + self.time}
        if self.tranq:
            lit.add(5)
        if self.observ:
            lit.add(6)
        if self.hover in (7, 8):
            lit.add(self.hover)
        bg = self.compose('Menu2.TGA', 'Menu2_on.TGA', lit, HUNT_BTN)
        c.create_image(0, 0, anchor='nw', image=self.photo(bg))
        c.create_text(400, 49, text=self.account, fill=TEXT_HEAD, font=FONT_B)

        # paneles de lista
        self.draw_pane('loc', [(a.upper(), i == self.sel_area) for i, a in enumerate(self.areas)])
        names = [(s.get('name', '?'), s['ai'] in self.sel_ani) for s in self.species]
        self.draw_pane('ani', names, self.scroll)
        self.draw_pane('wep', [(w.get('name', '?'), i in self.sel_wep) for i, w in enumerate(self.weapons)])
        self.draw_pane('equ', [(e[0], i in self.sel_equ) for i, e in enumerate(self.equip)])
        if len(names) > ROWS:
            x1 = PANES['ani'][1]
            c.create_text(x1 - 8, ROW0 + 8, text='▲', fill=TEXT, font=('Segoe UI', 7))
            c.create_text(x1 - 8, ROW0 + ROWS * ROWH - 8, text='▼', fill=TEXT, font=('Segoe UI', 7))

        # vista e informacion
        item = self.info_item or ('area', self.sel_area)
        self.draw_view(item)
        if self.msg:
            c.create_text(600, 262, text=self.msg, fill='#ffd070', font=FONT_B)

    def draw_pane(self, key, rows, offset=0):
        c = self.canvas
        x0, x1 = PANES[key]
        for r in range(ROWS):
            i = r + offset
            if i >= len(rows):
                break
            name, on = rows[i]
            y = ROW0 + r * ROWH + ROWH / 2
            hov = (self.hover == (key, i))
            col = TEXT_SEL if on else (TEXT_HEAD if hov else TEXT)
            if on:
                c.create_rectangle(x0 + 3, y - 8, x1 - 3, y + 8, fill='#2d6a8c', outline='', stipple='gray50')
            c.create_text(x0 + 10, y, text=name, fill=col, font=FONT_B if on else FONT, anchor='w')

    def draw_view(self, item):
        c = self.canvas
        kind, i = item
        pic = txt = None
        if kind == 'area' and i < len(self.areas):
            n = re.sub(r'\D', '', self.areas[i]) or '1'
            pic, txt = 'Area%s.TGA' % n, self.text_of('AREA%s.TXT' % n)
        elif kind == 'ani':
            s = next((s for s in self.species if s['ai'] == i), None)
            if s:
                if s['ai'] < 20:
                    pic, txt = 'Dino%d.TGA' % (s['ai'] - 9), self.text_of('DINO%d.TXU' % (s['ai'] - 9))
                else:
                    stem = os.path.splitext(s.get('file', ''))[0].upper()
                    pic, txt = stem + '.TGA', self.text_of(stem + '.TXT')
                    if not self.img(pic):          # generated by make_menu_extras.py, numbered by slot
                        pic = 'Dino%d.TGA' % (s['ai'] - 9)
                txt += '\n\nHealth: %s    Score: %s' % (s.get('health', '?'), s.get('basescore', '?'))
        elif kind == 'wep':
            pic, txt = 'Weapon%d.TGA' % (i + 1), self.text_of('WEAPON%d.TXT' % (i + 1))
        elif kind == 'equ':
            pic, txt = 'Equip%d.TGA' % self.equip[i][2], self.text_of(self.equip[i][1])
        elif kind == 'time':
            txt = self.text_of('DAY%d.NFO' % (i + 1))
        elif kind == 'tranq':
            pic, txt = 'Equip5.TGA', self.text_of('TRANQ.NFO')
        elif kind == 'observ':
            txt = self.text_of('OBSERVE.NFO')
        im = self.img(pic) if pic else None
        if im:
            im = im.copy()
            im.thumbnail((355, 204))
            self.canvas.create_image(38 + (355 - im.width) // 2, 78 + (204 - im.height) // 2,
                                     anchor='nw', image=self.photo(im))
        if txt:
            lines = txt.replace('\r', '').split('\n')
            y = 92
            for n, line in enumerate(lines):
                self.canvas.create_text(424, y, text=line, fill=TEXT_HEAD if n == 0 else TEXT,
                                        font=FONT_B if n == 0 else FONT, anchor='w')
                y += 15

    def draw_options(self):
        c = self.canvas
        lit = [4] if self.hover == 4 else []
        bg = self.compose('OPT_OFF.TGA', 'OPT_ON.TGA', lit, OPT_BTN)
        c.create_image(0, 0, anchor='nw', image=self.photo(bg))
        for i, (key, name) in enumerate((('soft', 'Software (recomendado)'), ('d3d', 'Direct3D'))):
            y = 360 + i * 24
            on = self.video == key
            if on:
                c.create_rectangle(14, y - 10, 376, y + 10, fill='#8a5a2a', outline='', stipple='gray50')
            c.create_text(24, y, text=name, fill='#fff2d8' if on else '#e8c890', font=FONT_B if on else FONT,
                          anchor='w')
        c.create_text(24, 100, text='Los controles y el sonido se ajustan dentro del juego.',
                      fill='#e8c890', font=FONT, anchor='w')

    # ---------- eventos ----------
    def locate(self, x, y):
        """Que hay bajo el cursor: id de boton, (panel, fila), ('time', n)... o None."""
        s = self.screen
        if s == 'main':
            return hit(MAIN_BTN, x, y)
        if s == 'quit':
            return hit(QUIT_BTN, x, y)
        if s == 'options':
            if hit(OPT_BTN, x, y):
                return 4
            if 8 <= x <= 382 and 350 <= y <= 400:
                return ('vid', 0 if y < 372 else 1)
            return None
        if s == 'hunt':
            b = hit(HUNT_BTN, x, y)
            if b:
                return b
            if ROW0 <= y < ROW0 + ROWS * ROWH:
                r = int((y - ROW0) // ROWH)
                for key, (x0, x1) in PANES.items():
                    if x0 <= x <= x1:
                        return (key, r + (self.scroll if key == 'ani' else 0))
        return None

    def count(self, key):
        return {'loc': len(self.areas), 'ani': len(self.species), 'wep': len(self.weapons),
                'equ': len(self.equip)}[key]

    def on_motion(self, e):
        h = self.locate(e.x, e.y)
        if isinstance(h, tuple) and h[0] in PANES and h[1] >= self.count(h[0]):
            h = None
        if h != self.hover:
            self.hover = h
            item = None
            if self.screen == 'hunt' and h:
                if isinstance(h, tuple):
                    if h[0] == 'ani':
                        item = ('ani', self.species[h[1]]['ai'])
                    else:
                        item = ({'loc': 'area', 'wep': 'wep', 'equ': 'equ'}[h[0]], h[1])
                elif h in (1, 2, 3):
                    item = ('time', h - 1)
                elif h == 5:
                    item = ('tranq', 0)
                elif h == 6:
                    item = ('observ', 0)
            self.info_item = item
            self.draw()
        self.canvas.configure(cursor='hand2' if h is not None else '')

    def on_wheel(self, e):
        if self.screen == 'hunt' and len(self.species) > ROWS:
            self.scroll = max(0, min(len(self.species) - ROWS, self.scroll + (-1 if e.delta > 0 else 1)))
            self.draw()

    def on_click(self, e):
        h = self.locate(e.x, e.y)
        s = self.screen
        if s == 'main':
            if h == 1:
                self.go('hunt')
            elif h == 2:
                self.go('options')
            elif h == 3:
                self.launch(['prj=HUNTDAT\\AREAS\\trophy', 'reg=0'])
            elif h == 4:
                self.go('credits')
            elif h == 5:
                self.go('quit')
        elif s == 'quit':
            if h == 1:
                self.destroy()
            elif h == 2:
                self.go('main')
        elif s == 'credits':
            self.go('main')
        elif s == 'options':
            if h == 4:
                self.go('main')
            elif isinstance(h, tuple):
                self.video = ('soft', 'd3d')[h[1]]
                self.draw()
        elif s == 'hunt':
            self.click_hunt(h, e)

    def click_hunt(self, h, e):
        if h == 7:
            self.go('main')
        elif h == 8:
            self.start()
        elif h in (1, 2, 3):
            self.time = h - 1
        elif h == 5:
            self.tranq = not self.tranq
        elif h == 6:
            self.observ = not self.observ
        elif isinstance(h, tuple):
            key, i = h
            if i >= self.count(key):
                return
            if key == 'ani' and e.x > PANES['ani'][1] - 18 and len(self.species) > ROWS and i - self.scroll in (0, ROWS - 1):
                step = -1 if i == self.scroll else 1          # the arrows at the ends of the list
                self.scroll = max(0, min(len(self.species) - ROWS, self.scroll + step))
                return self.draw()
            if key == 'loc':
                self.sel_area = i
            elif key == 'ani':
                ai = self.species[i]['ai']
                self.sel_ani ^= {ai}
            elif key == 'wep':
                self.sel_wep ^= {i}
            elif key == 'equ':
                self.sel_equ ^= {i}
        self.msg = ''
        self.draw()

    # ---------- lanzar ----------
    def start(self):
        if not self.sel_ani and not self.observ:
            self.msg = 'Select at least one animal.'
            return self.draw()
        if not self.sel_wep and not self.observ:
            self.msg = 'Select at least one weapon.'
            return self.draw()
        din = ext = 0
        for ai in self.sel_ani:
            if ai < 20:
                din |= 1 << (ai - 10)
            else:
                ext |= 1 << (ai - 20)
        wep = sum(1 << i for i in self.sel_wep) | (1 << 30)    # 1<<30: carry only these, not the "extra" ones
        args = ['prj=HUNTDAT\\AREAS\\%s' % self.areas[self.sel_area], 'reg=0', 'din=%d' % din, 'ext=%d' % ext,
                'wep=%d' % wep, 'dtm=%d' % self.time]
        if self.tranq:
            args.append('-tranq')
        if self.observ:
            args.append('-observ')
        for i in self.sel_equ:
            args.append(('-camo', '-radar', '-scent', '-double')[i])
        self.launch(args)

    def launch(self, args):
        exe = os.path.join(self.game, 'v_%s.ren' % self.video)
        if not os.path.exists(exe):
            messagebox.showerror('Carnivores', 'No existe %s.\nCompila el proyecto con build.ps1.' % exe)
            return
        self.withdraw()
        try:
            subprocess.call([exe] + args, cwd=self.game)
        finally:
            self.account, self.score = self.read_account()
            self.deiconify()
            self.go('main')


def main():
    game = find_game_dir()
    if not game:
        messagebox.showerror('Carnivores', 'No encuentro la carpeta HUNTDAT. Deja este .exe dentro de la carpeta del juego.')
        return
    app = App(game)
    for a in sys.argv[1:]:          # --screen=hunt|options|credits|quit: abre esa pantalla (pruebas)
        if a.startswith('--screen='):
            app.go(a.split('=', 1)[1])
    app.mainloop()


if __name__ == '__main__':
    main()
