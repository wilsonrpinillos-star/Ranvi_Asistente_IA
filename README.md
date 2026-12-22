# Ranvi_Asistente_IA

Un asistente **local** para tu día de trabajo, con una cara amable (Ranvi). Vigila Descargas y Escritorio y propone dónde guardar cada
documento; te avisa de **plazos**, **reuniones**, **correos por responder** y **respuestas que esperas de otros**; y, cuando tú lo pides,
prepara cada cosa para trabajarla con [Claude](https://claude.ai). Funciona en **macOS** y en **Windows**.

- **Todo ocurre en tu equipo.** El motor escucha solo en `127.0.0.1`, con una clave que cambia en cada arranque. Nada se sube a ningún servidor.
- **Nada se mueve sin tu permiso**, nada se sobrescribe, todo queda anotado y se puede deshacer.
- **Claude solo recibe lo que tú decides llevarle**, con un clic y viendo el texto antes.
- **100 % configurable:** país (festivos), cuentas, reglas de carpetas, jornada, avisos y tono de los correos, sin tocar código.

## Qué incluye

| Función | Para qué sirve |
|---|---|
| Mi día | Lo primero que debes atender, ya ordenado, con las acciones de siempre |
| Plazos y agenda | Fechas límite encontradas en documentos, correos y calendario; reuniones de hoy |
| Correos | Correos por responder, con «Atendida», «Posponer», «No requiere respuesta» y **Priorizar y redactar con Claude** (tú eliges cuáles) |
| Esperando | Conversaciones que iniciaste y siguen sin respuesta |
| Notas | Apuntes que se convierten en recordatorio, tarea, reunión o nota |
| Documentos | Organizar Descargas/Escritorio, buscar, recientes, soltar archivos y limpieza de duplicados |
| Equipo (opcional) | Seguimiento de tareas del equipo; hoy se conecta con Agentica. Se activa en la bienvenida o en Ajustes |
| Personalizar a Ranvi | Dos caras para elegir, **Ranvi** y **Ranvi Lab** (cabello negro y gafas), con los mismos diez gestos; en Ajustes, en el menú del icono o con ⌘K |
| Modo claro y oscuro | Sigue el del sistema o lo eliges con el botón sol/luna |
| Isla | En Mac, el notch; en Windows, una pastilla flotante arriba al centro. Ambas con **acciones rápidas** por función |

## Instalar

Descarga el instalador de tu sistema desde la [última versión](https://github.com/wilsonrpinillos-star/Ranvi_Asistente_IA/releases/latest). No necesitas Python, Xcode ni usar la terminal.

### macOS (13 o superior)

1. Descarga `Ranvi_Asistente_IA-<versión>-mac.dmg` y ábrelo con doble clic.
2. Arrastra **Ranvi_Asistente_IA** sobre **Aplicaciones**.
3. Abre la app desde Aplicaciones. La primera vez macOS pedirá confirmar que quieres abrirla (es gratuita y no está notarizada por Apple):
   - **macOS 15 o posterior:** intenta abrirla y ve a *Ajustes del Sistema → Privacidad y seguridad → Abrir de todos modos*.
   - **macOS 13 o 14:** clic derecho sobre la app → **Abrir** → **Abrir**.
4. Concede los permisos que pida macOS (carpetas, Calendario, Mail) cuando lo pida; el panel *Salud de Ranvi* te guía.

Para desinstalar, arrastra la app a la Papelera.

### Windows (10 u 11) — beta sin validar

1. Descarga `Ranvi_Asistente_IA-<versión>-windows-setup.exe` y ejecútalo. No pide permisos de administrador.
2. Si aparece «Windows protegió su PC» (el instalador no está firmado), pulsa **Más información → Ejecutar de todas formas**.
3. Sigue los pasos (puedes crear un acceso directo y elegir si abre al iniciar sesión) y pulsa **Abrir Ranvi**.

Necesita Outlook de escritorio (clásico) para correo y calendario. Se desinstala desde *Configuración → Aplicaciones*. Más detalles y diferencias con el Mac en [`windows/LEEME.md`](windows/LEEME.md).

> El código de Windows se probó solo en lo que no depende del sistema. Si lo pruebas en un Windows real, un reporte de lo que falle es oro.
> También hay una copia portátil (`...-windows-portatil.zip`): descomprímela y abre `Ranvi.exe`.

### Construir los instaladores tú mismo

```bash
./mac/construir_dmg.sh     # en un Mac con las herramientas de Apple (xcode-select --install) → dist/...-mac.dmg
./construir_app.sh         # alternativa: compila, firma con un certificado local e instala directo en /Aplicaciones
```

```powershell
.\windows\construir_windows.ps1    # en Windows con Python e Inno Setup 6 → dist\...-windows-setup.exe
```

Al publicar un *release* en GitHub, el flujo **instaladores** los construye y los adjunta solos (también se puede lanzar a mano desde *Actions*).

### Para desarrolladores: ejecutar desde el código (Windows)

```powershell
py -m pip install -r windows\requirements.txt
py windows\ranvi_windows.py
```

### Solo el motor y la interfaz (cualquier sistema)

```bash
python3 engine/servidor.py    # imprime la dirección local; ábrela en el navegador
```

## Primer arranque

Una bienvenida de cuatro preguntas: país, organización (opcional), nombre de tus dos grupos de cuentas y si usas una aplicación de
seguimiento de tareas del equipo. Todo se puede cambiar después en **Ajustes → Tú y tu organización**. Tu configuración
(`reglas.json`) se crea en tu carpeta de datos a partir de una plantilla neutra (`engine/defaults/reglas.base.json`):

| Sistema | Carpeta de datos |
|---|---|
| macOS | `~/Library/Application Support/Ranvi_Asistente_IA` |
| Windows | `%APPDATA%\Ranvi_Asistente_IA` |
| Linux | `~/.local/share/Ranvi_Asistente_IA` |

Puedes cambiarla con la variable `RANVI_DATOS`. Las reglas de carpetas se editan en **Ajustes → Reglas** (con un probador) o a mano.

## Pruebas

```bash
./probar.sh                                        # motor + tipos de Swift (macOS)
python3 -m unittest discover -s tests -p "test_*.py"   # solo el motor, en cualquier sistema
```

Las pruebas nunca tocan tus datos reales: usan carpetas temporales. `tests/herramientas/sembrar_hostil.py` arranca un motor con datos
hostiles (nombres con HTML y scripts) para comprobar que la interfaz no ejecuta nada ajeno.

## Cómo está hecho

```
engine/     motor en Python 3.9+ (solo biblioteca estándar): reglas, plazos, correos, agenda, ajustes, servidor local
engine/ui/  interfaz HTML/JS/CSS sin dependencias ni scripts en línea (política CSP estricta); isla.* es la isla de Windows
host/       app nativa de macOS en Swift: ventana, notch, Mail, Calendario, Llavero
mac/        construcción del instalador de Mac (.dmg)
windows/    anfitrión de Windows en Python: ventana (pywebview), bandeja, Outlook (COM), Administrador de credenciales, instalador (Inno Setup)
tests/      pruebas (unittest)
landing/    página de presentación y descarga (HTML/CSS estáticos, sin dependencias)
```

El motor y la interfaz son los mismos en los dos sistemas; cada anfitrión solo aporta lo propio del sistema (ventana, avisos, correo,
calendario, claves) y empuja los datos al motor por HTTP local.

## Privacidad y seguridad

- Mail/Outlook y Calendario se **leen**, nunca se envía ni se borra nada. Las únicas escrituras: marcar como leído y crear el evento de un plazo, solo cuando tú lo pides.
- La clave de la integración de equipo vive en el Llavero (Mac) o en el Administrador de credenciales (Windows); el motor la tiene solo en memoria.
- Los programas y scripts (`.app`, `.exe`, `.command`, `.bat`…) nunca se abren desde Ranvi: solo se muestran en el explorador de archivos.
- Los archivos de datos se guardan de forma atómica, con copia `.bak` y copia diaria; un archivo dañado se aparta, no se pierde.

## Landing (GitHub Pages)

La carpeta `landing/` es una página estática. Para publicarla: haz público el repositorio, activa **Settings → Pages → Source: GitHub Actions** y
lanza el flujo **landing** (Actions → landing → Run workflow). Quedará en `https://<usuario>.github.io/Ranvi_Asistente_IA/`.

## Licencia

[MIT](LICENSE).
