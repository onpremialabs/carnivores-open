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

No se genera un `.exe` del juego: el juego se abre con `IceAge.exe`, el lanzador original (parcheado con el comando de arriba), que ejecuta el `.ren`. Los modelos de las criaturas de Carnivores 1/2 (`ALLO.CAR`, `TIREX.CAR`...) y sus entradas en `_RES.TXT` se copian a mano a `HUNTDAT\`; el Indominus Rex está en `models\Indominus_Rex\INDOMINU.CAR`.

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

## Nuevos dinosaurios y armas con TRELLIS 2

**`tools\TrellisStudio.exe`** convierte una imagen en un dinosaurio o un arma jugable:

1. **Elegir imagen:** una foto o dibujo del animal o del arma, mejor de perfil y con fondo liso.
2. **Generar 3D con TRELLIS 2:** el modelo de Microsoft que pasa de imagen a 3D. Necesita Linux y una GPU de 24 GB, así que se usa a distancia: el Space oficial `microsoft/TRELLIS.2` de Hugging Face o tu propio servidor (`app.py` de TRELLIS 2 en una máquina Linux con GPU; pon su URL en "Servidor"). También puedes **importar un `.glb`** hecho en otro sitio.
3. **Convertir:** reduce el modelo a menos de 1.000 caras con textura de 256×256 y le da las **animaciones de la especie elegida** en "Se comporta como" (para un arma: las **manos y animaciones** del arma plantilla). Elige una especie con un cuerpo parecido (bípedo con bípedo, cuadrúpedo con cuadrúpedo). Si sale con la cabeza y la cola al revés, marca "Girar 180 grados".
4. **Guardar en el juego:** copia el `.CAR` en `HUNTDAT\` (o `HUNTDAT\WEAPONS\`) y añade la especie o el arma a `_RES.TXT`; la primera vez guarda el original como `_RES.TXT.orig`. La imagen, el `.glb` y el `.CAR` quedan también en `models\<nombre>\`.
5. **Probar en escenario:** abre una partida en la zona elegida, con tres ejemplares junto al cazador o con el arma nueva en la mano.

- **Token de Hugging Face:** sin cuenta, la cuota gratuita de GPU del Space se agota enseguida. Crea un token gratuito en <https://huggingface.co/settings/tokens> y pégalo en "Token HF" (o defínelo como variable de entorno `HF_TOKEN`).
- **Especies nuevas en `_RES.TXT`:** usan un número de IA propio a partir de 20 (del 10 al 19 son las del menú de caza) y dos claves nuevas: `like = <IA>` (se comporta y se anima como esa especie) y `wild = <n>` (cuántos aparecen libres en cada partida). Caben 32 especies y 8 armas en total.
- **Línea de comandos**, para automatizar: `tools\modelgen_cli.py` hace los mismos pasos (`python tools\modelgen_cli.py --help`).
- **Generar el `.exe`:** `tools\build_studio.ps1` (crea `tools\.venv` con las dependencias y empaqueta con PyInstaller).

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
| `Game.cpp` | Parámetros de línea de comandos, disparos, trofeos y nave |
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

La lista completa está en [PLAN_DE_TRABAJO.md](PLAN_DE_TRABAJO.md#136-verificación-y-pendientes).
