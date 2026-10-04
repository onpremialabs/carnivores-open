"""Carnivores Model Studio: new dinosaurs and weapons from an image, with TRELLIS 2.

1. Elegir imagen      a picture of the animal or weapon (side view, plain background)
2. Generar 3D         TRELLIS 2 (Hugging Face Space or your own server) -> .glb
                      (or import a .glb made elsewhere)
3. Convertir          -> low-poly .CAR, animated like the chosen species / weapon
4. Guardar en el juego  HUNTDAT + _RES.TXT; models/<name>/ keeps image, .glb and .CAR
5. Probar en escenario  starts a hunt with the new model right next to the hunter

Packaged as TrellisStudio.exe with build_studio.ps1.
"""
import os
import queue
import sys
import threading
import traceback
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

HERE = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, 'frozen', False) else __file__))
sys.path.insert(0, HERE)

from modelgen import convert, glb, pipeline, preview, trellis  # noqa: E402
from modelgen.project import Project, find_project  # noqa: E402

VIEW = (360, 270)
BG = (32, 36, 44)


class Studio(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('Carnivores Model Studio - TRELLIS 2')
        self.geometry('1140x780')
        self.minsize(1000, 700)
        self.events = queue.Queue()
        self.busy = False
        self.project = None
        self.image_path = None
        self.glb_path = None
        self.source_view = None   # (vertices, faces, colors) of the TRELLIS mesh, simplified
        self.car = None
        self.template_car = None
        self.installed_index = None
        self.yaw = 0.7
        self.frame = 0
        self.playing = False

        self._build()
        root = find_project(HERE) or find_project(os.getcwd())
        if root:
            self.open_project(root)
        else:
            self.log('No encuentro la carpeta del juego: usa "Carpeta del juego...".')
        self.after(100, self._poll)

    # ------------------------------------------------------------------ layout
    def _build(self):
        top = ttk.Frame(self, padding=6)
        top.pack(fill='x')
        ttk.Button(top, text='Carpeta del juego...', command=self.choose_project).pack(side='left')
        self.project_label = ttk.Label(top, text='')
        self.project_label.pack(side='left', padx=8)
        self.kind = tk.StringVar(value='dino')
        ttk.Radiobutton(top, text='Dinosaurio', variable=self.kind, value='dino', command=self.kind_changed).pack(side='right')
        ttk.Radiobutton(top, text='Arma', variable=self.kind, value='weapon', command=self.kind_changed).pack(side='right', padx=8)
        ttk.Label(top, text='Crear:').pack(side='right')
        ttk.Button(top, text='Ver modelos del juego...', command=self.open_viewer).pack(side='right', padx=(0, 24))

        views = ttk.Frame(self, padding=(6, 0))
        views.pack(fill='x')
        self.canvases = {}
        for key, title in (('image', '1. Imagen'), ('source', '2. Modelo 3D de TRELLIS 2'), ('game', '3. Modelo para el juego')):
            box = ttk.LabelFrame(views, text=title, padding=4)
            box.pack(side='left', padx=4, expand=True, fill='both')
            c = tk.Canvas(box, width=VIEW[0], height=VIEW[1], bg='#20242c', highlightthickness=0)
            c.pack()
            self.canvases[key] = c
        view_ctl = ttk.Frame(self, padding=(10, 2))
        view_ctl.pack(fill='x')
        ttk.Label(view_ctl, text='Girar vista').pack(side='left')
        self.yaw_scale = ttk.Scale(view_ctl, from_=-3.14, to=3.14, value=self.yaw, command=self.yaw_changed, length=220)
        self.yaw_scale.pack(side='left', padx=6)
        ttk.Label(view_ctl, text='Animacion').pack(side='left', padx=(20, 4))
        self.anim = ttk.Combobox(view_ctl, state='readonly', width=24)
        self.anim.pack(side='left')
        self.anim.bind('<<ComboboxSelected>>', lambda e: self.draw_game())
        self.play_btn = ttk.Button(view_ctl, text='Reproducir', command=self.toggle_play)
        self.play_btn.pack(side='left', padx=6)

        body = ttk.Frame(self, padding=6)
        body.pack(fill='both', expand=True)
        left = ttk.Frame(body)
        left.pack(side='left', fill='y')

        # 1-2: image and generation
        gen = ttk.LabelFrame(left, text='Imagen y TRELLIS 2', padding=6)
        gen.pack(fill='x')
        ttk.Button(gen, text='1. Elegir imagen...', command=self.choose_image).grid(row=0, column=0, columnspan=2, sticky='we')
        ttk.Label(gen, text='Servidor').grid(row=1, column=0, sticky='w', pady=(6, 0))
        self.source = ttk.Combobox(gen, width=34, values=[trellis.DEFAULT_SOURCE, 'http://IP-de-tu-servidor:7860/'])
        self.source.set(trellis.DEFAULT_SOURCE)
        self.source.grid(row=1, column=1, sticky='we', pady=(6, 0))
        ttk.Label(gen, text='Token HF (opcional)').grid(row=2, column=0, sticky='w')
        self.token = ttk.Entry(gen, width=36, show='*')
        self.token.insert(0, os.environ.get('HF_TOKEN', ''))
        self.token.grid(row=2, column=1, sticky='we')
        ttk.Label(gen, text='Semilla').grid(row=3, column=0, sticky='w')
        self.seed = ttk.Spinbox(gen, from_=0, to=2147483647, width=12)
        self.seed.set(0)
        self.seed.grid(row=3, column=1, sticky='w')
        ttk.Button(gen, text='2. Generar 3D con TRELLIS 2', command=self.generate).grid(row=4, column=0, columnspan=2, sticky='we', pady=(6, 0))
        ttk.Button(gen, text='... o importar un .glb', command=self.import_glb).grid(row=5, column=0, columnspan=2, sticky='we')

        # 3: conversion
        conv = ttk.LabelFrame(left, text='Convertir para el juego', padding=6)
        conv.pack(fill='x', pady=6)
        ttk.Label(conv, text='Nombre').grid(row=0, column=0, sticky='w')
        self.name = ttk.Entry(conv, width=36)
        self.name.grid(row=0, column=1, sticky='we')
        self.template_label = ttk.Label(conv, text='Se comporta como')
        self.template_label.grid(row=1, column=0, sticky='w')
        self.template = ttk.Combobox(conv, state='readonly', width=34)
        self.template.grid(row=1, column=1, sticky='we')
        self.template.bind('<<ComboboxSelected>>', lambda e: self.template_changed())
        ttk.Label(conv, text='Tamano (%)').grid(row=2, column=0, sticky='w')
        self.size = ttk.Spinbox(conv, from_=20, to=400, increment=10, width=8)
        self.size.set(100)
        self.size.grid(row=2, column=1, sticky='w')
        self.turn = tk.BooleanVar(value=False)
        self.turn_check = ttk.Checkbutton(conv, text='Girar 180 grados (cabeza y cola al reves)', variable=self.turn)
        self.turn_check.grid(row=3, column=0, columnspan=2, sticky='w')
        ttk.Button(conv, text='3. Convertir', command=self.convert).grid(row=4, column=0, columnspan=2, sticky='we', pady=(6, 0))

        # Stats
        self.stats_box = ttk.LabelFrame(left, text='Datos de juego', padding=6)
        self.stats_box.pack(fill='x')
        self.stat_vars = {}

        # 4-5: install and test
        play = ttk.LabelFrame(left, text='Juego', padding=6)
        play.pack(fill='x', pady=6)
        ttk.Button(play, text='4. Guardar en el juego', command=self.install).grid(row=0, column=0, columnspan=2, sticky='we')
        ttk.Label(play, text='Escenario').grid(row=1, column=0, sticky='w', pady=(6, 0))
        self.area = ttk.Combobox(play, state='readonly', width=20)
        self.area.grid(row=1, column=1, sticky='we', pady=(6, 0))
        ttk.Label(play, text='Video').grid(row=2, column=0, sticky='w')
        self.renderer = ttk.Combobox(play, state='readonly', width=20)
        self.renderer.grid(row=2, column=1, sticky='we')
        ttk.Button(play, text='5. Probar en escenario', command=self.test).grid(row=3, column=0, columnspan=2, sticky='we', pady=(6, 0))

        logbox = ttk.LabelFrame(body, text='Registro', padding=4)
        logbox.pack(side='left', fill='both', expand=True, padx=(8, 0))
        self.log_text = tk.Text(logbox, height=10, wrap='word', bg='#15181d', fg='#d0d4da', relief='flat')
        self.log_text.pack(fill='both', expand=True)

        for c in self.canvases.values():
            self._blank(c)

    def _blank(self, canvas, text='(vacio)'):
        canvas.delete('all')
        canvas.create_text(VIEW[0] // 2, VIEW[1] // 2, text=text, fill='#7a8190')

    def _show(self, key, pil_image):
        img = ImageTk.PhotoImage(pil_image)
        c = self.canvases[key]
        c.delete('all')
        c.create_image(VIEW[0] // 2, VIEW[1] // 2, image=img)
        c.image = img  # keep a reference

    # ------------------------------------------------------------------ threads
    def log(self, msg):
        self.events.put(('log', msg))

    def _poll(self):
        try:
            while True:
                kind, data = self.events.get_nowait()
                if kind == 'log':
                    self.log_text.insert('end', data + '\n')
                    self.log_text.see('end')
                elif kind == 'call':
                    data()
        except queue.Empty:
            pass
        self.after(100, self._poll)

    def run_task(self, title, fn):
        if self.busy:
            messagebox.showinfo('Ocupado', 'Espera a que termine la tarea en curso.')
            return
        self.busy = True
        self.config(cursor='watch')

        def work():
            try:
                fn()
            except Exception as e:  # shown to the user, details in the log
                self.log('ERROR en %s: %s' % (title, e))
                self.log(traceback.format_exc())
                self.events.put(('call', lambda: messagebox.showerror(title, str(e))))
            finally:
                self.busy = False
                self.events.put(('call', lambda: self.config(cursor='')))
        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------------ project
    def choose_project(self):
        d = filedialog.askdirectory(title='Carpeta del juego (la que contiene HUNTDAT)')
        if d:
            self.open_project(d)

    def open_project(self, root):
        p = Project(root)
        if not os.path.exists(p.res_path):
            messagebox.showerror('Carpeta del juego', 'No encuentro %s' % p.res_path)
            return
        self.project = p
        self.project_label.config(text=p.root)
        self.area['values'] = p.areas()
        if p.areas():
            self.area.current(0)
        self.renderer['values'] = p.renderers()
        if p.renderers():
            self.renderer.current(0)
        self.kind_changed()
        self.log('Juego: %s (%d especies, %d armas)' % (p.root, len(p.species()), len(p.weapons())))

    def kind_changed(self):
        if not self.project:
            return
        if self.kind.get() == 'dino':
            self.templates = [s for s in self.project.species() if int(s.get('ai', 0)) >= 10 or s.get('like')]
            self.template['values'] = ['%s (IA %s)' % (s['name'], self.project.behaviour_ai(s)) for s in self.templates]
            self.template_label.config(text='Se comporta como')
            self.turn_check.state(['!disabled'])
        else:
            self.templates = self.project.weapons()
            self.template['values'] = [w['name'] for w in self.templates]
            self.template_label.config(text='Plantilla (manos)')
            self.turn_check.state(['disabled'])
        if self.templates:
            self.template.current(0)
        self.template_changed()

    def selected_template(self):
        i = self.template.current()
        return self.templates[i] if 0 <= i < len(self.templates) else None

    def template_changed(self):
        t = self.selected_template()
        for w in self.stats_box.winfo_children():
            w.destroy()
        self.stat_vars = {}
        if not t:
            return
        if self.kind.get() == 'dino':
            stats = pipeline.species_stats(t)
            fields = [('health', 'Vida (disparos)'), ('basescore', 'Puntos'), ('scale0', 'Escala base (1000 = 1x)'),
                      ('scaleA', 'Variacion de escala'), ('wild', 'Cuantos aparecen libres'),
                      ('smell', 'Olfato'), ('hear', 'Oido'), ('look', 'Vista')]
        else:
            stats = pipeline.weapon_stats(t)
            fields = [('power', 'Potencia'), ('prec', 'Precision'), ('loud', 'Ruido'), ('rate', 'Cadencia'),
                      ('shots', 'Balas'), ('reload', 'Recargas')]
        for r, (key, label) in enumerate(fields):
            ttk.Label(self.stats_box, text=label).grid(row=r // 2, column=(r % 2) * 2, sticky='w')
            v = tk.StringVar(value=str(stats.get(key, '')))
            ttk.Entry(self.stats_box, textvariable=v, width=8).grid(row=r // 2, column=(r % 2) * 2 + 1, sticky='w', padx=(2, 10))
            self.stat_vars[key] = v
        self.danger = bool(stats.get('danger'))
        self.car = None
        self._blank(self.canvases['game'])

    # ------------------------------------------------------------------ steps
    def choose_image(self):
        path = filedialog.askopenfilename(title='Imagen del dinosaurio o del arma',
                                          filetypes=[('Imagenes', '*.png *.jpg *.jpeg *.webp *.bmp'), ('Todos', '*.*')])
        if not path:
            return
        self.image_path = path
        img = Image.open(path).convert('RGB')
        img.thumbnail(VIEW)
        canvas_img = Image.new('RGB', VIEW, BG)
        canvas_img.paste(img, ((VIEW[0] - img.width) // 2, (VIEW[1] - img.height) // 2))
        self._show('image', canvas_img)
        if not self.name.get():
            self.name.insert(0, os.path.splitext(os.path.basename(path))[0][:24].replace('_', ' ').title())
        self.log('Imagen: %s' % path)

    def _require_name(self):
        name = self.name.get().strip()
        if not name:
            raise ValueError('Escribe un nombre para el modelo')
        if "'" in name:
            raise ValueError('El nombre no puede llevar comillas simples')
        return name

    def generate(self):
        if not self.project or not self.image_path:
            messagebox.showinfo('Generar 3D', 'Primero elige una imagen.')
            return
        name = self.name.get().strip() or 'Nuevo'
        source, token, seed = self.source.get().strip(), self.token.get().strip(), int(self.seed.get() or 0)

        def task():
            path = pipeline.image_to_glb(self.project, name, self.image_path, source=source, token=token,
                                         seed=seed, log=self.log)
            self._load_glb(path)
        self.run_task('Generar 3D', task)

    def import_glb(self):
        if not self.project:
            return
        path = filedialog.askopenfilename(title='Modelo .glb (por ejemplo, generado con TRELLIS 2)',
                                          filetypes=[('glTF binario', '*.glb')])
        if not path:
            return
        name = self.name.get().strip() or os.path.splitext(os.path.basename(path))[0]

        def task():
            self._load_glb(pipeline.import_glb(self.project, name, path))
        self.run_task('Importar .glb', task)

    def _load_glb(self, path):
        self.glb_path = path
        self.log('Cargando %s...' % path)
        mesh = glb.load_glb(path)
        self.log('Malla: %d vertices, %d caras' % (len(mesh.vertices), len(mesh.faces)))
        self.source_view = preview.preview_mesh(mesh)
        self.events.put(('call', self.draw_source))

    def convert(self):
        if not self.project or not self.glb_path:
            messagebox.showinfo('Convertir', 'Primero genera o importa un modelo 3D.')
            return
        t = self.selected_template()
        name = self._require_name()
        size = float(self.size.get() or 100) / 100.0
        kind = self.kind.get()
        turn = 2 if self.turn.get() else 0

        def task():
            if kind == 'dino':
                car = pipeline.build_dino(self.project, name, self.glb_path, t, size=size, turn=turn, log=self.log)
                tpl = pipeline.CarFile(self.project.template_path(t))
            else:
                car = pipeline.build_weapon(self.project, name, self.glb_path, t, size=size, log=self.log)
                tpl = pipeline.CarFile(self.project.weapon_template_path(t))
            self.car, self.template_car, self.installed_index = car, tpl, None
            self.events.put(('call', self.car_ready))
        self.run_task('Convertir', task)

    def car_ready(self):
        names = [a[0].split(b'\0')[0].decode('latin-1') for a in self.car.anims]
        self.anim['values'] = ['(pose de reposo)'] + names
        self.anim.current(1 if names else 0)
        self.frame = 0
        self.draw_game()

    def _stats(self):
        out = {}
        for k, v in self.stat_vars.items():
            val = v.get().strip()
            if val:
                float(val)  # validates numbers
                out[k] = val
        if self.kind.get() == 'dino':
            out['danger'] = self.danger
        return out

    def install(self):
        if self.car is None:
            messagebox.showinfo('Guardar', 'Primero convierte el modelo.')
            return
        name, t, kind = self._require_name(), self.selected_template(), self.kind.get()
        stats = self._stats()

        def task():
            if kind == 'dino':
                idx = pipeline.install_dino(self.project, name, self.car, t, stats)
                self.log('Guardado: especie n.%d "%s" en HUNTDAT y _RES.TXT (se comporta como %s).' % (idx, name, t['name']))
            else:
                idx = pipeline.install_weapon(self.project, name, self.car, t, stats)
                self.log('Guardado: arma n.%d "%s" en HUNTDAT\\WEAPONS y _RES.TXT.' % (idx, name))
            self.installed_index = (kind, idx)
            self.log('Imagen, .glb y .CAR quedan tambien en %s' % self.project.model_folder(name))
        self.run_task('Guardar en el juego', task)

    def test(self):
        if not self.installed_index:
            messagebox.showinfo('Probar', 'Primero guarda el modelo en el juego.')
            return
        kind, idx = self.installed_index
        area, ren = self.area.get(), self.renderer.get() or 'v_d3d.ren'
        try:
            if kind == 'dino':
                self.project.test(ren, area, species_index=idx)
                self.log('Partida de prueba en %s con 3 ejemplares junto al cazador.' % area)
            else:
                self.project.test(ren, area, weapon_index=idx)
                self.log('Partida de prueba en %s con la nueva arma.' % area)
            self.log('La pantalla cambia a pantalla completa; Esc y luego Y para salir.')
        except Exception as e:
            messagebox.showerror('Probar en escenario', str(e))

    def open_viewer(self):
        if not self.project:
            messagebox.showinfo('Modelos del juego', 'Primero elige la carpeta del juego.')
            return
        if getattr(self, 'viewer', None) is not None and self.viewer.winfo_exists():
            self.viewer.lift()
            self.viewer.refresh()
            return
        self.viewer = ModelViewer(self, self.project)

    # ------------------------------------------------------------------ previews
    def yaw_changed(self, value):
        self.yaw = float(value)
        self.draw_source()
        self.draw_game()

    def draw_source(self):
        if self.source_view:
            v, f, c = self.source_view
            self._show('source', preview.render(v, f, c, size=VIEW, yaw=self.yaw, background=BG))

    def draw_game(self):
        if self.car is None:
            return
        i = self.anim.current()
        anim = i - 1 if i > 0 else None
        self._show('game', pipeline.car_preview(self.car, anim, self.frame, size=VIEW, yaw=self.yaw, background=BG))

    def toggle_play(self):
        self.playing = not self.playing
        self.play_btn.config(text='Pausa' if self.playing else 'Reproducir')
        if self.playing:
            self._tick()

    def _tick(self):
        if not self.playing:
            return
        self.frame += 1
        self.draw_game()
        self.after(70, self._tick)


class ModelViewer(tk.Toplevel):
    """Browser for every dinosaur and weapon model of the game: pick one, rotate it, play its animations."""

    SIZE = (640, 440)

    def __init__(self, master, project):
        super().__init__(master)
        self.title('Modelos del juego')
        self.geometry('1000x600')
        self.project = project
        self.yaw = 0.7
        self.frame = 0
        self.playing = False
        self.car = None
        self.entries = []         # (label, path)
        self.cache = {}

        left = ttk.Frame(self, padding=6)
        left.pack(side='left', fill='y')
        ttk.Label(left, text='Dinosaurios y armas').pack(anchor='w')
        box = ttk.Frame(left)
        box.pack(fill='y', expand=True)
        self.list = tk.Listbox(box, width=34, height=28, exportselection=False)
        sb = ttk.Scrollbar(box, command=self.list.yview)
        self.list.config(yscrollcommand=sb.set)
        self.list.pack(side='left', fill='y', expand=True)
        sb.pack(side='left', fill='y')
        self.list.bind('<<ListboxSelect>>', lambda e: self.select())

        right = ttk.Frame(self, padding=6)
        right.pack(side='left', fill='both', expand=True)
        self.canvas = tk.Canvas(right, width=self.SIZE[0], height=self.SIZE[1], bg='#20242c', highlightthickness=0)
        self.canvas.pack()
        self.info = ttk.Label(right, text='', justify='left')
        self.info.pack(anchor='w', pady=4)
        ctl = ttk.Frame(right)
        ctl.pack(fill='x')
        ttk.Label(ctl, text='Girar').pack(side='left')
        self.scale = ttk.Scale(ctl, from_=-3.14, to=3.14, value=self.yaw, command=self._yaw, length=200)
        self.scale.pack(side='left', padx=6)
        ttk.Label(ctl, text='Animacion').pack(side='left', padx=(16, 4))
        self.anim = ttk.Combobox(ctl, state='readonly', width=22)
        self.anim.pack(side='left')
        self.anim.bind('<<ComboboxSelected>>', lambda e: self._anim_changed())
        self.play_btn = ttk.Button(ctl, text='Reproducir', command=self.toggle)
        self.play_btn.pack(side='left', padx=6)
        self.bind('<Destroy>', lambda e: setattr(self, 'playing', False) if e.widget is self else None)
        self.refresh()

    def refresh(self):
        """(Re)reads _RES.TXT so models saved from the Studio show up."""
        p = self.project
        self.entries = []
        for s in p.species():
            ai = int(s.get('ai', 0))
            kind = 'Ambiente' if ai < 10 else 'Cazable' if ai < 20 else 'Nueva'
            self.entries.append(('%s   [%s, IA %s]' % (s.get('name', '?'), kind, s.get('like') or ai), p.template_path(s)))
        for w in p.weapons():
            self.entries.append(('%s   [Arma]' % w.get('name', '?'), p.weapon_template_path(w)))
        self.list.delete(0, 'end')
        for label, path in self.entries:
            self.list.insert('end', label)
        if self.entries:
            self.list.selection_set(0)
            self.select()

    def select(self):
        sel = self.list.curselection()
        if not sel:
            return
        label, path = self.entries[sel[0]]
        try:
            if path not in self.cache:
                from carfile import CarFile
                self.cache[path] = CarFile(path)
            self.car = self.cache[path]
        except Exception as e:
            self.car = None
            self.canvas.delete('all')
            self.info.config(text='No se pudo abrir %s: %s' % (os.path.basename(path), e))
            return
        names = [a[0].split(b'\0')[0].decode('latin-1') for a in self.car.anims]
        self.anim['values'] = ['(pose de reposo)'] + names
        self.anim.current(1 if names else 0)
        self.frame = 0
        self.info.config(text='%s    %s    %d vertices, %d caras, %d animaciones' % (
            label.split('   [')[0], os.path.basename(path), self.car.vcount, self.car.fcount, len(self.car.anims)))
        self.draw()

    def _yaw(self, value):
        self.yaw = float(value)
        self.draw()

    def _anim_changed(self):
        self.frame = 0
        self.draw()

    def draw(self):
        if self.car is None:
            return
        i = self.anim.current()
        img = pipeline.car_preview(self.car, i - 1 if i > 0 else None, self.frame, size=self.SIZE, yaw=self.yaw,
                                   background=BG)
        self.photo = ImageTk.PhotoImage(img)
        self.canvas.delete('all')
        self.canvas.create_image(0, 0, anchor='nw', image=self.photo)

    def toggle(self):
        self.playing = not self.playing
        self.play_btn.config(text='Pausa' if self.playing else 'Reproducir')
        if self.playing:
            self._tick()

    def _tick(self):
        if not self.playing or not self.winfo_exists():
            return
        self.frame += 1
        self.draw()
        self.after(70, self._tick)


def selftest(out_path, glb_path=None):
    """TrellisStudio.exe --selftest OUT.txt [model.glb]: checks the packaged libraries
    and the game folder without opening the window (and converts glb_path, if given)."""
    lines = []
    try:
        import gradio_client, httpx, scipy, fast_simplification  # noqa: F401
        lines.append('imports: ok (gradio_client %s)' % gradio_client.__version__)
        root = find_project(HERE)
        lines.append('juego: %s' % root)
        p = Project(root)
        lines.append('especies: %d, armas: %d, zonas: %s' % (len(p.species()), len(p.weapons()), ', '.join(p.areas())))
        if glb_path:
            t = [s for s in p.species() if int(s.get('ai', 0)) >= 10][0]
            car = pipeline.build_dino(p, 'Selftest', glb_path, t, log=lines.append)
            lines.append('conversion: %d vertices, %d caras' % (car.vcount, car.fcount))
        lines.append('OK')
    except Exception:
        lines.append(traceback.format_exc())
    open(out_path, 'w', encoding='utf-8').write('\n'.join(lines) + '\n')


if __name__ == '__main__':
    if len(sys.argv) > 2 and sys.argv[1] == '--selftest':
        selftest(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
    else:
        Studio().mainloop()
