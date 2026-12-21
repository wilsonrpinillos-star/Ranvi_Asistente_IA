# Ranvi para Windows (beta sin validar)

Hace en Windows lo que la app del Mac: ventana principal, **isla flotante arriba al centro** con las mismas acciones rápidas que el notch,
icono en la bandeja, avisos de Windows, correo y calendario de **Outlook clásico** (no el «nuevo Outlook») y el Administrador de credenciales
para la clave de Agentica. El motor (plazos, correos, reglas, ajustes) es el mismo Python que en el Mac.

> **Estado:** escrito y probado en macOS solo en lo que no depende de Windows (formatos, acciones, protocolo con el motor, rutas, festivos).
> La ventana, la bandeja, Outlook por COM y las credenciales **aún no se han probado en un Windows real**. Si algo falla, mira
> `ranvi_windows.log` en `%APPDATA%\Ranvi_Asistente_IA`.

## Ejecutar desde el código fuente

```powershell
py -m pip install -r windows\requirements.txt
py windows\ranvi_windows.py
```

## Construir un programa para repartir

```powershell
.\windows\construir_windows.ps1
```

Deja `dist\Ranvi\Ranvi.exe` y `dist\Ranvi_Asistente_IA_Windows.zip` (y un instalador si tienes Inno Setup).

## Dónde quedan tus datos

`%APPDATA%\Ranvi_Asistente_IA` (configuración `reglas.json`, notas, plazos, copias y el registro). Nada sale del equipo.

## Diferencias con el Mac

| | Mac | Windows |
|---|---|---|
| Aviso rápido | notch (isla integrada a la pantalla) | isla flotante arriba al centro |
| Correo y calendario | Mail y Calendario | Outlook clásico (COM) |
| Clave de Agentica | Llavero | Administrador de credenciales |
| PDF | PDFKit | `pypdf` (opcional) |
| Búsqueda por contenido | Spotlight | lectura directa de los documentos de texto |
