# Carnivores 2

Código fuente de **Carnivores 2** (Action Forms, 1999), el simulador de caza de dinosaurios, preparado para compilarse con Visual Studio 2019/2022. El proyecto original es de Visual C++ 6 (`C2.dsp`).

Novedades respecto al código original:
- **Peleas entre dinosaurios.** Los carnívoros cazan a los herbívoros, los herbívoros con defensas contraatacan y el resto huye.
- **Utahraptor**, un depredador nuevo generado a partir del modelo del Velociraptor.
- **Los dinosaurios vuelven a moverse.** En este código, `MoveCharacter` tenía un `return` de depuración que los dejaba quietos.
- **Script de compilación** para Visual Studio moderno, sin VC6.

> **Estado:** el juego compila y se probó en partida con los datos de **Carnivores Ice Age** (mismo motor): carga, arranca Direct3D a 640×480 en 16 bits, renderiza y el combate se activa. **Falta probarlo con los datos de Carnivores 2**, que no están en este repositorio (`HUNTDAT\` ni el lanzador con el menú). Consulta [Pendiente](#pendiente).

## Jugar en esta carpeta

Abre **`IceAge.exe`**, el único ejecutable de la carpeta. Es el lanzador: muestra la pantalla principal (menú, zona, animales, armas y opciones) y, al empezar la cacería, abre el renderer compilado de este proyecto, `v_d3d.ren` o `v_soft.ren` según la opción de vídeo elegida.

En este equipo, `HUNTDAT\` e `IceAge.exe` son **provisionalmente de Carnivores Ice Age** (copiados de `Downloads\Carnivores_Ice_Age_Win_Files_Mods_EN`), porque no hay ninguna copia de Carnivores 2; el lanzador de Carnivores 2 tampoco está en el código fuente. El motor de C2 carga esos datos, pero:
- Aparecen animales de Ice Age, que usan la IA de C2 con su mismo número (el rinoceronte caza como un Allosaurus, etc.).
- Hay fallos gráficos (objetos fuera de sitio, terreno a cuadros), porque los mapas de Ice Age no coinciden del todo con el formato de C2.
- No hay Utahraptor.

Para jugar a Carnivores 2 de verdad, sustituye `HUNTDAT\` por la de una instalación de Carnivores 2 y usa su lanzador. `HUNTDAT\`, `IceAge.exe` y `trophy*.sav` están en `.gitignore`.

## Construir todo desde cero

El repositorio contiene solo el **código fuente y las herramientas**. Incluye la carpeta de datos `HUNTDAT\` (con las criaturas añadidas), pero **no** ningún ejecutable: ni `IceAge.exe` (el lanzador original de Action Forms, que va en `.gitignore`: se toma de tu instalación de Carnivores Ice Age) ni los `.ren` compilados. **Atajo: haz doble clic en `start.bat`** (o ejecútalo desde una terminal). Hace todo lo de la tabla de abajo en orden: compila el juego, instala las librerías de Python, parchea el menú, genera las imágenes de las criaturas y pregunta si quieres generar también el Model Studio. `start.bat studio` genera el Studio sin preguntar y `start.bat play` abre el juego al terminar.

A mano, los pasos son estos, en una carpeta con una instalación de **Carnivores Ice Age** (la que tiene `IceAge.exe` y `HUNTDAT\`) donde se copia este repositorio:

| Qué | Comando | Resultado |
|---|---|---|
| Renderer del juego (con la IA, el Yeti, el Indominus, las barras de vida...) | `.\build.ps1` (Direct3D) y `.\build.ps1 -Renderer Soft` (software, el recomendado en Windows actual) | `v_d3d.ren` y `v_soft.ren` en la raíz |
| Menú original con scroll en HUNT (más de 10 criaturas) | `pip install capstone pefile keystone-engine` y después `python tools\patch_iceage.py IceAge.exe` | `IceAge.exe` parcheado; la copia original queda como `IceAge.orig.exe` |
| Imágenes y fichas de las criaturas añadidas en el menú | `python tools\make_menu_extras.py` | `HUNTDAT\MENU\PICS\Dino11..21.TGA` y `TXT\DINO11..21` |
| Carnivores Model Studio | `.\tools\build_studio.ps1` | `tools\TrellisStudio.exe` |

El motor no se genera como `.exe`: lo abre un menú, que ejecuta el `.ren`. Si está `IceAge.exe` (el lanzador original), `start.bat` lo parchea; si no, genera `CarnivoresMenu.exe`, un menú propio (`.\tools\build_launcher.ps1`). Los modelos de las criaturas de Carnivores 1/2 (`ALLO.CAR`, `TIREX.CAR`...) y sus entradas en `_RES.TXT` se copian a mano a `HUNTDAT\`; el Indominus Rex está en `models\Indominus_Rex\INDOMINU.CAR`.

## Si el juego no arranca

- **`Can't open resources file HUNTDAT\_res.txt`:** el renderer necesita la carpeta `HUNTDAT` a su lado. Lo busca en el directorio actual y, si no está, junto al propio `.ren`.
- **Modo de vídeo de 16 bits:** Windows 8/10/11 solo permite los modos de 16 bits de DirectDraw a los programas con la compatibilidad `DWM8And16BitMitigation`. Normalmente Windows la aplica solo; si no, el renderer la registra para sí mismo (en `HKCU\...\AppCompatFlags\Layers`) y se reinicia una vez automáticamente. Al lanzador `IceAge.exe` de esta carpeta ya se le registró.
- **El render Direct3D se ve mal:** prueba el renderer por software en las opciones de vídeo del lanzador. El Direct3D de 1999 (execute buffers) funciona mal en Windows actual.
- **Los errores quedan en `render.log`**, en la carpeta del juego.

## Requisitos

- Windows 10/11.
- **Visual Studio 2022** (o las Build Tools), con la carga de trabajo *Desarrollo para el escritorio con C++* y el Windows 10/11 SDK. También sirve VS 2019.
  ```powershell
  winget install --id Microsoft.VisualStudio.2022.BuildTools -e --override "--quiet --wait --add Microsoft.VisualStudio.Workload.VCTools --add Microsoft.VisualStudio.Component.Windows11SDK.22621 --includeRecommended"
  ```
- Una **instalación de Carnivores 2**, para jugar.
- *(Opcional)* **Python 3**, para generar el modelo del Utahraptor.

No hacen falta ni el antiguo DirectX SDK ni MFC: el Windows SDK actual trae las cabeceras y librerías de DirectDraw/Direct3D, y el script sustituye `afxres.h` por `winres.h`.

## Compilar

Con doble clic en `build.cmd`, o desde PowerShell:

```powershell
.\build.ps1                         # renderer Direct3D, Release
.\build.ps1 -Renderer Soft          # renderer por software
.\build.ps1 -DebugBuild             # sin optimizar y con símbolos (.pdb)
.\build.ps1 -Rebuild                # recompila todo desde cero
```

El resultado queda en la **raíz del proyecto**, junto al lanzador y a los DLL de audio que carga el juego (`A_DS3D.DLL`, `A_SOFT.DLL`…). No se genera ningún `.exe`: el juego se abre desde el lanzador.

| Archivo | Qué es |
|---|---|
| `v_d3d.ren` | Renderer Direct3D (lo abre el lanzador) |
| `v_soft.ren` | Renderer por software (lo abre el lanzador) |
| `v_d3d_debug.ren` | Compilación Debug (el lanzador no la usa; sirve para `-Run` o un depurador) |

- Los archivos intermedios (`.obj`, `.pdb`) quedan en `Build\`.
- El renderer lleva el runtime de C++ incluido (`/MT`): solo depende de DLL de Windows y funciona sin instalar el redistribuible de Visual C++.
- **3dfx Glide no está soportado:** necesita el SDK de Glide.

## Jugar

El juego lee `HUNTDAT\` desde su directorio de trabajo, así que tiene que ejecutarse desde la carpeta de una instalación de Carnivores 2. El script lo instala allí:

```powershell
.\build.ps1 -GameDir "C:\Juegos\Carnivores 2"
.\build.ps1 -GameDir "C:\Juegos\Carnivores 2" -Run -Map AREA1 -Dinos 1 -Weapons 1
```

Con `-GameDir` el script:
1. Copia `v_d3d.ren` a esa carpeta. El original se guarda una vez como `v_d3d.ren.orig`.
2. Genera `HUNTDAT\UTAH.CAR` si no existe (necesita Python).
3. Avisa si `HUNTDAT\_RES.TXT` todavía no define el Utahraptor (ver [Utahraptor](#utahraptor)).

Con `-Run` abre directamente una partida, sin menú (sin `-GameDir`, usa la raíz del proyecto). Estos son los parámetros que el lanzador pasa al renderer:

| Parámetro | Efecto |
|---|---|
| `prj=HUNTDAT\AREAS\<zona>` | Zona de caza |
| `din=<máscara>` | Especies de caza: 1 = Parasaurolophus, 2 = Ankylosaurus, 4 = Stegosaurus, 8 = Allosaurus, 16 = Chasmosaurus, 32 = Velociraptor, 64 = Spinosaurus, 128 = Ceratosaurus, 256 = T-Rex |
| `wep=<máscara>` | Armas disponibles |
| `dtm=<n>` | Momento del día (2 = noche) |
| `x=<celda>` `y=<celda>` | Punto de aterrizaje fijo |
| `-radar`, `-tranq`, `-double`, `-observ` | Radar, tranquilizante, munición doble, modo observador |

El juego escribe su log en `render.log`, incluidos los eventos de combate (`Combat: Allosaurus hunts a Parasaurolophus`).

## IA de los dinosaurios

Mientras dos dinosaurios pelean, [`Combat.cpp`](Combat.cpp) los controla en lugar de su IA normal:

| Rol | Especies | Comportamiento |
|---|---|---|
| Depredador | T-Rex, Spinosaurus, Ceratosaurus, Allosaurus, Utahraptor, Velociraptor | Elige la presa más vulnerable (débil, pequeña o herida), la **acecha andando** y carga al final; se come la presa y, con hambre, también los cadáveres cercanos. Los raptores **cazan en manada** |
| Defensor | Ankylosaurus, Stegosaurus, Chasmosaurus | Contraataca, carga contra depredadores cercanos y **defiende a su manada** |
| Presa | Parasaurolophus, Gallimimus, Moschops, Dimetrodon | Huye de todos los depredadores cercanos a la vez; **avisa a su manada**, y se cansa en persecuciones largas |

- Un depredador al acecho se detecta más tarde (según la vista de la presa). Una presa que sangra por un disparo del jugador atrae depredadores desde más lejos.
- El jugador siempre tiene prioridad: un dinosaurio que te detecta o que oye un disparo deja de pelear.
- Las peleas usan su propia vida, así que no cambia el daño de las armas. Los muertos en peleas no dan trofeo.
- Los voladores y el Brachiosaurus no participan.
- Las especies nuevas pelean como la especie de su `like`.

## Armas, habilidades y nave

### Armas (`_RES.TXT`)

Cada arma es un bloque de la sección `weapons`. El orden fija su número: las seis originales ocupan las teclas **1 a 6** y las siguientes las **7, 8, 9 y 0**. El máximo es **10** armas (los bloques de más se ignoran con un aviso en el log).

| Clave | Efecto |
|---|---|
| `name`, `file`, `pic` | Nombre, modelo `.CAR` en `HUNTDAT\WEAPONS\` e icono de munición `.TGA` |
| `power`, `prec`, `loud`, `rate`, `shots`, `reload`, `trace`, `optic`, `fall` | Estadísticas de las armas de fuego (daño, precisión, ruido, cadencia, munición, recarga, perdigones, mira, caída) |
| `extra = 1` | El arma se lleva siempre con el lanzador original, cuyo menú solo conoce las seis originales. `CarnivoresMenu.exe` las lista todas y solo lleva las seleccionadas. Sin esta clave, el arma solo entra si el lanzador la selecciona (`wep=`) |
| `type` | `'bullet'` (por defecto), `'grenade'`, `'knife'` o `'net'` |
| `speed` | Velocidad de lanzamiento (unidades/ms) |
| `radius` | Granada: radio de la explosión. Red: alcance para atrapar (unidades; 256 = una celda) |
| `fuse` | Granada: ms hasta explotar. Red: ms que sujeta al dinosaurio |
| `pscale` | Escala del modelo del objeto lanzado |

Los tipos lanzables ([`Projectiles.cpp`](Projectiles.cpp)) se trazan en cada fotograma contra el terreno, el escenario y los dinosaurios:

| Tipo | Comportamiento |
|---|---|
| `grenade` | Sale en arco, rebota y explota al acabar la mecha o al tocar un dinosaurio. Daña a todos los del radio (`power` en el centro, menos hacia el borde). **No daña al cazador** |
| `knife` | Hiere al dinosaurio que golpea (en la cabeza lo mata de golpe) o se clava 8 s en el suelo |
| `net` | Atrapa al dinosaurio que golpea, o al cazable más cercano dentro de `radius`. Forcejea en el sitio, sin atacar ni huir. Al acabar `fuse` cuenta como **capturado**: la nave lo recoge vivo y la puntuación se multiplica por 1,5. Solo atrapa especies cazables (IA 10 o más) |

El objeto lanzado se dibuja con el modelo del propio arma, escalado con `pscale`. Solo se ve en el renderer D3D; en el de software el lanzamiento funciona, pero no se dibuja. Las armas de ejemplo de `_RES.TXT` (Magnum, Frag Grenade, Throwing Knife y Capture Net) reutilizan modelos de otras armas: sustituye `file` por un `.CAR` propio.

### Habilidades del traje ([`Suit.cpp`](Suit.cpp))

Un modo a la vez; pulsar la misma tecla lo apaga. Todos gastan energía (0 a 100) mientras están activos, y sin ningún modo se recarga tras 1,2 s. Si se agota, el traje queda bloqueado hasta recuperar 25. La barra de energía sale bajo el texto de mensajes.

| Tecla | Modo | Efecto | Gasto |
|---|---|---|---|
| F1 | Armadura | Absorbe la mordida que mataría al cazador (no el ahogamiento ni la niebla mortal) | 30 por mordida y 3/s |
| F2 | Velocidad | Camina y corre ×1,8 | 14/s |
| F3 | Fuerza | Salto ×1,9 y daño de los disparos ×1,6 | 7/s |
| F4 | Invisibilidad | Los dinosaurios no te detectan; disparar la rompe | 11/s |

### Vida del cazador

La barra de vida (arriba a la derecha) se ve siempre. Una mordida ya no mata de golpe: quita entre el 25 % y el 65 % de la vida según la masa del dinosaurio (el Yeti y el T-Rex muerden más fuerte), da 2 s de margen, empuja al cazador hacia atrás y salpica sangre. La herida empieza a curarse a los 4 s y se recupera despacio (unos 100 s para llenar la barra). Si la mordida deja la vida a cero, el cazador muere. La armadura del traje (F1) absorbe la mordida entera antes de que quite vida. La barra también marca el aire bajo el agua, como siempre.

### Sangre y puntuación

Al morir, un dinosaurio suelta un chorro de sangre y sangra en el suelo durante unos 25 s. El cazador también sangra al morir. En `_RES.TXT`, `fixedscore = <n>` da `n` puntos fijos por matar o capturar esa especie, sin multiplicadores: el Yeti da 10000.

### Nave de recogida

La nave recoge **a todos los dinosaurios muertos**, sea cual sea la causa (disparo, pelea entre dinosaurios, explosión, cuchillo o tranquilizante), y a los capturados con red. Se llama una sola vez por cuerpo, y una red de seguridad en `AnimateShip()` encola cualquier muerto que no se haya avisado.

## Nuevos dinosaurios y armas con TRELLIS 2

**`tools\TrellisStudio.exe`** convierte una imagen en un dinosaurio o un arma jugable:

1. **Elegir imagen:** una foto o dibujo del animal o del arma, mejor de perfil y con fondo liso.
2. **Generar 3D con TRELLIS 2:** el modelo de Microsoft que pasa de imagen a 3D. Necesita Linux y una GPU de 24 GB, así que se usa a distancia: el Space oficial `microsoft/TRELLIS.2` de Hugging Face o tu propio servidor (`app.py` de TRELLIS 2 en una máquina Linux con GPU; pon su URL en "Servidor"). También puedes **importar un `.glb`** hecho en otro sitio.
3. **Convertir:** reduce el modelo a menos de 1.000 caras con textura de 256×256 y le da las **animaciones de la especie elegida** en "Se comporta como" (para un arma: las **manos y animaciones** del arma plantilla). Elige una especie con un cuerpo parecido (bípedo con bípedo, cuadrúpedo con cuadrúpedo). Si sale con la cabeza y la cola al revés, marca "Girar 180 grados".
4. **Guardar en el juego:** copia el `.CAR` en `HUNTDAT\` (o `HUNTDAT\WEAPONS\`) y añade la especie o el arma a `_RES.TXT`; la primera vez guarda el original como `_RES.TXT.orig`. La imagen, el `.glb` y el `.CAR` quedan también en `models\<nombre>\`.
5. **Probar en escenario:** abre una partida en la zona elegida, con tres ejemplares junto al cazador o con el arma nueva en la mano.

- **Token de Hugging Face:** sin cuenta, la cuota gratuita de GPU del Space se agota enseguida. Crea un token gratuito en <https://huggingface.co/settings/tokens> y pégalo en "Token HF" (o defínelo como variable de entorno `HF_TOKEN`).
- **Especies nuevas en `_RES.TXT`:** usan un número de IA propio a partir de 20 (del 10 al 19 son las del menú de caza) y dos claves nuevas: `like = <IA>` (se comporta y se anima como esa especie) y `wild = <n>` (cuántos aparecen libres en cada partida). Caben 64 especies y 10 armas en total.
- **Línea de comandos**, para automatizar: `tools\modelgen_cli.py` hace los mismos pasos (`python tools\modelgen_cli.py --help`).
- **Generar el `.exe`:** `tools\build_studio.ps1` (crea `tools\.venv` con las dependencias y empaqueta con PyInstaller).

## Spinosaurus

Modelo propio (AI 31) generado a partir de `TIREX.CAR` con `python tools\make_spinosaurus.py`: hocico largo, vela dorsal y otra piel. Usa las animaciones del T-Rex. Se elige en `CarnivoresMenu.exe`; el menú original parcheado no lo lista. 

## Obsidiana

Híbrido original (AI 30) generado desde `TIREX.CAR` con `python tools\make_obsidiana.py`: piel negra azulada, franjas ámbar y cresta de placas de hueso. Reemplaza en `_RES.TXT` al Indominus Rex y conserva su comportamiento. Es rival del Spinosaurus.

## Titan de Hierro

Criatura original (AI 32) generada desde `TIREX.CAR` con `python tools\make_titan.py`: cabeza enorme blindada, cuerpo ancho, remaches en el lomo, maza en la cola y piel gris con manchas de orin. Lenta y muy resistente. Es rival de la Obsidiana y del Spinosaurus.

El motor admite 64 especies: numeros de IA de 0 a 63 y 64 bloques de personajes en `_RES.TXT`. `CarnivoresMenu.exe` las lista todas; el menu original parcheado no llega a las nuevas.

## Utahraptor

Es un Velociraptor más grande y robusto, de piel gris azulada y voz más grave. Usa la IA del Velociraptor. Aparecen tres por partida como depredadores salvajes; no se puede elegir como presa en el menú de caza.

En Carnivores 2 las especies se definen en `HUNTDAT\_RES.TXT`, así que hay que añadirlo a la instalación:

1. Genera el modelo a partir de `VELO.CAR` (o usa `build.ps1 -GameDir`, que lo hace solo):
   ```powershell
   python tools\gen_utahraptor.py "C:\Juegos\Carnivores 2\HUNTDAT"
   ```
2. Añade su bloque como **último** personaje de la sección `characters` de `_RES.TXT`. El bloque está en [PLAN_DE_TRABAJO.md, sección 13.4](PLAN_DE_TRABAJO.md#134-utahraptor).

Sin esa entrada, el juego funciona igual que el original, sin Utahraptors.

## Estructura

| Ruta | Contenido |
|---|---|
| `Hunt2.cpp`, `Hunt.h` | Punto de entrada (`WinMain`), bucle principal y tipos globales |
| `Characters.cpp` | IA de cada especie y colocación de dinosaurios |
| `Combat.cpp` | Peleas entre dinosaurios |
| `Game.cpp` | Parámetros de línea de comandos, disparos, daño, trofeos y nave |
| `Projectiles.cpp` | Armas lanzables: granada, cuchillo y red |
| `Suit.cpp` | Habilidades del traje: armadura, velocidad, fuerza e invisibilidad |
| `Resources.cpp` | Carga de `_RES.TXT`, mapas, modelos `.CAR`, texturas y sonidos |
| `Interface.cpp` | Ventana de carga, textos y errores (`DoHalt`) |
| `renderd3d.cpp`, `RenderSoft.cpp` (+ `renderasm.cpp`), `Render3DFX.cpp` | Renderers; se elige uno con `_d3d`, `_soft` o `_3dfx` |
| `Audio_DLL.cpp` | Carga el driver de audio (`A_*.DLL`) |
| `Audio.cpp`, `Loading.cpp` | Fuentes que no forman parte de `C2.dsp` |
| `C2.dsp`, `C2.MAK` | Proyecto original de Visual C++ 6 |
| `build.ps1`, `build.cmd` | Compilación con Visual Studio moderno |
| `tools/` | Herramientas en Python: `.CAR`, Utahraptor y Model Studio (`studio.py`, `modelgen/`) |
| `models/` | Imagen, `.glb` y `.CAR` de cada modelo creado con el Model Studio |
| `PLAN_DE_TRABAJO.md` | Registro de cambios, decisiones técnicas y pendientes |

## Agregar dinosaurios a mano

1. Pon el modelo `.CAR` en `HUNTDAT\`. [`tools/carfile.py`](tools/carfile.py) lee y escribe el formato.
2. Añade su bloque al final de la sección `characters` de `_RES.TXT`, con `ai` a partir de 20, `like = <IA de una especie con las mismas animaciones>` y `wild = <n>`. No hace falta recompilar.
3. Si quieres que pelee distinto a su `like`, dale una entrada propia en `GetCombatInfoAI()` ([`Combat.cpp`](Combat.cpp)) con su número de IA.

## Pendiente

- Probar con los datos de Carnivores 2 las peleas, el Utahraptor y los modelos del Model Studio.
- Generar un modelo de principio a fin con el Space de TRELLIS 2: sin token, la cuota gratuita se agotó en la prueba.
- Comprobar que el lanzador original tolera una especie extra en `_RES.TXT`.
- Probar el renderer por software: su ensamblador en línea modifica `ebp` (aviso C4731) y podría fallar con el optimizador moderno.
- Con el tranquilizante, los dinosaurios muertos en peleas aparecen dormidos en vez de muertos.

- Probar en partida la nave para todos los muertos, las armas lanzables, la red y las habilidades del traje: no se han ejecutado, solo compilado. Los valores (energías, velocidades, daños) son estimaciones.
- Granada, cuchillo y red no tienen modelo propio y se dibujan con el del arma. Orientación y tamaño sin verificar.
- Con la armadura puesta, el dinosaurio que muerde repite su animación de matar sin efecto y puede volver a atacar.
- La captura con red no crea trofeo en la sala.
- Comprobar que el lanzador original tolera las armas extra de `_RES.TXT` (la clave `extra` y los bloques 7 a 10).

La lista completa está en [PLAN_DE_TRABAJO.md](PLAN_DE_TRABAJO.md#136-verificación-y-pendientes).
