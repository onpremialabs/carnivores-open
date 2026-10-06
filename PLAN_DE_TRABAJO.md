# Plan de trabajo — OpenCarnivores

Registro de todos los cambios hechos al proyecto y de las decisiones de lógica y de código detrás de cada uno, junto con el trabajo pendiente.

- **Punto de partida:** commit `d72cfac` ("Restructure of solution and project directories...").
- **Fecha:** 2026-09-30.

## Índice

1. [Estado inicial del proyecto](#1-estado-inicial-del-proyecto)
2. [Entorno de compilación](#2-entorno-de-compilación)
3. [Elección del renderer](#3-elección-del-renderer)
4. [Correcciones de compilación](#4-correcciones-de-compilación)
5. [Correcciones de ejecución (crashes)](#5-correcciones-de-ejecución-crashes)
6. [Nuevo dinosaurio: Utahraptor](#6-nuevo-dinosaurio-utahraptor)
7. [Sistema de combate entre dinosaurios](#7-sistema-de-combate-entre-dinosaurios)
8. [Script de compilación](#8-script-de-compilación)
9. [Cómo ejecutar el juego](#9-cómo-ejecutar-el-juego)
10. [Pruebas realizadas](#10-pruebas-realizadas)
11. [Problemas conocidos y trabajo pendiente](#11-problemas-conocidos-y-trabajo-pendiente)
12. [Resumen de archivos tocados](#12-resumen-de-archivos-tocados)
13. [Port a Carnivores 2](#13-port-a-carnivores-2)

---

## 1. Estado inicial del proyecto

- Proyecto de Visual Studio en C++ (`OpenCarnivores.sln` y `Carnivores.vcxproj`), solo para Windows, con el toolset `v142` (VS 2019).
- Tiene cuatro renderers, que se eligen por configuración con defines: `_d3d` (Direct3D 7), `_d3d11`, `_opengl` y `_3dfx`.
- El código estaba **a medio refactorizar** y no compilaba en ninguna configuración:
  - Constantes duplicadas.
  - Nombres renombrados solo en parte (`pi` → `Math::pi`, `FULLSCREEN` → `g_FullScreen`).
  - Funciones borradas que se seguían usando.
  - Archivos nuevos incompletos (`AI.cpp`, `AIParasaur.cpp`).
- Los ejecutables antiguos de `Build/` eran de una versión anterior del código.

## 2. Entorno de compilación

| Componente | Decisión |
|---|---|
| Compilador | **Visual Studio 2022 Build Tools** (sin el IDE), instalado con `winget`. |
| Toolset | Se compila con **`v143`**, pasado por línea de comandos (`/p:PlatformToolset=v143`). **Decisión:** no se editó el `.vcxproj`, para que siga abriendo en VS 2019. El script elige `v142` si detecta VS 2019. |
| Windows SDK | 10.0.22621 / 10.0.26100. **Hallazgo clave:** el SDK moderno trae las cabeceras de DirectX 7 (`d3d.h`, `d3dtypes.h`, `d3dcaps.h`) y las librerías `ddraw.lib`, `dsound.lib` y `dxguid.lib`, así que **no hace falta el antiguo DirectX 7 SDK**. |
| Python 3 | Solo para las herramientas de `tools/` (biblioteca estándar, sin dependencias). |

Comando de instalación usado:

```powershell
winget install --id Microsoft.VisualStudio.2022.BuildTools -e --override "--quiet --wait --add Microsoft.VisualStudio.Workload.VCTools --add Microsoft.VisualStudio.Component.VC.v142.x86.x64 --add Microsoft.VisualStudio.Component.Windows11SDK.22621 --includeRecommended"
```

## 3. Elección del renderer

| Configuración | Estado | Decisión |
|---|---|---|
| `Release_D3D` / `Debug_D3D` (Direct3D 7) | Implementación completa (`RenderD3D7.cpp`, unos 105 KB) | **Es la que se usa.** |
| `Debug_D3D11` | Stubs vacíos: `DrawPicture`, `RenderModel`, `RenderCharacter`, `RenderShip`, `RenderSkyPlane`, etc. Aunque compilara, no mostraría menús ni dinosaurios. | Descartada por ahora. |
| `*_OGL` | El proyecto define `_opengl`, pero `RenderOGL.cpp` comprueba `_ogl`. | No compila tal como está. |
| Configuraciones x64 | No definen `WIN32` ni el renderer (`_d3d`, `_d3d11`, …). | Solo se soporta **x86**. |

## 4. Correcciones de compilación

Todas estas correcciones son **mínimas**: terminan la refactorización en la dirección que había elegido el autor, sin cambiar el comportamiento.

### 4.1 `Math::pi` definido tres veces — `Math.h`
- **Causa:** `Math::pi` estaba declarado como `float`, `double` y `long double` en el mismo namespace (error C2371).
- **Cambio:** se dejó solo `constexpr float pi`.
- **Por qué `float`:** todo el motor trabaja en `float`, y así estaba la línea original comentada.

### 4.2 `pi` sin calificar
- **Causa:** unos 150 usos de `pi` quedaron sin el prefijo `Math::` (error C2065). Los errores C2660 de "la función no acepta N argumentos" en `RenderD3D11.cpp` eran un efecto colateral de esto mismo.
- **Cambio:** se reemplazó `pi` por `Math::pi` en `Characters.cpp`, `Hunt.cpp`, `Render3DFX.cpp`, `RenderD3D7.cpp`, `RenderD3D11.cpp`, `RenderOGL.cpp` y `RenderSoft.cpp`.
- Se usó una expresión regular que no toca identificadores más largos ni usos que ya tenían `::`. También cambió algunas líneas comentadas, sin efecto en el código.

### 4.3 `min()`/`max()` contra las macros de `windows.h` — `Math.cpp`
- **Causa:** `g_RandomEngine.min()` y `.max()` chocaban con las macros `min`/`max` de `windows.h` (errores C2760/C3878).
- **Cambio:** se escribieron como `(g_RandomEngine.min)()` y `(g_RandomEngine.max)()`.
- **Por qué no `NOMINMAX`:** el resto del código usa esas macros (`max(0, x)`, `min(255, …)`), así que definir `NOMINMAX` rompería otros archivos.

### 4.4 `FULLSCREEN` → `g_FullScreen`
- **Archivos:** `RenderD3D7.cpp`, `RenderD3D11.cpp`, `RenderOGL.cpp`.
- **Causa:** la variable global se renombró a `g_FullScreen` (así se declara en `Hunt.h` y se usa en `Hunt.cpp`, `Game.cpp` e `Interface.cpp`), pero los renderers seguían usando el nombre viejo.
- **Cambio:** se usa el nombre nuevo.

### 4.5 Funciones de vectores borradas — `Math.cpp`
- **Causa:** `SubVectors`, `AddVectors` y `VectorLength` estaban declaradas en `Hunt.h` y se usaban en varios archivos, pero su definición había desaparecido (LNK2001/LNK2019).
- **Cambio:** se restauraron junto a `NormVector` y `MulVectorsScal`, con la semántica evidente (resta, suma y norma euclidiana).

### 4.6 IA nueva sin terminar — `Carnivores.vcxproj`
- **Causa:** `AI.cpp` y `AIParasaur.cpp` incluyen cabeceras que no existen (`Character.h`, `AIParasaur.hpp`) y usan `glm`. Son el inicio de una IA orientada a objetos que nadie llama todavía.
- **Cambio:** se marcaron `ExcludedFromBuild`, sin borrarlos, para que el autor pueda retomarlos.

## 5. Correcciones de ejecución (crashes)

El diagnóstico se hizo con el Visor de eventos de Windows (offset del fallo) y un archivo `.map` del enlazador (variable de entorno `LINK=/MAP:...`) para traducir el offset a una función. No se instaló ningún depurador.

### 5.1 Lectura fuera de límites en el menú — `Interface.cpp` (`ProcessMenu`)
- **Causa:** la posición del ratón (`p.x`, `p.y`) solo se limitaba por arriba (≤ 399). Con el cursor a la izquierda o por encima de la ventana, `MenuMap[p.y][p.x]` leía con índices negativos.
- **Cambio:** también se limita por abajo (`< 0` → `0`).

### 5.2 DirectDraw nunca se creaba — `RenderD3D7.cpp` (`Init3DHardware`)
- **Síntoma:** el juego se cerraba con un acceso inválido (`0xC0000005`) en `ShutDown3DHardware` (+0x44) al entrar al menú.
- **Causa:** `lpDD` (`IDirectDraw`) se usaba en todo el renderer, pero **ningún código lo creaba**. La inicialización se perdió en la refactorización. El log del ejecutable antiguo del autor todavía mostraba `==Init Direct Draw==` / `DirectDrawCreate: Ok` / `SetCooperativeLevel: Ok`.
- **Cambio:** `Init3DHardware()` vuelve a llamar a `DirectDrawCreate(NULL, &lpDD, NULL)` y a `SetCooperativeLevel(hwndMain, DDSCL_NORMAL)`, con los mismos mensajes de log que el original.
- **Decisiones:**
  - Se restauró en `Init3DHardware()` porque es el punto que el motor llama una sola vez al arrancar, tras crear la ventana y antes de cargar recursos. Coincide con el orden del log antiguo.
  - Se usa `DDSCL_NORMAL` porque es el modo que usa el propio `CreateDirect3D()` (el modo exclusivo está comentado en el código).

## 6. Nuevo dinosaurio: Utahraptor

### 6.1 Decisiones de diseño
- **Modelo derivado, no esculpido.** Crear un modelo nuevo con animaciones por vértice requiere un editor 3D. En su lugar, el modelo se **genera a partir del Velociraptor** (`VELO2.CAR`):
  - Conserva la malla, las 8 animaciones en el mismo orden y los sonidos.
  - Por eso **puede reutilizar la IA del Velociraptor** (`AnimateVelo`/`AnimateVeloDead`) sin cambios. Todas las IA seleccionan animaciones por índice.
- **Qué lo distingue:**

  | Aspecto | Cambio |
  |---|---|
  | Tamaño | `Scale0 = 1400`, `ScaleA = 400`, es decir 1,4–1,8 veces un Velociraptor |
  | Complexión | Malla un 25% más ancha (eje X), aplicada a la pose base y a cada fotograma |
  | Piel | Tonos marrones/naranjas → gris azulado, con más contraste en las rayas |
  | Voz | Sonidos remuestreados, un 30% más graves |
- **No es presa seleccionable en el menú.** El menú de caza tiene un tope fijo de 7 especies (`TargetDino` 0..6), y las presas se calculan como `CTYPE_PARA + TargetDino`. Hacerlo seleccionable exige cambiar el menú, sus imágenes y sus textos (ver pendientes).
- **Aparece como depredador salvaje:** 3 ejemplares en cada partida.
- Se le puede disparar y da trofeo, porque `CTYPE_UTAH > CTYPE_PARA` (mismo camino que el resto de dinosaurios cazables).

### 6.2 Formato `.CAR` (documentado en `tools/carfile.py`)

```
char[32] nombre; int32 AniCount, SfxCount, VCount, FCount, TextureSize
TFace[FCount]              64 bytes cada una
TPoint3d[VCount]           float x, y, z; int16 owner, hide
uint16 textura[TextureSize/2]   256 px de ancho, RGB555; 0 = transparente (color key)
AniCount x { char[32] nombre; int32 kps, frames; int16 xyz[frames][VCount][3] }
SfxCount x { char[32] nombre; int32 bytes; int16 pcm[bytes/2] }
int32 anifx[64]            sonido asociado a cada animación (-1 = ninguno)
```

`tools/carfile.py` lee y reescribe un `.CAR` **byte a byte idéntico** al original (verificado con `VELO2.CAR`).

### 6.3 Herramientas
- **`tools/carfile.py`:** lector/escritor de `.CAR`, más la exportación de la textura a PNG para previsualizarla.
- **`tools/gen_utahraptor.py`:** genera `huntdat/UTAH.CAR`. Es determinista: regenerarlo produce el mismo archivo. Detalles:
  - **Recoloreado:** solo afecta a los píxeles con matiz entre 12° y 70° y saturación > 0,15 (la piel). Así se conservan la boca roja y los dientes o garras claros.
  - **Transparencia:** el negro puro (`0`) se deja intacto porque es el color transparente. Un píxel que por redondeo daría `0` se fuerza a `1`, para que no se vuelva transparente por accidente.
  - **Escalado:** se limita a `int16` al escalar las animaciones.

### 6.4 Integración en el motor

| Archivo | Cambio |
|---|---|
| `Hunt.h` | `CTYPE_UTAH = 12` (antes de `CTYPE_MAX`). `DinoInfo` tiene capacidad para 16 tipos. |
| `Hunt.cpp` | `LoadCharacterInfo(ChInfo[CTYPE_UTAH], "huntdat/utah.car")` |
| `Game.cpp` | Estadísticas en `DinoInfo[CTYPE_UTAH]`: salud 5, puntuación 18, radio 320, sentidos 0.9/0.6/0.5, `DangerCall` |
| `Characters.cpp` (`AnimateCharacters`) | `case CTYPE_UTAH` → `AnimateVelo` / `AnimateVeloDead` |
| `Characters.cpp` (`PlaceCharacters`) | 3 Utahraptors, colocados con las mismas reglas que las especies principales (a más de 40 celdas del jugador y sin colisiones) |

## 7. Sistema de combate entre dinosaurios

### 7.1 Objetivo
Carnívoros contra herbívoros: los carnívoros cazan, algunos herbívoros se defienden y otros huyen.

### 7.2 Decisión de arquitectura
- **Problema:** las 10 IA originales (`Characters.cpp`) están escritas por especie y usan `PlayerX`/`PlayerZ` como única amenaza u objetivo. Modificar cada una para reconocer otros dinosaurios obligaría a tocar 10 funciones de unas 200 líneas.
- **Decisión:** un **controlador de combate genérico** en un archivo nuevo, [`Combat.cpp`](../Combat.cpp):
  - Mientras un dinosaurio pelea, `Combat_Animate()` **toma el control** en lugar de su IA.
  - Cuando termina la pelea, se lo **devuelve** a su IA sin tocarla.
  - El movimiento, el giro, la inclinación sobre el terreno y la gestión de animaciones replican lo que hacen las IA originales, usando las mismas funciones auxiliares (`LookForAWay`, `MoveCharacter`, `ThinkY_Beta_Gamma`, `ProcessPrevPhase`, `ActivateCharacterFx`).
- **Punto de integración:** una sola línea en `AnimateCharacters()`:
  ```cpp
  if (cref.Health && Combat_Animate(CurDino)) continue;
  ```

### 7.3 Roles y parámetros por especie (`GetCombatInfo`)
Los índices de animación y las velocidades se copiaron de las IA originales, para que el movimiento en combate se vea igual que el normal.

| Especie | Rol | CombatHP | Daño | Cadencia (ms) | Carrera | Animación de ataque | Animación de comer |
|---|---|---|---|---|---|---|---|
| Moschops | Presa | 3 | — | — | 0.6 | — | — |
| Gallimimus | Presa | 3 | — | — | 0.9 | — | — |
| Parasaurolophus | Presa | 6 | — | — | 1.6 | — | — |
| Pachycephalosaurus | Defensor | 8 | 1 | 1200 | 1.6 | — (carga) | — |
| Stegosaurus | Defensor | 14 | 2 | 1800 | 0.96 | — (carga) | — |
| Triceratops | Defensor | 16 | 3 | 1500 | 1.2 | — (carga) | — |
| Velociraptor | Depredador | 6 | 1 | 800 | 1.2 | salto (4) | 6 |
| Allosaurus | Depredador | 10 | 2 | 1000 | 1.2 | salto (4) | 6 |
| Utahraptor | Depredador | 12 | 2 | 900 | 1.2 | salto (4) | 6 |
| T-Rex | Depredador | 30 | 4 | 1400 | 2.49 | — | 9 |
| Dimorphodon, cazador | Sin rol | — | — | — | — | — | — |

- **El Dimorphodon queda fuera** porque vuela.
- **Los depredadores de piernas largas escalan su movimiento por `scale`**, igual que en sus IA (`ScaleMove`).

### 7.4 Reglas de comportamiento
1. **El jugador tiene prioridad.**
   - Si un dinosaurio tiene `State != 0` (detectó al jugador, oyó un disparo o está huyendo o persiguiéndolo), la pelea se suelta y actúa su IA normal.
   - Así el juego original no cambia: el cazador sigue siendo la mayor amenaza, y un disparo (`MakeNoise`) interrumpe las peleas cercanas.
2. **Búsqueda de rival** (cada 3–4 s en depredadores y cada 1–2 s en herbívoros):
   - **Depredador:** busca el herbívoro vivo más cercano a menos de 40 celdas. Los defensores cuentan como si estuvieran al doble de distancia, así que se prefieren las presas fáciles. El T-Rex no hace esa distinción.
   - **Defensor:** carga contra depredadores a menos de 12 celdas.
   - **Presa:** huye de depredadores a menos de 20 celdas.
   - Al empezar una caza se avisa al objetivo, que huye o se gira a pelear.
3. **Ataque:**
   - Hace falta estar a menos del alcance `(radioA + radioB) * 0.8 + 150` (radios de `DinoInfo` × escala), mirando al rival (menos de 0,8 rad) y con la cadencia cumplida.
   - Los raptores usan su animación de salto.
   - A menos del 60% del alcance, el atacante deja de avanzar pero sigue girando hacia el rival, para no atravesarlo.
4. **Contraataque:** un herbívoro golpeado que no estaba peleando se gira contra su atacante. Esto solo tiene efecto si es defensor, porque las presas no hacen daño.
5. **Resistencia de las presas:**
   - Una presa corre a toda velocidad 6 s. En los 12 s siguientes baja hasta el 35%.
   - **Motivo:** en la primera prueba nunca hubo capturas, porque el Parasaurolophus (1.6) es más rápido que el Allosaurus (1.2).
6. **Muerte:**
   - Cuando `CombatHP` llega a 0, se pone `Health = 0` y la IA de muerte de la especie reproduce la animación.
   - Si murió un ambiental (Moschops o Gallimimus), aparece otro (`Characters_AddSecondaryOne`), igual que cuando lo mata el jugador.
7. **Comer:**
   - El depredador que queda junto al cadáver pasa 15–30 s comiendo, con su animación de comer.
   - Después espera 60 s antes de volver a cazar.
8. **Fin de la pelea:**
   - Por distancia: más de 45 celdas.
   - Por agua: cualquiera de los dos entra en agua (las IA originales ya saben nadar y huir por el agua).
   - Si la persecución pasa de 45 s, el depredador se rinde y espera 30 s antes de volver a cazar.
   - Por heridas: un depredador con menos del 25% de `CombatHP` se retira.
   - Una presa que ya nadie persigue se calma a más de 20 celdas.
   - Un depredador con menos de la mitad de `CombatHP` no empieza cacerías. Recupera 1 punto cada 8 s.
9. **Al volver a la IA normal** (`EndCombat`):
   - Si el dinosaurio quedó en la animación de comer o de atacar, se pasa a caminar. Las IA originales nunca salen de `RAP_EAT` por sí solas: en el juego original esa animación significa que el jugador murió.
   - Se reinicia `State`/`AfraidTime` y se elige un nuevo destino al azar. Esto no se hace si el motivo fue el jugador, para no pisar la reacción de la IA.

### 7.5 Decisiones de datos
- **`CombatHP` separado de `Health`.**
  - `Health` es la resistencia a los disparos del jugador y tiene valores de otra escala: T-Rex 1024, casi todos los demás entre 2 y 8.
  - Usar un contador aparte mantiene intacto el equilibrio de armas y permite ajustar las peleas por separado.
- **Campos nuevos en `TCharacter` (`Hunt.h`):** `CombatTarget`, `CombatHP`, `CombatTime`, `AttackDelay`, `HuntDelay`, `FeedTime` y `RegenTime`.
  - Todos son `int` simples, porque `TCharacter` se copia con `memcpy` al eliminar personajes.
  - Se inicializan en `ResetCharacter()` → `Combat_ResetCharacter()`.
  - La primera cacería se retrasa entre 10 y 30 s, para que el jugador llegue a un mundo tranquilo.
- **Rivales guardados por índice:**
  - Coherente con el resto del motor (`ShipTask`, `DemoPoint`).
  - `RemoveCharacter()` (`Game.cpp`) desplaza el arreglo, así que llama a `Combat_OnCharacterRemoved(index)` para ajustar los índices.
  - Si el rival eliminado era justo el objetivo, se marca como fuera de rango y la pelea se cierra limpiamente en el siguiente fotograma (`EndCombat`).
- **Sin trofeos por muertes entre dinosaurios.** El trofeo solo se genera en el camino del disparo del jugador (`AddShipTask`), así que no hizo falta código extra.
- **Mensajes:**
  - Cada inicio de pelea y cada muerte se escriben en `carnivores.log` (`Combat: ...`).
  - Las muertes a menos de 60 celdas del jugador también aparecen en pantalla (`AddMessage`), en inglés como el resto de la interfaz.

## 8. Script de compilación

`build.ps1`, más `build.cmd` para usarlo con doble clic. Hace lo siguiente:

1. Localiza MSBuild con `vswhere` (VS 2019/2022 o Build Tools). Si no lo encuentra, muestra el comando de `winget` para instalarlo.
2. Elige el toolset: `v142` con VS 2019 y `v143` en los demás casos.
3. Regenera `huntdat/UTAH.CAR` con Python si falta.
4. Compila `OpenCarnivores.sln`. Por defecto usa `Release_D3D|x86`.
5. Opcionalmente, genera el paquete distribuible (`-Package`, ver 8.1).
6. Opcionalmente, lanza el juego: desde la raíz del repo, o desde el paquete si se usó `-Package`.

```powershell
.\build.ps1                                   # compilación incremental Release_D3D|x86
.\build.ps1 -Rebuild                          # desde cero
.\build.ps1 -Run                              # compilar y abrir el menú
.\build.ps1 -Run -Map area1 -Windowed         # compilar y entrar directo a una partida en ventana
.\build.ps1 -Configuration Debug_D3D          # otra configuración
.\build.ps1 -Package                          # compilar y generar el paquete distribuible (8.1)
```

### 8.1 Ejecutable distribuible (`-Package`)

**Problema:** el `.exe` que sale de `Build\` no se podía compartir, por dos motivos:
- Solo funcionaba ejecutándolo con la raíz del repo como directorio de trabajo, porque todas las rutas de datos son relativas (`huntdat/...`). Con doble clic en otra carpeta no encontraba nada.
- Depende del runtime de Visual C++ (`msvcp140.dll`, `vcruntime140.dll`), que no todos los PCs tienen instalado.

**Cambios:**
1. **`Hunt.cpp`, al inicio de `WinMain`/`main`, antes de `CreateLog()`:** si no hay una carpeta `huntdat` en el directorio actual, el juego cambia al directorio de su propio `.exe` (`GetModuleFileNameA` + `SetCurrentDirectoryA`).
   - Si `huntdat` sí está en el directorio actual, no cambia nada, así que el flujo de desarrollo (ejecutar desde la raíz del repo) sigue igual.
   - Va antes de `CreateLog()` para que `carnivores.log` y `trophy*.sav` se escriban en la carpeta del juego.
2. **`build.ps1 -Package`:** crea `dist\OpenCarnivores\` con:
   - El ejecutable.
   - Una copia completa de `huntdat\`.
   - `README.md`, `MANUAL.TXT` y `RELNOTES.TXT`.
   - `msvcp140.dll` y `vcruntime140.dll`, copiadas de `VC\Redist\MSVC\<versión>\x86\Microsoft.VC14x.CRT` de la instalación de Visual Studio.

   Después lo comprime en `dist\OpenCarnivores.zip` (unos 45 MB).

**Decisiones:**
- **Runtime junto al `.exe` en vez de enlazarlo estáticamente (`/MT`):**
  - No obliga a modificar el `.vcxproj` (el `RuntimeLibrary` va por configuración y no se puede cambiar desde la línea de comandos de MSBuild).
  - Es el método que Microsoft documenta como despliegue local de aplicaciones.
  - El resto de dependencias (UCRT `api-ms-win-crt-*`, `ddraw.dll`, `dsound.dll`) ya vienen con Windows 10/11. Se comprobó con `dumpbin /dependents`.
- **Solo Release:** las configuraciones Debug dependen del runtime de depuración, que no se puede redistribuir. El script avisa si se empaqueta una Debug.
- `dist\` es un artefacto de compilación y no debe versionarse (ver 11.4).

**Verificación:** el `.zip` se extrajo en una carpeta fuera del repo y el `.exe` se lanzó con otro directorio de trabajo (`%TEMP%`). Encontró `huntdat`, cargó los recursos, llegó al menú y escribió `carnivores.log` en su propia carpeta.

## 9. Cómo ejecutar el juego

- **Versión empaquetada:** abre `dist\OpenCarnivores\OpenCarnivores.exe` con doble clic, desde cualquier ubicación (ver 8.1).
- **Durante el desarrollo:** el ejecutable es `Build\Release_D3D\OpenCarnivores.exe` y hay que lanzarlo desde la **raíz del repo**, porque ahí está `huntdat/`. `build.ps1 -Run` ya lo hace así.

| Opción | Efecto |
|---|---|
| `prj=huntdat/areas/area1` | Entra directo a una partida en ese mapa, sin pasar por los menús (`area1` … `AREA6`). |
| `-nofullscreen` | Modo ventana. |
| `x=<celda>` / `y=<celda>` | Posición de aterrizaje fija. |

```powershell
Build\Release_D3D\OpenCarnivores.exe prj=huntdat/areas/area1 -nofullscreen
```

**Archivos que crea el juego:** `carnivores.log` (log de ejecución, incluye los eventos `Combat:`) y `trophy*.sav` (perfil y trofeos del jugador).

## 10. Pruebas realizadas

| Prueba | Resultado |
|---|---|
| Compilación `Release_D3D\|x86` (incremental y desde cero, también con `build.ps1`/`build.cmd`) | OK, sin errores |
| Paquete `-Package` extraído fuera del repo y abierto desde otro directorio de trabajo | OK: carga los recursos y llega al menú |
| Lectura y reescritura de `VELO2.CAR` con `carfile.py` | Idéntico byte a byte |
| Regeneración de `UTAH.CAR` | Idéntico al anterior (determinista) |
| Arranque y menú principal | OK, se ve la pantalla de registro |
| Entrada a partida (`prj=`), creación del dispositivo Direct3D | OK (`=== Direct3D started ===`) |
| Combate con los valores reales | Empiezan cacerías (`Allosaurus hunts a Parasaurolophus`), pero no hubo capturas antes de añadir la resistencia de las presas |
| Combate con **binarios de prueba temporales** (radio de caza de 400 celdas y primera cacería al segundo; en una variante, Triceratops como especie principal) | Utahraptor y Allosaurus matan Parasaurolophus. Triceratops mata a Allosaurus y a Utahraptor. Allosaurus mata a Triceratops. Ciclo de comer y volver a cazar sin fallos. Más de 3 minutos sin crashes. |

- Las modificaciones de prueba se revirtieron, y el ejecutable final se recompiló con los valores reales.
- **No se pudo verificar visualmente el combate**, por el problema de render en partida (ver 11.1).

## 11. Problemas conocidos y trabajo pendiente

Ordenado por prioridad.

### 11.1 Render 3D en partida roto (prioridad alta)
- **Síntoma:** en partida casi todo se ve negro, sin cielo, y los objetos tienen texturas corruptas (patrones magenta/verde).
- **Diagnóstico:** es un problema previo. El ejecutable original del autor (`Build/Release_D3D/Carnivores.exe`) muestra la pantalla **completamente verde**, así que el renderer D3D7 quedó a medias en la refactorización.
- **Pistas a revisar:**
  - Conversión de texturas RGB555 → RGB565: el dispositivo informa `PixelFormat RGB565`.
  - Coordenadas de textura de `TFace`: se pasaron de `int32` (0–256) a `float`, según el comentario en `Hunt.h`.
  - `RenderSkyPlane` y el orden de los estados de render.

### 11.2 Utahraptor seleccionable en el menú de caza
- Hay que cambiar el tope `6` del selector (`Interface.cpp:967-971`) y la regla especial de `TargetDino == 6` (T-Rex) en `Characters.cpp` e `Interface.cpp`.
- Hay que añadir sus imágenes y textos (`MUTAH.TGA`, `MUTAH_ON.TGA`, `UTAH.TXM`, `UTAH.TXU`).
- Se podrían generar recoloreando los del Velociraptor, con la misma técnica.

### 11.3 Otros problemas encontrados (no corregidos)
- El log se llena de `Audio restored.` en bucle, lo que apunta a un bug en `Audio.cpp`.
- Los sliders de vista/olfato/oído del menú leen `DinoInfo[TargetDino + 4]` (`Interface.cpp:826-828`), cuando debería ser `+ CTYPE_PARA` (5). Muestran los datos de otra especie.
- `huntdat/_RES.TXT` (configuración de dinosaurios estilo Carnivores 2) está a medio hacer y el motor no lo lee. Si se implementa, agregar dinosaurios dejaría de requerir recompilar.
- Renderer D3D11 incompleto, `_opengl`/`_ogl` desalineados y configuraciones x64 sin defines (ver sección 3).
- En `RenderD3D11.cpp`, `scd.Windowed = g_FullScreen` tiene la lógica invertida.
- `AI.cpp`/`AIParasaur.cpp` están excluidos del build, a la espera de terminarse.
- Aviso MSB8028: todas las configuraciones comparten el directorio intermedio `Build\<Configuración>\` con otros proyectos. Es inofensivo, pero conviene separar `IntDir` de `OutDir`.

### 11.4 Higiene del repositorio
- Hay artefactos de compilación versionados en `Build/`, como `*.tlog` y `FileListAbsolute.txt`, que cambian en cada build.
- Conviene añadir al `.gitignore`: `Build/`, `dist/`, `carnivores.log`, `trophy*.sav`, `*.map`.
- Ninguno de estos cambios está commiteado todavía.

## 12. Resumen de archivos tocados

| Archivo | Tipo | Motivo |
|---|---|---|
| `Math.h` | Modificado | 4.1 |
| `Math.cpp` | Modificado | 4.3, 4.5 |
| `Characters.cpp` | Modificado | 4.2; 6.4 (dispatch y spawn); 7 (gancho de combate y reset) |
| `Hunt.cpp` | Modificado | 4.2; 6.4 (carga del modelo); 8.1 (busca `huntdat` junto al `.exe`) |
| `Hunt.h` | Modificado | 6.4 (`CTYPE_UTAH`); 7 (campos de combate y prototipos) |
| `Game.cpp` | Modificado | 6.4 (estadísticas); 7 (`Combat_OnCharacterRemoved`) |
| `Interface.cpp` | Modificado | 5.1 |
| `RenderD3D7.cpp` | Modificado | 4.2, 4.4, 5.2 |
| `RenderD3D11.cpp`, `RenderOGL.cpp` | Modificados | 4.2, 4.4 |
| `Render3DFX.cpp`, `RenderSoft.cpp` | Modificados | 4.2 |
| `Carnivores.vcxproj`, `.filters` | Modificados | 4.6; alta de `Combat.cpp` |
| `Combat.cpp` | **Nuevo** | 7 |
| `huntdat/UTAH.CAR` | **Nuevo** (generado) | 6 |
| `tools/carfile.py`, `tools/gen_utahraptor.py` | **Nuevos** | 6.3 |
| `build.ps1`, `build.cmd` | **Nuevos** | 8 |
| `README.md`, `docs/PLAN_DE_TRABAJO.md` | **Nuevos** | Documentación |

## 13. Port a Carnivores 2

Las secciones 1 a 12 describen el trabajo en `C:\Proyectos\OpenCarnivores` (Carnivores 1). Esta sección registra cómo se llevaron el **Utahraptor** (6) y el **sistema de combate** (7) al código fuente original de Carnivores 2 (`carnivores_original/Carnivores 2`, proyecto de VC6 `C2.dsp`).

### 13.1 Qué no se portó y por qué
- **Correcciones de compilación y de crashes (4 y 5):** eran errores de la refactorización de OpenCarnivores (`Math::pi`, `g_FullScreen`, `lpDD` sin crear…). El código de C2 no tiene esa refactorización, así que no aplican.
- **Paquete distribuible (8.1):** C2 se compila como un renderer (`v_d3d.ren`) que se abre desde un menú externo, y ese menú no está en el código fuente. En vez de un paquete, el script instala el ejecutable en una copia del juego (13.7).

### 13.2 Diferencias con Carnivores 1 que condicionan el diseño
| Aspecto | Carnivores 1 (OpenCarnivores) | Carnivores 2 |
|---|---|---|
| Definición de especies | Constantes `CTYPE_*` y `DinoInfo` en código | `HUNTDAT\_RES.TXT`, leído por `ReadCharacters()` (`Resources.cpp`) |
| Identificador de especie | `CType` | Número de IA (`AI_*`); `AI_to_CIndex[ai]` da el índice en `DinoInfo` |
| Especies | 10 | Moschops, Gallimimus, Dimorphodon, Pteranodon, Dimetrodon, Brachiosaurus; Parasaurolophus, Ankylosaurus, Stegosaurus, Allosaurus, Chasmosaurus, Velociraptor, Spinosaurus, Ceratosaurus, T-Rex |
| Velocidad de movimiento | Solo los carnívoros escalan por `scale` | **Todas** las IA escalan por `scale` |

### 13.3 Corrección previa necesaria: `MoveCharacter` — `Characters.cpp`
- **Causa:** la función empezaba con un `return;` de depuración, así que **ningún dinosaurio se movía** (salvo por el deslizamiento de las IA). En la versión Ice Age ese `return` está comentado.
- **Cambio:** se comentó igual que en Ice Age. Sin esto el combate no puede funcionar.

### 13.4 Utahraptor
- **Decisión:** en C2 las especies son datos, así que el Utahraptor es **una entrada nueva en `_RES.TXT`** con su propio número de IA, `AI_UTAH = 20` (`Hunt.h`).
  - No se reutiliza `ai = 15` (Velociraptor): `ReadCharacters()` guarda un único índice por IA en `AI_to_CIndex`, y el Utahraptor sustituiría al Velociraptor en el menú de caza y en la colocación.
  - Se usa 20 y no 19 porque los bits 10..19 de `TargetDino` son las especies del menú de caza. Así **no es seleccionable** (igual que en C1) y `AddShipTask` le da la mitad de puntuación, como a cualquier especie no elegida.
- **IA:** `case AI_UTAH` → `AnimateVelo` / `AnimateVeloDead` en `AnimateCharacters()`. El modelo conserva las animaciones del Velociraptor en el mismo orden.
- **Aparición:** `PlaceCharacters()` coloca 3 Utahraptors con las reglas de las especies principales (a más de 40 celdas del jugador, sin colisiones). **Solo si `_RES.TXT` define la especie** (`DinoInfo[AI_to_CIndex[AI_UTAH]].AI == AI_UTAH`); sin la entrada, el juego se comporta como el original.
- **Modelo:** `tools/gen_utahraptor.py` genera `UTAH.CAR` a partir de `VELO.CAR`. El formato `.CAR` es el mismo que en C1 (verificado comparando `LoadCharacterInfo` de ambos). Como los datos del juego no están en el repo, recibe la carpeta `HUNTDAT` como argumento:
  ```powershell
  python tools/gen_utahraptor.py "C:\Juegos\Carnivores 2\HUNTDAT" --preview utah.png
  ```
- **Entrada de `_RES.TXT`:** se añade como **último** bloque de la sección `characters`. Tiene que ser el último porque `PlaceCharacters()` elige especies con `AI_to_CIndex[10] + rRand(6)` y supone que las primeras especies de caza son contiguas.
  ```
  {
  name = 'Utahraptor'
  file = 'UTAH.CAR'
  ai = 20
  mass = 0.5
  length = 6
  radius = 320
  health = 5
  basescore = 18
  smell = 0.9
  hear = 0.6
  look = 0.5
  scale0 = 1400
  scaleA = 400
  shipdelta = <el mismo valor que el Velociraptor>
  danger = TRUE
  }
  ```
  - El parser busca subcadenas (`strstr`) y detiene el juego si una línea del bloque no tiene `=`, así que no se pueden poner comentarios dentro del bloque.
  - `scale0`/`scaleA` buscan un animal 1,4–1,8 veces mayor que un Velociraptor de escala 1000. Si el Velociraptor de tu `_RES.TXT` usa otra escala, conviene usar la suya multiplicada por 1,4.

### 13.5 Sistema de combate
Mismo diseño y reglas que la sección 7: `Combat.cpp` nuevo, un solo gancho en `AnimateCharacters()`, `CombatHP` separado de `Health` y prioridad para el jugador. Cambios de la adaptación:
- **Roles por número de IA** en vez de por `CType`, porque en C2 el `CType` depende del orden de `_RES.TXT`.
- **Escrito para VC6:** sin `constexpr`, `std::`, `enum class` ni inicializadores con llaves, con el estilo del resto del código.
- **Registro:** los eventos `Combat: ...` van a `render.log` con `PrintLog`, que es el log del renderer de C2.
- **Todas las especies escalan su movimiento por `scale`**, igual que sus IA en C2.
- **Integración:** `ResetCharacter()` → `Combat_ResetCharacter()`; `RemoveCharacter()` (`Game.cpp`) → `Combat_OnCharacterRemoved()`; `Combat.cpp` añadido a `C2.dsp` y `C2.MAK`.

| Especie (IA) | Rol | CombatHP | Daño | Cadencia (ms) | Carrera | Correr/Andar | Ataque | Comer |
|---|---|---|---|---|---|---|---|---|
| Moschops (1) | Presa | 3 | — | — | 0.6 | 0/1 | — | — |
| Gallimimus (2) | Presa | 3 | — | — | 0.9 | 0/1 | — | — |
| Dimetrodon (5) | Presa | 4 | — | — | 0.6 | 1/0 | — | — |
| Parasaurolophus (10) | Presa | 6 | — | — | 1.6 | 1/0 | — | — |
| Ankylosaurus (11) | Defensor | 18 | 3 | 1800 | 0.75 | 0/1 | — | — |
| Stegosaurus (12) | Defensor | 14 | 2 | 1800 | 0.96 | 0/1 | — | — |
| Chasmosaurus (14) | Defensor | 16 | 3 | 1500 | 1.2 | 0/1 | — | — |
| Allosaurus (13) | Depredador | 10 | 2 | 1000 | 1.2 | 0/1 | salto (4) | 6 |
| Velociraptor (15) | Depredador | 6 | 1 | 800 | 1.2 | 0/1 | salto (4) | 6 |
| Utahraptor (20) | Depredador | 12 | 2 | 900 | 1.2 | 0/1 | salto (4) | 6 |
| Spinosaurus (16) | Depredador | 22 | 3 | 1200 | 1.6 | 0/1 | salto (5) | 7 |
| Ceratosaurus (17) | Depredador | 16 | 3 | 1100 | 2.2 | 1/0 | — | 7 |
| T-Rex (18) | Depredador | 30 | 4 | 1400 | 2.49 | 0/1 | — | 9 |
| Dimorphodon, Pteranodon, Brachiosaurus, cazador | Sin rol | — | — | — | — | — | — | — |

- Los índices de animación, las velocidades y los parámetros de `ThinkY_Beta_Gamma` se copiaron de cada IA (`AnimateMosh`, `AnimateTric` para el Chasmosaurus, `AnimateRaptor` para el Allosaurus, etc.).
- Ankylosaurus, Dimetrodon, Spinosaurus y Ceratosaurus no existían en C1. Sus valores de combate son una primera propuesta, a ajustar jugando.
- Los voladores quedan fuera, igual que en C1. El Brachiosaurus también, porque vive en el agua y su IA (`AnimateBrahi`) no tiene muerte.

### 13.6 Verificación y pendientes
| Prueba | Resultado |
|---|---|
| Compilación de `Combat.cpp`, `Characters.cpp` y `Game.cpp` con VS 2022 (`cl`, `_d3d`, `/Zc:forScope- /permissive`) | OK, sin errores ni avisos nuevos |
| Compilación y enlace de todo el renderer D3D (`v_d3d.ren`) con VS 2022 | OK, sin símbolos sin resolver (sin `resource.rc`, que necesita `afxres.h` de MFC) |
| `gen_utahraptor.py` con `VELO2.CAR` de C1 | Genera el mismo `UTAH.CAR` que OpenCarnivores; `carfile.py` reescribe el original byte a byte |
| **Partida real** | **No probada:** los datos de Carnivores 2 (`HUNTDAT`, `_RES.TXT`, mapas) y el lanzador no están en este equipo |

Pendiente:
- Conseguir una instalación de Carnivores 2, generar `UTAH.CAR`, añadir la entrada de `_RES.TXT` y probar en partida: cacerías, muertes, comer y volver a cazar, y que el Utahraptor aparece y ataca.
- Comprobar que el **lanzador** (menú externo, no incluido en el código fuente) tolera una especie extra en `_RES.TXT` y no la muestra como presa.
- Comprobar con el `VELO.CAR` de C2 que el recoloreado (matices 12°–70°) acierta con su piel; si no, ajustar el rango en `gen_utahraptor.py`.
- Con el tranquilizante (`Tranq`), las IA de muerte ponen la animación de dormir también a los dinosaurios muertos en combate. Es solo visual.
- Probar en partida el renderer por software (`v_soft`). Compila, pero su ensamblador en línea modifica `ebp` (aviso C4731) y con el optimizador moderno podría fallar.

### 13.7 Script de compilación
`build.ps1`, más `build.cmd` para usarlo con doble clic.
- **Por qué no MSBuild:** el proyecto es de VC6 (`C2.dsp`) y MSBuild no lo abre. El script localiza Visual Studio con `vswhere`, carga `vcvars32.bat` y llama a `cl`, `rc` y `link` con los defines de `C2.dsp`.
- **Opciones para compilar código de VC6 con un compilador moderno:**
  - `/Zc:forScope-`: el código reutiliza variables declaradas en un `for`.
  - `/permissive`: acepta literales de cadena pasados como `LPSTR`.
  - `NO_STRICT`: los handles de GDI sin tipos estrictos, como en VC6 (`HBITMAP h = SelectObject(...)`).
  - `resource.rc` incluye `afxres.h` (MFC). El script genera un `afxres.h` que incluye `winres.h` del Windows SDK, así que no hace falta instalar MFC.
- **Runtime estático (`/MT`):** el ejecutable solo depende de DLL de Windows (`KERNEL32`, `USER32`, `GDI32`, `WINMM`, `DDRAW`; verificado con `dumpbin /dependents`). No necesita el redistribuible de Visual C++.
- **Salida centralizada en la raíz del proyecto:** `v_d3d.exe` (o `v_soft.exe`) y una copia `v_d3d.ren`, el nombre que busca el lanzador. Es el mismo ejecutable: acepta los parámetros del lanzador (`prj=`, `din=`, `wep=`, `dtm=`, `x=`, `y=`, `-radar`, `-tranq`…).
  - Va a la raíz porque ahí están los DLL de audio que carga `Audio_DLL.cpp` (`A_DS3D.DLL`, `A_SOFT.DLL`…) y porque `a.bat` ya espera `v_d3d.exe` en esa carpeta.
  - Debug se llama `v_d3d_debug.exe` (sin `.ren`), para no pisar el Release.
  - Los `.obj` y el `.pdb` quedan en `Build\<Renderer>_<Release|Debug>\`.
  - Los ejecutables de la raíz y `Build/` están en `.gitignore`.
  - Con `-GameDir` se instala con los nombres del lanzador (`v_d3d.exe`/`v_d3d.ren`), también si es una compilación Debug.
- **Compilación incremental:** recompila un `.cpp` si cambió él, o si cambiaron `Hunt.h`, `Audio.h`, `resource.h`, `renderasm.cpp` o el propio `build.ps1` (que contiene las opciones).
- **3DFX no está soportado:** necesita el SDK de Glide.

```powershell
.\build.ps1                                   # v_d3d.exe y v_d3d.ren en la raíz, Release
.\build.ps1 -Renderer Soft                    # v_soft
.\build.ps1 -DebugBuild -Rebuild              # sin optimizar, con .pdb, desde cero
.\build.ps1 -GameDir "C:\Juegos\Carnivores 2" # copia el exe/ren al juego (originales como *.orig) y genera UTAH.CAR
.\build.ps1 -GameDir "C:\Juegos\Carnivores 2" -Run -Map AREA1 -Dinos 1 -Weapons 1
```
- `-Dinos` y `-Weapons` son las máscaras de bits de `din=` y `wep=`. `din=` se multiplica por 1024, así que 1 = Parasaurolophus, 2 = Ankylosaurus, 4 = Stegosaurus…
- Con `-GameDir`, el script avisa si `_RES.TXT` no define el Utahraptor. No lo modifica, porque la entrada necesita el `shipdelta` del Velociraptor de esa instalación.

| Prueba | Resultado |
|---|---|
| `v_d3d` Release y Debug, `v_soft` Release, desde cero | OK |
| Segunda ejecución sin cambios / tras tocar un `.cpp` | No recompila / recompila solo ese archivo |
| `-GameDir` contra una carpeta de juego simulada | Copia exe y ren, guarda `v_d3d.ren.orig`, genera `UTAH.CAR` y avisa de la entrada que falta |
| `-Run` | No probado: no hay datos de Carnivores 2 en este equipo |

### 13.8 Correcciones de ejecución (primera prueba del `.exe`)
El `.exe` se cerraba nada más abrirlo. El diagnóstico se hizo con un depurador mínimo en Python (API de depuración de Windows con `ctypes`: captura la excepción y recorre la pila con `ebp`) y el `.map` del enlazador. Las pruebas en partida se hicieron con los datos de **Carnivores Ice Age** (mismo motor), en una copia fuera del repo.

| # | Síntoma | Causa | Cambio |
|---|---|---|---|
| 1 | Acceso inválido en la dirección 0 al arrancar sin `HUNTDAT` | `DoHalt()` llama a `AudioStop()` antes de que se cargue el driver de audio: puntero a función nulo. El mensaje de error nunca llegaba a verse | `Audio_DLL.cpp`: `AudioStop` comprueba el puntero; `Audio_Shutdown` lo anula al liberar el DLL |
| 2 | Hay que ejecutarlo desde la carpeta del juego | Las rutas de datos son relativas | `Hunt2.cpp`: si no hay `HUNTDAT` en el directorio actual, se cambia a la carpeta del `.exe` (como OpenCarnivores, 8.1). `Resources.cpp`: el error de `_res.txt` explica qué hacer |
| 3 | `Can't find procedure Audio_UploadGeometry address.` | `A_SOFT.DLL` (driver de sonido por software) no exporta esa función; solo existe en los drivers 3D | `Audio_DLL.cpp`: la función es opcional y no se llama si falta |
| 4 | `Error setting display mode` (`E_NOTIMPL`) | Windows 8+ solo ofrece modos de 16 bits de DirectDraw a programas con la compatibilidad `DWM8And16BitMitigation`. 32 bits sí funcionaba, pero el renderer escribe en 16 bits | `renderd3d.cpp`: ante `E_NOTIMPL`, registra la compatibilidad para su `.exe` en `HKCU\...\AppCompatFlags\Layers` y se reinicia con la misma línea de comandos, esperando al nuevo proceso (el lanzador sigue viendo un solo proceso). Además, el log incluye el `HRESULT` |
| 5 | Bucle de `Audio restored.` en el log | La ventana nunca pasaba a primer plano (`SetFocus` solo) y se activaba y desactivaba sin parar | `Hunt2.cpp`: `SetForegroundWindow` antes de activar Direct3D, con aviso en el log si no lo consigue |

- En este equipo Windows acabó aplicando la compatibilidad del punto 4 por su cuenta (el Asistente de compatibilidad aprende tras el primer fallo), así que el reinicio automático **no se pudo ejercitar**; queda como respaldo.
- **Resultado con datos de Ice Age:** carga todo, `Set Display mode 640x480, 16bpp`, `=== Direct3D started ===`, renderiza cielo, terreno, vegetación y brújula, y el combate se activa (`Combat: Smilodon hunts a Brontotherium`). El terreno a cuadros y los objetos fuera de sitio son esperables: los mapas son de Ice Age.
- Con los datos de Ice Age tal cual, el juego se cerraba por una división por cero en `AnimateGall`: la IA 2 de C2 (Gallimimus) mueve al Archaeopteryx de Ice Age, que tiene 4 animaciones, y la IA usa hasta 7. Pasa lo mismo con otros tres modelos.

### 13.9 `.exe` que se abre con doble clic en la carpeta del proyecto
No hay datos de Carnivores 2 en este equipo (búsqueda en todo el disco C: de `SPINO.CAR`, `CERAT.CAR` y `CHASM.CAR`), y el repositorio solo incluye los de Carnivores 1. **Decisión del usuario:** usar provisionalmente los datos de Ice Age.

| Cambio | Motivo |
|---|---|
| `HUNTDAT\` de Ice Age (177 MB) y su `trophy00.sav` copiados a `Carnivores 2\`, ambos en `.gitignore` | El `.exe` necesita datos a su lado |
| `Resources.cpp`, `LoadCharacterInfo`: las animaciones que faltan (índices a partir de `AniCount`) reutilizan las existentes (`a % AniCount`), también su sonido. `ReleaseCharacterInfo` solo libera las primeras `AniCount` | Evita la división por cero con modelos que tienen menos animaciones que su IA, sin liberar dos veces los datos compartidos. Con los datos de C2 no cambia nada |
| `Game.cpp`, `ProcessCommandLine`: sin `prj=`, se usa `HUNTDAT\AREAS\AREA1` | Con doble clic no hay lanzador que pase la zona |

**Prueba** (lanzado sin parámetros y desde otro directorio de trabajo, como un doble clic): el `.exe` encuentra `HUNTDAT` junto a sí mismo. Como la compatibilidad de 16 bits no estaba registrada para esa ruta, la registró (`~ DWM8And16BitMitigation`) y se relanzó; esta vez sí se ejercitó el reinicio automático. Después: `Set Display mode 640x480, 16bpp`, `Direct3D started`, `Combat: Woolly Rhinoceros hunts a Brontotherium`. Una segunda ejecución de 75 s terminó sin fallos, con salida normal.

### 13.10 Lanzador con pantalla principal y solo un `.exe`
- **Pantalla principal:** en C2 el menú es un lanzador aparte, que no está en el código fuente. Se copió el de Ice Age (`IceAge.exe`) a `Carnivores 2\`. Lee `HUNTDAT\MENU` y ejecuta `v_d3d.ren`, `v_soft.ren` o `v_3dfx.ren` según la opción de vídeo, con `prj=%s reg=%d din=%d wep=%d dtm=%d` (los parámetros que ya procesa `ProcessCommandLine`). Se le registró `~ DWM8And16BitMitigation` en `HKCU`, como Windows había hecho con la copia de Descargas. Está en `.gitignore`.
- **Solo un `.exe` en la carpeta (petición del usuario):** se borraron `v_d3d.exe`, `v_soft.exe` y `v_d3d_debug.exe`, y sus entradas de compatibilidad en `HKCU`. `build.ps1` ya no genera `.exe`: enlaza directamente `v_d3d.ren`/`v_soft.ren` (Debug: `v_d3d_debug.ren`). `-GameDir` copia solo el `.ren`, y `-Run` lo abre con `CreateProcess` (`UseShellExecute = false`), porque el shell no ejecuta archivos `.ren`; sin `-GameDir` usa la raíz del proyecto.
- **Render:** la carga de mapas y texturas es prácticamente idéntica en C2 e Ice Age, así que los fallos gráficos no se explican por el formato de los datos. El `render.log` del Ice Age original del usuario muestra que lo jugaba con el renderer **por software**. Pendiente: comparar en este equipo `v_soft.ren` con `v_d3d.ren` (se intentó, pero el juego del usuario ocupaba la pantalla).

### 13.11 Model Studio (TRELLIS 2), especies sin recompilar y mejoras de IA

**Petición:** una aplicación `.exe` que pida una imagen, genere el modelo 3D con TRELLIS 2, lo guarde en el proyecto y lo pruebe en un escenario, para dinosaurios y armas; y mejorar la IA de los dinosaurios.

#### TRELLIS 2: dónde se ejecuta
- Requisitos del repositorio oficial (`microsoft/TRELLIS.2`): **Linux** y GPU NVIDIA de **24 GB**; solo **imagen → 3D** (no texto → 3D). Este equipo tiene Windows y una RTX 3070 Ti Laptop de 8 GB, así que no puede ejecutarlo en local.
- **Decisión:** usar su aplicación Gradio a distancia con `gradio_client`: el Space oficial `microsoft/TRELLIS.2` o el `app.py` de TRELLIS 2 en un servidor Linux propio (misma API, se indica su URL). Endpoints verificados con `view_api()`: `/start_session`, `/preprocess_image`, `/image_to_3d` (14 parámetros de muestreo, mismos valores por defecto que la app), `/extract_glb` (`decimation_target`, `texture_size`). El modelo generado se guarda en la sesión entre los dos últimos.
- **Prueba real con el Space:** la conexión y el quitado de fondo funcionaron, pero la generación la rechazó Hugging Face por **cuota ZeroGPU agotada sin cuenta**. Hace falta un token (gratuito) de Hugging Face; la aplicación tiene un campo para él y explica el error en español.

#### Conversión `.glb` → `.CAR` (`tools/modelgen/convert.py`)
| Paso | Decisión |
|---|---|
| Lectura (`glb.py`) | Lector propio de `.glb` (sin trimesh): nodos con transformaciones, varias primitivas, texturas PNG/JPEG/WebP (`EXT_texture_webp`, la que usa el Space). El color se toma por vértice desde la textura |
| Reducción | `fast-simplification` (cuádricas) a ≤ 900 caras en dinosaurios y ≤ 1000 vértices/caras en total (límites `gVertex[1024]`/`gFace[1024]` de `TModel`), tras unir los vértices partidos por costuras de UV |
| Orientación | Todos los modelos de C1, C2 e Ice Age tienen la cabeza en −z. Se prueban los 4 giros sobre el eje vertical: el eje largo va a lo largo de z y se elige el sentido cuya diferencia de altura y grosor entre los extremos más se parece a la de la plantilla (ni "la cabeza es más alta" ni "la cola es más fina" valen para todos: el T-Rex lleva la cola alta y los mamíferos tienen la grupa ancha). Validado girando 18 pares de modelos: 17 correctos (falla un ave de cuello vertical contra un raptor); para esos casos, "Girar 180 grados" |
| Textura | Atlas propio de 256×256: cada par de caras ocupa una celda cuadrada; cada texel toma el color del punto 3D correspondiente en la malla original (vecinos más cercanos con `scipy`). RGB555 sin el 0 (color transparente) |
| Animaciones (dinosaurios) | TRELLIS 2 genera mallas estáticas. Cada vértice nuevo sigue a sus 4 vértices más cercanos de la plantilla en su pose de reposo (tras ajustar las cajas por eje), fotograma a fotograma; los datos de animación son 16 × las unidades de vértice (medido). Las caras de impacto crítico (`sfMortal`) y los grupos (`owner`) se copian de la parte más cercana de la plantilla. Los sonidos y `anifx` son los de la plantilla |
| Armas | Todas las armas de C2/Ice Age comparten las manos (grupos de vértices 1–23, idénticos en todas). Se conservan las manos con sus animaciones y su textura (comprimida a la mitad superior) y el arma nueva sustituye a la de la plantilla, siguiendo su movimiento rígido por fotograma (rotación de Kabsch); su textura va a la mitad inferior |

#### Integración en el juego
- **Especies sin recompilar:** `_RES.TXT` admite `like = <IA>` (la especie se comporta y anima como esa IA: `ResetCharacter` pone `cptr->AI = Like`) y `wild = <n>` (cuántos aparecen libres; `PlaceCharacter()` genérico sustituye al bloque fijo del Utahraptor, que pasa a ser `like = 15`, `wild = 3` si no lo indica). Números de IA nuevos: 20–31.
- **Parsers de `_RES.TXT` reescritos:** se compara la clave (texto antes de `=`) en vez de buscar en toda la línea (un arma `'Pirate gun'` ya no se lee como `rate`), y se respetan los límites de 8 armas y 32 especies (antes se escribía fuera de los arreglos).
- **`test=<n>`:** coloca tres ejemplares de la especie `n` a 12–25 celdas del cazador (`Test species: ...` en el log). El botón "Probar en escenario" lo usa, o `wep=<bit>` para un arma.
- `project.py` edita `_RES.TXT` como texto (mantiene el resto del archivo), sin líneas vacías dentro de los bloques (el parser detiene el juego), reemplaza el bloque si el nombre ya existe y guarda `_RES.TXT.orig` la primera vez.

#### Mejoras de IA (`Combat.cpp`)
Acecho (el depredador se acerca andando y carga a 10 celdas; la presa lo ve a la mitad de distancia, según su vista), caza en manada (Velociraptor y Utahraptor), alarma de manada (los de la misma especie huyen o cargan), defensa del grupo (los defensores atacan a depredadores que atacan a otro herbívoro cerca), elección de presa por vulnerabilidad (vida, tamaño, heridas del jugador; las heridas atraen desde 60 celdas), carroñeo (cadáveres a 30 celdas que la nave no se lleva; nunca el del cazador) y huida ponderada de todos los depredadores cercanos. Tras comer, 60–120 s sin cazar.

#### Pruebas
| Prueba | Resultado |
|---|---|
| Conversión de un T-Rex de C1 exportado a `.glb` (con giro, escala y textura WebP con UV) | 409 vértices, 814 caras, textura y animaciones correctas en la vista previa |
| Arma: escopeta con el arma del rifle | Manos y arma animadas juntas; 439 caras |
| Flujo completo por línea de comandos sobre una **copia** del proyecto | Bloques correctos en `_RES.TXT`; reemplazo en lugar de duplicado; `.orig`; archivos en `models\` |
| Motor con ese `_RES.TXT` (`test=13 wep=64`) | Carga `WEBPREX.CAR` y `PIRATEGU.CAR`, `Test species: Webp Rex`, Direct3D arranca, `Combat: Brontotherium flees from a Webp Rex` |
| `TrellisStudio.exe --selftest` | Librerías empaquetadas, encuentra el juego, convierte un `.glb`; la ventana abre y cierra |
| TRELLIS 2 en el Space | Conecta y quita el fondo; la generación necesita token (cuota agotada) |
| Ventana y partida vistas en pantalla | No se pudo: la sesión de Windows estaba bloqueada durante las pruebas |

### 13.12 IA de Ice Age, Yeti y barras de vida
**Causa de los fallos:** los datos eran de Ice Age pero las IA de C2 eligen animaciones por indice (correr = 0, andar = 1...). En Ice Age el orden es otro (0 andar, 1 correr...), asi que los animales se deslizaban a velocidad de carrera con la animacion de andar ("levitaban"); el Archaeopteryx usaba la IA del Gallimimus (andaba por el suelo); el Yeti (IA 19) no tenia IA; y los depredadores usaban IA de herbivoros o animaciones de otro animal, asi que nada atacaba.

**Cambios:**
- `IceAge.cpp` (nuevo): IA generica por perfil de especie (indices de animacion, velocidades, comportamiento). Solo se activa con `IceAgeMode`, que `ReadCharacters()` pone si `_RES.TXT` tiene el Yeti (`bigfoot.car`). Con datos de C2 nada cambia.
  - Huir (cerdo, ciervo), defender (bronto, jabali, rinoceronte, mamut, diatryma: huyen, pero cargan al perder un tercio de vida) y cazar (lobo, smilodon, oso, yeti).
  - Al alcanzar al cazador, el animal hace su animacion `hero` y el cazador la de `HUNTER1.CAR` que corresponde (`AddDeadBody`, ya sin desplazamiento fijo: esas animaciones traen el desplazamiento del animal).
  - Archaeopteryx: vuela con la IA del Dimorphodon (mismas 4 animaciones).
- **Yeti:** escala x1.5, carrera 2.5 (el oso 1.5), giro mas rapido, huele al cazador a 32 celdas (20 con camuflaje), apunta a donde va el cazador, no pierde el rastro, y caza herbivoros desde 80 celdas (el doble), con el primer ataque a los 2-6 s.
- `Combat.cpp`: los roles de combate de Ice Age salen del mismo perfil. Se anade `HuntK` (alcance de caza).
- `Characters.cpp`: colocacion de Ice Age (cerdos y arqueopteryx de ambiente, sin Brachiosaurus ni cazadores sueltos, depredadores salvajes: 3 lobos, 2 smilodon, 1 oso, 1 yeti); `MaxHealth`; el comportamiento del T-Rex ya no se aplica al oso (IA 18).
- **Barras de vida:** `LifeBars_Render()` (`Combat.cpp`) pone una barra sobre cada dinosaurio vivo visible a menos de 45 celdas (verde a rojo; cuenta disparos y peleas). Dibujada en `renderd3d.cpp` y `RenderSoft.cpp` (3dfx: vacia).

**Pruebas:** compila; el Yeti caza y mata al cazador (secuencia de muerte sin fallos); la barra se ve en pantalla (captura). **No verificado visualmente:** la posicion exacta del cazador durante la animacion de muerte y el ajuste fino de velocidades/animaciones; los perfiles estan en `IA_GetProfile()` para ajustarlos.

### 13.13 Criaturas de Carnivores 1 y 2 en Ice Age, y menu propio
- **Criaturas anadidas** (`HUNTDAT\`, bloques al final de `_RES.TXT`; copia del original en `_RES.TXT.iceage`): Utahraptor (AI 20), Allosaurus, Velociraptor, T-Rex, Stegosaurus, Triceratops, Parasaurolophus, Pachycephalosaurus, Gallimimus, Moschops (AI 21..29) y Dimorphodon como ambiente volador (AI 3). Modelos de `Carnivores\HUNTDAT` (Allo, Gall, Mosh, Stego, Dimor) y `OpenCarnivores\huntdat` (el resto).
- **IA:** perfiles nuevos en `IA_GetProfile()` (`IceAge.cpp`, AI 20..29) con el orden de animaciones de cada modelo. Los depredadores matan al cazador con la animacion generica de `HUNTER1.CAR` colocada delante del animal (`HunterFwd` negativo).
- **Motor:** `ext=<mascara>` (bits 0..9 = AI 20..29) se suma a `din=` en la linea de comandos; `fxCall` pasa a 32; iconos y sonidos de llamada de las AI 20..29 reutilizan los de las casillas 10..19.
- **Menu:** el de `IceAge.exe` tiene 10 casillas fijas y es un programa cerrado, asi que se escribio `CarnivoresMenu.exe` (`tools\launcher.py`, `tools\build_launcher.ps1`): lee `_RES.TXT`, deja elegir cualquier criatura, zona, armas, momento del dia, opciones y video (software o Direct3D) y abre `v_soft.ren`/`v_d3d.ren` con los mismos parametros que el lanzador original mas `ext=`.
- Imagenes y fichas de las criaturas nuevas: `HUNTDAT\MENU\EXTRA\`.
- Pruebas: partida con las 20 criaturas elegidas (sin fallos, peleas entre ellas en el log), T-Rex y Allosaurus cargados con `test=`. El menu no se pudo ver en pantalla en la ultima ronda (sesion bloqueada); se comprobo por codigo que todos los controles caben y que genera los parametros correctos.

**Menu con el diseno original (actualizacion):** `tools\launcher.py` ya no usa widgets estandar. Dibuja las pantallas originales de `HUNTDAT\MENU` (Menum, Menu2, OPT_OFF, CREDITS, Menuq) a 800x600, con los resaltados de las imagenes `_on` en las zonas pulsables de los mapas `*_MAP.RAW`. La pantalla de caza tiene LOCATIONS / ANIMALS / WEAPONS / EQUIPMENT, DAWN-DAY-NIGHT, TRANQUILIZER y OBSERVER MODE, con la imagen y la ficha de lo que se apunta. ANIMALS lista todas las criaturas con scroll (rueda o flechas). Nombre y puntos salen de `trophy00.sav`. Nuevas opciones en el motor: `-camo` y `-scent`. `--screen=hunt|options|credits|quit` abre una pantalla directamente (pruebas).

### 13.14 Menu original (IceAge.exe) parcheado con scroll — sustituye al menu propio de 13.13
El menu propio (`CarnivoresMenu.exe`) se descarto: la peticion era el menu **original** con scroll en HUNT para criaturas y armas, y todo lo demas igual. Se parcheo el propio `IceAge.exe` con `tools/patch_iceage.py` (copia del original en `IceAge.orig.exe`; el script parte siempre de esa copia, asi que se puede volver a ejecutar).
- **Hallazgos del lanzador original:** lee las criaturas de `_RES.TXT` y las lista sin limite (las sobrantes se salian del panel); pero guarda como maximo 16 (la tabla de 0x405C bytes por criatura pisaba otras variables a partir de la 17), la seleccion es una mascara de 16 bits y los precios de criaturas tenian solo 10 casillas (las siguientes leian los precios de las armas).
- **Parche:** (1) tabla de criaturas y de precios movidas a una zona nueva para 32 criaturas (26 referencias de codigo); (2) mascaras de seleccion de 16 a 32 bits; (3) ANIMALS y WEAPONS muestran 10 filas y se desplazan con la **rueda del raton** (se dibujan solo las filas visibles, y el raton y los clics cuentan el desplazamiento; escribe en `[0x428bc0]` para forzar el redibujado); (4) secciones nuevas `.patch` (codigo) y `.pbss` (datos). El `din=` que recibe el juego es la mascara de hasta 20 bits (bit i = criatura i + 10), que el motor ya entiende (`din * 1024`).
- **Datos:** `tools/make_menu_extras.py` genera `HUNTDAT\MENU\PICS\Dino11..20.TGA` (imagenes del menu en el formato exacto de las originales; las que no existian salen de un render del modelo, `tools/render_car.py`) y `TXT\DINO11..20.TXU/.TXM`; `_RES.TXT` tiene los precios de las 10 criaturas nuevas.
- **Nota:** el lanzador tiene una compatibilidad de Windows registrada para la ruta `IceAge.exe`; una copia con otro nombre falla con "Heap allocation error", asi que el parche se aplica sobre `IceAge.exe` en su sitio.
- **Verificado:** se vio en pantalla el panel HUNT con 10 filas, el desplazamiento hasta el final (Utahraptor ... Moschops) y los precios. **No verificado visualmente:** la imagen/ficha de las criaturas nuevas al pasar el raton, el scroll de armas (solo hay 6) y empezar una caza desde el menu parcheado.

### 13.15 T-Rex mas debil y rivalidad Yeti - T-Rex
- `HUNTDAT\_RES.TXT`: la vida del T-Rex baja de 1024 a 18 (la del Yeti). La zona mortal de su modelo (28 caras) sigue matandolo de un disparo.
- `Combat.cpp`: `IsRival()` (solo con datos de Ice Age): el Yeti (AI 19) y el T-Rex (AI 23) se ven como presa el uno del otro a menos de 45 celdas (`RIVAL_RANGE`) y pelean; los demas depredadores siguen sin atacarse entre ellos. Si uno ataca, el otro devuelve el golpe.
- `test2=<n>` en la linea de comandos coloca una segunda especie de prueba junto al cazador.
- Prueba: con `test=12 test2=16` (Yeti y T-Rex) el log muestra `Yeti stalks a Tyrannosaurus Rex` y `Yeti killed a Tyrannosaurus Rex`.

### 13.16 Calidad de la conversion TRELLIS -> .CAR (tools/modelgen/convert.py)
- **Textura:** `bake_texture_atlas()` desenvuelve el modelo con xatlas (caras vecinas comparten zonas en vez de una celda cuadrada por cara) ajustando la densidad para llenar 256x256; si xatlas falla vuelve al metodo antiguo. Los UV se redondean a texeles enteros (asi los guarda el .CAR) y se rellena un borde para evitar sangrado.
- **Color:** `tone_map()` ajusta el brillo de la textura a la imagen original (TRELLIS suele devolver colores mucho mas oscuros).
- **Malla:** `clean_mesh()` quita piezas sueltas y suaviza (Taubin) antes de simplificar; limite de caras 1000.
- **Orientacion:** `best_yaw()` usa distancia de forma (chamfer) para plantillas bipedas y las extremidades para cuadrupedas (92-93 % de acierto probado con los modelos del juego, antes 55-65 %).
- **Animacion:** cada vertice nuevo sigue el movimiento rigido (rotacion + traslacion) del hueso (grupo de vertices) de la plantilla al que pertenece, en vez de un promedio de traslaciones; las patas ya no se estiran como alas.
- `tools/render_car.py` renderiza un fotograma de cualquier animacion para comparar.

### 13.17 Indominus Rex en el juego y visor de modelos del Studio
- El `.car` del Indominus que se habia generado no estaba guardado en el juego (solo existian `models\Images\trellis.glb` y la imagen), asi que se instalo la ultima conversion (con las mejoras de 13.16) con `pipeline.install_dino`: `HUNTDAT\INDOMINU.CAR`, especie "Indominus Rex" (AI 30, `like = 23` = T-Rex, vida 25, escala 1100 +/-300, aparece 1 libre por partida). Copia en `models\Indominus_Rex\`.
- No sale en el menu de caza (el menu llega a la AI 29): aparece suelto en el mapa, o con `test=24` / el boton "Probar en escenario" del Studio.
- **Studio:** boton "Ver modelos del juego..." (arriba a la derecha): lista todos los dinosaurios y armas de `_RES.TXT` (31 al guardar esto), con giro, animaciones y reproduccion. Se actualiza al volver a pulsarlo si se guardo un modelo nuevo.

### 13.18 Indominus Rex: menu, compra por 20000 puntos y comportamiento
- **Menu / compra:** el Indominus (AI 30, ya sin `like`) es la 21a criatura de la lista de HUNT, con precio 20000 en `prices` (`dino = 20000`) e imagen/ficha `Dino21.TGA` / `DINO21.TXU/.TXM` (`tools/make_menu_extras.py`). El menu original trata a la **ultima** criatura de la lista como "Bonus": mientras tu saldo sea menor que su precio aparece como "Bonus" y no se puede elegir; con 20000 puntos muestra su nombre. Comprobado en pantalla el estado bloqueado; el desbloqueado no se probo con saldo real.
- **Motor:** las mascaras de caza llegan a la AI 31 (`din=` bit 20 = AI 30); bucles de `Characters.cpp`/`Resources.cpp`/`ChangeCall` ampliados a 32; iconos y sonidos de llamada de las AI 30/31 reutilizan los de las casillas 10/11.
- **Aparicion:** si se compra, aparece 1 (nunca mas, aunque haya varios huecos de caza; el resto de huecos se rellenan con animales normales). Si no se compra, aparece 1 con 50 % de probabilidad en cada partida.
- **Comportamiento (perfil AI 30 en `IceAge.cpp`, reglas en `Combat.cpp`):**
  - Escala 1500 +/- 300 (T-Rex 800 +/- 600), vida 30, mordisco 6 cada 1 s, `HuntK` 6: detecta presas hasta a ~240 celdas, o sea todo el mapa, y caza **todo animal terrestre** (herbivoros, Yeti, T-Rex...) salvo los raptores que manda.
  - **Emboscada:** si la presa o el cazador lo mira y lo ve (`TraceLook`), busca un punto cercano sin linea de vista (`IA_FindCover`) o se queda inmovil; si no lo ven, avanza despacio; carga al estar a menos de ~14 celdas.
  - **Chillido** (`IA_StartRoar`, animacion de grito del T-Rex): al empezar cada caza y cada ~26-34 s; todo Utahraptor y Velociraptor a menos de 90 celdas lo obedece durante 45 s: atacan a su presa o al cazador sin perderle el rastro.
  - **Presas:** las remata con la animacion de morder (`Tx_kill`) y la come. Al cazador lo destroza con la animacion de muerte larga `Hr_dead2` de `HUNTER1.CAR` (HunterAnim 1). Detecta al cazador a 60 celdas (Yeti: 32).
- **Salto (Yeti e Indominus):** `JumpH` 1100 / 1300 unidades (~10 m); persiguen a Archaeopteryx y Dimorphodon y saltan en parabola de 1 s para cazarlos. Como los voladores volaban a 28-44 m (1800-2800 unidades) y no se podia llegar, en modo Ice Age ahora vuelan entre 1100 y 2100 (`AnimateDimor`). Comprobado en el log: `Yeti killed a Archaeopteryx`.
- **Observador:** `SmartSenses` ya no hace que Yeti/Indominus detecten a un observador (`-observ`).
- **Verificado en partida (log):** cazar presas y rematarlas, rugir, `Utahraptor obeys the roar`, matar al cazador, saltos del Yeti. **No verificado visualmente:** la emboscada (esconderse/quedarse quieto) y la animacion de despedazar al cazador; ni el desbloqueo en el menu con 20000 puntos.

### 13.19 Indominus Rex: aspecto, salto de 20 m, huida con manada y 10000 de bonus
- **Aspecto:** `tools/make_indominus.py` genera `HUNTDAT\INDOMINU.CAR` a partir de `TIREX.CAR` (mismo cuerpo y animaciones, las del modelo generado se veian mal) con la textura en blanco (la boca sigue roja). Misma altura que el T-Rex; la escala del `_RES.TXT` (1500 +/- 300) lo hace mas grande.
- **Mas agil:** giro 1.8 (antes 1.0).
- **Bonus:** `fixedscore = 10000` en `_RES.TXT` (sin multiplicadores); ficha del menu actualizada (`DINO21.TXU/.TXM`, `make_menu_extras.py`).
- **Salto de hasta 20 m** (`IA_LeapStart/IA_LeapStep`, `LeapMax` 2200 = 20 m): salta en parabola sobre su presa (cazador o dinosaurio) desde 6-20 m, apuntando a donde ira, y muerde al caer. `JumpH` de los voladores tambien 2200.
- **Come para curarse:** `IndoHeal`: +20 % de vida por presa muerta y +15 % al acabar de comerla; ya no descansa herido, caza para curarse.
- **Casi muerto:** `Combat_IndoSurvives` (llamada desde `DamageCharacter`): si un disparo o explosion lo dejaria por debajo del 15 % de vida, queda con el 12 %, ruge, **huye del cazador 25-33 s** (`FleeStep`) y **aparecen 5-7 Velociraptors** alrededor del cazador que lo atacan (`SummonRaptors`). Si lo hieren mientras huye, muere; si vuelve a estar a punto de morir sin huir, huye otra vez.
- **Cinematica repetida:** la animacion de muerte del Indominus se repetia sin fin con el tranquilizante (su animacion de dormir es la misma que la de morir); `IA_Animate_Dead` ya la reproduce una sola vez.
- **No verificado en partida:** compila (Soft y D3D), pero el salto, la huida y la aparicion de raptores no se han probado jugando.

### 13.20 Sangre, Yeti en manada, herbivoros que se reunen, x3 dinosaurios, sigilo
- **Sangre:** mas particulas al disparar (10 + 6/potencia), al morir (3 chorros y 35 s de rastro), en cada mordisco entre dinosaurios y al morder al cazador.
- **Indominus:** cuerpo del T-Rex mas esbelto y alto (x0.84 ancho, x1.14 alto, x1.07 largo) y piel blanca con bandas oscuras (`make_indominus.py`). Salto de **30 m** (`LeapMax`/`JumpH` 1920; la unidad de distancia del juego es 64 = 1 m, como el medidor del HUD; el 13.19 uso 110 por error). El rugido llama a **todos** los Utahraptor/Velociraptor del mapa: cada uno ataca al dinosaurio mas cercano (< 40 celdas), si no a la presa del Indominus, si no al cazador.
- **Yeti:** `CallKin`: al detectar al cazador o cazar una presa, **todos los Yeti del mapa** acuden (`Combat_CallKin`). Casi muerto (`NearDeath`) huye a 2.2x su velocidad 15-23 s, llama a los demas, y herido (< 50 % de vida) no persigue al cazador salvo a menos de 10 celdas: caza otros animales y recupera vida al matar y comer (`Heals`).
- **Herbivoros:** el aviso (`RaiseAlarm`) llega a todos los defensores del mapa, que acuden a plantar cara al depredador y no se rinden por la distancia mientras dura la llamada (`ControlTime`); las presas avisan hasta 48 celdas.
- **x3 dinosaurios:** el bucle principal de `PlaceCharacters` coloca el triple.
- **Sigilo:** el modo invisible del traje (F4) ya existia (los dinosaurios no notan al cazador; disparar lo rompe). Ahora solo el Indominus lo detecta, a 1 km (64000 unidades); el Yeti y el resto no.
- Compila (Soft y D3D); sin probar en partida.
